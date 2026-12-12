import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { CaseDetail, Evidence, Mode } from './api';
import { AskStep, SendStep } from './chase';
import { Disclosure, type Perform } from './components';
import { dayStateWords, formatDayLong, formatStampShort, poLabel } from './format';
import { demoPickers, ForecastStep, isReviewableProposal, ReplyStep, ReviewedReplies, type ReviewPhase } from './proposals';

type StepNumber = 1 | 2 | 3 | 4;
type WorkflowStep = StepNumber | 5 | 6;
const WORKFLOW_STEPS = [
  { number: 1, label: 'Draft email', short: 'Draft', title: 'Which delivery needs confirmation?' },
  { number: 2, label: 'Approve email', short: 'Approve', title: 'Review the email before sending' },
  { number: 3, label: 'Supplier reply', short: 'Reply', title: 'Collect the supplier’s reply' },
  { number: 4, label: 'Review reply', short: 'Review', title: 'Check the supplier’s offer' },
  { number: 5, label: 'Preview forecast', short: 'Preview', title: 'How would stock change?' },
  { number: 6, label: 'Decision', short: 'Decide', title: 'Decide on the forecast' },
] as const;

const PHASE_STEP: Record<ReviewPhase, WorkflowStep> = { reply: 4, correction: 5, preview: 5, decision: 6, reject: 6 };

/** Where the case really is. The stepper follows this; it never keeps its own copy of progress. */
export function currentStep(detail: CaseDetail): { step: StepNumber; allDone: boolean } {
  const pendingReply = detail.proposals.some(isReviewableProposal);
  if (pendingReply) return { step: 4, allDone: false };
  if (detail.drafts.some((d) => d.state === 'draft')) return { step: 2, allDone: false };
  // A send is still waiting when no reply is attached to it, or every reply attached to it was rejected.
  const awaiting = detail.recordedSends.some((s) => {
    const replies = detail.proposals.filter((p) => p.sendId === s.id);
    return replies.length === 0 || replies.every((p) => p.state === 'rejected');
  });
  if (awaiting) return { step: 3, allDone: false };
  if (detail.proposals.some((p) => p.state === 'accepted')) return { step: 4, allDone: true };
  return { step: 1, allDone: false };
}

/** The current supplier follow-up, from the saved state of the case. */
export function nextStepLine(detail: CaseDetail, mode: Mode | null): { text: string; action: boolean } {
  const state = currentStep(detail);
  if (state.allDone) return { text: 'Forecast updated from the supplier’s reply.', action: true };
  switch (state.step) {
    case 2: {
      const d = detail.drafts.find((x) => x.state === 'draft');
      return { text: `Review the draft email for ${poLabel(d?.poLineId)}.`, action: true };
    }
    case 3:
      if (mode === 'replay') {
        const pickers = demoPickers(detail);
        if (pickers.length > 0 && pickers.every((x) => x.scenarios.length === 0)) return { text: 'Ask the supplier again.', action: true };
        return { text: 'Choose the supplier’s demo reply.', action: true };
      }
      return { text: 'Check for or record the supplier’s reply.', action: true };
    case 4:
      return { text: 'Review the supplier’s reply.', action: true };
    default: {
      const a = detail.allocations.find((x) => x.status === 'credited' || x.status === 'unconfirmed');
      if (a) return { text: `Ask the supplier about ${poLabel(a.poLineId)}.`, action: true };
      return { text: 'Nothing to do now.', action: false };
    }
  }
}

interface StepperProps {
  detail: CaseDetail;
  mode: Mode | null;
  busy: string | null;
  perform: Perform;
  reload: () => Promise<void>;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
  visible: boolean;
}

export function Stepper(props: StepperProps) {
  const { detail } = props;
  const state = currentStep(detail);
  const [review, setReview] = useState<{ proposalId: string; phase: ReviewPhase } | null>(null);
  const [navigation, setNavigation] = useState<{ step: WorkflowStep; progress: string } | null>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const focusOnNavigate = useRef(false);

  const pending = detail.proposals.filter(isReviewableProposal).reverse();
  const proposal = pending.find((p) => p.id === review?.proposalId) ?? pending[0];
  const hasDraft = detail.drafts.some(d => d.state === 'draft');
  const savedPhase = review && review.proposalId === proposal?.id ? review.phase : 'reply';
  // Browsing another stage stays local. A new draft, send or reply moves the workflow forward.
  const progress = `${state.step}:${state.allDone}:${detail.drafts.map((d) => d.state).join(',')}:${detail.recordedSends.map((s) => s.status).join(',')}:${detail.proposals.map((p) => p.state).join(',')}`;
  const suggestedStep = state.allDone ? 6 : state.step === 4 ? PHASE_STEP[savedPhase] : state.step;
  const step = navigation?.progress === progress ? navigation.step : suggestedStep;
  const phase: ReviewPhase = step === 5
    ? savedPhase === 'correction' ? 'correction' : 'preview'
    : step === 6 ? savedPhase === 'reject' ? 'reject' : 'decision' : 'reply';
  const title = phase === 'correction' ? 'Confirm delivery details' : phase === 'reject' ? 'Reject the reply'
    : step === 6 && state.allDone ? 'Forecast updated'
    : step === 2 && !hasDraft ? 'Supplier emails'
    : step === 3 && props.mode === 'replay' ? 'Choose a simulated reply'
    : WORKFLOW_STEPS[step - 1].title;
  const previewReady = Boolean(proposal?.previewId && proposal.preview);
  const completedThrough = state.allDone ? 6 : previewReady ? 5 : state.step - 1;
  const resumeStep = state.allDone ? 6 : previewReady ? 5 : state.step;
  const changeStep = (next: WorkflowStep) => {
    focusOnNavigate.current = true;
    setNavigation({ step: next, progress });
  };
  const selectStep = (next: WorkflowStep) => {
    if (next === step) return;
    if (proposal && next >= 4) {
      setReview({ proposalId: proposal.id, phase: next === 4 ? 'reply' : next === 5 ? 'preview' : 'decision' });
    }
    changeStep(next);
  };
  const showReview = (proposalId: string, nextPhase: ReviewPhase) => {
    setReview({ proposalId, phase: nextPhase });
    changeStep(PHASE_STEP[nextPhase]);
  };
  const days = detail.working?.days ?? [];
  const lastDay = days[days.length - 1];
  const reviewed = detail.proposals.some((p) => !isReviewableProposal(p));
  const unavailable = (message: string) => (
    <div className="stage-guide">
      <p>{message}</p>
      <button className="btn primary" type="button" disabled={props.busy !== null} onClick={() => selectStep(resumeStep)}>
        {state.allDone ? 'View outcome' : `Go to step ${resumeStep}: ${WORKFLOW_STEPS[resumeStep - 1].label}`}
      </button>
    </div>
  );

  useLayoutEffect(() => {
    if (!focusOnNavigate.current) return;
    focusOnNavigate.current = false;
    if (props.visible) titleRef.current?.focus();
  }, [navigation, props.visible]);

  useEffect(() => {
    const nav = navRef.current;
    const button = nav?.querySelector('[aria-current="step"]');
    if (!props.visible || !nav || !button) return;
    const reveal = () => {
      const bounds = nav.getBoundingClientRect();
      const active = button.getBoundingClientRect();
      if (active.left < bounds.left || active.right > bounds.right) {
        nav.scrollLeft += active.left - bounds.left - (bounds.width - active.width) / 2;
      }
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(nav);
    return () => observer.disconnect();
  }, [props.visible, step]);

  return (
    <div className="workflow">
      <nav className="workflow-nav" ref={navRef} aria-label="Workflow steps">
        <ol onKeyDown={(event) => {
          if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
          const buttons = [...event.currentTarget.querySelectorAll('button')];
          const index = buttons.indexOf(event.target as HTMLButtonElement);
          event.preventDefault();
          buttons[index + (event.key === 'ArrowLeft' ? -1 : 1)]?.focus();
        }}>
          {WORKFLOW_STEPS.map(({ number, label, short }) => (
            <li key={number} className={number <= completedThrough ? 'stage-done' : undefined}>
              <button
                type="button"
                aria-current={number === step ? 'step' : undefined}
                disabled={props.busy !== null}
                onClick={() => selectStep(number)}
              >
                <span className="workflow-number" aria-hidden="true">
                  {number <= completedThrough ? <svg width="13" height="13" viewBox="0 0 13 13"><path d="m2.5 6.6 2.6 2.6 5.4-5.4" /></svg> : number}
                </span>
                <span className="sr-only">Step {number}: {label}</span>
                <span aria-hidden="true" className="stage-full">{label}</span>
                <span aria-hidden="true" className="stage-short">{short}</span>
                {number <= completedThrough && <span className="sr-only"> (complete)</span>}
              </button>
            </li>
          ))}
        </ol>
      </nav>
      <section className="panel" aria-labelledby="workflow-stage-title">
        <header className="panel-head">
          <h2 id="workflow-stage-title" tabIndex={-1} ref={titleRef} data-step-focus="">{title}</h2>
          <span className="muted small">Step {step} of {WORKFLOW_STEPS.length}</span>
        </header>
        <div className="workflow-content" data-stage={step}>
          {step === 1 && <AskStep {...props} current onReview={() => selectStep(2)} />}
          {detail.drafts.length > 0 ? (
            <div hidden={step !== 2}>
              <SendStep {...props} current />
              {step === 2 && !hasDraft && unavailable('There are no drafts awaiting approval.')}
            </div>
          ) : step === 2 && unavailable('Choose a delivery and draft an email first. You can edit it here before sending.')}
          {detail.recordedSends.length || detail.proposals.length ? (
            <div hidden={step !== 3}>
              <ReplyStep {...props} current={step === 3 && props.visible} onAskAgain={() => selectStep(1)} />
            </div>
          ) : step === 3 && unavailable('Approve an email before collecting a supplier reply.')}
          {proposal && (
            <div className="stack" hidden={step < 4}>
              {pending.length > 1 && (
                <div className="field-block">
                  <label htmlFor="reply-under-review">Reply under review</label>
                  <select
                    id="reply-under-review"
                    value={proposal.id}
                    disabled={props.busy !== null}
                    onChange={(event) => showReview(event.target.value, 'reply')}
                  >
                    {pending.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.sender} · {detail.recordedSends.find((send) => send.id === p.sendId)?.chaseReference ?? poLabel(p.poLineId)} · {formatStampShort(p.receivedAt)}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <ForecastStep key={proposal.id} {...props} proposal={proposal} phase={phase} onPhase={(next) => showReview(proposal.id, next)} />
              {step === 4 && reviewed && <Disclosure title="Reviewed replies"><ReviewedReplies detail={detail} /></Disclosure>}
            </div>
          )}
          {!proposal && step === 4 && (reviewed ? <ReviewedReplies detail={detail} /> : unavailable('The supplier’s message and proposed delivery dates will appear here once a reply arrives.'))}
          {!proposal && step === 5 && unavailable(state.allDone ? 'The approved changes are already in the forecast.' : 'Review a supplier reply before comparing it with the current forecast.')}
          {!proposal && step === 6 && (
            state.allDone ? (
              <div className="step-result">
                <div>
                  <h3>{lastDay ? `${formatDayLong(lastDay.date)}: ${dayStateWords(lastDay)}` : 'Reply review complete.'}</h3>
                  <p>Forecast version {detail.projectionRevision} · <a href="#/history">View decision history</a></p>
                </div>
                <div className="actions">
                  <a className="btn primary" href={`#/cases/${encodeURIComponent(detail.id)}`}>View forecast</a>
                  <button type="button" className="btn" onClick={() => selectStep(1)}>Ask again</button>
                </div>
              </div>
            ) : unavailable('A supplier reply is required. You can accept a forecast only after previewing its impact.')
          )}
        </div>
      </section>
    </div>
  );
}
