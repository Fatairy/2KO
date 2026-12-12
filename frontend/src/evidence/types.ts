// Shapes of the evidence routes (design v1.6, "Backend contract"). They mirror contracts/core/types.ts.

export type PageBox = {
  kind: 'page_box';
  page: number;
  bbox: [number, number, number, number];
  method: string;
  ocrConf?: number | null;
};
export type TableRow = { kind: 'table_row'; sheet?: string | null; row: number; column?: string | null };
export type MessageSpan = { kind: 'message_span'; messageId: string; charStart: number; charEnd: number };
export type Locator = PageBox | TableRow | MessageSpan;

export type SourceType = 'pdf_text' | 'scan_image' | 'pdf_image' | 'csv' | 'xlsx' | 'email' | string;

export interface SourceEvidence {
  id: string;
  sourceType: SourceType;
  file: string;
  fileHash: string;
  /** null when the extractor could not find the quote in the file: the claim needs review. */
  locator: Locator | null;
  excerpt: string;
  observedAt: string | null;
  capturedAt?: string;
  origin: string;
  /** false when the quote was not found again in the file. */
  quoteFound?: boolean;
}

export interface SourceClaim {
  id: string;
  subject: { type: string; id: string };
  field: string;
  value: string | number | boolean | null;
  valueType?: string;
  unit: string | null;
  quote: string | null;
  extractedBy?: { method: string; model?: string | null };
  verification: 'verified' | 'unverified' | 'superseded' | 'disputed' | string;
  meaning: string | null;
}

export interface SourceDocument {
  id: string;
  path: string;
  kind: 'pdf' | 'image' | 'csv' | 'xlsx' | 'email' | string;
  sha256: string | null;
  pages: number | null;
}

export interface Sibling {
  evidence: SourceEvidence;
  claims?: SourceClaim[];
}

/** GET /api/evidence/{id}. claims and siblings are optional extras (see the hand-over note). */
export interface EvidenceRecord {
  evidence: SourceEvidence;
  document: SourceDocument | null;
  claims?: SourceClaim[];
  siblings?: Sibling[];
  /** Table claims: claim id → the header of the cell it was read from. */
  claimColumns?: Record<string, string>;
}

export interface SheetRows {
  sheet: string | null;
  sheets?: string[];
  /** The Excel row of the header (1 unless the sheet has a title above it). */
  headerRow?: number;
  header: string[];
  rows: { row: number; cells: string[] }[];
  total?: number;
}

export interface Message {
  id: string;
  from: string;
  to?: string;
  date: string;
  subject: string;
  body: string;
}
