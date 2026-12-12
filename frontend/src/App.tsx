import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type CaseList } from './api';
import { errorText } from './format';
import { LineBoard } from './QueuePage';
import { ShipmentsPage } from './ShipmentsPage';
import { ContactsPage } from './ContactsPage';
import { TimelinePage } from './timeline/TimelinePage';
import { PageHead } from './PageHead';
import { ClaimConflictsPage, isOpen, useClaimConflicts } from './claimConflicts';
import { countsOf, EmailsPage, HistoryPage, HomePage, RepliesPage, ROLES, SettingsPage, SourcesPage, useDetails, useRole } from './pages';
import { useTheme, type Theme } from './theme';

const PAGES = ['home', 'overview', 'timeline', 'pumps', 'conflicts', 'parts', 'shipments', 'contacts', 'emails', 'replies', 'sources', 'history', 'settings'] as const;
type Page = typeof PAGES[number];
type Route = { page: Page; caseId: string | null; actions?: boolean; conflictId?: string };

/** Hash routing keeps the open page across a reload without needing server rewrites. */
function parseRoute(hash: string): Route {
  const path = hash.split('?')[0];
  const match = /^#\/(cases|actions|conflicts)\/(.+)$/.exec(path);
  if (match) {
    try {
      if (match[1] === 'conflicts') return { page: 'conflicts', caseId: null, conflictId: decodeURIComponent(match[2]) };
      return { page: 'parts', caseId: decodeURIComponent(match[2]), actions: match[1] === 'actions' };
    } catch {
      return { page: match[1] === 'conflicts' ? 'conflicts' : 'parts', caseId: null };
    }
  }
  const name = path.replace(/^#\//, '') as Page;
  if (name === 'overview') return { page: 'home', caseId: null };
  if (name === 'timeline') return { page: 'parts', caseId: null };
  return { page: PAGES.includes(name) ? name : 'home', caseId: null };
}

export function App() {
  return <Shell />;
}

const TITLES: Record<Page, string> = {
  home: 'Home',
  overview: 'Overview',
  timeline: 'Timeline',
  pumps: 'Pumps',
  conflicts: 'Conflicts',
  parts: 'Parts',
  shipments: 'Shipments',
  contacts: 'Contacts',
  emails: 'Emails',
  replies: 'Replies',
  sources: 'Sources',
  history: 'History',
  settings: 'Settings',
};

const PRIMARY: Page[] = ['home', 'pumps', 'parts', 'shipments', 'replies'];
const RECORDS: Page[] = ['contacts', 'emails', 'conflicts', 'sources', 'history'];

function NavIcon({ page }: { page: Page }) {
  const common = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  switch (page) {
    case 'timeline':
      return <svg {...common}><path d="M2 4h5M2 8h9M2 12h6" /><circle cx="12.5" cy="4" r="1.4" /><path d="M14 12.5h-3" /></svg>;
    case 'pumps':
      return <svg {...common}><circle cx="8" cy="8" r="5.8" /><circle cx="8" cy="8" r="1.4" /><path d="M8 6.6V2.2M9.2 8.7l3.8 2.2M6.8 8.7 3 10.9" /></svg>;
    case 'conflicts':
      return <svg {...common}><rect x="1.8" y="4" width="5" height="8" rx="1" /><rect x="9.2" y="4" width="5" height="8" rx="1" /><path d="M8 2.5v11" strokeDasharray="1.6 1.6" /></svg>;
    case 'overview':
    case 'home':
      return <svg {...common}><path d="M2.5 7.2 8 2.8l5.5 4.4V13a.5.5 0 0 1-.5.5H9.6V10H6.4v3.5H3a.5.5 0 0 1-.5-.5Z" /></svg>;
    case 'parts':
      return <svg {...common}><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M5 11V8M8 11V5.5M11 11V9" /></svg>;
    case 'shipments':
      return <svg {...common}><path d="M1.5 4.5h8v6h-8zM9.5 7h3l2 2v1.5h-5" /><circle cx="4.5" cy="11.5" r="1.3" /><circle cx="12" cy="11.5" r="1.3" /></svg>;
    case 'contacts':
      return <svg {...common}><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><circle cx="6" cy="6.5" r="1.3" /><path d="M3.8 10.6a2.3 2.3 0 0 1 4.4 0M9.4 6.5H12M9.4 9H12" /></svg>;
    case 'emails':
      return <svg {...common}><rect x="2" y="3.5" width="12" height="9" rx="1.5" /><path d="m2.5 4.5 5.5 4 5.5-4" /></svg>;
    case 'replies':
      return <svg {...common}><path d="M6.5 4 3 7.5 6.5 11" /><path d="M3.5 7.5H10a3.5 3.5 0 0 1 3.5 3.5v1" /></svg>;
    case 'sources':
      return <svg {...common}><path d="M4 2h5.5L12.5 5v9h-8.5Z" /><path d="M9.5 2v3h3M6 8.5h4.5M6 11h3" /></svg>;
    case 'history':
      return <svg {...common}><circle cx="8" cy="8" r="5.8" /><path d="M8 4.8V8l2.2 1.4" /></svg>;
    default:
      return <svg {...common}><path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" /><circle cx="5.5" cy="4.5" r="1.3" fill="currentColor" /><circle cx="10.5" cy="8" r="1.3" fill="currentColor" /><circle cx="6.5" cy="11.5" r="1.3" fill="currentColor" /></svg>;
  }
}

function ThemeIcon({ theme }: { theme: Theme }) {
  const common = { width: 17, height: 17, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  if (theme === 'dark') {
    return (
      <svg {...common}>
        <circle cx="8" cy="8" r="2.6" />
        <path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M3.6 12.4l1-1M11.4 4.6l1-1" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M13 10.2A5.5 5.5 0 0 1 5.8 3a5.5 5.5 0 1 0 7.2 7.2Z" />
    </svg>
  );
}

function Shell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const more = useRef<HTMLLIElement>(null);
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const [list, setList] = useState<CaseList | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const [liveVersion, setLiveVersion] = useState(0);
  const [updatePending, setUpdatePending] = useState(false);
  const listRequest = useRef(0);
  const [role, setRole] = useRole();
  const [theme, toggleTheme, setTheme] = useTheme();

  // The fixed dock stays reachable even at the bottom of a long list.
  // Keep in-page focus restoration for transitions between a part and its actions.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [route.page]);

  useEffect(() => {
    if (!menuOpen) return;
    const dismiss = (event: Event) => {
      if (event.target instanceof Node && !more.current?.contains(event.target)) setMenuOpen(false);
    };
    document.addEventListener('pointerdown', dismiss);
    document.addEventListener('focusin', dismiss);
    return () => {
      document.removeEventListener('pointerdown', dismiss);
      document.removeEventListener('focusin', dismiss);
    };
  }, [menuOpen]);

  useEffect(() => {
    const onHash = () => {
      // Only "#/..." hashes are app routes. Any other fragment leaves the current page as it is.
      if (window.location.hash.startsWith('#/') || window.location.hash === '') {
        setRoute(parseRoute(window.location.hash));
        setMenuOpen(false);
        setTick((n) => n + 1);
      }
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const loadList = useCallback(async () => {
    const request = ++listRequest.current;
    try {
      const next = await api.listCases();
      if (request !== listRequest.current) return;
      setList(next);
      setListError(null);
    } catch (err) {
      if (request !== listRequest.current) return;
      setListError(errorText(err));
    }
    setTick((n) => n + 1);
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  // The scheduled job is the only automatic writer. Tabs just watch the live snapshot.
  useEffect(() => {
    if (list?.mode !== 'live') return;
    let disposed = false;
    let checking = false;
    const check = async () => {
      if (checking || document.hidden) return;
      const request = listRequest.current;
      checking = true;
      try {
        const next = await api.listCases();
        if (disposed || request !== listRequest.current || next.mode !== 'live') return;
        const changed = next.snapshotId !== list.snapshotId;
        // Preserve unsaved reviews, drafts, allocation previews and open evidence.
        const reviewing = route.actions || document.querySelector(
          '.tlm-drawer.on, .source-panel.is-open, [role="dialog"]:not([hidden]), .tlm-pp .notice, ' +
          'main input:focus, main [aria-busy="true"]'
        ) || Array.from(document.querySelectorAll<HTMLTextAreaElement>('main textarea')).some(
          field => field.value && field.getClientRects().length > 0
        );
        setUpdatePending(changed && Boolean(reviewing));
        if (changed && reviewing) return;
        if (changed) setLiveVersion(v => v + 1);
        if (changed || next.lastRefresh?.attemptedAt !== list.lastRefresh?.attemptedAt) {
          setList(next);
          setListError(null);
        }
      } catch {
        // A temporary disconnect should leave the current forecast available.
      } finally {
        checking = false;
      }
    };
    const timer = window.setInterval(check, 20_000);
    document.addEventListener('visibilitychange', check);
    if (updatePending) void check();
    return () => {
      disposed = true;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', check);
    };
  }, [list, route, updatePending]);

  // Emails and Replies: the backend watches Gmail every minute; reload what they show at the same pace.
  useEffect(() => {
    if (route.page !== 'emails' && route.page !== 'replies') return;
    const timer = window.setInterval(() => {
      if (!document.hidden) void loadList();
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [route.page, loadList]);

  const { details, detailsLoaded } = useDetails(list, tick);
  const counts = countsOf(list, details);
  const { conflicts: claimConflicts } = useClaimConflicts(liveVersion);
  const morePages = RECORDS;
  const badge: Partial<Record<Page, { n: number; tone: string }>> = {
    parts: { n: counts.atRisk, tone: 'is-short' },
    emails: { n: counts.emails, tone: 'is-act' },
    replies: { n: counts.replies, tone: 'is-act' },
    shipments: { n: counts.disputes, tone: 'is-warn' },
    conflicts: { n: (claimConflicts ?? []).filter(c => isOpen(c) && c.facts.history !== true).length, tone: 'is-warn' },
  };
  const mode = list?.mode ?? null;
  const navLink = (page: Page) => {
    const active = route.page === page;
    const b = badge[page];
    return (
      <li key={page}>
        <a href={`#/${page}`} aria-current={active ? 'page' : undefined} onClick={() => {
          if (menuOpen) menuButton.current?.focus();
          setMenuOpen(false);
        }}>
          <NavIcon page={page} />
          {TITLES[page]}
          {b && b.n > 0 && (
            <span className={`nav-count ${b.tone}`}>
              {b.n}
              <span className="sr-only"> open</span>
            </span>
          )}
        </a>
      </li>
    );
  };

  let body;
  switch (route.page) {
    case 'pumps':
      body = <>
        <PageHead title="Pumps" lead="See how long each pump can run and which parts limit production." />
        <TimelinePage view="pumps" list={list} />
      </>;
      break;
    case 'conflicts':
      body = <>
        <PageHead title="Conflicts" lead="Compare sources that disagree and review the evidence before choosing a value." />
        <ClaimConflictsPage list={list} focusId={route.conflictId ?? null} />
      </>;
      break;
    case 'parts':
      body = <LineBoard list={list} listError={listError} mode={mode} onListChanged={loadList} caseId={route.caseId} showActions={route.actions ?? false} details={details} />;
      break;
    case 'shipments':
      body = <ShipmentsPage list={list} listError={listError} details={details} detailsLoaded={detailsLoaded} />;
      break;
    case 'contacts':
      body = <ContactsPage />;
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
      body = <SettingsPage role={role} setRole={setRole} theme={theme} setTheme={setTheme} />;
      break;
    default:
      body = <HomePage role={role} list={list} details={details} />;
  }

  return (
    <div className="app harbour">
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
      <header className="app-bar" onKeyDown={event => {
        if (event.key === 'Escape' && menuOpen) {
          setMenuOpen(false);
          menuButton.current?.focus();
        }
      }}>
        <a className="brand" href="#/home" onClick={() => setMenuOpen(false)}>
          <svg className="brand-mark" width="26" height="26" viewBox="0 0 32 32" fill="none" shapeRendering="geometricPrecision" aria-hidden="true">
            <g fill="currentColor">
              <rect x="6" y="4.5" width="5" height="8.5" rx="1.2" />
              <rect x="6" y="19" width="5" height="8.5" rx="1.2" />
              <polygon points="12.5,13 20.5,4.5 26.5,4.5 18.5,13" />
              <polygon points="12.5,19 18.5,19 26.5,27.5 20.5,27.5" />
            </g>
            <rect x="5" y="14.75" width="22" height="2.5" rx="1.25" fill="var(--brand-waterline, #5cb4ff)" />
          </svg>
          Keel
        </a>
        <nav className="app-nav" aria-label="Pages">
          <ul>
            {PRIMARY.map(navLink)}
            <li className="nav-more" ref={more}>
              <button type="button" ref={menuButton} aria-expanded={menuOpen} aria-controls="record-links"
                className={morePages.includes(route.page) ? 'is-current' : undefined}
                onClick={() => setMenuOpen(open => !open)}>
                <svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true">
                  <circle cx="3" cy="9" r="1.6" /><circle cx="9" cy="9" r="1.6" /><circle cx="15" cy="9" r="1.6" />
                </svg>
                More
              </button>
              <ul id="record-links" hidden={!menuOpen}>{morePages.map(navLink)}</ul>
            </li>
          </ul>
        </nav>
        <div className="nav-actions">
          <button
            type="button"
            className="nav-theme"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            aria-pressed={theme === 'dark'}
          >
            <ThemeIcon theme={theme} />
          </button>
          <a className="nav-profile" href="#/settings" aria-label={`Settings, viewing as ${ROLES[role].name}`}
            title={`Settings · Viewing as ${ROLES[role].name}`} aria-current={route.page === 'settings' ? 'page' : undefined}>
            <span className="profile-initials">{ROLES[role].name.split(' ').map(word => word[0]).join('')}</span>
            <span className="profile-name">{ROLES[role].name}</span>
          </a>
        </div>
      </header>
      {mode === 'replay' && <span className="mode-chip mode-demo">Demo mode: emails are simulated</span>}
      {mode === 'fixture' && <span className="mode-chip">Read-only</span>}
      {updatePending && <p className="notice" role="status">New forecast available. Finish your review to see the update.</p>}
      <main key={liveVersion} id="main" className="page" tabIndex={-1}>{body}</main>
    </div>
  );
}
