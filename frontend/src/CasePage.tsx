import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, api, WriteCancelled, type CaseDetail, type Mode } from './api';
import { Badge, NoticeBanner, SourceLink, SourcesProvider, type NoticeState, type Perform } from './components';
import { ConflictsSection } from './conflicts';
import { Details } from './details';
import {
  describeError,
  errorText,
  formatDayLong,
  formatNumber,
  formatStampShort,
  partName,
  plantName,
  riskLabel,
  weekOfCaseId,
} from './format';
import { useWriter } from './operatorToken';
import { ShipmentRails } from './rails';
import { nextStepLine, Stepper } from './steps';
import { riskSentence } from './story';
import { boardMax, WeekBoard } from './weekboard';
import { SupplyBar } from './timeline/SupplyBar';
import { supplyActions, useMailState, useSupplyOf } from './timeline/SupplyWidget';

interface CasePageProps {
  caseId: string;
  mode: Mode | null;
  /** Called after a write succeeds, so the parts queue can show the new state. */
  onChanged?: () => void;
}

type Scenario = 'working' | 'late';
type ScopedNotice = NoticeState & { scope: 'steps' | 'conflict' };

export function CasePage({ caseId, mode, onChanged }: CasePageProps) {
  const write = useWriter();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<ScopedNotice | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [scenario, setScenario] = useState<Scenario>('working');
  const focusAfterUpdate = useRef(false);

  const load = useCallback(async () => {
    try {
      setDetail(await api.getCase(caseId));
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof ApiError && err.status === 404 ? `There is no part for ${caseId}. It may have dropped out of the current forecast.` : errorText(err));
    }
  }, [caseId]);

  useEffect(() => {
    setDetail(null);
    setNotice(null);
    void load();
  }, [load]);

  // After an action the page updates in place. Keyboard focus moves to the next step's main control, or to the result heading.
  useEffect(() => {
    if (!focusAfterUpdate.current || !detail) return;
    focusAfterUpdate.current = false;
    const frame = requestAnimationFrame(() => {
      const target = document.querySelector<HTMLElement>('[data-step-focus]');
      target?.focus({ preventScroll: false });
    });
    return () => cancelAnimationFrame(frame);
  }, [detail]);

  // Every write goes through the token gate. A 409 is shown and the case reloaded; it is never retried silently.
  const perform: Perform = async <T,>(
    key: string,
    action: (token: string) => Promise<T>,
    successText?: string | ((result: T) => string),
  ): Promise<T | undefined> => {
    const scope = key.startsWith('conflict-') ? 'conflict' : 'steps';
    setBusy(key);
    setNotice(null);
    focusAfterUpdate.current = false;
    try {
      const result = await write(action);
      if (successText !== undefined) {
        // Where the page itself shows the outcome (a result card, a new step, the boards), the message is only announced.
        const silent = /^(create|approve|replay|preview|correct|accept|conflict|paste)-?/.test(key);
        setNotice({ tone: 'ok', scope, silent, text: typeof successText === 'function' ? successText(result) : successText });
      }
      focusAfterUpdate.current = !key.startsWith('conflict-');
      onChanged?.();
      return result;
    } catch (err) {
      if (err instanceof WriteCancelled) {
        setNotice({ tone: 'error', scope, text: err.message });
      } else if (err instanceof ApiError && err.status === 409) {
        setNotice({ tone: 'error', scope, text: describeError(err) });
        void load();
      } else {
        setNotice({ tone: 'error', scope, text: describeError(err) });
      }
      return undefined;
    } finally {
      setBusy(null);
    }
  };

  const supply = useSupplyOf(detail?.materialId);
  const mail = useMailState();
  const evidenceById = useMemo(() => new Map([...(supply?.evidence ?? []), ...(detail?.evidence ?? [])].map((e) => [e.id, e])), [detail, supply]);
  const unconfirmedDays = useMemo(() => new Set((supply?.days ?? []).filter((d) => d.state === 'unconfirmed').map((d) => d.day)), [supply]);

  // The docked source panel shows the evidence behind the risk until the person opens another source.
  const defaultSource = useMemo(() => {
    if (!detail) return null;
    const conflict = detail.conflicts.find((c) => c.status === 'open');
    const booked = detail.allocations.find((a) => (a.status === 'credited' || a.status === 'unconfirmed') && a.evidenceIds.length > 0);
    if (booked && detail.risk !== 'clear') return { ids: booked.evidenceIds, title: `Booked delivery: ${booked.shipmentId ?? booked.poLineId}` };
    if (conflict) {
      const ids = conflict.claims.flatMap((c) => c.evidenceIds);
      if (ids.length > 0) return { ids, title: `Shipment ${conflict.shipmentId ?? ''}: the two sources`.trim() };
    }
    const stock = detail.working?.stockEvidenceIds ?? detail.comparison?.stockEvidenceIds ?? [];
    return stock.length > 0 ? { ids: stock, title: 'Starting stock' } : null;
  }, [detail]);

  if (!detail) {
    return loadError ? (
      <div className="notice notice-error" role="alert">
        <p>{loadError}</p>
        <div className="actions">
          <button type="button" className="btn" onClick={() => void load()}>
            Try again
          </button>
          <a className="btn" href="#/">
            Back to all parts
          </a>
        </div>
      </div>
    ) : (
      <p role="status">Loading the part…</p>
    );
  }

  const week = weekOfCaseId(detail.id);
  const sameViews =
    detail.working !== null &&
    detail.comparison !== null &&
    detail.working.days.length === detail.comparison.days.length &&
    detail.working.days.every((d, i) => d.closing === detail.comparison!.days[i].closing && d.unmet === detail.comparison!.days[i].unmet);
  const next = nextStepLine(detail, mode);
  const goToNext = () => {
    const target = document.querySelector<HTMLElement>('[data-step-focus]') ?? document.querySelector<HTMLElement>('.conflict input[type="radio"]');
    if (!target) return;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'center' });
  };
  const forecast = scenario === 'late' && detail.comparison && !sameViews ? detail.comparison : detail.working ?? detail.comparison;
  const showingLate = forecast !== null && forecast === detail.comparison && detail.working !== null;
  const max = boardMax(detail.working, detail.comparison);
  const riskTone = detail.risk === 'shortage' ? 'risk' : detail.risk === 'clear' ? 'ok' : 'warn';
  const comparisonShort = detail.comparison && detail.comparison.deficitUnits > 0 && detail.working && detail.working.deficitUnits === 0;
  const lateLabel = 'If unconfirmed deliveries are late';

  return (
    <SourcesProvider evidence={evidenceById} defaultSource={defaultSource}>
      <header className="case-header">
        <div className="case-title-row">
          <h1>
            {partName(detail)} <span className="part-id">({detail.materialId})</span>
          </h1>
          <div className="badges">
            <Badge tone={riskTone}>{riskLabel(detail.risk)}</Badge>
            {mode === 'replay' && <Badge tone="replay">Demo mode</Badge>}
          </div>
        </div>
        <p className="case-where">
          {plantName(detail.plant)}{week ? `, week ${week}` : ''}
        </p>
        <p className="case-story">{riskSentence(detail, detail)}</p>
        <p className="muted small">
          Forecast version {detail.projectionRevision}. Data from {formatStampShort(detail.asOf)}.
          {detail.reviewState === 'proposal_pending' ? ' A supplier reply is waiting for review.' : ''}
        </p>
        <div className="next-step">
          <p>{next.text}</p>
          {next.action && (
            <button type="button" className="btn primary" onClick={goToNext}>
              {next.text.startsWith('Done') ? 'Show the result' : 'Go to this step'}
            </button>
          )}
        </div>
      </header>

      {detail.retired && (
        <div className="notice notice-error" role="alert">
          This part is no longer in the current forecast, so changes are refused. Reload plant data on <a href="#/">the home page</a> and open the current part.
        </div>
      )}
      {detail.unavailableReason && (
        <div className="notice notice-error" role="alert">
          No forecast is possible for this part: {detail.unavailableReason}. Shortage figures are withheld.
        </div>
      )}

      <section className="board-section" aria-labelledby="board-title">
        <div className="board-head">
          <h2 id="board-title">Stock at the end of each day</h2>
          {detail.working && detail.comparison && !sameViews && (
            <div className="segmented" role="group" aria-label="Which forecast to show">
              <button type="button" aria-pressed={!showingLate} onClick={() => setScenario('working')}>
                With booked deliveries
              </button>
              <button type="button" aria-pressed={showingLate} onClick={() => setScenario('late')}>
                {lateLabel}
              </button>
            </div>
          )}
        </div>
        {forecast ? (
          <>
            <WeekBoard forecast={forecast} max={max} label={showingLate ? lateLabel : 'With booked deliveries'} unconfirmedDays={unconfirmedDays} />
            <p className="board-note">
              {sameViews
                ? 'No unconfirmed deliveries, so both views match.'
                : showingLate
                ? 'This board leaves out deliveries nobody has confirmed. The supplier’s reply decides whether it or the other board is real.'
                : forecast.deficitUnits > 0
                  ? `Short ${formatNumber(forecast.deficitUnits)} from ${formatDayLong(forecast.firstShortDay)}.`
                  : 'Every day is covered if the booked deliveries arrive.'}{' '}
              {comparisonShort && !showingLate && !sameViews && detail.comparison && (
                <button type="button" className="link-btn" onClick={() => setScenario('late')}>
                  Show the late case: short {formatNumber(detail.comparison.deficitUnits)} on {formatDayLong(detail.comparison.firstShortDay)}
                </button>
              )}
            </p>
            <p className="board-note muted small">
              Starting stock: {forecast.stockBasis}.
            </p>
            <p className="board-note source-links">
              <SourceLink ids={forecast.stockEvidenceIds} title="Starting stock" label="Source for starting stock" />
              <SourceLink ids={forecast.demandEvidenceIds} title="Daily use" label="Source for daily use" />
            </p>
          </>
        ) : (
          <p className="muted">There is no forecast for this part.</p>
        )}
      </section>

      <section className="steps-section" aria-labelledby="steps-title">
        <h2 id="steps-title">What to do next</h2>
        <NoticeBanner notice={notice?.scope === 'steps' ? notice : null} />
        <Stepper detail={detail} mode={mode} busy={busy} perform={perform} reload={load} applyCase={setDetail} evidenceById={evidenceById} />
      </section>

      {detail.conflicts.length > 0 && (
        <section className="conflict-section" aria-labelledby="conflict-heading">
          <h2 id="conflict-heading" className="sr-only">
            Sources disagree
          </h2>
          <NoticeBanner notice={notice?.scope === 'conflict' ? notice : null} />
          <ConflictsSection detail={detail} busy={busy} perform={perform} applyCase={setDetail} evidenceById={evidenceById} />
        </section>
      )}

      {supply && <SupplyBar supply={supply} actions={supplyActions([detail])} mail={mail} heading="Supply by day" />}

      <ShipmentRails detail={detail} />

      <Details detail={detail} evidenceById={evidenceById} />
    </SourcesProvider>
  );
}
