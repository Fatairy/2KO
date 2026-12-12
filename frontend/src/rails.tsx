import type { CaseDetail } from './api';
import { SourceLink, domId } from './components';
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

const PROGRESS = new Map(Object.entries({ booked: 0, in_transit: 1, arrived_port: 2, at_port: 2, arrived_dock: 3, docked: 3, received: 4, delivered: 4 }));

export function shipmentRail(detail: CaseDetail, shipmentId: string) {
  const allocations = detail.allocations.filter((a) => a.shipmentId === shipmentId);
  const allocation = allocations.find((a) => a.status !== 'excluded') ?? allocations[0];
  const conflicts = detail.conflicts.filter((c) => c.shipmentId === shipmentId && c.status === 'open');
  const own = detail.milestones.filter((m) => m.shipmentId === shipmentId);
  const port = own.find((m) => m.type === 'port_eta');
  const dock = own.find((m) => m.type === 'dock_eta' && m.date) ?? own.find((m) => m.type === 'dock_eta');
  const dockEta = dock?.date ? `${dock.date}${dock.time ? `T${dock.time}` : ''}` : null;
  const received = own.find((m) => m.type === 'received');
  const statusClaims = [...own, ...conflicts.flatMap((c) => c.claims)].filter((m) => PROGRESS.has(m.status));
  const reached = Math.max(-1, ...statusClaims.map((m) => PROGRESS.get(m.status) ?? -1), received ? 4 : -1);
  const disputedSteps = new Map<number, string[]>();
  for (const conflict of conflicts) {
    const levels = conflict.claims.map((c) => PROGRESS.get(c.status) ?? -1).filter((n) => n >= 0);
    if (levels.length < 2) continue;
    const ids = conflict.claims.flatMap((c) => c.evidenceIds);
    for (let n = Math.min(...levels) + 1; n <= Math.max(...levels); n++) {
      disputedSteps.set(n, [...(disputedSteps.get(n) ?? []), ...ids]);
    }
  }
  const steps: { key: string; label: string; note: string; index: number; ev: string[] }[] = [
    { key: 'booked', label: 'Booked', note: allocation?.promised ? `Promised ${formatDayShort(allocation.promised)}` : '', index: 0, ev: allocation?.evidenceIds ?? [] },
    { key: 'transit', label: 'In transit', note: '', index: 1, ev: [] },
  ];
  if (port || disputedSteps.has(2) || statusClaims.some((m) => PROGRESS.get(m.status) === 2)) {
    steps.push({ key: 'port', label: 'At port', note: port?.date ? `ETA ${formatDayShort(port.date)}` : 'No date', index: 2, ev: port?.evidenceIds ?? [] });
  }
  steps.push({ key: 'dock', label: 'At the dock', note: dock?.date ? `ETA ${formatDayShort(dock.date)}${dock.time ? ` ${dock.time}` : ''}` : 'No date yet', index: 3, ev: dock?.evidenceIds ?? [] });
  steps.push({ key: 'received', label: 'Received', note: received?.date ? formatDayShort(received.date) : '', index: 4, ev: received?.evidenceIds ?? [] });
  let nextGiven = false;
  const timeline: RailStep[] = steps.map((s) => {
    let state: StepState = s.index <= reached ? 'done' : 'todo';
    if (disputedSteps.has(s.index)) state = 'disputed';
    else if (state === 'todo' && !nextGiven) {
      state = 'next';
      nextGiven = true;
    }
    const ids = disputedSteps.get(s.index)
      ?? [...s.ev, ...statusClaims.filter((m) => PROGRESS.get(m.status) === s.index).flatMap((m) => m.evidenceIds)];
    return { key: s.key, label: s.label, note: s.note, state, evidenceIds: [...new Set(ids)] };
  });
  return { allocation, allocations, conflicts, dockEta, timeline };
}

const STEP_STATE_LABEL: Record<StepState, string> = { done: 'Complete', next: 'Next', todo: 'Not yet', disputed: 'Sources disagree' };

/** The shipments this part's rails would show: open disputes first, then deliveries still on order. */
export function railShipmentIds(detail: CaseDetail): string[] {
  const conflictShips = detail.conflicts.flatMap((c) => c.status === 'open' && c.shipmentId ? [c.shipmentId] : []);
  const fromAllocations = detail.allocations.flatMap((a) => a.shipmentId && a.status !== 'excluded' ? [a.shipmentId] : []);
  return [...new Set([...conflictShips, ...fromAllocations])];
}

export function ShipmentTimeline({ id, steps }: { id: string; steps: RailStep[] }) {
  return (
    <ol className="rail" aria-label={`Steps for shipment ${id}`}>
      {steps.map((s) => (
        <li key={s.key} className={`rail-step is-${s.state}`} aria-current={s.state === 'next' ? 'step' : undefined}>
          <span className="rail-dot" aria-hidden="true">
            {s.state === 'done' && <svg width="12" height="12" viewBox="0 0 12 12"><path d="m2.5 6 2.3 2.3 4.7-4.7" /></svg>}
            {s.state === 'disputed' && <svg width="12" height="12" viewBox="0 0 12 12"><path d="M6 2.7v3.5M6 8.8h.01" /></svg>}
          </span>
          <span className="rail-label">{s.label}</span>
          <span className={s.state === 'disputed' || s.state === 'next' ? 'rail-state' : 'sr-only'}>{STEP_STATE_LABEL[s.state]}</span>
          {s.note && <span className="rail-note">{s.note}</span>}
          <span className="rail-source"><SourceLink ids={s.evidenceIds} title={`${id}: ${s.label}`} /></span>
        </li>
      ))}
    </ol>
  );
}

export function ShipmentRails({ detail }: { detail: CaseDetail }) {
  const unit = unitWord(detail.materialId);
  const ids = railShipmentIds(detail);
  if (ids.length === 0) return null;
  const shown = ids.slice(0, 4);
  const headingId = domId('rails-title', detail.id);
  return (
    <section className="panel rails" aria-labelledby={headingId}>
      <header className="panel-head">
        <h2 id={headingId}>Shipments</h2>
        {ids.length > shown.length && <span className="muted small">{ids.length - shown.length} more under Details</span>}
      </header>
      <ul className="rail-list">
        {shown.map((id) => {
          const { allocation, timeline, conflicts: [conflict] } = shipmentRail(detail, id);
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
              <ShipmentTimeline id={id} steps={timeline} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
