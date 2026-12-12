import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ApiError, api, WriteCancelled, type CaseDetail, type Mode } from './api';
import { Badge, Disclosure, NoticeBanner, SourceLink, SourcesProvider, type NoticeState, type Perform } from './components';
import { ConflictsSection } from './conflicts';
import { Details } from './details';
import { describeError, errorText, formatDayShort, formatNumber, formatStampShort, partName, riskLabel } from './format';
import { useWriter } from './operatorToken';
import { ShipmentRails } from './rails';
import { nextStepLine, Stepper } from './steps';
import { riskSentence } from './story';
import { StockGraph } from './StockGraph';
import { SupplyBar } from './timeline/SupplyBar';
import { supplyActions, useMailState, useSupplyOf } from './timeline/SupplyWidget';
import { ClaimConflictsFor } from './claimConflicts';

interface CasePageProps {
  caseId: string;
  mode: Mode | null;
  showActions: boolean;
  /** Called after a write succeeds, so the parts queue can show the new state. */
  onChanged?: () => void;
}

type Scenario = 'working' | 'late';
type ActionView = 'supplier' | 'shipment';
type ScopedNotice = NoticeState & { scope: 'steps' | 'conflict' };

export function CasePage({ caseId, mode, showActions, onChanged }: CasePageProps) {
  const write = useWriter();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<ScopedNotice | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [scenario, setScenario] = useState<Scenario>('working');
  const [actionView, setActionView] = useState<ActionView | null>(null);
  const actionsRef = useRef<HTMLElement>(null);
  const actionsTitle = useRef<HTMLHeadingElement>(null);
  const actionLink = useRef<HTMLAnchorElement>(null);
  const wasShowingActions = useRef(false);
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
      const target = actionsRef.current?.querySelector<HTMLElement>('[data-step-focus]');
      if (showActions && target && !target.closest('[hidden]')) target.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [detail, showActions]);

  useEffect(() => {
    if (busy !== null || notice?.tone !== 'error' || !showActions) return;
    const alert = actionsRef.current?.querySelector<HTMLElement>('.notice-slot[role="alert"]');
    if (!alert?.closest('[hidden]')) alert?.focus();
  }, [busy, notice, showActions]);

  const loaded = detail !== null;
  useEffect(() => {
    if (!loaded) return;
    if (showActions) actionsTitle.current?.focus();
    else if (wasShowingActions.current) actionLink.current?.focus();
    wasShowingActions.current = showActions;
  }, [loaded, showActions]);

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
  const evidenceById = useMemo(() => new Map([...(supply?.evidence ?? []), ...(detail?.evidence ?? [])].map(e => [e.id, e])), [detail, supply]);
  const unconfirmedDays = useMemo(() => new Set((supply?.days ?? []).filter(d => d.state === 'unconfirmed').map(d => d.day)), [supply]);

  if (!detail) {
    return loadError ? (
      <div className="notice notice-error" role="alert">
        <p>{loadError}</p>
        <div className="actions">
          <button type="button" className="btn" onClick={() => void load()}>
            Try again
          </button>
          <a className="btn" href="#/parts">
            Back to all parts
          </a>
        </div>
      </div>
    ) : (
      <p role="status">Loading the part…</p>
    );
  }

  const sameViews =
    detail.working !== null &&
    detail.comparison !== null &&
    detail.working.days.length === detail.comparison.days.length &&
    detail.working.days.every((d, i) => d.closing === detail.comparison!.days[i].closing && d.unmet === detail.comparison!.days[i].unmet);
  const supplier = nextStepLine(detail, mode);
  const openConflict = detail.conflicts.find((c) => c.status === 'open');
  const hasShipmentReview = detail.conflicts.length > 0;
  const hasSupplierWorkflow = supplier.action || detail.drafts.length > 0 || detail.recordedSends.length > 0 || detail.proposals.length > 0;
  const hasActions = hasSupplierWorkflow || hasShipmentReview;
  const nextAction = openConflict
    ? `Review conflicting statuses for ${openConflict.shipmentId ?? 'this shipment'}.`
    : hasShipmentReview && !hasSupplierWorkflow ? 'Shipment status reviewed.' : supplier.text;
  const currentActionView = hasShipmentReview && (!hasSupplierWorkflow || (actionView ?? (openConflict ? 'shipment' : 'supplier')) === 'shipment')
    ? 'shipment' : 'supplier';
  const forecast = scenario === 'late' && detail.comparison && !sameViews ? detail.comparison : detail.working ?? detail.comparison;
  const showingLate = forecast !== null && forecast === detail.comparison && detail.working !== null;
  const differentShortage = forecast && forecast.deficitUnits > 0
    && (forecast.deficitUnits !== detail.deficitUnits || forecast.firstShortDay !== detail.firstShortDay);
  const comparison = sameViews || !detail.working ? null : showingLate ? detail.working : detail.comparison;
  const riskTone = detail.risk === 'shortage' ? 'risk' : detail.risk === 'clear' ? 'ok' : 'warn';
  const booked = detail.risk === 'conditional'
    ? detail.allocations.find((a) => (a.status === 'credited' || a.status === 'unconfirmed') && a.evidenceIds.length > 0)
    : undefined;
  const part = partName(detail);
  const encodedCaseId = encodeURIComponent(detail.id);
  const retiredNotice = detail.retired && (
    <div className="notice notice-error" role="alert">
      This part is no longer in the current forecast, so changes are refused. Reload plant data in <a href="#/parts">Parts</a> and open the current part.
    </div>
  );

  const overview = (
    <SourcesProvider evidence={evidenceById}>
      <header className="case-header">
        <div className="case-title-row">
          <h1>{part}</h1>
          <div className="badges">
            <Badge tone={riskTone}>{riskLabel(detail.risk)}</Badge>
            {mode === 'replay' && <Badge tone="replay">Demo mode</Badge>}
          </div>
        </div>
        {part !== detail.materialId && <p className="case-where">{detail.materialId}</p>}
        <p className="case-story">{riskSentence(detail, detail)}</p>
        {hasActions && (
          <div className="next-step">
            <p>{nextAction}</p>
            <a className="btn primary" href={`#/actions/${encodedCaseId}`} ref={actionLink}>
              What to do next
            </a>
          </div>
        )}
      </header>

      {retiredNotice}

      {forecast && (
        <section className="board-section" aria-labelledby="board-title">
          <div className="board-head">
            <h2 id="board-title">Daily stock forecast</h2>
            {detail.working && detail.comparison && !sameViews && (
              <div className="segmented" role="group" aria-label="Which forecast to show">
                <button type="button" aria-pressed={!showingLate} onClick={() => setScenario('working')}>
                  Booked deliveries
                </button>
                <button type="button" aria-pressed={showingLate} onClick={() => setScenario('late')}>
                  Late deliveries
                </button>
              </div>
            )}
          </div>
          <StockGraph key={detail.id} forecast={forecast} comparison={comparison} showingLate={showingLate} unconfirmedDays={unconfirmedDays} />
          {differentShortage && (
            <p className="board-note">
              {formatNumber(forecast.deficitUnits)} short{forecast.firstShortDay && ` from ${formatDayShort(forecast.firstShortDay)}`}.
            </p>
          )}
          <Disclosure title="Forecast details">
            <p className="small muted">Stock basis: {forecast.stockBasis}.</p>
            {(forecast.stockEvidenceIds?.length || forecast.demandEvidenceIds?.length || booked) && (
              <div className="source-links small" role="group" aria-label="Forecast sources">
                <span className="muted" aria-hidden="true">Sources:</span>
                <SourceLink ids={forecast.stockEvidenceIds} title="Starting stock" label="Starting stock" />
                <SourceLink ids={forecast.demandEvidenceIds} title="Daily use" label="Daily use" />
                {booked && <SourceLink ids={booked.evidenceIds} title={`Booked delivery: ${booked.shipmentId ?? booked.poLineId}`} label="Booked delivery" />}
              </div>
            )}
            <p className="small muted">
              Forecast version {detail.projectionRevision}
              {detail.asOf !== detail.snapshotAsOf && ` · Data from ${formatStampShort(detail.asOf)}`}
            </p>
          </Disclosure>
        </section>
      )}

      <ClaimConflictsFor materialId={detail.materialId} caseId={detail.id}
        skipShipments={detail.conflicts.flatMap(c => c.shipmentId ? [c.shipmentId] : [])} />
      {supply && <SupplyBar supply={supply} actions={supplyActions([detail])} mail={mail} heading="Supply by day" />}
      <ShipmentRails detail={detail} />

      <Details detail={detail} evidenceById={evidenceById} />
    </SourcesProvider>
  );

  return (
    <>
      <div hidden={showActions}>{overview}</div>
      <section className="part-actions-screen" hidden={!showActions} ref={actionsRef} aria-labelledby="part-actions-title">
        <header className="case-header part-actions-head">
          <div>
            <h1 id="part-actions-title" ref={actionsTitle} tabIndex={-1}>What to do next</h1>
            <p className="muted small">{part}{part !== detail.materialId && ` · ${detail.materialId}`}</p>
          </div>
          <a className="btn" href={`#/cases/${encodedCaseId}`}>Back to part</a>
        </header>
        {retiredNotice}
        {hasSupplierWorkflow && hasShipmentReview && (
          <div className="segmented part-action-views" role="group" aria-label="Action type">
            <button type="button" aria-pressed={currentActionView === 'supplier'} onClick={() => setActionView('supplier')}>Supplier follow-up</button>
            <button type="button" aria-pressed={currentActionView === 'shipment'} onClick={() => setActionView('shipment')}>Shipment status</button>
          </div>
        )}
        {hasSupplierWorkflow && (
          <div hidden={currentActionView !== 'supplier'}>
            <SourcesProvider evidence={evidenceById}>
              <NoticeBanner notice={notice?.scope === 'steps' ? notice : null} />
              <Stepper detail={detail} mode={mode} busy={busy} perform={perform} reload={load} applyCase={setDetail} evidenceById={evidenceById} visible={showActions && currentActionView === 'supplier'} />
            </SourcesProvider>
          </div>
        )}
        {hasShipmentReview && (
          <div hidden={currentActionView !== 'shipment'}>
            <SourcesProvider evidence={evidenceById}>
              <NoticeBanner notice={notice?.scope === 'conflict' ? notice : null} />
              <ConflictsSection detail={detail} busy={busy} perform={perform} applyCase={setDetail} evidenceById={evidenceById} />
            </SourcesProvider>
          </div>
        )}
        {!hasActions && (
          <div className="panel empty">
            <p className="empty-title">Nothing to do now</p>
          </div>
        )}
      </section>
    </>
  );
}
