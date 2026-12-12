import { useLayoutEffect, useRef, useState } from 'react';
import { evidenceApi, useLoad } from '../api';
import { UiIcon } from '../icons';
import { fileName, Loading, Problem, quoteMissing, Warn } from '../parts';
import type { AdapterProps } from '../registry';

const SMALL = 7;
const N_LARGE = 25; // rows shown in the larger view

/** Excel column letters: 0 → A, 25 → Z, 26 → AA. */
export function columnLetter(i: number): string {
  let s = '';
  for (let n = i + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s;
  return s;
}

function columnIndex(header: string[], column: string | null | undefined): number {
  if (!column) return -1;
  const i = header.indexOf(column);
  if (i >= 0) return i;
  const lower = header.findIndex((h) => h.trim().toLowerCase() === column.trim().toLowerCase());
  if (lower >= 0) return lower;
  if (/^[A-Z]{1,3}$/.test(column)) return [...column].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1;
  return -1;
}

/**
 * A CSV or XLSX source drawn like Excel: column letters, row numbers as Excel shows them
 * (the header is row 1, or lower under a title), about seven rows around the cited one, and the sheet tab underneath.
 */
/** The column a claim was read from: the claim's own column, else a header that names its field or meaning. */
function claimColumn(header: string[], focus: AdapterProps['focus'], columns: Record<string, string> | undefined): number {
  if (!focus) return -1;
  const own = columns?.[focus.id] ?? (focus as { column?: string | null }).column;
  if (own) return columnIndex(header, own);
  const byField = columnIndex(header, focus.field);
  if (byField >= 0) return byField;
  const meaning = (focus.meaning ?? '').toLowerCase();
  if (!meaning) return -1;
  const hits = header.map((h, i) => [h.toLowerCase().replace(/_/g, ' ').trim(), i] as const).filter(([h]) => h.length > 2 && meaning.includes(h));
  hits.sort((a, b) => b[0].length - a[0].length);
  return hits.length ? hits[0][1] : -1;
}

export function SheetView({ record, focus, large = false }: AdapterProps) {
  const N = large ? N_LARGE : SMALL;
  const e = record.evidence;
  const loc = e.locator?.kind === 'table_row' ? e.locator : null;
  const missing = quoteMissing(e);
  const docId = record.document?.id ?? null;
  const target = loc?.row ?? 2;
  const [around, setAround] = useState(target);
  const data = useLoad(
    docId ? `${docId}|${loc?.sheet ?? ''}|${around}|${N}` : null,
    () => evidenceApi.rows(docId!, loc?.sheet, around, N),
    () => (docId ? evidenceApi.peekRows(docId, loc?.sheet, around, N) : undefined),
  );
  const scroller = useRef<HTMLDivElement>(null);
  const cell = useRef<HTMLTableCellElement>(null);

  useLayoutEffect(() => {
    const s = scroller.current;
    const c = cell.current;
    if (!s || !c) return;
    const frozen = 44 + ((s.querySelector('.ev-frozen') as HTMLElement | null)?.offsetWidth ?? 0);
    s.scrollLeft = Math.max(0, c.offsetLeft - frozen - (s.clientWidth - frozen) / 2 + c.offsetWidth / 2);
  }, [data.state]);

  if (!docId) return <Problem failure={{ kind: 'not_found' }} record={record} />;
  if (data.state === 'failed') return <Problem failure={data.failure} record={record} />;
  if (data.state === 'loading') return <Loading />;
  const { header, rows } = data.value;
  const total = data.value.total;
  // Row numbers are Excel's. The header is usually row 1; a sheet with a title above it has it lower.
  const headerRow = data.value.headerRow ?? 1;
  const firstData = headerRow + 1;
  const col = missing ? -1 : loc?.column ? columnIndex(header, loc.column) : claimColumn(header, focus, record.claimColumns);
  const width = Math.max(header.length, ...rows.map((r) => r.cells.length));
  const letters = Array.from({ length: width }, (_, i) => columnLetter(i));
  const shownTarget = rows.some((r) => r.row === target);
  const first = rows[0]?.row ?? firstData;
  const last = rows[rows.length - 1]?.row ?? firstData;
  const sheetName = data.value.sheet ?? loc?.sheet ?? fileName(e.file).replace(/\.[^.]+$/, '');
  const tabs = data.value.sheets?.length ? data.value.sheets : [sheetName];
  const lit = (row: number) => !missing && row === target;

  return (
    <div className="ev-sheet">
      {missing && <Warn detail="The row was not found again in the file, so nothing is lit. Check the claim.">Not found · review</Warn>}
      {!missing && around === target && !shownTarget && (
        <Warn tone="short" detail="This row number is not in the sheet any more. The file may have changed.">
          Row {target} gone
        </Warn>
      )}
      <div className="ev-tools">
        <div className="ev-tools-group" role="group" aria-label="Rows">
          <button type="button" className="ev-tool" onClick={() => setAround(Math.max(firstData, first - N + Math.floor(N / 2)))} disabled={first <= firstData} aria-label="Earlier rows" title="Earlier rows">
            ↑
          </button>
          <span className="ev-tool-value">
            {first}–{last}
            {total ? ` / ${total}` : ''}
          </span>
          <button type="button" className="ev-tool" onClick={() => setAround(last + Math.ceil(N / 2))} disabled={total !== undefined && last >= total} aria-label="Later rows" title="Later rows">
            ↓
          </button>
          {around !== target && !missing && (
            <button type="button" className="ev-tool" onClick={() => setAround(target)} aria-label={`Back to row ${target}`} title={`Back to row ${target}`}>
              <UiIcon name="back" />
            </button>
          )}
        </div>
      </div>
      <div className="ev-scroll ev-grid-scroll" ref={scroller} tabIndex={0} role="region" aria-label={`${sheetName}, rows ${first} to ${last}`}>
        <table className="ev-grid">
          <thead>
            <tr>
              <th className="ev-rn" aria-hidden="true" />
              {letters.map((l, i) => (
                <th key={l} className={`ev-colhead${i === col ? ' is-lit' : ''}${i === 0 ? ' ev-frozen' : ''}`} scope="col">
                  {l}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="ev-header-row">
              <th className="ev-rn" scope="row">
                {headerRow}
              </th>
              {letters.map((l, i) => (
                <td key={l} className={[i === col && 'is-lit-col', i === 0 && 'ev-frozen'].filter(Boolean).join(' ') || undefined}>
                  {header[i] ?? ''}
                </td>
              ))}
            </tr>
            {first > firstData && (
              <tr className="ev-gap" aria-hidden="true">
                <th className="ev-rn">⋮</th>
                <td colSpan={width} />
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.row} className={lit(r.row) ? 'is-lit' : undefined} aria-current={lit(r.row) ? 'true' : undefined}>
                <th className="ev-rn" scope="row">
                  {r.row}
                </th>
                {letters.map((l, i) => {
                  const hit = lit(r.row) && i === col;
                  return (
                    <td
                      key={l}
                      ref={hit ? cell : undefined}
                      className={[hit ? 'is-cell' : i === col && 'is-lit-col', i === 0 && 'ev-frozen'].filter(Boolean).join(' ') || undefined}
                    >
                      {hit ? <mark className="marker">{r.cells[i] ?? ''}</mark> : (r.cells[i] ?? '')}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="ev-tabs" aria-label="Sheets">
        {tabs.map((t) => (
          <span key={t} className={`ev-tab${t === sheetName ? ' is-active' : ''}`}>
            {t}
          </span>
        ))}
      </div>
    </div>
  );
}
