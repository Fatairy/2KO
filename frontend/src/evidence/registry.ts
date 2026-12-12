import type { ComponentType } from 'react';
import { ImageView } from './adapters/image';
import { MessageView } from './adapters/message';
import { PdfView } from './adapters/pdf';
import { SheetView } from './adapters/sheet';
import type { EvidenceRecord, Locator, SourceClaim, SourceEvidence } from './types';

export interface AdapterProps {
  record: EvidenceRecord;
  /** The claim the person opened the source for, when known (a row can hold many claims). */
  focus: SourceClaim | null;
}

export type HowIcon = 'text' | 'ocr' | 'row' | 'mail';

/** One way of showing a source. A new source kind is one adapter file and one line in TABLE below. */
export interface ViewerAdapter {
  id: 'pdf' | 'image' | 'sheet' | 'message';
  View: ComponentType<AdapterProps>;
  /** How the value was read, in a few words, with its icon. */
  how(e: SourceEvidence): { icon: HowIcon; text: string };
  /** Where in the file, for the one-line caption ("page 1", "row 557 · promised_date"). */
  where(e: SourceEvidence): string;
}

const METHOD: Record<string, string> = {
  'pdf-text-layer': 'PDF text layer',
  'apple-vision-ocr': 'OCR',
  tesseract: 'OCR',
  manual: 'Placed by a person',
};

const pageWhere = (e: SourceEvidence) => (e.locator?.kind === 'page_box' ? `page ${e.locator.page}` : '');

export const pdfAdapter: ViewerAdapter = {
  id: 'pdf',
  View: PdfView,
  how: (e) => {
    const loc = e.locator?.kind === 'page_box' ? e.locator : null;
    const ocr = e.sourceType === 'pdf_image' || (loc && loc.method !== 'pdf-text-layer');
    const base = loc ? METHOD[loc.method] ?? loc.method : ocr ? 'OCR' : 'PDF text layer';
    return { icon: ocr ? 'ocr' : 'text', text: loc?.ocrConf != null ? `${base} ${loc.ocrConf.toFixed(2)}` : base };
  },
  where: pageWhere,
};

export const imageAdapter: ViewerAdapter = {
  id: 'image',
  View: ImageView,
  how: (e) => {
    const loc = e.locator?.kind === 'page_box' ? e.locator : null;
    const base = loc ? METHOD[loc.method] ?? loc.method : 'OCR';
    return { icon: 'ocr', text: loc?.ocrConf != null ? `${base} confidence ${loc.ocrConf.toFixed(2)}` : base };
  },
  where: () => 'scan',
};

export const sheetAdapter: ViewerAdapter = {
  id: 'sheet',
  View: SheetView,
  how: (e) => ({ icon: 'row', text: e.sourceType === 'xlsx' ? 'Excel row' : e.file.includes('/erp/') ? 'SAP row' : 'CSV row' }),
  where: (e) => {
    const loc = e.locator?.kind === 'table_row' ? e.locator : null;
    if (!loc) return '';
    return [loc.sheet && `sheet ${loc.sheet}`, `row ${loc.row}`, loc.column].filter(Boolean).join(' · ');
  },
};

export const messageAdapter: ViewerAdapter = {
  id: 'message',
  View: MessageView,
  how: (e) => ({ icon: 'mail', text: e.origin === 'replay_fixture' ? 'Demo reply' : e.origin === 'user_attested' ? 'Pasted reply' : 'Gmail' }),
  where: (e) => (e.locator?.kind === 'message_span' ? `chars ${e.locator.charStart}–${e.locator.charEnd}` : ''),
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
