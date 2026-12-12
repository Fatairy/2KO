// Mirror of contracts/core/schema.json for the frontend. Keep the two in sync.
export type SubjectType = "po_line" | "shipment" | "batch" | "supplier" | "material" | "contract" | "delivery_note" | "goods_receipt";
export interface Subject { type: SubjectType; id: string }

export type Locator =
  | { kind: "page_box"; page: number; bbox: [number, number, number, number]; method: "pdf-text-layer" | "apple-vision-ocr" | "tesseract" | "manual"; ocrConf?: number | null }
  | { kind: "table_row"; sheet?: string | null; row: number; column?: string | null }
  | { kind: "message_span"; messageId: string; charStart: number; charEnd: number };

export interface Evidence {
  id: string; // "ev:..."
  sourceType: "pdf_text" | "scan_image" | "pdf_image" | "csv" | "xlsx" | "email";
  file: string; // relative to ACME_DATA_DIR, or "gmail:<id>"
  fileHash: string; // "sha256:<hex>"
  locator: Locator;
  excerpt: string;
  observedAt: string | null;
  capturedAt: string;
  origin: "source" | "gmail_metadata" | "user_attested" | "replay_fixture";
}

export type Milestone = "requested" | "promised" | "confirmed" | "dispatch" | "port_eta" | "dock_eta" | "received" | null;

export interface Claim {
  id: string; // "clm:..."
  subject: Subject;
  field: string;
  value: string | number | boolean | null;
  valueType: "number" | "date" | "datetime" | "string" | "boolean";
  unit: string | null;
  milestone: Milestone;
  quote: string | null;
  evidenceIds: string[];
  extractedBy: { method: "deterministic" | "llm" | "ocr" | "human"; model?: string | null; promptVersion?: string | null; costUsd?: number | null };
  verification: "verified" | "unverified" | "superseded" | "disputed";
  meaning: string | null;
}

export interface Conflict {
  id: string; // "cnf:..."
  kind: "status" | "date" | "quantity" | "price" | "revision" | "other";
  subject: Subject;
  field: string;
  claimIds: string[];
  status: "open" | "decided" | "reopened";
  selectedClaimId: string | null;
  reason: string | null;
  evidenceIds: string[];
}

export interface Decision {
  id: string; // "dec:..."
  targetType: "conflict" | "proposal" | "rule_finding" | "draft";
  targetId: string;
  decision: "select_claim" | "accept" | "edit" | "reject";
  selectedClaimId: string | null;
  actor: string;
  reason: string;
  at: string;
  evidenceIds: string[];
}

export interface CoreBundle { evidence?: Evidence[]; claims?: Claim[]; conflicts?: Conflict[]; decisions?: Decision[] }
