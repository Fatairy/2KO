import { useEffect, useState } from 'react';
import { api, type AllocationSummary, type CaseDetail, type Draft, type Mode, type RecordedSend } from './api';
import { Badge, Field, domId, type Perform } from './components';
import {
  draftStateLabel,
  formatDayShort,
  formatNumber,
  formatStampShort,
  isSimulatedSend,
  poLabel,
  REPLAY_SEND_TAG,
  sendStatusLabel,
  unitWord,
} from './format';

interface StepProps {
  detail: CaseDetail;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  /** True while this step is the one the planner should act on: only then does it carry the focus target. */
  current: boolean;
}

const CHASEABLE: AllocationSummary['status'][] = ['credited', 'unconfirmed'];

/** Step 1. Ask the supplier about a delivery on order. */
export function AskStep({ detail, busy, perform, reload, current }: StepProps) {
  const openDraftAllocations = new Set(detail.drafts.filter((d) => d.state === 'draft').map((d) => d.allocationId));
  const chaseable = detail.allocations.filter((a) => CHASEABLE.includes(a.status));
  let focusGiven = false;

  const createDraft = async (allocation: AllocationSummary) => {
    const draft = await perform(
      `create-${allocation.id}`,
      (token) => api.createDraft(detail.id, allocation.id, token),
      (created: Draft) => `Draft ${created.chaseReference} is ready for ${poLabel(allocation.poLineId)}. Check the email, then approve it in step 2.`,
    );
    if (draft) await reload();
  };

  if (chaseable.length === 0) {
    return <p className="muted">No delivery on order for this part can be chased. Deliveries that are not counted are listed under Details.</p>;
  }

  return (
    <ul className="ask-list">
      {chaseable.map((a) => {
        const hasOpen = openDraftAllocations.has(a.id);
        const eta = a.installments[0]?.dockEta ?? a.promised ?? null;
        const focus = current && !hasOpen && !focusGiven;
        if (focus) focusGiven = true;
        return (
          <li key={a.id}>
            <div>
              <p className="ask-title">
                {poLabel(a.poLineId)}: {formatNumber(a.quantity)} {unitWord(detail.materialId)}
                {eta ? `, booked for ${formatDayShort(eta)}` : ''}
              </p>
              <p className="muted small">
                {a.shipmentId ? `Shipment ${a.shipmentId}. ` : ''}
                {a.unconfirmedUnits > 0 ? `${formatNumber(a.unconfirmedUnits)} not confirmed.` : 'Booked, not yet confirmed by the supplier.'}
              </p>
            </div>
            <div className="ask-action">
              <button
                type="button"
                className="btn primary"
                disabled={busy !== null || hasOpen}
                aria-label={`Ask the supplier about ${poLabel(a.poLineId)}`}
                data-step-focus={focus ? '' : undefined}
                onClick={() => void createDraft(a)}
              >
                Ask the supplier
              </button>
              {hasOpen && <p className="muted small">A draft is already waiting for approval.</p>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Step 2. The exact email, with the approval gate. Newest first. */
export function SendStep({ detail, mode, busy, perform, reload, current }: StepProps) {
  if (detail.drafts.length === 0) return <p className="muted">No email drafted yet.</p>;
  const drafts = [...detail.drafts].reverse();
  let focusGiven = false;
  return (
    <>
      {drafts.map((draft) => {
        const send = detail.recordedSends.find((s) => s.draftId === draft.id) ?? null;
        const focus = current && draft.state === 'draft' && !focusGiven;
        if (focus) focusGiven = true;
        return <DraftCard key={draft.id} draft={draft} send={send} mode={mode} busy={busy} perform={perform} reload={reload} focus={focus} />;
      })}
    </>
  );
}

function DraftCard({
  draft,
  send,
  mode,
  busy,
  perform,
  reload,
  focus,
}: {
  draft: Draft;
  send: RecordedSend | null;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  focus: boolean;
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
    const r = await perform(`save-${draft.id}`, (t) => api.saveDraft(draft.id, draft.revision, subject, body, t), 'Edit saved. Approve and send when the email is right.');
    if (r) await reload();
  };

  const approve = async () => {
    const r = await perform(
      `approve-${draft.id}`,
      (t) => api.approveDraft(draft.id, draft.revision, t),
      (result) =>
        isSimulatedSend(result.send)
          ? 'Approved. Demo mode: the send was simulated and no email left the app. Choose a demo reply in step 3.'
          : `Approved. Send status: ${sendStatusLabel(result.send)}.`,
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
        <h4 id={`${idBase}-title`}>
          Email {draft.chaseReference} about {poLabel(draft.poLineId)}
        </h4>
        <Badge tone={draft.state === 'frozen' ? 'ok' : draft.state === 'rejected' ? 'warn' : 'neutral'}>{draftStateLabel(draft.state)}</Badge>
      </header>
      <dl className="facts">
        <Field label="To" wide>
          {draft.recipient}
        </Field>
        <Field label="Written by">{draft.origin === 'case_template' ? 'Template filled from the part data' : draft.origin === 'model' ? 'Drafted by the model, checked by a person' : draft.origin}</Field>
        <Field label="Version">{draft.revision}</Field>
      </dl>

      {open ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <div className="field-block">
            <label htmlFor={`${idBase}-subject`}>Subject</label>
            <input id={`${idBase}-subject`} type="text" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
          <div className="field-block">
            <label htmlFor={`${idBase}-body`}>Message</label>
            <textarea id={`${idBase}-body`} rows={9} value={body} onChange={(e) => setBody(e.target.value)} data-step-focus={focus && !canApprove ? '' : undefined} />
          </div>
          <div className="actions">
            <button type="button" className="btn primary" disabled={!canApprove || busy !== null} data-step-focus={focus && canApprove ? '' : undefined} onClick={() => void approve()}>
              Approve and send
            </button>
            <button type="button" className="btn" disabled={!canSave || busy !== null} onClick={() => void save()}>
              Save edit
            </button>
            <button type="button" className="btn danger" disabled={busy !== null} aria-expanded={rejecting} onClick={() => setRejecting((v) => !v)}>
              Reject draft
            </button>
          </div>
          <p className={dirty ? 'warn-text' : 'muted small'}>
            {dirty
              ? 'Save your edit first. Approval sends the saved email only.'
              : mode === 'replay'
                ? 'Approval sends this email once, exactly as saved. In demo mode the send is simulated and no email leaves the app.'
                : 'Approval sends this email once, to this recipient, exactly as saved.'}
          </p>
          {rejecting && (
            <div className="callout">
              <div className="field-block">
                <label htmlFor={`${idBase}-reject`}>Why reject this draft? (required)</label>
                <textarea id={`${idBase}-reject`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} required />
              </div>
              <div className="actions">
                <button type="button" className="btn danger" disabled={reason.trim() === '' || busy !== null} onClick={() => void reject()}>
                  Reject draft and record the reason
                </button>
                <button type="button" className="btn" onClick={() => setRejecting(false)}>
                  Keep draft
                </button>
              </div>
              {reason.trim() === '' && <p className="muted small">Add a reason to reject.</p>}
            </div>
          )}
        </form>
      ) : (
        <div className="stack">
          <p>
            <strong>Subject:</strong> {draft.subject}
          </p>
          <p className="pre">{draft.body}</p>
          {draft.state === 'rejected' && draft.rejectReason && <p>Rejected because: {draft.rejectReason}</p>}
        </div>
      )}

      {send ? <SendBlock send={send} busy={busy} perform={perform} reload={reload} /> : draft.state === 'frozen' ? <p className="muted small">No send is recorded for this draft.</p> : null}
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
        Send record <Badge tone={simulated ? 'replay' : 'neutral'}>{simulated ? REPLAY_SEND_TAG : 'Live send'}</Badge>
      </h5>
      <dl className="facts compact">
        <Field label="Status">{sendStatusLabel(send)}</Field>
        <Field label="To" wide>
          {send.recipient}
        </Field>
        <Field label="Approved by">
          {send.actor}, {formatStampShort(send.approvedAt)}
        </Field>
        <Field label="Sent">{send.sentAt ? formatStampShort(send.sentAt) : simulated ? 'Not sent. This was simulated.' : 'Not confirmed'}</Field>
        <Field label="Reference">{send.chaseReference}</Field>
        <Field label="How">{simulated ? 'Simulated in demo mode. No email left the app.' : `Live, from ${send.senderMailbox ?? 'the recorded mailbox'}`}</Field>
      </dl>
      {send.failureReason && <p className="warn-text">The send failed: {send.failureReason}</p>}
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
