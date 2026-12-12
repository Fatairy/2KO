import { useState } from 'react';
import { api, ApiError, WriteCancelled, type CaseDetail, type CaseList, type CaseSummary, type Mode, type RefreshSource } from './api';
import { CasePage } from './CasePage';
import { NoticeBanner, type NoticeState } from './components';
import { describeError, formatNumber, formatStampShort, partName, riskLabel } from './format';
import { useWriter } from './operatorToken';
import { QueueStrip } from './weekboard';

interface LineBoardProps {
  list: CaseList | null;
  listError: string | null;
  mode: Mode | null;
  onListChanged: () => Promise<void>;
  /** The part opened from the route; without one the first part at risk opens. */
  caseId: string | null;
  /** Every part's detail, loaded once by the shell for all pages. */
  details: Map<string, CaseDetail>;
}

const SOURCE_LABEL: Record<RefreshSource, string> = {
  local: 'Reload plant data',
  portal: 'Refresh from portal',
};

/** Reload buttons and their outcome, shared by the queue header. */
function useRefresh(list: CaseList | null, onListChanged: () => Promise<void>) {
  const write = useWriter();
  const [busy, setBusy] = useState<RefreshSource | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);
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
      if (err instanceof WriteCancelled) setNotice({ tone: 'error', text: err.message });
      else if (err instanceof ApiError && err.status === 409) setNotice({ tone: 'error', text: `${err.message}. A reload is already running. Wait for it to finish, then try again.` });
      else setNotice({ tone: 'error', text: describeError(err) });
    } finally {
      setBusy(null);
    }
  };
  return { busy, notice, refresh };
}

/** Raj's line board: every part with its week strip on the left, the open part on the right. */
export function LineBoard({ list, listError, mode, onListChanged, caseId, details }: LineBoardProps) {
  const { busy, notice, refresh } = useRefresh(list, onListChanged);
  const cases = list?.cases ?? [];
  const attention = cases.filter((c) => c.risk !== 'clear' || c.reviewState !== 'none');
  const covered = cases.filter((c) => !attention.includes(c));
  const selected = caseId ?? attention[0]?.id ?? cases[0]?.id ?? null;
  const noData = list !== null && cases.length === 0;
  const last = list?.lastRefresh ?? null;
  const reload = (
    <div className="queue-actions">
      <button type="button" className={`btn small-btn${noData ? ' primary' : ''}`} disabled={busy !== null} aria-busy={busy === 'local'} onClick={() => void refresh('local')}>
        {busy === 'local' ? 'Reloading…' : SOURCE_LABEL.local}
      </button>
      {mode === 'live' && (
        <button type="button" className="btn small-btn" disabled={busy !== null} aria-busy={busy === 'portal'} onClick={() => void refresh('portal')}>
          {busy === 'portal' ? 'Refreshing…' : SOURCE_LABEL.portal}
        </button>
      )}
    </div>
  );

  return (
    <div className="lineboard">
      <section className="panel queue" aria-labelledby="queue-title">
        <header className="panel-head queue-head">
          <h2 id="queue-title">
            {list === null
              ? 'Parts'
              : attention.length === 0
                ? 'Nothing needs you this week'
                : `${attention.length} ${attention.length === 1 ? 'part needs' : 'parts need'} you`}
          </h2>
          {reload}
        </header>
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
        {!list && !listError && (
          <ul className="queue-list" aria-busy="true" aria-label="Loading parts">
            {[0, 1, 2, 3].map((n) => (
              <li key={n} className="queue-skeleton" aria-hidden="true">
                <span />
                <span />
              </li>
            ))}
          </ul>
        )}
        {noData && (
          <div className="empty">
            <p className="empty-title">No plant data yet</p>
            <p className="muted">Reload plant data to see which parts run short this week.</p>
          </div>
        )}
        {cases.length > 0 && (
          <>
            <ul className="queue-list" aria-label="Parts that need attention">
              {attention.map((c) => (
                <QueueItem key={c.id} summary={c} detail={details.get(c.id) ?? null} selected={c.id === selected} />
              ))}
            </ul>
            {covered.length > 0 && (
              <details className="queue-more" open={covered.some((c) => c.id === selected) || undefined}>
                <summary className="queue-group">Covered all week · {covered.length}</summary>
                <ul className="queue-list" aria-label="Parts covered all week">
                  {covered.map((c) => (
                    <QueueItem key={c.id} summary={c} detail={details.get(c.id) ?? null} selected={c.id === selected} />
                  ))}
                </ul>
              </details>
            )}
            <p className="queue-foot muted small">{list?.asOf ? `Forecast from ${formatStampShort(list.asOf)}` : ''}</p>
          </>
        )}
      </section>
      <div className="case-col">
        {selected ? (
          <CasePage key={selected} caseId={selected} mode={mode} onChanged={() => void onListChanged()} />
        ) : (
          list && (
            <div className="panel empty">
              <p className="empty-title">Open a part</p>
              <p className="muted">Each part shows its week, what to do next and the source of every number.</p>
            </div>
          )
        )}
      </div>
    </div>
  );
}

function QueueItem({ summary: c, detail, selected }: { summary: CaseSummary; detail: CaseDetail | null; selected: boolean }) {
  const href = `#/cases/${encodeURIComponent(c.id)}`;
  // A part that is only short if deliveries are late shows that week, so its strip matches the figure.
  const forecast = c.risk === 'conditional' ? detail?.comparison ?? null : detail?.working ?? detail?.comparison ?? null;
  const openConflicts = detail?.conflicts.filter((x) => x.status === 'open').length ?? 0;
  let figure: { text: string; tone: string };
  if (c.risk === 'shortage' || c.risk === 'conditional') figure = { text: `−${formatNumber(c.deficitUnits)}`, tone: 'is-short' };
  else if (c.reviewState === 'conflict_open' || openConflicts > 0) figure = { text: 'sources disagree', tone: 'is-warn' };
  else if (c.reviewState === 'proposal_pending') figure = { text: 'reply to review', tone: 'is-act' };
  else if (c.risk === 'unavailable') figure = { text: 'no forecast', tone: 'is-warn' };
  else figure = { text: 'covered', tone: 'is-ok' };
  return (
    <li>
      <a className={`queue-item${selected ? ' is-selected' : ''}`} href={href} aria-current={selected ? 'page' : undefined}>
        <span className="queue-row">
          <span className="queue-name">{partName(c)}</span>
          <span className={`queue-figure ${figure.tone}`}>{figure.text}</span>
        </span>
        {forecast ? <QueueStrip forecast={forecast} /> : <span className="strip strip-empty" aria-hidden="true" />}
        <span className="sr-only">
          {riskLabel(c.risk)}. {c.materialId}.
        </span>
      </a>
    </li>
  );
}
