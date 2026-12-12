import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { Evidence } from './api';
import { formatStampShort } from './format';

/** Runs a write through the operator-token gate, keeps busy and notice state in the page. */
export type Perform = <T>(
  key: string,
  action: (token: string) => Promise<T>,
  successText?: string | ((result: T) => string),
) => Promise<T | undefined>;

export interface NoticeState {
  tone: 'ok' | 'error';
  text: string;
  /** Announced to screen readers but not shown, because the page already shows the outcome. */
  silent?: boolean;
}

export function Badge({ tone = 'neutral', children }: { tone?: 'neutral' | 'risk' | 'warn' | 'replay' | 'ok'; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

/** The outcome of the last action. The region stays in the page so screen readers announce changes politely. It never scrolls the page. */
export function NoticeBanner({ notice }: { notice: NoticeState | null }) {
  return (
    <div className="notice-slot" aria-live={notice?.tone === 'error' ? 'assertive' : 'polite'} role={notice?.tone === 'error' ? 'alert' : 'status'} tabIndex={notice?.tone === 'error' ? -1 : undefined}>
      {notice && (notice.silent ? <span className="sr-only">{notice.text}</span> : <div className={`notice notice-${notice.tone}`}>{notice.text}</div>)}
    </div>
  );
}

/** Wide tables scroll inside this region. It is a tab stop only while its content really overflows. */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [overflows, setOverflows] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setOverflows(el.scrollWidth > el.clientWidth + 1);
    check();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(check);
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} className="table-scroll" role={overflows ? 'region' : undefined} aria-label={overflows ? label : undefined} tabIndex={overflows ? 0 : undefined}>
      {children}
    </div>
  );
}

/** A DOM-safe id built from a prefix and a server id (server ids can contain colons and slashes). */
export function domId(prefix: string, id: string): string {
  return `${prefix}-${id.replace(/[^A-Za-z0-9_-]/g, '_')}`;
}

export function evidenceAnchor(id: string): string {
  return domId('evidence', id);
}

export function Field({ label, children, wide }: { label: string; children: ReactNode; wide?: boolean }) {
  return (
    <div className={wide ? 'field wide' : 'field'}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

export function Disclosure({ title, hint, children, id }: { title: string; hint?: string; children: ReactNode; id?: string }) {
  return (
    <details className="disclosure" id={id}>
      <summary>
        <span className="disclosure-title">{title}</span>
        {hint && <span className="disclosure-hint">{hint}</span>}
      </summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}

// Sources: any number with evidence behind it can open this small panel without leaving the page.

interface SourcesApi {
  show: (ids: string[], title: string) => void;
}

const SourcesContext = createContext<SourcesApi | null>(null);

/** File name, the place in it, and how the value was read, from an evidence locator such as "acme/erp/open_shipments.csv:22". */
export function describeLocator(item: Evidence) {
  const how: Record<string, string> = {
    plan: 'Weekly plan row',
    inbound: 'Weekly plan inbound row',
    shipment: 'ERP shipment export row',
    purchase_order: 'SAP purchase order row',
    stock: 'SAP stock row',
    receipt: 'SAP goods receipt row',
    goods_receipt: 'SAP goods receipt row',
    bom: 'Bill of materials row',
    tracker: 'Logistics tracker row',
    reply: 'Supplier email',
  };
  const origin: Record<string, string> = {
    local_snapshot: 'local snapshot',
    gmail_metadata: 'read from Gmail',
    user_attested: 'pasted by a person',
    replay_fixture: 'demo reply, simulated',
  };
  const loc = item.locator;
  let file = loc;
  let where = '';
  if (loc.startsWith('gmail:')) {
    file = 'Gmail message';
    where = loc.slice('gmail:'.length);
  } else if (loc.startsWith('paste:')) {
    file = 'Pasted reply';
    where = loc.slice('paste:'.length);
  } else if (loc.startsWith('replay:')) {
    file = 'Demo reply';
    where = loc.slice('replay:'.length);
  } else if (loc.includes('!')) {
    const [path, sheet, row] = loc.split('!');
    file = path.split('/').pop() ?? path;
    where = row ? `sheet ${sheet}, row ${row}` : `sheet ${sheet}`;
  } else {
    const m = /^(.*?):(\d+)$/.exec(loc);
    const path = m ? m[1] : loc;
    file = path.split('/').pop() ?? path;
    where = m ? `row ${m[2]}` : '';
  }
  const kind = how[item.sourceType] ?? item.sourceType.replace(/_/g, ' ');
  const provenance = origin[item.origin] ?? item.origin.replace(/_/g, ' ');
  return { file, where, kind: kind.replace(/ row$/, ''), provenance, how: `${kind} · ${provenance}` };
}

/** One source shown as its sheet with the cited text marked, under a caption saying where it is and how it was read. */
export function EvidencePage({ item }: { item: Evidence }) {
  const where = describeLocator(item);
  return (
    <figure className="evidence-page">
      <figcaption className="evidence-meta">
        <span className="evidence-file">{where.file}</span>
        {where.where && <span className="evidence-where">{where.where}</span>}
      </figcaption>
      <div className="evidence-sheet">
        <mark className="marker">{item.excerpt}</mark>
      </div>
      <p className="evidence-how">
        <span>{where.how}</span>
        <span>{item.observedAt ? `Observed ${formatStampShort(item.observedAt)}` : 'Observation time unknown'}</span>
      </p>
    </figure>
  );
}

interface SourcesProviderProps {
  evidence: Map<string, Evidence>;
  children: ReactNode;
}

export function SourcesProvider({ evidence, children }: SourcesProviderProps) {
  const [open, setOpen] = useState<{ ids: string[]; title: string } | null>(null);
  const titleId = useId();
  const returnFocus = useRef<HTMLElement | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const show = useCallback((ids: string[], title: string) => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setOpen({ ids, title });
  }, []);

  const close = useCallback(() => {
    setOpen(null);
    returnFocus.current?.focus();
  }, []);

  useEffect(() => {
    if (open) headingRef.current?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const dialog = headingRef.current?.closest('dialog') ?? null;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || headingRef.current?.closest('[hidden]')) return;
      const activeDialog = event.target instanceof Element ? event.target.closest('dialog:modal') : null;
      if (activeDialog !== dialog) return;
      event.preventDefault();
      close();
    };
    const clear = () => setOpen(null);
    dialog?.addEventListener('close', clear);
    window.addEventListener('keydown', onKey);
    return () => {
      dialog?.removeEventListener('close', clear);
      window.removeEventListener('keydown', onKey);
    };
  }, [open, close]);

  return (
    <SourcesContext.Provider value={{ show }}>
      <div className={`with-sources${open ? ' has-panel' : ''}`}>
        <div className="with-sources-main">{children}</div>
        {open && (
          <aside className="source-panel is-open" aria-labelledby={titleId}>
            <div className="source-panel-head">
              <h2 id={titleId} tabIndex={-1} ref={headingRef}>
                {open.title}
              </h2>
              <button type="button" className="btn small-btn" onClick={close}>
                Close source
              </button>
            </div>
            <ul className="source-list">
              {open.ids.map((id) => {
                const item = evidence.get(id);
                return <li key={id}>{item ? <EvidencePage item={item} /> : <p className="muted">Source {id} is not stored with this part.</p>}</li>;
              })}
            </ul>
          </aside>
        )}
      </div>
    </SourcesContext.Provider>
  );
}

/** A small text button that opens the source panel for the given evidence ids. Renders nothing when there are none. */
export function SourceLink({ ids, title, label = 'Source' }: { ids: string[] | undefined; title: string; label?: string }) {
  const api = useContext(SourcesContext);
  if (!api || !ids || ids.length === 0) return null;
  return (
    <button type="button" className="link-btn" onClick={() => api.show(ids, title)} aria-label={label === 'Source' ? `Source: ${title}` : label}>
      {label}
    </button>
  );
}

/** Evidence ids as buttons that show each locator and excerpt in the source panel. */
export function EvidenceRefs({ ids, byId }: { ids: string[]; byId: Map<string, Evidence> }) {
  const api = useContext(SourcesContext);
  if (ids.length === 0) return <span className="muted">No source linked</span>;
  return (
    <ul className="evidence-refs">
      {ids.map((id) => {
        const item = byId.get(id);
        return (
          <li key={id}>
            <button type="button" className="link-btn" onClick={() => api?.show([id], item ? item.locator : id)}>
              {item ? item.locator : id}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
