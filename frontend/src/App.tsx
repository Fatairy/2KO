import { useCallback, useEffect, useState } from 'react';
import { api, type CaseList } from './api';
import { CasePage } from './CasePage';
import { LoopCasePage, LoopListPage } from './LoopPage';
import { errorText } from './format';
import { QueuePage } from './QueuePage';
import { TokenProvider } from './operatorToken';

type Route = { name: 'queue' } | { name: 'case'; caseId: string } | { name: 'loop' } | { name: 'loopCase'; caseId: string };

/** Hash routing keeps the case open across a reload without needing server rewrites. */
function parseRoute(hash: string): Route {
  if (hash === '#/loop') return { name: 'loop' };
  const loop = /^#\/loop\/(.+)$/.exec(hash);
  if (loop) {
    try {
      return { name: 'loopCase', caseId: decodeURIComponent(loop[1]) };
    } catch {
      return { name: 'loop' };
    }
  }
  const match = /^#\/cases\/(.+)$/.exec(hash);
  if (match) {
    try {
      return { name: 'case', caseId: decodeURIComponent(match[1]) };
    } catch {
      return { name: 'queue' };
    }
  }
  return { name: 'queue' };
}

export function App() {
  return (
    <TokenProvider>
      <Shell />
    </TokenProvider>
  );
}

function Shell() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const [list, setList] = useState<CaseList | null>(null);
  const [listError, setListError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => {
      // Only "#/..." hashes are app routes. Any other fragment leaves the current page as it is.
      if (window.location.hash.startsWith('#/') || window.location.hash === '') {
        setRoute(parseRoute(window.location.hash));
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
  }, []);

  // Reload the queue on start and whenever the route changes, so review states are current after a case visit.
  useEffect(() => {
    void loadList();
  }, [loadList, route.name]);

  const mode = list?.mode ?? null;

  return (
    <>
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
      <header className="app-header">
        <a className="brand" href="#/">
          Shortage Radar
        </a>
        <a className="nav-link" href="#/loop">
          Supplier loop
        </a>
        {mode === 'replay' && <span className="mode-chip mode-demo">Demo mode: emails are simulated</span>}
        {mode === 'fixture' && <span className="mode-chip">Read-only: changes are refused</span>}
        {mode === 'live' && <span className="mode-chip mode-live">Live mode</span>}
      </header>

      <main id="main" className="page" tabIndex={-1}>
        {route.name === 'loop' ? (
          <LoopListPage />
        ) : route.name === 'loopCase' ? (
          <LoopCasePage key={route.caseId} caseId={route.caseId} />
        ) : route.name === 'case' ? (
          <CasePage key={route.caseId} caseId={route.caseId} mode={mode} />
        ) : (
          <QueuePage list={list} listError={listError} mode={mode} onListChanged={loadList} />
        )}
      </main>
    </>
  );
}
