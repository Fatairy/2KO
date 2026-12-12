import { useState } from 'react';
import { api, type CaseDetail, type Evidence, type Mode, type Proposal, type ReviewResponse } from './api';
import { Badge, EvidenceRefs, Field, TableScroll, domId, type Perform } from './components';
import { PreviewComparison } from './forecast';
import {
  formatDay,
  formatNumber,
  formatStamp,
  milestoneTypeLabel,
  proposalSourceLabel,
  proposalStateLabel,
  REPLAY_REPLY_TAG,
} from './format';

interface ProposalsProps {
  detail: CaseDetail;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
}

export function ProposalsSection(props: ProposalsProps) {
  return (
    <>
      <PasteReplyForm {...props} />
      {props.detail.proposals.length === 0 ? (
        <p className="muted">No supplier replies yet. Replies appear here after a send, from Gmail, paste or a replay fixture.</p>
      ) : (
        props.detail.proposals.map((p) => <ProposalCard key={p.id} proposal={p} {...props} />)
      )}
    </>
  );
}

function PasteReplyForm({ detail, mode, busy, perform, reload }: ProposalsProps) {
  const [sender, setSender] = useState('');
  const [when, setWhen] = useState('');
  const [text, setText] = useState('');
  const [reference, setReference] = useState('');
  const [sendId, setSendId] = useState('');
  const idBase = domId('paste', detail.id);
  const live = mode === 'live';
  const confirmed = detail.recordedSends.filter((s) => s.status === 'sent');
  const ready = live && sender.trim() !== '' && when !== '' && text.trim() !== '';

  const submit = async () => {
    const receivedAt = when.length === 16 ? `${when}:00` : when;
    const r = await perform(
      'paste-reply',
      (t) =>
        api.pasteReply(
          detail.id,
          {
            sendId: sendId || null,
            sender: sender.trim(),
            receivedAt,
            body: text,
            pastedMessageReference: reference.trim() || null,
          },
          t,
        ),
      'Reply recorded. Review it below; nothing changes the forecast until you accept it.',
    );
    if (r) {
      setText('');
      await reload();
    }
  };

  return (
    <section className="callout" aria-labelledby={`${idBase}-heading`}>
      <h4 id={`${idBase}-heading`}>Paste a supplier reply</h4>
      {!live ? (
        <p className="muted">Paste intake runs in live mode only. In replay, use the simulated reply above.</p>
      ) : (
        <>
          <p className="muted">Enter the reply as the supplier sent it. You attest the sender and time. A reply that names a dock date and quantity is proposed for review; it changes nothing until accepted.</p>
          <div className="field-block">
            <label htmlFor={`${idBase}-sender`}>Sender address (attested)</label>
            <input id={`${idBase}-sender`} type="text" value={sender} onChange={(e) => setSender(e.target.value)} />
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-when`}>Time the reply was received</label>
            <input id={`${idBase}-when`} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-send`}>Confirmed send it answers</label>
            <select id={`${idBase}-send`} value={sendId} onChange={(e) => setSendId(e.target.value)}>
              <option value="">No send (keep for review)</option>
              {confirmed.map((s) => (
                <option key={s.id} value={s.id}>{s.chaseReference} to {s.recipient}</option>
              ))}
            </select>
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-ref`}>Message reference (optional)</label>
            <input id={`${idBase}-ref`} type="text" value={reference} onChange={(e) => setReference(e.target.value)} />
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-text`}>Reply text</label>
            <textarea id={`${idBase}-text`} rows={6} value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          <button type="button" className="btn primary" disabled={!ready || busy !== null} onClick={() => void submit()}>
            Record reply
          </button>
        </>
      )}
    </section>
  );
}

function commitmentLabel(value: string | null): string {
  switch (value) {
    case 'confirmed':
      return 'Confirmed by the supplier';
    case 'estimated':
      return 'Estimate only';
    case 'unknown':
      return 'Unknown';
    default:
      return value ?? '-';
  }
}

function ProposalCard({ proposal, detail, busy, perform, reload, applyCase, evidenceById }: ProposalsProps & { proposal: Proposal }) {
  const [reason, setReason] = useState('');
  const reviewable = proposal.state === 'ready' || proposal.state === 'needs_review';
  const previewable = proposal.state === 'ready' && proposal.allocations !== null && proposal.allocations.length > 0 && proposal.allocationId !== null;
  const hasPreview = proposal.previewId !== null && proposal.preview !== null;
  const reasonOk = reason.trim() !== '';
  const idBase = domId('proposal', proposal.id);

  const preview = async () => {
    if (!proposal.allocations) return;
    const rows = proposal.allocations.map((a) => ({ date: a.date, time: a.time, quantity: a.quantity }));
    const r = await perform(
      `preview-${proposal.id}`,
      (t) =>
        api.previewReview(
          detail.id,
          { expectedRevision: detail.revision, proposalId: proposal.id, allocations: rows, evidenceIds: proposal.evidenceIds, manualCorrection: null },
          t,
        ),
      'Preview calculated. Compare it with the current forecast before accepting.',
    );
    if (r) await reload();
  };

  const decide = async (decision: 'accept' | 'reject') => {
    const r = await perform<ReviewResponse>(
      `${decision}-${proposal.id}`,
      (t) => {
        if (decision === 'accept') {
          if (!proposal.previewId || !proposal.allocations) throw new Error('Preview the reply before accepting it.');
          const allocations = proposal.allocations.map((a) => ({ date: a.date, time: a.time, quantity: a.quantity }));
          return api.submitReview(
            detail.id,
            { expectedRevision: detail.revision, reason: reason.trim(), targetType: 'proposal', decision: 'accept', targetId: proposal.id, previewId: proposal.previewId, allocations },
            t,
          );
        }
        return api.submitReview(detail.id, { expectedRevision: detail.revision, reason: reason.trim(), targetType: 'proposal', decision: 'reject', targetId: proposal.id }, t);
      },
      (result) =>
        decision === 'accept'
          ? `Accepted. The working forecast moved to projection revision ${result.case.projectionRevision}.`
          : 'Reply rejected. The forecast did not change.',
    );
    if (r) {
      setReason('');
      applyCase(r.case);
    }
  };

  return (
    <article className="card" aria-labelledby={`${idBase}-title`}>
      <header className="card-head">
        <h3 id={`${idBase}-title`}>Supplier reply</h3>
        <Badge tone={proposal.state === 'ready' ? 'ok' : proposal.state === 'rejected' ? 'warn' : 'neutral'}>{proposalStateLabel(proposal.state)}</Badge>
        <Badge tone={proposal.source === 'replay_fixture' ? 'replay' : 'neutral'}>{proposal.source === 'replay_fixture' ? REPLAY_REPLY_TAG : proposalSourceLabel(proposal.source)}</Badge>
      </header>
      {proposal.source === 'replay_fixture' && (
        <p className="muted small">Source: {proposalSourceLabel(proposal.source)}. This is a synthetic reply, not a message from the supplier.</p>
      )}

      <dl className="facts">
        <Field label="Sender">{proposal.sender}</Field>
        <Field label="Received">{formatStamp(proposal.receivedAt)}</Field>
        <Field label="Allocation">{proposal.poLineId ? `${proposal.poLineId}${proposal.shipmentId ? ` on ${proposal.shipmentId}` : ''}` : 'Not identified yet'}</Field>
        <Field label="Milestone">{proposal.milestone ? milestoneTypeLabel(proposal.milestone) : '-'}</Field>
        <Field label="Commitment">{commitmentLabel(proposal.commitment)}</Field>
      </dl>

      <h4>Verbatim quote</h4>
      {proposal.quote ? <blockquote className="quote">{proposal.quote}</blockquote> : <p className="muted">No quote was extracted.</p>}
      <details>
        <summary>Original reply text</summary>
        <p className="pre">{proposal.body ?? 'Not stored with this reply.'}</p>
      </details>
      <h4>Source evidence</h4>
      <EvidenceRefs ids={proposal.evidenceIds} byId={evidenceById} />

      <h4>Proposed allocations</h4>
      {proposal.allocations && proposal.allocations.length > 0 ? (
        <TableScroll label="Proposed allocations, scrolls sideways on narrow screens">
          <table className="data-table">
            <caption className="sr-only">Proposed dock allocations</caption>
            <thead>
              <tr>
                <th scope="col">Dock date</th>
                <th scope="col">Time</th>
                <th scope="col" className="num">Quantity</th>
              </tr>
            </thead>
            <tbody>
              {proposal.allocations.map((a) => (
                <tr key={`${a.date}-${a.time ?? 'none'}-${a.quantity}`}>
                  <td>{formatDay(a.date)}</td>
                  <td>{a.time ?? 'Any time that day'}</td>
                  <td className="num">{formatNumber(a.quantity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      ) : (
        <p className="muted">No allocation was identified in this reply.</p>
      )}

      <h4>Before and after</h4>
      {hasPreview && proposal.preview ? (
        <PreviewComparison before={detail.working} after={proposal.preview.forecast.working} />
      ) : (
        <p className="muted">Run Preview to see how the working forecast would change. Nothing is changed by previewing.</p>
      )}

      {reviewable ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <div className="actions">
            <button type="button" className="btn" disabled={!previewable || busy !== null} onClick={() => void preview()}>
              Preview
            </button>
          </div>
          {!previewable && (
            <p className="muted small">
              Preview needs a ready reply with an identified allocation. A reply that needs review must be completed with a manual correction, which this screen does not support yet.
            </p>
          )}
          <div className="field-block">
            <label htmlFor={`${idBase}-reason`}>Reason for this decision (required)</label>
            <textarea id={`${idBase}-reason`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <div className="actions">
            <button type="button" className="btn primary" disabled={!hasPreview || !reasonOk || busy !== null} onClick={() => void decide('accept')}>
              Accept
            </button>
            <button type="button" className="btn danger" disabled={!reasonOk || busy !== null} onClick={() => void decide('reject')}>
              Reject
            </button>
          </div>
          {!hasPreview && <p className="muted small">Accept is available after a preview of this reply.</p>}
          {!reasonOk && <p className="muted small">Enter a reason to enable Accept or Reject.</p>}
          <p className="muted small">Accepting changes the working forecast. A preview is refused if the case changed after it was made; preview again in that case.</p>
        </form>
      ) : (
        <p className="muted">Decision recorded{proposal.reason ? `: ${proposal.reason}` : '.'}</p>
      )}
    </article>
  );
}
