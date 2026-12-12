import { useCallback, useEffect, useState } from 'react';
import { api, type CaseList } from './api';
import { CasePage } from './CasePage';
import { errorText, modeLabel } from './format';
import { QueuePage } from './QueuePage';
import { TokenProvider } from './operatorToken';

type Route = { name: 'queue' } | { name: 'case'; caseId: string };

/** Hash routing keeps the case open across a reload without needing server rewrites. */
function parseRoute(hash: string): Route {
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
          2KO Shortage Radar
        </a>
        {list && <span className="mode-chip">{modeLabel(list.mode)} mode</span>}
      </header>

      {mode === 'replay' && (
        <div className="banner banner-replay" role="note">
          <strong>Replay mode.</strong> Supplier sends and replies are simulated and labelled. No email reaches a supplier.
        </div>
      )}
      {mode === 'fixture' && (
        <div className="banner" role="note">
          <strong>Fixture mode.</strong> Read-only. Changes are refused.
        </div>
      )}

      <main id="main" className="page" tabIndex={-1}>
        {route.name === 'case' ? (
          <CasePage key={route.caseId} caseId={route.caseId} mode={mode} />
        ) : (
          <QueuePage list={list} listError={listError} mode={mode} onListChanged={loadList} />
        )}
      </main>
    </>
  );
}
