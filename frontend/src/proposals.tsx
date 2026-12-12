import { useEffect, useRef, useState } from 'react';
import { ApiError, api, type CaseDetail, type Evidence, type Forecast, type Mode, type Proposal, type ProposalAllocation, type RecordedSend, type ReplayScenario, type ReviewResponse } from './api';
import { Badge, Disclosure, Field, SourceLink, TableScroll, domId, type Perform } from './components';
import { useHeldToken } from './operatorToken';
import { lateQuantity } from './story';
import {
  dayStateWords,
  formatDayLong,
  formatDayShort,
  formatNumber,
  formatStampShort,
  milestoneTypeLabel,
  poLabel,
  proposalSourceLabel,
  proposalStateLabel,
  REPLAY_REPLY_TAG,
  REPLAY_SEND_TAG,
  unitWord,
} from './format';
import { boardMax, WeekBoard } from './weekboard';

interface ReplyProps {
  detail: CaseDetail;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
  current: boolean;
  /** Goes back to step 1 so the planner can ask again. */
  onAskAgain?: () => void;
}

// Step 3. Supplier reply

const SCENARIOS: { value: ReplayScenario; label: string }[] = [
  { value: 'split', label: 'Split: 6,000 on Friday 18 December before the shift, 14,000 on Monday 21 December' },
  { value: 'slip', label: 'Slip: all 20,000 on Monday 21 December' },
  { value: 'pending', label: 'Pending: an estimate, not confirmed (needs a manual correction)' },
];

const SCENARIO_TAG = /#(split|slip|pending)$/;

/** Which demo scenarios a send already received, read from each reply's source locator. */
function scenariosReceived(detail: CaseDetail, sendId: string): Set<ReplayScenario> {
  const seen = new Set<ReplayScenario>();
  const byId = new Map(detail.evidence.map((e) => [e.id, e]));
  for (const p of detail.proposals.filter((x) => x.sendId === sendId)) {
    for (const id of p.evidenceIds) {
      const m = SCENARIO_TAG.exec(byId.get(id)?.locator ?? '');
      if (m) seen.add(m[1] as ReplayScenario);
    }
  }
  return seen;
}

/** Simulated sends that still take a demo reply: none of their replies is open or accepted. Each lists the scenarios not yet used. */
export function demoPickers(detail: CaseDetail): { send: RecordedSend; scenarios: typeof SCENARIOS }[] {
  return [...detail.recordedSends]
    .reverse()
    .filter((s) => s.status === 'simulated')
    .filter((s) => !detail.proposals.some((p) => p.sendId === s.id && (p.state === 'ready' || p.state === 'needs_review' || p.state === 'accepted')))
    .map((s) => {
      const used = scenariosReceived(detail, s.id);
      return { send: s, scenarios: SCENARIOS.filter((x) => !used.has(x.value)) };
    });
}

export function ReplyStep(props: ReplyProps) {
  const { detail, mode, current, onAskAgain } = props;
  const waiting = [...detail.recordedSends].reverse().filter((s) => !detail.proposals.some((p) => p.sendId === s.id));
  const pickers = demoPickers(detail);
  const usable = pickers.filter((x) => x.scenarios.length > 0);
  const received = [...detail.proposals].reverse();
  const askAgainFocus = current && mode === 'replay' && pickers.length > 0 && usable.length === 0;

  return (
    <>
      {mode === 'replay' &&
        usable.map((x, i) => (
          <DemoReplyPicker
            key={`${x.send.id}:${x.scenarios.map((sc) => sc.value).join(',')}`}
            send={x.send}
            scenarios={x.scenarios}
            caseId={detail.id}
            busy={props.busy}
            perform={props.perform}
            reload={props.reload}
            focus={current && i === 0}
          />
        ))}
      {mode === 'replay' && pickers.length > 0 && usable.length === 0 && <p className="muted">Every demo reply has been used for this email. Ask the supplier again to get a new one.</p>}
      {mode === 'replay' && pickers.length === 0 && waiting.length === 0 && received.length === 0 && (
        <p className="muted">Replies appear here after an email is sent. In demo mode you pick a simulated reply.</p>
      )}
      {mode === 'live' && <GmailReplyCheck {...props} />}
      {mode === 'live' && <PasteReplyForm {...props} />}
      {mode !== 'replay' && mode !== 'live' && <p className="muted">Replies cannot be added in this mode.</p>}
      {onAskAgain && current && (
        <div className="actions">
          <button type="button" className="btn" data-step-focus={askAgainFocus ? '' : undefined} onClick={onAskAgain}>
            Ask the supplier again
          </button>
        </div>
      )}
      {received.length > 0 && (
        <Disclosure title="Replies received" hint={formatNumber(received.length)}>
          <ul className="plain-list">
            {received.map((p) => (
              <li key={p.id}>
                {p.source === 'replay_fixture' ? 'Simulated demo reply' : proposalSourceLabel(p.source)} from {p.sender}, {formatStampShort(p.receivedAt)}: {proposalStateLabel(p.state).toLowerCase()}.
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
    </>
  );
}

function DemoReplyPicker({ send, scenarios, caseId, busy, perform, reload, focus }: { send: RecordedSend; scenarios: typeof SCENARIOS; caseId: string; busy: string | null; perform: Perform; reload: () => Promise<void>; focus: boolean }) {
  const [scenario, setScenario] = useState<ReplayScenario>(scenarios[0].value);
  const selectId = domId('replay-scenario', send.id);
  const simulate = async () => {
    const r = await perform(
      `replay-${send.id}`,
      (t) => api.replayReply(caseId, send.id, scenario, t),
      'Demo reply created. It is a simulated fixture, not a message from the supplier. Preview it in step 4.',
    );
    if (r) await reload();
  };
  return (
    <div className="callout replay">
      <p>
        <Badge tone="replay">{REPLAY_SEND_TAG}</Badge> {send.chaseReference}
      </p>
      <div className="field-block">
        <label htmlFor={selectId}>Demo reply</label>
        <select id={selectId} value={scenario} onChange={(e) => setScenario(e.target.value as ReplayScenario)} data-step-focus={focus ? '' : undefined}>
          {scenarios.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </div>
      <div className="actions">
        <button type="button" className="btn primary" disabled={busy !== null} onClick={() => void simulate()}>
          Create demo reply
        </button>
      </div>
    </div>
  );
}

/** How often the open case page checks Gmail on its own. */
export const AUTO_CHECK_MS = 2 * 60 * 1000;
/** Errors that a later check cannot fix by itself: the automatic check stops and says why. */
const STOP_CODES = new Set(['mailbox_unavailable', 'mailbox_mismatch', 'send_not_confirmed', 'live_only', 'case_retired']);

type AutoState =
  | { kind: 'waiting_token' }
  | { kind: 'idle'; lastAt: Date | null; nextAt: Date; note: string | null }
  | { kind: 'checking' }
  | { kind: 'stopped'; reason: string };

const clock = (d: Date) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

function GmailReplyCheck({ detail, busy, perform, reload, current }: ReplyProps) {
  // The newest confirmed send: replies to it are what the planner is waiting for.
  const send = [...detail.recordedSends].reverse().find((x) => x.status === 'sent');
  const check = async () => {
    if (!send) return;
    const r = await perform(
      'gmail-sync',
      (t) => api.syncReplies(detail.id, send.id, t),
      (result) => `Checked the mailbox. ${result.proposals.length} reply proposal${result.proposals.length === 1 ? '' : 's'} found.`,
    );
    if (r) await reload();
  };
  const auto = useAutoReplyCheck(detail, send, busy, reload);
  return (
    <section className="callout" aria-labelledby="gmail-check-heading">
      <h4 id="gmail-check-heading">Check Gmail replies</h4>
      <p className="muted small">Looks in the registered mailbox for replies to an email that was really sent, and files each one as a proposal for you to review. If the mailbox is not connected, the check says so and fetches nothing.</p>
      <div className="actions">
        <button type="button" className="btn" disabled={!send || busy !== null} data-step-focus={current && send ? '' : undefined} onClick={() => void check()}>
          Check Gmail replies
        </button>
      </div>
      {!send && <p className="muted small">Available after an email has been sent.</p>}
      {send && <AutoCheckLine state={auto.state} found={auto.found} onResume={auto.resume} />}
    </section>
  );
}

function AutoCheckLine({ state, found, onResume }: { state: AutoState; found: string | null; onResume: () => void }) {
  return (
    <>
      <p className="muted small">
        {state.kind === 'waiting_token' && 'Automatic check every 2 minutes starts once the operator token is entered (it is asked for when you send or check).'}
        {state.kind === 'checking' && 'Checking the mailbox…'}
        {state.kind === 'idle' &&
          `Automatic check every 2 minutes while this page is open. ${state.lastAt ? `Last checked ${clock(state.lastAt)}. ` : ''}Next check around ${clock(state.nextAt)}.${state.note ? ` ${state.note}` : ''}`}
        {state.kind === 'stopped' && `Automatic check stopped: ${state.reason}`}
      </p>
      {state.kind === 'stopped' && (
        <div className="actions">
          <button type="button" className="btn" onClick={onResume}>
            Resume automatic check
          </button>
        </div>
      )}
      <p className="sr-only" role="status" aria-live="polite">
        {found ?? ''}
      </p>
      {found && <p className="small">{found}</p>}
    </>
  );
}

/**
 * Checks Gmail for replies every AUTO_CHECK_MS while the case page is open and visible.
 * Uses only a token that was already entered (never prompts), skips a round while another action
 * runs, and stops on errors that only a person can fix.
 */
function useAutoReplyCheck(detail: CaseDetail, send: RecordedSend | undefined, busy: string | null, reload: () => Promise<void>) {
  const heldToken = useHeldToken();
  const [state, setState] = useState<AutoState>({ kind: 'waiting_token' });
  const [found, setFound] = useState<string | null>(null);
  const [runId, setRunId] = useState(0);
  const busyRef = useRef(busy);
  const reloadRef = useRef(reload);
  const knownRef = useRef(new Set(detail.proposals.map((p) => p.id)));
  busyRef.current = busy;
  reloadRef.current = reload;
  knownRef.current = new Set(detail.proposals.map((p) => p.id));

  const caseId = detail.id;
  const sendId = send?.id;
  useEffect(() => {
    if (!sendId) return;
    let cancelled = false;
    let timer: number | undefined;
    let running = false;
    let lastAt: Date | null = null;

    const schedule = (delay: number, note: string | null = null) => {
      if (cancelled) return;
      const nextAt = new Date(Date.now() + delay);
      setState(heldToken() ? { kind: 'idle', lastAt, nextAt, note } : { kind: 'waiting_token' });
      timer = window.setTimeout(() => void tick(), delay);
    };

    const tick = async () => {
      if (cancelled || running) return;
      const token = heldToken();
      // Wait for the token, a visible page and no other action, then try again shortly.
      if (!token || document.visibilityState !== 'visible' || busyRef.current !== null) {
        schedule(token ? 15_000 : 5_000);
        return;
      }
      running = true;
      setState({ kind: 'checking' });
      try {
        const result = await api.syncReplies(caseId, sendId, token);
        lastAt = new Date();
        const fresh = result.proposals.filter((p) => !knownRef.current.has(p.id));
        if (fresh.length > 0) {
          setFound(`New reply from ${fresh[0].sender ?? 'the supplier'} at ${clock(lastAt)}. It is listed below for review.`);
          await reloadRef.current();
        }
        schedule(AUTO_CHECK_MS);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.code === 'sync_in_progress') {
          schedule(AUTO_CHECK_MS);
        } else if (err instanceof ApiError && (err.status === 401 || STOP_CODES.has(err.code))) {
          setState({ kind: 'stopped', reason: err.status === 401 ? 'the operator token was rejected. Check manually to enter it again.' : err.message });
        } else {
          lastAt = new Date();
          schedule(AUTO_CHECK_MS, `The last check failed (${err instanceof Error ? err.message : 'unknown error'}); it will try again.`);
        }
      } finally {
        running = false;
      }
    };

    // A page that comes back into view checks soon instead of waiting out the full interval.
    const onVisible = () => {
      if (document.visibilityState === 'visible' && !running) {
        window.clearTimeout(timer);
        schedule(1_000);
      }
    };
    document.addEventListener('visibilitychange', onVisible);
    schedule(heldToken() ? 1_000 : 5_000);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [caseId, sendId, heldToken, runId]);

  return { state, found, resume: () => setRunId((n) => n + 1) };
}

function PasteReplyForm({ detail, busy, perform, reload }: ReplyProps) {
  const [sender, setSender] = useState('');
  const [when, setWhen] = useState('');
  const [text, setText] = useState('');
  const [reference, setReference] = useState('');
  const [sendId, setSendId] = useState('');
  const idBase = domId('paste', detail.id);
  const confirmed = detail.recordedSends.filter((s) => s.status === 'sent');
  const ready = sender.trim() !== '' && when !== '' && text.trim() !== '';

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
      'Reply recorded. Review it in step 4. Nothing changes the forecast until you accept it.',
    );
    if (r) {
      setText('');
      await reload();
    }
  };

  return (
    <Disclosure title="Paste a supplier reply">
      <div className="stack">
        <p className="muted small">Paste the original reply. You vouch for its sender and time.</p>
        <div className="field-block">
          <label htmlFor={`${idBase}-sender`}>Sender address</label>
          <input id={`${idBase}-sender`} type="text" value={sender} onChange={(e) => setSender(e.target.value)} />
        </div>
        <div className="field-block">
          <label htmlFor={`${idBase}-when`}>When the reply arrived</label>
          <input id={`${idBase}-when`} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        </div>
        <div className="field-block">
          <label htmlFor={`${idBase}-send`}>Email it answers</label>
          <select id={`${idBase}-send`} value={sendId} onChange={(e) => setSendId(e.target.value)}>
            <option value="">None, keep it for review</option>
            {confirmed.map((s) => (
              <option key={s.id} value={s.id}>
                {s.chaseReference} to {s.recipient}
              </option>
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
        <div className="actions">
          <button type="button" className="btn primary" disabled={!ready || busy !== null} onClick={() => void submit()}>
            Record reply
          </button>
        </div>
      </div>
    </Disclosure>
  );
}

// Steps 4–6. Review the reply, preview its impact, then decide.

export type ReviewPhase = 'reply' | 'correction' | 'preview' | 'decision' | 'reject';

export function isReviewableProposal(proposal: Proposal) {
  return proposal.state === 'ready' || proposal.state === 'needs_review';
}

/** One plain sentence: what the reply changes and where the week ends up. */
export function reviewSentence(deliveries: ProposalAllocation[] | null, detail: CaseDetail, after: Forecast): string {
  const working = detail.working;
  const comparison = detail.comparison;
  const unit = unitWord(detail.materialId);
  const offered = (deliveries ?? []).map((d) => `${formatNumber(d.quantity)} on ${formatDayShort(d.date)}${d.time ? ` at ${d.time}` : ''}`);
  const list = offered.length <= 1 ? offered.join('') : `${offered.slice(0, -1).join(', ')} and ${offered[offered.length - 1]}`;
  const late = lateQuantity(working, comparison);
  const replaced =
    late.count === 1 && late.quantity > 0
      ? `the ${formatNumber(late.quantity)} ${late.dockDay ? `booked for ${formatDayShort(late.dockDay)}` : 'booked'}`
      : late.quantity > 0
        ? `the ${formatNumber(late.quantity)} ${unit} booked`
        : null;
  const only = deliveries && deliveries.length === 1 ? deliveries[0] : null;
  const movesAll = only !== null && late.count === 1 && late.dockDay !== null && only.quantity === late.quantity;
  const lead = movesAll
    ? `This reply moves all ${formatNumber(late.quantity)} from ${formatDayShort(late.dockDay)} to ${formatDayShort(only.date)}${only.time ? ` at ${only.time}` : ''}.`
    : offered.length === 0
      ? 'This reply changes the forecast.'
      : replaced
        ? `This reply replaces ${replaced} with ${list}.`
        : `This reply adds ${list}.`;

  const date = after.firstShortDay ?? after.days[after.days.length - 1]?.date;
  const day = after.days.find((d) => d.date === date);
  if (!day || !date) return lead;
  const weekday = formatDayLong(date).split(' ')[0];
  const ends = day.unmet > 0 ? `${weekday} is short ${formatNumber(day.unmet)}` : `${weekday} ends with ${formatNumber(day.closing)} left`;
  const held = working?.days.find((d) => d.date === date);
  const lateDay = comparison?.days.find((d) => d.date === date);
  const figure = (d: { closing: number; unmet: number }) => (d.unmet > 0 ? `short ${formatNumber(d.unmet)}` : formatNumber(d.closing));
  if (held && lateDay && figure(day) === figure(lateDay) && figure(held) !== figure(lateDay)) {
    return `${lead} ${ends}, the same as if the booking is late (${dayStateWords(held)} if it had held).`;
  }
  const alternatives: string[] = [];
  if (held) alternatives.push(`${figure(held)} if the booking held`);
  if (lateDay && (!held || figure(lateDay) !== figure(held))) alternatives.push(`${figure(lateDay)} if it is late`);
  return `${lead} ${ends}${alternatives.length ? `, instead of ${alternatives.join(' or ')}` : ''}.`;
}

/** One board after this reply, with today's forecast as a dashed ghost on every day that changes, and the point of the change in one sentence. */
export function BeforeAfter({ before, after, sentence }: { before: Forecast; after: Forecast; sentence: string }) {
  const max = boardMax(before, after);
  const afterByDate = new Map(after.days.map((d) => [d.date, d]));
  const changes = before.days
    .map((b) => ({ date: b.date, b, a: afterByDate.get(b.date) }))
    .filter(({ b, a }) => a && (a.closing !== b.closing || a.unmet !== b.unmet));
  return (
    <div className="before-after">
      <p className="review-sentence">{sentence}</p>
      <section aria-labelledby="ba-after">
        <h5 id="ba-after" className="board-title">
          After this reply <span className="board-title-note">Dashed outline: the forecast now, with booked deliveries</span>
        </h5>
        <WeekBoard forecast={after} max={max} label="Forecast after this reply, compared with the forecast now" against={before} ghost />
      </section>
      <details className="inline-details">
        <summary>Day by day</summary>
        {changes.length === 0 ? (
          <p>No day changes.</p>
        ) : (
          <ul className="plain-list changes">
            {changes.map(({ date, b, a }) => (
              <li key={date}>
                <strong>{formatDayShort(date)}:</strong> {dayStateWords(b)} becomes {dayStateWords(a)}
              </li>
            ))}
          </ul>
        )}
      </details>
    </div>
  );
}

type CorrectionPreview = { previewId: string; rows: ProposalAllocation[] };

function CorrectionForm({
  proposal,
  detail,
  busy,
  perform,
  reload,
  onPreviewed,
  onBack,
  unit,
}: {
  proposal: Proposal;
  detail: CaseDetail;
  busy: string | null;
  perform: ReplyProps['perform'];
  reload: () => Promise<void>;
  onPreviewed: (preview: CorrectionPreview) => void;
  onBack: () => void;
  unit: string;
}) {
  const idBase = domId('correction', proposal.id);
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [quantity, setQuantity] = useState('');
  const [quote, setQuote] = useState(proposal.quote ?? '');
  const [attest, setAttest] = useState(false);
  const [association, setAssociation] = useState('');
  const qty = Number(quantity);
  const ready = attest && quote.trim() !== '' && association.trim() !== '' && date !== '' && Number.isInteger(qty) && qty > 0;

  const submit = async () => {
    const rows: ProposalAllocation[] = [{ date, time: time || null, quantity: qty }];
    const r = await perform(
      `correct-${proposal.id}`,
      (t) =>
        api.previewReview(
          detail.id,
          {
            expectedRevision: detail.revision,
            proposalId: proposal.id,
            allocations: rows,
            evidenceIds: proposal.evidenceIds,
            manualCorrection: {
              allocationId: proposal.allocationId as string,
              sendId: proposal.sendId as string,
              sender: proposal.sender ?? '',
              senderAttested: attest,
              sourceEvidenceId: proposal.evidenceIds[0] ?? null,
              sourceQuote: quote.trim(),
              milestone: 'dock_eta',
              commitment: 'confirmed',
              associationReason: association.trim(),
            },
          },
          t,
        ),
      'Correction previewed. The forecast is unchanged.',
    );
    if (r) {
      await reload();
      onPreviewed({ previewId: r.previewId, rows });
    }
  };

  return (
    <form className="stack" onSubmit={(event) => event.preventDefault()}>
      <p className="muted small">Enter the dock date and quantity confirmed in the original reply.</p>
      <ReplyEvidence proposal={proposal} />
      <div className="field-block">
        <label htmlFor={`${idBase}-date`}>Dock date</label>
        <input id={`${idBase}-date`} type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      </div>
      <div className="field-block">
        <label htmlFor={`${idBase}-time`}>Dock time (optional)</label>
        <input id={`${idBase}-time`} type="time" value={time} onChange={(e) => setTime(e.target.value)} />
      </div>
      <div className="field-block">
        <label htmlFor={`${idBase}-qty`}>Quantity ({unit})</label>
        <input id={`${idBase}-qty`} type="number" min={1} step={1} value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </div>
      <div className="field-block">
        <label htmlFor={`${idBase}-quote`}>Quote from the reply, word for word</label>
        <textarea id={`${idBase}-quote`} rows={2} value={quote} onChange={(e) => setQuote(e.target.value)} />
      </div>
      <div className="field-block">
        <label htmlFor={`${idBase}-assoc`}>Why this reply answers this email</label>
        <input id={`${idBase}-assoc`} type="text" value={association} onChange={(e) => setAssociation(e.target.value)} />
      </div>
      <div className="field-block check">
        <label>
          <input type="checkbox" checked={attest} onChange={(e) => setAttest(e.target.checked)} /> I vouch for the sender and the time of this reply
        </label>
      </div>
      <div className="actions">
        <button type="button" className="btn" disabled={busy !== null} onClick={onBack}>Back to reply</button>
        <button type="button" className="btn primary" disabled={!ready || busy !== null} onClick={() => void submit()}>
          Preview correction
        </button>
      </div>
    </form>
  );
}

function commitmentLabel(value: string | null): string {
  switch (value) {
    case 'confirmed':
      return 'Confirmed by the supplier';
    case 'estimated':
      return 'An estimate only';
    case 'unknown':
      return 'Unknown';
    default:
      return value ?? '-';
  }
}

interface ForecastStepProps extends Pick<ReplyProps, 'detail' | 'busy' | 'perform' | 'reload' | 'applyCase'> {
  proposal: Proposal;
  phase: ReviewPhase;
  onPhase: (phase: ReviewPhase) => void;
}

export function ForecastStep({ proposal, phase, onPhase, detail, busy, perform, reload, applyCase }: ForecastStepProps) {
  const [reason, setReason] = useState('');
  const [correction, setCorrection] = useState<CorrectionPreview | null>(null);
  const rows = proposal.state === 'needs_review'
    ? correction && correction.previewId === proposal.previewId ? correction.rows : null
    : proposal.allocations;
  const previewable = proposal.state === 'ready' && proposal.allocations !== null && proposal.allocations.length > 0 && proposal.allocationId !== null;
  const correctable = proposal.state === 'needs_review' && proposal.allocationId !== null && proposal.sendId !== null;
  const hasPreview = Boolean(proposal.previewId && proposal.preview && rows?.length);
  const canPreview = hasPreview || previewable || correctable;
  const reasonOk = reason.trim() !== '';
  const idBase = domId('proposal', proposal.id);
  const unit = unitWord(detail.materialId);
  const afterForecast = proposal.preview?.forecast.working ?? null;

  const preview = async () => {
    if (hasPreview) {
      onPhase('preview');
      return;
    }
    if (correctable) {
      onPhase('correction');
      return;
    }
    if (!previewable || !rows) return;
    const r = await perform(
      `preview-${proposal.id}`,
      (t) =>
        api.previewReview(
          detail.id,
          { expectedRevision: detail.revision, proposalId: proposal.id, allocations: rows, evidenceIds: proposal.evidenceIds, manualCorrection: null },
          t,
        ),
      'Preview ready. The forecast is unchanged.',
    );
    if (r) {
      await reload();
      onPhase('preview');
    }
  };

  const decide = async (decision: 'accept' | 'reject') => {
    const r = await perform<ReviewResponse>(
      `${decision}-${proposal.id}`,
      (t) => {
        if (decision === 'accept') {
          if (!hasPreview || !proposal.previewId || !rows) throw new Error('Preview the reply before accepting it.');
          const allocations = rows.map((a) => ({ date: a.date, time: a.time, quantity: a.quantity }));
          return api.submitReview(
            detail.id,
            { expectedRevision: detail.revision, reason: reason.trim(), targetType: 'proposal', decision: 'accept', targetId: proposal.id, previewId: proposal.previewId, allocations },
            t,
          );
        }
        return api.submitReview(detail.id, { expectedRevision: detail.revision, reason: reason.trim(), targetType: 'proposal', decision: 'reject', targetId: proposal.id }, t);
      },
      (result) => {
        if (decision === 'reject') return 'Reply rejected. The forecast is unchanged.';
        const days = result.case.working?.days ?? [];
        const last = days[days.length - 1];
        return `Accepted. Forecast version ${result.case.projectionRevision} is now live${last ? `: ${formatDayLong(last.date)} is ${dayStateWords(last)}` : ''}.`;
      },
    );
    if (r) {
      setReason('');
      applyCase(r.case);
    }
  };

  return (
    <div className="stack">
      {phase === 'reply' && (
        <>
          <ProposalDetails proposal={proposal} unit={unit} />
          {!canPreview && <p className="muted small">This reply cannot be previewed.</p>}
          {correctable && !hasPreview && proposal.previewId && (
            <p className="muted small">Preview the correction again before accepting.</p>
          )}
          <div className="actions">
            {canPreview && (
              <button type="button" className="btn primary" disabled={busy !== null} onClick={() => void preview()}>
                {hasPreview ? 'View forecast preview' : correctable ? 'Confirm delivery details' : 'Preview forecast'}
              </button>
            )}
            <button type="button" className="btn" disabled={busy !== null} onClick={() => onPhase('reject')}>
              Reject reply
            </button>
          </div>
        </>
      )}
      {correctable && (
        <div hidden={phase !== 'correction'}>
          <CorrectionForm
            proposal={proposal}
            detail={detail}
            busy={busy}
            perform={perform}
            reload={reload}
            onPreviewed={(next) => { setCorrection(next); onPhase('preview'); }}
            onBack={() => onPhase('reply')}
            unit={unit}
          />
        </div>
      )}
      {phase === 'preview' && (
        <>
          {hasPreview && afterForecast && detail.working ? (
            <BeforeAfter before={detail.working} after={afterForecast} sentence={reviewSentence(rows, detail, afterForecast)} />
          ) : (
            <p className="muted">{hasPreview ? 'No stock forecast is available for comparison.' : 'No forecast preview for this reply yet.'}</p>
          )}
          <div className="actions">
            <button type="button" className="btn" disabled={busy !== null} onClick={() => onPhase('reply')}>Back to reply</button>
            {correctable && hasPreview && <button type="button" className="btn" disabled={busy !== null} onClick={() => onPhase('correction')}>Edit correction</button>}
            {!hasPreview && canPreview && (
              <button type="button" className="btn primary" disabled={busy !== null} onClick={() => void preview()}>
                {correctable ? 'Confirm delivery details' : 'Preview forecast'}
              </button>
            )}
            {hasPreview && (
              <button type="button" className="btn primary" disabled={busy !== null} onClick={() => onPhase('decision')}>
                Continue to decision
              </button>
            )}
          </div>
        </>
      )}
      {(phase === 'decision' || phase === 'reject') && (
        <form className="stack" onSubmit={(event) => event.preventDefault()}>
          <p className="muted">
            {phase === 'reject' ? 'Rejecting leaves the forecast unchanged.'
              : hasPreview ? `Accepting updates the forecast for ${poLabel(proposal.poLineId)}.` : 'The preview is unavailable. Preview the reply again before accepting.'}
          </p>
          {phase === 'decision' && hasPreview && rows && (
            <ul className="plain-list">
              {rows.map(({ date, time, quantity }, index) => (
                <li key={index}>{formatNumber(quantity)} {unit} · {formatDayShort(date)}{time && ` at ${time}`}</li>
              ))}
            </ul>
          )}
          <div className="field-block">
            <label htmlFor={`${idBase}-reason`}>Reason for your decision (required)</label>
            <textarea id={`${idBase}-reason`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <div className="actions">
            <button type="button" className="btn" disabled={busy !== null} onClick={() => onPhase(phase === 'decision' && hasPreview ? 'preview' : 'reply')}>Back</button>
            {phase === 'decision' && (
              <button type="button" className="btn primary" disabled={!hasPreview || !reasonOk || busy !== null} onClick={() => void decide('accept')}>
                Accept forecast
              </button>
            )}
            <button type="button" className="btn danger" disabled={!reasonOk || busy !== null} onClick={() => void decide('reject')}>
              Reject reply
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

export function ReviewedReplies({ detail }: { detail: CaseDetail }) {
  const unit = unitWord(detail.materialId);
  const reviewed = detail.proposals.filter((proposal) => !isReviewableProposal(proposal)).reverse();
  return reviewed.map((proposal) => (
    <article className="card" key={proposal.id}>
      <ProposalDetails proposal={proposal} unit={unit} />
      {proposal.reason && <p className="muted small">Reason: {proposal.reason}</p>}
    </article>
  ));
}

function ReplyEvidence({ proposal }: { proposal: Proposal }) {
  return (
    <>
      {proposal.quote && <blockquote className="quote">{proposal.quote}</blockquote>}
      <details className="inline-details">
        <summary>Whole reply</summary>
        <p className="pre">{proposal.body ?? 'The full text is not stored with this reply.'}</p>
      </details>
      <p className="small">
        <SourceLink ids={proposal.evidenceIds} title={`Reply from ${proposal.sender}`} label={proposal.source === 'replay_fixture' ? 'Source: simulated reply' : 'Reply source'} />
      </p>
    </>
  );
}

function ProposalDetails({ proposal, unit }: { proposal: Proposal; unit: string }) {
  const simulated = proposal.source === 'replay_fixture';
  return (
    <>
      <header className="card-head">
        <h4>Reply from {proposal.sender}</h4>
        <Badge tone={proposal.state === 'ready' ? 'ok' : proposal.state === 'rejected' ? 'warn' : 'neutral'}>{proposalStateLabel(proposal.state)}</Badge>
        {simulated ? <Badge tone="replay">{REPLAY_REPLY_TAG}</Badge> : <Badge>{proposalSourceLabel(proposal.source)}</Badge>}
      </header>
      {simulated && <p className="muted small">This is a synthetic reply made for the demo. It is not a message from the supplier.</p>}

      <dl className="facts compact">
        <Field label="Received">{formatStampShort(proposal.receivedAt)}</Field>
        <Field label="Delivery">{proposal.poLineId ? `${poLabel(proposal.poLineId)}${proposal.shipmentId ? `, shipment ${proposal.shipmentId}` : ''}` : 'Not identified yet'}</Field>
        <Field label="What it gives">{proposal.milestone ? milestoneTypeLabel(proposal.milestone) : '-'}</Field>
        <Field label="How firm">{commitmentLabel(proposal.commitment)}</Field>
      </dl>

      <ReplyEvidence proposal={proposal} />

      <h4>What the supplier now offers</h4>
      {proposal.allocations && proposal.allocations.length > 0 ? (
        <TableScroll label="Offered deliveries">
          <table className="data-table">
            <caption className="sr-only">Deliveries offered in the reply</caption>
            <thead>
              <tr>
                <th scope="col">Arrives</th>
                <th scope="col">Time</th>
                <th scope="col" className="num">Quantity ({unit})</th>
              </tr>
            </thead>
            <tbody>
              {proposal.allocations.map((a) => (
                <tr key={`${a.date}-${a.time ?? 'none'}-${a.quantity}`}>
                  <td>{formatDayShort(a.date)}</td>
                  <td>{a.time ?? 'Any time that day'}</td>
                  <td className="num">{formatNumber(a.quantity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      ) : (
        <p className="muted">No delivery date and quantity could be read from this reply.</p>
      )}

    </>
  );
}
