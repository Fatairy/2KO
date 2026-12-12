import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import './claimConflicts.css';
import { api, ApiError, type CaseList, type ClaimConflict, type ConflictSide, type Evidence } from './api';
import { Disclosure, SourceLink, SourcesProvider, domId } from './components';
import { SourceIcon } from './evidence/icons';
import { claimStatusLabel, describeError, formatDay, formatStampShort } from './format';

/*
 * Felix's conflict card over claims (checkpoint C). Karim: no bloat. On screen: the two values, their
 * source icons and the stamped difference, with big buttons to choose. Method, timestamps, reason and
 * history sit behind Details or the (i).
 */

export const conflictHref = (id: string) => `#/conflicts/${encodeURIComponent(id)}`;

// ---------------------------------------------------------------- data: one cache, so a click opens at once

let cache: ClaimConflict[] | null = null;
let inflight: Promise<ClaimConflict[]> | null = null;
const listeners = new Set<(c: ClaimConflict[]) => void>();

function loadAll(force = false): Promise<ClaimConflict[]> {
  if (!force && cache) return Promise.resolve(cache);
  if (!force && inflight) return inflight;
  inflight = api.claimConflicts().then((r) => {
    cache = r.conflicts;
    inflight = null;
    listeners.forEach((fn) => fn(r.conflicts));
    return r.conflicts;
  }, (err) => {
    inflight = null;
    throw err;
  });
  return inflight;
}

function put(next: ClaimConflict) {
  cache = (cache ?? []).map((c) => (c.id === next.id ? { ...c, ...next } : c));
  listeners.forEach((fn) => fn(cache as ClaimConflict[]));
}

/** Every active claim conflict (open, reopened and decided), shared by the page, the badge and the case page. */
export function useClaimConflicts(tick = 0): { conflicts: ClaimConflict[] | null; error: string | null } {
  const [conflicts, setConflicts] = useState<ClaimConflict[] | null>(cache);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listeners.add(setConflicts);
    loadAll(tick > 0).then(setConflicts, (err) => setError(err instanceof ApiError && err.status === 409 ? null : describeError(err)));
    return () => {
      listeners.delete(setConflicts);
    };
  }, [tick]);
  return { conflicts, error };
}

/** Decide a conflict from anywhere (timeline drawer, conflicts page) and update the shared list. */
export async function decideConflict(conflict: ClaimConflict, side: ConflictSide): Promise<ClaimConflict> {
  try {
    const next = await api.decideClaimConflict(conflict.id, {
      selectedClaimId: side.claimId, reason: `Use the ${side.label} value: ${showValue(side)}`, expectedStatus: conflict.status,
    });
    put(next);
    return next;
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) void loadAll(true);
    throw err;
  }
}

export const isOpen = (c: ClaimConflict) => c.status === 'open' || c.status === 'reopened';
const isHistory = (c: ClaimConflict) => c.facts.history === true;

// ---------------------------------------------------------------- words and values

const RULE: Record<ClaimConflict['rule'], { word: string; icon: ReactNode }> = {
  oc_vs_sap: { word: 'Date', icon: <Glyph d="M3 4.5h10v8.5H3zM3 7h10M6 3v3M10 3v3" /> },
  tracker_vs_erp: { word: 'Shipment', icon: <Glyph d="M1.5 4.5h8v6h-8zM9.5 7h3l2 2v1.5h-5M4.5 12.8a1.3 1.3 0 1 0 0-.1M12 12.8a1.3 1.3 0 1 0 0-.1" /> },
  scan_vs_gr: { word: 'Quantity', icon: <Glyph d="M2.5 5 8 2.5 13.5 5v6L8 13.5 2.5 11zM2.5 5 8 7.5 13.5 5M8 7.5v6" /> },
};

function Glyph({ d, size = 16 }: { d: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth={1.4} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

function subjectLine(c: ClaimConflict): string {
  const f = c.facts as Record<string, string | undefined>;
  switch (c.subject.type) {
    case 'po_line':
      return [`PO ${c.subject.id}`, f.material].filter(Boolean).join(' · ');
    case 'delivery_note':
      return [c.subject.id, f.material].filter(Boolean).join(' · ');
    default:
      return c.subject.id;
  }
}

function showValue(side: ConflictSide): string {
  const v = side.value;
  if (v === null || v === undefined) return '-';
  if (typeof v === 'number') return `${v.toLocaleString('en-GB')}${side.unit && side.unit !== 'pcs' ? ` ${side.unit}` : ''}`;
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)) return formatDay(v);
  if (typeof v === 'string' && side.claimId.includes(':status:')) return claimStatusLabel(v);
  return String(v);
}

/** The word on the big button: SAP, ERP, tracker or supplier. */
export function shortName(side: ConflictSide): string {
  if (side.role === 'supplier') return 'supplier';
  const first = side.label.split(' ')[0];
  return first === 'Tracker' ? 'tracker' : first;
}

/** Minimal Evidence records, so the source icons know their kind before the viewer has loaded anything. */
function evidenceMap(conflicts: ClaimConflict[]): Map<string, Evidence> {
  const out = new Map<string, Evidence>();
  for (const c of conflicts)
    for (const s of [...c.sides, ...c.context])
      for (const id of s.evidenceIds)
        if (!out.has(id)) out.set(id, { id, sourceType: s.sourceType ?? 'csv', locator: s.file ?? '', excerpt: s.excerpt ?? '', observedAt: null, origin: 'source' });
  return out;
}

// ---------------------------------------------------------------- the card

interface CardProps {
  conflict: ClaimConflict;
  askHref: string | null;
  focus?: boolean;
}

export function ClaimConflictCard({ conflict, askHref, focus = false }: CardProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [changing, setChanging] = useState(false);
  const ref = useRef<HTMLElement>(null);
  const idBase = domId('cc', conflict.id);
  const open = isOpen(conflict) || changing;
  const [left, right] = conflict.sides;
  const rule = RULE[conflict.rule];
  const last = conflict.decisions[conflict.decisions.length - 1] ?? null;

  useEffect(() => {
    if (focus) ref.current?.focus({ preventScroll: false });
  }, [focus]);

  const choose = async (side: ConflictSide) => {
    setBusy(true);
    setError(null);
    try {
      const typed = reason.trim();
      const next = await api.decideClaimConflict(
        conflict.id,
        { selectedClaimId: side.claimId, reason: typed || `Use the ${side.label} value: ${showValue(side)}`, expectedStatus: conflict.status },
      );
      put(next);
      setReason('');
      setChanging(false);
    } catch (err) {
      setError(describeError(err));
      if (err instanceof ApiError && err.status === 409) void loadAll(true);
    } finally {
      setBusy(false);
    }
  };

  if (!left || !right) return null;
  const sideTile = (side: ConflictSide, ctx: ConflictSide[]) => {
    const chosen = conflict.selectedClaimId === side.claimId && !changing;
    const dimmed = conflict.selectedClaimId !== null && !chosen && !changing;
    return (
      <div className={`cc-side${chosen ? ' is-chosen' : ''}${dimmed ? ' is-dimmed' : ''}`} role="group" aria-label={side.label}>
        <div className="cc-side-head">
          <span className="cc-side-label">{side.label}</span>
          <SourceLink ids={side.evidenceIds} title={`${side.label}: ${subjectLine(conflict)}`} claimId={side.claimId} iconOnly />
        </div>
        <p className="cc-value">
          {showValue(side)}
          {chosen && <span className="cc-tick" role="img" aria-label="chosen" title="Chosen">✓</span>}
          {side.verification === 'unverified' && <span className="cc-flag" title="Located approximately: check the source">?</span>}
        </p>
        {ctx.map((c) => (
          <p key={c.claimId} className="cc-struck" title={c.meaning ?? 'Crossed out on the document'}>
            <s>{showValue(c)}</s>
            <SourceLink ids={c.evidenceIds} title={`${c.label}: crossed out`} claimId={c.claimId} iconOnly />
          </p>
        ))}
      </div>
    );
  };

  const supplierSide = conflict.sides.find((s) => s.role === 'supplier') ?? right;
  const orderSide = conflict.sides.find((s) => s.role === 'order') ?? left;
  return (
    <article
      ref={ref}
      tabIndex={-1}
      id={idBase}
      className={`cc${open ? ' is-open' : ' is-decided'}${isHistory(conflict) ? ' is-history' : ''}`}
      aria-labelledby={`${idBase}-t`}
    >
      <header className="cc-head">
        <span className="cc-kind" title={`${rule.word} conflict`}>{rule.icon}</span>
        <h3 id={`${idBase}-t`} className="cc-subject">{subjectLine(conflict)}</h3>
        {isHistory(conflict) && <span className="cc-chip" title="The line is delivered: kept as history, for the supplier's record">delivered</span>}
        {conflict.status === 'reopened' && <span className="cc-chip is-warn" title="The values changed after a decision">changed</span>}
        <span className="cc-head-icons">
          {conflict.mail.sent > 0 && (
            <span className="cc-mail" title={`Chase sent ${formatStampShort(conflict.mail.lastSentAt)}`}>
              <SourceIcon kind="mail_out" size={15} label={false} />
              <span className="sr-only">Chase mail sent</span>
            </span>
          )}
          {conflict.mail.received > 0 && (
            <span className="cc-mail is-in" title={`Reply received ${formatStampShort(conflict.mail.lastReceivedAt)}`}>
              <SourceIcon kind="mail_in" size={15} label={false} />
              <span className="sr-only">Reply received</span>
            </span>
          )}
          <span className="cc-info" tabIndex={0} role="note" aria-label={conflict.reason} data-tip={conflict.reason}>i</span>
        </span>
      </header>

      <div className="cc-pair">
        {sideTile(left, left.role === 'supplier' ? conflict.context : [])}
        <span className={`cc-delta${conflict.kind === 'status' ? ' is-neq' : ''}`} aria-label={`Difference ${conflict.delta ?? 'not equal'}`}>
          {conflict.delta ?? '≠'}
        </span>
        {sideTile(right, right.role === 'supplier' ? conflict.context : [])}
      </div>

      {open ? (
        <div className="cc-actions">
          <button type="button" className="cc-btn" disabled={busy} onClick={() => void choose(orderSide)}>
            Use {shortName(orderSide)} value
          </button>
          <button type="button" className="cc-btn" disabled={busy} onClick={() => void choose(supplierSide)}>
            Use {shortName(supplierSide)} value
          </button>
          {askHref ? (
            <a className="cc-btn is-ghost" href={askHref}>
              <SourceIcon kind="mail_out" size={15} label={false} /> Ask supplier
            </a>
          ) : (
            <button type="button" className="cc-btn is-ghost" disabled title="No chase case for this subject yet">
              <SourceIcon kind="mail_out" size={15} label={false} /> Ask supplier
            </button>
          )}
        </div>
      ) : (
        <p className="cc-done">
          <span className="cc-tick" aria-hidden="true">✓</span>
          {last ? `${last.actor} · ${formatStampShort(last.at)}` : 'Decided'}
          <button type="button" className="link-btn" onClick={() => setChanging(true)}>
            Change
          </button>
        </p>
      )}
      {error && <p className="cc-error" role="alert">{error}</p>}

      <Disclosure title="Details" hint={conflict.decisions.length ? `${conflict.decisions.length} decision${conflict.decisions.length > 1 ? 's' : ''}` : undefined}>
        <dl className="cc-facts">
          <dt>Why</dt>
          <dd>{conflict.reason}</dd>
          {conflict.sides.map((s) => (
            <Fragment2 key={s.claimId} term={s.label}>
              {s.method === 'deterministic' ? 'Read from the row' : 'Extracted from the document'}
              {s.column ? `, column ${s.column}` : ''}
              {s.meaning ? `. ${s.meaning}` : ''}
            </Fragment2>
          ))}
          <dt>Seen</dt>
          <dd>
            first {formatStampShort(conflict.firstSeenAt)}, checked {formatStampShort(conflict.updatedAt)}
          </dd>
          <dt>Id</dt>
          <dd className="cc-mono">{conflict.id}</dd>
        </dl>
        {open && (
          <div className="field-block">
            <label htmlFor={`${idBase}-reason`}>Reason (optional; kept with the decision)</label>
            <textarea id={`${idBase}-reason`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
        )}
        {conflict.decisions.length > 0 && (
          <ol className="cc-history">
            {conflict.decisions.map((d) => {
              const side = conflict.sides.find((s) => s.claimId === d.selectedClaimId);
              return (
                <li key={d.id}>
                  <strong>{side ? `${side.label}: ${showValue(side)}` : d.selectedClaimId}</strong> · {d.actor} · {formatStampShort(d.at)}
                  <br />
                  <span className="muted">{d.reason}</span>
                </li>
              );
            })}
          </ol>
        )}
      </Disclosure>
    </article>
  );
}

function Fragment2({ term, children }: { term: string; children: ReactNode }) {
  return (
    <>
      <dt>{term}</dt>
      <dd>{children}</dd>
    </>
  );
}

// ---------------------------------------------------------------- where "Ask supplier" goes

export function useAskHref(list: CaseList | null): (c: ClaimConflict) => string | null {
  return useCallback(
    (c: ClaimConflict) => {
      const mat = (c.facts.material as string | undefined) ?? null;
      const hit = mat ? list?.cases.find((x) => x.materialId === mat) : undefined;
      return hit ? `#/cases/${encodeURIComponent(hit.id)}` : null;
    },
    [list],
  );
}

// ---------------------------------------------------------------- inside a part's page (ConflictsSection)

export function ClaimConflictsFor({ materialId, caseId, skipShipments }: { materialId: string; caseId: string; skipShipments: string[] }) {
  const { conflicts } = useClaimConflicts();
  const askHref = (_c: ClaimConflict) => `#/cases/${encodeURIComponent(caseId)}`; // this page's own steps draft the chase
  const mine = (conflicts ?? []).filter(
    (c) => isOpen(c) && c.facts.material === materialId && !(c.subject.type === 'shipment' && skipShipments.includes(c.subject.id)),
  );
  if (mine.length === 0) return null;
  return (
    <div className="cc-list">
      {mine.map((c) => (
        <ClaimConflictCard key={c.id} conflict={c} askHref={askHref(c)} />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- the page

type Filter = 'all' | ClaimConflict['rule'];

export function ClaimConflictsPage({ list, focusId }: { list: CaseList | null; focusId: string | null }) {
  const [tick, setTick] = useState(0);
  const { conflicts, error } = useClaimConflicts(tick);
  const [filter, setFilter] = useState<Filter>('all');
  const askHref = useAskHref(list);
  const evidence = useMemo(() => evidenceMap(conflicts ?? []), [conflicts]);

  if (error) return <p className="cc-error" role="alert">{error}</p>;
  if (!conflicts) return <p className="muted">Loading conflicts…</p>;

  const shown = conflicts.filter((c) => filter === 'all' || c.rule === filter);
  const focused = focusId ? shown.find((c) => c.id === focusId) ?? conflicts.find((c) => c.id === focusId) : undefined;
  const rest = shown.filter((c) => c.id !== focused?.id);
  const groups: { title: string; items: ClaimConflict[] }[] = [
    { title: 'Open', items: rest.filter((c) => isOpen(c) && !isHistory(c)) },
    { title: 'Delivered lines', items: rest.filter((c) => isOpen(c) && isHistory(c)) },
    { title: 'Decided', items: rest.filter((c) => !isOpen(c)) },
  ];
  const count = (r: Filter) => conflicts.filter((c) => isOpen(c) && (r === 'all' || c.rule === r)).length;
  return (
    <SourcesProvider evidence={evidence}>
      <div className="cc-page">
        <div className="cc-toolbar" role="tablist" aria-label="Kind">
          {(['all', 'oc_vs_sap', 'tracker_vs_erp', 'scan_vs_gr'] as Filter[]).map((r) => (
            <button key={r} type="button" role="tab" aria-selected={filter === r} className={`cc-filter${filter === r ? ' is-on' : ''}`} onClick={() => setFilter(r)}>
              {r === 'all' ? 'All' : (
                <>
                  {RULE[r].icon} {RULE[r].word}
                </>
              )}
              <span className="cc-count">{count(r)}</span>
            </button>
          ))}
          <button type="button" className="link-btn cc-reload" onClick={() => setTick((n) => n + 1)} title="Reload from the server">
            ↻
          </button>
        </div>
        {focused && (
          <div className="cc-list">
            <ClaimConflictCard key={focused.id} conflict={focused} askHref={askHref(focused)} focus />
          </div>
        )}
        {groups.map((g) =>
          g.items.length === 0 ? null : (
            <section key={g.title} aria-label={g.title}>
              <h2 className="cc-group">
                {g.title} <span className="cc-count">{g.items.length}</span>
              </h2>
              <div className="cc-list">
                {g.items.map((c) => (
                  <ClaimConflictCard key={c.id} conflict={c} askHref={askHref(c)} />
                ))}
              </div>
            </section>
          ),
        )}
        {shown.length === 0 && <p className="muted">No conflicts of this kind.</p>}
      </div>
    </SourcesProvider>
  );
}
