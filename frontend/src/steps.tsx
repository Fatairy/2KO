import { useEffect, useState, type ReactNode } from 'react';
import type { CaseDetail, Evidence, Mode } from './api';
import { AskStep, SendStep } from './chase';
import type { Perform } from './components';
import { dayStateWords, formatDayLong, formatStampShort, isSimulatedSend, poLabel } from './format';
import { demoPickers, ForecastStep, ReplyStep } from './proposals';

type StepNumber = 1 | 2 | 3 | 4;

/** Where the case really is. The stepper follows this; it never keeps its own copy of progress. */
export function currentStep(detail: CaseDetail): { step: StepNumber; allDone: boolean } {
  const pendingReply = detail.proposals.some((p) => p.state === 'ready' || p.state === 'needs_review');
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

/** The one line that says what to do now, from the real state of the case. */
export function nextStepLine(detail: CaseDetail, mode: Mode | null): { text: string; action: boolean } {
  const state = currentStep(detail);
  if (state.allDone) return { text: 'Done: forecast updated', action: true };
  const open = detail.conflicts.find((c) => c.status === 'open');
  switch (state.step) {
    case 2: {
      const d = detail.drafts.find((x) => x.state === 'draft');
      return { text: `Next: read the email about ${poLabel(d?.poLineId)} and approve it`, action: true };
    }
    case 3:
      if (mode === 'replay') {
        const pickers = demoPickers(detail);
        if (pickers.length > 0 && pickers.every((x) => x.scenarios.length === 0)) return { text: 'Next: ask the supplier again', action: true };
        return { text: 'Next: choose the supplier’s demo reply', action: true };
      }
      return { text: 'Next: record the supplier’s reply', action: true };
    case 4:
      if (detail.proposals.some((p) => p.state === 'needs_review'))
        return { text: 'Next: enter what the supplier’s estimate confirms, then preview and decide', action: true };
      return { text: 'Next: preview the supplier’s reply and decide', action: true };
    default: {
      const taken = new Set(detail.drafts.filter((d) => d.state === 'draft').map((d) => d.allocationId));
      const a = detail.allocations.find((x) => (x.status === 'credited' || x.status === 'unconfirmed') && !taken.has(x.id));
      if (a) return { text: `Next: ask the supplier about ${poLabel(a.poLineId)}`, action: true };
      if (open) return { text: `Next: choose the right status for shipment ${open.shipmentId ?? ''}`.trim(), action: true };
      return { text: 'Nothing to do now', action: false };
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
}

export function Stepper(props: StepperProps) {
  const { detail } = props;
  const state = currentStep(detail);
  const [chaseAgain, setChaseAgain] = useState(false);

  // A new state of the case ends "chase again": the stepper then follows the case once more.
  const signature = `${detail.drafts.length}:${detail.recordedSends.length}:${detail.proposals.length}:${detail.drafts.map((d) => d.state).join('')}`;
  useEffect(() => {
    setChaseAgain(false);
  }, [signature]);

  // Back to step 1, with focus on its main control so the keyboard does not fall to the page.
  const askAgainFocus = () => {
    setChaseAgain(true);
    requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector<HTMLElement>('[data-step-focus]')?.focus()));
  };

  const showDone = state.allDone && !chaseAgain;
  const active: StepNumber = chaseAgain ? 1 : state.step;

  const latestDraft = detail.drafts[detail.drafts.length - 1];
  const latestFrozen = [...detail.drafts].reverse().find((d) => d.state === 'frozen');
  const latestSend = detail.recordedSends[detail.recordedSends.length - 1];
  const latestReply = detail.proposals[detail.proposals.length - 1];
  const accepted = [...detail.proposals].reverse().find((p) => p.state === 'accepted');
  const lastDay = detail.working?.days[detail.working.days.length - 1];

  const summaries: Record<StepNumber, { done: string; todo: string }> = {
    1: {
      done: latestDraft ? `Drafted email ${latestDraft.chaseReference} to ${latestDraft.recipient} about ${poLabel(latestDraft.poLineId)}.` : 'Drafted.',
      todo: 'Draft an email to the supplier about a delivery on order.',
    },
    2: {
      done: latestSend
        ? `Approved by ${latestSend.actor}, ${formatStampShort(latestSend.approvedAt)}.${isSimulatedSend(latestSend) ? ' Demo mode: simulated send, no email left the app.' : ''}`
        : latestFrozen
          ? 'Approved.'
          : 'Not sent.',
      todo: 'You read the exact email and approve it. Nothing is sent before that.',
    },
    3: {
      done: latestReply ? `Reply from ${latestReply.sender}, ${formatStampShort(latestReply.receivedAt)}.` : 'Reply received.',
      todo: 'The supplier answers. In demo mode you choose the answer.',
    },
    4: {
      done: accepted && lastDay ? `Forecast updated: ${formatDayLong(lastDay.date)} is ${dayStateWords(lastDay)}.` : 'Reviewed.',
      todo: 'Compare the forecast before and after the reply, then decide.',
    },
  };

  const titles: Record<StepNumber, string> = { 1: 'Ask the supplier', 2: 'Approve and send', 3: 'Supplier reply', 4: 'Update the forecast' };

  const body = (n: StepNumber, current: boolean): ReactNode => {
    const common = { ...props, current, onAskAgain: askAgainFocus };
    switch (n) {
      case 1:
        return <AskStep {...common} />;
      case 2:
        return <SendStep {...common} />;
      case 3:
        return <ReplyStep {...common} />;
      default:
        return <ForecastStep {...common} />;
    }
  };

  return (
    <div className="stepper">
      {showDone && (
        <div className="step-result" role="group" aria-labelledby="step-result-title">
          <h3 id="step-result-title" tabIndex={-1} data-step-focus="">
            {accepted && lastDay ? `Forecast updated: ${formatDayLong(lastDay.date)} is ${dayStateWords(lastDay)}.` : 'All four steps are done.'}
          </h3>
          <p className="muted">The steps below keep the full record. Ask again if the supplier changes the plan.</p>
          <button type="button" className="btn" onClick={askAgainFocus}>
            Chase again
          </button>
        </div>
      )}
      <ol className="steps">
        {([1, 2, 3, 4] as StepNumber[]).map((n) => {
          const isCurrent = !showDone && n === active;
          const isDone = showDone || n < active;
          return (
            <StepItem key={n} n={n} title={titles[n]} current={isCurrent} done={isDone} summary={isDone ? summaries[n].done : summaries[n].todo}>
              {(open) => (open ? body(n, isCurrent) : null)}
            </StepItem>
          );
        })}
      </ol>
    </div>
  );
}

function StepItem({ n, title, current, done, summary, children }: { n: StepNumber; title: string; current: boolean; done: boolean; summary: string; children: (open: boolean) => ReactNode }) {
  const [userOpen, setUserOpen] = useState<boolean | null>(null);
  // When the case moves on, the step shows its own default again.
  useEffect(() => {
    setUserOpen(null);
  }, [current, done]);
  const open = userOpen ?? current;
  const canToggle = done && !current;
  const id = `step-${n}`;
  return (
    <li className={`step ${current ? 'is-current' : done ? 'is-done' : 'is-todo'}`} aria-current={current ? 'step' : undefined}>
      <div className="step-head">
        <span className="step-num" aria-hidden="true">{n}</span>
        <div className="step-text">
          <h3 id={`${id}-title`}>
            {title}
            {done && <span className="sr-only"> (done)</span>}
          </h3>
          <p className={current ? 'step-sum current' : 'step-sum muted'}>{summary}</p>
        </div>
        {canToggle && (
          <button type="button" className="btn small-btn" aria-expanded={open} aria-controls={`${id}-body`} onClick={() => setUserOpen(!open)}>
            {open ? 'Hide' : 'Show'}
          </button>
        )}
      </div>
      <div id={`${id}-body`} className="step-body" hidden={!open}>
        {children(open)}
      </div>
    </li>
  );
}
