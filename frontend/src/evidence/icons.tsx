import type { ReactNode } from 'react';

// Icons do the explaining (Karim, 12 Dec: no bloat). Every icon has a title for hover and an aria-label.

export type SourceKind = 'pdf' | 'scan' | 'sheet' | 'mail_in' | 'mail_out' | 'person' | 'doc';

const LABEL: Record<SourceKind, string> = {
  pdf: 'PDF',
  scan: 'Scan',
  sheet: 'Spreadsheet row',
  mail_in: 'Email received',
  mail_out: 'Email sent',
  person: 'Entered by a person',
  doc: 'Source',
};

/** New sourceTypes (contracts/core) and Omar's older ones (purchase_order, tracker, reply…) to one icon. */
export function sourceKindOf(sourceType: string | undefined, origin?: string): SourceKind {
  switch (sourceType) {
    case 'pdf_text':
    case 'pdf_image':
      return 'pdf';
    case 'scan_image':
      return 'scan';
    case 'email':
    case 'reply':
      return origin === 'sent' ? 'mail_out' : 'mail_in';
    case 'send':
    case 'draft':
      return 'mail_out';
    case undefined:
      return 'doc';
    default:
      if (origin === 'user_attested') return 'person';
      // csv, xlsx, purchase_order, stock, receipt, shipment, plan, inbound, bom, tracker
      return 'sheet';
  }
}

const stroke = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.4, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };

function Svg({ label, size = 14, children }: { label?: string; size?: number; children: ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" {...stroke} role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {label && <title>{label}</title>}
      {children}
    </svg>
  );
}

export function SourceIcon({ kind, size, label = true }: { kind: SourceKind; size?: number; label?: boolean }) {
  const l = label ? LABEL[kind] : undefined;
  switch (kind) {
    case 'pdf':
      return (
        <Svg label={l} size={size}>
          <path d="M4 1.8h5.5L12.5 5v9.2h-8.5Z" />
          <path d="M9.5 1.8V5h3" />
          <path d="M5.8 11.6h4.4M5.8 9.2h4.4" />
        </Svg>
      );
    case 'scan':
      return (
        <Svg label={l} size={size}>
          <path d="M1.8 5V2.5h2.5M11.7 2.5h2.5V5M14.2 11v2.5h-2.5M4.3 13.5H1.8V11" />
          <path d="M4.5 6h7M4.5 8h5M4.5 10h6" />
        </Svg>
      );
    case 'sheet':
      return (
        <Svg label={l} size={size}>
          <rect x="1.8" y="2.5" width="12.4" height="11" rx="1" />
          <path d="M1.8 6h12.4M1.8 9.5h12.4M6 2.5v11" />
        </Svg>
      );
    case 'mail_in':
      return (
        <Svg label={l} size={size}>
          <rect x="1.8" y="4" width="12.4" height="8.5" rx="1.2" />
          <path d="m2.3 4.8 5.7 4 5.7-4" />
          <path d="M8 1v2.4M6.8 2.3 8 3.4l1.2-1.1" />
        </Svg>
      );
    case 'mail_out':
      return (
        <Svg label={l} size={size}>
          <rect x="1.8" y="4" width="12.4" height="8.5" rx="1.2" />
          <path d="m2.3 4.8 5.7 4 5.7-4" />
          <path d="M8 3.4V1M6.8 2.1 8 1l1.2 1.1" />
        </Svg>
      );
    case 'person':
      return (
        <Svg label={l} size={size}>
          <circle cx="8" cy="5.5" r="2.6" />
          <path d="M3 14c.6-2.8 2.6-4.2 5-4.2s4.4 1.4 5 4.2" />
        </Svg>
      );
    default:
      return (
        <Svg label={l} size={size}>
          <path d="M4 1.8h5.5L12.5 5v9.2h-8.5Z" />
          <path d="M9.5 1.8V5h3" />
        </Svg>
      );
  }
}

export type UiIconName = 'lock' | 'alert' | 'expand' | 'collapse' | 'target' | 'fit' | 'layers' | 'back' | 'ocr' | 'text';

export function UiIcon({ name, label, size }: { name: UiIconName; label?: string; size?: number }) {
  switch (name) {
    case 'lock':
      return (
        <Svg label={label} size={size}>
          <rect x="3.5" y="7" width="9" height="7" rx="1.2" />
          <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
        </Svg>
      );
    case 'alert':
      return (
        <Svg label={label} size={size}>
          <path d="M8 1.8 15 14H1Z" />
          <path d="M8 6.2v3.6M8 11.6v.4" />
        </Svg>
      );
    case 'expand':
      return (
        <Svg label={label} size={size}>
          <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5 9 7M2.5 13.5 7 9" />
        </Svg>
      );
    case 'collapse':
      return (
        <Svg label={label} size={size}>
          <path d="M13 7H9V3M3 9h4v4M9 7l4.5-4.5M7 9l-4.5 4.5" />
        </Svg>
      );
    case 'target':
      return (
        <Svg label={label} size={size}>
          <circle cx="8" cy="8" r="5.5" />
          <circle cx="8" cy="8" r="2" />
        </Svg>
      );
    case 'fit':
      return (
        <Svg label={label} size={size}>
          <rect x="2" y="2.5" width="12" height="11" rx="1" />
          <path d="M5 6V5h1.5M11 6V5H9.5M5 10v1h1.5M11 10v1H9.5" />
        </Svg>
      );
    case 'layers':
      return (
        <Svg label={label} size={size}>
          <path d="m8 2 6 3.2-6 3.2-6-3.2Z" />
          <path d="m2 8.2 6 3.2 6-3.2M2 11l6 3.2 6-3.2" />
        </Svg>
      );
    case 'back':
      return (
        <Svg label={label} size={size}>
          <path d="M3 8a5 5 0 1 0 1.5-3.6" />
          <path d="M2.8 2v2.6h2.6" />
        </Svg>
      );
    case 'ocr':
      return (
        <Svg label={label} size={size}>
          <path d="M1.8 5V2.5h2.5M11.7 2.5h2.5V5M14.2 11v2.5h-2.5M4.3 13.5H1.8V11" />
          <circle cx="8" cy="8" r="2.4" />
        </Svg>
      );
    default:
      return (
        <Svg label={label} size={size}>
          <path d="M3 3.5h10M8 3.5V13" />
        </Svg>
      );
  }
}
