import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { api, ApiError, type CaseDetail, type CaseList, type CaseSummary, type Mode, type RefreshSource } from './api';
import { CasePage } from './CasePage';
import { TimelinePage } from './timeline/TimelinePage';
import { NoticeBanner, type NoticeState } from './components';
import { describeError, formatDayShort, formatNumber, formatStampShort, partName } from './format';

interface LineBoardProps {
  list: CaseList | null;
  listError: string | null;
  mode: Mode | null;
  onListChanged: () => Promise<void>;
  /** The part opened from the route; without one the first part at risk opens. */
  caseId: string | null;
  showActions: boolean;
  /** Every part's detail, loaded once by the shell for all pages. */
  details: Map<string, CaseDetail>;
}

const PART_GROUPS = [
  { id: 'risk', label: 'Shortage risk' },
  { id: 'review', label: 'To review' },
  { id: 'unavailable', label: 'No forecast' },
  { id: 'covered', label: 'Covered' },
] as const;

type PartGroup = (typeof PART_GROUPS)[number]['id'];
type PartRow = ReturnType<typeof queueRow>;
type PartSection = (typeof PART_GROUPS)[number] & { rows: PartRow[] };

function queueRow(summary: CaseSummary, detail: CaseDetail | null) {
  const atRisk = summary.risk === 'shortage' || summary.risk === 'conditional';
  const review = summary.reviewState === 'proposal_pending' ? 'Reply to review'
    : summary.reviewState === 'conflict_open' || detail?.conflicts.some((c) => c.status === 'open') ? 'Sources disagree'
    : detail?.drafts.some((d) => d.state === 'draft') ? 'Draft to review'
    : '';
  const group: PartGroup = atRisk ? 'risk' : review ? 'review' : summary.risk === 'unavailable' ? 'unavailable' : 'covered';
  return { summary, name: partName(summary), review, group };
}

function refreshFailure(source: RefreshSource, code: string | null, hasSnapshot: boolean) {
  const reason = source === 'portal' && code === 'unauthorized'
    ? 'The portal rejected the team token. Update ACME_API_KEY in .env and restart the server, or choose Reload local files.'
    : `Reload failed${code ? ` (${code})` : ''}.`;
  return hasSnapshot ? `${reason} Showing the previous forecast.` : reason;
}

/** Reload buttons and their outcome, shared by the queue header. */
function useRefresh(list: CaseList | null, onListChanged: () => Promise<void>) {
  const [busy, setBusy] = useState<RefreshSource | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);
  const refresh = async (source: RefreshSource) => {
    setBusy(source);
    setNotice(null);
    const hadSnapshot = list?.snapshotId != null;
    try {
      const result = await api.refresh(source);
      const outcome = result.lastRefresh?.result;
      if (outcome === 'updated') {
        const count = result.changedCaseIds.length;
        setNotice({ tone: 'ok', text: hadSnapshot ? `Plant data reloaded: ${count} ${count === 1 ? 'part' : 'parts'} changed` : `Plant data loaded: ${count} ${count === 1 ? 'part' : 'parts'}` });
      } else if (outcome === 'unchanged') {
        setNotice({ tone: 'ok', text: 'No changes since the last refresh.' });
      } else if (outcome === 'failed') {
        setNotice({ tone: 'error', text: refreshFailure(source, result.lastRefresh?.errorCode ?? null, hadSnapshot) });
      }
      await onListChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setNotice({ tone: 'error', text: `${err.message}. A reload is already running. Wait for it to finish, then try again.` });
      else setNotice({ tone: 'error', text: describeError(err) });
    } finally {
      setBusy(null);
    }
  };
  return { busy, notice, refresh };
}

/** Raj's line board: choose a part, then inspect its forecast. */
export function LineBoard({ list, listError, mode, onListChanged, caseId, showActions, details }: LineBoardProps) {
  const { busy, notice, refresh } = useRefresh(list, onListChanged);
  const [defaultCaseId, setDefaultCaseId] = useState<string | null>(null);
  const cases = list?.cases ?? [];
  const rows = cases.map((c) => queueRow(c, details.get(c.id) ?? null));
  const groups = PART_GROUPS.map((g) => ({ ...g, rows: rows.filter((row) => row.group === g.id) })).filter((g) => g.rows.length > 0);
  const inferredCaseId = cases.some((c) => c.id === defaultCaseId) ? defaultCaseId : groups[0]?.rows[0].summary.id ?? null;
  const selected = caseId ?? inferredCaseId;
  // A completed review can move the part down the list while its result is still open.
  useEffect(() => {
    if (caseId === null) setDefaultCaseId(inferredCaseId);
  }, [caseId, inferredCaseId]);
  const noData = list !== null && cases.length === 0;
  const last = list?.lastRefresh ?? null;
  const localReload = (
    <button
      type="button"
      className={`btn small-btn${noData && mode !== 'live' ? ' primary' : ''}`}
      disabled={busy !== null}
      aria-busy={busy === 'local'}
      onClick={() => void refresh('local')}
    >
      {busy === 'local' ? 'Reloading…' : mode === 'live' ? 'Reload local files' : 'Reload data'}
    </button>
  );

  return (
    <div className="lineboard">
      <section className="panel parts-toolbar" aria-label="Parts" hidden={showActions}>
        <header className="parts-toolbar-head">
          {cases.length > 0 ? <PartPicker groups={groups} selected={selected} /> : <h2>Parts</h2>}
          <div className="parts-toolbar-actions">
            {last?.lastSuccessfulAt && <span className="parts-last-refresh muted small">Last refresh: {formatStampShort(last.lastSuccessfulAt)}</span>}
            {mode === 'live' ? (
              <details className="queue-refresh">
                <summary className={`btn small-btn${noData ? ' primary' : ''}`}>{busy === null ? 'Refresh data' : 'Refreshing…'}</summary>
                <div className="queue-refresh-actions">
                  {localReload}
                  <button type="button" className="btn small-btn" disabled={busy !== null} aria-busy={busy === 'portal'} onClick={() => void refresh('portal')}>
                    {busy === 'portal' ? 'Refreshing…' : 'Refresh from portal'}
                  </button>
                </div>
              </details>
            ) : localReload}
          </div>
        </header>
        <NoticeBanner notice={notice} />
        {last && last.result === 'failed' && !notice && (
          <div className="notice notice-error" role="status">
            {refreshFailure(last.source, last.errorCode, list?.snapshotId != null)}
          </div>
        )}
        {listError && (
          <div className="notice notice-error" role="alert">
            The parts could not be loaded: {listError} Check that the backend is running, then reload the page.
          </div>
        )}
        {!list && !listError && (
          <p className="parts-loading muted small" role="status">Loading parts…</p>
        )}
        {noData && (
          <div className="empty">
            <p className="empty-title">No plant data yet</p>
            <p className="muted">Reload data to build the forecast.</p>
          </div>
        )}
      </section>
      {!showActions && list && !noData && (
        <TimelinePage key={`${selected}:${last?.lastSuccessfulAt}`} view="parts" list={list}
          materialId={cases.find(c => c.id === selected)?.materialId} />
      )}
      {selected && (
        <div className="case-col">
          <CasePage key={selected} caseId={selected} mode={mode} showActions={showActions} onChanged={() => void onListChanged()} />
        </div>
      )}
    </div>
  );
}

const caseHref = (id: string) => `#/cases/${encodeURIComponent(id)}`;
const optionId = (id: string) => `part-option-${encodeURIComponent(id)}`;

function PartPicker({ groups, selected }: { groups: PartSection[]; selected: string | null }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeId, setActiveId] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const rows = groups.flatMap((group) => group.rows);
  const current = rows.find((row) => row.summary.id === selected);
  const nameCounts = new Map<string, number>();
  for (const { name } of rows) nameCounts.set(name, (nameCounts.get(name) ?? 0) + 1);
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matchedGroups = groups.map((group) => ({
    ...group,
    rows: group.rows.filter(({ name, summary }) => {
      const text = `${name} ${summary.materialId}`.toLowerCase();
      return terms.every((term) => text.includes(term));
    }),
  })).filter((group) => group.rows.length > 0);
  const matches = matchedGroups.flatMap((group) => group.rows);
  const activeIndex = Math.max(0, matches.findIndex((row) => row.summary.id === activeId));
  const active = matches[activeIndex]?.summary.id;

  useEffect(() => {
    if (!open) return;
    searchRef.current?.focus({ preventScroll: true });
    const dismissOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('pointerdown', dismissOutside);
    return () => document.removeEventListener('pointerdown', dismissOutside);
  }, [open]);

  useEffect(() => {
    if (open && active) document.getElementById(optionId(active))?.scrollIntoView({ block: 'nearest' });
  }, [open, active]);

  const openPicker = () => {
    setQuery('');
    setActiveId(selected);
    setOpen(true);
  };
  const closePicker = () => {
    setOpen(false);
    triggerRef.current?.focus({ preventScroll: true });
  };
  const onSearchKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const next = Math.min(matches.length - 1, Math.max(0, activeIndex + (event.key === 'ArrowDown' ? 1 : -1)));
      setActiveId(matches[next]?.summary.id ?? null);
    } else if (event.key === 'Enter' && active) {
      event.preventDefault();
      window.location.hash = caseHref(active);
      closePicker();
    }
  };

  return (
    <div
      className="part-picker"
      ref={rootRef}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open && !event.nativeEvent.isComposing) {
          event.preventDefault();
          closePicker();
        }
      }}
    >
      <button
        type="button"
        className="btn part-picker-trigger"
        ref={triggerRef}
        aria-expanded={open}
        aria-controls={open ? 'part-picker-menu' : undefined}
        onClick={open ? closePicker : openPicker}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' && !open) {
            event.preventDefault();
            openPicker();
          }
        }}
      >
        <span className="muted small">Part</span>
        <strong>
          {current?.name ?? 'Choose a part'}
          {current && nameCounts.get(current.name) !== 1 && ` · ${current.summary.materialId}`}
        </strong>
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="m3.5 5.5 3.5 3.5 3.5-3.5" /></svg>
      </button>
      {open && (
        <div className="panel part-picker-menu" id="part-picker-menu">
          <div className="part-picker-search">
            <input
              type="search"
              role="combobox"
              aria-label="Search parts by name or ID"
              aria-autocomplete="list"
              aria-expanded={true}
              aria-controls="part-picker-options"
              aria-activedescendant={active ? optionId(active) : undefined}
              placeholder="Search parts by name or ID"
              ref={searchRef}
              value={query}
              onChange={(event) => { setQuery(event.target.value); setActiveId(null); }}
              onKeyDown={onSearchKey}
            />
          </div>
          <div className="part-picker-options" id="part-picker-options" role="listbox" aria-label="Parts">
            {matchedGroups.map((group) => (
              <div key={group.id} role="group" aria-labelledby={`part-group-${group.id}`}>
                <div className="queue-group" id={`part-group-${group.id}`}>
                  <span>{group.label}</span>
                  <span className="muted">{formatNumber(group.rows.length)}</span>
                </div>
                {group.rows.map((row) => (
                  <PartOption
                    key={row.summary.id}
                    row={row}
                    selected={row.summary.id === selected}
                    active={row.summary.id === active}
                    showId={nameCounts.get(row.name) !== 1}
                    onChoose={closePicker}
                  />
                ))}
              </div>
            ))}
          </div>
          <p className={matches.length ? 'sr-only' : 'part-picker-empty muted'} role="status">
            {matches.length ? `Results: ${formatNumber(matches.length)}` : 'No matching parts'}
          </p>
        </div>
      )}
    </div>
  );
}

function PartOption({ row, selected, active, showId, onChoose }: { row: PartRow; selected: boolean; active: boolean; showId: boolean; onChoose: () => void }) {
  const { summary: c, name, group, review } = row;
  const short = group === 'risk' && c.deficitUnits !== null;
  return (
    <a
      className={`queue-item${active ? ' is-active' : ''}`}
      id={optionId(c.id)}
      href={caseHref(c.id)}
      role="option"
      aria-selected={selected}
      tabIndex={-1}
      onClick={onChoose}
    >
      <span className="part-option-title">
        <span className="queue-name">{name}</span>
        {selected && <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="m2.5 7 3 3 6-6" /></svg>}
      </span>
      {name !== c.materialId && <span className={showId ? 'muted small' : 'sr-only'}>{c.materialId}</span>}
      {short && (
        <span className="queue-figure is-short">
          {formatNumber(c.deficitUnits)} short{c.risk === 'conditional' ? ' if late' : ''}
          {c.firstShortDay && <span className="queue-date muted"> · {formatDayShort(c.firstShortDay)}</span>}
        </span>
      )}
      {review && <span className={`queue-figure ${review === 'Sources disagree' ? 'is-warn' : 'is-act'}`}>{review}</span>}
    </a>
  );
}
