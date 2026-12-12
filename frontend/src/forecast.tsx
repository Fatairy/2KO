import type { Forecast, ForecastDay } from './api';
import { formatDay, formatEta, formatNumber, forecastPhaseLabel } from './format';
import { TableScroll, domId } from './components';

function dayNotes(day: ForecastDay, forecast: Forecast): string[] {
  const notes: string[] = [];
  if (forecast.firstShortDay !== null && day.date === forecast.firstShortDay) {
    notes.push('FIRST UNMET DAY');
  }
  if (day.phase === 'prior_projection') notes.push(forecastPhaseLabel(day.phase));
  for (const inst of forecast.creditedInstallments) {
    if (inst.creditedDate === day.date && inst.status === 'credited') {
      notes.push(`Credited ${formatNumber(inst.quantity)} (dock ${formatEta(inst.dockEta)})`);
    }
  }
  return notes;
}

/** One forecast: header facts, day table with the first unmet day marked in text, and installments. */
export function ForecastColumn({ forecast, title, unavailable }: { forecast: Forecast | null; title: string; unavailable?: string }) {
  if (!forecast) {
    return (
      <article className="forecast" aria-labelledby={domId('forecast', title)}>
        <h3 id={domId('forecast', title)}>{title}</h3>
        <p className="muted">{unavailable ?? 'Not available for this case.'}</p>
      </article>
    );
  }

  const beyond = forecast.creditedInstallments.filter((i) => i.status !== 'credited');
  const credited = forecast.creditedInstallments.filter((i) => i.status === 'credited');

  return (
    <article className="forecast" aria-labelledby={domId('forecast', title)}>
      <h3 id={domId('forecast', title)}>{title}</h3>
      <p className="forecast-label">{forecast.label}</p>
      <dl className="facts compact">
        <div>
          <dt>Forecast as of</dt>
          <dd>{formatEta(forecast.asOf)}</dd>
        </div>
        <div>
          <dt>First unmet day</dt>
          <dd>{forecast.firstShortDay ? formatDay(forecast.firstShortDay) : 'None in the active window'}</dd>
        </div>
        <div>
          <dt>Deficit in window</dt>
          <dd>{formatNumber(forecast.deficitUnits)} units</dd>
        </div>
        <div>
          <dt>Stock basis</dt>
          <dd>{forecast.stockBasis}</dd>
        </div>
      </dl>

      <TableScroll label={`${title} day table, scrolls sideways on narrow screens`}>
        <table className="day-table">
          <caption className="sr-only">{forecast.label}: daily stock</caption>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col" className="num">Opening</th>
              <th scope="col" className="num">Inbound</th>
              <th scope="col" className="num">Demand</th>
              <th scope="col" className="num">Closing</th>
              <th scope="col" className="num">Unmet</th>
              <th scope="col">Note</th>
            </tr>
          </thead>
          <tbody>
            {forecast.days.map((day) => {
              const first = forecast.firstShortDay !== null && day.date === forecast.firstShortDay;
              return (
                <tr key={day.date} className={first ? 'first-unmet' : undefined} aria-current={first ? 'true' : undefined}>
                  <th scope="row">{formatDay(day.date)}</th>
                  <td className="num">{formatNumber(day.opening)}</td>
                  <td className="num">{formatNumber(day.inbound)}</td>
                  <td className="num">{formatNumber(day.demand)}</td>
                  <td className="num">{formatNumber(day.closing)}</td>
                  <td className="num">{day.unmet > 0 ? formatNumber(day.unmet) : '0'}</td>
                  <td>{dayNotes(day, forecast).map((note) => (
                    <span key={note} className="note-chip">{note}</span>
                  ))}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableScroll>

      <h4>Dock receipts counted in this forecast</h4>
      {credited.length === 0 ? (
        <p className="muted">No receipts are credited inside the window.</p>
      ) : (
        <ul className="plain-list">
          {credited.map((i) => (
            <li key={i.id}>
              Credited {formatDay(i.creditedDate)}: {formatNumber(i.quantity)} units, dock {formatEta(i.dockEta)}. {i.reason}
            </li>
          ))}
        </ul>
      )}
      {beyond.length > 0 && (
        <>
          <h4>Outside this window or not credited</h4>
          <ul className="plain-list">
            {beyond.map((i) => (
              <li key={i.id}>
                <span className="badge badge-neutral">{i.status}</span> {formatNumber(i.quantity)} units, dock {formatEta(i.dockEta)}
                {i.creditedDate ? `, credited ${formatDay(i.creditedDate)}` : ', no credited date in this window'}. {i.reason}
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}

/** Before/after view for a reviewed preview: current working projection next to the preview forecast. */
export function PreviewComparison({ before, after }: { before: Forecast | null; after: Forecast | null }) {
  if (!before || !after) {
    return <p className="muted">No comparable working projection is available for this preview.</p>;
  }
  const afterByDate = new Map(after.days.map((d) => [d.date, d]));
  const dates = before.days.map((d) => d.date);
  const summary = (f: Forecast) =>
    f.firstShortDay ? `first unmet day ${formatDay(f.firstShortDay)}, deficit ${formatNumber(f.deficitUnits)} units` : `no unmet day, deficit ${formatNumber(f.deficitUnits)} units`;

  return (
    <div className="compare">
      <p>
        <strong>Now:</strong> {summary(before)}. <strong>After this preview:</strong> {summary(after)}.
      </p>
      <TableScroll label="Before and after preview, scrolls sideways on narrow screens">
        <table className="day-table">
          <caption className="sr-only">Working projection before and after this preview</caption>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col" className="num">Closing now</th>
              <th scope="col" className="num">Closing after preview</th>
              <th scope="col" className="num">Unmet now</th>
              <th scope="col" className="num">Unmet after preview</th>
            </tr>
          </thead>
          <tbody>
            {dates.map((date) => {
              const b = before.days.find((d) => d.date === date);
              const a = afterByDate.get(date);
              return (
                <tr key={date}>
                  <th scope="row">{formatDay(date)}</th>
                  <td className="num">{formatNumber(b?.closing)}</td>
                  <td className="num">{formatNumber(a?.closing)}</td>
                  <td className="num">{formatNumber(b?.unmet ?? 0)}</td>
                  <td className="num">{formatNumber(a?.unmet ?? 0)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableScroll>
    </div>
  );
}
