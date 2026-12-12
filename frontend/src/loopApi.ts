// Supplier loop client (backend/supplier_loop.py, plan section 13). Shapes follow contracts/core.
import { ApiError } from './api';

export interface Locator {
  kind: 'page_box' | 'table_row' | 'message_span';
  page?: number;
  bbox?: number[];
  row?: number;
  column?: string | null;
  sheet?: string | null;
  messageId?: string;
  charStart?: number;
  charEnd?: number;
}

export interface Evidence {
  id: string;
  sourceType: string;
  file: string;
  locator: Locator;
  excerpt: string;
  observedAt: string | null;
  origin: string;
}

export interface Claim {
  id: string;
  field: string;
  value: string | number | null;
  milestone: string | null;
  quote: string | null;
  evidenceIds: string[];
  verification: 'verified' | 'unverified' | 'superseded' | 'disputed';
  meaning: string | null;
  extractedBy: { method: string; model: string | null; costUsd: number | null };
}

export interface LoopOption {
  key: string;
  title: string;
  action: 'email_supplier' | 'accept_supplier_date' | 'keep_sap' | 'escalate_internal';
  change: string;
  costRisk: string;
  evidenceIds: string[];
  recommended: boolean;
  email: { subject: string; body: string } | null;
}

export interface StateField {
  value: string | number;
  source: 'erp' | 'update';
  updateId: string | null;
  evidenceIds: string[];
  erpValue: string | number;
}

export interface LoopDraft {
  id: string;
  option_key: string;
  recipient: string;
  subject: string;
  body: string;
  revision: number;
  state: 'draft' | 'sent' | 'rejected';
}

export interface LoopSend {
  id: string;
  recipient: string;
  subject: string;
  status: 'sending' | 'sent' | 'simulated' | 'failed' | 'delivery_unknown';
  approved_by: string;
  approved_at: string;
  message_id: string | null;
  thread_id: string | null;
  failure_reason: string | null;
}

export interface LoopReply {
  message_id: string;
  sender: string;
  received_at: string;
  subject: string | null;
  body: string;
  origin: string;
  summary: string | null;
  cost_usd: number | null;
  evidence: Evidence[];
  claims: Claim[];
}

export interface LoopUpdate {
  id: string;
  fn: string;
  args: Record<string, string | number | null>;
  before: Record<string, string | number>;
  after: Record<string, string | number>;
  warnings: string[];
  evidence_ids: string[];
  claim_ids: string[];
  source: string;
  state: 'proposed' | 'accepted' | 'rejected' | 'superseded';
  decided_by: string | null;
  decided_at: string | null;
  reason: string | null;
  created_at: string;
}

export interface LoopCase {
  id: string;
  kind: 'po_date' | 'shipment_eta';
  title: string;
  subject: { type: string; id: string };
  supplier: { id: string; name: string; contactName: string; contactEmail: string; language: string };
  facts: Record<string, unknown>;
  state: Record<string, StateField>;
  evidence: Evidence[];
  claims: Claim[];
  conflict: { id: string; status: string; reason: string | null; claimIds: string[] } | null;
  options: { id: string; reason: string; origin: string; costUsd: number | null; chosen_key: string | null; chosen_by: string | null; options: LoopOption[] } | null;
  drafts: LoopDraft[];
  sends: LoopSend[];
  replies: LoopReply[];
  updates: LoopUpdate[];
  reminder: { dueAt: string; isDue: boolean; send: { id: string } } | null;
  mailState: MailStateInfo | null;
  events: { id: number; type: string; actor: string; at: string; detail: Record<string, unknown> }[];
}

export interface MailStateInfo {
  caseId: string;
  state: 'draft' | 'waiting' | 'reminder_due' | 'replied';
  lastSentAt: string | null;
  lastSentMessageId: string | null;
  lastReplyAt: string | null;
  lastReplyMessageId: string | null;
  reminderDueAt: string | null;
  pendingUpdateId: string | null;
}

export interface LoopCaseSummary {
  id: string;
  kind: string;
  title: string;
  supplier: string;
  pendingUpdates: number;
  reminderReady: boolean;
  updated: boolean;
}

async function call<T>(method: 'GET' | 'POST' | 'PATCH', path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(`/api/loop${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store' });
  } catch {
    throw new ApiError(0, 'network_error', 'The local API did not respond.');
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.code ?? `http_${res.status}`, data?.message ?? res.statusText);
  return data as T;
}

const c = (id: string) => `/cases/${encodeURIComponent(id)}`;

/** GET /api/loop/mail: every supplier-loop email and reply, newest first (Emails and Replies pages). */
export interface LoopMailSend {
  id: string;
  caseId: string;
  title: string;
  supplier: string | null;
  recipient: string;
  subject: string;
  status: 'sent' | 'simulated' | 'delivery_unknown';
  approvedBy: string;
  sentAt: string;
}

export interface LoopMailReply {
  id: string;
  caseId: string;
  title: string;
  supplier: string | null;
  sender: string;
  subject: string | null;
  receivedAt: string;
  summary: string | null;
  body: string;
  origin: string;
  pendingUpdateId: string | null;
}

export const loopApi = {
  mail: () => call<{ sends: LoopMailSend[]; replies: LoopMailReply[] }>('GET', '/mail'),
  list: () => call<{ cases: LoopCaseSummary[]; mode: string }>('GET', '/cases'),
  get: (id: string) => call<LoopCase>('GET', c(id)),
  options: (id: string) => call<LoopCase>('POST', `${c(id)}/options`),
  choose: (id: string, optionsId: string, key: string) => call<LoopCase>('POST', `${c(id)}/choose`, { optionsId, key }),
  editDraft: (draftId: string, expectedRevision: number, subject: string, body: string) =>
    call<LoopCase>('PATCH', `/drafts/${draftId}`, { expectedRevision, subject, body }),
  approveSend: (draftId: string, expectedRevision: number) =>
    call<LoopCase>('POST', `/drafts/${draftId}/approve-send`, { expectedRevision }),
  rejectDraft: (draftId: string, expectedRevision: number) =>
    call<LoopCase>('POST', `/drafts/${draftId}/reject`, { expectedRevision }),
  sync: (id: string) => call<LoopCase>('POST', `${c(id)}/replies/sync`),
  paste: (id: string, sender: string, body: string) => call<LoopCase>('POST', `${c(id)}/replies`, { sender, body }),
  mailState: () => call<{ poLines: Record<string, MailStateInfo>; shipments: Record<string, MailStateInfo> }>('GET', '/mail-state'),
  tick: () => call<{ read: string[]; reminders: string[] }>('POST', '/tick'),
  decide: (updateId: string, decision: 'accept' | 'reject', reason: string) =>
    call<LoopCase>('POST', `/updates/${updateId}/decide`, { decision, reason }),
};
