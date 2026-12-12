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
import { ApiError } from './api';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const WEEKDAYS_LONG = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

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
      return 'Short';
    case 'conditional':
      return 'At risk';
    case 'unavailable':
      return 'Data missing';
    case 'clear':
      return 'Covered';
    default:
      return risk;
  }
}

export function reviewLabel(state: ReviewState): string {
  switch (state) {
    case 'proposal_pending':
      return 'Supplier reply to review';
    case 'conflict_open':
      return 'Sources disagree';
    case 'none':
      return 'Nothing to review';
    default:
      return state;
  }
}

export function allocationStatusLabel(status: AllocationSummary['status'] | string): string {
  switch (status) {
    case 'credited':
      return 'Booked and counted';
    case 'unconfirmed':
      return 'Not confirmed';
    case 'excluded':
      return 'Not counted';
    case 'disputed':
      return 'Sources disagree';
    default:
      return status;
  }
}

export function draftStateLabel(state: DraftState): string {
  switch (state) {
    case 'draft':
      return 'Waiting for approval';
    case 'frozen':
      return 'Approved';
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
      return 'Ready to preview';
    case 'needs_review':
      return 'Needs a manual correction';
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
      return 'Pasted reply, sender attested';
    case 'replay_fixture':
      return 'Simulated demo reply';
    default:
      return source;
  }
}

export function milestoneTypeLabel(type: string): string {
  switch (type) {
    case 'dock_eta':
      return 'Plant dock arrival';
    case 'port_eta':
      return 'Port arrival';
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
      return 'ERP shipment export';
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
      return 'Demo';
    case 'live':
      return 'Live';
    case 'fixture':
      return 'Fixture';
    default:
      return mode;
  }
}

/** Short tag used on simulated elements. Always rendered as visible text, never colour alone. */
export const REPLAY_SEND_TAG = 'Demo mode: simulated send';
export const REPLAY_REPLY_TAG = 'Demo mode: simulated reply';

export function errorText(err: unknown): string {
  if (err instanceof Error) return err.message;
  return 'Something went wrong. Reload the page and try again.';
}

/** Plain words for a failed call. The server code stays visible in small print for support. */
export function describeError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409) {
      return `${err.message}. The case changed while you were working, so the page now shows the latest version. Check it, then try again.`;
    }
    if (err.status === 0) return err.message;
    return `${err.message}. Nothing was changed. (${err.code}, HTTP ${err.status})`;
  }
  return errorText(err);
}

/** Part name from master data in sentence case. The first word is kept; later words that are a capital plus lowercase letters only are lowercased. Tokens with digits, several capitals or a lowercase start are left alone. */
export function partName(part: { materialId: string; materialName?: string | null } | string, name?: string | null): string {
  const id = typeof part === 'string' ? part : part.materialId;
  const raw = typeof part === 'string' ? name : part.materialName;
  if (!raw || raw.trim() === '') return id;
  return raw
    .trim()
    .split(/\s+/)
    .map((token, i) => {
      if (i === 0) return token;
      const m = /^([^A-Za-z0-9]*)([A-Z][a-z]+)([^A-Za-z0-9]*)$/.exec(token);
      return m ? `${m[1]}${m[2].toLowerCase()}${m[3]}` : token;
    })
    .join(' ');
}

export function plantName(plant: string): string {
  return plant === 'PLT-HAM' ? 'Hamburg plant' : plant;
}

/** "PO 4500318981 line 1" from "4500318981/1". */
export function poLabel(poLineId: string | null | undefined): string {
  if (!poLineId) return 'No PO line';
  const [po, line] = poLineId.split('/');
  return line ? `PO ${po} line ${line}` : `PO ${po}`;
}

/** "2026-12-18" -> "Fri 18 Dec". */
export function formatDayShort(iso: string | null | undefined): string {
  if (!iso) return '-';
  const full = formatDay(iso);
  return full.replace(/ \d{4}$/, '');
}

/** "2026-12-18" -> "Friday 18 Dec". */
export function formatDayLong(iso: string | null | undefined): string {
  if (!iso) return '-';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const date = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  return `${WEEKDAYS_LONG[date.getUTCDay()]} ${Number(m[3])} ${MONTHS[Number(m[2]) - 1]}`;
}

/** Stamp without the year: "Fri 11 Dec, 23:59". */
export function formatStampShort(iso: string | null | undefined): string {
  if (!iso) return '-';
  return formatStamp(iso).replace(/ \d{4}(?=,)/, '').replace(/ \(UTC[^)]*\)$/, '');
}

export function formatTimeOnly(iso: string | null | undefined): string {
  if (!iso) return '-';
  const m = STAMP.exec(iso);
  return m ? m[2] : iso;
}

/** ISO week number from the case id suffix "2026-W51". */
export function weekOfCaseId(caseId: string): string | null {
  const m = /-W(\d{1,2})$/.exec(caseId);
  return m ? m[1].replace(/^0/, '') : null;
}

export function claimStatusLabel(status: string): string {
  switch (status) {
    case 'in_transit':
      return 'In transit';
    case 'arrived_port':
      return 'Arrived at port';
    case 'booked':
      return 'Booked';
    default:
      return status.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
  }
}

/** What the part is counted in. Only the carton part has a plain word; the rest say "units". */
export function unitWord(materialId: string): string {
  return materialId === 'CMP-ECP-009' ? 'cartons' : 'units';
}

/** "short 5,600" or "14,400 left" for one day of a forecast. */
export function dayStateWords(day: { closing: number; unmet: number } | undefined): string {
  if (!day) return 'not shown';
  return day.unmet > 0 ? `short ${formatNumber(day.unmet)}` : `${formatNumber(day.closing)} left`;
}
