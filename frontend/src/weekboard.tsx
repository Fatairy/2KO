import type { Forecast, ForecastDay } from './api';
import { SourceLink } from './components';
import { formatDayLong, formatDayShort, formatNumber } from './format';

// The week board: one column per working day. A column shows the stock left at the end of the day
// as a level, the closing number in words, and any shortfall below the baseline. The scale is shared
// by every board shown together so two boards can be compared by eye.

export function boardMax(...forecasts: (Forecast | null | undefined)[]): number {
  let max = 0;
  for (const f of forecasts) {
    if (!f) continue;
    for (const d of f.days) max = Math.max(max, d.closing, d.opening);
  }
  return max > 0 ? max : 1;
}

function arrivalsOn(forecast: Forecast, day: ForecastDay) {
  return forecast.creditedInstallments.filter((i) => i.status === 'credited' && i.creditedDate === day.date);
}

function dayName(date: string): { short: string; long: string } {
  const long = formatDayLong(date); // "Friday 18 Dec"
  const short = formatDayShort(date); // "Fri 18 Dec"
  return { short: short.replace(/ [A-Z][a-z]{2}$/, ''), long };
}

export function dayChanged(a: ForecastDay | undefined, b: ForecastDay | undefined): boolean {
  if (!a || !b) return false;
  return a.closing !== b.closing || a.unmet !== b.unmet;
}

interface WeekBoardProps {
  forecast: Forecast;
  max: number;
  /** Accessible name of the board, e.g. "With booked deliveries". */
  label: string;
  /** For the "after" board: the forecast it replaces, so changed days are marked in words. */
  against?: Forecast | null;
  /** Keeps the height of the "was" line so this board lines up with one that shows it. */
  reserveWas?: boolean;
  /** With `against`: draw the replaced level of each changed day as a dashed outline (one board, old state as a ghost). */
  ghost?: boolean;
  /** Days covered only if an unconfirmed delivery comes (from /api/supply): drawn hatched. */
  unconfirmedDays?: Set<string>;
}

export function WeekBoard({ forecast, max, label, against, reserveWas, ghost, unconfirmedDays }: WeekBoardProps) {
  const againstByDate = new Map((against?.days ?? []).map((d) => [d.date, d]));
  return (
    <ol className="board" aria-label={label}>
      {forecast.days.map((day) => {
        const names = dayName(day.date);
        const arrivals = arrivalsOn(forecast, day);
        const short = day.unmet > 0;
        const was = againstByDate.get(day.date);
        const changed = against ? dayChanged(was, day) : false;
        const unconfirmed = !short && (unconfirmedDays?.has(day.date) ?? false);
        const level = Math.max(0, Math.min(1, day.closing / max)) * 0.85;
        const gap = short ? Math.max(0.5, Math.min(0.9, (day.unmet / max) * 4)) : 0;
        return (
          <li key={day.date} className={`board-day${short ? ' is-short' : ''}${changed ? ' is-changed' : ''}${unconfirmed ? ' is-unconfirmed' : ''}`}>
            <p className="board-dayname">
              <span className="board-weekday">{names.short.split(' ')[0]}</span> <span className="board-date">{names.short.split(' ')[1]}</span>
            </p>
            <div className="board-arrival">
              {arrivals.length > 0 ? (
                <>
                  <span className="board-in">+{formatNumber(arrivals.reduce((n, i) => n + i.quantity, 0))}</span>
                  <span className="board-in-meta">
                    <span className="board-in-label">arrives</span>
                    <SourceLink ids={arrivals.flatMap((i) => i.evidenceIds)} title={`Arrival counted on ${names.long}`} />
                  </span>
                </>
              ) : (
                <span className="sr-only">No arrival counted</span>
              )}
            </div>
            <div className="board-level" aria-hidden="true">
              <div className="board-above">
                <div className="board-fill" style={{ height: `${level * 100}%` }} />
                {ghost && changed && was && (
                  <div className="board-ghost" style={{ height: `${Math.max(0.02, Math.min(1, was.closing / max) * 0.85) * 100}%` }} />
                )}
              </div>
              <div className="board-below">{short && <div className="board-gap" style={{ height: `${gap * 100}%` }} />}</div>
            </div>
            {short ? (
              <p className="board-figure board-figure-short">
                <span className="board-word">Short</span> <span className="board-num">{formatNumber(day.unmet)}</span>
              </p>
            ) : (
              <p className="board-figure">
                <span className="board-num">{formatNumber(day.closing)}</span> <span className="board-word board-word-quiet board-left">left</span>
              </p>
            )}
            <p className="board-small">uses {formatNumber(day.demand)}</p>
            {unconfirmed && <p className="board-small board-unconfirmed">only if an unconfirmed delivery comes</p>}
            {reserveWas && !against && (
              <p className="board-was" aria-hidden="true" style={{ visibility: 'hidden' }}>
                was 00,000
              </p>
            )}
            {changed && was && (
              <p className="board-was">
                was <s>{was.unmet > 0 ? `short ${formatNumber(was.unmet)}` : formatNumber(was.closing)}</s>
              </p>
            )}
            <span className="sr-only">
              {names.long}: {short ? `short ${formatNumber(day.unmet)} cartons` : `${formatNumber(day.closing)} left at the end of the day`}.
              {arrivals.length > 0 ? ` ${formatNumber(arrivals.reduce((n, i) => n + i.quantity, 0))} arrive.` : ''} Uses {formatNumber(day.demand)}, opens with {formatNumber(day.opening)}.
              {changed && was ? ` Was ${was.unmet > 0 ? `short ${formatNumber(was.unmet)}` : formatNumber(was.closing)}.` : ''}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** The queue row's five-day strip: one segment per production day, the short day in the shortage colour. */
export function QueueStrip({ forecast }: { forecast: Forecast }) {
  const short = forecast.days.filter((d) => d.unmet > 0);
  return (
    <span className="strip">
      <span className="strip-days" aria-hidden="true">
        {forecast.days.map((day) => (
          <span key={day.date} className={`strip-day${day.unmet > 0 ? ' is-short' : ''}`}>
            <i />
            <b>{dayName(day.date).short.split(' ')[0].slice(0, 1)}</b>
          </span>
        ))}
      </span>
      <span className="sr-only">
        {short.length === 0
          ? 'Covered every day this week.'
          : `Short on ${short.map((d) => `${dayName(d.date).long} by ${formatNumber(d.unmet)}`).join(', ')}.`}
      </span>
    </span>
  );
}

/** A compact board for the home list: the same bars at a smaller scale, weekday names, and the shortfall written under the short day. */
export function MiniBoard({ forecast, max, label }: { forecast: Forecast; max: number; label: string }) {
  return (
    <ol className="mini-board" aria-label={label}>
      {forecast.days.map((day) => {
        const short = day.unmet > 0;
        const names = dayName(day.date);
        return (
          <li key={day.date} className={short ? 'is-short' : undefined}>
            <div className="mini-level" aria-hidden="true">
              <div className="mini-fill" style={{ height: `${Math.max(0, Math.min(1, day.closing / max)) * 85}%` }} />
            </div>
            <span className="mini-day" aria-hidden="true">{names.short.split(' ')[0]}</span>
            {short && (
              <span className="mini-short" aria-hidden="true">
                Short {formatNumber(day.unmet)}
              </span>
            )}
            <span className="sr-only">
              {names.long}: {short ? `short ${formatNumber(day.unmet)}` : `${formatNumber(day.closing)} left`}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
