import type { ReactNode } from 'react';
import type { AllocationSummary, CaseDetail, Milestone } from './api';
import { SourceLink } from './components';
import { claimSourceLabel, claimStatusLabel, formatDayShort, formatNumber, poLabel, unitWord } from './format';

// The shipment timeline as a milestone rail: booked, in transit, at port, at the dock, received.
// A step is done, next, still to come, or disputed when two sources disagree about it.

type StepState = 'done' | 'next' | 'todo' | 'disputed';
interface RailStep {
  key: string;
  label: string;
  note: string;
  state: StepState;
  evidenceIds: string[];
}

const PROGRESS: Record<string, number> = { booked: 0, in_transit: 1, arrived_port: 2, at_port: 2, arrived_dock: 3, docked: 3, received: 4, delivered: 4 };

function railFor(shipmentId: string, detail: CaseDetail, allocation: AllocationSummary | undefined): RailStep[] {
  const own = detail.milestones.filter((m) => m.shipmentId === shipmentId);
  const port = own.find((m) => m.type === 'port_eta');
  const dock = own.find((m) => m.type === 'dock_eta');
  const received = own.find((m) => m.type === 'received');
  const statusClaims: Milestone[] = own.filter((m) => m.status in PROGRESS);
  const conflict = detail.conflicts.find((c) => c.shipmentId === shipmentId && c.status === 'open');
  const reached = Math.max(-1, ...statusClaims.map((m) => PROGRESS[m.status] ?? -1), received ? 4 : -1);
  const disputedSteps = new Set<number>();
  if (conflict) {
    const levels = conflict.claims.map((c) => PROGRESS[c.status] ?? -1).filter((n) => n >= 0);
    if (levels.length > 1) for (let n = Math.min(...levels) + 1; n <= Math.max(...levels); n++) disputedSteps.add(n);
  }
  const steps: { key: string; label: string; note: string; index: number; ev: string[] }[] = [
    { key: 'booked', label: 'Booked', note: allocation?.promised ? `promised ${formatDayShort(allocation.promised)}` : '', index: 0, ev: allocation?.evidenceIds ?? [] },
    { key: 'transit', label: 'In transit', note: '', index: 1, ev: [] },
  ];
  if (port) steps.push({ key: 'port', label: 'At port', note: port.date ? `ETA ${formatDayShort(port.date)}` : 'no date', index: 2, ev: port.evidenceIds });
  steps.push({ key: 'dock', label: 'At the dock', note: dock?.date ? `ETA ${formatDayShort(dock.date)}${dock.time ? ` ${dock.time}` : ''}` : 'no date yet', index: 3, ev: dock?.evidenceIds ?? [] });
  steps.push({ key: 'received', label: 'Received', note: received?.date ? formatDayShort(received.date) : '', index: 4, ev: received?.evidenceIds ?? [] });
  let nextGiven = false;
  return steps.map((s) => {
    let state: StepState = s.index <= reached ? 'done' : 'todo';
    if (disputedSteps.has(s.index)) state = 'disputed';
    else if (state === 'todo' && !nextGiven) {
      state = 'next';
      nextGiven = true;
    }
    const note = state === 'disputed' && conflict ? `${conflict.claims.length} sources disagree` : s.note;
    return { key: s.key, label: s.label, note, state, evidenceIds: state === 'disputed' && conflict ? conflict.claims.flatMap((c) => c.evidenceIds) : s.ev };
  });
}

function stateWord(state: StepState): string {
  return state === 'done' ? 'done' : state === 'next' ? 'next' : state === 'disputed' ? 'sources disagree' : 'not yet';
}

/** The shipments this part's rails would show: open disputes first, then deliveries still on order. */
export function railShipmentIds(detail: CaseDetail): string[] {
  const fromAllocations = detail.allocations.filter((a) => a.shipmentId && a.status !== 'excluded');
  const conflictShips = detail.conflicts.filter((c) => c.status === 'open' && c.shipmentId).map((c) => c.shipmentId as string);
  return [...new Set([...conflictShips, ...fromAllocations.map((a) => a.shipmentId as string)])];
}

export function ShipmentRails({ detail, heading }: { detail: CaseDetail; heading?: ReactNode }) {
  const unit = unitWord(detail.materialId);
  const ids = railShipmentIds(detail);
  if (ids.length === 0) return null;
  const shown = ids.slice(0, 4);
  return (
    <section className="panel rails" aria-labelledby={`rails-title-${detail.id.replace(/[^A-Za-z0-9_-]/g, '_')}`}>
      <header className="panel-head">
        <h2 id={`rails-title-${detail.id.replace(/[^A-Za-z0-9_-]/g, '_')}`}>{heading ?? 'Shipments'}</h2>
        {ids.length > shown.length && <span className="muted small">{ids.length - shown.length} more under Details</span>}
      </header>
      <ul className="rail-list">
        {shown.map((id) => {
          const allocation = detail.allocations.find((a) => a.shipmentId === id);
          const steps = railFor(id, detail, allocation);
          const conflict = detail.conflicts.find((c) => c.shipmentId === id && c.status === 'open');
          return (
            <li key={id} className="rail-item">
              <div className="rail-title">
                <span className="rail-id">{id}</span>
                <span className="muted small">
                  {allocation ? `${poLabel(allocation.poLineId)} · ${formatNumber(allocation.quantity)} ${unit}` : 'Not tied to an order on this part'}
                </span>
                {conflict && (
                  <span className="badge badge-warn">
                    {conflict.claims.map((c) => `${claimSourceLabel(c.source)}: ${claimStatusLabel(c.status).toLowerCase()}`).join(' · ')}
                  </span>
                )}
              </div>
              <ol className="rail" aria-label={`Steps for shipment ${id}`}>
                {steps.map((s) => (
                  <li key={s.key} className={`rail-step is-${s.state}`}>
                    <span className="rail-dot" aria-hidden="true" />
                    <span className="rail-label">{s.label}</span>
                    <span className="rail-note">
                      {s.note}
                      <span className="sr-only"> ({stateWord(s.state)})</span>
                    </span>
                    <SourceLink ids={s.evidenceIds} title={`${id}: ${s.label}`} label="Source" />
                  </li>
                ))}
              </ol>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
