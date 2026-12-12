// Typed client for the 2KO FastAPI backend. Paths are relative to the origin (/api/...),
// so the same build works behind the Vite dev proxy and when FastAPI serves frontend/dist.

export type Mode = 'fixture' | 'live' | 'replay';
export type Risk = 'shortage' | 'conditional' | 'unavailable' | 'clear';
export type ReviewState = 'proposal_pending' | 'conflict_open' | 'none';
export type RefreshSource = 'local' | 'portal';
export type RefreshResult = 'updated' | 'unchanged' | 'failed';

export interface RefreshState {
  source: RefreshSource;
  result: RefreshResult;
  attemptedAt: string;
  lastSuccessfulAt: string | null;
  errorCode: string | null;
}

export interface CaseSummary {
  id: string;
  materialId: string;
  materialName: string | null;
  plant: string;
  revision: number;
  risk: Risk;
  riskScenario: string | null;
  unavailableReason: string | null;
  firstShortDay: string | null;
  deficitUnits: number | null;
  affectedLines: string[];
  nextDockEta: string | null;
  reviewState: ReviewState;
}

export interface CaseList {
  snapshotId: number | null;
  asOf: string | null;
  mode: Mode;
  lastRefresh: RefreshState | null;
  cases: CaseSummary[];
}

export interface ForecastDay {
  date: string;
  opening: number;
  inbound: number;
  demand: number;
  closing: number;
  unmet: number;
  phase: 'prior_projection' | 'active';
  demandEvidenceIds?: string[];
  countedInstallmentIds: string[];
  receiptEvidenceIds?: string[];
}

export interface CreditedInstallment {
  id: string;
  allocationId: string;
  poLineId?: string;
  shipmentId?: string | null;
  dockEta: string;
  creditedDate: string | null;
  quantity: number;
  status: 'credited' | 'scheduled' | 'excluded' | 'superseded' | string;
  reason: string;
  evidenceIds: string[];
}

export interface Forecast {
  revision?: number;
  label: string;
  asOf: string;
  firstShortDay: string | null;
  deficitUnits: number;
  stockBasis: string;
  stockEvidenceIds?: string[];
  creditedInstallments: CreditedInstallment[];
  days: ForecastDay[];
  demandEvidenceIds?: string[];
}

export interface Evidence {
  id: string;
  sourceType: string;
  locator: string;
  excerpt: string;
  observedAt: string | null;
  origin: string;
}

export interface Milestone {
  id: string;
  scope: 'po_line' | 'allocation' | 'shipment';
  poLineId: string | null;
  shipmentId: string | null;
  type: string;
  status: string;
  date: string | null;
  time: string | null;
  quantity: number | null;
  evidenceIds: string[];
  source: string;
  observedAt: string | null;
}

export interface AllocationInstallment {
  id: string;
  dockEta: string;
  creditedDate: string | null;
  quantity: number;
  status: string;
  reason: string;
  evidenceIds: string[];
}

export interface AllocationSummary {
  id: string;
  poLineId: string;
  shipmentId: string | null;
  quantity: number;
  unconfirmedUnits: number;
  status: 'credited' | 'unconfirmed' | 'excluded' | 'disputed' | string;
  reason: string;
  evidenceIds: string[];
  installments: AllocationInstallment[];
  supplierId?: string;
  promised?: string | null;
}

export interface Conflict {
  id: string;
  shipmentId: string | null;
  claimIds: string[];
  claims: Milestone[];
  kind: string;
  status: 'open' | 'selected' | string;
  selectedClaimId: string | null;
  reason: string;
  evidenceIds: string[];
}

export interface AuditEvent {
  id: string;
  type: string;
  actor: string;
  at: string;
  reason: string;
  targetId: string;
  beforeProjectionRevision: number | null;
  afterProjectionRevision: number | null;
  evidenceIds: string[];
}

export type DraftState = 'draft' | 'frozen' | 'rejected';

export interface Draft {
  id: string;
  caseId: string;
  allocationId: string;
  poLineId: string;
  recipient: string;
  subject: string;
  body: string;
  chaseReference: string;
  revision: number;
  state: DraftState;
  origin: string;
  evidenceIds: string[];
  rejectReason: string | null;
}

export type SendStatus = 'sending' | 'sent' | 'failed' | 'delivery_unknown' | 'simulated';

export interface RecordedSend {
  id: string;
  caseId: string;
  allocationId: string;
  poLineId: string;
  draftId: string;
  draftRevision: number;
  senderMailbox: string | null;
  recipient: string;
  subject: string;
  body: string;
  chaseReference: string;
  approvedAt: string;
  sentAt: string | null;
  actor: string;
  status: SendStatus;
  providerMessageId: string | null;
  threadId: string | null;
  failureReason: string | null;
}

export interface ProposalAllocation {
  date: string;
  time: string | null;
  quantity: number;
}

export interface PreviewForecast {
  working: Forecast | null;
  comparison: Forecast | null;
}

export type ProposalSource = 'gmail_metadata' | 'user_attested' | 'replay_fixture';
export type ProposalState = 'ready' | 'needs_review' | 'accepted' | 'rejected';

export interface Proposal {
  id: string;
  baseRevision: number;
  sendId: string | null;
  allocationId: string | null;
  poLineId: string | null;
  shipmentId: string | null;
  milestone: string | null;
  commitment: string | null;
  source: ProposalSource;
  sender: string;
  receivedAt: string;
  state: ProposalState;
  allocations: ProposalAllocation[] | null;
  quote: string | null;
  body?: string | null;
  evidenceIds: string[];
  previewId: string | null;
  preview: { previewId: string; forecast: PreviewForecast } | null;
  manualCorrection: unknown | null;
  reason: string | null;
}

export interface CaseDetail extends CaseSummary {
  retired?: boolean;
  projectionRevision: number;
  asOf: string | null;
  stockCutoff: string | null;
  working: Forecast | null;
  priorWorking: Forecast | null;
  comparison: Forecast | null;
  milestones: Milestone[];
  allocations: AllocationSummary[];
  conflicts: Conflict[];
  evidence: Evidence[];
  events: AuditEvent[];
  drafts: Draft[];
  recordedSends: RecordedSend[];
  proposals: Proposal[];
  lastRefresh: RefreshState | null;
  snapshotId: number | null;
  snapshotAsOf: string | null;
}

export interface RefreshResponse {
  snapshotId: number | null;
  changedCaseIds: string[];
  lastRefresh: RefreshState | null;
}

export interface ApproveResponse {
  draft: Draft;
  send: RecordedSend;
}

export interface PreviewResponse {
  previewId: string;
  forecast: PreviewForecast;
}

export interface ReviewResponse {
  event: AuditEvent | null;
  case: CaseDetail;
}

export interface SpendSummary {
  attempts: number;
  settledUsd: number;
  reservedUsd: number;
  ceilingUsd: number;
}

export type ReplayScenario = 'split' | 'slip' | 'pending';

export interface PasteReplyBody {
  sendId: string | null;
  sender: string;
  receivedAt: string;
  body: string;
  pastedMessageReference: string | null;
}

export interface ManualCorrection {
  allocationId: string;
  sendId: string;
  sender: string;
  senderAttested: boolean;
  sourceEvidenceId: string | null;
  sourceQuote: string;
  milestone: 'dock_eta';
  commitment: 'confirmed';
  associationReason: string;
}

export interface PreviewRequest {
  expectedRevision: number;
  proposalId: string;
  allocations: ProposalAllocation[];
  evidenceIds: string[];
  manualCorrection: ManualCorrection | null;
}

export type ReviewRequest =
  | { expectedRevision: number; reason: string; targetType: 'proposal'; decision: 'accept'; targetId: string; previewId: string; allocations: ProposalAllocation[] }
  | { expectedRevision: number; reason: string; targetType: 'proposal'; decision: 'reject'; targetId: string }
  | { expectedRevision: number; reason: string; targetType: 'conflict'; decision: 'select_status'; targetId: string; selectedClaimId: string };

export interface SupplierContact {
  id: string;
  name: string;
  company: string;
  role: string;
  category: string;
  location: string;
  email: string;
}

export interface ContactMessage {
  id: string;
  threadId: string | null;
  direction: 'sent' | 'received';
  subject: string;
  body: string;
  at: string | null;
}

export interface ContactSendRequest {
  requestId: string;
  subject: string;
  body: string;
  replyToMessageId: string | null;
}

interface ContactSendResult {
  status: 'sent' | 'failed' | 'delivery_unknown' | 'sending';
  messageId: string | null;
  threadId: string | null;
  detail: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}


const enc = (value: string) => encodeURIComponent(value);

async function request<T>(method: 'GET' | 'POST' | 'PATCH', path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
    });
  } catch {
    throw new ApiError(0, 'network_error', 'The local API did not respond. Check that the backend is running on 127.0.0.1:8000.');
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const err = (data && typeof data === 'object' ? data : {}) as { code?: unknown; message?: unknown };
    const code = typeof err.code === 'string' ? err.code : `http_${response.status}`;
    const message = typeof err.message === 'string' ? err.message : response.statusText || 'The request failed.';
    throw new ApiError(response.status, code, message);
  }
  return data as T;
}

export const api = {
  listCases: () => request<CaseList>('GET', '/cases'),
  getCase: (caseId: string) => request<CaseDetail>('GET', `/cases/${enc(caseId)}`),
  spend: () => request<SpendSummary>('GET', '/spend'),
  contacts: () => request<{ contacts: SupplierContact[]; mailEnabled: boolean }>('GET', '/contacts'),
  mailStatus: () => request<MailStatus>('GET', '/mail/status'),
  contactMessages: (id: string) =>
    request<{ messages: ContactMessage[]; warning: string | null }>('GET', `/contacts/${enc(id)}/messages`),
  sendContactMessage: (id: string, message: ContactSendRequest) =>
    request<ContactSendResult>('POST', `/contacts/${enc(id)}/send`, message),

  refresh: (source: RefreshSource) =>
    request<RefreshResponse>('POST', '/data/refresh', { source }),

  createDraft: (caseId: string, allocationId: string) =>
    request<Draft>('POST', `/cases/${enc(caseId)}/drafts`, { allocationId }),

  saveDraft: (draftId: string, expectedRevision: number, subject: string, body: string) =>
    request<Draft>('PATCH', `/drafts/${enc(draftId)}`, { expectedRevision, subject, body }),

  rejectDraft: (draftId: string, expectedRevision: number, reason: string) =>
    request<Draft>('POST', `/drafts/${enc(draftId)}/reject`, { expectedRevision, reason }),

  approveDraft: (draftId: string, expectedRevision: number) =>
    request<ApproveResponse>('POST', `/drafts/${enc(draftId)}/approve-send`, { expectedRevision }),

  reconcileSend: (sendId: string) =>
    request<RecordedSend>('POST', `/sends/${enc(sendId)}/reconcile`),

  syncReplies: (caseId: string, sendId: string) =>
    request<{ proposals: Proposal[] }>('POST', `/cases/${enc(caseId)}/replies/sync`, { sendId }),

  pasteReply: (caseId: string, body: PasteReplyBody) =>
    request<Proposal>('POST', `/cases/${enc(caseId)}/replies`, body),

  replayReply: (caseId: string, sendId: string, scenario: ReplayScenario) =>
    request<Proposal>('POST', `/cases/${enc(caseId)}/replay-reply`, { sendId, scenario }),

  previewReview: (caseId: string, body: PreviewRequest) =>
    request<PreviewResponse>('POST', `/cases/${enc(caseId)}/reviews/preview`, body),

  submitReview: (caseId: string, body: ReviewRequest) =>
    request<ReviewResponse>('POST', `/cases/${enc(caseId)}/reviews`, body),

  claimConflicts: (status?: string) =>
    request<{ conflicts: ClaimConflict[] }>('GET', `/conflicts${status ? `?status=${enc(status)}` : ''}`),
  claimConflict: (id: string) => request<ClaimConflictDetail>('GET', `/conflicts/${enc(id)}`),
  decideClaimConflict: (id: string, body: { selectedClaimId: string; reason: string; expectedStatus?: string }) =>
    request<ClaimConflictDetail>('POST', `/conflicts/${enc(id)}/decision`, body),
};

// ---------------------------------------------------------------- pumps and supply (checkpoint D, read-only)

export type DayState = 'certain' | 'unconfirmed' | 'short';

export interface PumpSummary {
  productId: string;
  name: string;
  shortName: string;
  planWeek: number;
  perDay: number;
  finishedStock: number;
  canBuild: number;
  limitingPart: string;
  certainUnits: number;
  planUnits: number;
  certainThrough: string | null;
  firstOpenDay: string | null;
  firstOpenState: DayState | null;
  firstOpenPart: string | null;
  dependsOn: string[];
}

export interface PumpDay {
  day: string;
  plan: number;
  buildable: number;
  state: DayState;
  limitingPart: string | null;
  dependsOn: string[];
}

export interface PartNote {
  kind: 'failed_lot' | 'ecn' | 'left_out' | string;
  text: string;
  materialId?: string;
  evidenceIds: string[];
}

export interface DeliveryStep {
  key: 'dispatch' | 'port' | 'dock' | string;
  label: string;
  date: string | null;
  estimate?: string | null;
  state: 'done' | 'firm' | 'estimate' | 'missing';
  source: string | null;
  evidenceIds: string[];
}

export interface Delivery {
  steps?: DeliveryStep[];
  shipmentId: string;
  mode: string;
  status?: string;
  qty: number;
  arrives: string;
  day: string | null;
  certain: boolean;
  how: string;
  poLines: string[];
  evidenceIds: string[];
}

export interface PartDay {
  day: string;
  demand: number;
  certain: number;
  covered: number;
  short: number;
  state: DayState;
}

export interface PumpPart {
  materialId: string;
  name: string;
  qtyPer: number;
  usableStock: number;
  bookStock: number;
  safetyStock: number | null;
  demandPerDay: number;
  sharedWith: string[];
  deliveries: Delivery[];
  daysOfCover: number | null;
  certainThrough: string | null;
  days: PartDay[];
  notes: PartNote[];
  stockEvidenceIds: string[];
}

export interface AllocationOption {
  id: string;
  label: string;
  order: string[];
  certainUnits: Record<string, number>;
  effect: string;
  recommended: boolean;
}

export interface AllocationDecision {
  id: string;
  kind: 'allocation';
  materialId: string;
  materialName: string;
  day: string;
  decideBy: string;
  pumps: string[];
  need: Record<string, number>;
  certainAvailable: number;
  shortBy: number;
  dependsOn: string[];
  headline: string;
  reason: string;
  options: AllocationOption[];
  chosen: string | null;
  evidenceIds: string[];
}

export interface PumpDetail extends PumpSummary {
  asOf: string;
  finishedSafetyStock: number | null;
  notes: PartNote[];
  evidenceIds: string[];
  days: PumpDay[];
  parts: PumpPart[];
  decisions: AllocationDecision[];
  evidence: Evidence[];
}

export interface PartSupply {
  materialId: string;
  name: string;
  usableStock: number;
  bookStock: number;
  demandPerDay: number;
  usedBy: string[];
  days: PartDay[];
  deliveries: Delivery[];
  notes: PartNote[];
  stockEvidenceIds: string[];
  decisions: AllocationDecision[];
  evidence: Evidence[];
}

/** Supplier loop mail state (GET /api/loop/mail-state, branch cp-e-loop-mcp). Absent until that branch merges. */
export interface MailInfo {
  caseId: string;
  state: 'draft' | 'waiting' | 'reminder_due' | 'replied' | string;
  lastSentAt: string | null;
  lastReplyAt: string | null;
  lastReplyMessageId: string | null;
  reminderDueAt: string | null;
  pendingUpdateId: string | null;
}

export interface MailState {
  poLines: Record<string, MailInfo>;
  shipments: Record<string, MailInfo>;
}

export const pumpsApi = {
  mailState: () => request<MailState>('GET', '/loop/mail-state'),
  list: () => request<PumpSummary[]>('GET', '/pumps'),
  get: (productId: string, allocate?: string) =>
    request<PumpDetail>('GET', `/pumps/${enc(productId)}${allocate ? `?allocate=${enc(allocate)}` : ''}`),
  supply: () => request<PartSupply[]>('GET', '/supply'),
  supplyOf: (materialId: string) => request<PartSupply>('GET', `/supply/${enc(materialId)}`),
};

/* ---------------------------------------------------------------- conflicts over claims (backend/conflicts.py) */

export interface ConflictSide {
  claimId: string;
  role: 'order' | 'supplier' | 'other';
  label: string;
  value: string | number | boolean | null;
  unit: string | null;
  milestone: string | null;
  verification: 'verified' | 'unverified' | 'superseded' | 'disputed';
  meaning: string | null;
  evidenceIds: string[];
  column: string | null;
  method: string;
  sourceType: string | null;
  excerpt: string | null;
  file: string | null;
}

export interface ClaimDecision {
  id: string;
  targetType: 'conflict';
  targetId: string;
  decision: string;
  selectedClaimId: string | null;
  actor: string;
  reason: string;
  at: string;
  evidenceIds: string[];
}

export interface ClaimConflict {
  id: string;
  kind: 'status' | 'date' | 'quantity' | 'price' | 'revision' | 'other';
  rule: 'oc_vs_sap' | 'tracker_vs_erp' | 'scan_vs_gr';
  subject: { type: string; id: string };
  field: string;
  claimIds: string[];
  status: 'open' | 'decided' | 'reopened';
  selectedClaimId: string | null;
  reason: string;
  evidenceIds: string[];
  delta: string | null;
  facts: Record<string, unknown>;
  active: boolean;
  sides: ConflictSide[];
  context: ConflictSide[];
  firstSeenAt: string;
  updatedAt: string;
  decisions: ClaimDecision[];
  mail: { sent: number; received: number; lastSentAt: string | null; lastReceivedAt: string | null };
}

/** contracts/core Evidence, as /api/evidence and /api/conflicts/{id} return it. */
export interface CoreEvidence {
  id: string;
  sourceType: string;
  file: string;
  fileHash: string;
  locator: { kind: string; [key: string]: unknown };
  excerpt: string;
  observedAt: string | null;
  capturedAt: string;
  origin: string;
}

export interface ClaimConflictDetail extends ClaimConflict {
  evidence: CoreEvidence[];
}

/** GET /api/mail/status: when the backend last checked the team mailbox (live mode, every minute). */
export interface MailStatus {
  enabled: boolean;
  mode: string;
  intervalSeconds: number;
  lastCheckedAt: string | null;
  ok: boolean | null;
  error: string | null;
  lastNewAt: string | null;
  running: boolean;
}
