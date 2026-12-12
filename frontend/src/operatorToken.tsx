// Operator token handling. The token is held only in a React ref (memory for this page).
// It is never written to localStorage, sessionStorage, cookies or the URL.
//
// write(action) asks for the token before the first write. A 401 clears the held token and
// reopens the prompt; the action is retried only after the user confirms a token again.

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, WriteCancelled } from './api';

export type WriteFn = <T>(action: (token: string) => Promise<T>) => Promise<T>;

interface Prompt {
  message: string;
  resolve: (token: string | null) => void;
}

const WriterContext = createContext<WriteFn | null>(null);
// Background jobs (the automatic Gmail check) use the held token only and never open the prompt.
const HeldTokenContext = createContext<(() => string | null) | null>(null);

export function TokenProvider({ children }: { children: ReactNode }) {
  const tokenRef = useRef<string | null>(null);
  const [prompt, setPrompt] = useState<Prompt | null>(null);

  const ask = useCallback(
    (message: string) => new Promise<string | null>((resolve) => setPrompt({ message, resolve })),
    [],
  );

  const write = useCallback<WriteFn>(
    async (action) => {
      let token = tokenRef.current;
      if (!token) {
        const entered = await ask('Enter the operator token to make changes.');
        if (!entered) throw new WriteCancelled();
        token = entered;
        tokenRef.current = entered;
      }
      try {
        return await action(token);
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 401) throw err;
        tokenRef.current = null;
        const retry = await ask('The operator token was missing or wrong. Paste it again to retry this action.');
        if (!retry) throw new WriteCancelled();
        tokenRef.current = retry;
        return action(retry);
      }
    },
    [ask],
  );

  const held = useCallback(() => tokenRef.current, []);
  return (
    <HeldTokenContext.Provider value={held}>
    <WriterContext.Provider value={write}>
      {children}
      {prompt && (
        <TokenDialog
          message={prompt.message}
          onDone={(token) => {
            prompt.resolve(token);
            setPrompt(null);
          }}
        />
      )}
    </WriterContext.Provider>
    </HeldTokenContext.Provider>
  );
}

export function useWriter(): WriteFn {
  const write = useContext(WriterContext);
  if (!write) throw new Error('useWriter must be used inside TokenProvider');
  return write;
}

/** The operator token if one was already entered, else null. Never prompts. */
export function useHeldToken(): () => string | null {
  const held = useContext(HeldTokenContext);
  if (!held) throw new Error('useHeldToken must be used inside TokenProvider');
  return held;
}

function TokenDialog({ message, onDone }: { message: string; onDone: (token: string | null) => void }) {
  const [value, setValue] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onDone(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onDone]);

  return (
    <div className="modal-backdrop">
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="token-title" aria-describedby="token-desc">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            onDone(value.trim() || null);
          }}
        >
          <h2 id="token-title">Operator token</h2>
          <p id="token-desc">
            {message} The backend prints this token when it starts. It stays in memory on this page and is never stored.
          </p>
          <label htmlFor="token-input">Operator token</label>
          <input
            id="token-input"
            ref={inputRef}
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
          <div className="actions">
            <button type="submit" className="btn primary">
              Use token
            </button>
            <button type="button" className="btn" onClick={() => onDone(null)}>
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
