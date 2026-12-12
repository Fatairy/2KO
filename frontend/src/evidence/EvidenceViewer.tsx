import { useEffect, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { formatStampShort } from '../format';
import { evidenceApi, useLoad } from './api';
import { claimText, fileName, Loading, quoteMissing, Warn } from './parts';
import { adapterFor, type HowIcon } from './registry';
import type { EvidenceRecord, SourceClaim } from './types';
import './viewer.css';

function Icon({ name }: { name: HowIcon }) {
  const p = { width: 14, height: 14, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.4, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  switch (name) {
    case 'text':
      return <svg {...p}><path d="M4 1.8h5.5L12.5 5v9.2h-8.5Z" /><path d="M6 7.5h4.5M8.2 7.5V12" /></svg>;
    case 'ocr':
      return <svg {...p}><path d="M1.8 5V2.5h2.5M11.7 2.5h2.5V5M14.2 11v2.5h-2.5M4.3 13.5H1.8V11" /><circle cx="8" cy="8" r="2.4" /></svg>;
    case 'row':
      return <svg {...p}><rect x="1.8" y="2.5" width="12.4" height="11" rx="1" /><path d="M1.8 6h12.4M1.8 9.5h12.4M6 2.5v11" /></svg>;
    default:
      return <svg {...p}><rect x="1.8" y="3.5" width="12.4" height="9" rx="1.2" /><path d="m2.3 4.3 5.7 4.2 5.7-4.2" /></svg>;
  }
}

const SUBJECT: Record<string, string> = { po_line: 'PO', shipment: 'Shipment', delivery_note: 'Delivery note', material: 'Material' };

function subjectLabel(c: SourceClaim): string {
  return c.subject.id === '*' ? '' : `${SUBJECT[c.subject.type] ?? c.subject.type.replace(/_/g, ' ')} ${c.subject.id}`;
}

const STATE_TONE: Record<string, string> = { superseded: 'badge-warn', disputed: 'badge-warn', unverified: 'badge-replay' };

/** What the claim says, in one line. With no claim attached, the quote stands in for it. */
function ClaimLine({ record, focus }: { record: EvidenceRecord; focus: SourceClaim | null }) {
  const c = focus;
  const all = record.claims ?? [];
  if (!c && all.length > 1) {
    // A whole row (or page) backs several claims and none was named: say whose they are, not one of them.
    return (
      <p className="ev-claim">
        {subjectLabel(all[0]) && <span className="ev-claim-subject">{subjectLabel(all[0])}</span>}
        <span className="muted">{all.length} values from this source</span>
      </p>
    );
  }
  if (!c) {
    return (
      <p className="ev-claim">
        <span className="ev-claim-value">“{record.evidence.excerpt}”</span>
      </p>
    );
  }
  const label = claimText(c);
  const cut = label.lastIndexOf(': ');
  return (
    <p className="ev-claim" title={c.meaning ?? undefined}>
      {subjectLabel(c) && <span className="ev-claim-subject">{subjectLabel(c)}</span>}
      <span>{label.slice(0, cut)}</span>{' '}
      <b className={`ev-claim-value${c.verification === 'superseded' ? ' is-struck' : ''}`}>{label.slice(cut + 2)}</b>
      {STATE_TONE[c.verification] && <span className={`badge ${STATE_TONE[c.verification]}`}>{c.verification}</span>}
    </p>
  );
}

/** A claim made by a person has no file: show who, when and why instead. */
function PersonNote({ record }: { record: EvidenceRecord }) {
  const e = record.evidence;
  return (
    <div className="ev-person">
      <p>{e.excerpt}</p>
      <p className="muted small">{e.observedAt ? `Recorded ${formatStampShort(e.observedAt)}` : 'Recorded by a person'}</p>
    </div>
  );
}

const bareHash = (h: string | null | undefined) => (h ?? '').replace(/^sha256:/, '');

/** The claim to show: the one asked for, else the only one. */
function focusClaim(record: EvidenceRecord, claimId: string | undefined): SourceClaim | null {
  const all = record.claims ?? [];
  return (claimId ? all.find((c) => c.id === claimId) : undefined) ?? (all.length === 1 ? all[0] : null);
}

function Frame({ record, claimId, large, setLarge }: { record: EvidenceRecord; claimId?: string; large: boolean; setLarge: (v: boolean) => void }) {
  const focus = focusClaim(record, claimId);
  const e = record.evidence;
  const adapter = adapterFor(e);
  const how = adapter?.how(e);
  const where = adapter?.where(e) ?? '';
  const path = record.document?.path ?? e.file;
  // The evidence keeps the hash of the file it was read from; a different hash on the document means a sync replaced it.
  const changed = !!(record.document?.sha256 && e.fileHash && bareHash(record.document.sha256) !== bareHash(e.fileHash));
  const View = adapter?.View;
  const extracted = (focus ?? record.claims?.[0])?.extractedBy;

  return (
    <figure className={`ev${large ? ' ev-large' : ''}`} aria-label={`Source: ${fileName(path)}`}>
      <div className="ev-head">
        <ClaimLine record={record} focus={focus} />
        {View && (
          <button type="button" className="ev-tool ev-tool-text ev-enlarge" onClick={() => setLarge(!large)} aria-pressed={large} autoFocus={large}>
            {large ? 'Smaller' : 'Larger'}
          </button>
        )}
      </div>
      {changed && <Warn>The file changed since this value was read. The mark may point at the wrong place.</Warn>}
      <div className="ev-body">{View ? <View record={record} focus={focus} /> : <PersonNote record={record} />}</div>
      <figcaption className="ev-how">
        <span className="ev-how-line">
          {how && (
            <span className="ev-how-method" title={how.text}>
              <Icon name={how.icon} />
              {how.text}
            </span>
          )}
          <span className="ev-how-file" title={path}>
            {fileName(path)}
          </span>
          {where && !quoteMissing(e) && <span>{where}</span>}
        </span>
        <details className="ev-details">
          <summary>Details</summary>
          <dl>
            <dt>File</dt>
            <dd>{path}</dd>
            <dt>Hash</dt>
            <dd className="ev-mono">{e.fileHash || '—'}</dd>
            <dt>Evidence</dt>
            <dd className="ev-mono">{e.id}</dd>
            {extracted && (
              <>
                <dt>Read by</dt>
                <dd>{[extracted.method, extracted.model].filter(Boolean).join(' · ')}</dd>
              </>
            )}
            {e.capturedAt && (
              <>
                <dt>Captured</dt>
                <dd>{formatStampShort(e.capturedAt)}</dd>
              </>
            )}
          </dl>
        </details>
      </figcaption>
    </figure>
  );
}

/**
 * One source, opened from its evidence id: the claim, the file as it really looks with the value
 * marked, and how it was read. The adapter in the middle comes from the registry. When the backend
 * has no record for the id (older evidence), `fallback` is shown instead.
 */
export function EvidenceViewer({ id, claimId, fallback }: { id: string; claimId?: string; fallback?: ReactNode }) {
  const data = useLoad(id, () => evidenceApi.evidence(id));
  const [large, setLarge] = useState(false);

  useEffect(() => {
    if (!large) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        setLarge(false);
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [large]);

  if (data.state === 'loading') return <Loading />;
  if (data.state === 'failed') {
    if (fallback) return <>{fallback}</>;
    return <p className="muted">Source {id} is not stored.</p>;
  }
  const frame = <Frame record={data.value} claimId={claimId} large={large} setLarge={setLarge} />;
  if (!large) return frame;
  // The docked panel is sticky, which traps z-index, so the larger view goes to the end of the body.
  return (
    <>
      <p className="muted small">Shown larger.</p>
      {createPortal(
        <>
          <div className="ev-backdrop" onClick={() => setLarge(false)} aria-hidden="true" />
          {frame}
        </>,
        document.body,
      )}
    </>
  );
}
