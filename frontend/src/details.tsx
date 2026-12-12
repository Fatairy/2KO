import type { CaseDetail, Evidence } from './api';
import { Disclosure, EvidenceRefs, TableScroll, evidenceAnchor } from './components';
import {
  allocationStatusLabel,
  claimSourceLabel,
  claimStatusLabel,
  formatDayShort,
  formatEta,
  formatNumber,
  formatStampShort,
  milestoneTypeLabel,
  poLabel,
  unitWord,
} from './format';
import { boardMax, WeekBoard } from './weekboard';

/** The four collapsed disclosures under the steps. Everything a number is based on is reachable from here. */
export function Details({ detail, evidenceById }: { detail: CaseDetail; evidenceById: Map<string, Evidence> }) {
  const unit = unitWord(detail.materialId);
  return (
    <section className="details-group" aria-labelledby="details-title">
      <h2 id="details-title">Details</h2>

      <Disclosure title="Deliveries on order" hint={`${detail.allocations.length} on order`}>
        {detail.allocations.length === 0 ? (
          <p className="muted">No deliveries on order for this part.</p>
        ) : (
          <TableScroll label="Deliveries on order">
            <table className="data-table">
              <caption className="sr-only">Deliveries on order and whether they are counted</caption>
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Shipment</th>
                  <th scope="col" className="num">Quantity ({unit})</th>
                  <th scope="col">Counted?</th>
                  <th scope="col">Why</th>
                  <th scope="col">Arrives and counts on</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                {detail.allocations.map((a) => (
                  <tr key={a.id}>
                    <td>{poLabel(a.poLineId)}</td>
                    <td>{a.shipmentId ?? '-'}</td>
                    <td className="num">{formatNumber(a.quantity)}</td>
                    <td>{allocationStatusLabel(a.status)}</td>
                    <td>{a.reason}</td>
                    <td>
                      {a.installments.length === 0
                        ? 'Not in this week'
                        : a.installments.map((i) => (
                            <div key={i.id}>
                              {formatNumber(i.quantity)} docks {formatEta(i.dockEta)}
                              {i.creditedDate ? `, counts on ${formatDayShort(i.creditedDate)}` : ', not counted this week'}
                            </div>
                          ))}
                    </td>
                    <td>
                      <EvidenceRefs ids={a.evidenceIds} byId={evidenceById} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </Disclosure>

      <Disclosure title="Dates from each source" hint={`${detail.milestones.length} dates`}>
        {detail.milestones.length === 0 ? (
          <p className="muted">No dates for this part.</p>
        ) : (
          <TableScroll label="Dates from each source">
            <table className="data-table">
              <caption className="sr-only">Dates and statuses with the source that gave them</caption>
              <thead>
                <tr>
                  <th scope="col">What</th>
                  <th scope="col">Order</th>
                  <th scope="col">Shipment</th>
                  <th scope="col">Date</th>
                  <th scope="col" className="num">Quantity</th>
                  <th scope="col">Status</th>
                  <th scope="col">Given by</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                {detail.milestones.map((m) => (
                  <tr key={m.id}>
                    <td>{milestoneTypeLabel(m.type)}</td>
                    <td>{m.poLineId ? poLabel(m.poLineId) : 'Not tied to an order'}</td>
                    <td>{m.shipmentId ?? '-'}</td>
                    <td>
                      {m.date ? formatDayShort(m.date) : '-'}
                      {m.time ? `, ${m.time}` : ''}
                    </td>
                    <td className="num">{m.quantity === null ? '-' : formatNumber(m.quantity)}</td>
                    <td>{m.type === 'shipment_status' ? claimStatusLabel(m.status) : m.status}</td>
                    <td>
                      {claimSourceLabel(m.source)}
                      <div className="muted small">{m.observedAt ? `observed ${formatStampShort(m.observedAt)}` : 'observation time unknown'}</div>
                    </td>
                    <td>
                      <EvidenceRefs ids={m.evidenceIds} byId={evidenceById} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </Disclosure>

      <Disclosure title="Sources" hint={`${detail.evidence.length} entries`}>
        {detail.evidence.length === 0 ? (
          <p className="muted">No sources are linked to this part.</p>
        ) : (
          <ul className="evidence-list">
            {detail.evidence.map((e) => (
              <li key={e.id} id={evidenceAnchor(e.id)}>
                <p className="source-locator">{e.locator}</p>
                <p className="muted small">
                  {e.observedAt ? `Observed ${formatStampShort(e.observedAt)}` : 'Observation time unknown'}. Type: {e.sourceType}. Origin: {e.origin.replace(/_/g, ' ')}.
                </p>
                <blockquote className="excerpt">{e.excerpt}</blockquote>
              </li>
            ))}
          </ul>
        )}
      </Disclosure>

      <Disclosure title="History" hint={detail.events.length === 0 ? 'No decisions yet' : `${detail.events.length} ${detail.events.length === 1 ? 'decision' : 'decisions'}`}>
        {detail.events.length === 0 ? (
          <p className="muted">No decisions have been made on this part yet. Each decision will be listed here with who made it, when and why.</p>
        ) : (
          <TableScroll label="History">
            <table className="data-table">
              <caption className="sr-only">Decisions on this part</caption>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Decision</th>
                  <th scope="col">Who</th>
                  <th scope="col">Why</th>
                  <th scope="col">Forecast version</th>
                </tr>
              </thead>
              <tbody>
                {detail.events.map((e) => (
                  <tr key={e.id}>
                    <td>{formatStampShort(e.at)}</td>
                    <td>{e.type.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())}</td>
                    <td>{e.actor}</td>
                    <td>{e.reason}</td>
                    <td>
                      {e.beforeProjectionRevision !== null && e.beforeProjectionRevision === e.afterProjectionRevision
                        ? `${e.afterProjectionRevision}, unchanged`
                        : `${e.beforeProjectionRevision ?? '-'} to ${e.afterProjectionRevision ?? '-'}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
        {detail.priorWorking && detail.working && (
          <div className="history-boards">
            <h4>Forecast before the last accepted reply</h4>
            <WeekBoard forecast={detail.priorWorking} max={boardMax(detail.priorWorking, detail.working)} label="Forecast before the last accepted reply" />
          </div>
        )}
      </Disclosure>
    </section>
  );
}
