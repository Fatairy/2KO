import { useEffect, useState, type ReactNode } from 'react';
import { api, type CaseDetail, type CaseList } from './api';
import { Badge, MailIcon, SourcesProvider, TableScroll } from './components';
import { SupplierDecisions } from './decisions';
import { PumpsHomeCard } from './PumpsPage';
import { conflictHref, isOpen, useClaimConflicts } from './claimConflicts';
import { SourceLibrary } from './SourceLibrary';
import { claimSourceLabel, claimStatusLabel, draftStateLabel, formatDayShort, formatEta, formatNumber, formatStampShort, partName, poLabel, proposalSourceLabel, proposalStateLabel, sendStatusLabel } from './format';
import { PageHead } from './PageHead';

// Cross-part pages, the fixed home per role, and the role setting.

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
export function useDetails(list: CaseList | null, tick: number) {
  const [loaded, setLoaded] = useState({ key: '', details: new Map<string, CaseDetail>() });
  const key = list ? `${tick}|${list.snapshotId}|${list.cases.map((c) => `${c.id}:${c.revision}:${c.reviewState}`).join('|')}` : '';
  useEffect(() => {
    if (!list) return;
    let live = true;
    void Promise.allSettled(list.cases.map((c) => api.getCase(c.id))).then((results) => {
      if (!live) return;
      const next = new Map<string, CaseDetail>();
      for (const r of results) if (r.status === 'fulfilled') next.set(r.value.id, r.value);
      setLoaded({ key, details: next });
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return { details: loaded.details, detailsLoaded: list !== null && loaded.key === key };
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

/* ---------------------------------------------------------------- Home */

function HomeCard({ title, href, linkText, count, children, className = '' }: { title: string; href: string; linkText: string; count?: number; children: ReactNode; className?: string }) {
  return (
    <section className={`panel home-card ${className}`} aria-label={title}>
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
    <HomeCard className="home-wide harbour-risk" title="Parts at risk" href="#/parts" linkText="Open line board" count={risky.length}>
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
                    <span className="queue-figure is-short">
                      {formatNumber(c.deficitUnits)} short{c.risk === 'conditional' && ' if delayed'}
                    </span>
                  </span>
                  <span className="small muted">
                    {c.risk === 'conditional' ? 'Delayed scenario' : 'Working forecast'} · Closing stock or shortfall
                  </span>
                  {f && (
                    <span className="harbour-week">
                      {f.days.map(day => (
                        <span key={day.date} className={day.unmet > 0 ? 'short-day' : undefined}>
                          <time dateTime={day.date}>{formatDayShort(day.date).split(' ').slice(0, 2).join(' ')}</time>
                          <strong>{formatNumber(day.unmet || day.closing)}</strong>
                          {day.unmet > 0 && <small>short</small>}
                        </span>
                      ))}
                    </span>
                  )}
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
  const claimRows = (conflicts ?? []).filter(c => isOpen(c) && c.facts.history !== true);
  const covered = new Set(claimRows.filter(c => c.subject.type === 'shipment').map(c => c.subject.id));
  const rows = [...new Map([...details.values()].flatMap(d =>
    d.conflicts.filter(c => c.status === 'open' && !(c.shipmentId && covered.has(c.shipmentId)))
      .map(c => [c.id, { d, c }] as const))).values()];
  return (
    <HomeCard title="Sources that disagree" href="#/conflicts" linkText="Conflicts" count={rows.length + claimRows.length}>
      {rows.length + claimRows.length === 0 ? (
        <EmptyLine text="No open disagreement between sources." />
      ) : (
        <ul className="home-list">
          {claimRows.map(c => (
            <li key={c.id}>
              <a className="home-row" href={conflictHref(c.id)}>
                <span className="queue-name">{c.subject.type === 'po_line' ? `PO ${c.subject.id}` : c.subject.id}</span>
                <span className="muted small">{c.sides.map(s => s.label).join(' vs ')} · {c.delta ?? '≠'}</span>
              </a>
            </li>
          ))}
          {rows.map(({ d, c }) => (
            <li key={c.id}>
              <a className="home-row" href={caseHref(d.id)}>
                <span className="queue-name">Shipment {c.shipmentId ?? '(not attributed)'}</span>
                {c.claims.map((m, i) => (
                  <span className="harbour-claim small" key={i}>
                    <span className="muted">{claimSourceLabel(m.source)}</span>
                    <strong>{claimStatusLabel(m.status)}</strong>
                  </span>
                ))}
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
        <PartsAtRisk list={list} details={details} />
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
      <header className="harbour-welcome">
        <h1>Welcome back, {who.name.split(' ')[0]}</h1>
        <a href="#/settings" title="Change role">{who.job.split(':')[0]}</a>
      </header>
      <div className="home-grid">{cards[role]}</div>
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
      <PageHead title="Emails" lead="Review supplier drafts before sending. Pending approvals appear first." />
      <section className="panel records">
        {rows.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No emails yet</p>
            <p className="muted">Choose a part to draft your first supplier email.</p>
            <a className="btn primary" href="#/parts">Open parts</a>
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
                    <td data-label="Email">
                      <MailIcon dir="sent" state={x.state === 'draft' ? 'draft' : undefined} />{' '}
                      <strong>{x.chaseReference}</strong> {x.subject.replace(`[Chase ${x.chaseReference}] `, '')}
                      <div className="muted small">{poLabel(x.poLineId)}</div>
                    </td>
                    <td data-label="To">{x.recipient}</td>
                    <td data-label="Part">{partName(d)}</td>
                    <td data-label="State">
                      <Badge tone={x.state === 'draft' ? 'neutral' : x.state === 'frozen' ? 'ok' : 'warn'}>{x.state === 'draft' ? 'Waiting for approval' : draftStateLabel(x.state)}</Badge>
                    </td>
                    <td data-label="Sent">{send ? `${sendStatusLabel(send)}${send.sentAt ? `, ${formatStampShort(send.sentAt)}` : ''}` : '-'}</td>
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
      <PageHead title="Replies" lead="Review supplier replies and preview changes before updating the forecast." />
      <section className="panel records">
        {rows.length === 0 ? (
          <div className="empty">
            <p className="empty-title">No replies yet</p>
            <p className="muted">Supplier responses to sent emails will appear here.</p>
            <a className="btn" href="#/emails">View emails</a>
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
                    <td data-label="From">
                      <MailIcon dir="received" state="replied" /> {p.sender}
                      <div className="muted small">{proposalSourceLabel(p.source)}</div>
                    </td>
                    <td data-label="Received">{formatStampShort(p.receivedAt)}</td>
                    <td data-label="Part">{partName(d)}</td>
                    <td data-label="Reply" className="reply-quote">{p.quote ?? p.body?.slice(0, 160) ?? '-'}</td>
                    <td data-label="State">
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

export function SourcesPage({ list, details }: { list: CaseList | null; details: Map<string, CaseDetail> }) {
  const params = new URLSearchParams(window.location.hash.split('?')[1] ?? '');
  const id = params.get('evidence');
  const claimId = params.get('claim') ?? undefined;
  if (!id && (!list || details.size === 0)) return <Loading list={list} />;
  const evidence = new Map([...details.values()].flatMap(d => d.evidence.map(e => [e.id, e] as const)));
  return (
    <SourcesProvider evidence={evidence} key={`${id}|${claimId}`} initialOpen={id ? { ids: [id], title: 'Source', claimId } : null}>
      <PageHead title="Sources" lead="Trace each forecast back to its records, plans and supplier emails." />
      <SourceLibrary details={details} />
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
      <PageHead title="History" lead="See who made each decision, why, and how it affected the forecast." />
      <section className="panel records">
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
                    <td data-label="When">{formatStampShort(e.at)}</td>
                    <td data-label="Who">{e.actor}</td>
                    <td data-label="What">{eventLabel(e.type)}</td>
                    <td data-label="Part">
                      <a href={caseHref(d.id)}>{partName(d)}</a>
                    </td>
                    <td data-label="Why">{e.reason}</td>
                    <td data-label="Forecast">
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
      <PageHead title="Settings" lead="Choose the role that sets your Home layout. Permissions stay the same." />
      <section className="panel settings-panel">
        <fieldset className="choice-group role-choice">
          <legend>Home view</legend>
          {(Object.keys(ROLES) as Role[]).map((r) => (
            <label key={r} className={`role-option${role === r ? ' is-selected' : ''}`}>
              <input type="radio" name="role" value={r} checked={role === r} onChange={() => setRole(r)} />
              <span className="role-initials" aria-hidden="true">{ROLES[r].name.split(' ').map(word => word[0]).join('')}</span>
              <span>
                <span className="role-name">{ROLES[r].name}</span>
                <span className="muted small">{ROLES[r].job}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="role-footer">
          <p className="muted small">This browser saves your role, never your operator token.</p>
          <a className="btn primary" href="#/home">View Home</a>
        </div>
      </section>
    </>
  );
}
