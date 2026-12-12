import { useEffect, useState } from 'react';
import { pumpsApi, type PumpDetail, type PumpSummary } from './api';
import { SourceLink } from './components';
import { errorText, formatDayShort, formatNumber, partName } from './format';

const shortPart = (m: string) => m.replace('CMP-ECP-', '');
const shortShip = (s: string) => s.replace('SHP-2026-', 'SHP-');

function verdict(p: PumpSummary): string {
  if (!p.firstOpenDay) return 'Certain every day';
  const through = p.certainThrough ? `Certain to ${formatDayShort(p.certainThrough)}; ` : '';
  const what = p.firstOpenState === 'short' ? 'short' : `needs ${p.dependsOn.map(shortShip).join(', ') || 'an unconfirmed delivery'}`;
  return `${through}${formatDayShort(p.firstOpenDay)} ${what}`;
}

export function PumpsHomeCard() {
  const [pumps, setPumps] = useState<PumpSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    pumpsApi.list().then(rows => { if (live) setPumps(rows); }, err => { if (live) setError(errorText(err)); });
    return () => { live = false; };
  }, []);
  return (
    <section className="panel home-card" aria-label="Pumps">
      <header className="panel-head">
        <h2>Pumps for sure</h2>
        <a href="#/pumps" className="small">Open Pumps</a>
      </header>
      <div className="home-body">
        {error && <p className="home-empty muted">{error}</p>}
        <ul className="home-list">
          {pumps.map(p => (
            <li key={p.productId}>
              <a className="home-row home-row-inline" href={`#/pumps?pump=${encodeURIComponent(p.productId)}`} title={verdict(p)}>
                <span>{p.shortName} <span className="part-id">{shortPart(p.firstOpenPart ?? p.limitingPart)}</span></span>
                <span className={`queue-figure${p.firstOpenDay ? ' is-warn' : ' is-ok'}`}>
                  {formatNumber(p.certainUnits)} / {formatNumber(p.planUnits)}
                </span>
              </a>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function PumpDetails({ detail }: { detail: PumpDetail }) {
  return (
    <table className="data-table pp-details">
      <thead>
        <tr>
          <th scope="col">Part</th>
          <th scope="col">Usable</th>
          <th scope="col">Days on stock</th>
          <th scope="col">Deliveries</th>
          <th scope="col">Notes</th>
        </tr>
      </thead>
      <tbody>
        {detail.parts.map(p => (
          <tr key={p.materialId}>
            <td>{partName(p.materialId, p.name)} <span className="part-id">{shortPart(p.materialId)}</span></td>
            <td><SourceLink ids={p.stockEvidenceIds} title={`${p.name}: stock`} label={formatNumber(p.usableStock)} /></td>
            <td>{p.daysOfCover?.toFixed(1) ?? '—'}</td>
            <td>
              {p.deliveries.filter(d => d.day).map(d => (
                <span key={d.shipmentId} className="pp-del">
                  <SourceLink ids={d.evidenceIds} title={d.shipmentId} label={`${shortShip(d.shipmentId)} ${formatNumber(d.qty)} ${formatDayShort(d.day)}${d.certain ? '' : ' ?'}`} />
                </span>
              ))}
            </td>
            <td>
              {p.notes.map(n => (
                <span key={n.text} className="pp-del" title={n.text}>
                  <SourceLink ids={n.evidenceIds} title={n.text} label={n.kind === 'failed_lot' ? 'Failed lot' : n.kind === 'ecn' ? n.text.split(':')[0] : 'Note'} />
                </span>
              ))}
            </td>
          </tr>
        ))}
        {detail.notes.map(n => (
          <tr key={n.text}>
            <td>{n.materialId} <span className="muted">left out</span></td>
            <td colSpan={3} className="muted small">{n.text}</td>
            <td><SourceLink ids={n.evidenceIds} title={n.text} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
