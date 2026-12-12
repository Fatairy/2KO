import { useId, useState } from 'react';
import type { Forecast, ForecastDay } from './api';
import { SourceLink } from './components';
import { formatDayLong, formatDayShort, formatNumber } from './format';
import './stockGraph.css';

// Negative values represent unmet demand for that day, not negative inventory.
const balance = (day: ForecastDay) => day.unmet > 0 ? -day.unmet : day.closing;
const outcome = (day: ForecastDay) => day.unmet > 0 ? `${formatNumber(day.unmet)} short` : `${formatNumber(day.closing)} left`;
const tickLabel = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

function scaleFor(days: ForecastDay[]) {
  const high = Math.max(0, ...days.map(balance));
  const low = Math.min(0, ...days.map(balance));
  const rough = Math.max(1, (high - low) / 5);
  const base = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map(n => n * base).find(n => Number.isInteger(n) && n >= rough) ?? base * 10;
  const top = high === low ? step : Math.ceil(high / step) * step;
  const bottom = Math.floor(low / step) * step;
  const ticks = Array.from({ length: Math.round((top - bottom) / step) + 1 }, (_, i) => top - i * step);
  return { ticks, y: (value: number) => 100 * (top - value) / (top - bottom) };
}

interface StockGraphProps {
  forecast: Forecast;
  comparison: Forecast | null;
  showingLate?: boolean;
  preview?: boolean;
  unconfirmedDays?: Set<string>;
}

export function StockGraph({ forecast, comparison, showingLate, preview, unconfirmedDays }: StockGraphProps) {
  const id = useId();
  const [selected, setSelected] = useState<string>();
  const { days } = forecast;
  if (!days.length) return <p className="muted">No daily stock data available.</p>;
  const active = days.find(d => d.date === selected) ?? days.find(d => d.date === forecast.firstShortDay)
    ?? (preview ? days[days.length - 1] : days.find(d => d.inbound > 0)) ?? days[0];
  const other = comparison?.days.find(d => d.date === active.date);
  const arrivals = forecast.creditedInstallments.filter(i => i.status === 'credited' && i.creditedDate === active.date);
  const arrivalIds = [...new Set([...arrivals.flatMap(i => i.evidenceIds), ...(active.receiptEvidenceIds ?? [])])];
  const { ticks, y } = scaleFor([...days, ...(comparison?.days ?? [])]);
  const zero = y(0);
  const x = (i: number) => (i + 0.5) * 100 / days.length;
  const line = days.map((d, i) => `${x(i)},${y(balance(d))}`).join(' ');
  const aligned = comparison && comparison.days.length === days.length && days.every((d, i) => comparison.days[i].date === d.date);
  const alternateLine = aligned && comparison.days.map((d, i) => `${x(i)},${y(balance(d))}`).join(' ');
  const booked = 'Booked deliveries';
  const late = 'If unconfirmed deliveries are late';
  const date = formatDayLong(active.date);
  return (
    <div className="stock-graph">
      <div className="stock-legend">
        <span>{preview ? 'Proposed forecast' : showingLate ? late : booked}</span>
        {aligned && <span className="stock-alternate">{preview ? 'Current forecast' : showingLate ? booked : late}</span>}
        {zero < 100 && <span className="stock-short">Shortfall</span>}
        {days.some(d => !d.unmet && unconfirmedDays?.has(d.date)) && <span className="stock-uncertain">Depends on unconfirmed supply</span>}
      </div>
      <div className="stock-plot" role="group" aria-label="Daily closing stock. Select a day for its breakdown.">
        {ticks.map(tick => (
          <div key={tick} className={`stock-gridline${tick === 0 ? ' baseline' : ''}`} style={{ top: `${y(tick)}%` }} aria-hidden="true">
            <span>{tickLabel.format(tick)}</span>
          </div>
        ))}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id={`${id}-fill`} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="100">
              <stop stopColor="var(--ocean)" stopOpacity=".32" />
              <stop offset={`${zero}%`} stopColor="var(--ocean)" stopOpacity=".035" />
              <stop offset={`${zero}%`} stopColor="var(--short)" stopOpacity=".08" />
              <stop offset="100%" stopColor="var(--short)" stopOpacity=".32" />
            </linearGradient>
            <clipPath id={`${id}-deficit`}><rect y={zero} width="100" height={100 - zero} /></clipPath>
          </defs>
          <polygon points={`${x(0)},${zero} ${line} ${x(days.length - 1)},${zero}`} fill={`url(#${id}-fill)`} />
          {alternateLine && (
            <>
              <polyline className="stock-dashed" points={alternateLine} />
              <polyline className="stock-dashed stock-deficit" points={alternateLine} clipPath={`url(#${id}-deficit)`} />
            </>
          )}
          <polyline points={line} />
          {zero < 100 && <polyline points={line} className="stock-deficit" clipPath={`url(#${id}-deficit)`} />}
        </svg>
        {days.map((day, i) => (
          <button key={day.date} type="button" className={day.unmet ? 'stock-short' : undefined}
            style={{ left: `${i * 100 / days.length}%`, width: `${100 / days.length}%` }}
            aria-pressed={day === active} aria-label={`${formatDayLong(day.date)}: ${outcome(day)}${!day.unmet && unconfirmedDays?.has(day.date) ? ', depends on unconfirmed supply' : ''}`}
            onClick={() => setSelected(day.date)}>
            <span className="stock-track">
              {aligned && comparison.days[i].unmet > 0 && !day.unmet && (
                <span className="stock-warning" style={{ top: `${y(balance(comparison.days[i]))}%` }}>
                  −{formatNumber(comparison.days[i].unmet)}
                </span>
              )}
              <span className={`stock-point${!day.unmet && unconfirmedDays?.has(day.date) ? ' stock-uncertain' : ''}`} style={{ top: `${y(balance(day))}%` }}>
                <strong>{day.unmet ? '−' : ''}{formatNumber(day.unmet || day.closing)}</strong>
              </span>
            </span>
            <span className="stock-date">{formatDayShort(day.date).split(' ').slice(0, 2).join(' ')}</span>
          </button>
        ))}
      </div>
      <div className="stock-breakdown" aria-live="polite" aria-atomic="true">
        <div className="stock-summary">
          <strong>{date}</strong>
          {other && <span className="muted">{preview ? 'Current' : showingLate ? 'Booked' : 'Late'}: {outcome(other)}</span>}
        </div>
        <div>Before arrivals<strong>{formatNumber(active.opening - active.inbound)}</strong>
          <SourceLink ids={forecast.stockEvidenceIds} title="Starting stock" label="Stock basis" />
        </div>
        <div>Arrivals<strong>{active.inbound > 0 && '+'}{formatNumber(active.inbound)}</strong>
          <SourceLink ids={arrivalIds} title={`Arrival counted on ${date}`} />
        </div>
        <div>Demand<strong>{formatNumber(active.demand)}</strong>
          <SourceLink ids={active.demandEvidenceIds?.length ? active.demandEvidenceIds : forecast.demandEvidenceIds} title={`Demand on ${date}`} />
        </div>
        <div className={active.unmet ? 'stock-short' : undefined}>{active.unmet ? 'Shortfall' : 'Closing stock'}
          <strong>{formatNumber(active.unmet || active.closing)}</strong>
        </div>
      </div>
    </div>
  );
}
