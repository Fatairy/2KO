import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import type { Evidence } from './api';
import { evidenceApi } from './evidence/api';
import { EvidenceViewer } from './evidence/EvidenceViewer';
import { SourceIcon, sourceKindOf, type SourceKind } from './evidence/icons';
import { prefetchSource } from './evidence/registry';
import { formatStampShort } from './format';

/** Runs a write, keeps busy and notice state in the page. */
export type Perform = <T>(
  key: string,
  action: () => Promise<T>,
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
  /** claimId names the claim the person asked about, so the viewer lights its value in a row that backs several. */
  show: (ids: string[], title: string, claimId?: string) => void;
  /** The icon kind of a source (PDF, scan, sheet, mail in or out), from what the page or the cache knows. */
  kindOf: (id: string) => SourceKind;
}

const SourcesContext = createContext<SourcesApi | null>(null);

/** Opens the docked source panel from any element (a day block, an icon, a number). Null outside a SourcesProvider. */
export const useSources = () => useContext(SourcesContext);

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
  const raw = item.locator as unknown;
  const itemFile = (item as { file?: string }).file;
  const baseFile = itemFile ? itemFile.split('/').pop() ?? itemFile : '';
  let file = '';
  let where = '';
  if (raw && typeof raw === 'object' && 'kind' in raw) {
    const structured = raw as { kind?: unknown; page?: unknown; sheet?: unknown; row?: unknown; messageId?: unknown };
    if (structured.kind === 'page_box') {
      file = baseFile || 'PDF';
      where = structured.page != null ? `page ${String(structured.page)}` : '';
    } else if (structured.kind === 'table_row') {
      file = baseFile || 'Table';
      const row = structured.row != null ? `row ${String(structured.row)}` : '';
      where = structured.sheet ? `sheet ${String(structured.sheet)}${row ? `, ${row}` : ''}` : row;
    } else if (structured.kind === 'message_span') {
      file = 'Gmail message';
      where = structured.messageId != null ? String(structured.messageId) : '';
    } else {
      file = baseFile || String(structured.kind ?? 'Source');
    }
  } else {
    const loc = typeof raw === 'string' ? raw : raw && typeof raw === 'object' && 'messageId' in raw ? `gmail:${String((raw as { messageId: unknown }).messageId)}` : JSON.stringify(raw ?? '');
    file = loc;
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
  /** Shown in the docked panel until the person opens another source. */
  defaultSource?: { ids: string[]; title: string } | null;
  /** Opened on arrival, for example from a link to one source. */
  initialOpen?: { ids: string[]; title: string; claimId?: string } | null;
  /** Open sources as a pop-up in the middle of the screen, over a dimmed page, so the page never reflows.
   *  The default everywhere; `overlay={false}` keeps the old docked side column. */
  overlay?: boolean;
}

export function SourcesProvider({ evidence, children, defaultSource = null, initialOpen = null, overlay = true }: SourcesProviderProps) {
  const [open, setOpen] = useState<{ ids: string[]; title: string; claimId?: string } | null>(initialOpen);
  // The last source stays mounted (hidden) after Close, so opening it again is instant.
  const [last, setLast] = useState(initialOpen);
  useEffect(() => {
    if (open) setLast(open);
  }, [open]);
  const kindOf = useCallback(
    (id: string): SourceKind => {
      const item = evidence.get(id);
      if (item) return sourceKindOf(item.sourceType, item.origin);
      const rec = evidenceApi.peekEvidence(id);
      return rec ? sourceKindOf(rec.evidence.sourceType, rec.evidence.origin) : 'doc';
    },
    [evidence],
  );
  const titleId = useId();
  const returnFocus = useRef<HTMLElement | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const show = useCallback((ids: string[], title: string, claimId?: string) => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setOpen({ ids, title, claimId });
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

  // Over the page there is no docked default: the panel shows only an opened source.
  const shown: { ids: string[]; title: string; claimId?: string } | null = open ?? (overlay ? null : defaultSource);
  const panel = shown ?? last;
  const aside = panel && (
    <aside className={`source-panel${open ? ' is-open' : ' is-default'}`} aria-labelledby={titleId} hidden={!shown}
      role={overlay && open ? 'dialog' : undefined} aria-modal={overlay && open ? true : undefined}>
      <div className="source-panel-head">
        <h2 id={titleId} tabIndex={-1} ref={headingRef}>
          {panel.title}
        </h2>
        {open && <button type="button" className="btn small-btn" onClick={close}>
          Close source
        </button>}
      </div>
      <ul className="source-list">
        {panel.ids.map((id) => {
          const item = evidence.get(id);
          // The viewer shows the file itself; evidence the backend cannot open falls back to the excerpt card.
          return (
            <li key={id}>
              <EvidenceViewer id={id} claimId={panel.claimId} fallback={item ? <EvidencePage item={item} /> : undefined} />
            </li>
          );
        })}
      </ul>
    </aside>
  );
  return (
    <SourcesContext.Provider value={{ show, kindOf }}>
      <div className={`with-sources${overlay ? ' is-overlay' : ''}${shown ? ' has-panel' : ''}${open ? ' panel-open' : ''}`}>
        <div className="with-sources-main">{children}</div>
        {!overlay && aside}
      </div>
      {overlay && panel && createPortal(
        // Rendered at the app root: a frosted or sticky ancestor would otherwise trap the fixed pop-up,
        // and the root still carries the theme's colours.
        <div className="with-sources is-overlay source-layer">
          <div className={`source-scrim${open ? ' on' : ''}`} onClick={close} aria-hidden="true" />
          {aside}
        </div>,
        document.querySelector('.app.harbour') ?? document.body,
      )}
    </SourcesContext.Provider>
  );
}

/**
 * A small button that opens the source panel for the given evidence ids, with the source's type as an icon.
 * Hover or focus warms the source, so the click opens it at once. Renders nothing when there are none.
 */
export function SourceLink({ ids, title, label = 'Source', claimId, iconOnly = false }: { ids: string[] | undefined; title: string; label?: string; claimId?: string; iconOnly?: boolean }) {
  const api = useContext(SourcesContext);
  if (!api || !ids || ids.length === 0) return null;
  const warm = () => ids.slice(0, 3).forEach(prefetchSource);
  return (
    <button
      type="button"
      className="link-btn source-link"
      onClick={() => api.show(ids, title, claimId)}
      onMouseEnter={warm}
      onFocus={warm}
      aria-label={label === 'Source' ? `Source: ${title}` : label}
      title={iconOnly ? `Open the source: ${title}` : undefined}
    >
      <SourceIcon kind={api.kindOf(ids[0])} size={iconOnly ? 16 : 13} label={false} />
      {!iconOnly && label}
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
            <button type="button" className="link-btn source-link" onClick={() => api?.show([id], item ? item.locator : id)} onMouseEnter={() => prefetchSource(id)} onFocus={() => prefetchSource(id)}>
              <SourceIcon kind={api ? api.kindOf(id) : 'doc'} size={13} label={false} />
              {item ? item.locator : id}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export type MailState = 'draft' | 'waiting' | 'reminder_due' | 'replied';

const MAIL_STATE_LABEL: Record<MailState, string> = {
  draft: 'Email waiting for your approval',
  waiting: 'Sent, waiting for a reply',
  reminder_due: 'No reply yet, reminder due',
  replied: 'Supplier replied',
};

/** Envelope with an arrow: up = sent by us, down = received. The tint carries the state, the title says it. */
export function MailIcon({ dir, state, title }: { dir: 'sent' | 'received'; state?: MailState; title?: string }) {
  const label = title ?? (state ? MAIL_STATE_LABEL[state] : dir === 'sent' ? 'Sent email' : 'Received email');
  return (
    <span className={`mail-icon mail-${dir}${state ? ` mail-${state}` : ''}`} role="img" aria-label={label} title={label}>
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <rect x="1.5" y="5" width="10" height="8" rx="1.2" />
        <path d="m2 5.6 4.5 3.4L11 5.6" />
        {dir === 'sent' ? <path d="M13.5 7V1.5M11.5 3.5l2-2 2 2" /> : <path d="M13.5 1.5V7M11.5 5l2 2 2-2" />}
      </svg>
    </span>
  );
}
