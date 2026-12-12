import { useEffect, useRef, useState, type ReactNode, type Ref, type RefObject } from 'react';
import type { SourceFailure } from './api';
import { UiIcon } from './icons';
import type { EvidenceRecord, PageBox, Sibling, SourceClaim, SourceEvidence } from './types';

export function fileName(path: string): string {
  if (path.startsWith('gmail:')) return `message ${path.slice('gmail:'.length)}`;
  return path.split('/').pop() ?? path;
}

/** The locator is missing or the quote was not found again: nothing can be lit. */
export function quoteMissing(e: SourceEvidence): boolean {
  return !e.locator || e.quoteFound === false;
}

/**
 * A warning chip: an icon and two or three words. The full sentence is on hover (title) and read by
 * screen readers. Tone carries meaning: warn = check it, short = cannot show.
 */
export function Warn({ tone = 'warn', detail, children }: { tone?: 'warn' | 'short'; detail?: string; children: ReactNode }) {
  return (
    <p className={`ev-warn ev-warn-${tone}`} role="note" title={detail}>
      <UiIcon name="alert" />
      <span>{children}</span>
      {detail && <span className="sr-only">{detail}</span>}
    </p>
  );
}

const PROBLEM: Record<SourceFailure['kind'], [string, string]> = {
  hash_mismatch: ['File changed', 'The file changed since this value was read, so the mark could point at the wrong place. Re-read it before relying on it.'],
  file_missing: ['File missing', 'The file is no longer on disk.'],
  not_found: ['Not stored', 'The source is not stored.'],
  error: ['Not loaded', 'The source could not be loaded.'],
};

/** Why the file is not shown, plus the quote the claim was read from, so the person still sees the words. */
export function Problem({ failure, record }: { failure: SourceFailure; record: EvidenceRecord }) {
  const e = record.evidence;
  const [short, long] = PROBLEM[failure.kind];
  const path = failure.kind === 'file_missing' ? failure.path ?? record.document?.path ?? e.file : null;
  const detail = [long, path, failure.kind === 'error' ? failure.text : null].filter(Boolean).join(' ');
  return (
    <div className="ev-problem">
      <Warn tone={failure.kind === 'hash_mismatch' ? 'warn' : 'short'} detail={detail}>
        {short}
      </Warn>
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
 * Boxes over a page or scan, in page fractions. The claim's own box is strong. A superseded value on the
 * same page is always shown, struck through. The other claims on the page are faint and only drawn when
 * `others` is on. Hover any box for what it says.
 */
export function Boxes({ record, page, others, mainRef }: { record: EvidenceRecord; page: number; others: boolean; mainRef?: Ref<HTMLDivElement> }) {
  const e = record.evidence;
  const loc = e.locator?.kind === 'page_box' && !quoteMissing(e) ? e.locator : null;
  const siblings: Sibling[] = (record.siblings ?? []).filter(
    (s) => s.evidence.locator?.kind === 'page_box' && s.evidence.locator.page === page && (others || isSuperseded(s.claims)),
  );
  return (
    <div className="ev-boxes">
      {siblings.map((s) => {
        const l = s.evidence.locator as PageBox;
        const struck = isSuperseded(s.claims);
        return <div key={s.evidence.id} className={`ev-box ev-box-other${struck ? ' ev-box-struck' : ''}`} style={boxStyle(l.bbox)} title={boxLabel(s.evidence, s.claims)} />;
      })}
      {loc && loc.page === page && (
        <div ref={mainRef} className={`ev-box ev-box-main${isSuperseded(record.claims) ? ' ev-box-struck' : ''}`} style={boxStyle(loc.bbox)} title={boxLabel(e, record.claims)} />
      )}
    </div>
  );
}

/** Whether there are other claims on this page to show as faint boxes. */
export function hasOthers(record: EvidenceRecord, page: number): boolean {
  return (record.siblings ?? []).some((s) => s.evidence.locator?.kind === 'page_box' && s.evidence.locator.page === page && !isSuperseded(s.claims));
}

/** Toggle for the faint boxes of the other claims on the page. */
export function OthersToggle({ on, set }: { on: boolean; set: (v: boolean) => void }) {
  return (
    <button type="button" className="ev-tool" onClick={() => set(!on)} aria-pressed={on} aria-label="Other values on this page" title="Other values on this page">
      <UiIcon name="layers" />
    </button>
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
      <button type="button" className="ev-tool" onClick={() => setZoom(Math.max(min, +(zoom / 1.25).toFixed(3)))} disabled={zoom <= min} aria-label="Zoom out" title="Zoom out">
        −
      </button>
      <span className="ev-tool-value" aria-live="polite">
        {Math.round(zoom * 100)}%
      </span>
      <button type="button" className="ev-tool" onClick={() => setZoom(Math.min(max, +(zoom * 1.25).toFixed(3)))} disabled={zoom >= max} aria-label="Zoom in" title="Zoom in">
        +
      </button>
      {extra}
    </div>
  );
}
