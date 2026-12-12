import { useEffect, useMemo, useState } from 'react';
import { pumpsApi, type CaseDetail, type Evidence, type MailInfo, type PartSupply } from '../api';
import { SourcesProvider } from '../components';
import { partName } from '../format';
import { SupplyBar, SupplyLegend, type SupplyAction } from './SupplyBar';

const shipOf = (allocationId: string | null | undefined) => (allocationId ? allocationId.split('@')[1] ?? null : null);

/** Action per shipment from the cases: ✓ when a reply was accepted, sent mail while an email waits. */
export function supplyActions(details: Iterable<CaseDetail>): Record<string, SupplyAction> {
  const out: Record<string, SupplyAction> = {};
  for (const d of details) {
    for (const x of d.drafts) {
      const ship = shipOf(x.allocationId);
      if (ship && x.state === 'draft') out[ship] = 'draft';
    }
    for (const s of d.recordedSends) {
      const ship = shipOf(s.allocationId);
      if (ship && s.status !== 'failed') out[ship] = 'waiting';
    }
    for (const p of d.proposals) {
      const ship = p.shipmentId ?? shipOf(p.allocationId);
      if (!ship) continue;
      if (p.state === 'accepted') out[ship] = 'decided';
      else if (p.state !== 'rejected') out[ship] = 'replied';
    }
  }
  return out;
}

// Module caches: going back to a page shows what is already loaded at once, then refreshes quietly.
let supplyCache: PartSupply[] | null = null;
const supplyOfCache = new Map<string, PartSupply>();
let mailCache: Record<string, MailInfo> = {};

/** Mail state per shipment from the supplier loop; empty when that route is not there yet. */
export function useMailState(): Record<string, MailInfo> {
  const [mail, setMail] = useState(mailCache);
  useEffect(() => {
    let live = true;
    pumpsApi
      .mailState()
      .then((m) => {
        mailCache = m.shipments ?? {};
        if (live) setMail(mailCache);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);
  return mail;
}

const problemFirst = (a: PartSupply, b: PartSupply) => {
  const first = (s: PartSupply) => s.days.findIndex((d) => d.state !== 'certain');
  const fa = first(a), fb = first(b);
  return (fa < 0 ? 99 : fa) - (fb < 0 ? 99 : fb) || a.materialId.localeCompare(b.materialId);
};

/** Shipments page: a supply bar for every part with a delivery or a problem in the horizon, problems first. */
export function ShipmentsSupply({ details }: { details: Map<string, CaseDetail> }) {
  const [supply, setSupply] = useState<PartSupply[] | null>(supplyCache);
  const [showAll, setShowAll] = useState(false);
  const mail = useMailState();
  useEffect(() => {
    let live = true;
    pumpsApi
      .supply()
      .then((s) => {
        supplyCache = s;
        if (live) setSupply(s);
      })
      .catch(() => undefined);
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
  if (!supply) return null;
  const caseOf = (materialId: string) => [...details.values()].find((d) => d.materialId === materialId)?.id;
  const relevant = supply.filter((s) => s.deliveries.some((d) => d.day) || s.days.some((d) => d.state !== 'certain')).sort(problemFirst);
  const problems = relevant.filter((s) => s.days.some((d) => d.state !== 'certain'));
  const shown = showAll ? relevant : problems.length > 0 ? problems : relevant.slice(0, 3);
  return (
    <section className="panel sb-section" aria-label="Supply by day">
      <header className="supply-heading"><h2>Supply by day</h2><SupplyLegend /></header>
      <SourcesProvider evidence={evidence}>
        {shown.map((s) => {
          const id = caseOf(s.materialId);
          const href = id ? `#/cases/${encodeURIComponent(id)}` : null;
          return (
            <SupplyBar
              showLegend={false}
              key={s.materialId}
              supply={s}
              actions={actions}
              mail={mail}
              caseHref={href}
              heading={href ? <a href={href}>{partName(s.materialId, s.name)}</a> : undefined}
            />
          );
        })}
      </SourcesProvider>
      {relevant.length > shown.length || showAll ? (
        <button type="button" className="link-btn pp-fold" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
          {showAll ? 'Only parts with a problem' : `All ${relevant.length} parts`}
        </button>
      ) : null}
    </section>
  );
}

/** Case page: the part's supply bar data (cached per part). */
export function useSupplyOf(materialId: string | null | undefined): PartSupply | null {
  const [supply, setSupply] = useState<PartSupply | null>(materialId ? supplyOfCache.get(materialId) ?? null : null);
  useEffect(() => {
    if (!materialId) return;
    let live = true;
    setSupply(supplyOfCache.get(materialId) ?? null);
    pumpsApi
      .supplyOf(materialId)
      .then((s) => {
        supplyOfCache.set(materialId, s);
        if (live) setSupply(s);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [materialId]);
  return supply;
}
