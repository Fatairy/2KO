import { useEffect, useState } from 'react';
import { api, type AllocationSummary, type CaseDetail, type Draft, type Mode, type Proposal, type RecordedSend, type ReplayScenario } from './api';
import { Badge, Field, TableScroll, domId, type Perform } from './components';
import {
  allocationStatusLabel,
  draftStateLabel,
  formatNumber,
  formatStamp,
  isSimulatedSend,
  REPLAY_SEND_TAG,
  sendStatusLabel,
} from './format';

interface ChaseProps {
  detail: CaseDetail;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
}

const CHASEABLE: AllocationSummary['status'][] = ['credited', 'unconfirmed'];

export function ChaseSection({ detail, mode, busy, perform, reload }: ChaseProps) {
  const openDraftAllocations = new Set(detail.drafts.filter((d) => d.state === 'draft').map((d) => d.allocationId));

  const createDraft = async (allocation: AllocationSummary) => {
    const draft = await perform(
      `create-${allocation.id}`,
      (token) => api.createDraft(detail.id, allocation.id, token),
      (created: Draft) => `Draft ${created.chaseReference} created for ${allocation.poLineId}. Review it below before approving.`,
    );
    if (draft) await reload();
  };

  return (
    <>
      <h3>Allocations you can chase</h3>
      {detail.allocations.length === 0 ? (
        <p className="muted">No allocations for this material.</p>
      ) : (
        <TableScroll label="Allocations, scrolls sideways on narrow screens">
          <table className="data-table">
            <caption className="sr-only">Allocations and chase actions</caption>
            <thead>
              <tr>
                <th scope="col">PO line</th>
                <th scope="col">Shipment</th>
                <th scope="col" className="num">Quantity</th>
                <th scope="col" className="num">Unconfirmed</th>
                <th scope="col">Status</th>
                <th scope="col">Reason</th>
                <th scope="col">Chase</th>
              </tr>
            </thead>
            <tbody>
              {detail.allocations.map((a) => {
                const chaseable = CHASEABLE.includes(a.status);
                const hasOpen = openDraftAllocations.has(a.id);
                let hint = '';
                if (!chaseable) hint = 'Not chaseable: this allocation is excluded.';
                else if (hasOpen) hint = 'An open draft already exists for this allocation.';
                return (
                  <tr key={a.id}>
                    <td>{a.poLineId}</td>
                    <td>{a.shipmentId ?? '-'}</td>
                    <td className="num">{formatNumber(a.quantity)}</td>
                    <td className="num">{formatNumber(a.unconfirmedUnits)}</td>
                    <td>{allocationStatusLabel(a.status)}</td>
                    <td>{a.reason}</td>
                    <td>
                      {chaseable && (
                        <button
                          type="button"
                          className="btn"
                          disabled={busy !== null || hasOpen}
                          aria-label={`Draft chase for ${a.poLineId}`}
                          onClick={() => void createDraft(a)}
                        >
                          Draft chase
                        </button>
                      )}
                      {hint && <div className="muted small">{hint}</div>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableScroll>
      )}

      <h3>Chase drafts and recorded sends</h3>
      {detail.drafts.length === 0 ? (
        <p className="muted">No chase drafts yet. Use Draft chase on a credited or unconfirmed allocation.</p>
      ) : (
        detail.drafts.map((draft) => {
          const send = detail.recordedSends.find((s) => s.draftId === draft.id) ?? null;
          const replayEligible =
            mode === 'replay' &&
            send !== null &&
            send.status === 'simulated' &&
            !detail.proposals.some((p: Proposal) => p.sendId === send.id);
          return (
            <DraftCard
              key={draft.id}
              draft={draft}
              send={send}
              replayEligible={replayEligible}
              busy={busy}
              perform={perform}
              reload={reload}
              caseId={detail.id}
            />
          );
        })
      )}
    </>
  );
}

function DraftCard({
  draft,
  send,
  replayEligible,
  busy,
  perform,
  reload,
  caseId,
}: {
  draft: Draft;
  send: RecordedSend | null;
  replayEligible: boolean;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  caseId: string;
}) {
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');

  // Keep the editor in step with the server copy whenever the draft changes (new revision or reload).
  useEffect(() => {
    setSubject(draft.subject);
    setBody(draft.body);
  }, [draft.id, draft.revision, draft.subject, draft.body]);

  const open = draft.state === 'draft';
  const dirty = subject !== draft.subject || body !== draft.body;
  const canSave = open && dirty && subject.trim() !== '' && body.trim() !== '';
  const canApprove = open && !dirty;
  const idBase = domId('draft', draft.id);

  const save = async () => {
    const r = await perform(`save-${draft.id}`, (t) => api.saveDraft(draft.id, draft.revision, subject, body, t), 'Draft saved. Approve the saved text when it is right.');
    if (r) await reload();
  };

  const approve = async () => {
    const r = await perform(
      `approve-${draft.id}`,
      (t) => api.approveDraft(draft.id, draft.revision, t),
      (result) => `Approved. Recorded send status: ${sendStatusLabel(result.send)}.`,
    );
    if (r) await reload();
  };

  const reject = async () => {
    const r = await perform(`reject-${draft.id}`, (t) => api.rejectDraft(draft.id, draft.revision, reason.trim(), t), 'Draft rejected. Nothing was sent.');
    if (r) {
      setRejecting(false);
      setReason('');
      await reload();
    }
  };

  return (
    <article className="card" aria-labelledby={`${idBase}-title`}>
      <header className="card-head">
        <h4 id={`${idBase}-title`}>Chase {draft.chaseReference}</h4>
        <Badge tone={draft.state === 'frozen' ? 'ok' : draft.state === 'rejected' ? 'warn' : 'neutral'}>{draftStateLabel(draft.state)}</Badge>
        <span className="muted small">Draft revision {draft.revision}</span>
      </header>
      <dl className="facts">
        <Field label="Recipient">{draft.recipient}</Field>
        <Field label="PO line">{draft.poLineId}</Field>
        <Field label="Draft source">{draft.origin === 'case_template' ? 'Template from case data' : draft.origin === 'model' ? 'Drafted by the model, reviewed by a person' : draft.origin}</Field>
      </dl>

      {open ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <div className="field-block">
            <label htmlFor={`${idBase}-subject`}>Subject</label>
            <input id={`${idBase}-subject`} type="text" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-body`}>Message</label>
            <textarea id={`${idBase}-body`} rows={9} value={body} onChange={(e) => setBody(e.target.value)} />
          </div>
          {dirty && <p className="warn-text">You have unsaved edits. Save them before approving, because approval sends the saved draft only.</p>}
          <div className="actions">
            <button type="button" className="btn" disabled={!canSave || busy !== null} onClick={() => void save()}>
              Save edit
            </button>
            <button type="button" className="btn primary" disabled={!canApprove || busy !== null} onClick={() => void approve()}>
              Approve &amp; send
            </button>
            <button type="button" className="btn danger" disabled={busy !== null} aria-expanded={rejecting} onClick={() => setRejecting((v) => !v)}>
              Reject draft
            </button>
          </div>
          <p className="muted small">Approval sends this recipient, subject and message once, exactly as saved above.</p>
          {rejecting && (
            <div className="callout">
              <div className="field-block">
                <label htmlFor={`${idBase}-reject`}>Reason for rejecting (required)</label>
                <textarea id={`${idBase}-reject`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} required />
              </div>
              <div className="actions">
                <button type="button" className="btn danger" disabled={reason.trim() === '' || busy !== null} onClick={() => void reject()}>
                  Confirm rejection
                </button>
                <button type="button" className="btn" onClick={() => setRejecting(false)}>
                  Keep draft
                </button>
              </div>
            </div>
          )}
        </form>
      ) : (
        <div className="stack">
          <p>
            <strong>Subject:</strong> {draft.subject}
          </p>
          <p className="pre">{draft.body}</p>
          {draft.state === 'rejected' && draft.rejectReason && <p>Rejected: {draft.rejectReason}</p>}
        </div>
      )}

      {send ? (
        <SendBlock send={send} busy={busy} perform={perform} reload={reload} />
      ) : (
        <p className="muted small">No send recorded for this draft.</p>
      )}
      {replayEligible && send && <ReplayReplyPanel caseId={caseId} send={send} busy={busy} perform={perform} reload={reload} />}
    </article>
  );
}

function SendBlock({ send, busy, perform, reload }: { send: RecordedSend; busy: string | null; perform: Perform; reload: () => Promise<void> }) {
  const simulated = isSimulatedSend(send);
  const check = async () => {
    const r = await perform(`reconcile-${send.id}`, (t) => api.reconcileSend(send.id, t), (result) => `Delivery check: ${sendStatusLabel(result)}.`);
    if (r) await reload();
  };
  return (
    <div className="callout">
      <h5 className="send-title">
        Recorded send <Badge tone={simulated ? 'replay' : 'neutral'}>{simulated ? REPLAY_SEND_TAG : 'Live send'}</Badge>
      </h5>
      <dl className="facts compact">
        <Field label="Status">{sendStatusLabel(send)}</Field>
        <Field label="Recipient">{send.recipient}</Field>
        <Field label="Approved">{formatStamp(send.approvedAt)}</Field>
        <Field label="Approved by">{send.actor}</Field>
        <Field label="Sent">{send.sentAt ? formatStamp(send.sentAt) : simulated ? 'Not sent (simulated)' : 'Not confirmed'}</Field>
        <Field label="Chase reference">{send.chaseReference}</Field>
        <Field label="Mode">{simulated ? 'Simulated: no email left the app' : `Live, from ${send.senderMailbox ?? 'the recorded mailbox'}`}</Field>
      </dl>
      {send.failureReason && <p className="warn-text">Failure: {send.failureReason}</p>}
      {send.status === 'delivery_unknown' && !simulated && (
        <div className="actions">
          <button type="button" className="btn" disabled={busy !== null} onClick={() => void check()}>
            Check delivery
          </button>
        </div>
      )}
    </div>
  );
}

const SCENARIOS: { value: ReplayScenario; label: string }[] = [
  { value: 'split', label: 'Split: 6,000 Friday 18 December before shift, 14,000 Monday 21 December' },
  { value: 'slip', label: 'Slip: all 20,000 on Monday 21 December' },
  { value: 'pending', label: 'Pending: an estimate, not confirmed (needs a manual correction)' },
];

function ReplayReplyPanel({ caseId, send, busy, perform, reload }: { caseId: string; send: RecordedSend; busy: string | null; perform: Perform; reload: () => Promise<void> }) {
  const [scenario, setScenario] = useState<ReplayScenario>('split');
  const selectId = domId('replay-scenario', send.id);
  const simulate = async () => {
    const r = await perform(
      `replay-${send.id}`,
      (t) => api.replayReply(caseId, send.id, scenario, t),
      'Simulated supplier reply created. It is a labelled replay fixture; review it under Supplier replies.',
    );
    if (r) await reload();
  };
  return (
    <div className="callout replay">
      <p>
        <Badge tone="replay">{REPLAY_SEND_TAG}</Badge> No real supplier message is involved. The reply is a checked-in synthetic fixture.
      </p>
      <div className="field-block">
        <label htmlFor={selectId}>Replay scenario</label>
        <select id={selectId} value={scenario} onChange={(e) => setScenario(e.target.value as ReplayScenario)}>
          {SCENARIOS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </div>
      <div className="actions">
        <button type="button" className="btn" disabled={busy !== null} onClick={() => void simulate()}>
          Simulate supplier reply (replay)
        </button>
      </div>
    </div>
  );
}
