// Display helpers. Dates are shown from the text the server wrote (plant-local wall-clock time),
// so the browser time zone never shifts a dock date or cutoff.

import type {
  AllocationSummary,
  DraftState,
  ProposalSource,
  ProposalState,
  ReviewState,
  Risk,
  RecordedSend,
  Mode,
} from './api';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/** "2026-12-18" -> "Fri 18 Dec 2026". The weekday is computed in UTC so no local zone can shift it. */
export function formatDay(iso: string | null | undefined): string {
  if (!iso) return '-';
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!match) return iso;
  const [, y, m, d] = match;
  const date = new Date(Date.UTC(Number(y), Number(m) - 1, Number(d)));
  return `${WEEKDAYS[date.getUTCDay()]} ${Number(d)} ${MONTHS[Number(m) - 1]} ${y}`;
}

const STAMP = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$/;

/** Timestamps and dock ETAs: "2026-12-18T05:30" -> "Fri 18 Dec 2026, 05:30". Offsets are kept as text. */
export function formatStamp(iso: string | null | undefined): string {
  if (!iso) return '-';
  const match = STAMP.exec(iso);
  if (!match) return iso;
  const [, day, time, offset] = match;
  const zone = offset === undefined ? '' : offset === 'Z' ? ' (UTC)' : ` (UTC${offset.length === 5 ? `${offset.slice(0, 3)}:${offset.slice(3)}` : offset})`;
  return `${formatDay(day)}, ${time}${zone}`;
}

/** Dock arrival or credited date: date-only values stay date-only. */
export function formatEta(value: string | null | undefined): string {
  if (!value) return 'No dock date';
  return /T|\s\d{2}:/.test(value) ? formatStamp(value) : formatDay(value);
}

export function formatUnits(value: number | null | undefined): string {
  if (value === null || value === undefined) return '-';
  return `${value.toLocaleString('en-GB')} units`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return '-';
  return value.toLocaleString('en-GB');
}

export function riskLabel(risk: Risk): string {
  switch (risk) {
    case 'shortage':
      return 'Shortage';
    case 'conditional':
      return 'Conditional';
    case 'unavailable':
      return 'Unavailable';
    case 'clear':
      return 'Clear';
    default:
      return risk;
  }
}

export function reviewLabel(state: ReviewState): string {
  switch (state) {
    case 'proposal_pending':
      return 'Supplier reply to review';
    case 'conflict_open':
      return 'Status conflict open';
    case 'none':
      return 'No review open';
    default:
      return state;
  }
}

export function allocationStatusLabel(status: AllocationSummary['status'] | string): string {
  switch (status) {
    case 'credited':
      return 'Credited';
    case 'unconfirmed':
      return 'Unconfirmed';
    case 'excluded':
      return 'Excluded';
    case 'disputed':
      return 'Disputed';
    default:
      return status;
  }
}

export function draftStateLabel(state: DraftState): string {
  switch (state) {
    case 'draft':
      return 'Open draft, editable';
    case 'frozen':
      return 'Approved and frozen';
    case 'rejected':
      return 'Rejected';
    default:
      return state;
  }
}

export function sendStatusLabel(send: RecordedSend): string {
  if (isSimulatedSend(send)) return 'Simulated delivery';
  switch (send.status) {
    case 'sending':
      return 'Sending';
    case 'sent':
      return 'Sent';
    case 'failed':
      return 'Failed';
    case 'delivery_unknown':
      return 'Delivery unknown';
    default:
      return send.status;
  }
}

export function isSimulatedSend(send: RecordedSend): boolean {
  return send.status === 'simulated' || send.senderMailbox === null;
}

export function proposalStateLabel(state: ProposalState): string {
  switch (state) {
    case 'ready':
      return 'Ready for preview';
    case 'needs_review':
      return 'Needs review';
    case 'accepted':
      return 'Accepted';
    case 'rejected':
      return 'Rejected';
    default:
      return state;
  }
}

export function proposalSourceLabel(source: ProposalSource): string {
  switch (source) {
    case 'gmail_metadata':
      return 'Gmail reply';
    case 'user_attested':
      return 'Pasted reply (user-attested)';
    case 'replay_fixture':
      return 'Simulated reply (replay fixture)';
    default:
      return source;
  }
}

export function milestoneTypeLabel(type: string): string {
  switch (type) {
    case 'dock_eta':
      return 'Dock ETA';
    case 'port_eta':
      return 'Port ETA';
    case 'dispatch':
      return 'Dispatch';
    case 'promised':
      return 'Promised date';
    case 'shipment_status':
      return 'Shipment status';
    default:
      return type;
  }
}

export function claimSourceLabel(source: string): string {
  switch (source) {
    case 'tracker':
      return 'Logistics tracker';
    case 'shipment_export':
      return 'Shipment export (ERP)';
    case 'purchase_order':
      return 'Purchase order';
    default:
      return source;
  }
}

export function forecastPhaseLabel(phase: 'prior_projection' | 'active'): string {
  return phase === 'active' ? 'Active' : 'Before active window';
}

export function modeLabel(mode: Mode): string {
  switch (mode) {
    case 'replay':
      return 'Replay';
    case 'live':
      return 'Live';
    case 'fixture':
      return 'Fixture';
    default:
      return mode;
  }
}

/** Short tag used on simulated elements. Always rendered as visible text, never colour alone. */
export const REPLAY_SEND_TAG = 'REPLAY · simulated send';
export const REPLAY_REPLY_TAG = 'REPLAY · fixture reply';

export function errorText(err: unknown): string {
  if (err instanceof Error) return err.message;
  return 'Something went wrong.';
}
