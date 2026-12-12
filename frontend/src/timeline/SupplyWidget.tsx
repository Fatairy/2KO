import { useEffect, useMemo, useState } from 'react';
import { pumpsApi, type CaseDetail, type Evidence, type PartSupply } from '../api';
import { SourcesProvider } from '../components';
import { errorText, partName } from '../format';
import { SupplyBar, type SupplyAction } from './SupplyBar';

const shipOf = (allocationId: string | null | undefined) => (allocationId ? allocationId.split('@')[1] ?? null : null);

/** The action icon per shipment from a part's case: ✓ when a reply was accepted, ✉ while a sent email waits. */
export function supplyActions(details: Iterable<CaseDetail>): Record<string, SupplyAction> {
  const out: Record<string, SupplyAction> = {};
  for (const d of details) {
    for (const s of d.recordedSends) {
      const ship = shipOf(s.allocationId);
      if (ship && s.status !== 'failed') out[ship] = 'waiting';
    }
    for (const p of d.proposals) {
      const ship = p.shipmentId ?? shipOf(p.allocationId);
      if (ship && p.state === 'accepted') out[ship] = 'decided';
    }
  }
  return out;
}

const problemFirst = (a: PartSupply, b: PartSupply) => {
  const first = (s: PartSupply) => s.days.findIndex((d) => d.state !== 'certain');
  const fa = first(a), fb = first(b);
  return (fa < 0 ? 99 : fa) - (fb < 0 ? 99 : fb) || a.materialId.localeCompare(b.materialId);
};

/** Shipments page: a supply bar for every part with a delivery or a problem in the horizon, problems first. */
export function ShipmentsSupply({ details }: { details: Map<string, CaseDetail> }) {
  const [supply, setSupply] = useState<PartSupply[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  useEffect(() => {
    let live = true;
    pumpsApi
      .supply()
      .then((s) => live && setSupply(s))
      .catch((err) => live && setError(errorText(err)));
    return () => {
      live = false;
    };
  }, []);
  const evidence = useMemo(() => {
    const m = new Map<string, Evidence>();
    for (const s of supply ?? []) for (const e of s.evidence) m.set(e.id, e);
    return m;
  }, [supply]);
  const actions = useMemo(() => supplyActions(details.values()), [details]);
  const caseOf = (materialId: string) => [...details.values()].find((d) => d.materialId === materialId)?.id;
  if (error) return <p className="muted small">Supply by day is not available: {error}</p>;
  if (!supply) return null;
  const relevant = supply.filter((s) => s.deliveries.some((d) => d.day) || s.days.some((d) => d.state !== 'certain')).sort(problemFirst);
  const problems = relevant.filter((s) => s.days.some((d) => d.state !== 'certain'));
  const shown = showAll ? relevant : problems.length > 0 ? problems : relevant.slice(0, 3);
  return (
    <section className="panel sb-section" aria-labelledby="sb-section-title">
      <header className="panel-head">
        <h2 id="sb-section-title">Supply by day</h2>
        <span className="muted small">Stock and each delivery on the day it reaches the plant · hatched: only if an unconfirmed delivery comes</span>
      </header>
      <SourcesProvider evidence={evidence}>
        {shown.map((s) => {
          const id = caseOf(s.materialId);
          return (
            <SupplyBar
              key={s.materialId}
              supply={s}
              actions={actions}
              heading={id ? <a href={`#/cases/${encodeURIComponent(id)}`}>{partName(s.materialId, s.name)}</a> : undefined}
            />
          );
        })}
      </SourcesProvider>
      {relevant.length > shown.length || showAll ? (
        <button type="button" className="link-btn pp-fold" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
          {showAll ? 'Show only parts with a problem' : `Show all ${relevant.length} parts with deliveries`}
        </button>
      ) : null}
    </section>
  );
}

/** Case page: the part's supply bar, under the part. The page merges its evidence into its own source panel. */
export function useSupplyOf(materialId: string | null | undefined): PartSupply | null {
  const [supply, setSupply] = useState<PartSupply | null>(null);
  useEffect(() => {
    if (!materialId) return;
    let live = true;
    setSupply(null);
    pumpsApi
      .supplyOf(materialId)
      .then((s) => live && setSupply(s))
      .catch(() => live && setSupply(null));
    return () => {
      live = false;
    };
  }, [materialId]);
  return supply;
}
