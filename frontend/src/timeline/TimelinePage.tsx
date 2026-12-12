import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import './timelineMain.css';
import {
  ApiError,
  pumpsApi,
  type AllocationDecision,
  type CaseList,
  type ClaimConflict,
  type DayState,
  type Delivery,
  type Evidence,
  type PartSupply,
  type PumpDetail,
  type PumpSummary,
} from '../api';
import { Disclosure, EvidencePage, MailIcon, SourcesProvider, useSources, type MailState } from '../components';
import { PumpDetails } from '../PumpsPage';
import { EvidenceViewer } from '../evidence/EvidenceViewer';
import { describeError } from '../format';
import { loopApi, type LoopCase, type LoopCaseSummary, type MailStateInfo } from '../loopApi';
import { decideConflict, isOpen, shortName, useClaimConflicts } from '../claimConflicts';
import { SourceIcon, SupplyLegend } from './SupplyBar';

// The shortage timeline (design/ux v13, Karim: "this is the main feature"). On top, the pump runway: how many
// pumps are certain this week and which parts stop it. Below, one row per part over the days: past days done,
// a ✓ for every certain day, and a pin on the exact day a problem starts. A pin opens the problem with one big
// action; one click drafts the supplier email, a second sends it (a real email in live mode, simulated otherwise). The pin then carries
// the mail state: sent and waiting, reminder due, or the reply with the update to accept.
// Every number comes from the API; anything missing is marked, never filled in.

/* ------------------------------------------------------------------ dates and numbers */

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const at = (iso: string) => new Date(`${iso.slice(0, 10)}T12:00:00Z`);
const iso = (d: Date) => d.toISOString().slice(0, 10);
const addDays = (s: string, n: number) => iso(new Date(at(s).getTime() + n * 864e5));
const diffDays = (a: string, b: string) => Math.round((at(b).getTime() - at(a).getTime()) / 864e5);
const dayLabel = (s: string) => `${DOW[at(s).getUTCDay()]} ${at(s).getUTCDate()}`;
const dateLabel = (s: string) => `${at(s).getUTCDate()} ${MON[at(s).getUTCMonth()]}`;
const isWeekend = (s: string) => [0, 6].includes(at(s).getUTCDay());
const fmt = (n: number) => n.toLocaleString('en-US');
const k = (n: number) => {
  const a = Math.abs(n);
  const s = a >= 10000 ? `${Math.round(a / 1000)}k` : a >= 1000 ? `${(a / 1000).toFixed(1).replace('.0', '')}k` : String(a);
  return (n < 0 ? '−' : '') + s;
};
const shp = (id: string) => id.replace('SHP-2026-', 'SHP-');
/** "port ETA 2026-12-12, no dock date" → "port ETA 12 Dec · no dock date" */
const how = (s: string) => s.replace(/\d{4}-\d{2}-\d{2}/g, (m) => dateLabel(m)).replace(/, /g, ' · ');
const stamp = (s: string | null | undefined) => {
  if (!s) return '';
  const d = new Date(s);
  return `${d.getDate()} ${MON[d.getMonth()]} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

/** Short part names the line uses ("Pump housing", "Board MCB-12"). */
function partLabel(name: string): string {
  return name
    .replace(/\s*\(.*\)/, '')
    .replace('Motor Control Board ', 'Board ')
    .replace(' Assembly with Magnets', '')
    .replace(' with Cooling Jacket', '')
    .replace(' with Insert', '')
    .trim();
}

type Glyph = 'box' | 'cpu' | 'fan' | 'rotor' | 'drop' | 'tag' | 'bell' | 'check' | 'right' | 'down' | 'send' | 'alert' | 'split' | 'x';
const PART_GLYPH: Record<string, Glyph> = {
  'CMP-ECP-001': 'cpu', 'CMP-ECP-002': 'cpu', 'CMP-ECP-003': 'fan', 'CMP-ECP-004': 'rotor', 'CMP-ECP-005': 'box', 'CMP-ECP-006': 'box',
  'CMP-ECP-007': 'drop', 'CMP-ECP-008': 'tag', 'CMP-ECP-009': 'box', 'CMP-ECP-010': 'tag', 'CMP-ECP-011': 'tag',
};
const GLYPH: Record<Glyph, ReactNode> = {
  box: <><path d="M3 7l9-4 9 4v10l-9 4-9-4z" /><path d="M3 7l9 4 9-4M12 11v10" /></>,
  cpu: <><rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>,
  fan: <><circle cx="12" cy="12" r="2" /><path d="M12 10c0-4 2-7 5-7 0 3-2 6-5 7zM14 12c4 0 7 2 7 5-3 0-6-2-7-5zM12 14c0 4-2 7-5 7 0-3 2-6 5-7zM10 12c-4 0-7-2-7-5 3 0 6 2 7 5z" /></>,
  rotor: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2" /></>,
  drop: <path d="M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z" />,
  tag: <><path d="M3 12V4h8l10 10-8 8z" /><circle cx="7.5" cy="7.5" r="1.5" /></>,
  bell: <><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z" /><path d="M10 20a2 2 0 0 0 4 0" /></>,
  check: <path d="M5 12l5 5L20 7" />,
  right: <path d="M9 6l6 6-6 6" />,
  down: <path d="M6 9l6 6 6-6" />,
  send: <><path d="M4 12 20 4l-6 16-3-7z" /><path d="m11 13 9-9" /></>,
  alert: <><path d="M12 3l9 16H3z" /><path d="M12 10v4M12 17v.01" /></>,
  split: <><path d="M12 21v-7M12 14 5 7M12 14l7-7" /><path d="M5 11V7h4M19 11V7h-4" /></>,
  x: <path d="M6 6l12 12M18 6 6 18" />,
};
function G({ n, size = 15 }: { n: Glyph; size?: number }) {
  return (
    <svg className="tlm-i" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      {GLYPH[n]}
    </svg>
  );
}

/* ------------------------------------------------------------------ data */

type MailMap = { poLines: Record<string, MailStateInfo>; shipments: Record<string, MailStateInfo> };
interface Board {
  pumps: PumpSummary[];
  supply: PartSupply[];
  loopCases: LoopCase[];
  /** Cases the supplier loop lists itself (others were opened from a pin). */
  listed: string[];
  mail: MailMap;
  loopAvailable: boolean;
  /** The snapshot time: "today" on the axis. */
  asOf: string;
}

let boardCache: Board | null = null;
const pumpCache = new Map<string, PumpDetail>();

async function loadBoard(): Promise<Board> {
  const [pumps, supply] = await Promise.all([pumpsApi.list(), pumpsApi.supply()]);
  const first = pumps.find((p) => p.firstOpenDay) ?? pumps[0];
  const head = first ? await pumpsApi.get(first.productId) : null;
  if (head) pumpCache.set(`${head.productId}|`, head);
  let loopCases: LoopCase[] = [];
  let mail: MailMap = { poLines: {}, shipments: {} };
  let loopAvailable = true;
  let listed: string[] = [];
  try {
    const [list, ms] = await Promise.all([loopApi.list(), loopApi.mailState()]);
    mail = ms;
    // The listed cases plus any case already chased from a pin (it shows in the mail state).
    listed = list.cases.map((c: LoopCaseSummary) => c.id);
    const ids = new Set<string>(listed);
    Object.values(ms.shipments).forEach((s) => ids.add(s.caseId));
    Object.values(ms.poLines).forEach((s) => ids.add(s.caseId));
    loopCases = await Promise.all([...ids].map((id) => loopApi.get(id)));
  } catch (err) {
    if (!(err instanceof ApiError) || (err.status !== 404 && err.status !== 409)) throw err;
    loopAvailable = false;
  }
  return { pumps, supply, loopCases, listed, mail, loopAvailable, asOf: head?.asOf ?? '' };
}

/* ------------------------------------------------------------------ issues: what a person has to look at */

type IssueKind = 'shipment' | 'short' | 'allocation' | 'conflict' | 'po_date';
type Tone = 'red' | 'amb' | 'info';
interface Issue {
  id: string;
  kind: IssueKind;
  tone: Tone;
  materialId: string;
  /** The day the pin sits on (in the axis) or null for later problems. */
  day: string | null;
  /** The date behind it, for the "later" list. */
  when: string | null;
  label: string;
  caseId: string | null;
  shipmentId?: string;
  delivery?: Delivery;
  decision?: AllocationDecision;
  conflict?: ClaimConflict;
  evidenceIds: string[];
}

const KIND_WORD: Record<IssueKind, string> = {
  shipment: 'Unconfirmed shipment',
  short: 'Shortage',
  allocation: 'Shared part',
  conflict: 'Sources disagree',
  po_date: 'Supplier date',
};

function materialsOf(text: string): string[] {
  return [...new Set(text.match(/CMP-ECP-\d{3}/g) ?? [])];
}

function buildIssues(b: Board, conflicts: ClaimConflict[]): Issue[] {
  const out: Issue[] = [];
  const caseFor = (shipmentId: string) => b.loopCases.find((c) => c.id === `shipment_eta:${shipmentId}`)?.id ?? `shipment_eta:${shipmentId}`;
  const seen = new Set<string>();
  for (const s of b.supply) {
    const open = s.days.find((d) => d.state !== 'certain');
    if (open) {
      const riding = s.deliveries.filter((d) => !d.certain && d.day && d.day <= open.day);
      for (const d of riding) {
        out.push({
          id: `ship:${s.materialId}:${d.shipmentId}`, kind: 'shipment', tone: open.state === 'short' ? 'red' : 'amb', materialId: s.materialId,
          day: open.day, when: open.day, label: `${shp(d.shipmentId)} · ${how(d.how)}`, caseId: b.loopAvailable ? caseFor(d.shipmentId) : null,
          shipmentId: d.shipmentId, delivery: d, evidenceIds: d.evidenceIds,
        });
        seen.add(`${s.materialId}|${d.shipmentId}`);
      }
      if (!riding.length && open.state === 'short') {
        out.push({ id: `short:${s.materialId}:${open.day}`, kind: 'short', tone: 'red', materialId: s.materialId, day: open.day, when: open.day,
          label: `Short ${fmt(open.short)} on ${dayLabel(open.day)}`, caseId: null, evidenceIds: s.stockEvidenceIds });
      }
    }
    for (const dec of s.decisions) {
      out.push({ id: `alloc:${dec.id}`, kind: 'allocation', tone: 'amb', materialId: s.materialId, day: dec.day, when: dec.day,
        label: `Who gets ${partLabel(s.name).toLowerCase()} on ${dayLabel(dec.day)}?`, caseId: null, decision: dec, evidenceIds: dec.evidenceIds });
    }
  }
  const inAxis = (m: string, ship: string) => b.supply.find((s) => s.materialId === m)?.deliveries.find((d) => d.shipmentId === ship);
  for (const c of conflicts.filter((x) => isOpen(x) && x.facts.history !== true && x.active !== false)) {
    const ship = c.subject.type === 'shipment' ? c.subject.id : null;
    const mats = materialsOf(JSON.stringify([c.facts, c.sides.map((x) => x.excerpt)]));
    for (const m of mats.filter((x) => b.supply.some((s) => s.materialId === x))) {
      if (ship && seen.has(`${m}|${ship}`)) continue;
      const d = ship ? inAxis(m, ship) : undefined;
      const listed = b.loopCases.find((x) => x.id === (ship ? `shipment_eta:${ship}` : c.subject.type === 'po_line' ? `po_date:${c.subject.id}` : ''));
      out.push({ id: `cnf:${m}:${c.id}`, kind: 'conflict', tone: 'red', materialId: m, day: d?.day ?? null, when: d?.arrives ?? null,
        label: `${ship ? shp(ship) : c.subject.id} · ${c.sides.map((x) => `${x.label} ${String(x.value).replace('_', ' ')}`).join(' ≠ ')}`,
        caseId: listed?.id ?? null, shipmentId: ship ?? undefined, delivery: d, conflict: c, evidenceIds: c.evidenceIds });
      if (ship) seen.add(`${m}|${ship}`);
    }
  }
  const carried = new Set(out.filter((x) => x.kind === 'conflict' && x.caseId).map((x) => x.caseId));
  for (const lc of b.loopCases.filter((x) => b.listed.includes(x.id) && !carried.has(x.id))) {
    const m = String(lc.facts.material ?? '');
    const ship = lc.kind === 'shipment_eta' ? String(lc.facts.shipment) : null;
    for (const mid of materialsOf(m).filter((x) => b.supply.some((s) => s.materialId === x))) {
      if (ship && seen.has(`${mid}|${ship}`)) continue;
      const when = String(lc.kind === 'po_date' ? lc.facts.supplierConfirmedDate ?? lc.facts.sapPromisedDate : lc.facts.eta ?? '') || null;
      out.push({ id: `loop:${mid}:${lc.id}`, kind: lc.kind === 'po_date' ? 'po_date' : 'shipment', tone: lc.conflict ? 'red' : 'amb', materialId: mid,
        day: null, when, label: lc.title.replace(/^Shipment /, '').replace('SHP-2026-', 'SHP-'), caseId: lc.id, shipmentId: ship ?? undefined,
        evidenceIds: lc.evidence.map((e) => e.id) });
      if (ship) seen.add(`${mid}|${ship}`);
    }
  }
  return out;
}

/* ------------------------------------------------------------------ pegging: which supply fills which day */

interface Src { id: string; label: string; qty: number; day: string | null; sure: boolean; kind: 'stock' | 'truck' | 'ship' | 'plane'; delivery?: Delivery }
interface Piece { src: string; qty: number; sure: boolean }

function sourcesOf(s: PartSupply): Src[] {
  const mode = (d: Delivery): Src['kind'] => (d.mode === 'air' ? 'plane' : d.mode === 'road' || /truck slot/.test(d.how) ? 'truck' : 'ship');
  return [
    { id: `stock:${s.materialId}`, label: 'In stock', qty: s.usableStock, day: null, sure: true, kind: 'stock' },
    ...s.deliveries.map((d) => ({ id: d.shipmentId, label: shp(d.shipmentId), qty: d.qty, day: d.day, sure: d.certain, kind: mode(d), delivery: d })),
  ];
}

/** Same rule as backend/pumps.py: certain supply is used first; an unconfirmed delivery only fills what nothing certain can. */
function peg(s: PartSupply, srcs: Src[]): Piece[][] {
  const left = srcs.map((x) => (x.day === null && x.kind !== 'stock' ? 0 : x.qty));
  return s.days.map((dy) => {
    let need = dy.demand;
    const pcs: Piece[] = [];
    const order = srcs.map((_, i) => i).sort((a, b) => Number(!srcs[a].sure) - Number(!srcs[b].sure));
    for (const j of order) {
      const x = srcs[j];
      if (need <= 0 || left[j] <= 0 || (x.kind !== 'stock' && (!x.day || x.day > dy.day))) continue;
      const t = Math.min(left[j], need);
      left[j] -= t;
      need -= t;
      pcs.push({ src: x.id, qty: t, sure: x.sure });
    }
    return pcs;
  });
}

/* ------------------------------------------------------------------ page */

/** Live mode: "Approve & send" delivers a real email through Gmail, so no "demo" label is shown. */
const LiveMode = createContext(false);

export function TimelinePage({ view, list, materialId }: {
  view: 'parts' | 'pumps'; list: CaseList | null; materialId?: string;
}) {
  const [allParts, setAllParts] = useState(() => /[?&]all=1/.test(window.location.hash));
  const [board, setBoard] = useState<Board | null>(boardCache);
  const [error, setError] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const { conflicts } = useClaimConflicts(rev);
  const [pump, setPump] = useState(() => view === 'pumps'
    ? new URLSearchParams(window.location.hash.split('?')[1]).get('pump') : null);
  const [alloc, setAlloc] = useState<Record<string, string>>({});
  const [openIssue, setOpenIssue] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const stuck = useRef<Issue | null>(null);

  const reload = useCallback(async () => {
    try {
      pumpCache.clear();
      const b = await loadBoard();
      boardCache = b;
      setBoard(b);
      // Keep the pump on screen; the first load picks the first pump with an open day.
      setPump(p => b.pumps.find(x => x.productId === p)?.productId ?? b.pumps.find(x => x.firstOpenDay)?.productId ?? b.pumps[0]?.productId ?? null);
      setRev((n) => n + 1);
      setError(null);
    } catch (err) {
      setError(describeError(err));
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);
  // A supplier reply is read by the backend every minute; reload the board when the mail state changes.
  const mailSig = useRef<string | null>(null);
  useEffect(() => {
    const t = window.setInterval(async () => {
      if (document.visibilityState !== 'visible') return;
      try {
        const sig = JSON.stringify(await loopApi.mailState());
        if (mailSig.current !== null && sig !== mailSig.current) void reload();
        mailSig.current = sig;
      } catch { /* the next pass retries */ }
    }, 20000);
    return () => window.clearInterval(t);
  }, [reload]);

  const issues = useMemo(() => (board ? buildIssues(board, conflicts ?? []) : []), [board, conflicts]);
  const evidence = useMemo(() => {
    const m = new Map<string, Evidence>();
    board?.supply.forEach((s) => s.evidence.forEach((e) => m.set(e.id, e)));
    return m;
  }, [board]);

  // The first part with a problem opens by default, as in the design.
  const selected = board?.supply.find(s => s.materialId === materialId);
  const firstHot = selected?.materialId ?? board?.supply.find((s) => s.days.some((d) => d.state !== 'certain'))?.materialId;
  const isExpanded = (m: string) => expanded[m] ?? m === firstHot;

  if (error && !board) return <p className="tlm-error">{error}</p>;
  if (!board) return <div className="tlm-skeleton" aria-busy="true" />;

  // An issue that an action just settled stays in the panel, so the person sees the ✓.
  const found = issues.find((i) => i.id === openIssue) ?? null;
  if (found) stuck.current = found;
  const issue = found ?? (openIssue && stuck.current?.id === openIssue ? stuck.current : null);
  const currentPump = board.pumps.find(p => p.productId === pump)?.productId ?? board.pumps.find((p) => p.firstOpenDay)?.productId ?? board.pumps[0]?.productId;

  return (
    <LiveMode.Provider value={list?.mode === 'live'}>
    <SourcesProvider evidence={evidence}>
      <div className="tlm">
        {view === 'pumps' && !currentPump && <p>No pumps in this production plan.</p>}
        {currentPump && (view === 'pumps' || alloc[currentPump]) && (
          <Runway
            list={list}
            reset={() => setAlloc({})}
            pumps={board.pumps}
            pump={currentPump}
            setPump={id => {
              setPump(id);
              if (view === 'pumps') window.history.replaceState(null, '', `#/pumps?pump=${encodeURIComponent(id)}`);
            }}
            allocate={alloc[currentPump]}
            issues={issues}
            board={board}
            onIssue={setOpenIssue}
            rev={rev}
          />
        )}
        {view === 'parts' && board.supply.length > 0 && (
          <section className="part-timeline">
            <header className="supply-heading">
              <h2>Parts timeline{selected && !allParts && <span className="timeline-part-name"> · {partLabel(selected.name)}</span>}</h2>
              {selected && board.supply.length > 1 && (
                <button type="button" className="btn small-btn" aria-expanded={allParts} onClick={() => setAllParts(!allParts)}>
                  {allParts ? 'Selected part only' : `Show all ${board.supply.length} parts`}
                </button>
              )}
            </header>
            <div className="tlm-scroll" role="region" aria-label="Part and delivery timeline" tabIndex={0}>
              <Grid board={board} selected={selected} allParts={allParts} issues={issues} isExpanded={isExpanded} toggle={(m) => setExpanded((x) => ({ ...x, [m]: !isExpanded(m) }))} onIssue={setOpenIssue} />
            </div>
          </section>
        )}
        {error && <p className="tlm-error">{error}</p>}
      </div>
      <Drawer
        issue={issue}
        board={board}
        evidence={evidence}
        onClose={() => setOpenIssue(null)}
        onChanged={reload}
        preview={issue?.decision ? alloc[currentPump ?? ''] : undefined}
        onPreview={(order) => {
          if (!issue?.decision) return;
          if (view === 'parts') setPump(issue.decision.pumps[0]);
          const value = `${issue.decision.materialId}:${order.join(',')}`;
          setAlloc((a) => Object.fromEntries(issue.decision!.pumps.map((p) => [p, value]).concat(Object.entries(a).filter(([p]) => !issue.decision!.pumps.includes(p)))));
        }}
      />
    </SourcesProvider>
    </LiveMode.Provider>
  );
}

/* ------------------------------------------------------------------ pump runway */

function Runway({ pumps, pump, setPump, allocate, issues, board, onIssue, rev, list, reset }: {
  list: CaseList | null; reset: () => void;
  pumps: PumpSummary[]; pump: string; setPump: (p: string) => void; allocate?: string; issues: Issue[]; board: Board; onIssue: (id: string) => void; rev: number;
}) {
  const key = `${pump}|${allocate ?? ''}`;
  const [loadedKey, setLoadedKey] = useState(key);
  const [detail, setDetail] = useState<PumpDetail | null>(pumpCache.get(key) ?? null);
  const sources = useSources();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setError(null);
    const hit = pumpCache.get(key);
    setLoadedKey(key);
    setDetail(hit ?? null);
    pumpsApi.get(pump, allocate).then((d) => {
      pumpCache.set(key, d);
      if (live) setDetail(d);
    }, err => { if (live) setError(describeError(err)); });
    // Warm the other pumps so a tab switch is instant.
    pumps.filter((p) => p.productId !== pump && !pumpCache.has(`${p.productId}|`)).forEach((p) => pumpsApi.get(p.productId).then((d) => pumpCache.set(`${p.productId}|`, d), () => undefined));
    return () => {
      live = false;
    };
  }, [key, pump, allocate, pumps, rev]);

  const wrap = useRef<HTMLDivElement>(null);
  const [lines, setLines] = useState<ReactNode>(null);
  const d = loadedKey === key ? detail : null;
  const stop = d ? d.days.findIndex((x) => x.state !== 'certain') : -1;
  const firstGap = (p: PumpDetail['parts'][number]) => p.days.findIndex(x => x.state !== 'certain');
  const sorted = [...(d?.parts ?? [])].sort((a, b) => (a.daysOfCover ?? Infinity) - (b.daysOfCover ?? Infinity));
  const hot = sorted.filter(p => firstGap(p) >= 0).sort((a, b) => firstGap(a) - firstGap(b));
  const cool = sorted.filter(p => firstGap(p) < 0);
  // Every part of the pump is listed: the limiting ones first, the covered ones green behind them.
  const shown = [...hot, ...cool];
  const rest: typeof cool = [];

  useLayoutEffect(() => {
    const w = wrap.current;
    if (!w || !d) return;
    const draw = () => {
      const W = w.getBoundingClientRect();
      const pumpRow = w.querySelector('.tlm-rw-pump')?.getBoundingClientRect();
      const rows = [...w.querySelectorAll<HTMLElement>('.tlm-rw-feed')];
      if (!pumpRow) return;
      const yP = pumpRow.bottom - W.top + 2;
      const mid = (r: HTMLElement) => { const b = r.getBoundingClientRect(); return (b.top + b.bottom) / 2 - W.top; };
      const coolR = rows.filter((r) => r.dataset.hot !== '1');
      const hotR = rows.filter((r) => r.dataset.hot === '1');
      const paths: ReactNode[] = [];
      if (coolR.length) {
        const yb = Math.max(...coolR.map(mid));
        paths.push(<path key="c" d={`M18 ${yb} V${yP + 4}`} className="tlm-fd" markerEnd="url(#tlm-fa)" />);
        coolR.forEach((r, i) => paths.push(<path key={`c${i}`} d={`M26 ${mid(r)} H18`} className="tlm-fd" />));
      }
      hotR.forEach((r, i) => paths.push(<path key={`h${i}`} d={`M26 ${mid(r)} H9 V${yP + 4}`} className="tlm-fd hot" markerEnd="url(#tlm-fa)" />));
      const track = w.querySelector('.tlm-rw-pump .tlm-rt')?.getBoundingClientRect();
      if (stop >= 0 && hotR.length && track && d) {
        const x = track.left - W.left + (track.width * stop) / d.days.length - 1;
        const yb = Math.max(...hotR.map((r) => r.getBoundingClientRect().bottom - W.top));
        paths.push(<line key="s" x1={x} x2={x} y1={pumpRow.top - W.top - 4} y2={yb + 4} className="tlm-stopl" />);
      }
      setLines(
        <svg className="tlm-feeds" width={W.width} height={W.height} aria-hidden="true">
          <defs>
            <marker id="tlm-fa" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" strokeWidth="1.5" />
            </marker>
          </defs>
          {paths}
        </svg>,
      );
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(w);
    return () => ro.disconnect();
  }, [d, stop]);

  const runs = (states: DayState[]) => {
    const r: { s: DayState; i: number; n: number }[] = [];
    states.forEach((s, i) => (r.length && r[r.length - 1].s === s ? r[r.length - 1].n++ : r.push({ s, i, n: 1 })));
    return r;
  };
  const bar = (states: DayState[], open: (i: number) => void, title: (i: number) => string) =>
    runs(states).map((r) => (
      <button
        type="button"
        key={r.i}
        className={`tlm-rb ${r.s}`}
        style={{ gridColumn: `${r.i + 1} / span ${r.n}` }}
        title={title(r.i)}
        onClick={() => open(r.i)}
      />
    ));

  return (
    <section className="tlm-pp" aria-label="Pump runway">
      <div className="tlm-ptop">
        <div className="tlm-psw" role="group" aria-label="Pump">
          {pumps.map((p) => (
            <button key={p.productId} type="button" aria-pressed={p.productId === pump} className={p.productId === pump ? 'on' : ''} onClick={() => setPump(p.productId)}>
              {p.shortName}
              {p.firstOpenDay && <span className="tlm-dot" aria-label="has an open day" />}
            </button>
          ))}
        </div>
        {d ? (
          <div className="tlm-phead" aria-live="polite">
            <button type="button" className="tlm-big" onClick={() => sources?.show(d.evidenceIds, `${d.shortName}: plan and stock`)} title="Open the sources">
              {fmt(d.certainUnits)}
            </button>
            <span className="tlm-of">of {fmt(d.planUnits)} confirmed</span>
            <span
              className="tlm-itip"
              title={`Plan ${fmt(d.perDay)} a day, ${dayLabel(d.days[0].day)} to ${dayLabel(d.days[d.days.length - 1].day)}. ${fmt(d.finishedStock)} finished in stock. ${fmt(d.canBuild)} can be built from stock alone (limit: ${partLabel(d.parts.find((p) => p.materialId === d.limitingPart)?.name ?? d.limitingPart)}).`}
            >
              i
            </span>
            {allocate && <span className="tlm-preview" title={`Preview: ${allocate}`}>Preview</span>}
          </div>
        ) : (
          <div className="tlm-phead"><span className="tlm-big tlm-ghost">—</span></div>
        )}
      </div>
      {error && <p role="alert" className="tlm-error">{error}</p>}
      {allocate && <div className="notice">Allocation preview <button type="button" className="link-btn" onClick={reset}>Reset preview</button></div>}
      {d && (
        <div className="tlm-rw" ref={wrap}>
          {lines}
          <div className="tlm-rwr tlm-rw-pump">
            <div className="tlm-rl"><b>{d.shortName}</b></div>
            <div className="tlm-rt" style={{ gridTemplateColumns: `repeat(${d.days.length},1fr)` }}>
              {bar(
                d.days.map((x) => x.state),
                (i) => {
                  const dy = d.days[i];
                  const part = d.parts.find((p) => p.materialId === dy.limitingPart);
                  const ids = part ? part.deliveries.filter((x) => dy.dependsOn.includes(x.shipmentId)).flatMap((x) => x.evidenceIds) : [];
                  sources?.show(ids.length ? ids : d.evidenceIds, `${d.shortName} on ${dayLabel(dy.day)}`);
                },
                (i) => {
                  const dy = d.days[i];
                  return dy.state === 'certain'
                    ? `${dayLabel(dy.day)}: ${fmt(dy.plan)} · all parts certain`
                    : `${dayLabel(dy.day)}: ${fmt(dy.buildable)} of ${fmt(dy.plan)} certain · depends on ${dy.dependsOn.map(shp).join(', ')}`;
                },
              )}
            </div>
          </div>
          {shown.map((p) => {
            const isHot = hot.includes(p);
            const its = issues.filter((x) => x.materialId === p.materialId && x.day && (!x.decision || x.decision.pumps.includes(pump)));
            const partCase = list?.cases.find(c => c.materialId === p.materialId);
            return (
              <div key={p.materialId} className="tlm-rwr tlm-rw-feed" data-hot={stop >= 0 && firstGap(p) === stop ? '1' : '0'}>
                <div className="tlm-rl" title={`${p.name} · ×${p.qtyPer} per pump · ${fmt(p.usableStock)} usable${p.usableStock !== p.bookStock ? ` (SAP ${fmt(p.bookStock)})` : ''}${p.sharedWith.length ? ` · shared with ${p.sharedWith.map((x) => x.replace('FG-', '')).join(', ')}` : ''}`}>
                  {partCase ? <a href={`#/cases/${encodeURIComponent(partCase.id)}`}>{partLabel(p.name)}</a> : partLabel(p.name)}
                  <span className="tlm-mono tlm-faint">{p.materialId.replace('CMP-ECP-', '')}</span>
                  {p.sharedWith.length > 0 && <span className="tlm-shared" title={`Shared with ${p.sharedWith.map((x) => x.replace('FG-', '')).join(', ')}`}><G n="split" size={12} /></span>}
                  {its.filter(x => isHot || x.decision).map((x) => <Pin key={x.id} issue={x} board={board} onOpen={onIssue} inline />)}
                </div>
                <div className="tlm-rt" style={{ gridTemplateColumns: `repeat(${d.days.length},1fr)` }}>
                  {(
                    bar(
                      p.days.map((x) => x.state),
                      (i) => sources?.show(p.deliveries.filter((x) => x.day && x.day <= p.days[i].day).flatMap((x) => x.evidenceIds).concat(p.stockEvidenceIds), `${partLabel(p.name)} on ${dayLabel(p.days[i].day)}`),
                      (i) => `${dayLabel(p.days[i].day)}: ${fmt(p.days[i].certain)} of ${fmt(p.days[i].demand)} certain`,
                    )
                  )}
                </div>
              </div>
            );
          })}
          {rest.length > 0 && (
            <div className="tlm-rwr tlm-rw-feed tlm-more" data-hot="0">
              <div className="tlm-rl tlm-faint" title={rest.map((p) => `${partLabel(p.name)} ${p.materialId.replace('CMP-ECP-', '')} · ${p.daysOfCover ?? '—'} days`).join('\n')}>
                +{rest.length} parts, all past {dayLabel(d.days[d.days.length - 1].day)}
              </div>
              <div className="tlm-rt" />
            </div>
          )}
          <div className="tlm-rwr tlm-rw-axis">
            <div className="tlm-rl" />
            <div className="tlm-rt" style={{ gridTemplateColumns: `repeat(${d.days.length},1fr)` }}>
              {d.days.map((x, i) => (
                <span key={x.day} className={i === stop ? 'stop' : ''}>{dayLabel(x.day).replace(/^(\w\w)\w/, '$1')}</span>
              ))}
            </div>
          </div>
        </div>
      )}
      <SupplyLegend />
      {d && <Disclosure title="Part details and sources" hint={`${d.parts.length} parts`}>
        <div className="pp-table"><PumpDetails detail={d} /></div>
      </Disclosure>}
    </section>
  );
}

/* ------------------------------------------------------------------ pins */

function mailOf(issue: Issue, board: Board): MailStateInfo | null {
  if (!issue.caseId) return null;
  const c = board.loopCases.find((x) => x.id === issue.caseId);
  if (c?.mailState) return c.mailState;
  const [kind, sid] = [issue.caseId.split(':')[0], issue.caseId.slice(issue.caseId.indexOf(':') + 1)];
  return (kind === 'po_date' ? board.mail.poLines[sid] : board.mail.shipments[sid]) ?? null;
}

function issueDone(issue: Issue, board: Board): boolean {
  const c = issue.caseId ? board.loopCases.find((x) => x.id === issue.caseId) : undefined;
  return !!c?.updates.some((u) => u.state === 'accepted');
}

const MAIL_WORD: Record<MailState, string> = { draft: 'Draft waiting for you', waiting: 'Sent · waiting for a reply', reminder_due: 'No reply · reminder due', replied: 'Supplier replied' };

/** The pin on the exact day: ? while open, the mail icon once a chase is sent, ✓ when settled. */
function Pin({ issue, board, onOpen, inline, style }: { issue: Issue; board: Board; onOpen: (id: string) => void; inline?: boolean; style?: React.CSSProperties }) {
  const mail = mailOf(issue, board);
  const done = issueDone(issue, board);
  const tip = `${KIND_WORD[issue.kind]} · ${issue.label}${mail ? ` · ${MAIL_WORD[mail.state as MailState] ?? mail.state}` : ''}`;
  let cls = `tlm-qm ${issue.tone}`;
  let body: ReactNode = '?';
  if (done) {
    cls = 'tlm-qm res';
    body = <G n="check" size={11} />;
  } else if (mail && mail.state !== 'draft') {
    cls = `tlm-qm mail mail-${mail.state}`;
    body = <MailIcon dir={mail.state === 'replied' ? 'received' : 'sent'} state={mail.state as MailState} />;
  }
  return (
    <button type="button" className={`${cls}${inline ? ' inline' : ''}`} style={style} title={tip} aria-label={tip} onClick={(e) => { e.stopPropagation(); onOpen(issue.id); }}>
      {body}
    </button>
  );
}

/* ------------------------------------------------------------------ part grid */

function Grid({ board, selected, allParts, issues, isExpanded, toggle, onIssue }: { board: Board; selected?: PartSupply; allParts: boolean; issues: Issue[]; isExpanded: (m: string) => boolean; toggle: (m: string) => void; onIssue: (id: string) => void }) {
  const horizon = board.supply[0]?.days.map((d) => d.day) ?? [];
  const todayIso = board.asOf ? board.asOf.slice(0, 10) : horizon[0];
  let ax0 = todayIso;
  for (let back = 0; back < 2; ) { ax0 = addDays(ax0, -1); if (!isWeekend(ax0)) back++; }
  const end = addDays(horizon[horizon.length - 1] ?? todayIso, 1);
  const nd = diffDays(ax0, end) + 1;
  const days = Array.from({ length: nd }, (_, i) => addDays(ax0, i));
  const col = (s: string) => diffDays(ax0, s);
  const order = (s: PartSupply) => {
    const i = s.days.findIndex((d) => d.state !== 'certain');
    return (i < 0 ? 99 : i) * 100 - issues.filter((x) => x.materialId === s.materialId).length;
  };
  const parts = selected && !allParts ? [selected] : [...board.supply].sort((a, b) =>
    Number(b === selected) - Number(a === selected) || order(a) - order(b) || a.materialId.localeCompare(b.materialId));
  const last = horizon[horizon.length - 1];
  const grid = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const viewport = grid.current?.parentElement;
    const firstDay = grid.current?.querySelector('.tlm-cellwrap');
    if (!viewport || !firstDay) return;
    // In the single-part view, start narrow screens at the first production day.
    // In the full list, start at the names so the rows can be identified.
    const start = firstDay.getBoundingClientRect().left - viewport.getBoundingClientRect().left + viewport.scrollLeft;
    viewport.scrollLeft = selected && !allParts && viewport.clientWidth < 760 ? start - 12 : 0;
  }, [selected?.materialId, allParts, horizon[0]]);

  return (
    <section ref={grid} className="tlm-gantt" aria-label="Parts over the days" style={{ ['--nd' as string]: nd }}>
      <div className="tlm-row tlm-axis">
        <div className="tlm-lab">Part</div>
        <div className="tlm-track">
          <Bg days={days} today={todayIso} />
          {days.map((d, i) => (
            <span key={d} className={`${isWeekend(d) ? 'we' : ''} ${d === todayIso ? 'today' : ''}`} style={{ left: `${(i / nd) * 100}%`, width: `${100 / nd}%` }}>
              {DOW[at(d).getUTCDay()].slice(0, 2)}
              <b>{at(d).getUTCDate()}</b>
            </span>
          ))}
        </div>
        <div className="tlm-later">What to look at</div>
      </div>
      {parts.map((s) => (
        <PartRow key={s.materialId} s={s} board={board} days={days} today={todayIso} col={col} nd={nd} last={last}
          issues={issues.filter((x) => x.materialId === s.materialId)} open={isExpanded(s.materialId)} toggle={() => toggle(s.materialId)} onIssue={onIssue} />
      ))}
    </section>
  );
}

function Bg({ days, today }: { days: string[]; today: string }) {
  const nd = days.length;
  return (
    <>
      {days.map((d, i) => (isWeekend(d) ? <div key={d} className="tlm-wk" style={{ left: `${(i / nd) * 100}%`, width: `${100 / nd}%` }} /> : <div key={d} className="tlm-vl" style={{ left: `${(i / nd) * 100}%` }} />))}
      {days.includes(today) && <div className="tlm-now" style={{ left: `${((days.indexOf(today) + 0.5) / nd) * 100}%` }} />}
    </>
  );
}

function PartRow({ s, board, days, today, col, nd, last, issues, open, toggle, onIssue }: {
  s: PartSupply; board: Board; days: string[]; today: string; col: (d: string) => number; nd: number; last: string; issues: Issue[]; open: boolean; toggle: () => void; onIssue: (id: string) => void;
}) {
  const sources = useSources();
  const srcs = useMemo(() => sourcesOf(s), [s]);
  const pegged = useMemo(() => peg(s, srcs), [s, srcs]);
  const wrap = useRef<HTMLDivElement>(null);
  const [ribbons, setRibbons] = useState<ReactNode>(null);
  const gid = useId().replace(/:/g, '');
  const [hi, setHi] = useState<string | null>(null);
  const [details, setDetails] = useState(false);
  const [laterOpen, setLaterOpen] = useState(false);
  const left = (i: number) => `calc(${(i / nd) * 100}% + 1px)`;
  const width = `calc(${100 / nd}% - 2px)`;
  const hold = s.notes.find((n) => n.kind === 'failed_lot');
  const ecn = s.notes.find((n) => n.kind === 'ecn');

  // Supply chips: stock fills the past columns; each delivery sits on the day it can be used, in lanes.
  const tIdx = Math.max(0, col(today));
  const chipLanes: { src: Src; x: number; w?: number; lane: number }[] = [];
  const laneEnd: number[] = [((tIdx + 0.5) / nd) * 100];
  srcs.forEach((x) => {
    if (x.kind === 'stock') return chipLanes.push({ src: x, x: 0, w: ((tIdx + 0.5) / nd) * 100, lane: 0 });
    if (!x.day) return;
    const xp = (col(x.day) / nd) * 100 + 0.3;
    let ln = 0;
    while (laneEnd[ln] !== undefined && laneEnd[ln] > xp - 0.5) ln++;
    laneEnd[ln] = xp + 13;
    chipLanes.push({ src: x, x: xp, lane: ln + 0 });
  });
  const stockLaneTop = 0;
  const nl = Math.max(1, ...chipLanes.map((c) => c.lane + 1));
  const later = srcs.filter((x) => x.kind !== 'stock' && !x.day);
  const laterIssues = issues.filter((x) => !x.day);
  const counted = issues.filter((x) => !issueDone(x, board));
  const tone: Tone | null = counted.some((x) => x.tone === 'red') ? 'red' : counted.length ? 'amb' : null;

  useLayoutEffect(() => {
    const w = wrap.current;
    if (!open || !w) {
      setRibbons(null);
      return;
    }
    const draw = () => {
      const W = w.getBoundingClientRect();
      const cum: Record<string, number> = {};
      const paths: ReactNode[] = [];
      pegged.forEach((pcs, i) =>
        pcs.forEach((c) => {
          const pc = w.querySelector<HTMLElement>(`[data-pc="${i}|${c.src}"]`);
          const sb = w.querySelector<HTMLElement>(`[data-sb="${c.src}"]`);
          const src = srcs.find((x) => x.id === c.src);
          if (!pc || !sb || !src) return;
          const P = pc.getBoundingClientRect();
          const B = sb.getBoundingClientRect();
          const bw = src.kind === 'stock' ? B.width - 8 : Math.min(B.width, 60);
          // An unconfirmed band leaves from the whole amber chip, so the risk reads at a glance.
          const w0 = c.sure ? Math.max(1.5, (c.qty / src.qty) * bw) : B.width - 8;
          const x0 = B.left - W.left + 4 + (cum[c.src] ?? 0);
          cum[c.src] = (cum[c.src] ?? 0) + w0;
          const y0 = B.top - W.top;
          // ...and lands on the whole at-risk day, not only its thin amber sliver.
          const D = (c.sure ? pc : pc.closest<HTMLElement>('.tlm-rq') ?? pc).getBoundingClientRect();
          const x1 = D.left - W.left;
          const w1 = D.width;
          const y1 = P.bottom - W.top;
          const m = (y0 + y1) / 2;
          paths.push(
            <path
              key={`${i}|${c.src}`}
              data-s={c.src}
              className={`tlm-rib ${c.sure ? (src.kind === 'stock' ? 'stock' : 'ok') : 'amb'}`}
              fill={c.sure ? `url(#${gid}-${src.kind === 'stock' ? 'stock' : 'ship'})` : undefined}
              d={`M${x0} ${y0} C${x0} ${m},${x1} ${m},${x1} ${y1} L${x1 + w1} ${y1} C${x1 + w1} ${m},${x0 + w0} ${m},${x0 + w0} ${y0} Z`}
            />,
          );
        }),
      );
      // Each band fades from its source (bottom) into the day it covers (top):
      // stock fades in as a light green, a shipment starts strong and ends in the cell green.
      const defs = (
        <defs>
          <linearGradient id={`${gid}-stock`} x1="0" y1="1" x2="0" y2="0">
            <stop offset="0" style={{ stopColor: 'var(--ok)', stopOpacity: 0.04 }} />
            <stop offset="1" style={{ stopColor: 'var(--ok)', stopOpacity: 0.32 }} />
          </linearGradient>
          <linearGradient id={`${gid}-ship`} x1="0" y1="1" x2="0" y2="0">
            <stop offset="0" style={{ stopColor: 'var(--ok)', stopOpacity: 0.7 }} />
            <stop offset="1" style={{ stopColor: 'var(--ok)', stopOpacity: 0.3 }} />
          </linearGradient>
        </defs>
      );
      setRibbons(<svg className="tlm-deps" width={W.width} height={W.height} aria-hidden="true">{defs}{paths}</svg>);
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(w);
    return () => ro.disconnect();
  }, [open, pegged, srcs, details]);

  const srcIssue = (x: Src) => issues.find((i) => i.shipmentId === x.id);
  const srcIssuesAll = (x: Src) => issues.filter((i) => i.shipmentId === x.id);
  const dayIssues = (d: string) => issues.filter((i) => i.day === d && i.kind !== 'conflict');

  return (
    <div className={`tlm-part-wrap${hi ? ' hi' : ''}`} ref={wrap} data-hi={hi ?? undefined}>
      {ribbons}
      <div className="tlm-row tlm-part">
        <div className="tlm-lab">
          <button type="button" className="tlm-chev" onClick={toggle} aria-expanded={open} aria-label={open ? 'Hide supply' : 'Show supply'}>
            <G n={open ? 'down' : 'right'} />
          </button>
          <span className="tlm-pico"><G n={PART_GLYPH[s.materialId] ?? 'box'} /></span>
          <button type="button" className="tlm-nm" onClick={toggle} title={`${s.name} · ${s.materialId}${s.usedBy.length > 1 ? ` · shared by ${s.usedBy.map((x) => x.replace('FG-', '')).join(', ')}` : ''}`}>
            {partLabel(s.name)}
          </button>
          {s.usedBy.length > 1 && <span className="tlm-shared" title={`One stock for ${s.usedBy.map((x) => x.replace('FG-', '')).join(', ')}`}><G n="split" size={12} /></span>}
          {ecn && (
            <button type="button" className="tlm-ecn" title={ecn.text} onClick={() => sources?.show(ecn.evidenceIds, ecn.text)}>
              ECN
            </button>
          )}
          <div className="tlm-meta">
            <button type="button" className="tlm-link" onClick={() => sources?.show(s.stockEvidenceIds, `${partLabel(s.name)}: stock`)} title="Open the stock rows">
              {k(s.demandPerDay)}/day · {k(s.usableStock)} usable
            </button>
          </div>
        </div>
        <div className="tlm-track">
          <Bg days={days} today={today} />
          {days.map((d, i) =>
            d < today && !isWeekend(d) ? (
              <div key={d} className="tlm-rq done" style={{ left: left(i), width }}>done</div>
            ) : null,
          )}
          {s.days.map((dy, j) => {
            const i = col(dy.day);
            if (i < 0 || i >= nd) return null;
            const pcs = pegged[j];
            const amb = pcs.some((c) => !c.sure);
            // No numbers in the cell: a red day speaks for itself, an unsure day shows ?. The tooltip has the amounts.
            const txt = dy.short > 0 ? '' : amb ? '?' : '✓';
            const tip = `${dayLabel(dy.day)}: needs ${fmt(dy.demand)} · ${fmt(dy.certain)} certain${dy.covered > dy.certain ? ` · ${fmt(dy.covered - dy.certain)} unconfirmed` : ''}${dy.short ? ` · short ${fmt(dy.short)}` : ''}`;
            const pins = dayIssues(dy.day);
            return (
              <div key={dy.day} className="tlm-cellwrap" style={{ left: left(i), width }}>
                <button
                  type="button"
                  className={`tlm-rq ${dy.state}${amb && !dy.short ? ' risk' : ''}`}
                  title={tip}
                  onClick={() => sources?.show(pcs.flatMap((c) => (c.src.startsWith('stock:') ? s.stockEvidenceIds : srcs.find((x) => x.id === c.src)?.delivery?.evidenceIds ?? [])), `${partLabel(s.name)} on ${dayLabel(dy.day)}`)}
                >
                  {pcs.map((c) => (
                    <span key={c.src} data-pc={`${j}|${c.src}`} className={`tlm-pc ${c.sure ? 'ok' : 'amb'}${hi === c.src ? ' hi' : ''}`} style={{ width: `${(c.qty / dy.demand) * 100}%` }} />
                  ))}
                  {dy.short > 0 && <span className="tlm-pc red" style={{ width: `${(dy.short / dy.demand) * 100}%` }} />}
                  <span className={`tlm-rt ${dy.short > 0 ? 'r' : amb ? 'a' : ''}`}>{txt}</span>
                </button>
                {pins.length > 0 && <Pin issue={pins[0]} board={board} onOpen={onIssue} />}
              </div>
            );
          })}
        </div>
        <div className="tlm-later tlm-look">
          {counted.length === 0 ? (
            <span className="tlm-covered"><G n="check" size={13} /> covered to {dayLabel(last)}</span>
          ) : (
            <Bell issues={issues} board={board} tone={tone ?? 'amb'} onIssue={onIssue} />
          )}
        </div>
      </div>
      {open && (
        <>
          <div className="tlm-row tlm-suprow">
            <div className="tlm-lab">
              <span className="tlm-sp16" />
              <span className="tlm-small tlm-b">Supply</span>
              <span className="tlm-small tlm-faint">· when it arrives</span>
            </div>
            <div className="tlm-track" style={{ height: 50 + nl * 34 }}>
              <Bg days={days} today={today} />
              {chipLanes.map(({ src, x, w, lane }) => {
                const issAll = srcIssuesAll(src);
                const isStock = src.kind === 'stock';
                return (
                  <div
                    key={src.id}
                    data-sb={src.id}
                    className={`tlm-sb ${isStock ? 'stk' : src.sure ? 'ok' : 'amb'}`}
                    style={{ left: `${x}%`, top: 44 + (isStock ? stockLaneTop : lane) * 34, width: w !== undefined ? `calc(${w}% - 3px)` : undefined }}
                    onMouseEnter={() => setHi(src.id)}
                    onMouseLeave={() => setHi(null)}
                  >
                    <button
                      type="button"
                      className="tlm-sbmain"
                      title={`${src.label} · ${fmt(src.qty)}${src.delivery ? ` · ${how(src.delivery.how)} · usable ${dayLabel(src.day!)}` : ''}${isStock && s.usableStock !== s.bookStock ? ` · SAP books ${fmt(s.bookStock)}` : ''}`}
                      onClick={() => sources?.show(isStock ? s.stockEvidenceIds : src.delivery?.evidenceIds ?? [], `${partLabel(s.name)}: ${src.label}`)}
                    >
                      <SourceIcon kind={src.kind} />
                      <span className="tlm-nm2">{src.label} <b className="tlm-mono">{k(src.qty)}</b></span>
                    </button>
                    {isStock && hold && (
                      <button type="button" className="tlm-hold" title={hold.text} onClick={() => sources?.show(hold.evidenceIds, hold.text)}>
                        <SourceIcon kind="failed" />
                      </button>
                    )}
                    {issAll.map((one) => <Pin key={one.id} issue={one} board={board} onOpen={onIssue} inline />)}
                  </div>
                );
              })}
            </div>
            <div className="tlm-later tlm-laterlist">
              {(() => {
                const pins = [
                  ...later.map((x) => srcIssue(x)).filter((x): x is NonNullable<typeof x> => !!x),
                  ...laterIssues.filter((x) => !later.some((l) => l.id === x.shipmentId)),
                ];
                const n = later.length + laterIssues.filter((x) => !later.some((l) => l.id === x.shipmentId)).length;
                if (!n) return null;
                return (
                  <div className="tlm-latersum">
                    <button type="button" className="tlm-link" aria-expanded={laterOpen} onClick={() => setLaterOpen((v) => !v)}
                      title={later.map((x) => `${x.label} · ${k(x.qty)}${x.delivery ? ' · ' + dateLabel(x.delivery.arrives) : ''}`).join('\n')}>
                      <G n={laterOpen ? 'down' : 'right'} size={11} /> {n} later
                    </button>
                    {pins.map((iss) => <Pin key={iss.id} issue={iss} board={board} onOpen={onIssue} inline />)}
                    {laterOpen && (
                      <div className="tlm-laterpop" role="dialog" aria-label="Later deliveries">
              {later.map((x) => {
                const iss = srcIssue(x);
                return (
                  <div key={x.id} className="tlm-laterchip">
                    <button type="button" className="tlm-link" onClick={() => sources?.show(x.delivery?.evidenceIds ?? [], `${partLabel(s.name)}: ${x.label}`)} title={x.delivery ? how(x.delivery.how) : undefined}>
                      <SourceIcon kind={x.kind} /> {x.label} · {k(x.qty)} <span className="tlm-faint">{x.delivery ? dateLabel(x.delivery.arrives) : ''}</span>
                    </button>
                    {iss && <Pin issue={iss} board={board} onOpen={onIssue} inline />}
                  </div>
                );
              })}
              {laterIssues.filter((x) => !later.some((l) => l.id === x.shipmentId)).map((x) => (
                <div key={x.id} className="tlm-laterchip">
                  <span className="tlm-small">{x.label}</span>
                  <Pin issue={x} board={board} onOpen={onIssue} inline />
                </div>
              ))}
                      </div>
                    )}
                  </div>
                );
              })()}
            </div>
          </div>
          <div className="tlm-row tlm-detbtn">
            <div className="tlm-lab">
              <span className="tlm-sp16" />
              <button type="button" className="tlm-link" onClick={() => setDetails((v) => !v)} aria-expanded={details}>
                <G n={details ? 'down' : 'right'} size={12} /> Shipments & issues
              </button>
            </div>
            <div className="tlm-track" />
            <div className="tlm-later" />
          </div>
          {details && (
            <div className="tlm-steps">
              {srcs.filter((x) => x.delivery).map((x) => {
                const d = x.delivery!;
                const iss = srcIssue(x);
                const raw = d.steps ?? [];
                // Air: the airport and the dock are the same day, so keep the dock.
                const steps = raw.filter((st, i) => !(st.key === 'port' && raw[i + 1] && (raw[i + 1].date ?? raw[i + 1].estimate) === st.date));
                const pos = (iso: string) => {
                  const c = col(iso.slice(0, 10));
                  return { pct: (Math.max(0, Math.min(nd - 0.5, c + 0.5)) / nd) * 100, before: c < 0, after: c >= nd };
                };
                // A missing step sits between its neighbours, so the gap shows where the chain breaks.
                const placed = steps.map((st, i) => {
                  const when = st.date ?? st.estimate ?? null;
                  if (when) return { st, ...pos(when), when };
                  const prev = steps.slice(0, i).reverse().find((x2) => x2.date)?.date;
                  const next = steps.slice(i + 1).find((x2) => x2.date ?? x2.estimate);
                  const p1 = prev ? pos(prev).pct : 0;
                  const p2 = next ? pos((next.date ?? next.estimate)!).pct : p1 + 6;
                  return { st, pct: (p1 + p2) / 2, before: false, after: false, when: null as string | null };
                });
                const shown = placed.filter((p) => !p.after);
                const offAfter = placed.filter((p) => p.after);
                const xs = [...shown.map((p) => p.pct), ...(offAfter.length ? [100] : [])];
                return (
                  <div key={x.id} className="tlm-row tlm-shiprow">
                    <div className="tlm-lab">
                      <span className="tlm-sp16" />
                      <SourceIcon kind={x.kind} />
                      <button type="button" className="tlm-link tlm-mono" title={`${how(d.how)}${d.poLines.length ? ` · PO ${d.poLines.join(', ')}` : ''}`}
                        onClick={() => sources?.show(d.evidenceIds, x.label)}>{x.label}</button>
                      <span className="tlm-mono tlm-faint">+{fmt(d.qty)}</span>
                    </div>
                    <div className="tlm-track tlm-shiptrack">
                      {xs.length > 1 && (
                        <span className={`tlm-shipline${d.certain ? ' firm' : ''}`} style={{ left: `${Math.min(...xs)}%`, width: `${Math.max(...xs) - Math.min(...xs)}%` }} />
                      )}
                      {offAfter.length > 0 && <span className="tlm-msmore" aria-hidden="true">▸</span>}
                      {shown.map(({ st, pct, before, after, when }, i) => (
                        <button key={st.key} type="button" className={`tlm-ms ${st.state}${i % 2 ? ' lo' : ''}`} style={{ left: `${pct}%` }}
                          disabled={!st.evidenceIds.length} onClick={() => sources?.show(st.evidenceIds, `${x.label}: ${st.label}`)}
                          title={`${st.label}: ${when ? dateLabel(when) : 'no date'}${st.state === 'estimate' ? ' (estimate)' : ''}${st.source ? ` · ${st.source}` : ''}`}>
                          <i />
                          <span className="tlm-mslab">
                            <b>{st.label}</b> {st.state === 'missing' && !when ? <em>no date</em> : <>{before ? '◂ ' : ''}{st.state === 'missing' ? '~' : ''}{when ? dateLabel(when) : ''}{after ? ' ▸' : ''}</>}
                            {st.source && <span className="tlm-faint"> · {st.source.replace(' shipment', '')}</span>}
                          </span>
                        </button>
                      ))}
                    </div>
                    <div className="tlm-later tlm-shiplater">
                      {offAfter.length > 0 && <span className="tlm-faint tlm-small">{offAfter.map((p) => `${p.st.label} ${p.st.state === 'missing' ? '~' : ''}${p.when ? dateLabel(p.when) : 'no date'}`).join(' · ')}</span>}
                      {iss && <Pin issue={iss} board={board} onOpen={onIssue} inline />}
                    </div>
                  </div>
                );
              })}
              {s.notes.map((n) => (
                <div key={n.text} className="tlm-step">
                  <G n="alert" size={14} />
                  <button type="button" className="tlm-link" onClick={() => sources?.show(n.evidenceIds, n.text)}>{n.text}</button>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Bell({ issues, board, tone, onIssue }: { issues: Issue[]; board: Board; tone: Tone; onIssue: (id: string) => void }) {
  const [pop, setPop] = useState(false);
  const t = useRef<number | undefined>(undefined);
  const openNow = issues.filter((x) => !issueDone(x, board));
  const show = () => { window.clearTimeout(t.current); setPop(true); };
  const hide = () => { t.current = window.setTimeout(() => setPop(false), 160); };
  return (
    <div className="tlm-bellwrap" onMouseEnter={show} onMouseLeave={hide}>
      <button type="button" className={`tlm-bell ${tone}`} onClick={() => (openNow[0] ? onIssue(openNow[0].id) : undefined)} aria-label={`${openNow.length} to look at`}>
        <G n="bell" size={22} />
        <i>{openNow.length}</i>
      </button>
      {pop && (
        <div className="tlm-pop" role="menu">
          {issues.map((x) => {
            const mail = mailOf(x, board);
            return (
              <button key={x.id} type="button" className="tlm-look" role="menuitem" onClick={() => { setPop(false); onIssue(x.id); }}>
                <span className={`tlm-dot2 ${x.tone}`} />
                <span className="tlm-lookt">
                  <b>{KIND_WORD[x.kind]}</b> {x.label}
                </span>
                {mail && <MailIcon dir={mail.state === 'replied' ? 'received' : 'sent'} state={mail.state as MailState} />}
                <span className="tlm-mono tlm-faint">{x.day ? dayLabel(x.day) : x.when ? dateLabel(x.when) : ''}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ the problem, one action */

function Drawer({ issue, board, evidence, onClose, onChanged, preview, onPreview }: {
  issue: Issue | null; board: Board; evidence: Map<string, Evidence>; onClose: () => void; onChanged: () => Promise<void>;
  preview?: string; onPreview: (order: string[]) => void;
}) {
  const [ev, setEvRaw] = useState<string | null>(null);
  const [mailView, setMailView] = useState<'sent' | 'reply' | null>(null);
  // A source click shows that source, even when a mail is open on the right.
  const setEv = useCallback((id: string | null) => { setMailView(null); setEvRaw(id); }, []);
  useEffect(() => {
    setEv(issue?.evidenceIds[0] ?? null);
    setMailView(null);
  }, [issue?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!issue) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (!e.defaultPrevented) onClose(); // a larger source view closes first
        return;
      }
      const t = e.target as HTMLElement | null;
      if (e.metaKey || e.ctrlKey || e.altKey || (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) || t?.isContentEditable) return;
      const k2 = e.key.toLowerCase();
      if (!['a', 'e', 'r'].includes(k2)) return;
      const btn = document.querySelector<HTMLButtonElement>(`.tlm-drawer.on [data-key="${k2}"]:not(:disabled)`);
      if (btn) { e.preventDefault(); btn.click(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [issue, onClose]);

  const part = issue ? board.supply.find((s) => s.materialId === issue.materialId) : undefined;
  const listed = issue?.caseId ? board.loopCases.find((c) => c.id === issue.caseId) : undefined;
  // A pin's case that the loop does not list yet (an unconfirmed shipment) is read when its panel opens.
  const [fetched, setFetched] = useState<LoopCase | null>(null);
  useEffect(() => {
    setFetched(null);
    if (!issue?.caseId || listed) return;
    let live = true;
    loopApi.get(issue.caseId).then((c) => live && setFetched(c), () => undefined);
    return () => {
      live = false;
    };
  }, [issue?.caseId, listed]);
  const lc = listed ?? (fetched && fetched.id === issue?.caseId ? fetched : undefined);
  const evMap = useMemo(() => {
    const m = new Map(evidence);
    lc?.evidence.forEach((e) => m.set(e.id, e as unknown as Evidence));
    return m;
  }, [evidence, lc]);

  return (
    <>
      <div className={`tlm-scrim${issue ? ' on' : ''}`} onClick={onClose} aria-hidden="true" />
      <aside className={`tlm-drawer${issue ? ' on' : ''}`} aria-hidden={!issue} aria-label="Problem"
        role={issue ? 'dialog' : undefined} aria-modal={issue ? true : undefined}>
        <button type="button" className="tlm-x" onClick={onClose} title="Close (Esc)" aria-label="Close">
          <G n="x" />
        </button>
        {issue && part && (
          <div className="tlm-dp">
            <div className="tlm-card">
              <Card issue={issue} part={part} lc={lc} setEv={setEv} ev={ev} onChanged={onChanged} setMailView={setMailView} preview={preview} onPreview={onPreview} />
            </div>
            <div className="tlm-ev">
              {mailView && lc ? (
                <MailPane lc={lc} which={mailView} />
              ) : ev && lc && replySpan(lc, ev) ? (
                <MailPane lc={lc} which="reply" mark={replySpan(lc, ev)} />
              ) : ev ? (
                <EvidenceViewer key={ev} id={ev} fallback={evMap.get(ev) ? <EvidencePage item={evMap.get(ev)!} /> : <p className="tlm-faint">Source {ev} is not stored.</p>} />
              ) : (
                <p className="tlm-faint">No source linked.</p>
              )}
            </div>
          </div>
        )}
      </aside>
    </>
  );
}

/** A source inside a supplier's reply: the reply and the cited characters, so the email opens with the sentence marked. */
function replySpan(lc: LoopCase, ev: string): { messageId: string; start: number; end: number } | null {
  const e = lc.evidence.find((x) => x.id === ev);
  const loc = e?.locator as unknown as { kind?: string; messageId?: string; charStart?: number; charEnd?: number } | undefined;
  if (!loc || loc.kind !== 'message_span' || !loc.messageId) return null;
  return { messageId: loc.messageId, start: loc.charStart ?? 0, end: loc.charEnd ?? 0 };
}

function MailPane({ lc, which, mark }: { lc: LoopCase; which: 'sent' | 'reply'; mark?: { messageId: string; start: number; end: number } | null }) {
  if (which === 'reply') {
    const r = (mark && lc.replies.find((x) => x.message_id === mark.messageId)) || lc.replies[lc.replies.length - 1];
    if (!r) return null;
    if (mark && mark.end > mark.start && mark.end <= r.body.length) {
      return (
        <article className="tlm-mail">
          <header><MailIcon dir="received" state="replied" /> <b>{r.sender}</b><span className="tlm-faint">{stamp(r.received_at)}</span></header>
          <p className="tlm-mailsub">{r.subject}</p>
          <pre>{r.body.slice(0, mark.start)}<mark className="tlm-hlq">{r.body.slice(mark.start, mark.end)}</mark>{r.body.slice(mark.end)}</pre>
        </article>
      );
    }
    return (
      <article className="tlm-mail">
        <header><MailIcon dir="received" state="replied" /> <b>{r.sender}</b><span className="tlm-faint">{stamp(r.received_at)}</span></header>
        <p className="tlm-mailsub">{r.subject}</p>
        <pre>{r.body}</pre>
      </article>
    );
  }
  const s = lc.sends[lc.sends.length - 1];
  const d = s ? lc.drafts.find((x) => x.state === 'sent' && x.subject === s.subject) : undefined;
  if (!s) return null;
  return (
    <article className="tlm-mail">
      <header>
        <MailIcon dir="sent" state={(lc.mailState?.state as MailState) ?? 'waiting'} /> <b>To {s.recipient}</b>
        <span className="tlm-faint">{stamp(s.approved_at)} · {s.approved_by}</span>
      </header>
      {s.status === 'simulated' && <span className="tlm-demo">Demo: simulated, not delivered</span>}
      <p className="tlm-mailsub">{s.subject}</p>
      <pre>{d?.body ?? ''}</pre>
    </article>
  );
}

function SourceCard({ label, value, sub, ids, setEv, ev, tone }: { label: string; value: ReactNode; sub?: string; ids: string[]; setEv: (id: string) => void; ev: string | null; tone?: 'miss' | 'risk' }) {
  return (
    <button type="button" className={`tlm-sc${ids.includes(ev ?? '') ? ' on' : ''}${tone ? ` ${tone}` : ''}`} onClick={() => ids[0] && setEv(ids[0])} disabled={!ids.length} title={ids.length ? 'Open the source' : 'No source for this'}>
      <span className="l">{label}</span>
      <span className="v">{value}</span>
      {sub && <span className="s">{sub}</span>}
    </button>
  );
}

function Card({ issue, part, lc, setEv, ev, onChanged, setMailView, preview, onPreview }: {
  issue: Issue; part: PartSupply; lc: LoopCase | undefined; setEv: (id: string) => void; ev: string | null; onChanged: () => Promise<void>;
  setMailView: (v: 'sent' | 'reply' | null) => void; preview?: string; onPreview: (order: string[]) => void;
}) {
  const day = issue.day ? part.days.find((d) => d.day === issue.day) : undefined;
  const by = issue.day ? prevWorkday(issue.day) : null;
  const name = partLabel(part.name);
  const d = issue.delivery;

  let headline: ReactNode = issue.label;
  let cards: ReactNode = null;
  let effect: { tone: 'ok' | 'amb' | 'red'; text: string } | null = null;

  if (issue.kind === 'shipment' && d && day) {
    const gap = day.demand - day.certain;
    headline = <>{dayLabel(day.day)} needs {fmt(day.demand)} {name.toLowerCase()}s; {fmt(day.certain)} are certain. The rest rides on {shp(d.shipmentId)} ({fmt(d.qty)}), {how(d.how)}.</>;
    cards = (
      <>
        <SourceCard label="SAP shipment" value={`${shp(d.shipmentId)} · ${fmt(d.qty)}`} sub={how(d.how)} ids={d.evidenceIds.slice(0, 1)} setEv={setEv} ev={ev} />
        <SourceCard label="Dock date" value="?" sub="nobody has given one" ids={[]} setEv={setEv} ev={ev} tone="miss" />
        <SourceCard label={`Stock ${part.materialId.replace('CMP-ECP-', '')}`} value={fmt(part.usableStock)} sub={part.usableStock !== part.bookStock ? `SAP books ${fmt(part.bookStock)}` : 'usable'} ids={part.stockEvidenceIds} setEv={setEv} ev={ev} />
      </>
    );
    effect = { tone: 'amb', text: `If it doesn't dock by ${dayLabel(day.day)}: −${fmt(gap)} ${name.toLowerCase()}s that day` };
  } else if (issue.kind === 'allocation' && issue.decision) {
    const dec = issue.decision;
    headline = dec.headline;
    cards = (
      <>
        <SourceCard label="Certain that day" value={fmt(dec.certainAvailable)} sub={`of ${fmt(dec.certainAvailable + dec.shortBy)} needed`} ids={part.stockEvidenceIds} setEv={setEv} ev={ev} />
        {dec.dependsOn.map((sid) => {
          const dl = part.deliveries.find((x) => x.shipmentId === sid);
          return <SourceCard key={sid} label="Waiting on" value={shp(sid)} sub={dl ? how(dl.how) : undefined} ids={dl?.evidenceIds ?? []} setEv={setEv} ev={ev} tone="miss" />;
        })}
      </>
    );
    const rec = dec.options.find((o) => o.recommended);
    effect = rec ? { tone: 'amb', text: rec.effect } : null;
  } else if (issue.kind === 'conflict' && issue.conflict) {
    const c = issue.conflict;
    headline = <>{c.subject.type === 'shipment' ? shp(c.subject.id) : c.subject.id}: {c.sides.map((x) => `${x.label} says ${String(x.value).replace('_', ' ')}`).join(', ')}.</>;
    cards = (
      <>
        {c.sides.map((x, i) => (
          <span key={x.claimId} className="tlm-scwrap">
            {i > 0 && <span className="tlm-ne">{c.delta ?? '≠'}</span>}
            <SourceCard label={x.label} value={String(x.value).replace('_', ' ')} sub={x.meaning ?? undefined} ids={x.evidenceIds} setEv={setEv} ev={ev} tone="risk" />
          </span>
        ))}
      </>
    );
    const keep = c.sides.find((x) => x.role === 'order') ?? c.sides[0];
    effect = { tone: 'amb', text: `Until someone decides, the plan uses the ${keep?.label ?? 'SAP'} value${c.delta ? ` (${c.delta.replace(/^[-+]/, '')} apart)` : ''}` };
  } else if (lc) {
    headline = lc.title;
    cards = (
      <>
        {lc.claims.slice(0, 3).map((c) => (
          <SourceCard key={c.id} label={c.meaning ?? c.field} value={String(c.value ?? '?')} ids={c.evidenceIds} setEv={setEv} ev={ev} />
        ))}
      </>
    );
  }

  return (
    <>
      <div className="tlm-who">
        <span className={`tlm-kind ${issue.tone}`}>{KIND_WORD[issue.kind]}</span>
        <span className="tlm-mono">{part.materialId.replace('CMP-ECP-', '')} · {name}</span>
        {by && <span className="tlm-by">by {dayLabel(by)}</span>}
      </div>
      <h2 className="tlm-hl">{headline}</h2>
      {cards && <div className="tlm-scs">{cards}</div>}
      {effect && (
        <p className="tlm-eff"><span className={`tlm-sw ${effect.tone}`} />{effect.text}</p>
      )}
      {issue.kind === 'allocation' && issue.decision ? (
        <AllocationAction dec={issue.decision} preview={preview} onPreview={onPreview} />
      ) : issue.conflict ? (
        <>
          <ConflictAction conflict={issue.conflict} onChanged={onChanged} />
          {issue.caseId && (
            <>
              <p className="tlm-or">or ask the supplier</p>
              <LoopAction caseId={issue.caseId} lc={lc} onChanged={onChanged} setMailView={setMailView} setEv={setEv} secondary />
            </>
          )}
        </>
      ) : issue.caseId ? (
        <LoopAction caseId={issue.caseId} lc={lc} onChanged={onChanged} setMailView={setMailView} setEv={setEv} />
      ) : (
        <p className="tlm-faint">Supplier mail is not available on this server.</p>
      )}
    </>
  );
}

function ConflictAction({ conflict, onChanged }: { conflict: ClaimConflict; onChanged: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const order = conflict.sides.find((s) => s.role === 'order') ?? conflict.sides[0];
  const supplier = conflict.sides.find((s) => s.role === 'supplier') ?? conflict.sides[1];
  if (!order || !supplier) return null;
  const choose = async (side: typeof order) => {
    setBusy(true); setErr(null);
    try {
      await decideConflict(conflict, side);
      setDone(side.label);
      await onChanged();
    } catch (e) {
      setErr(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  if (done) {
    return (
      <div className="tlm-act">
        <p className="tlm-eff"><span className="tlm-sw ok" />✓ {done} value kept · <a href={`#/conflicts/${encodeURIComponent(conflict.id)}`}>history</a></p>
      </div>
    );
  }
  return (
    <div className="tlm-act">
      <div className="tlm-btns">
        <button type="button" className="tlm-cta" disabled={busy} onClick={() => void choose(order)}>Use {shortName(order)} value</button>
        <button type="button" className="tlm-cta" disabled={busy} onClick={() => void choose(supplier)}>Use {shortName(supplier)} value</button>
      </div>
      {err && <p className="tlm-faint" role="alert">{err}</p>}
    </div>
  );
}

const pretty = (v: unknown) => (v == null ? '—' : /^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? dayLabel(String(v)) + ' ' + MON[at(String(v)).getUTCMonth()] : String(v).replace(/_/g, ' '));

function prevWorkday(s: string): string {
  let d = addDays(s, -1);
  while (isWeekend(d)) d = addDays(d, -1);
  return d;
}

function AllocationAction({ dec, preview, onPreview }: { dec: AllocationDecision; preview?: string; onPreview: (order: string[]) => void }) {
  const rec = dec.options.find((o) => o.recommended) ?? dec.options[0];
  const [pick, setPick] = useState(rec?.id);
  const opt = dec.options.find((o) => o.id === pick) ?? rec;
  if (!opt) return null;
  const on = preview === `${dec.materialId}:${opt.order.join(',')}`;
  return (
    <div className="tlm-act">
      <div className="tlm-opts" role="radiogroup">
        {dec.options.map((o) => (
          <button key={o.id} type="button" role="radio" aria-checked={o.id === pick} className={`tlm-opt${o.id === pick ? ' on' : ''}`} onClick={() => setPick(o.id)} title={o.effect}>
            {o.recommended && <span className="tlm-star" title={dec.reason}>★</span>}
            {o.label}
            <span className="tlm-mono tlm-faint">{o.order.map((p) => `${p.replace('FG-ECP-', '')} ${k(o.certainUnits[p] ?? 0)}`).join(' · ')}</span>
          </button>
        ))}
      </div>
      {on ? (
        <div className="tlm-done"><G n="check" size={14} /> Preview on the runway · approving a plan change is not built yet</div>
      ) : (
        <button type="button" className="tlm-cta" onClick={() => onPreview(opt.order)}>
          Preview {opt.label}
        </button>
      )}
    </div>
  );
}

type Upd = { before: Record<string, unknown>; after: Record<string, unknown> };
const diffKeys = (u: Upd) => Object.keys(u.after).filter((f) => String(u.before[f] ?? '') !== String(u.after[f]));
const changed = (u: Upd) => diffKeys(u).map((f) => `${f.replace(/_/g, ' ')} ${pretty(u.after[f])}`).join(', ') || 'no change';
const changedFrom = (u: Upd) => diffKeys(u).map((f) => `${f.replace(/_/g, ' ')}: ${pretty(u.before[f])} vs ${pretty(u.after[f])}`).join(', ');

function LoopAction({ caseId, lc, onChanged, setMailView, setEv, secondary = false }: { caseId: string; lc: LoopCase | undefined; onChanged: () => Promise<void>; setMailView: (v: 'sent' | 'reply' | null) => void; setEv: (id: string) => void; secondary?: boolean }) {
  const live = useContext(LiveMode);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [edit, setEdit] = useState<{ subject: string; body: string } | null>(null);
  const [paste, setPaste] = useState('');
  const [peek, setPeek] = useState(false);
  const [rejected, setRejected] = useState<string | null>(null);
  const draft0 = lc?.drafts.find((d) => d.state === 'draft');
  const draft = draft0 && draft0.id !== rejected ? draft0 : undefined;
  const sent = lc?.sends[lc.sends.length - 1];
  const update = lc?.updates.find((u) => u.state === 'proposed');
  const accepted = lc?.updates.find((u) => u.state === 'accepted');
  const reply = lc?.replies[lc.replies.length - 1];
  const opts = lc?.options;

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try {
      await fn();
      await onChanged();
    } catch (e) {
      setErr(describeError(e));
    } finally {
      setBusy(false);
    }
  };

  // One click: the supplier loop writes its options and the recommended email becomes a draft.
  const ask = () =>
    run(async () => {
      let c = opts && !opts.chosen_key ? lc! : await loopApi.options(caseId);
      const o = c.options!;
      const pick = o.options.find((x) => x.recommended && x.action === 'email_supplier') ?? o.options.find((x) => x.action === 'email_supplier');
      if (!pick) throw new Error('The supplier loop offered no email for this case.');
      c = await loopApi.choose(caseId, o.id, pick.key);
      return c;
    });
  const send = () =>
    run(async () => {
      let rev = draft!.revision;
      if (edit && (edit.subject !== draft!.subject || edit.body !== draft!.body)) {
        const c = await loopApi.editDraft(draft!.id, rev, edit.subject, edit.body);
        rev = c.drafts.find((x) => x.id === draft!.id)?.revision ?? rev + 1;
      }
      const out = await loopApi.approveSend(draft!.id, rev);
      setEdit(null);
      setMailView('sent');
      return out;
    });

  if (accepted) {
    return (
      <div className="tlm-act">
        <div className="tlm-done"><G n="check" size={14} /> Resolved · {changed(accepted)}</div>
        <ol className="tlm-hist" aria-label="History">
          {lc?.conflict && (
            <li className="red"><span className="d" /><div><b>Sources disagree</b><span className="tlm-faint"> · {changedFrom(accepted)}</span></div></li>
          )}
          {sent && (
            <li><span className="d" /><button type="button" className="tlm-hrow" onClick={() => setMailView('sent')}>
              <MailIcon dir="sent" state="replied" /> <b>Mail sent</b> to {lc?.supplier.contactName ?? sent.recipient}<span className="tlm-faint"> · {sent.approved_by} · {stamp(sent.approved_at)}</span>
            </button></li>
          )}
          {reply && (
            <li><span className="d" /><button type="button" className="tlm-hrow" onClick={() => setMailView('reply')}>
              <MailIcon dir="received" state="replied" /> <b>Reply</b> from {lc?.supplier.contactName ?? reply.sender}<span className="tlm-faint"> · {stamp(reply.received_at)}</span>
            </button></li>
          )}
          <li><span className="d" /><div><b>Update accepted</b><span className="tlm-faint"> · {accepted.decided_by} · {stamp(accepted.decided_at)}</span>
            {accepted.evidence_ids[0] && <> · <button type="button" className="tlm-link" onClick={() => setEv(accepted.evidence_ids[0])}>the quote</button></>}</div></li>
          <li className="ok"><span className="d" /><div><b>Resolved</b><span className="tlm-faint"> · {changed(accepted)}{lc?.conflict ? ', conflict closed' : ''}</span></div></li>
        </ol>
      </div>
    );
  }
  if (update && reply) {
    return (
      <div className="tlm-act">
        <button type="button" className="tlm-mailrow" onClick={() => setMailView('reply')}>
          <MailIcon dir="received" state="replied" /> Reply from {reply.sender} · {stamp(reply.received_at)}
        </button>
        <div className="tlm-upd">
          {Object.keys(update.after).filter((f) => String(update.before[f] ?? '') !== String(update.after[f])).map((f) => (
            <div key={f}>
              <span className="tlm-faint">{f.replace(/_/g, ' ')}</span> <s>{pretty(update.before[f])}</s> → <b>{pretty(update.after[f])}</b>
            </div>
          ))}
          {update.warnings.map((w) => <div key={w} className="tlm-ambw">{w}</div>)}
          {update.evidence_ids[0] && <button type="button" className="tlm-link" onClick={() => setEv(update.evidence_ids[0])}>Open the quote</button>}
        </div>
        <div className="tlm-btns">
          <button type="button" className="tlm-cta" disabled={busy} onClick={() => run(() => loopApi.decide(update.id, 'accept', 'Accepted from the supplier reply on the timeline'))}>
            <G n="check" /> Accept update
          </button>
          <button type="button" className="tlm-ghost" disabled={busy} onClick={() => run(() => loopApi.decide(update.id, 'reject', 'Rejected on the timeline'))}>Reject</button>
        </div>
        {err && <p className="tlm-error">{err}</p>}
      </div>
    );
  }
  if (draft) {
    const isReminder = draft.option_key === 'reminder';
    return (
      <div className="tlm-act">
        <div className="tlm-actbox">
          <p className="tlm-what">
            {isReminder ? 'Send the reminder.' : 'Approve the mail and it is sent.'} The reply comes back here as an update to accept.
          </p>
          <button type="button" className="tlm-peek" aria-expanded={peek || !!edit} onClick={() => setPeek((v) => !v)}>
            <G n={peek || edit ? 'down' : 'right'} size={11} /> <MailIcon dir="sent" state="draft" /> Mail to <b>{lc?.supplier.contactName ?? draft.recipient}</b>
            <span className="tlm-faint"> · {draft.subject}</span>
          </button>
          {edit ? (
            <div className="tlm-draft">
              <input className="tlm-subj" value={edit.subject} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} aria-label="Subject" />
              <textarea value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} aria-label="Email" />
            </div>
          ) : peek ? (
            <div className="tlm-draft"><pre>{draft.body}</pre></div>
          ) : null}
          <div className="tlm-btns tlm-aer">
            <button type="button" className="tlm-cta" disabled={busy} onClick={send} data-key="a">
              <G n="send" /> {isReminder ? 'Approve & send reminder' : 'Approve & send'}
            </button>
            <button type="button" className="tlm-ghost" disabled={busy} data-key="e" onClick={() => setEdit(edit ? null : { subject: draft.subject, body: draft.body })}>{edit ? 'Done' : 'Edit'}</button>
            <button type="button" className="tlm-ghost" disabled={busy} data-key="r" onClick={() => { setRejected(draft.id); setEdit(null); }} title="Nothing is sent; the draft stays in the loop's history">Reject</button>
            <span className="tlm-keys" title="Keyboard: A approve, E edit, R reject">A · E · R</span>
          </div>
          {!live && <span className="tlm-demo" title="Demo and replay mode record the send without delivering it">demo: simulated</span>}
        </div>
        {err && <p className="tlm-error">{err}</p>}
      </div>
    );
  }
  if (sent) {
    const st = (lc?.mailState?.state as MailState) ?? 'waiting';
    return (
      <div className="tlm-act">
        <button type="button" className="tlm-mailrow" onClick={() => setMailView('sent')}>
          <MailIcon dir="sent" state={st} /> {MAIL_WORD[st]} · {stamp(sent.approved_at)}
          {sent.status === 'simulated' && <span className="tlm-demo">simulated</span>}
        </button>
        {reply && (
          <button type="button" className="tlm-mailrow" onClick={() => setMailView('reply')}>
            <MailIcon dir="received" state="replied" /> Reply · {stamp(reply.received_at)} · nothing to update
          </button>
        )}
        {lc?.reminder && <p className="tlm-faint tlm-small">Reminder due {stamp(lc.reminder.dueAt)}</p>}
        <details className="tlm-more">
          <summary>Paste the supplier's reply</summary>
          <textarea value={paste} onChange={(e) => setPaste(e.target.value)} placeholder="Paste the reply text" aria-label="Supplier reply" />
          <button type="button" className="tlm-ghost" disabled={busy || !paste.trim() || !lc} onClick={() => run(() => loopApi.paste(caseId, lc!.supplier.contactEmail, paste)).then(() => { setPaste(''); setMailView('reply'); })}>
            Read reply
          </button>
        </details>
        {err && <p className="tlm-error">{err}</p>}
      </div>
    );
  }
  return (
    <div className="tlm-act">
      <div className="tlm-actbox">
        {!secondary && <p className="tlm-what">Drafts a mail to {lc?.supplier.name ?? 'the supplier'}. Nothing is sent until you approve it.</p>}
        <button type="button" className={secondary ? 'tlm-ghost tlm-wide' : 'tlm-cta'} disabled={busy} onClick={ask}>
          <MailIcon dir="sent" /> {busy ? 'Drafting…' : `Ask ${lc?.supplier.name ?? 'the supplier'}`}
        </button>
      </div>
      {err && <p className="tlm-error">{err}</p>}
    </div>
  );
}
