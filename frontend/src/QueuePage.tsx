import { useEffect, useMemo, useState } from 'react';
import { api, ApiError, WriteCancelled, type CaseDetail, type CaseList, type CaseSummary, type Mode, type RefreshSource } from './api';
import { Badge, Disclosure, NoticeBanner, TableScroll, type NoticeState } from './components';
import { describeError, formatDayShort, formatNumber, formatStampShort, partName, plantName, riskLabel, weekOfCaseId } from './format';
import { useWriter } from './operatorToken';
import { riskSentence } from './story';
import { boardMax, MiniBoard } from './weekboard';

interface QueuePageProps {
  list: CaseList | null;
  listError: string | null;
  mode: Mode | null;
  onListChanged: () => Promise<void>;
}

const SOURCE_LABEL: Record<RefreshSource, string> = {
  local: 'Reload plant data',
  portal: 'Refresh from portal',
};

/** Loads each part's detail once per revision so the home page can draw boards and Friday stock. */
function useDetails(list: CaseList | null): Map<string, CaseDetail> {
  const [details, setDetails] = useState<Map<string, CaseDetail>>(new Map());
  const key = list ? list.cases.map((c) => `${c.id}:${c.revision}:${c.reviewState}:${list.snapshotId}`).join('|') : '';
  useEffect(() => {
    if (!list) return;
    let live = true;
    void Promise.allSettled(list.cases.map((c) => api.getCase(c.id))).then((results) => {
      if (!live) return;
      const next = new Map<string, CaseDetail>();
      for (const r of results) if (r.status === 'fulfilled') next.set(r.value.id, r.value);
      setDetails(next);
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return details;
}

export function QueuePage({ list, listError, mode, onListChanged }: QueuePageProps) {
  const write = useWriter();
  const [busy, setBusy] = useState<RefreshSource | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);
  const details = useDetails(list);

  const refresh = async (source: RefreshSource) => {
    setBusy(source);
    setNotice(null);
    const hadSnapshot = list?.snapshotId != null;
    try {
      const result = await write((token) => api.refresh(source, token));
      const outcome = result.lastRefresh?.result;
      if (outcome === 'updated') {
        const count = result.changedCaseIds.length;
        setNotice({ tone: 'ok', text: hadSnapshot ? `Plant data reloaded: ${count} ${count === 1 ? 'part' : 'parts'} changed` : `Plant data loaded: ${count} ${count === 1 ? 'part' : 'parts'}` });
      } else if (outcome === 'unchanged') {
        setNotice({ tone: 'ok', text: 'Nothing new. The files match the forecast you already have' });
      } else if (outcome === 'failed') {
        const code = result.lastRefresh?.errorCode ?? 'unknown_error';
        setNotice({ tone: 'error', text: `The reload failed (${code}). The earlier forecast is still shown and nothing was replaced.` });
      }
      await onListChanged();
    } catch (err) {
      if (err instanceof WriteCancelled) {
        setNotice({ tone: 'error', text: err.message });
      } else if (err instanceof ApiError && err.status === 409) {
        setNotice({ tone: 'error', text: `${err.message}. A reload is already running. Wait for it to finish, then try again.` });
      } else {
        setNotice({ tone: 'error', text: describeError(err) });
      }
    } finally {
      setBusy(null);
    }
  };

  const cases = list?.cases ?? [];
  const attention = cases.filter((c) => c.risk !== 'clear');
  const covered = cases.filter((c) => c.risk === 'clear');
  const reviewRows = cases.filter((c) => c.reviewState !== 'none');
  const last = list?.lastRefresh ?? null;

  const week = useMemo(() => {
    const first = cases[0];
    if (!first) return null;
    const days = details.get(first.id)?.working?.days ?? details.get(first.id)?.comparison?.days ?? [];
    const n = weekOfCaseId(first.id);
    if (days.length === 0) return n ? `week ${n}` : null;
    const from = formatDayShort(days[0].date).split(' ');
    const to = formatDayShort(days[days.length - 1].date).split(' ');
    return `${n ? `week ${n}, ` : ''}${from[1]} ${from[2] !== to[2] ? `${from[2]} ` : ''}to ${to[1]} ${to[2]}`;
  }, [cases, details]);

  const plant = cases[0] ? plantName(cases[0].plant) : 'Hamburg plant';
  const noData = list !== null && list.cases.length === 0;

  return (
    <>
      <header className="page-head">
        <h1>This week at {plant.replace(/ plant$/, '')}</h1>
        {week && <p className="lede">{plant}, {week}</p>}
      </header>

      <section className="freshness" aria-label="Data freshness">
        <p>
          {list?.asOf ? (
            <>
              Forecast from <strong>{formatStampShort(list.asOf)}</strong>
              {last?.lastSuccessfulAt ? `. Reloaded ${formatStampShort(last.lastSuccessfulAt)}.` : '.'}
            </>
          ) : list ? (
            'No plant data has been loaded yet.'
          ) : (
            'Loading the forecast…'
          )}
        </p>
        <div className="actions">
          <button type="button" className={`btn${noData ? ' primary' : ''}`} disabled={busy !== null} aria-busy={busy === 'local'} onClick={() => void refresh('local')}>
            {busy === 'local' ? 'Reloading…' : SOURCE_LABEL.local}
          </button>
          {mode === 'live' && (
            <button type="button" className="btn" disabled={busy !== null} aria-busy={busy === 'portal'} onClick={() => void refresh('portal')}>
              {busy === 'portal' ? 'Refreshing…' : SOURCE_LABEL.portal}
            </button>
          )}
        </div>
      </section>
      <NoticeBanner notice={notice} />
      {last && last.result === 'failed' && !notice && (
        <div className="notice notice-error" role="status">
          The last reload failed{last.errorCode ? ` (${last.errorCode})` : ''}. The earlier forecast is still shown.
        </div>
      )}

      {listError && (
        <div className="notice notice-error" role="alert">
          The parts could not be loaded: {listError} Check that the backend is running, then reload the page.
        </div>
      )}
      {!list && !listError && <p role="status">Loading the parts…</p>}
      {noData && (
        <div className="empty">
          <h2>No plant data yet</h2>
          <p>Reload plant data to see this week’s risks.</p>
        </div>
      )}

      {list && cases.length > 0 && (
        <>
          <section aria-labelledby="attention-title">
            <h2 id="attention-title">
              {attention.length === 0 ? 'Nothing is short this week' : `${attention.length} ${attention.length === 1 ? 'part needs' : 'parts need'} attention this week`}
            </h2>
            {attention.length > 0 && (
              <ul className="attention-list">
                {attention.map((c) => (
                  <AttentionRow key={c.id} summary={c} detail={details.get(c.id) ?? null} />
                ))}
              </ul>
            )}
          </section>

          {reviewRows.length > 0 && (
            <ul className="review-list" aria-label="Open reviews">
              {reviewRows.map((c) => (
                <ReviewRow key={c.id} summary={c} detail={details.get(c.id) ?? null} />
              ))}
            </ul>
          )}

          {covered.length > 0 && (
            <Disclosure title={`${covered.length} ${covered.length === 1 ? 'part is' : 'parts are'} covered all week`} hint="Friday stock and next dock arrival">
              <TableScroll label="Covered parts">
                <table className="data-table">
                  <caption className="sr-only">Parts that are covered all week</caption>
                  <thead>
                    <tr>
                      <th scope="col">Part</th>
                      <th scope="col" className="num">Left on Friday</th>
                      <th scope="col">Next dock arrival</th>
                    </tr>
                  </thead>
                  <tbody>
                    {covered.map((c) => {
                      const days = details.get(c.id)?.working?.days;
                      const friday = days?.[days.length - 1];
                      return (
                        <tr key={c.id}>
                          <th scope="row">
                            <a href={`#/cases/${encodeURIComponent(c.id)}`}>{partName(c)}</a>
                            <span className="muted small"> {c.materialId}</span>
                          </th>
                          <td className="num">{friday ? formatNumber(friday.closing) : '-'}</td>
                          <td>{c.nextDockEta ? formatStampShort(c.nextDockEta) : 'None booked'}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </TableScroll>
            </Disclosure>
          )}
        </>
      )}
    </>
  );
}

function AttentionRow({ summary: c, detail }: { summary: CaseSummary; detail: CaseDetail | null }) {
  const href = `#/cases/${encodeURIComponent(c.id)}`;
  // Show the late case when the risk only appears if deliveries are late; otherwise the working forecast is the short one.
  const forecast = c.risk === 'conditional' ? detail?.comparison ?? null : detail?.working ?? detail?.comparison ?? null;
  const max = detail ? boardMax(detail.working, detail.comparison) : 1;
  const tone = c.risk === 'shortage' ? 'risk' : 'warn';
  return (
    <li className="attention">
      <div className="attention-main">
        <h3>
          <a href={href}>{partName(c)}</a> <span className="part-id">{c.materialId}</span>
        </h3>
        <p className="attention-story">{riskSentence(c, detail)}</p>
        {c.unavailableReason && c.risk === 'unavailable' && <p className="muted small">Missing: {c.unavailableReason}</p>}
        {forecast && (
          <div className="mini-wrap">
            <MiniBoard forecast={forecast} max={max} label={c.risk === 'conditional' ? 'Week if the booked delivery is late' : 'Week forecast'} />
            {c.risk === 'conditional' && <p className="muted small">The week if the booked delivery is late</p>}
          </div>
        )}
      </div>
      <div className="attention-side">
        <Badge tone={tone}>{riskLabel(c.risk)}</Badge>
        <a className="btn primary" href={href} aria-label={`Open ${partName(c)}`}>
          Open
        </a>
      </div>
    </li>
  );
}

function ReviewRow({ summary: c, detail }: { summary: CaseSummary; detail: CaseDetail | null }) {
  const href = `#/cases/${encodeURIComponent(c.id)}`;
  const open = detail ? detail.conflicts.filter((x) => x.status === 'open').length : null;
  const text =
    c.reviewState === 'conflict_open'
      ? open === null
        ? `Two sources disagree about a shipment (${partName(c)})`
        : `Two sources disagree about ${open} ${open === 1 ? 'shipment' : 'shipments'} (${partName(c)})`
      : `A supplier reply is waiting for review (${partName(c)})`;
  return (
    <li className="review-row">
      <span>{text}</span>
      <a className="btn" href={href} aria-label={`Open ${partName(c)}`}>
        Open
      </a>
    </li>
  );
}
