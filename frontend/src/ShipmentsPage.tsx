import { useMemo, useRef, useState } from 'react';
import { PageHead } from './PageHead';
import { ShipmentsSupply } from './timeline/SupplyWidget';
import type { CaseDetail, CaseList } from './api';
import { Badge, Field, SourceLink, SourcesProvider } from './components';
import { claimSourceLabel, claimStatusLabel, formatEta, formatNumber, formatStampShort, partName, poLabel, unitWord } from './format';
import { railShipmentIds, shipmentRail, ShipmentTimeline } from './rails';

const FILTERS = [
  { id: 'all', label: 'All shipments' },
  { id: 'disputed', label: 'Disputed' },
  { id: 'risk', label: 'Part at risk' },
] as const;

type ShipmentFilter = (typeof FILTERS)[number]['id'];
type ShipmentRow = ReturnType<typeof rowsFor>[number];

function rowsFor(list: CaseList | null, details: Map<string, CaseDetail>) {
  const rows = (list?.cases ?? []).flatMap(({ id }) => {
    const detail = details.get(id);
    if (!detail) return [];
    const part = partName(detail);
    const risksPart = detail.risk === 'shortage' || detail.risk === 'conditional';
    return railShipmentIds(detail).map((shipmentId) => {
      const rail = shipmentRail(detail, shipmentId);
      return {
        key: JSON.stringify([detail.id, shipmentId]),
        shipmentId,
        detail,
        part,
        risksPart,
        disputed: rail.conflicts.length > 0,
        rail,
      };
    });
  });
  return rows.sort((a, b) => Number(b.disputed) - Number(a.disputed) || Number(b.risksPart) - Number(a.risksPart));
}

export function ShipmentsPage({ list, listError, details, detailsLoaded }: {
  list: CaseList | null;
  listError: string | null;
  details: Map<string, CaseDetail>;
  detailsLoaded: boolean;
}) {
  const rows = useMemo(() => rowsFor(list, details), [list, details]);
  let content;
  if (rows.length > 0) {
    content = <ShipmentWorkspace rows={rows} />;
  } else if (listError || (detailsLoaded && list && list.cases.length > 0 && details.size === 0)) {
    content = (
      <div className="panel empty" role="alert">
        <p className="empty-title">Couldn’t load shipments</p>
        <p className="muted">{listError ?? 'No part details are available.'} Reload the page to try again.</p>
      </div>
    );
  } else if (list?.cases.length === 0) {
    content = (
      <div className="panel empty">
        <p className="empty-title">No plant data yet</p>
        <p className="muted">Open <a href="#/parts">Parts</a> and reload plant data to see inbound shipments.</p>
      </div>
    );
  } else if (!detailsLoaded) {
    content = (
      <div className="panel empty" role="status">
        <p className="muted">Loading shipments…</p>
      </div>
    );
  } else {
    content = (
      <div className="panel empty">
        <p className="empty-title">No inbound shipments to show</p>
        <p className="muted">Shipments linked to open deliveries or source disputes appear here.</p>
      </div>
    );
  }

  return (
    <>
      <PageHead title="Shipments" lead="Track inbound deliveries, check dock dates and compare conflicting statuses." />
      <ShipmentsSupply details={details} />
      {content}
    </>
  );
}

function ShipmentWorkspace({ rows }: { rows: ShipmentRow[] }) {
  const [filter, setFilter] = useState<ShipmentFilter>('all');
  const [query, setQuery] = useState('');
  const [selectedKey, setSelectedKey] = useState('');
  const searchRef = useRef<HTMLInputElement>(null);
  const counts = { all: rows.length, disputed: rows.filter((row) => row.disputed).length, risk: rows.filter((row) => row.risksPart).length };

  const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const shown = rows.filter((row) => {
    if (filter === 'disputed' && !row.disputed) return false;
    if (filter === 'risk' && !row.risksPart) return false;
    if (terms.length === 0) return true;
    const orders = row.rail.allocations.map((a) => `${a.poLineId} ${poLabel(a.poLineId)}`);
    const searchable = [row.shipmentId, row.part, row.detail.materialId, ...orders].join(' ').toLowerCase();
    return terms.every((term) => searchable.includes(term));
  });
  const selected = shown.find((row) => row.key === selectedKey) ?? shown[0];

  return (
    <div className="panel shipment-workspace">
      <div className="shipment-toolbar">
        <div className="shipment-filters" role="group" aria-label="Filter shipments">
          {FILTERS.map(({ id, label }) => (
            <button key={id} type="button" className="btn shipment-filter" aria-pressed={filter === id} onClick={() => setFilter(id)}>
              {label} <span className="shipment-filter-count">{formatNumber(counts[id])}</span>
            </button>
          ))}
        </div>
        <label className="shipment-search">
          <span className="sr-only">Search by shipment, part or PO</span>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
            <circle cx="6.8" cy="6.8" r="4.1" /><path d="m10 10 3.3 3.3" />
          </svg>
          <input ref={searchRef} type="search" placeholder="Search shipment, part or PO" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
      </div>
      <p className="sr-only" role="status">{formatNumber(shown.length)} of {formatNumber(rows.length)} results</p>
      {!selected ? (
        <div className="empty shipment-no-results">
          <p className="empty-title">No matching shipments</p>
          <p className="muted">Try another shipment ID, part or purchase order, or clear your filters.</p>
          <button type="button" className="btn" onClick={() => {
            setQuery('');
            setFilter('all');
            searchRef.current?.focus();
          }}>Clear filters</button>
        </div>
      ) : (
        <div className="shipment-content">
          <div className="shipment-picker">
            <div className="shipment-queue-head">
              <h2 id="shipment-queue-title">Inbound shipments</h2>
              <span className="muted small">{formatNumber(shown.length)} of {formatNumber(rows.length)}</span>
            </div>
            <div className="shipment-queue" role="radiogroup" aria-labelledby="shipment-queue-title">
              {shown.map((row) => (
                <label key={row.key} className="shipment-row">
                  <input className="sr-only" type="radio" name="shipment" aria-controls="shipment-detail" checked={row.key === selected.key} onChange={() => setSelectedKey(row.key)} />
                  <span className="shipment-row-title">
                    <strong>{row.shipmentId}</strong>
                    {row.disputed && <Badge tone="warn">Disputed</Badge>}
                    {!row.disputed && row.risksPart && (
                      row.detail.risk === 'shortage' ? <Badge tone="risk">Part short</Badge> : <Badge tone="warn">Part at risk</Badge>
                    )}
                  </span>
                  <span className="shipment-row-part">{row.part}</span>
                </label>
              ))}
            </div>
            <label className="shipment-select field-block">
              <span>Inbound shipments <span className="muted">· {formatNumber(shown.length)} of {formatNumber(rows.length)}</span></span>
              <select value={selected.key} onChange={(e) => setSelectedKey(e.target.value)}>
                {shown.map((row) => (
                  <option key={row.key} value={row.key}>{row.shipmentId} · {row.part}{row.disputed ? ' · Disputed' : ''}</option>
                ))}
              </select>
            </label>
          </div>
          <ShipmentDetail key={selected.key} row={selected} />
        </div>
      )}
    </div>
  );
}

function ShipmentDetail({ row }: { row: ShipmentRow }) {
  const { shipmentId, detail, part, rail, disputed } = row;
  const evidence = useMemo(() => new Map(detail.evidence.map((item) => [item.id, item])), [detail.evidence]);
  return (
    <section id="shipment-detail" className="shipment-detail" aria-labelledby="shipment-detail-title">
      <SourcesProvider evidence={evidence}>
        <div className="shipment-detail-body">
          <header className="shipment-detail-head">
            <div>
              <h2 id="shipment-detail-title">{shipmentId}</h2>
              <p>{part}{part !== detail.materialId && <span className="muted"> · {detail.materialId}</span>}</p>
            </div>
            <a className="btn" href={`#/${disputed ? 'actions' : 'cases'}/${encodeURIComponent(detail.id)}`}>
              {disputed ? 'Review in Parts' : 'Open in Parts'}
              <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 7h8m-3.2-3.2L10.5 7l-3.2 3.2" /></svg>
            </a>
          </header>

          <dl className="shipment-facts">
            <Field label="Purchase order">
              {rail.allocations.length === 0 ? 'No PO line on this part' : (
                <ul>
                  {rail.allocations.map((a) => (
                    <li key={a.id}>{poLabel(a.poLineId)} <span className="muted">· {formatNumber(a.quantity)} {unitWord(detail.materialId)}</span></li>
                  ))}
                </ul>
              )}
            </Field>
            <Field label="Plant dock ETA">
              {rail.dockEta ? <time dateTime={rail.dockEta}>{formatEta(rail.dockEta)}</time> : 'No dock date reported'}
            </Field>
          </dl>

          <div className="shipment-progress">
            <h3>Milestones</h3>
            <ShipmentTimeline id={shipmentId} steps={rail.timeline} />
          </div>

          {rail.conflicts.map((conflict) => (
            <div className="shipment-dispute" key={conflict.id}>
              <h3>Sources disagree</h3>
              <ul className="shipment-claims">
                {conflict.claims.map((claim) => (
                  <li key={claim.id}>
                    <span className="small">{claimSourceLabel(claim.source)}</span>
                    <strong>{claimStatusLabel(claim.status)}</strong>
                    <span className="muted small">{claim.observedAt ? `Observed ${formatStampShort(claim.observedAt)}` : 'Observation time unknown'}</span>
                    <SourceLink ids={claim.evidenceIds} title={`${shipmentId}: ${claimSourceLabel(claim.source)}`} />
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </SourcesProvider>
    </section>
  );
}
