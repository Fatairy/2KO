import type { CaseDetail, CaseSummary, Forecast } from './api';
import { dayStateWords, formatDayLong, formatDayShort, formatNumber, unitWord } from './format';

/** Quantity that the booked-deliveries forecast counts but the late forecast does not. */
export function lateQuantity(working: Forecast | null, comparison: Forecast | null): { quantity: number; dockDay: string | null; count: number } {
  if (!working) return { quantity: 0, dockDay: null, count: 0 };
  const inComparison = new Set((comparison?.creditedInstallments ?? []).filter((i) => i.status === 'credited').map((i) => i.id));
  const late = working.creditedInstallments.filter((i) => i.status === 'credited' && !inComparison.has(i.id));
  return {
    quantity: late.reduce((n, i) => n + i.quantity, 0),
    dockDay: late.length === 1 ? late[0].dockEta : null,
    count: late.length,
  };
}

/** One sentence that says which day goes short, by how much, and on what condition. */
export function riskSentence(c: CaseSummary, detail?: CaseDetail | null): string {
  const unit = unitWord(c.materialId);
  const last = detail?.working?.days[detail.working.days.length - 1];
  switch (c.risk) {
    case 'unavailable':
      return `No forecast is possible${c.unavailableReason ? `: ${c.unavailableReason}` : ''}.`;
    case 'shortage':
      return `Short ${formatNumber(c.deficitUnits)} on ${formatDayLong(c.firstShortDay)}.`;
    case 'conditional': {
      const base = `Short ${formatNumber(c.deficitUnits)} on ${formatDayLong(c.firstShortDay)}`;
      if (!detail) return `${base} if the booked delivery is late.`;
      const late = lateQuantity(detail.working, detail.comparison);
      if (late.quantity > 0 && late.count === 1) {
        return `${base} if the ${formatNumber(late.quantity)} ${unit} booked for ${late.dockDay ? formatDayShort(late.dockDay) : 'this week'} are late.`;
      }
      return `${base} if the booked deliveries are late.`;
    }
    default:
      return last ? `Covered all week. ${formatDayLong(last.date)} closes with ${dayStateWords(last).replace(' left', '')} ${unit} left.` : 'Covered all week.';
  }
}
