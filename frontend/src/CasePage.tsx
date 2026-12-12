import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError, api, WriteCancelled, type CaseDetail, type Mode } from './api';
import { Badge, Field, NoticeBanner, Section, TableScroll, domId, evidenceAnchor, EvidenceRefs, type NoticeState, type Perform } from './components';
import { ChaseSection } from './chase';
import { ConflictsSection } from './conflicts';
import { ForecastColumn } from './forecast';
import { ProposalsSection } from './proposals';
import {
  claimSourceLabel,
  errorText,
  formatDay,
  formatEta,
  formatNumber,
  formatStamp,
  milestoneTypeLabel,
  reviewLabel,
  riskLabel,
  REPLAY_SEND_TAG,
  allocationStatusLabel,
} from './format';
import { useWriter } from './operatorToken';

interface CasePageProps {
  caseId: string;
  mode: Mode | null;
}

export function CasePage({ caseId, mode }: CasePageProps) {
  const write = useWriter();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setDetail(await api.getCase(caseId));
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof ApiError && err.status === 404 ? `No case found for ${caseId}.` : errorText(err));
    }
  }, [caseId]);

  useEffect(() => {
    setDetail(null);
    setNotice(null);
    void load();
  }, [load]);

  // Every write goes through the token gate. A 409 is shown and the case reloaded; it is never retried silently.
  const perform: Perform = async <T,>(
    key: string,
    action: (token: string) => Promise<T>,
    successText?: string | ((result: T) => string),
  ): Promise<T | undefined> => {
    setBusy(key);
    setNotice(null);
    try {
      const result = await write(action);
      if (successText !== undefined) {
        setNotice({ tone: 'ok', text: typeof successText === 'function' ? successText(result) : successText });
      }
      return result;
    } catch (err) {
      if (err instanceof WriteCancelled) {
        setNotice({ tone: 'error', text: err.message });
      } else if (err instanceof ApiError && err.status === 409) {
        setNotice({ tone: 'error', text: `${err.message} The case has been reloaded from the server. Review the current state before acting again.` });
        void load();
      } else if (err instanceof ApiError) {
        setNotice({ tone: 'error', text: `${err.message} (${err.code}, HTTP ${err.status})` });
      } else {
        setNotice({ tone: 'error', text: errorText(err) });
      }
      return undefined;
    } finally {
      setBusy(null);
    }
  };

  const evidenceById = useMemo(() => new Map((detail?.evidence ?? []).map((e) => [e.id, e])), [detail]);

  if (!detail) {
    return loadError ? (
      <div className="notice notice-error" role="alert">
        <p>{loadError}</p>
        <div className="actions">
          <button type="button" className="btn" onClick={() => void load()}>
            Try again
          </button>
          <a className="btn" href="#/">
            Back to the queue
          </a>
        </div>
      </div>
    ) : (
      <p role="status">Loading case…</p>
    );
  }

  const lastRefresh = detail.lastRefresh;
  const forecastRevisionText = `Projection revision ${detail.projectionRevision}, case revision ${detail.revision}`;

  return (
    <>
      <nav aria-label="Breadcrumb" className="crumbs">
        <a href="#/">All cases</a>
      </nav>

      <header className="case-header">
        <p className="eyebrow">
          {detail.plant} · {detail.materialId}
        </p>
        <h1>Carton shortage case</h1>
        <p className="case-id">
          <span className="sr-only">Case ID: </span>
          <code>{detail.id}</code>
        </p>
        <div className="badges">
          <Badge tone="risk">Risk: {riskLabel(detail.risk)}</Badge>
          {detail.riskScenario && <Badge tone="warn">{detail.riskScenario}</Badge>}
          <Badge>{reviewLabel(detail.reviewState)}</Badge>
          {mode === 'replay' && <Badge tone="replay">REPLAY · simulated sends and fixture replies</Badge>}
        </div>
        <dl className="facts">
          <Field label="First unmet day">{detail.firstShortDay ? formatDay(detail.firstShortDay) : detail.risk === 'unavailable' ? 'Not available' : 'None in the active window'}</Field>
          <Field label="Deficit in window">{detail.deficitUnits === null ? '-' : `${formatNumber(detail.deficitUnits)} units`}</Field>
          <Field label="Next dock arrival">{detail.nextDockEta ? formatEta(detail.nextDockEta) : 'None booked'}</Field>
          <Field label="Affected PO lines">{detail.affectedLines.length ? detail.affectedLines.join(', ') : 'None'}</Field>
          <Field label="Forecast as of">{formatStamp(detail.asOf)}</Field>
          <Field label="Stock cut-off">{formatStamp(detail.stockCutoff)}</Field>
          <Field label="Last refresh">
            {lastRefresh
              ? `${lastRefresh.result}${lastRefresh.errorCode ? ` (${lastRefresh.errorCode})` : ''} at ${formatStamp(lastRefresh.attemptedAt)}`
              : 'No refresh attempt yet'}
          </Field>
        </dl>
        <p className="muted small">{forecastRevisionText}</p>
      </header>

      {detail.unavailableReason && (
        <div className="notice notice-error" role="alert">
          <strong>Unavailable:</strong> {detail.unavailableReason}. Shortage figures are withheld for this case.
        </div>
      )}

      <NoticeBanner notice={notice} />

      <Section id="forecast-title" title="Carton stock forecast" note="Booked deliveries and reviewed decisions are shown next to the delay scenario. Both use the same stock assumption.">
        <div className="forecast-grid">
          <ForecastColumn forecast={detail.working} title="Working projection" unavailable="The working projection is unavailable for this case." />
          <ForecastColumn forecast={detail.comparison} title="Delay scenario" unavailable="The delay scenario is unavailable for this case." />
        </div>
        {detail.priorWorking && (
          <details className="prior">
            <summary>Prior working projection (before the latest accepted decision)</summary>
            <ForecastColumn forecast={detail.priorWorking} title="Prior working projection" />
          </details>
        )}
      </Section>

      <Section id="milestones-title" title="Milestones and allocations" note="Each row keeps its source status, observation time and original locator.">
        <h3>Milestones</h3>
        {detail.milestones.length === 0 ? (
          <p className="muted">No milestones for this material.</p>
        ) : (
          <TableScroll label="Milestones, scrolls sideways on narrow screens">
            <table className="data-table">
              <caption className="sr-only">Milestones and their sources</caption>
              <thead>
                <tr>
                  <th scope="col">Milestone</th>
                  <th scope="col">PO line</th>
                  <th scope="col">Shipment</th>
                  <th scope="col">Date</th>
                  <th scope="col" className="num">Quantity</th>
                  <th scope="col">Status</th>
                  <th scope="col">Source and observation</th>
                  <th scope="col">Evidence</th>
                </tr>
              </thead>
              <tbody>
                {detail.milestones.map((m) => (
                  <tr key={m.id}>
                    <td>
                      {milestoneTypeLabel(m.type)}
                      <div className="muted small">{m.scope.replace('_', ' ')}</div>
                    </td>
                    <td>{m.poLineId ?? 'Not attributed'}</td>
                    <td>{m.shipmentId ?? '-'}</td>
                    <td>
                      {m.date ? formatDay(m.date) : '-'}
                      {m.time ? `, ${m.time}` : ''}
                    </td>
                    <td className="num">{m.quantity === null ? '-' : formatNumber(m.quantity)}</td>
                    <td>{m.status}</td>
                    <td>
                      {claimSourceLabel(m.source)}
                      <div className="muted small">{m.observedAt ? `observed ${formatStamp(m.observedAt)}` : 'observation time unknown'}</div>
                    </td>
                    <td>
                      <EvidenceRefs ids={m.evidenceIds} byId={evidenceById} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}

        <h3>Allocation status and installments</h3>
        {detail.allocations.length === 0 ? (
          <p className="muted">No allocations for this material.</p>
        ) : (
          detail.allocations.map((a) => (
            <article className="card" key={a.id} aria-labelledby={domId('alloc', a.id)}>
              <h4 id={domId('alloc', a.id)}>
                {a.poLineId}
                {a.shipmentId ? ` · ${a.shipmentId}` : ''}
              </h4>
              <dl className="facts compact">
                <Field label="Status">{allocationStatusLabel(a.status)}</Field>
                <Field label="Allocated">{formatNumber(a.quantity)} units</Field>
                <Field label="Unconfirmed">{formatNumber(a.unconfirmedUnits)} units</Field>
                <Field label="Reason">{a.reason}</Field>
              </dl>
              <EvidenceRefs ids={a.evidenceIds} byId={evidenceById} />
              {a.installments.length > 0 && (
                <TableScroll label={`Installments for ${a.poLineId}`}>
                  <table className="data-table">
                    <caption className="sr-only">Installments for {a.poLineId}</caption>
                    <thead>
                      <tr>
                        <th scope="col">Dock ETA</th>
                        <th scope="col">Credited date</th>
                        <th scope="col" className="num">Quantity</th>
                        <th scope="col">Status</th>
                        <th scope="col">Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {a.installments.map((i) => (
                        <tr key={i.id}>
                          <td>{formatEta(i.dockEta)}</td>
                          <td>{i.creditedDate ? formatDay(i.creditedDate) : 'Not credited in this window'}</td>
                          <td className="num">{formatNumber(i.quantity)}</td>
                          <td>{i.status}</td>
                          <td>{i.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </TableScroll>
              )}
            </article>
          ))
        )}
      </Section>

      <Section
        id="chase-title"
        title="Supplier chase"
        note={
          <>
            Drafts are reviewed and approved by a person before anything is sent. Approval sends the exact saved text once.{' '}
            {mode === 'replay' && <Badge tone="replay">{REPLAY_SEND_TAG}</Badge>}
          </>
        }
      >
        <ChaseSection detail={detail} mode={mode} busy={busy} perform={perform} reload={load} />
      </Section>

      <Section id="replies-title" title="Supplier replies" note="A reply changes the working forecast only after a preview and a reviewed acceptance.">
        <ProposalsSection detail={detail} mode={mode} busy={busy} perform={perform} reload={load} applyCase={setDetail} evidenceById={evidenceById} />
      </Section>

      <Section id="conflicts-title" title="Shipment status conflicts" note="Choosing a status records a decision. It does not change credited supply.">
        <ConflictsSection detail={detail} busy={busy} perform={perform} applyCase={setDetail} evidenceById={evidenceById} />
      </Section>

      <Section id="events-title" title="History" note="Each decision records who acted, why, and the projection revision before and after.">
        {detail.events.length === 0 ? (
          <p className="muted">No decisions recorded yet.</p>
        ) : (
          <TableScroll label="History, scrolls sideways on narrow screens">
            <table className="data-table">
              <caption className="sr-only">Audit events for this case</caption>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Event</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Reason</th>
                  <th scope="col">Projection revision</th>
                </tr>
              </thead>
              <tbody>
                {detail.events.map((e) => (
                  <tr key={e.id}>
                    <td>{formatStamp(e.at)}</td>
                    <td>
                      {e.type}
                      <div className="muted small">target {e.targetId}</div>
                    </td>
                    <td>{e.actor}</td>
                    <td>{e.reason}</td>
                    <td>
                      {e.beforeProjectionRevision ?? '-'} → {e.afterProjectionRevision ?? '-'}
                      {e.beforeProjectionRevision !== null && e.beforeProjectionRevision === e.afterProjectionRevision && (
                        <div className="muted small">status only, same revision</div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </Section>

      <Section id="evidence-title" title="Evidence" note="Each entry shows the original locator and the excerpt that supports it.">
        {detail.evidence.length === 0 ? (
          <p className="muted">No evidence rows are linked to this case.</p>
        ) : (
          <ol className="evidence-list">
            {detail.evidence.map((e) => (
              <li key={e.id} id={evidenceAnchor(e.id)} tabIndex={-1}>
                <p>
                  <code className="locator">{e.locator}</code>
                </p>
                <p className="muted small">
                  {e.sourceType} · observed {e.observedAt ? formatStamp(e.observedAt) : 'time unknown'} · origin {e.origin}
                </p>
                <blockquote className="excerpt">{e.excerpt}</blockquote>
              </li>
            ))}
          </ol>
        )}
      </Section>
    </>
  );
}
