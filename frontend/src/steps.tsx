import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { CaseDetail, Evidence, Mode } from './api';
import { AskStep, SendStep } from './chase';
import { Disclosure, type Perform } from './components';
import { dayStateWords, formatDayLong, formatStampShort, poLabel } from './format';
import { demoPickers, ForecastStep, isReviewableProposal, ReplyStep, ReviewedReplies, type ReviewPhase } from './proposals';

type StepNumber = 1 | 2 | 3 | 4;
type WorkflowStep = StepNumber | 5 | 6;
const WORKFLOW_STEPS = [
  { number: 1, label: 'Draft email', title: 'Ask the supplier' },
  { number: 2, label: 'Approve email', title: 'Approve and send' },
  { number: 3, label: 'Supplier reply', title: 'Collect the supplier’s reply' },
  { number: 4, label: 'Review reply', title: 'Review the reply' },
  { number: 5, label: 'Preview forecast', title: 'Preview the forecast' },
  { number: 6, label: 'Decision', title: 'Decide on the forecast' },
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
  const savedPhase = review && review.proposalId === proposal?.id ? review.phase : 'reply';
  // Browsing another stage stays local. A new draft, send or reply moves the workflow forward.
  const progress = `${state.step}:${state.allDone}:${detail.drafts.map((d) => d.state).join(',')}:${detail.recordedSends.map((s) => s.status).join(',')}:${detail.proposals.map((p) => p.state).join(',')}`;
  const suggestedStep = state.allDone ? 6 : state.step === 4 ? PHASE_STEP[savedPhase] : state.step;
  const step = navigation?.progress === progress ? navigation.step : suggestedStep;
  const phase: ReviewPhase = step === 5
    ? savedPhase === 'correction' ? 'correction' : 'preview'
    : step === 6 ? savedPhase === 'reject' ? 'reject' : 'decision' : 'reply';
  const title = phase === 'correction' ? 'Confirm delivery details' : phase === 'reject' ? 'Reject the reply' : WORKFLOW_STEPS[step - 1].title;
  const completedThrough = state.allDone ? 6 : proposal?.previewId ? 5 : state.step - 1;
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

  useLayoutEffect(() => {
    if (!focusOnNavigate.current) return;
    focusOnNavigate.current = false;
    if (props.visible) titleRef.current?.focus();
  }, [navigation, props.visible]);

  useEffect(() => {
    const nav = navRef.current;
    const button = nav?.querySelector('[aria-current="step"]');
    if (!props.visible || !nav || !button) return;
    const bounds = nav.getBoundingClientRect();
    const active = button.getBoundingClientRect();
    if (active.left < bounds.left) nav.scrollLeft += active.left - bounds.left;
    else if (active.right > bounds.right) nav.scrollLeft += active.right - bounds.right;
  }, [props.visible, step]);

  return (
    <div className="workflow">
      <nav className="workflow-nav" ref={navRef} aria-label="Workflow steps">
        <ol>
          {WORKFLOW_STEPS.map(({ number, label }) => (
            <li key={number}>
              <button
                type="button"
                aria-current={number === step ? 'step' : undefined}
                disabled={props.busy !== null}
                onClick={() => selectStep(number)}
              >
                <span className="workflow-number" aria-hidden="true">
                  {number <= completedThrough ? <svg width="13" height="13" viewBox="0 0 13 13"><path d="m2.5 6.6 2.6 2.6 5.4-5.4" /></svg> : number}
                </span>
                <span className="sr-only">Step {number}: </span>{label}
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
        <div className="workflow-content">
          {step === 1 && <AskStep {...props} current />}
          {step === 2 && <SendStep {...props} current />}
          {step === 3 && (
            detail.recordedSends.length || detail.proposals.length
              ? <ReplyStep {...props} current onAskAgain={() => selectStep(1)} />
              : <p className="muted">Approve an email before collecting a reply.</p>
          )}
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
          {!proposal && step === 4 && (reviewed ? <ReviewedReplies detail={detail} /> : <p className="muted">No replies to review yet.</p>)}
          {!proposal && step === 5 && <p className="muted">Review a reply to preview its impact.</p>}
          {!proposal && step === 6 && (
            state.allDone ? (
              <div className="step-result">
                <h3>{lastDay ? `Forecast updated: ${formatDayLong(lastDay.date)} is ${dayStateWords(lastDay)}.` : 'Reply review complete.'}</h3>
                <button type="button" className="btn" onClick={() => selectStep(1)}>Ask again</button>
              </div>
            ) : <p className="muted">No reply is waiting for a decision.</p>
          )}
        </div>
      </section>
    </div>
  );
}
