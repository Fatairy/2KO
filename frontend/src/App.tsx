import { useCallback, useEffect, useState } from 'react';
import { api, type CaseList } from './api';
import { errorText, formatStampShort, plantName, weekOfCaseId } from './format';
import { LineBoard } from './QueuePage';
import { PumpsPage } from './PumpsPage';
import { TimelinePage } from './timeline/TimelinePage';
import { TokenProvider } from './operatorToken';
import { ClaimConflictsPage, isOpen, useClaimConflicts } from './claimConflicts';
import { countsOf, EmailsPage, HistoryPage, HomePage, RepliesPage, ROLES, SettingsPage, ShipmentsPage, SourcesPage, useDetails, useRole } from './pages';

type Page = 'home' | 'timeline' | 'parts' | 'pumps' | 'conflicts' | 'shipments' | 'emails' | 'replies' | 'sources' | 'history' | 'settings';
type Route = { page: Page; caseId: string | null; conflictId?: string | null };

const PAGES: Page[] = ['home', 'timeline', 'parts', 'pumps', 'conflicts', 'shipments', 'emails', 'replies', 'sources', 'history', 'settings'];

/** Hash routing keeps the open page across a reload without needing server rewrites. */
function parseRoute(hash: string): Route {
  const match = /^#\/cases\/(.+)$/.exec(hash);
  if (match) {
    try {
      return { page: 'parts', caseId: decodeURIComponent(match[1]) };
    } catch {
      return { page: 'parts', caseId: null };
    }
  }
  const conflict = /^#\/conflicts\/(.+)$/.exec(hash);
  if (conflict) {
    try {
      return { page: 'conflicts', caseId: null, conflictId: decodeURIComponent(conflict[1]) };
    } catch {
      return { page: 'conflicts', caseId: null };
    }
  }
  const name = hash.replace(/^#\//, '').split('?')[0] as Page;
  return { page: PAGES.includes(name) ? name : 'home', caseId: null };
}

export function App() {
  return (
    <TokenProvider>
      <Shell />
    </TokenProvider>
  );
}

const TITLES: Record<Page, string> = {
  home: 'Home',
  timeline: 'Timeline',
  parts: 'Parts',
  pumps: 'Pumps',
  conflicts: 'Conflicts',
  shipments: 'Shipments',
  emails: 'Emails',
  replies: 'Replies',
  sources: 'Sources',
  history: 'History',
  settings: 'Settings',
};

const NAV: { label: string; items: Page[] }[] = [
  { label: '', items: ['home'] },
  { label: 'Work', items: ['timeline', 'parts', 'pumps', 'conflicts', 'shipments', 'emails', 'replies'] },
  { label: 'Records', items: ['sources', 'history'] },
];

function NavIcon({ page }: { page: Page }) {
  const common = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  switch (page) {
    case 'home':
      return <svg {...common}><path d="M2.5 7.2 8 2.8l5.5 4.4V13a.5.5 0 0 1-.5.5H9.6V10H6.4v3.5H3a.5.5 0 0 1-.5-.5Z" /></svg>;
    case 'timeline':
      return <svg {...common}><path d="M2 4h5M2 8h9M2 12h6" /><circle cx="12.5" cy="4" r="1.4" /><path d="M14 12.5h-3" /></svg>;
    case 'parts':
      return <svg {...common}><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M5 11V8M8 11V5.5M11 11V9" /></svg>;
    case 'pumps':
      return <svg {...common}><circle cx="8" cy="8" r="5.8" /><circle cx="8" cy="8" r="1.4" /><path d="M8 6.6V2.2M9.2 8.7l3.8 2.2M6.8 8.7 3 10.9" /></svg>;
    case 'conflicts':
      return <svg {...common}><rect x="1.8" y="4" width="5" height="8" rx="1" /><rect x="9.2" y="4" width="5" height="8" rx="1" /><path d="M8 2.5v11" strokeDasharray="1.6 1.6" /></svg>;
    case 'shipments':
      return <svg {...common}><path d="M1.5 4.5h8v6h-8zM9.5 7h3l2 2v1.5h-5" /><circle cx="4.5" cy="11.5" r="1.3" /><circle cx="12" cy="11.5" r="1.3" /></svg>;
    case 'emails':
      return <svg {...common}><rect x="2" y="3.5" width="12" height="9" rx="1.5" /><path d="m2.5 4.5 5.5 4 5.5-4" /></svg>;
    case 'replies':
      return <svg {...common}><path d="M6.5 4 3 7.5 6.5 11" /><path d="M3.5 7.5H10a3.5 3.5 0 0 1 3.5 3.5v1" /></svg>;
    case 'sources':
      return <svg {...common}><path d="M4 2h5.5L12.5 5v9h-8.5Z" /><path d="M9.5 2v3h3M6 8.5h4.5M6 11h3" /></svg>;
    case 'history':
      return <svg {...common}><circle cx="8" cy="8" r="5.8" /><path d="M8 4.8V8l2.2 1.4" /></svg>;
    default:
      return <svg {...common}><circle cx="8" cy="8" r="2.2" /><path d="M8 1.8v1.6M8 12.6v1.6M1.8 8h1.6M12.6 8h1.6M3.6 3.6l1.1 1.1M11.3 11.3l1.1 1.1M3.6 12.4l1.1-1.1M11.3 4.7l1.1-1.1" /></svg>;
  }
}

function Shell() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const [list, setList] = useState<CaseList | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [role, setRole] = useRole();

  useEffect(() => {
    const onHash = () => {
      // Only "#/..." hashes are app routes. Any other fragment leaves the current page as it is.
      if (window.location.hash.startsWith('#/') || window.location.hash === '') {
        setRoute(parseRoute(window.location.hash));
        setTick((n) => n + 1);
      }
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const loadList = useCallback(async () => {
    try {
      setList(await api.listCases());
      setListError(null);
    } catch (err) {
      setListError(errorText(err));
    }
    setTick((n) => n + 1);
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const details = useDetails(list, tick);
  const counts = countsOf(list, details);
  const { conflicts: claimConflicts } = useClaimConflicts();
  const badge: Partial<Record<Page, { n: number; tone: string }>> = {
    parts: { n: counts.atRisk, tone: 'is-short' },
    emails: { n: counts.emails, tone: 'is-act' },
    replies: { n: counts.replies, tone: 'is-act' },
    shipments: { n: counts.disputes, tone: 'is-warn' },
    conflicts: { n: (claimConflicts ?? []).filter((c) => isOpen(c) && c.facts.history !== true).length, tone: 'is-warn' },
  };
  const mode = list?.mode ?? null;
  const plant = list?.cases[0] ? plantName(list.cases[0].plant) : 'Hamburg plant';
  const week = list?.cases[0] ? weekOfCaseId(list.cases[0].id) : null;
  const navLink = (page: Page) => {
    const active = route.page === page;
    const b = badge[page];
    return (
      <li key={page}>
        <a href={`#/${page}`} className={active ? 'is-active' : undefined} aria-current={active ? 'page' : undefined}>
          <span className="side-item">
            <NavIcon page={page} />
            {TITLES[page]}
          </span>
          {b && b.n > 0 && (
            <span className={`side-count ${b.tone}`}>
              {b.n}
              <span className="sr-only"> open</span>
            </span>
          )}
        </a>
      </li>
    );
  };

  let body;
  // Raj's home is the shortage timeline (Karim: "this is the main feature").
  const page: Page = route.page === 'home' && role === 'raj' ? 'timeline' : route.page;
  switch (page) {
    case 'timeline':
      body = <TimelinePage />;
      break;
    case 'parts':
      body = <LineBoard list={list} listError={listError} mode={mode} onListChanged={loadList} caseId={route.caseId} details={details} />;
      break;
    case 'pumps':
      body = <PumpsPage list={list} />;
      break;
    case 'conflicts':
      body = <ClaimConflictsPage list={list} focusId={route.conflictId ?? null} />;
      break;
    case 'shipments':
      body = <ShipmentsPage list={list} details={details} />;
      break;
    case 'emails':
      body = <EmailsPage list={list} details={details} />;
      break;
    case 'replies':
      body = <RepliesPage list={list} details={details} />;
      break;
    case 'sources':
      body = <SourcesPage list={list} details={details} />;
      break;
    case 'history':
      body = <HistoryPage list={list} details={details} />;
      break;
    case 'settings':
      body = <SettingsPage role={role} setRole={setRole} />;
      break;
    default:
      body = <HomePage role={role} list={list} details={details} />;
  }

  return (
    <div className="app">
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById('main')?.focus();
        }}
      >
        Skip to content
      </a>
      <aside className="sidebar" aria-label="Navigation">
        <a className="brand" href="#/home">
          <svg className="brand-mark" width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
            <rect x="1" y="1" width="20" height="20" rx="5" fill="currentColor" />
            <path d="M6 14.5h2.4l1.6-5 2 7 1.6-4h2.4" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          Shortage Radar
        </a>
        <nav className="side-nav" aria-label="Pages">
          {NAV.map((group) => (
            <div key={group.label || 'main'} className="side-group">
              {group.label && <p className="side-label">{group.label}</p>}
              <ul>{group.items.map(navLink)}</ul>
            </div>
          ))}
        </nav>
        <div className="side-foot">
          <ul className="side-settings">{navLink('settings')}</ul>
          <p className="side-role">
            <span className="muted small">Viewing as</span> {ROLES[role].name}
          </p>
          {mode === 'replay' && <span className="mode-chip mode-demo">Demo mode: emails are simulated</span>}
          {mode === 'fixture' && <span className="mode-chip">Read-only: changes are refused</span>}
          {mode === 'live' && <span className="mode-chip mode-live">Live mode</span>}
          <p className="side-note">Nothing is sent or changed without your approval.</p>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <p className="topbar-title">{TITLES[page]}</p>
          <p className="topbar-meta">
            <span>{plant}</span>
            {week && <span>Week {week}</span>}
            <span>{list?.asOf ? `Data from ${formatStampShort(list.asOf)}` : list ? 'No plant data yet' : 'Loading…'}</span>
          </p>
        </header>
        <main id="main" className="page" tabIndex={-1}>
          {body}
        </main>
      </div>
    </div>
  );
}
