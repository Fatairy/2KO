import { useEffect, useRef, useState, type ReactNode, type Ref, type RefObject } from 'react';
import type { SourceFailure } from './api';
import type { EvidenceRecord, PageBox, Sibling, SourceClaim, SourceEvidence } from './types';

export function fileName(path: string): string {
  if (path.startsWith('gmail:')) return `message ${path.slice('gmail:'.length)}`;
  return path.split('/').pop() ?? path;
}

/** The locator is missing or the quote was not found again: nothing can be lit. */
export function quoteMissing(e: SourceEvidence): boolean {
  return !e.locator || e.quoteFound === false;
}

/** A short warning line inside the viewer. Tone carries meaning: warn = check it, short = cannot show. */
export function Warn({ tone = 'warn', children }: { tone?: 'warn' | 'short'; children: ReactNode }) {
  return (
    <p className={`ev-warn ev-warn-${tone}`} role="note">
      <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
        <path d="M8 1.8 15 14H1Z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
        <path d="M8 6.2v3.6M8 11.6v.4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      <span>{children}</span>
    </p>
  );
}

/** Why the file is not shown, plus the quote the claim was read from, so the person still sees the words. */
export function Problem({ failure, record }: { failure: SourceFailure; record: EvidenceRecord }) {
  const e = record.evidence;
  const path = record.document?.path ?? e.file;
  let text: ReactNode;
  switch (failure.kind) {
    case 'hash_mismatch':
      text = (
        <>
          <b>The file changed</b> since this value was read, so the mark could point at the wrong place. Re-read the file before relying on it.
        </>
      );
      break;
    case 'file_missing':
      text = (
        <>
          <b>File not found</b>: {fileName(failure.path ?? path)} is no longer on disk.
        </>
      );
      break;
    case 'not_found':
      text = <b>The source is not stored.</b>;
      break;
    default:
      text = (
        <>
          <b>The source could not be loaded</b> ({failure.text}).
        </>
      );
  }
  return (
    <div className="ev-problem">
      <Warn tone={failure.kind === 'hash_mismatch' ? 'warn' : 'short'}>{text}</Warn>
      {e.excerpt && (
        <blockquote className="ev-quote">
          <mark className="marker">{e.excerpt}</mark>
        </blockquote>
      )}
    </div>
  );
}

export function Loading({ label = 'Loading the source…' }: { label?: string }) {
  return (
    <div className="ev-loading" role="status">
      <span className="ev-spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

function valueText(c: SourceClaim): string {
  if (c.value === null || c.value === undefined) return '—';
  const v = typeof c.value === 'number' ? c.value.toLocaleString('en-GB') : String(c.value);
  return c.unit ? `${v} ${c.unit}` : v;
}

/** "date: 2027-02-01". The extractor's meaning replaces the field name only when it is short. */
export function claimText(c: SourceClaim): string {
  const name = c.meaning && c.meaning.length <= 32 ? c.meaning : c.field;
  return `${name.replace(/_/g, ' ')}: ${valueText(c)}`;
}

/** The label drawn next to a box (sibling boxes show it on hover). */
function boxLabel(e: SourceEvidence, claims: SourceClaim[] | undefined): string {
  const c = claims?.[0];
  const conf = e.locator?.kind === 'page_box' && e.locator.ocrConf != null ? ` · OCR ${e.locator.ocrConf.toFixed(2)}` : '';
  return `${c ? claimText(c) : e.excerpt}${conf}${c && c.verification !== 'verified' ? ` · ${c.verification}` : ''}`;
}

export function isSuperseded(claims: SourceClaim[] | undefined): boolean {
  return !!claims?.length && claims.every((c) => c.verification === 'superseded');
}

function boxStyle(b: PageBox['bbox']) {
  return { left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` };
}

/**
 * Boxes over a page or scan, in page fractions. The claim's own box is strong; the other claims on
 * the same page are faint (hover shows what they say); a superseded value is struck through.
 */
export function Boxes({ record, page, tag, mainRef }: { record: EvidenceRecord; page: number; tag?: string; mainRef?: Ref<HTMLDivElement> }) {
  const e = record.evidence;
  const loc = e.locator?.kind === 'page_box' && !quoteMissing(e) ? e.locator : null;
  const siblings: Sibling[] = (record.siblings ?? []).filter((s) => s.evidence.locator?.kind === 'page_box' && s.evidence.locator.page === page);
  return (
    <div className="ev-boxes">
      {siblings.map((s) => {
        const l = s.evidence.locator as PageBox;
        const struck = isSuperseded(s.claims);
        return (
          <div key={s.evidence.id} className={`ev-box ev-box-other${struck ? ' ev-box-struck' : ''}`} style={boxStyle(l.bbox)} title={boxLabel(s.evidence, s.claims)}>
            {struck && <span className="ev-box-tag ev-box-tag-struck">{s.evidence.excerpt} · superseded</span>}
          </div>
        );
      })}
      {loc && loc.page === page && (
        <div ref={mainRef} className={`ev-box ev-box-main${isSuperseded(record.claims) ? ' ev-box-struck' : ''}`} style={boxStyle(loc.bbox)} title={boxLabel(e, record.claims)}>
          {tag && <span className="ev-box-tag">{tag}</span>}
        </div>
      )}
    </div>
  );
}

/** Width of an element, kept current. */
export function useWidth<T extends HTMLElement>(): [RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.clientWidth);
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

/** Scrolls a scroll container so the target is centred in it, without moving the page. */
export function centreIn(scroller: HTMLElement | null, target: HTMLElement | null) {
  if (!scroller || !target) return;
  const s = scroller.getBoundingClientRect();
  const t = target.getBoundingClientRect();
  scroller.scrollLeft += t.left + t.width / 2 - (s.left + s.width / 2);
  scroller.scrollTop += t.top + t.height / 2 - (s.top + s.height / 2);
}

export function ZoomControls({ zoom, setZoom, min = 0.5, max = 4, extra }: { zoom: number; setZoom: (z: number) => void; min?: number; max?: number; extra?: ReactNode }) {
  return (
    <div className="ev-tools-group" role="group" aria-label="Zoom">
      <button type="button" className="ev-tool" onClick={() => setZoom(Math.max(min, +(zoom / 1.25).toFixed(3)))} disabled={zoom <= min} aria-label="Zoom out">
        −
      </button>
      <span className="ev-tool-value" aria-live="polite">
        {Math.round(zoom * 100)}%
      </span>
      <button type="button" className="ev-tool" onClick={() => setZoom(Math.min(max, +(zoom * 1.25).toFixed(3)))} disabled={zoom >= max} aria-label="Zoom in">
        +
      </button>
      {extra}
    </div>
  );
}
