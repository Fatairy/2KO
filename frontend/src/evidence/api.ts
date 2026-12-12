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
const records = new Map<string, Promise<EvidenceRecord>>();

export const evidenceApi = {
  evidence(id: string): Promise<EvidenceRecord> {
    let p = records.get(id);
    if (!p) {
      p = get(`/evidence/${enc(id)}`).then((r) => r.json() as Promise<EvidenceRecord>);
      p.catch(() => records.delete(id));
      records.set(id, p);
    }
    return p;
  },
  file: (docId: string) => get(`/documents/${enc(docId)}/file`).then((r) => r.arrayBuffer()),
  rows: (docId: string, sheet: string | null | undefined, around: number, n = 7) =>
    get(`/documents/${enc(docId)}/rows?${new URLSearchParams({ sheet: sheet ?? '', around: String(around), n: String(n) })}`).then(
      (r) => r.json() as Promise<SheetRows>,
    ),
  message: (id: string) => get(`/messages/${enc(id)}`).then((r) => r.json() as Promise<Message>),
};

export type Loaded<T> = { state: 'loading' } | { state: 'ok'; value: T } | { state: 'failed'; failure: SourceFailure };

export function failureOf(err: unknown): SourceFailure {
  return err instanceof SourceError ? err.failure : { kind: 'error', text: err instanceof Error ? err.message : String(err) };
}

/** Runs a loader when its key changes; drops results that arrive after the key moved on. */
export function useLoad<T>(key: string | null, load: () => Promise<T>): Loaded<T> {
  const [result, setResult] = useState<Loaded<T> & { key?: string | null }>({ state: 'loading' });
  useEffect(() => {
    if (key === null) return;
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
  }, [key]);
  return result.key === key ? result : { state: 'loading' };
}
