import type { ComponentType } from 'react';
import { evidenceApi } from './api';
import { imageUrl, ImageView } from './adapters/image';
import { MessageView } from './adapters/message';
import { openPdf, PdfView } from './adapters/pdf';
import { SheetView } from './adapters/sheet';
import type { EvidenceRecord, Locator, SourceClaim, SourceEvidence } from './types';

export interface AdapterProps {
  record: EvidenceRecord;
  /** The claim the person opened the source for, when known (a row can hold many claims). */
  focus: SourceClaim | null;
  /** Shown in the larger view: the source itself grows (more rows, taller page), not only its frame. */
  large?: boolean;
}

export type HowIcon = 'text' | 'ocr' | 'row' | 'mail';

/** One way of showing a source. A new source kind is one adapter file and one line in TABLE below. */
export interface ViewerAdapter {
  id: 'pdf' | 'image' | 'sheet' | 'message';
  View: ComponentType<AdapterProps>;
  /** How the value was read, in a few words, with its icon. */
  how(e: SourceEvidence): { icon: HowIcon; text: string };
  /** Where in the file, for the one-line caption ("p. 1", "row 557"). */
  where(e: SourceEvidence): string;
  /** Fetches what the view needs ahead of a click (hover or focus on a source link). */
  preload(r: EvidenceRecord): void;
}

const METHOD: Record<string, string> = {
  'pdf-text-layer': 'Text layer',
  'apple-vision-ocr': 'OCR',
  tesseract: 'OCR',
  manual: 'Placed by a person',
};

const pageWhere = (e: SourceEvidence) => (e.locator?.kind === 'page_box' ? `p. ${e.locator.page}` : '');

export const pdfAdapter: ViewerAdapter = {
  id: 'pdf',
  View: PdfView,
  how: (e) => {
    const loc = e.locator?.kind === 'page_box' ? e.locator : null;
    const ocr = e.sourceType === 'pdf_image' || (loc && loc.method !== 'pdf-text-layer');
    return { icon: ocr ? 'ocr' : 'text', text: loc ? METHOD[loc.method] ?? loc.method : ocr ? 'OCR' : 'Text layer' };
  },
  where: pageWhere,
  preload: (r) => {
    if (r.document) void openPdf(r.document.id).catch(() => undefined);
  },
};

export const imageAdapter: ViewerAdapter = {
  id: 'image',
  View: ImageView,
  how: (e) => {
    const loc = e.locator?.kind === 'page_box' ? e.locator : null;
    return { icon: 'ocr', text: loc ? METHOD[loc.method] ?? loc.method : 'OCR' };
  },
  where: () => '',
  preload: (r) => {
    if (r.document) void imageUrl(r.document.id).catch(() => undefined);
  },
};

export const sheetAdapter: ViewerAdapter = {
  id: 'sheet',
  View: SheetView,
  how: (e) => ({ icon: 'row', text: e.sourceType === 'xlsx' ? 'Excel row' : e.file.includes('/erp/') ? 'SAP row' : 'CSV row' }),
  where: (e) => {
    const loc = e.locator?.kind === 'table_row' ? e.locator : null;
    if (!loc) return '';
    return `row ${loc.row}`;
  },
  preload: (r) => {
    const loc = r.evidence.locator?.kind === 'table_row' ? r.evidence.locator : null;
    if (r.document && loc) void evidenceApi.rows(r.document.id, loc.sheet, loc.row).catch(() => undefined);
  },
};

export const messageAdapter: ViewerAdapter = {
  id: 'message',
  View: MessageView,
  how: (e) => ({ icon: 'mail', text: e.origin === 'replay_fixture' ? 'Demo reply' : e.origin === 'user_attested' ? 'Pasted reply' : 'Gmail' }),
  where: () => '',
  preload: (r) => {
    const loc = r.evidence.locator?.kind === 'message_span' ? r.evidence.locator : null;
    if (loc) void evidenceApi.message(loc.messageId).catch(() => undefined);
  },
};

/** locator.kind × sourceType → adapter. */
const TABLE: Record<Locator['kind'], Record<string, ViewerAdapter>> = {
  page_box: { pdf_text: pdfAdapter, pdf_image: pdfAdapter, scan_image: imageAdapter },
  table_row: { csv: sheetAdapter, xlsx: sheetAdapter },
  message_span: { email: messageAdapter },
};

/** When the quote was not found there is no locator: the source type alone picks the adapter. */
const BY_SOURCE: Record<string, ViewerAdapter> = {
  pdf_text: pdfAdapter,
  pdf_image: pdfAdapter,
  scan_image: imageAdapter,
  csv: sheetAdapter,
  xlsx: sheetAdapter,
  email: messageAdapter,
};

const BY_KIND: Record<Locator['kind'], ViewerAdapter> = { page_box: pdfAdapter, table_row: sheetAdapter, message_span: messageAdapter };

export function adapterFor(e: SourceEvidence): ViewerAdapter | null {
  if (!e.locator) return BY_SOURCE[e.sourceType] ?? null;
  return TABLE[e.locator.kind]?.[e.sourceType] ?? BY_SOURCE[e.sourceType] ?? BY_KIND[e.locator.kind] ?? null;
}

/** Warms the record and its file for a source link the person is about to click. Errors stay silent here. */
export function prefetchSource(id: string): void {
  evidenceApi.evidence(id).then(
    (r) => adapterFor(r.evidence)?.preload(r),
    () => undefined,
  );
}
