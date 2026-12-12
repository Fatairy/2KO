import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, type CaseDetail, type CaseList, type Evidence } from './api';
import { Badge, EvidencePage, MailIcon, SourceLink, SourcesProvider, TableScroll, describeLocator } from './components';
import { claimSourceLabel, claimStatusLabel, draftStateLabel, formatEta, formatNumber, formatStampShort, partName, poLabel, proposalSourceLabel, proposalStateLabel, sendStatusLabel } from './format';
import { SupplierDecisions } from './decisions';
import { railShipmentIds, ShipmentRails } from './rails';
import { QueueStrip } from './weekboard';
import { PumpsHomeCard } from './PumpsPage';
import { ShipmentsSupply } from './timeline/SupplyWidget';
import { conflictHref, isOpen, useClaimConflicts } from './claimConflicts';

// The cross-part pages in the sidebar, the fixed home per role, and the role setting.

export type Role = 'raj' | 'felix' | 'clara';

export const ROLES: Record<Role, { name: string; job: string }> = {
  raj: { name: 'Raj Patel', job: 'Logistics Planner: line risk and shipments' },
  felix: { name: 'Felix Brunner', job: 'Senior Buyer: supplier emails and replies' },
  clara: { name: 'Clara Weiss', job: 'Quality & Compliance: disputes, decisions and evidence' },
};

const ROLE_KEY = '2ko.role';

/** The chosen role is a display preference, kept in this browser. It grants nothing: writes still need the operator token. */
export function useRole(): [Role, (r: Role) => void] {
  const read = (): Role => {
    try {
      // ?role=felix shows that home for one visit (screenshots, demos) without changing the saved setting.
      const v = new URLSearchParams(window.location.search).get('role') ?? window.localStorage.getItem(ROLE_KEY);
      return v === 'felix' || v === 'clara' || v === 'raj' ? v : 'raj';
    } catch {
      return 'raj';
    }
  };
  const [role, setRole] = useState<Role>(read);
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === ROLE_KEY) setRole(read());
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, []);
  const update = (r: Role) => {
    setRole(r);
    try {
      window.localStorage.setItem(ROLE_KEY, r);
    } catch {
      // Storage blocked: the choice lasts for this page only.
    }
  };
  return [role, update];
}

/** Loads every part's detail once per revision (and again on each navigation), for the cross-part pages. */
export function useDetails(list: CaseList | null, tick: number): Map<string, CaseDetail> {
  const [details, setDetails] = useState<Map<string, CaseDetail>>(new Map());
  const key = list ? `${tick}|${list.snapshotId}|${list.cases.map((c) => `${c.id}:${c.revision}:${c.reviewState}`).join('|')}` : '';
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

export interface Counts {
  atRisk: number;
  emails: number;
  replies: number;
  disputes: number;
}

export function countsOf(list: CaseList | null, details: Map<string, CaseDetail>): Counts {
  const all = [...details.values()];
  return {
    atRisk: list ? list.cases.filter((c) => c.risk === 'shortage' || c.risk === 'conditional').length : 0,
    emails: all.reduce((n, d) => n + d.drafts.filter((x) => x.state === 'draft').length, 0),
    replies: all.reduce((n, d) => n + d.proposals.filter((p) => p.state === 'ready' || p.state === 'needs_review').length, 0),
    disputes: all.reduce((n, d) => n + d.conflicts.filter((c) => c.status === 'open').length, 0),
  };
}

const caseHref = (id: string) => `#/cases/${encodeURIComponent(id)}`;

function Loading({ list }: { list: CaseList | null }) {
  if (list && list.cases.length === 0)
    return (
      <div className="panel empty">
        <p className="empty-title">No plant data yet</p>
        <p className="muted">
          Open <a href="#/parts">Parts</a> and reload plant data.
        </p>
      </div>
    );
  return (
    <p className="muted" role="status">
      Loading…
    </p>
  );
}

function PageHead({ title, lead }: { title: string; lead: string }) {
  return (
    <header className="page-head">
      <h1>{title}</h1>
      <p className="muted">{lead}</p>
    </header>
  );
}

/* ---------------------------------------------------------------- Home */

function HomeCard({ title, href, linkText, count, children }: { title: string; href: string; linkText: string; count?: number; children: ReactNode }) {
  return (
    <section className="panel home-card" aria-label={title}>
      <header className="panel-head">
        <h2>
          {title}
          {count !== undefined && <span className="home-count">{count}</span>}
        </h2>
        <a href={href} className="small">
          {linkText}
        </a>
      </header>
      <div className="home-body">{children}</div>
    </section>
  );
}

function EmptyLine({ text }: { text: string }) {
  return <p className="home-empty muted">{text}</p>;
}

function PartsAtRisk({ list, details }: { list: CaseList; details: Map<string, CaseDetail> }) {
  const risky = list.cases.filter((c) => c.risk === 'shortage' || c.risk === 'conditional');
  return (
    <HomeCard title="Parts at risk" href="#/parts" linkText="Open the line board" count={risky.length}>
      {risky.length === 0 ? (
        <EmptyLine text="Every part is covered this week." />
      ) : (
        <ul className="home-list">
          {risky.map((c) => {
            const d = details.get(c.id);
            const f = c.risk === 'conditional' ? d?.comparison : d?.working ?? d?.comparison;
            return (
              <li key={c.id}>
                <a className="home-row" href={caseHref(c.id)}>
                  <span className="queue-row">
                    <span className="queue-name">{partName(c)}</span>
                    <span className="queue-figure is-short">−{formatNumber(c.deficitUnits)}</span>
                  </span>
                  {f && <QueueStrip forecast={f} />}
                </a>
              </li>
            );
          })}
        </ul>
      )}
    </HomeCard>
  );
}

function EmailsWaiting({ details }: { details: Map<string, CaseDetail> }) {
  const rows = [...details.values()].flatMap((d) => d.drafts.filter((x) => x.state === 'draft').map((x) => ({ d, x })));
  return (
    <HomeCard title="Emails to approve" href="#/emails" linkText="All emails" count={rows.length}>
      {rows.length === 0 ? (
        <EmptyLine text="No email is waiting for approval." />
      ) : (
        <ul className="home-list">
          {rows.map(({ d, x }) => (
            <li key={x.id}>
              <a className="home-row" href={caseHref(d.id)}>
                <span className="queue-name">{x.subject}</span>
                <span className="muted small">
                  To {x.recipient} · {partName(d)}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </HomeCard>
  );
}

function RepliesWaiting({ details }: { details: Map<string, CaseDetail> }) {
  const rows = [...details.values()].flatMap((d) => d.proposals.filter((p) => p.state === 'ready' || p.state === 'needs_review').map((p) => ({ d, p })));
  return (
    <HomeCard title="Replies to review" href="#/replies" linkText="All replies" count={rows.length}>
      {rows.length === 0 ? (
        <EmptyLine text="No supplier reply is waiting." />
      ) : (
        <ul className="home-list">
          {rows.map(({ d, p }) => (
            <li key={p.id}>
              <a className="home-row" href={caseHref(d.id)}>
                <span className="queue-row">
                  <span className="queue-name">{p.sender}</span>
                  <Badge tone={p.state === 'ready' ? 'ok' : 'warn'}>{proposalStateLabel(p.state)}</Badge>
                </span>
                <span className="muted small">
                  {formatStampShort(p.receivedAt)} · {partName(d)} · {proposalSourceLabel(p.source)}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </HomeCard>
  );
}

function Disputes({ details }: { details: Map<string, CaseDetail> }) {
  const { conflicts } = useClaimConflicts();
  const claimRows = (conflicts ?? []).filter((c) => isOpen(c) && c.facts.history !== true);
  // A shipment conflict over claims replaces radar's row for the same shipment.
  const covered = new Set(claimRows.filter((c) => c.subject.type === 'shipment').map((c) => c.subject.id));
  const seen = new Set<string>();
  const rows = [...details.values()]
    .flatMap((d) => d.conflicts.filter((c) => c.status === 'open').map((c) => ({ d, c })))
    .filter(({ c }) => !(c.shipmentId && covered.has(c.shipmentId)) && !seen.has(c.id) && seen.add(c.id) !== undefined);
  return (
    <HomeCard title="Sources that disagree" href="#/conflicts" linkText="Conflicts" count={rows.length + claimRows.length}>
      {claimRows.length > 0 && (
        <ul className="home-list">
          {claimRows.map((c) => (
            <li key={c.id}>
              <a className="home-row" href={conflictHref(c.id)}>
                <span className="queue-name">{c.subject.type === 'po_line' ? `PO ${c.subject.id}` : c.subject.id}</span>
                <span className="muted small">
                  {c.sides.map((s) => s.label).join(' vs ')} · {c.delta ?? '≠'}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
      {rows.length === 0 ? (claimRows.length > 0 ? null : (
        <EmptyLine text="No open disagreement between sources." />
      )) : (
        <ul className="home-list">
          {rows.map(({ d, c }) => (
            <li key={c.id}>
              <a className="home-row" href={caseHref(d.id)}>
                <span className="queue-name">Shipment {c.shipmentId ?? '(not attributed)'}</span>
                <span className="muted small">
                  {c.claims.map((m) => `${claimSourceLabel(m.source)}: ${claimStatusLabel(m.status).toLowerCase()}`).join(' · ')}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </HomeCard>
  );
}

function NextArrivals({ list }: { list: CaseList }) {
  const rows = list.cases.filter((c) => c.nextDockEta).sort((a, b) => (a.nextDockEta ?? '').localeCompare(b.nextDockEta ?? '')).slice(0, 6);
  return (
    <HomeCard title="Next dock arrivals" href="#/shipments" linkText="All shipments">
      {rows.length === 0 ? (
        <EmptyLine text="No dock arrival is booked." />
      ) : (
        <ul className="home-list">
          {rows.map((c) => (
            <li key={c.id}>
              <a className="home-row home-row-inline" href={caseHref(c.id)}>
                <span>{partName(c)}</span>
                <span className="muted small">{formatEta(c.nextDockEta)}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </HomeCard>
  );
}

function RecentDecisions({ details }: { details: Map<string, CaseDetail> }) {
  const rows = [...details.values()].flatMap((d) => d.events.map((e) => ({ d, e }))).sort((a, b) => b.e.at.localeCompare(a.e.at)).slice(0, 6);
  return (
    <HomeCard title="Recent decisions" href="#/history" linkText="Full history" count={rows.length || undefined}>
      {rows.length === 0 ? (
        <EmptyLine text="No decision has been recorded yet." />
      ) : (
        <ul className="home-list">
          {rows.map(({ d, e }) => (
            <li key={e.id}>
              <a className="home-row" href={caseHref(d.id)}>
                <span className="queue-name">
                  {eventLabel(e.type)} · {partName(d)}
                </span>
                <span className="muted small">
                  {e.actor} · {formatStampShort(e.at)} · {e.reason}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </HomeCard>
  );
}

function NotConnected({ title, will, needs }: { title: string; will: string; needs: string }) {
  return (
    <section className="panel home-card home-pending" aria-label={title}>
      <header className="panel-head">
        <h2>{title}</h2>
        <Badge tone="warn">Not connected to data yet</Badge>
      </header>
      <div className="home-body">
        <p>{will}</p>
        <p className="muted small">Needs: {needs}</p>
      </div>
    </section>
  );
}

/** A fixed home per role: the same shared cards, arranged for that person's job. */
export function HomePage({ role, list, details }: { role: Role; list: CaseList | null; details: Map<string, CaseDetail> }) {
  if (!list || list.cases.length === 0) return <Loading list={list} />;
  const who = ROLES[role];
  const cards: Record<Role, ReactNode> = {
    raj: (
      <>
        <div className="home-wide">
          <PartsAtRisk list={list} details={details} />
        </div>
        <PumpsHomeCard />
        <Disputes details={details} />
        <NextArrivals list={list} />
        <RepliesWaiting details={details} />
        <EmailsWaiting details={details} />
      </>
    ),
    felix: (
      <>
        <EmailsWaiting details={details} />
        <RepliesWaiting details={details} />
        <div className="home-wide">
          <SupplierDecisions />
        </div>
        <PartsAtRisk list={list} details={details} />
        <Disputes details={details} />
      </>
    ),
    clara: (
      <>
        <Disputes details={details} />
        <RecentDecisions details={details} />
        <div className="home-wide">
          <NotConnected
            title="Rule findings"
            will="Each rule read from Acme's documents beside the fact that breaks it: a failed lot in free stock, a conditional release past 90 days, another drawing revision."
            needs="a read-only route for rule findings, with both sources."
          />
        </div>
        <PartsAtRisk list={list} details={details} />
      </>
    ),
  };
  return (
    <>
      <PageHead title={`Home · ${who.name}`} lead={`${who.job}. Change the role under Settings.`} />
      <div className="home-grid">{cards[role]}</div>
    </>
  );
}

/* ---------------------------------------------------------------- Shipments */

function allEvidence(details: Map<string, CaseDetail>): Map<string, Evidence> {
  const m = new Map<string, Evidence>();
  for (const d of details.values()) for (const e of d.evidence) m.set(e.id, e);
  return m;
}

export function ShipmentsPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  const evidence = useMemo(() => allEvidence(details), [details]);
  if (!list || details.size === 0) return <Loading list={list} />;
  const withShipments = list.cases.map((c) => details.get(c.id)).filter((d): d is CaseDetail => !!d && railShipmentIds(d).length > 0);
  // Disputed shipments first, then parts at risk.
  withShipments.sort((a, b) => Number(b.conflicts.some((c) => c.status === 'open')) - Number(a.conflicts.some((c) => c.status === 'open')) || Number(b.risk !== 'clear') - Number(a.risk !== 'clear'));
  return (
    <>
      <PageHead title="Shipments" lead="Every delivery on order, step by step, with the step where sources disagree marked." />
      <ShipmentsSupply details={details} />
      <SourcesProvider evidence={evidence}>
        {withShipments.length === 0 && <p className="muted">No delivery is on order this week.</p>}
        {withShipments.map((d) => (
          <div key={d.id} className="part-block">
            <ShipmentRails
              detail={d}
              heading={
                <>
                  <a href={caseHref(d.id)}>{partName(d)}</a> <span className="part-id">{d.materialId}</span>
                </>
              }
            />
          </div>
        ))}
      </SourcesProvider>
    </>
  );
}

/* ---------------------------------------------------------------- Emails */

export function EmailsPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  if (!list || details.size === 0) return <Loading list={list} />;
  const rows = [...details.values()].flatMap((d) =>
    d.drafts.map((x) => ({ d, x, send: d.recordedSends.find((s) => s.draftId === x.id) ?? null })),
  );
  rows.sort((a, b) => Number(b.x.state === 'draft') - Number(a.x.state === 'draft') || (b.send?.approvedAt ?? '').localeCompare(a.send?.approvedAt ?? ''));
  return (
    <>
      <PageHead title="Emails" lead="Drafts waiting for your approval come first. Each one opens in its part, where you read the exact text and approve it." />
      <section className="panel">
        {rows.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No emails yet</p>
            <p className="muted">Ask a supplier from a part on the line board.</p>
          </div>
        ) : (
          <TableScroll label="Emails">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Email</th>
                  <th scope="col">To</th>
                  <th scope="col">Part</th>
                  <th scope="col">State</th>
                  <th scope="col">Sent</th>
                  <th scope="col">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ d, x, send }) => (
                  <tr key={x.id}>
                    <td>
                      <MailIcon dir="sent" state={x.state === 'draft' ? 'draft' : undefined} /> <strong>{x.chaseReference}</strong> {x.subject.replace(`[Chase ${x.chaseReference}] `, '')}
                      <div className="muted small">{poLabel(x.poLineId)}</div>
                    </td>
                    <td>{x.recipient}</td>
                    <td>{partName(d)}</td>
                    <td>
                      <Badge tone={x.state === 'draft' ? 'neutral' : x.state === 'frozen' ? 'ok' : 'warn'}>{x.state === 'draft' ? 'Waiting for approval' : draftStateLabel(x.state)}</Badge>
                    </td>
                    <td>{send ? `${sendStatusLabel(send)}${send.sentAt ? `, ${formatStampShort(send.sentAt)}` : ''}` : '-'}</td>
                    <td>
                      <a className="btn small-btn" href={caseHref(d.id)}>
                        {x.state === 'draft' ? 'Review and approve' : 'Open'}
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </section>
    </>
  );
}

/* ---------------------------------------------------------------- Replies */

export function RepliesPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  if (!list || details.size === 0) return <Loading list={list} />;
  const open = (s: string) => s === 'ready' || s === 'needs_review';
  const rows = [...details.values()].flatMap((d) => d.proposals.map((p) => ({ d, p })));
  rows.sort((a, b) => Number(open(b.p.state)) - Number(open(a.p.state)) || b.p.receivedAt.localeCompare(a.p.receivedAt));
  return (
    <>
      <PageHead title="Replies" lead="Supplier replies waiting for review come first. The forecast changes only when you accept a reply in its part." />
      <section className="panel">
        {rows.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No replies yet</p>
            <p className="muted">Replies appear here once a supplier answers an email that was sent.</p>
          </div>
        ) : (
          <TableScroll label="Replies">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">From</th>
                  <th scope="col">Received</th>
                  <th scope="col">Part</th>
                  <th scope="col">What it says</th>
                  <th scope="col">State</th>
                  <th scope="col">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ d, p }) => (
                  <tr key={p.id}>
                    <td>
                      <MailIcon dir="received" state="replied" /> {p.sender}
                      <div className="muted small">{proposalSourceLabel(p.source)}</div>
                    </td>
                    <td>{formatStampShort(p.receivedAt)}</td>
                    <td>{partName(d)}</td>
                    <td className="reply-quote">{p.quote ?? p.body?.slice(0, 160) ?? '-'}</td>
                    <td>
                      <Badge tone={p.state === 'ready' ? 'ok' : p.state === 'needs_review' ? 'warn' : p.state === 'accepted' ? 'ok' : 'neutral'}>{proposalStateLabel(p.state)}</Badge>
                    </td>
                    <td>
                      <a className="btn small-btn" href={caseHref(d.id)}>
                        {open(p.state) ? 'Review' : 'Open'}
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </section>
    </>
  );
}

/* ---------------------------------------------------------------- Sources */

/** The evidence id in a link such as #/sources?evidence=<id>, which opens that source on arrival. */
function linkedEvidence(): { id: string; claimId?: string } | null {
  const q = new URLSearchParams(window.location.hash.split('?')[1] ?? '');
  const id = q.get('evidence');
  return id ? { id, claimId: q.get('claim') ?? undefined } : null;
}

export function SourcesPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  const linked = linkedEvidence();
  const [query, setQuery] = useState('');
  if (!linked && (!list || details.size === 0)) return <Loading list={list} />;
  const q = query.trim().toLowerCase();
  const seen = new Set<string>();
  const rows = [...details.values()].flatMap((d) =>
    d.evidence
      .filter((e) => {
        if (seen.has(e.id)) return false;
        seen.add(e.id);
        return true;
      })
      .map((e) => ({ d, e })),
  );
  const shown = q ? rows.filter(({ d, e }) => `${e.locator} ${e.excerpt} ${partName(d)} ${describeLocator(e).how}`.toLowerCase().includes(q)) : rows;
  const byId = new Map(rows.map(({ e }) => [e.id, e]));
  return (
    <SourcesProvider evidence={byId} initialOpen={linked ? { ids: [linked.id], title: 'Source', claimId: linked.claimId } : null} key={linked ? `${linked.id}|${linked.claimId ?? ''}` : ''}>
      <PageHead title="Sources" lead="Every source behind the numbers, with the cited text marked: SAP rows, the weekly plan, the tracker and supplier emails." />
      <div className="field-block source-search">
        <label htmlFor="source-q">Search sources</label>
        <input id="source-q" type="text" value={query} placeholder="File, PO, shipment or text" onChange={(e) => setQuery(e.target.value)} />
        <p className="muted small" aria-live="polite">
          {shown.length} of {rows.length} sources
        </p>
      </div>
      <ul className="source-grid">
        {shown.map(({ d, e }) => (
          <li key={e.id} className="panel source-card">
            <EvidencePage item={e} />
            <span className="source-card-links small">
              <a href={caseHref(d.id)}>{partName(d)}</a>
              <SourceLink ids={[e.id]} title={describeLocator(e).file} label="Open source" />
            </span>
          </li>
        ))}
      </ul>
      {shown.length === 0 && rows.length > 0 && <p className="muted">No source matches “{query}”.</p>}
    </SourcesProvider>
  );
}

/* ---------------------------------------------------------------- History */

function eventLabel(type: string): string {
  return type.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

export function HistoryPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  const [newestFirst, setNewestFirst] = useState(true);
  if (!list || details.size === 0) return <Loading list={list} />;
  const rows = [...details.values()].flatMap((d) => d.events.map((e) => ({ d, e })));
  rows.sort((a, b) => (newestFirst ? b.e.at.localeCompare(a.e.at) : a.e.at.localeCompare(b.e.at)));
  return (
    <>
      <PageHead title="History" lead="Every decision on every part: who, when, what and why. Kept for the audit log." />
      <section className="panel">
        {rows.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No decisions yet</p>
            <p className="muted">Each accepted or rejected reply and each status choice is listed here.</p>
          </div>
        ) : (
          <TableScroll label="History">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col" aria-sort={newestFirst ? 'descending' : 'ascending'}>
                    <button type="button" className="sort-btn" onClick={() => setNewestFirst((v) => !v)}>
                      When, {newestFirst ? 'newest first' : 'oldest first'}
                    </button>
                  </th>
                  <th scope="col">Who</th>
                  <th scope="col">What</th>
                  <th scope="col">Part</th>
                  <th scope="col">Why</th>
                  <th scope="col">Forecast version</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ d, e }) => (
                  <tr key={e.id}>
                    <td>{formatStampShort(e.at)}</td>
                    <td>{e.actor}</td>
                    <td>{eventLabel(e.type)}</td>
                    <td>
                      <a href={caseHref(d.id)}>{partName(d)}</a>
                    </td>
                    <td>{e.reason}</td>
                    <td>
                      {e.beforeProjectionRevision !== null && e.beforeProjectionRevision === e.afterProjectionRevision
                        ? `${e.afterProjectionRevision}, unchanged`
                        : `${e.beforeProjectionRevision ?? '-'} to ${e.afterProjectionRevision ?? '-'}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </section>
    </>
  );
}

/* ---------------------------------------------------------------- Settings */

export function SettingsPage({ role, setRole }: { role: Role; setRole: (r: Role) => void }) {
  return (
    <>
      <PageHead title="Settings" lead="Choose whose home screen to show. The role changes the layout only; every change still needs the operator token." />
      <section className="panel settings-panel">
        <fieldset className="choice-group role-choice">
          <legend>Role</legend>
          {(Object.keys(ROLES) as Role[]).map((r) => (
            <label key={r} className={`role-option${role === r ? ' is-selected' : ''}`}>
              <input type="radio" name="role" value={r} checked={role === r} onChange={() => setRole(r)} />
              <span>
                <span className="role-name">{ROLES[r].name}</span>
                <span className="muted small">{ROLES[r].job}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <p className="muted small">Saved in this browser. The operator token is never saved.</p>
      </section>
    </>
  );
}
