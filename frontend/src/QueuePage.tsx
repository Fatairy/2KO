import { useState } from 'react';
import { api, ApiError, WriteCancelled, type CaseList, type CaseSummary, type Mode, type RefreshSource } from './api';
import { Badge, Field, NoticeBanner, Section, type NoticeState } from './components';
import { errorText, formatDay, formatEta, formatNumber, formatStamp, reviewLabel, riskLabel } from './format';
import { useWriter } from './operatorToken';

interface QueuePageProps {
  list: CaseList | null;
  listError: string | null;
  mode: Mode | null;
  onListChanged: () => Promise<void>;
}

const SOURCE_LABEL: Record<RefreshSource, string> = {
  local: 'Reload local files',
  portal: 'Refresh from portal',
};

export function QueuePage({ list, listError, mode, onListChanged }: QueuePageProps) {
  const write = useWriter();
  const [busy, setBusy] = useState<RefreshSource | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);

  const refresh = async (source: RefreshSource) => {
    setBusy(source);
    setNotice(null);
    try {
      const result = await write((token) => api.refresh(source, token));
      const outcome = result.lastRefresh?.result;
      if (outcome === 'updated') {
        const count = result.changedCaseIds.length;
        setNotice({ tone: 'ok', text: `Updated. ${count} case${count === 1 ? '' : 's'} changed in the new snapshot.` });
      } else if (outcome === 'unchanged') {
        setNotice({ tone: 'ok', text: 'Unchanged. The files match the active snapshot, so nothing was recalculated.' });
      } else if (outcome === 'failed') {
        const code = result.lastRefresh?.errorCode ?? 'unknown_error';
        setNotice({ tone: 'error', text: `Refresh failed (${code}). The previous forecast is still shown and nothing was replaced.` });
      }
      await onListChanged();
    } catch (err) {
      if (err instanceof WriteCancelled) {
        setNotice({ tone: 'error', text: err.message });
      } else if (err instanceof ApiError && err.status === 409) {
        setNotice({ tone: 'error', text: `${err.message} Wait for the running import to finish, then try again.` });
      } else if (err instanceof ApiError) {
        setNotice({ tone: 'error', text: `${err.message} (${err.code}, HTTP ${err.status})` });
      } else {
        setNotice({ tone: 'error', text: errorText(err) });
      }
    } finally {
      setBusy(null);
    }
  };

  const last = list?.lastRefresh ?? null;

  return (
    <>
      <header className="page-head">
        <h1>Shortage radar</h1>
        <p className="lede">Carton supply for the current week, with the day stock goes short and the evidence behind each figure.</p>
      </header>

      <Section id="refresh-title" title="Forecast snapshot">
        <dl className="facts">
          <Field label="Forecast as of">{list?.asOf ? formatStamp(list.asOf) : 'No forecast yet. Reload local files to import the snapshot.'}</Field>
          <Field label="Last successful refresh">{last?.lastSuccessfulAt ? formatStamp(last.lastSuccessfulAt) : 'None yet'}</Field>
          <Field label="Last attempt">
            {last ? (
              <>
                {last.result}
                {last.errorCode ? ` (${last.errorCode})` : ''}, {formatStamp(last.attemptedAt)}, from {last.source}
              </>
            ) : (
              'No refresh attempt yet'
            )}
          </Field>
        </dl>
        <div className="actions">
          <button type="button" className="btn primary" disabled={busy !== null} aria-busy={busy === 'local'} onClick={() => void refresh('local')}>
            {busy === 'local' ? 'Reloading local files…' : SOURCE_LABEL.local}
          </button>
          {mode === 'live' && (
            <button type="button" className="btn" disabled={busy !== null} aria-busy={busy === 'portal'} onClick={() => void refresh('portal')}>
              {busy === 'portal' ? 'Refreshing from portal…' : SOURCE_LABEL.portal}
            </button>
          )}
        </div>
        <NoticeBanner notice={notice} />
        {busy !== null && <p className="muted small" role="status">A refresh is running. The current forecast stays visible until it succeeds.</p>}
      </Section>

      <section aria-labelledby="queue-title">
        <h2 id="queue-title">Cases</h2>
        {listError && (
          <div className="notice notice-error" role="alert">
            Could not load the cases: {listError}
          </div>
        )}
        {list && list.cases.length === 0 && (
          <p className="muted">No cases yet. Reload local files to import the snapshot.</p>
        )}
        {list && list.cases.length > 0 && (
          <ol className="case-list">
            {list.cases.map((c) => (
              <CaseCard key={c.id} summary={c} />
            ))}
          </ol>
        )}
        {!list && !listError && <p role="status">Loading cases…</p>}
      </section>
    </>
  );
}

function CaseCard({ summary: c }: { summary: CaseSummary }) {
  const href = `#/cases/${encodeURIComponent(c.id)}`;
  const unavailable = c.risk === 'unavailable';
  return (
    <li className="case-card">
      <div className="card-head">
        <h3>
          <a href={href}>
            {c.materialId} at {c.plant}
          </a>
        </h3>
        <Badge tone={c.risk === 'clear' ? 'ok' : c.risk === 'unavailable' ? 'warn' : 'risk'}>Risk: {riskLabel(c.risk)}</Badge>
      </div>
      {c.riskScenario && <p className="small">{c.riskScenario}</p>}
      {unavailable && c.unavailableReason && <p className="warn-text">Unavailable: {c.unavailableReason}</p>}
      <dl className="facts compact">
        <Field label="First unmet day">{c.firstShortDay ? formatDay(c.firstShortDay) : unavailable ? 'Not available' : 'None'}</Field>
        <Field label="Deficit">{c.deficitUnits === null ? '-' : `${formatNumber(c.deficitUnits)} units`}</Field>
        <Field label="Next dock arrival">{c.nextDockEta ? formatEta(c.nextDockEta) : 'None booked'}</Field>
        <Field label="Affected PO lines">{c.affectedLines.length ? c.affectedLines.join(', ') : 'None'}</Field>
        <Field label="Review">{reviewLabel(c.reviewState)}</Field>
      </dl>
      <p className="small">
        <a href={href}>Open case</a>
      </p>
    </li>
  );
}
