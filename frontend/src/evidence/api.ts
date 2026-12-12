import { useEffect, useState } from 'react';
import type { EvidenceRecord, Message, SheetRows } from './types';

/** Why a source could not be shown. The viewer explains each one in a sentence. */
export type SourceFailure =
  | { kind: 'hash_mismatch'; expected?: string; actual?: string }
  | { kind: 'file_missing'; path?: string }
  | { kind: 'not_found' }
  | { kind: 'error'; text: string };

export class SourceError extends Error {
  constructor(public failure: SourceFailure) {
    super(failure.kind);
  }
}

async function get(path: string): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`);
  } catch (err) {
    throw new SourceError({ kind: 'error', text: err instanceof Error ? err.message : 'Network error' });
  }
  if (res.ok) return res;
  let body: { error?: string; detail?: unknown; expected?: string; actual?: string; path?: string } = {};
  try {
    body = await res.json();
  } catch {
    /* not JSON */
  }
  // FastAPI wraps HTTPException payloads in "detail".
  const detail = typeof body.detail === 'object' && body.detail ? (body.detail as typeof body) : body;
  const code = detail.error ?? (typeof body.detail === 'string' ? body.detail : undefined);
  if (res.status === 409 || code === 'hash_mismatch') throw new SourceError({ kind: 'hash_mismatch', expected: detail.expected, actual: detail.actual });
  if (code === 'file_missing' || code === 'message_missing') throw new SourceError({ kind: 'file_missing', path: detail.path });
  if (res.status === 404) throw new SourceError({ kind: 'not_found' });
  throw new SourceError({ kind: 'error', text: `HTTP ${res.status}` });
}

const enc = encodeURIComponent;

/**
 * A promise cache that also remembers settled values, so a source opened a second time renders in the
 * same frame with no spinner (Karim: opening a source must feel instant). Failures are not kept.
 */
function cached<T>() {
  const pending = new Map<string, Promise<T>>();
  const done = new Map<string, T>();
  return {
    get(key: string, load: () => Promise<T>): Promise<T> {
      let p = pending.get(key);
      if (!p) {
        p = load();
        p.then(
          (v) => done.set(key, v),
          () => pending.delete(key),
        );
        pending.set(key, p);
      }
      return p;
    },
    peek: (key: string): T | undefined => done.get(key),
  };
}

const records = cached<EvidenceRecord>();
const sheets = cached<SheetRows>();
const messages = cached<Message>();
const rowsKey = (docId: string, sheet: string | null | undefined, around: number, n: number) => `${docId}|${sheet ?? ''}|${around}|${n}`;

export const evidenceApi = {
  evidence: (id: string) => records.get(id, () => get(`/evidence/${enc(id)}`).then((r) => r.json() as Promise<EvidenceRecord>)),
  peekEvidence: (id: string) => records.peek(id),
  file: (docId: string) => get(`/documents/${enc(docId)}/file`).then((r) => r.arrayBuffer()),
  rows: (docId: string, sheet: string | null | undefined, around: number, n = 7) =>
    sheets.get(rowsKey(docId, sheet, around, n), () =>
      get(`/documents/${enc(docId)}/rows?${new URLSearchParams({ sheet: sheet ?? '', around: String(around), n: String(n) })}`).then(
        (r) => r.json() as Promise<SheetRows>,
      ),
    ),
  peekRows: (docId: string, sheet: string | null | undefined, around: number, n = 7) => sheets.peek(rowsKey(docId, sheet, around, n)),
  message: (id: string) => messages.get(id, () => get(`/messages/${enc(id)}`).then((r) => r.json() as Promise<Message>)),
  peekMessage: (id: string) => messages.peek(id),
};

export type Loaded<T> = { state: 'loading' } | { state: 'ok'; value: T } | { state: 'failed'; failure: SourceFailure };

export function failureOf(err: unknown): SourceFailure {
  return err instanceof SourceError ? err.failure : { kind: 'error', text: err instanceof Error ? err.message : String(err) };
}

/** Runs a loader when its key changes; drops results that arrive after the key moved on. */
export function useLoad<T>(key: string | null, load: () => Promise<T>, peek?: () => T | undefined): Loaded<T> {
  const [result, setResult] = useState<Loaded<T> & { key?: string | null }>({ state: 'loading' });
  const hit = key !== null ? peek?.() : undefined;
  useEffect(() => {
    if (key === null || hit !== undefined) return;
    let live = true;
    setResult({ state: 'loading', key });
    load().then(
      (value) => live && setResult({ state: 'ok', value, key }),
      (err) => live && setResult({ state: 'failed', failure: failureOf(err), key }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, hit !== undefined]);
  if (hit !== undefined) return { state: 'ok', value: hit };
  return result.key === key ? result : { state: 'loading' };
}
