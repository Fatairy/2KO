import { useEffect, useMemo, useRef, useState } from 'react';
import { pumpsApi, type AllocationDecision, type CaseList, type PumpDetail, type PumpPart, type PumpSummary } from './api';
import { Badge, SourceLink, SourcesProvider } from './components';
import { errorText, formatDayShort, formatNumber, partName } from './format';
import { RequiredBar } from './timeline/SupplyBar';

// Pumps (design/ux v9): one pump at a time. One number: pumps we can build for sure over the horizon, against
// the plan. Under it the runway: the pump's own bar (it runs each day only as far as its scarcest part allows),
// then its parts, the one that stops it first. A shared part that cannot cover every pump opens a decision.

const caseHref = (id: string) => `#/cases/${encodeURIComponent(id)}`;
const shortPart = (m: string) => m.replace('CMP-ECP-', '');
const shortShip = (s: string) => s.replace('SHP-2026-', 'SHP-');

function caseIdFor(list: CaseList | null, materialId: string): string | null {
  return list?.cases.find((c) => c.materialId === materialId)?.id ?? null;
}

function verdict(p: PumpSummary): string {
  if (!p.firstOpenDay) return 'Runs every day on certain supply';
  const through = p.certainThrough ? `Runs to ${formatDayShort(p.certainThrough)} for sure · ` : '';
  const what = p.firstOpenState === 'short' ? 'short' : `depends on ${p.dependsOn.map(shortShip).join(', ') || 'an unconfirmed delivery'}`;
  return `${through}${formatDayShort(p.firstOpenDay)} ${what}${p.firstOpenPart ? ` (${shortPart(p.firstOpenPart)})` : ''}`;
}

function usePumpList(): { pumps: PumpSummary[] | null; error: string | null } {
  const [pumps, setPumps] = useState<PumpSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    pumpsApi
      .list()
      .then((p) => live && (setPumps(p), setError(null)))
      .catch((err) => live && setError(errorText(err)));
    return () => {
      live = false;
    };
  }, []);
  return { pumps, error };
}

/** Raj's home card: each pump's number for sure, and the day it stops being certain. */
export function PumpsHomeCard() {
  const { pumps, error } = usePumpList();
  return (
    <section className="panel home-card" aria-label="Pumps">
      <header className="panel-head">
        <h2>Pumps we can build for sure</h2>
        <a href="#/pumps" className="small">
          Open Pumps
        </a>
      </header>
      <div className="home-body">
        {error && <p className="home-empty muted">{error}</p>}
        {!pumps && !error && <p className="home-empty muted">Loading…</p>}
        {pumps && (
          <ul className="home-list">
            {pumps.map((p) => (
              <li key={p.productId}>
                <a className="home-row" href="#/pumps">
                  <span className="queue-row">
                    <span className="queue-name">{p.shortName}</span>
                    <span className={`queue-figure${p.firstOpenDay ? ' is-warn' : ''}`}>
                      {formatNumber(p.certainUnits)} / {formatNumber(p.planUnits)}
                    </span>
                  </span>
                  <span className="muted small">{verdict(p)}</span>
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
  const [detail, setDetail] = useState<PumpDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  // Allocation previews: decision id -> chosen option id. Nothing is written (no write-back in checkpoint D).
  const [preview, setPreview] = useState<Record<string, string>>({});
  const [openDecision, setOpenDecision] = useState<string | null>(null);

  const current = selected ?? pumps?.[0]?.productId ?? null;
  const allocate = useMemo(() => {
    if (!detail) return undefined;
    const d = detail.decisions.find((x) => preview[x.id]);
    const opt = d?.options.find((o) => o.id === preview[d.id]);
    return d && opt ? `${d.materialId}:${opt.order.join(',')}` : undefined;
  }, [detail, preview]);

  useEffect(() => {
    if (!current) return;
    let live = true;
    pumpsApi
      .get(current, allocate)
      .then((d) => live && (setDetail(d), setDetailError(null)))
      .catch((err) => live && setDetailError(errorText(err)));
    return () => {
      live = false;
    };
  }, [current, allocate]);

  const evidence = useMemo(() => new Map((detail?.evidence ?? []).map((e) => [e.id, e])), [detail]);

  return (
    <>
      <header className="page-head">
        <h1>Pumps</h1>
        <p className="muted">How many of each pump we can build for sure, day by day, and the part that stops it.</p>
      </header>
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
      {!pumps && !error && (
        <p className="muted" role="status">
          Loading…
        </p>
      )}
      {pumps && (
        <div className="pp-cards" role="group" aria-label="Pump">
          {pumps.map((p) => (
            <button
              key={p.productId}
              type="button"
              className="pp-card"
              aria-pressed={p.productId === current}
              onClick={() => {
                setSelected(p.productId);
                setOpenDecision(null);
              }}
            >
              <span className="pp-card-name">{p.shortName}</span>
              <span className="pp-card-figure">
                {formatNumber(p.certainUnits)} <span className="muted">of {formatNumber(p.planUnits)} for sure</span>
              </span>
              <span className={`pp-card-line${p.firstOpenDay ? ' is-warn' : ' is-ok'}`}>{verdict(p)}</span>
            </button>
          ))}
        </div>
      )}
      {detailError && (
        <div className="notice notice-error" role="alert">
          {detailError}
        </div>
      )}
      {detail && detail.productId === current && (
        <SourcesProvider evidence={evidence}>
          <PumpRunway detail={detail} list={list} onOpenDecision={setOpenDecision} />
          {detail.decisions.map((d) => (
            <AllocationCard
              key={d.id}
              decision={d}
              open={openDecision === d.id}
              previewed={preview[d.id] ?? null}
              onPreview={(opt) => setPreview((p) => ({ ...p, [d.id]: opt }))}
              onClear={() =>
                setPreview((p) => {
                  const next = { ...p };
                  delete next[d.id];
                  return next;
                })
              }
            />
          ))}
        </SourcesProvider>
      )}
    </>
  );
}

function PumpRunway({ detail, list, onOpenDecision }: { detail: PumpDetail; list: CaseList | null; onOpenDecision: (id: string) => void }) {
  const [showAll, setShowAll] = useState(false);
  const days = detail.days;
  const first = days[0]?.day;
  const last = days[days.length - 1]?.day;
  const stops = (p: PumpPart) => p.days.some((d) => d.state !== 'certain');
  const shown = showAll ? detail.parts : detail.parts.filter(stops);
  const folded = detail.parts.length - detail.parts.filter(stops).length;
  const info = `Plan ${formatNumber(detail.perDay)} a day (${formatNumber(detail.planWeek)} in week 51). ${formatNumber(detail.finishedStock)} finished in stock. ${formatNumber(detail.canBuild)} can be built from stock alone (limit: ${shortPart(detail.limitingPart)}).`;
  return (
    <section className="panel pp-runway" aria-labelledby="pp-title">
      <header className="pp-head">
        <h2 id="pp-title">
          <span className="pp-big">{formatNumber(detail.certainUnits)}</span> of {formatNumber(detail.planUnits)} {detail.shortName} for sure, {formatDayShort(first)} to {formatDayShort(last)}
        </h2>
        <span className="pp-info" tabIndex={0} title={info} aria-label={info}>
          i
        </span>
        <SourceLink ids={detail.evidenceIds} title={`${detail.shortName}: plan, bill of materials and finished stock`} />
      </header>

      <div className="pp-grid" style={{ gridTemplateColumns: `minmax(14rem, 18rem) repeat(${days.length}, minmax(0, 1fr))` }}>
        <span />
        {days.map((d) => (
          <span key={d.day} className="sb-dayname">
            {formatDayShort(d.day).replace(/ [A-Z][a-z]{2}$/, '')}
          </span>
        ))}

        <div className="pp-label pp-pump">
          <strong>{detail.shortName}</strong>
          <span className="muted small">{formatNumber(detail.perDay)} a day · needs all {detail.parts.length} parts</span>
        </div>
        {days.map((d) => (
          <span
            key={d.day}
            className={`pp-day sb-block is-${d.state}`}
            title={`${formatDayShort(d.day)}: ${formatNumber(d.buildable)} of ${formatNumber(d.plan)} for sure${d.limitingPart ? `, limited by ${shortPart(d.limitingPart)}` : ''}${d.dependsOn.length ? `; the rest needs ${d.dependsOn.map(shortShip).join(', ')}` : ''}`}
          >
            {d.state !== 'certain' ? formatNumber(d.buildable) : ''}
            <span className="sr-only">
              {formatDayShort(d.day)}: {formatNumber(d.buildable)} of {formatNumber(d.plan)} for sure
            </span>
          </span>
        ))}

        {shown.map((p) => (
          <PartRow key={p.materialId} part={p} detail={detail} list={list} onOpenDecision={onOpenDecision} />
        ))}
      </div>
      {folded > 0 && (
        <button type="button" className="link-btn pp-fold" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
          {showAll ? 'Show only the parts that stop the pump' : `+${folded} parts certain to ${formatDayShort(last)}`}
        </button>
      )}
      {detail.notes.map((n) => (
        <p key={n.text} className="muted small pp-note">
          {n.text} <SourceLink ids={n.evidenceIds} title={n.materialId ?? 'Note'} />
        </p>
      ))}
    </section>
  );
}

function PartRow({ part, detail, list, onOpenDecision }: { part: PumpPart; detail: PumpDetail; list: CaseList | null; onOpenDecision: (id: string) => void }) {
  const caseId = caseIdFor(list, part.materialId);
  const decision = detail.decisions.find((d) => d.materialId === part.materialId);
  const limiting = detail.days.some((d) => d.limitingPart === part.materialId);
  const name = partName(part.materialId, part.name);
  const held = part.bookStock - part.usableStock;
  return (
    <>
      <div className={`pp-label${limiting ? ' is-limiting' : ''}`}>
        <span>
          {caseId ? <a href={caseHref(caseId)}>{name}</a> : name} <span className="part-id">{shortPart(part.materialId)}</span>
          {part.qtyPer > 1 && <span className="muted small"> ×{part.qtyPer}</span>}
          {decision && (
            <button type="button" className="sb-action-btn" onClick={() => onOpenDecision(decision.id)} aria-label={`Open the decision on ${name}`}>
              <span className="sb-action is-question">?</span>
            </button>
          )}
        </span>
        <span className="muted small">
          {formatNumber(part.usableStock)} usable{held > 0 ? ` (SAP ${formatNumber(part.bookStock)})` : ''} · {part.daysOfCover} days
          {part.sharedWith.length > 0 && <span className="pp-shared"> · shared with {part.sharedWith.map((p) => p.replace('FG-', '')).join(', ')}</span>}{' '}
          <SourceLink ids={part.stockEvidenceIds} title={`${name}: stock`} />
        </span>
        {part.notes.map((n) => (
          <span key={n.text} className="small pp-part-note" title={n.text}>
            {n.kind === 'failed_lot' ? 'Failed lot not counted' : n.kind === 'ecn' ? n.text.split(':')[0] : 'Note'} <SourceLink ids={n.evidenceIds} title={n.text} />
          </span>
        ))}
      </div>
      <div className="pp-part-bar" style={{ gridColumn: `2 / span ${detail.days.length}` }}>
        <RequiredBar
          days={part.days.map((d) => ({
            day: d.day,
            state: d.state,
            note:
              d.state === 'certain'
                ? `${formatNumber(d.demand)} needed by all pumps`
                : `${formatNumber(d.certain)} of ${formatNumber(d.demand)} certain${part.deliveries.some((x) => !x.certain && x.day && x.day <= d.day) ? `; needs ${part.deliveries.filter((x) => !x.certain && x.day && x.day <= d.day).map((x) => shortShip(x.shipmentId)).join(', ')}` : ''}`,
          }))}
          label={`${name}, every pump that uses it`}
          quiet={!limiting}
        />
      </div>
    </>
  );
}

function AllocationCard({
  decision,
  open,
  previewed,
  onPreview,
  onClear,
}: {
  decision: AllocationDecision;
  open: boolean;
  previewed: string | null;
  onPreview: (option: string) => void;
  onClear: () => void;
}) {
  const ref = useRef<HTMLElement>(null);
  const recommended = decision.options.find((o) => o.recommended) ?? decision.options[0];
  const [choice, setChoice] = useState<string>(previewed ?? recommended.id);
  useEffect(() => {
    if (open && ref.current) {
      ref.current.scrollIntoView({ block: 'center', behavior: 'smooth' });
      ref.current.focus({ preventScroll: true });
    }
  }, [open]);
  const picked = decision.options.find((o) => o.id === (previewed ?? choice));
  return (
    <section ref={ref} tabIndex={-1} className={`panel conflict pp-decision${open ? ' is-open' : ''}`} aria-labelledby={`${decision.id}-title`}>
      <header className="card-head">
        <h3 id={`${decision.id}-title`}>
          {partName(decision.materialId, decision.materialName)} {shortPart(decision.materialId)}: who gets it on {formatDayShort(decision.day)}?
        </h3>
        <Badge tone="warn">Decide by {formatDayShort(decision.decideBy)}</Badge>
      </header>
      <p>{decision.headline.replace(decision.day, formatDayShort(decision.day))}</p>
      <fieldset className="choice-group">
        <legend>Which pump is served first?</legend>
        {decision.options.map((o) => (
          <div className="choice" key={o.id}>
            <input id={`${decision.id}-${o.id}`} type="radio" name={decision.id} value={o.id} checked={(previewed ?? choice) === o.id} onChange={() => setChoice(o.id)} />
            <label htmlFor={`${decision.id}-${o.id}`}>
              <strong>{o.label}</strong>
              {o.recommended && <Badge tone="ok">Recommended</Badge>} <span className="muted small">{o.effect}</span>
            </label>
          </div>
        ))}
      </fieldset>
      {picked && <p className="pp-effect">After approving: {picked.effect}. The rest waits for {decision.dependsOn.map(shortShip).join(', ') || 'a new delivery'}.</p>}
      <p className="muted small">
        Why recommended: {decision.reason} <SourceLink ids={decision.evidenceIds} title="Stock and the delivery this depends on" label="Sources" />
      </p>
      <div className="actions">
        {previewed ? (
          <button type="button" className="btn" onClick={onClear}>
            Clear the preview
          </button>
        ) : (
          <button type="button" className="btn primary" onClick={() => onPreview(choice)}>
            Preview on the runway
          </button>
        )}
        <button type="button" className="btn" disabled title="Saving the allocation comes after checkpoint D">
          Approve
        </button>
      </div>
      <p className="muted small">{previewed ? 'Preview only: the runway above shows this choice. Nothing is saved.' : 'Approving is not connected yet; the preview shows the effect.'}</p>
    </section>
  );
}
