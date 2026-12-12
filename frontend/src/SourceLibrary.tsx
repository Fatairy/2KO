import { useMemo, useState } from 'react';
import type { CaseDetail, Evidence } from './api';
import { describeLocator, SourceLink } from './components';
import { formatStamp, partName } from './format';
import './sourceLibrary.css';

interface Entry {
  item: Evidence;
  location: ReturnType<typeof describeLocator>;
  parts: Map<string, CaseDetail>;
}

function collectSources(details: Map<string, CaseDetail>) {
  const entries = new Map<string, Entry>();
  for (const part of details.values()) {
    for (const item of part.evidence) {
      let entry = entries.get(item.id);
      if (!entry) {
        entry = { item, location: describeLocator(item), parts: new Map() };
        entries.set(item.id, entry);
      }
      entry.parts.set(part.id, part);
    }
  }
  return [...entries.values()];
}

const drawings: Record<string, string> = {
  stock: 'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5M12 12v10M8 4.5l9 5',
  shipment: 'M2 17V5h12v12M14 9h4l4 5v3h-2M8 17h8M2 17h2M8 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0M20 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  plan: 'M3 5h18v16H3zM3 10h18M8 3v4m8-4v4M7 14h3m4 0h3m-10 3h3',
  reply: 'M2 5h20v14H2zM2 5l10 8L22 5',
  bom: 'M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4',
  document: 'M5 2h9l5 5v15H5z M14 2v6h5M9 12h6m-6 4h4',
};

function SourceIcon({ type }: { type: string }) {
  const icon = type === 'inbound' ? 'plan' : type === 'tracker' ? 'shipment' : type;
  return (
    <svg className="library-icon" data-icon={icon} viewBox="0 0 24 24" aria-hidden="true">
      <path d={drawings[icon] ?? drawings.document} />
    </svg>
  );
}

function Match({ text, query }: { text: string; query: string }) {
  if (!query) return text;
  const literal = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return text.split(new RegExp(`(${literal})`, 'gi')).map((chunk, i) => i % 2 ? <mark key={i}>{chunk}</mark> : chunk);
}

// Preserve the exact citation while keeping dates and hyphenated IDs together.
function Citation({ text, query }: { text: string; query: string }) {
  if (query) return <Match text={text} query={query} />;
  return text.split(/(\b[\w]+(?:-[\w]+)+\b)/g).map((chunk, i) =>
    i % 2 ? <span key={i} className="library-token">{chunk}</span> : chunk);
}

function SourceRow({ entry, query }: { entry: Entry; query: string }) {
  const { item, location, parts } = entry;
  const [expanded, setExpanded] = useState(false);
  return (
    <li className="library-row">
      <div className="library-kind">
        <SourceIcon type={item.sourceType} />
        <div>
          <strong><Match text={location.kind} query={query} /></strong>
          <span><Match text={location.provenance} query={query} /></span>
        </div>
      </div>
      <div className="library-text">
        <p><Citation text={item.excerpt} query={query} /></p>
          <span><Match text={[location.file, location.where].filter(Boolean).join(' · ')} query={query} /></span>
          <SourceLink ids={[item.id]} title={location.file} label="Open source" />
      </div>
      <div className="library-parts">
        {[...parts.values()].map(part => (
          <a href={`#/cases/${encodeURIComponent(part.id)}`} key={part.id} title={part.materialId}>
            <Match text={partName(part)} query={query} />
          </a>
        ))}
      </div>
      <button type="button" className="library-toggle" aria-expanded={expanded}
        aria-label={`Source details: ${location.file} ${location.where}`} onClick={() => setExpanded(!expanded)}>
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5" /></svg>
      </button>
      {expanded && (
        <dl className="library-detail">
          <div><dt>Original location</dt><dd><Match text={item.locator} query={query} /></dd></div>
          <div><dt>Observed</dt><dd>{item.observedAt ? formatStamp(item.observedAt) : 'Time unknown'}</dd></div>
          <div><dt>Part IDs</dt><dd><Match text={[...parts.values()].map(p => p.materialId).join(', ')} query={query} /></dd></div>
        </dl>
      )}
    </li>
  );
}

export function SourceLibrary({ details }: { details: Map<string, CaseDetail> }) {
  const [search, setSearch] = useState('');
  const [type, setType] = useState('');
  const [partId, setPartId] = useState('');
  const entries = useMemo(() => collectSources(details), [details]);
  const types = new Map(entries.map(({ item, location }) => [item.sourceType, location.kind]));
  const query = search.trim().toLowerCase();
  const shown = entries.filter(({ item, location, parts }) => {
    if (partId && !parts.has(partId)) return false;
    if (type && item.sourceType !== type) return false;
    return !query || [item.locator, item.excerpt, location.how, location.file, location.where,
      ...[...parts.values()].flatMap(p => [partName(p), p.materialId])].some(value => value.toLowerCase().includes(query));
  });
  return (
    <section className="library panel" aria-label="Source library">
      <div className="library-toolbar">
        <label className="library-search">
          <svg width="18" height="18" viewBox="0 0 20 20" aria-hidden="true"><circle cx="8" cy="8" r="6" /><path d="m13 13 5 5" /></svg>
          <input type="search" aria-label="Search sources" placeholder="Search files, POs, shipments or text" value={search} onChange={e => setSearch(e.target.value)} />
        </label>
        <select aria-label="Source type" value={type} onChange={e => setType(e.target.value)}>
          <option value="">All source types</option>
          {[...types].sort((a, b) => a[1].localeCompare(b[1])).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <select aria-label="Part" value={partId} onChange={e => setPartId(e.target.value)}>
          <option value="">All parts</option>
          {[...details.values()].map(p => <option key={p.id} value={p.id}>{partName(p)} · {p.materialId}</option>)}
        </select>
        <span role="status">{shown.length} of {entries.length} sources</span>
        {(type || partId || search) && (
          <button className="link-btn" type="button" onClick={() => { setSearch(''); setType(''); setPartId(''); }}>Clear filters</button>
        )}
      </div>
      {shown.length ? (
        <>
          <div className="library-head" aria-hidden="true"><span>Source</span><span>Cited text</span><span>Related parts</span></div>
          <ul>{shown.map(entry => <SourceRow key={entry.item.id} entry={entry} query={query} />)}</ul>
        </>
      ) : <p className="empty muted">{entries.length ? 'No sources match your filters.' : 'No sources available.'}</p>}
    </section>
  );
}
