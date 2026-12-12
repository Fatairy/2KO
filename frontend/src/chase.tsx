import { useEffect, useState } from 'react';
import { api, type AllocationSummary, type CaseDetail, type Draft, type Mode, type RecordedSend } from './api';
import { Badge, Disclosure, Field, SourceLink, domId, type Perform } from './components';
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
export function AskStep({ detail, busy, perform, reload, current, onReview }: StepProps & { onReview: () => void }) {
  const openDraftAllocations = new Set(detail.drafts.filter((d) => d.state === 'draft').map((d) => d.allocationId));
  const chaseable = detail.allocations.filter((a) => CHASEABLE.includes(a.status));
  let focusGiven = false;

  const createDraft = async (allocation: AllocationSummary) => {
    const draft = await perform(
      `create-${allocation.id}`,
      (token) => api.createDraft(detail.id, allocation.id, token),
      (created: Draft) => `Draft ${created.chaseReference} is ready for ${poLabel(allocation.poLineId)}. Review it in step 2.`,
    );
    if (draft) await reload();
  };

  if (chaseable.length === 0) {
    return <p className="muted">No deliveries to chase. See Details for excluded deliveries.</p>;
  }

  // Recommendation first: the open delivery to ask about leads, waiting is the last option with its risk.
  const unit = unitWord(detail.materialId);
  const ordered = [...chaseable].sort((a, b) => Number(openDraftAllocations.has(a.id)) - Number(openDraftAllocations.has(b.id)));
  const late = detail.comparison;
  const lateRisk = late && late.deficitUnits > (detail.working?.deficitUnits ?? 0) ? late : null;
  const waitForecast = lateRisk ?? detail.working ?? late;
  const waitRisk = waitForecast && waitForecast.deficitUnits > 0
    ? `${lateRisk ? 'If late: ' : ''}${formatNumber(waitForecast.deficitUnits)} short${waitForecast.firstShortDay ? ` from ${formatDayShort(waitForecast.firstShortDay)}` : ''}`
    : '';

  return (
    <div className="delivery-choices">
      <p>Ask the supplier to confirm the quantity and arrival at the plant dock. You’ll review the draft before sending.</p>
      <ul className="rec-options">
          {ordered.map((a, i) => {
            const hasOpen = openDraftAllocations.has(a.id);
            const eta = a.installments[0]?.dockEta ?? a.promised ?? null;
            const recommended = i === 0;
            const focus = current && !hasOpen && !focusGiven;
            if (focus) focusGiven = true;
            return (
              <li key={a.id} className={recommended ? 'is-rec' : undefined}>
                <div className="delivery-order">
                  <h3>{poLabel(a.poLineId)}</h3>
                  {hasOpen ? <Badge>Draft ready</Badge> : recommended && <Badge tone="ok">Recommended</Badge>}
                  <SourceLink ids={a.evidenceIds} title={poLabel(a.poLineId)} label="Order source" />
                </div>
                <dl className="delivery-facts">
                  <Field label="Shipment">{a.shipmentId ?? 'Not assigned'}</Field>
                  <Field label="Quantity">{formatNumber(a.quantity)} {unit}</Field>
                  <Field label="Expected at dock">{eta ? formatDayShort(eta) : 'Not confirmed'}</Field>
                  {a.unconfirmedUnits > 0 && <Field label="Unconfirmed">{formatNumber(a.unconfirmedUnits)}</Field>}
                </dl>
                <div className="rec-act">
                  {hasOpen ? (
                    <button type="button" className="btn" disabled={busy !== null} onClick={onReview}>Review drafts</button>
                  ) : (
                    <button
                      type="button"
                      className={`btn${recommended ? ' primary' : ''}`}
                      disabled={busy !== null}
                      aria-label={`Draft email for ${poLabel(a.poLineId)}`}
                      data-step-focus={focus ? '' : undefined}
                      onClick={() => void createDraft(a)}
                    >
                      {busy === `create-${a.id}` ? 'Drafting…' : 'Draft email'}
                    </button>
                  )}
                </div>
              </li>
            );
          })}
      </ul>
      <div className="wait-option">
        <span>Wait for the booked delivery</span>
        {waitRisk && <strong>{waitRisk}</strong>}
        <a href={`#/cases/${encodeURIComponent(detail.id)}`}>Return to forecast</a>
      </div>
    </div>
  );
}

/** Step 2. The exact email, with the approval gate. Newest first. */
export function SendStep({ detail, mode, busy, perform, reload, current }: StepProps) {
  if (detail.drafts.length === 0) return <p className="muted">No email drafted yet.</p>;
  const drafts = [...detail.drafts].reverse();
  const renderDraft = (draft: Draft, focus: boolean) => {
    const send = detail.recordedSends.find((s) => s.draftId === draft.id) ?? null;
    return <DraftCard key={draft.id} draft={draft} send={send} mode={mode} busy={busy} perform={perform} reload={reload} focus={focus} />;
  };
  if (!current) return drafts.map((draft) => renderDraft(draft, false));

  const open = drafts.filter((draft) => draft.state === 'draft');
  const previous = drafts.filter((draft) => draft.state !== 'draft');
  return (
    <>
      {open.map((draft, index) => renderDraft(draft, index === 0))}
      {previous.length > 0 && (
        <Disclosure title="Previous emails" hint={formatNumber(previous.length)}>
          {previous.map((draft) => renderDraft(draft, false))}
        </Disclosure>
      )}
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
  const canApprove = open && !dirty && !rejecting;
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
    <article className="mail-editor" aria-labelledby={`${idBase}-title`}>
      <header className="card-head">
        <h4 id={`${idBase}-title`}>
          {poLabel(draft.poLineId)} · {draft.chaseReference}
        </h4>
        <Badge tone={draft.state === 'frozen' ? 'ok' : draft.state === 'rejected' ? 'warn' : 'neutral'}>{draftStateLabel(draft.state)}</Badge>
      </header>
      <dl className="mail-meta">
        <Field label="To" wide>
          {draft.recipient}
        </Field>
        <Field label="Draft source">{draft.origin === 'case_template' ? 'Part data template' : draft.origin === 'model' ? 'AI draft' : draft.origin}</Field>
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
            <textarea id={`${idBase}-body`} rows={6} value={body} onChange={(e) => setBody(e.target.value)} data-step-focus={focus && !canApprove ? '' : undefined} />
          </div>
          <p role="status" className={dirty ? 'warn-text' : 'muted small'}>
            {dirty
              ? 'Save your changes before approving. Only the saved version can be sent.'
              : mode === 'replay'
                ? 'Demo mode: approval simulates delivery. No email leaves the app.'
                : mode === 'fixture' ? 'Read-only preview. Sending is unavailable.'
                : 'Approval sends this exact email once to the recipient above.'}
          </p>
          <div className="actions">
            <button type="button" className="btn primary" disabled={!canApprove || busy !== null} data-step-focus={focus && canApprove ? '' : undefined} onClick={() => void approve()}>
              Approve and send
            </button>
            {dirty && <button type="button" className="btn" disabled={!canSave || busy !== null || rejecting} onClick={() => void save()}>
              Save changes
            </button>}
            <button type="button" className="btn danger" disabled={busy !== null} aria-expanded={rejecting} onClick={() => setRejecting((v) => !v)}>
              Reject draft
            </button>
          </div>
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
