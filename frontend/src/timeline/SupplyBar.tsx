import type { ReactNode } from 'react';
import './timeline.css';
import type { DayState, Delivery, MailInfo, PartSupply } from '../api';
import { useSources } from '../components';
import { formatDayShort, formatNumber, partName } from '../format';

// The supply bar (design/ux v8): the required bar on top (one block per day, the colour is the verdict), and
// under it stock and each delivery on the day it reaches the plant. Icons carry the meaning; every block, icon
// and number opens its source in one click; the action icon goes straight to the decision or the mail.

export type SupplyAction = 'question' | 'draft' | 'waiting' | 'reminder' | 'replied' | 'decided';

const STATE_WORD: Record<DayState, string> = { certain: 'certain', unconfirmed: 'only if an unconfirmed delivery comes', short: 'short' };
const shortShip = (s: string) => s.replace('SHP-2026-', 'SHP-');

type Kind = 'stock' | 'truck' | 'ship' | 'plane' | 'failed';
const KIND_WORD: Record<Kind, string> = { stock: 'In stock', truck: 'Truck', ship: 'Sea container', plane: 'Air freight', failed: 'Failed lot, not counted' };

export function SourceIcon({ kind }: { kind: Kind }) {
  const common = { width: 15, height: 15, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  switch (kind) {
    case 'truck':
      return <svg {...common}><path d="M1.5 4.5h8v6h-8zM9.5 7h3l2 2v1.5h-5" /><circle cx="4.5" cy="11.5" r="1.3" /><circle cx="12" cy="11.5" r="1.3" /></svg>;
    case 'ship':
      return <svg {...common}><path d="M2 10.5h12l-1.6 3H3.6ZM4 10.5V6.5h8v4M8 6.5V3" /></svg>;
    case 'plane':
      return <svg {...common}><path d="M8 1.8c.7 0 1 .6 1 1.4v3.3l5 2.7v1.5l-5-1.4v2.8l1.5 1.2v1.1L8 13.7l-2.5.7v-1.1L7 12.1V9.3l-5 1.4V9.2l5-2.7V3.2c0-.8.3-1.4 1-1.4Z" /></svg>;
    case 'failed':
      return <svg {...common}><rect x="2" y="3" width="12" height="10" rx="1.5" /><path d="m5.5 6 5 4M10.5 6l-5 4" /></svg>;
    default:
      return <svg {...common}><path d="M2 5.5 8 2.5l6 3v6L8 14.5l-6-3Z" /><path d="M2 5.5 8 8.5l6-3M8 8.5v6" /></svg>;
  }
}

/** Envelope with an arrow: up = sent (waiting for a reply), down = reply received. */
export function MailIcon({ direction }: { direction: 'sent' | 'received' }) {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="1.5" y="5" width="10" height="8" rx="1.2" />
      <path d="m2 5.6 4.5 3.4L11 5.6" />
      {direction === 'sent' ? <path d="M13.5 7V1.8M11.8 3.4l1.7-1.6 1.7 1.6" /> : <path d="M13.5 1.8V7M11.8 5.4l1.7 1.6 1.7-1.6" />}
    </svg>
  );
}

const ACTION_WORD: Record<SupplyAction, string> = {
  question: 'Open question: decide',
  draft: 'Email drafted: approve it',
  waiting: 'Email sent, waiting for a reply',
  reminder: 'No reply yet: reminder due',
  replied: 'Reply received',
  decided: 'Decided',
};

function ActionGlyph({ action }: { action: SupplyAction }) {
  if (action === 'waiting' || action === 'reminder' || action === 'draft') return <MailIcon direction="sent" />;
  if (action === 'replied') return <MailIcon direction="received" />;
  return <>{action === 'question' ? '?' : '✓'}</>;
}

/** A hover-only (i): extra facts stay off the screen until asked for. */
export function Info({ text }: { text: string }) {
  return (
    <span className="tl-info" tabIndex={0} title={text} aria-label={text} role="note">
      i
    </span>
  );
}

function kindOf(d: Delivery): Kind {
  const mode = d.mode.toLowerCase();
  if (mode === 'air') return 'plane';
  if (mode === 'sea' && !/truck slot/.test(d.how)) return 'ship';
  return 'truck';
}

export interface BlockDay {
  day: string;
  state: DayState;
  /** One short hover line. */
  hover: string;
  /** Evidence opened by a click on the block. */
  evidenceIds?: string[];
}

/** The required bar: one block per day, the colour is the verdict, a click opens the sources behind it. */
export function RequiredBar({ days, label, quiet, tall, onBlock }: { days: BlockDay[]; label: string; quiet?: boolean; tall?: boolean; onBlock?: (d: BlockDay) => void }) {
  const sources = useSources();
  return (
    <ol className={`sb-required${quiet ? ' is-quiet' : ''}${tall ? ' is-tall' : ''}`} aria-label={label}>
      {days.map((d) => {
        const click = onBlock ? () => onBlock(d) : d.evidenceIds?.length && sources ? () => sources.show(d.evidenceIds!, d.hover) : undefined;
        return (
          <li key={d.day}>
            <button type="button" className={`sb-block is-${d.state}`} title={d.hover} onClick={click} disabled={!click} aria-label={`${formatDayShort(d.day)}: ${STATE_WORD[d.state]}. ${d.hover}`} />
          </li>
        );
      })}
    </ol>
  );
}

interface SupplyBarProps {
  supply: PartSupply;
  /** Action per shipment from the cases (sends, accepted replies). */
  actions?: Record<string, SupplyAction>;
  /** Mail state per shipment from the supplier loop (GET /api/loop/mail-state). Wins over `actions`. */
  mail?: Record<string, MailInfo>;
  /** The part's case, for the mail and question icons. */
  caseHref?: string | null;
  onOpenDecision?: (decisionId: string) => void;
  heading?: ReactNode;
  showLegend?: boolean;
}

const MAIL_ACTION: Record<string, SupplyAction> = { draft: 'draft', waiting: 'waiting', reminder_due: 'reminder', replied: 'replied' };

export function SupplyBar({ supply, actions = {}, mail = {}, caseHref, onOpenDecision, heading, showLegend = true }: SupplyBarProps) {
  const sources = useSources();
  const days = supply.days.map((d) => d.day);
  const inHorizon = supply.deliveries.filter((d) => d.day !== null);
  const later = supply.deliveries.filter((d) => d.day === null);
  const failed = supply.notes.filter((n) => n.kind === 'failed_lot');
  const held = supply.bookStock - supply.usableStock;
  const decision = supply.decisions[0];
  const title = partName(supply.materialId, supply.name);
  const open = (ids: string[], what: string) => sources?.show(ids, what);
  const info = [
    `${formatNumber(supply.usableStock)} usable${held > 0 ? ` (SAP ${formatNumber(supply.bookStock)})` : ''}`,
    `needs ${formatNumber(supply.demandPerDay)} a day`,
    supply.usedBy.length > 1 ? `shared by ${supply.usedBy.map((p) => p.replace('FG-', '')).join(', ')}` : '',
    later.length ? `later: ${later.map((d) => `${shortShip(d.shipmentId)} ${formatNumber(d.qty)} (${formatDayShort(d.arrives)})`).join(', ')}` : '',
    ...supply.notes.map((n) => n.text),
  ].filter(Boolean).join('\n');

  const blockDays: BlockDay[] = supply.days.map((d) => {
    const arrived = inHorizon.filter((x) => x.day! <= d.day);
    const unsure = arrived.filter((x) => !x.certain).map((x) => shortShip(x.shipmentId));
    return {
      day: d.day,
      state: d.state,
      hover:
        d.state === 'certain'
          ? `${formatDayShort(d.day)} · ${formatNumber(d.demand)} covered`
          : `${formatDayShort(d.day)} · ${formatNumber(d.certain)} / ${formatNumber(d.demand)} certain${d.state === 'unconfirmed' && unsure.length ? ` · needs ${unsure.join(', ')}` : ''}`,
      evidenceIds: [...supply.stockEvidenceIds, ...arrived.flatMap((x) => x.evidenceIds)],
    };
  });

  const actionFor = (d: Delivery): SupplyAction | null => {
    const m = mail[d.shipmentId];
    if (m && MAIL_ACTION[m.state]) return MAIL_ACTION[m.state];
    return actions[d.shipmentId] ?? (d.certain ? null : 'question');
  };

  const actionButton = (d: Delivery, action: SupplyAction) => {
    const word = `${ACTION_WORD[action]} · ${shortShip(d.shipmentId)}`;
    const toDecision = action === 'question' && decision && decision.dependsOn.includes(d.shipmentId) && onOpenDecision;
    // A loop case id ("shipment_eta:SHP-…") is not a #/cases route: until the loop merges, its mail goes to Home,
    // where Felix's "Supplier decisions" card holds it. TODO at merge: #/decisions/<caseId>, and use MailIcon from components.tsx.
    const href = mail[d.shipmentId] ? '#/home' : caseHref;
    if (toDecision)
      return (
        <button type="button" className={`sb-action is-${action}`} title={word} aria-label={word} onClick={() => onOpenDecision!(decision.id)}>
          <ActionGlyph action={action} />
        </button>
      );
    if (href)
      return (
        <a className={`sb-action is-${action}`} href={href} title={word} aria-label={word}>
          <ActionGlyph action={action} />
        </a>
      );
    return (
      <span className={`sb-action is-${action}`} title={word} role="img" aria-label={word}>
        <ActionGlyph action={action} />
      </span>
    );
  };

  return (
    <section className="sb" aria-label={`Supply for ${title}`}>
      <header className="sb-head">
        <h3>{heading ?? title}</h3>
        <Info text={info} />
      </header>
      <div className="sb-grid" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
        {supply.days.map((d) => (
          <span key={`h-${d.day}`} className="sb-dayname" aria-hidden="true">
            {formatDayShort(d.day).replace(/ [A-Z][a-z]{2}$/, '')}
          </span>
        ))}
        <div style={{ gridColumn: `1 / span ${days.length}` }}>
          <RequiredBar days={blockDays} label={`Required: ${title}`} />
        </div>
        {days.map((day, i) => {
          const here = inHorizon.filter((d) => d.day === day);
          return (
            <ul key={`s-${day}`} className="sb-cell" data-day={formatDayShort(day)} aria-label={`Arrives ${formatDayShort(day)}`}>
              {i === 0 && (
                <li className="sb-item is-certain">
                  <button type="button" className="sb-chip" title={`${KIND_WORD.stock}: ${formatNumber(supply.usableStock)}`} onClick={() => open(supply.stockEvidenceIds, `${title}: stock`)}>
                    <SourceIcon kind="stock" />
                    <span className="sb-qty">{formatNumber(supply.usableStock)}</span>
                  </button>
                </li>
              )}
              {i === 0 &&
                failed.map((n) => (
                  <li key={n.text} className="sb-item is-failed">
                    <button type="button" className="sb-chip" title={`${KIND_WORD.failed}: ${formatNumber(held)}`} onClick={() => open(n.evidenceIds, `${title}: failed lot`)}>
                      <SourceIcon kind="failed" />
                      <span className="sb-qty">−{formatNumber(held)}</span>
                    </button>
                  </li>
                ))}
              {here.map((d) => {
                const action = actionFor(d);
                const kind = kindOf(d);
                return (
                  <li key={d.shipmentId} className={`sb-item ${d.certain ? 'is-certain' : 'is-unconfirmed'}`}>
                    <button
                      type="button"
                      className="sb-chip"
                      title={`${KIND_WORD[kind]} ${shortShip(d.shipmentId)} · ${d.how}`}
                      onClick={() => open(d.evidenceIds, `${d.shipmentId} for ${title}`)}
                    >
                      <SourceIcon kind={kind} />
                      <span className="sb-qty">{formatNumber(d.qty)}</span>
                    </button>
                    {action && actionButton(d, action)}
                  </li>
                );
              })}
            </ul>
          );
        })}
      </div>
      {showLegend && <SupplyLegend />}
    </section>
  );
}

export function SupplyLegend() {
  return (
    <div className="supply-legend">
      <span><i className="sb-block is-certain" />Confirmed</span>
      <span><i className="sb-block is-unconfirmed" />Unconfirmed</span>
      <span><i className="sb-block is-short" />Shortfall</span>
    </div>
  );
}
