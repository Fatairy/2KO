import { useEffect, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Disclosure } from '../components';
import { formatStampShort } from '../format';
import { evidenceApi, useLoad } from './api';
import { preloadPdfJs } from './adapters/pdf';
import { SourceIcon, sourceKindOf, UiIcon } from './icons';
import { claimText, fileName, Loading, quoteMissing, Warn } from './parts';
import { adapterFor } from './registry';
import type { EvidenceRecord, SourceClaim } from './types';
import './viewer.css';

// Karim: opening a source must feel instant. pdf.js and its worker load while the app is idle.
if (typeof window !== 'undefined') {
  const idle = (window as { requestIdleCallback?: (cb: () => void) => void }).requestIdleCallback ?? ((cb: () => void) => setTimeout(cb, 1500));
  idle(preloadPdfJs);
}

const SUBJECT: Record<string, string> = { po_line: 'PO', shipment: 'Shipment', delivery_note: 'Delivery note', material: 'Material' };

function subjectLabel(c: SourceClaim): string {
  return c.subject.id === '*' ? '' : `${SUBJECT[c.subject.type] ?? c.subject.type.replace(/_/g, ' ')} ${c.subject.id}`;
}

/** The claim's state as an icon: a lock when verified, a warning when disputed or unverified. Superseded is a strike on the value. */
function StateIcon({ c }: { c: SourceClaim }) {
  if (c.verification === 'verified') return <span className="ev-state ev-state-ok"><UiIcon name="lock" label="Verified" size={12} /></span>;
  if (c.verification === 'superseded') return null;
  return (
    <span className="ev-state ev-state-warn">
      <UiIcon name="alert" label={c.verification === 'disputed' ? 'Disputed: another source says otherwise' : 'Not verified'} size={12} />
    </span>
  );
}

/** What the claim says, in one line: whose it is, the value, its state. */
function ClaimLine({ record, focus }: { record: EvidenceRecord; focus: SourceClaim | null }) {
  const c = focus;
  const all = record.claims ?? [];
  if (!c && all.length > 1) {
    // A whole row (or page) backs several claims and none was named: say whose they are, not one of them.
    return <p className="ev-claim">{subjectLabel(all[0]) && <span className="ev-claim-value">{subjectLabel(all[0])}</span>}</p>;
  }
  if (!c) {
    return (
      <p className="ev-claim ev-claim-quote" title={record.evidence.excerpt}>
        <span className="ev-claim-value">“{record.evidence.excerpt}”</span>
      </p>
    );
  }
  const label = claimText(c);
  const cut = label.lastIndexOf(': ');
  return (
    <p className="ev-claim" title={[c.meaning, c.verification].filter(Boolean).join(' · ')}>
      {subjectLabel(c) && <span className="ev-claim-subject">{subjectLabel(c)}</span>}
      <span className="ev-claim-subject">{label.slice(0, cut)}</span>
      <b className={`ev-claim-value${c.verification === 'superseded' ? ' is-struck' : ''}`}>{label.slice(cut + 2)}</b>
      <StateIcon c={c} />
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

  const loc = e.locator;
  const ocr = loc?.kind === 'page_box' && loc.ocrConf != null ? loc.ocrConf.toFixed(2) : null;
  const span = loc?.kind === 'message_span' ? `${loc.charStart}–${loc.charEnd}` : null;
  const column = loc?.kind === 'table_row' ? loc.column ?? (focus ? record.claimColumns?.[focus.id] : undefined) : undefined;

  return (
    <figure className={`ev${large ? ' ev-large' : ''}`} aria-label={`Source: ${fileName(path)}`}>
      <div className="ev-head">
        <span className="ev-kind">
          <SourceIcon kind={sourceKindOf(e.sourceType, e.origin)} size={16} />
        </span>
        <ClaimLine record={record} focus={focus} />
        {View && (
          <button
            type="button"
            className="ev-tool ev-enlarge"
            onClick={() => setLarge(!large)}
            aria-pressed={large}
            autoFocus={large}
            aria-label={large ? 'Smaller' : 'Larger'}
            title={large ? 'Smaller' : 'Larger'}
          >
            <UiIcon name={large ? 'collapse' : 'expand'} />
          </button>
        )}
      </div>
      {changed && <Warn detail="The file changed since this value was read. The mark may point at the wrong place.">File changed</Warn>}
      <div className="ev-body">{View ? <View record={record} focus={focus} large={large} /> : <PersonNote record={record} />}</div>
      <figcaption className="ev-how">
        <span className="ev-how-line">
          {how && (
            <span className="ev-how-method">
              {(how.icon === 'ocr' || how.icon === 'text') && <UiIcon name={how.icon} />}
              {how.text}
            </span>
          )}
          <span className="ev-how-file" title={path}>
            {fileName(path)}
          </span>
          {where && !quoteMissing(e) && <span>{where}</span>}
        </span>
      </figcaption>
      <Disclosure title="Details">
        <dl className="ev-details">
          <dt>File</dt>
          <dd>{path}</dd>
          {ocr && (
            <>
              <dt>OCR confidence</dt>
              <dd>{ocr}</dd>
            </>
          )}
          {column && (
            <>
              <dt>Column</dt>
              <dd>{column}</dd>
            </>
          )}
          {span && (
            <>
              <dt>Characters</dt>
              <dd>{span}</dd>
            </>
          )}
          {focus?.meaning && (
            <>
              <dt>Meaning</dt>
              <dd>{focus.meaning}</dd>
            </>
          )}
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
          <dt>Hash</dt>
          <dd className="ev-mono">{e.fileHash || '—'}</dd>
          <dt>Evidence</dt>
          <dd className="ev-mono">{e.id}</dd>
        </dl>
      </Disclosure>
    </figure>
  );
}

/**
 * One source, opened from its evidence id: the claim, the file as it really looks with the value
 * marked, and how it was read. The adapter in the middle comes from the registry. When the backend
 * has no record for the id (older evidence), `fallback` is shown instead.
 */
export function EvidenceViewer({ id, claimId, fallback }: { id: string; claimId?: string; fallback?: ReactNode }) {
  const data = useLoad(id, () => evidenceApi.evidence(id), () => evidenceApi.peekEvidence(id));
  const [large, setLarge] = useState(false);

  useEffect(() => {
    if (!large) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        // Close only the larger view: the pop-up or drawer behind it stays open.
        event.preventDefault();
        event.stopImmediatePropagation();
        setLarge(false);
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [large]);

  if (data.state === 'loading') return <Loading />;
  if (data.state === 'failed') {
    if (fallback) return <>{fallback}</>;
    return <Warn tone="short" detail={`Source ${id} is not stored.`}>Not stored</Warn>;
  }
  const frame = <Frame record={data.value} claimId={claimId} large={large} setLarge={setLarge} />;
  if (!large) return frame;
  // The docked panel is sticky, which traps z-index, so the larger view goes to the end of the body.
  return (
    <>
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
