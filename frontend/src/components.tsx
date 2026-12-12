import { useEffect, useRef, type ReactNode } from 'react';
import type { Evidence } from './api';

/** Runs a write through the operator-token gate, keeps busy and notice state in the page. */
export type Perform = <T>(
  key: string,
  action: (token: string) => Promise<T>,
  successText?: string | ((result: T) => string),
) => Promise<T | undefined>;

export interface NoticeState {
  tone: 'ok' | 'error';
  text: string;
}

export function Badge({ tone = 'neutral', children }: { tone?: 'neutral' | 'risk' | 'warn' | 'replay' | 'ok'; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function NoticeBanner({ notice }: { notice: NoticeState | null }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (notice) ref.current?.scrollIntoView({ block: 'nearest' });
  }, [notice]);
  if (!notice) return <div ref={ref} className="notice-slot" aria-live="polite" />;
  return (
    <div ref={ref} className={`notice notice-${notice.tone}`} role={notice.tone === 'error' ? 'alert' : 'status'}>
      {notice.text}
    </div>
  );
}

export function Section({ id, title, children, note }: { id: string; title: string; children: ReactNode; note?: ReactNode }) {
  return (
    <section className="panel" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {note && <div className="panel-note">{note}</div>}
      {children}
    </section>
  );
}

/** Wide tables scroll inside this region; the page itself never scrolls sideways. */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="table-scroll" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  );
}

/** A DOM-safe id built from a prefix and a server id (server ids can contain colons). */
export function domId(prefix: string, id: string): string {
  return `${prefix}-${id.replace(/[^A-Za-z0-9_-]/g, '_')}`;
}

export function evidenceAnchor(id: string): string {
  return domId('evidence', id);
}

/** Evidence ids rendered as links to the evidence list, each shown with its original locator. */
/** Moves to the evidence entry in place. The URL hash stays unchanged so the app route is kept. */
export function focusInPlace(elementId: string): void {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.scrollIntoView({ block: 'start' });
  el.focus({ preventScroll: true });
}

export function EvidenceRefs({ ids, byId }: { ids: string[]; byId: Map<string, Evidence> }) {
  if (ids.length === 0) return <span className="muted">No source rows linked</span>;
  return (
    <ul className="evidence-refs">
      {ids.map((id) => {
        const item = byId.get(id);
        const target = evidenceAnchor(id);
        return (
          <li key={id}>
            <a
              href={`#${target}`}
              onClick={(event) => {
                event.preventDefault();
                focusInPlace(target);
              }}
            >
              {item ? item.locator : id}
            </a>
            {item && <span className="muted"> ({item.sourceType})</span>}
          </li>
        );
      })}
    </ul>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
