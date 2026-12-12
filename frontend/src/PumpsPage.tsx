import { useEffect, useMemo, useRef, useState } from 'react';
import { pumpsApi, type AllocationDecision, type CaseList, type PumpDetail, type PumpPart, type PumpSummary } from './api';
import { Badge, Disclosure, SourceLink, SourcesProvider, useSources } from './components';
import { errorText, formatDayShort, formatNumber, partName } from './format';
import { Info, RequiredBar, SupplyLegend, type BlockDay } from './timeline/SupplyBar';
import { PageHead } from './PageHead';

// Pumps (design/ux v9): one pump at a time. One number: pumps we can build for sure against the plan. Under it
// the runway: the pump's bar (each day as far as its scarcest part allows), then the parts that stop it.
// Colour and hatching do the talking; numbers are on hover; every block opens its sources.

const caseHref = (id: string) => `#/cases/${encodeURIComponent(id)}`;
const shortPart = (m: string) => m.replace('CMP-ECP-', '');
const shortShip = (s: string) => s.replace('SHP-2026-', 'SHP-');

// Module caches: switching pumps or coming back shows the loaded data at once (no spinner), then refreshes.
let listCache: PumpSummary[] | null = null;
const detailCache = new Map<string, PumpDetail>();

function verdict(p: PumpSummary): string {
  if (!p.firstOpenDay) return 'Certain every day';
  const through = p.certainThrough ? `Certain to ${formatDayShort(p.certainThrough)}; ` : '';
  const what = p.firstOpenState === 'short' ? 'short' : `needs ${p.dependsOn.map(shortShip).join(', ') || 'an unconfirmed delivery'}`;
  return `${through}${formatDayShort(p.firstOpenDay)} ${what}`;
}

function usePumpList(): { pumps: PumpSummary[] | null; error: string | null } {
  const [pumps, setPumps] = useState<PumpSummary[] | null>(listCache);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    pumpsApi
      .list()
      .then((p) => {
        listCache = p;
        if (live) {
          setPumps(p);
          setError(null);
        }
      })
      .catch((err) => live && setError(errorText(err)));
    return () => {
      live = false;
    };
  }, []);
  return { pumps, error };
}

/** Raj's home card: each pump's certain number against the plan, and the part that limits it. */
export function PumpsHomeCard() {
  const { pumps, error } = usePumpList();
  return (
    <section className="panel home-card" aria-label="Pumps">
      <header className="panel-head">
        <h2>Pumps for sure</h2>
        <a href="#/pumps" className="small">
          Open Pumps
        </a>
      </header>
      <div className="home-body">
        {error && <p className="home-empty muted">{error}</p>}
        {pumps && (
          <ul className="home-list">
            {pumps.map((p) => (
              <li key={p.productId}>
                <a className="home-row home-row-inline" href="#/pumps" title={verdict(p)}>
                  <span>
                    {p.shortName} <span className="part-id">{shortPart(p.firstOpenPart ?? p.limitingPart)}</span>
                  </span>
                  <span className={`queue-figure${p.firstOpenDay ? ' is-warn' : ' is-ok'}`}>
                    {formatNumber(p.certainUnits)} / {formatNumber(p.planUnits)}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

export function PumpsPage({ list }: { list: CaseList | null }) {
  const { pumps, error } = usePumpList();
  const [selected, setSelected] = useState<string | null>(null);
  // Allocation previews: decision id -> option id. Nothing is saved (no write-back in checkpoint D).
  const [preview, setPreview] = useState<Record<string, string>>({});
  const [openDecision, setOpenDecision] = useState<string | null>(null);
  const current = selected ?? pumps?.[0]?.productId ?? null;
  const [detail, setDetail] = useState<PumpDetail | null>(current ? detailCache.get(current) ?? null : null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const base = current ? detailCache.get(current) ?? null : null;
  const allocate = useMemo(() => {
    const src = base ?? detail;
    const dec = src?.decisions.find((x) => preview[x.id]);
    const opt = dec?.options.find((o) => o.id === preview[dec.id]);
    return dec && opt ? `${dec.materialId}:${opt.order.join(',')}` : undefined;
  }, [base, detail, preview]);

  useEffect(() => {
    if (!current) return;
    const key = `${current}|${allocate ?? ''}`;
    const cached = detailCache.get(allocate ? key : current);
    if (cached) setDetail(cached);
    let live = true;
    pumpsApi
      .get(current, allocate)
      .then((d) => {
        detailCache.set(allocate ? key : current, d);
        if (live) {
          setDetail(d);
          setDetailError(null);
        }
      })
      .catch((err) => live && setDetailError(errorText(err)));
    return () => {
      live = false;
    };
  }, [current, allocate]);

  const shown = detail && detail.productId === current ? detail : base;
  const evidence = useMemo(() => new Map((shown?.evidence ?? []).map((e) => [e.id, e])), [shown]);

  return (
    <>
      <PageHead title="Pumps" lead="Compare confirmed output with the plan and see which parts limit production." />
      {(error || detailError) && (
        <div className="notice notice-error" role="alert">
          {error ?? detailError}
        </div>
      )}
      {pumps && (
        <div className="pp-cards" role="group" aria-label="Pump">
          {pumps.map((p) => (
            <button
              key={p.productId}
              type="button"
              className="pp-card"
              aria-pressed={p.productId === current}
              title={verdict(p)}
              onClick={() => {
                setSelected(p.productId);
                setOpenDecision(null);
                setPreview({});
                const cached = detailCache.get(p.productId);
                if (cached) setDetail(cached);
              }}
            >
              <span className="pp-card-name">{p.shortName}</span>
              <span className="pp-card-figure">
                {formatNumber(p.certainUnits)}
                <span className="pp-card-plan"> / {formatNumber(p.planUnits)}</span>
              </span>
              <span className={`pp-card-limit${p.firstOpenDay ? ' is-warn' : ''}`}>
                <span className="part-id">{shortPart(p.firstOpenPart ?? p.limitingPart)}</span>
                {p.firstOpenDay ? ` ${formatDayShort(p.firstOpenDay)}` : ''}
              </span>
            </button>
          ))}
        </div>
      )}
      {shown && (
        <SourcesProvider evidence={evidence}>
          <PumpRunway detail={shown} list={list} onOpenDecision={setOpenDecision} previewing={allocate !== undefined} />
          {shown.decisions
            .filter((d) => openDecision === d.id || preview[d.id])
            .map((d) => (
              <AllocationCard
                key={d.id}
                decision={d}
                previewed={preview[d.id] ?? null}
                onPreview={(opt) => setPreview((p) => ({ ...p, [d.id]: opt }))}
                onClose={() => {
                  setOpenDecision(null);
                  setPreview((p) => {
                    const next = { ...p };
                    delete next[d.id];
                    return next;
                  });
                }}
              />
            ))}
        </SourcesProvider>
      )}
    </>
  );
}

function PumpRunway({ detail, list, onOpenDecision, previewing }: { detail: PumpDetail; list: CaseList | null; onOpenDecision: (id: string) => void; previewing: boolean }) {
  const sources = useSources();
  const [showAll, setShowAll] = useState(false);
  const days = detail.days;
  const last = days[days.length - 1]?.day;
  const partOf = new Map(detail.parts.map((p) => [p.materialId, p]));
  const stops = (p: PumpPart) => p.days.some((d) => d.state !== 'certain');
  const parts = showAll ? detail.parts : detail.parts.filter(stops);
  const folded = detail.parts.length - detail.parts.filter(stops).length;
  const decision = detail.decisions[0];
  const info = [
    `Plan ${formatNumber(detail.perDay)} a day, ${formatNumber(detail.planWeek)} in W51`,
    `${formatNumber(detail.finishedStock)} finished in stock`,
    `${formatNumber(detail.canBuild)} from stock alone (limit ${shortPart(detail.limitingPart)})`,
    verdict(detail),
  ].join('\n');

  const pumpDays: BlockDay[] = days.map((d) => {
    const part = d.limitingPart ? partOf.get(d.limitingPart) : null;
    const ids = part ? [...part.stockEvidenceIds, ...part.deliveries.filter((x) => d.dependsOn.includes(x.shipmentId)).flatMap((x) => x.evidenceIds)] : detail.evidenceIds;
    return {
      day: d.day,
      state: d.state,
      hover:
        d.state === 'certain'
          ? `${formatDayShort(d.day)} · ${formatNumber(d.plan)}`
          : `${formatDayShort(d.day)} · ${formatNumber(d.buildable)} / ${formatNumber(d.plan)} · ${shortPart(d.limitingPart ?? '')}${d.dependsOn.length ? ` · ${d.dependsOn.map(shortShip).join(', ')}` : ''}`,
      evidenceIds: ids,
    };
  });

  return (
    <section className={`panel pp-runway${previewing ? ' is-preview' : ''}`} aria-labelledby="pp-title">
      <header className="pp-head">
        <h2 id="pp-title">
          <button type="button" className="pp-big" onClick={() => sources?.show(detail.evidenceIds, `${detail.shortName}: plan, parts, finished stock`)} title="Sources">
            {formatNumber(detail.certainUnits)}
          </button>
          <span className="pp-of"> / {formatNumber(detail.planUnits)}</span>
          <span className="sr-only"> {detail.shortName} for sure</span>
        </h2>
        <Info text={info} />
        {previewing && <Badge tone="warn">Preview</Badge>}
        {decision && (
          <button type="button" className="btn primary pp-cta" onClick={() => onOpenDecision(decision.id)}>
            Decide {shortPart(decision.materialId)}
          </button>
        )}
      </header>

      <div className="pp-grid" style={{ ['--days' as string]: days.length }}>
        <span />
        {days.map((d) => (
          <span key={d.day} className="sb-dayname">
            {formatDayShort(d.day).replace(/ [A-Z][a-z]{2}$/, '')}
          </span>
        ))}
        <strong className="pp-label pp-pump">{detail.shortName}</strong>
        <div className="pp-bars">
          <RequiredBar days={pumpDays} label={`${detail.shortName} per day`} tall />
        </div>
        {parts.map((p) => (
          <PartRow key={p.materialId} part={p} detail={detail} list={list} onOpenDecision={onOpenDecision} />
        ))}
      </div>
      <SupplyLegend />
      {folded > 0 && (
        <button type="button" className="link-btn pp-fold" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
          {showAll ? 'Fewer parts' : `+${folded} parts certain to ${formatDayShort(last)}`}
        </button>
      )}
      <Disclosure title="Details" hint={`${detail.parts.length} parts`}>
        <div className="pp-table"><PumpDetails detail={detail} /></div>
      </Disclosure>
    </section>
  );
}

function PartRow({ part, detail, list, onOpenDecision }: { part: PumpPart; detail: PumpDetail; list: CaseList | null; onOpenDecision: (id: string) => void }) {
  const caseId = list?.cases.find((c) => c.materialId === part.materialId)?.id ?? null;
  const decision = detail.decisions.find((d) => d.materialId === part.materialId);
  const limiting = detail.days.some((d) => d.limitingPart === part.materialId);
  const name = partName(part.materialId, part.name).split(' (')[0];
  const held = part.bookStock - part.usableStock;
  const info = [
    `${formatNumber(part.usableStock)} usable${held > 0 ? ` (SAP ${formatNumber(part.bookStock)})` : ''} · ${part.daysOfCover} days`,
    part.qtyPer > 1 ? `${part.qtyPer} per pump` : '',
    part.safetyStock !== null ? `safety stock ${formatNumber(part.safetyStock)}` : '',
    part.sharedWith.length ? `shared with ${part.sharedWith.map((p) => p.replace('FG-', '')).join(', ')}` : '',
    ...part.notes.map((n) => n.text),
  ].filter(Boolean).join('\n');
  const blocks: BlockDay[] = part.days.map((d) => {
    const arrived = part.deliveries.filter((x) => x.day && x.day <= d.day);
    const unsure = arrived.filter((x) => !x.certain).map((x) => shortShip(x.shipmentId));
    return {
      day: d.day,
      state: d.state,
      hover: d.state === 'certain' ? `${formatDayShort(d.day)} · ${formatNumber(d.demand)}` : `${formatDayShort(d.day)} · ${formatNumber(d.certain)} / ${formatNumber(d.demand)}${unsure.length ? ` · ${unsure.join(', ')}` : ''}`,
      evidenceIds: [...part.stockEvidenceIds, ...arrived.flatMap((x) => x.evidenceIds)],
    };
  });
  return (
    <>
      <span className={`pp-label${limiting ? ' is-limiting' : ''}`}>
        {caseId ? <a href={caseHref(caseId)} title={part.name}>{name}</a> : <span title={part.name}>{name}</span>}
        <span className="part-id">{shortPart(part.materialId)}</span>
        {part.sharedWith.length > 0 && (
          <span className="pp-shared" title={`Shared with ${part.sharedWith.map((p) => p.replace('FG-', '')).join(', ')}`} aria-hidden="true">
            ⇄
          </span>
        )}
        {part.notes.length > 0 && (
          <span className="pp-flag" title={part.notes.map((n) => n.text).join('\n')} aria-hidden="true">
            !
          </span>
        )}
        <Info text={info} />
        {decision && (
          <button type="button" className="sb-action is-question" onClick={() => onOpenDecision(decision.id)} title="Decide" aria-label={`Decide on ${name}`}>
            ?
          </button>
        )}
      </span>
      <div className="pp-bars">
        <RequiredBar days={blocks} label={`${name}, all pumps`} quiet={!limiting} />
      </div>
    </>
  );
}

function PumpDetails({ detail }: { detail: PumpDetail }) {
  return (
    <table className="data-table pp-details">
      <thead>
        <tr>
          <th scope="col">Part</th>
          <th scope="col">Usable</th>
          <th scope="col">Deliveries</th>
          <th scope="col">Notes</th>
        </tr>
      </thead>
      <tbody>
        {detail.parts.map((p) => (
          <tr key={p.materialId}>
            <td>
              {partName(p.materialId, p.name)} <span className="part-id">{shortPart(p.materialId)}</span>
            </td>
            <td>
              <SourceLink ids={p.stockEvidenceIds} title={`${p.name}: stock`} label={formatNumber(p.usableStock)} />
            </td>
            <td>
              {p.deliveries
                .filter((d) => d.day)
                .map((d) => (
                  <span key={d.shipmentId} className="pp-del">
                    <SourceLink ids={d.evidenceIds} title={d.shipmentId} label={`${shortShip(d.shipmentId)} ${formatNumber(d.qty)} ${formatDayShort(d.day)}${d.certain ? '' : ' ?'}`} />
                  </span>
                ))}
            </td>
            <td>
              {p.notes.map((n) => (
                <span key={n.text} className="pp-del" title={n.text}>
                  <SourceLink ids={n.evidenceIds} title={n.text} label={n.kind === 'failed_lot' ? 'Failed lot' : n.kind === 'ecn' ? n.text.split(':')[0] : 'Note'} />
                </span>
              ))}
            </td>
          </tr>
        ))}
        {detail.notes.map((n) => (
          <tr key={n.text}>
            <td>
              {n.materialId} <span className="muted">left out</span>
            </td>
            <td colSpan={2} className="muted small">
              {n.text}
            </td>
            <td>
              <SourceLink ids={n.evidenceIds} title={n.text} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function AllocationCard({ decision, previewed, onPreview, onClose }: { decision: AllocationDecision; previewed: string | null; onPreview: (option: string) => void; onClose: () => void }) {
  const ref = useRef<HTMLElement>(null);
  const recommended = decision.options.find((o) => o.recommended) ?? decision.options[0];
  const [choice, setChoice] = useState<string>(previewed ?? recommended.id);
  useEffect(() => {
    ref.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    ref.current?.focus({ preventScroll: true });
  }, []);
  const picked = decision.options.find((o) => o.id === choice) ?? recommended;
  return (
    <section ref={ref} tabIndex={-1} className="panel pp-decision" aria-labelledby={`${decision.id}-title`}>
      <header className="card-head">
        <h3 id={`${decision.id}-title`}>
          {partName(decision.materialId, decision.materialName)} {shortPart(decision.materialId)} · {formatDayShort(decision.day)}
        </h3>
        <Info text={`${decision.headline.replace(decision.day, formatDayShort(decision.day))}\n${decision.reason}`} />
        <SourceLink ids={decision.evidenceIds} title="Stock and the delivery this depends on" />
        <Badge tone="warn">by {formatDayShort(decision.decideBy)}</Badge>
        <button type="button" className="link-btn pp-close" onClick={onClose} aria-label="Close the decision">
          ✕
        </button>
      </header>
      <div className="pp-options" role="radiogroup" aria-label="Who is served first">
        {decision.options.map((o) => (
          <label key={o.id} className={`pp-option${choice === o.id ? ' is-on' : ''}`}>
            <input type="radio" name={decision.id} value={o.id} checked={choice === o.id} onChange={() => setChoice(o.id)} />
            <strong>{o.label}</strong>
            {o.recommended && (
              <span className="pp-rec" title={decision.reason}>
                ★
              </span>
            )}
            <span className="pp-units">
              {o.order.map((p) => (
                <span key={p} className={o.certainUnits[p] < (decision.need[p] ?? 0) ? 'is-warn' : 'is-ok'}>
                  {p.replace('FG-', '')} {formatNumber(o.certainUnits[p])}
                </span>
              ))}
            </span>
          </label>
        ))}
      </div>
      <div className="actions">
        <button type="button" className="btn primary pp-cta" onClick={() => onPreview(picked.id)} disabled={previewed === picked.id}>
          {previewed === picked.id ? `Showing ${picked.label}` : `Preview ${picked.label}`}
        </button>
        <button type="button" className="btn" disabled title="Saving an allocation comes after checkpoint D">
          Approve
        </button>
      </div>
    </section>
  );
}
