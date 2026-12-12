import { useLayoutEffect, useRef } from 'react';
import { evidenceApi, useLoad } from '../api';
import { formatStampShort } from '../../format';
import { Loading, Problem, Warn } from '../parts';
import type { AdapterProps } from '../registry';
import type { Message, SourceEvidence } from '../types';

const squash = (s: string) => s.replace(/\s+/g, ' ').trim();

/**
 * Where the quote sits in the body. The stored span wins when it still holds the quote; otherwise the
 * quote is searched for (the span moved); otherwise nothing is marked and the claim needs review.
 */
export function findSpan(body: string, e: SourceEvidence): { start: number; end: number; moved: boolean } | null {
  const loc = e.locator?.kind === 'message_span' ? e.locator : null;
  if (e.quoteFound === false) return null;
  if (loc && squash(body.slice(loc.charStart, loc.charEnd)) === squash(e.excerpt)) return { start: loc.charStart, end: loc.charEnd, moved: false };
  const at = e.excerpt ? body.indexOf(e.excerpt) : -1;
  if (at >= 0) return { start: at, end: at + e.excerpt.length, moved: !!loc };
  if (!e.excerpt && loc) return { start: loc.charStart, end: loc.charEnd, moved: false };
  return null;
}

export function MessageView({ record }: AdapterProps) {
  const e = record.evidence;
  const loc = e.locator?.kind === 'message_span' ? e.locator : null;
  const messageId = loc?.messageId ?? (e.file.startsWith('gmail:') ? e.file.slice('gmail:'.length) : null);
  const data = useLoad<Message>(messageId, () => evidenceApi.message(messageId!), () => (messageId ? evidenceApi.peekMessage(messageId) : undefined));
  const bodyRef = useRef<HTMLDivElement>(null);
  const markRef = useRef<HTMLElement>(null);

  useLayoutEffect(() => {
    const b = bodyRef.current;
    const m = markRef.current;
    if (b && m) b.scrollTop = Math.max(0, m.offsetTop - b.offsetTop - 24);
  }, [data.state]);

  if (!messageId) return <Problem failure={{ kind: 'not_found' }} record={record} />;
  if (data.state === 'failed') return <Problem failure={data.failure} record={record} />;
  if (data.state === 'loading') return <Loading />;
  const msg = data.value;
  const span = findSpan(msg.body, e);

  return (
    <div className="ev-mail">
      {!span && <Warn detail="The quote was not found in this message, so nothing is marked. Check the claim.">Not found · review</Warn>}
      <dl className="ev-mail-head">
        <div>
          <dt>From</dt>
          <dd>{msg.from}</dd>
        </div>
        <div>
          <dt>Date</dt>
          <dd>{formatStampShort(msg.date)}</dd>
        </div>
        <div>
          <dt>Subject</dt>
          <dd>{msg.subject}</dd>
        </div>
      </dl>
      <div className="ev-mail-body ev-scroll" ref={bodyRef} tabIndex={0} role="region" aria-label="Message text">
        {span ? (
          <>
            {msg.body.slice(0, span.start)}
            <mark className="marker" ref={markRef}>
              {msg.body.slice(span.start, span.end)}
            </mark>
            {msg.body.slice(span.end)}
          </>
        ) : (
          msg.body
        )}
      </div>
      {!span && e.excerpt && (
        <blockquote className="ev-quote ev-quote-claimed">
          <span className="muted small">Claimed quote</span> {e.excerpt}
        </blockquote>
      )}
    </div>
  );
}
