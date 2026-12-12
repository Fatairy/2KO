import type { ReactNode } from 'react';
import './timeline.css';
import type { DayState, Delivery, PartDay, PartSupply } from '../api';
import { SourceLink } from '../components';
import { formatDayLong, formatDayShort, formatNumber, partName } from '../format';

// The supply bar (design/ux v8): one column per production day. The top row is the required bar: the day's
// verdict for every pump that uses this part (green certain, amber hatched only if an unconfirmed delivery comes,
// red short). The row under it puts stock and each delivery on the day it reaches the plant. The left icon says
// what it is; the right icon is the action: ? open question, envelope waiting for a reply, tick decided.

export type SupplyAction = 'question' | 'waiting' | 'decided';

const STATE_WORD: Record<DayState, string> = {
  certain: 'Covered by certain supply',
  unconfirmed: 'Covered only if an unconfirmed delivery comes',
  short: 'Short',
};

function SourceIcon({ kind }: { kind: 'stock' | 'truck' | 'ship' | 'plane' | 'failed' }) {
  const common = { width: 14, height: 14, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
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

function ActionIcon({ action }: { action: SupplyAction }) {
  const label = action === 'question' ? 'Open question' : action === 'waiting' ? 'Waiting for a reply' : 'Decided';
  return (
    <span className={`sb-action is-${action}`} title={label}>
      {action === 'question' ? '?' : action === 'waiting' ? '✉' : '✓'}
      <span className="sr-only">{label}</span>
    </span>
  );
}

function kindOf(d: Delivery): 'truck' | 'ship' | 'plane' {
  const mode = d.mode.toLowerCase();
  if (mode === 'air') return 'plane';
  if (mode === 'sea' && !/truck slot/.test(d.how)) return 'ship';
  return 'truck';
}

/** The required bar alone: one block per day, the colour is the verdict. Also used for a pump's runway rows. */
export function RequiredBar({ days, label, quiet }: { days: { day: string; state: DayState; note?: string }[]; label: string; quiet?: boolean }) {
  return (
    <ol className={`sb-required${quiet ? ' is-quiet' : ''}`} aria-label={label}>
      {days.map((d) => (
        <li key={d.day} className={`sb-block is-${d.state}`} title={`${formatDayShort(d.day)}: ${STATE_WORD[d.state]}${d.note ? `. ${d.note}` : ''}`}>
          <span className="sr-only">
            {formatDayLong(d.day)}: {STATE_WORD[d.state]}
            {d.note ? `. ${d.note}` : ''}
          </span>
        </li>
      ))}
    </ol>
  );
}

function dayNote(d: PartDay): string {
  if (d.state === 'short') return `${formatNumber(d.short)} of ${formatNumber(d.demand)} missing`;
  if (d.state === 'unconfirmed') return `${formatNumber(d.certain)} of ${formatNumber(d.demand)} certain`;
  return `${formatNumber(d.demand)} needed`;
}

interface SupplyBarProps {
  supply: PartSupply;
  /** Per shipment: the action icon on the right. Unconfirmed deliveries without one show "?". */
  actions?: Record<string, SupplyAction>;
  /** Called with a decision id when the person opens the "?" of an allocation. */
  onOpenDecision?: (decisionId: string) => void;
  heading?: ReactNode;
}

export function SupplyBar({ supply, actions = {}, onOpenDecision, heading }: SupplyBarProps) {
  const days = supply.days.map((d) => d.day);
  const inHorizon = supply.deliveries.filter((d) => d.day !== null);
  const later = supply.deliveries.filter((d) => d.day === null);
  const failed = supply.notes.filter((n) => n.kind === 'failed_lot');
  const held = supply.bookStock - supply.usableStock;
  const decision = supply.decisions[0];
  const title = partName(supply.materialId, supply.name);
  return (
    <section className="sb" aria-label={`Supply for ${title}`}>
      <header className="sb-head">
        <h3>{heading ?? title}</h3>
        <p className="muted small">
          {formatNumber(supply.usableStock)} usable{held > 0 ? ` (SAP ${formatNumber(supply.bookStock)})` : ''} · needs {formatNumber(supply.demandPerDay)} a day
          {supply.usedBy.length > 1 ? ` · shared by ${supply.usedBy.map((p) => p.replace('FG-', '')).join(', ')}` : ''}
        </p>
      </header>
      <div className="sb-grid" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
        {supply.days.map((d) => (
          <span key={`h-${d.day}`} className="sb-dayname" aria-hidden="true">
            {formatDayShort(d.day).replace(/ [A-Z][a-z]{2}$/, '')}
          </span>
        ))}
        <div className="sb-row-required" style={{ gridColumn: `1 / span ${days.length}` }}>
          <RequiredBar days={supply.days.map((d) => ({ day: d.day, state: d.state, note: dayNote(d) }))} label={`Required: ${title}`} />
        </div>
        {/* Supply row: stock (and any failed lot) on the first day, each delivery on its day. */}
        {days.map((day, i) => {
          const here = inHorizon.filter((d) => d.day === day);
          return (
            <ul key={`s-${day}`} className="sb-cell" aria-label={`Arrives ${formatDayLong(day)}`}>
              {i === 0 && (
                <li className="sb-item is-certain">
                  <SourceIcon kind="stock" />
                  <span className="sb-qty">{formatNumber(supply.usableStock)}</span>
                  <span className="sb-what">in stock</span>
                  <SourceLink ids={supply.stockEvidenceIds} title={`${title}: stock`} />
                </li>
              )}
              {i === 0 &&
                failed.map((n) => (
                  <li key={n.text} className="sb-item is-failed" title={n.text}>
                    <SourceIcon kind="failed" />
                    <span className="sb-qty">−{formatNumber(held)}</span>
                    <span className="sb-what">failed lot, not counted</span>
                    <SourceLink ids={n.evidenceIds} title={`${title}: failed lot`} />
                  </li>
                ))}
              {here.map((d) => {
                const action = actions[d.shipmentId] ?? (d.certain ? null : 'question');
                const isAllocation = decision && decision.dependsOn.includes(d.shipmentId);
                return (
                  <li key={d.shipmentId} className={`sb-item ${d.certain ? 'is-certain' : 'is-unconfirmed'}`} title={`${d.shipmentId}: ${formatNumber(d.qty)}, ${d.how}${d.poLines.length ? ` · PO ${d.poLines.join(', ')}` : ''}`}>
                    <SourceIcon kind={kindOf(d)} />
                    <span className="sb-qty">{formatNumber(d.qty)}</span>
                    <span className="sb-what">{d.shipmentId.replace('SHP-2026-', 'SHP-')}</span>
                    <SourceLink ids={d.evidenceIds} title={`${d.shipmentId} for ${title}`} />
                    {action &&
                      (isAllocation && onOpenDecision && action === 'question' ? (
                        <button type="button" className="sb-action-btn" onClick={() => onOpenDecision(decision.id)} aria-label={`Open the decision on ${title}`}>
                          <ActionIcon action="question" />
                        </button>
                      ) : (
                        <ActionIcon action={action} />
                      ))}
                  </li>
                );
              })}
            </ul>
          );
        })}
      </div>
      {later.length > 0 && (
        <p className="muted small sb-later">
          Later: {later.map((d) => `${d.shipmentId.replace('SHP-2026-', 'SHP-')} ${formatNumber(d.qty)} (${formatDayShort(d.arrives)})`).join(' · ')}
        </p>
      )}
    </section>
  );
}
