// Dev-only fixture for the evidence viewer (checkpoint B).
// It answers the four evidence routes of the design contract from a JSON file that
// scripts/evidence_fixtures.py builds from local Acme files, so the viewer can be built and
// checked before checkpoint A's backend serves them. Every other /api route still goes to the
// real backend through Vite's proxy. Turn it on with EVIDENCE_FIXTURES=<path to the JSON>.
// The JSON holds Acme data: it lives in .local/ and is never committed.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';

const TYPES = { pdf: 'application/pdf', image: 'image/jpeg', csv: 'text/csv', xlsx: 'application/octet-stream' };

function json(res, status, body) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json');
  res.end(JSON.stringify(body));
}

/** Rows around one Excel row number (the header is row 1, the first data row is row 2). */
function window(table, around, n) {
  const total = table.rows.length + 1;
  const half = Math.floor(n / 2);
  let first = Math.max(2, around - half);
  const last = Math.min(total, first + n - 1);
  first = Math.max(2, last - n + 1);
  const rows = [];
  for (let row = first; row <= last; row += 1) rows.push({ row, cells: table.rows[row - 2] });
  return { header: table.header, rows, total };
}

export function evidenceFixtures(path) {
  return {
    name: 'evidence-fixtures',
    configureServer(server) {
      const load = () => JSON.parse(readFileSync(path, 'utf8'));
      server.middlewares.use((req, res, next) => {
        const url = new URL(req.url ?? '/', 'http://x');
        const p = url.pathname;
        if (req.method !== 'GET') return next();
        let m;
        if ((m = /^\/api\/evidence\/(.+)$/.exec(p))) {
          const rec = load().evidence[decodeURIComponent(m[1])];
          return rec ? json(res, 200, rec) : json(res, 404, { error: 'not_found' });
        }
        if ((m = /^\/api\/documents\/(.+)\/file$/.exec(p))) {
          const doc = load().documents[decodeURIComponent(m[1])];
          if (!doc) return json(res, 404, { error: 'not_found' });
          if (!doc.absPath || !existsSync(doc.absPath)) return json(res, 404, { error: 'file_missing', path: doc.path });
          const bytes = readFileSync(doc.absPath);
          const actual = `sha256:${createHash('sha256').update(bytes).digest('hex')}`;
          if (doc.sha256 && actual !== doc.sha256) return json(res, 409, { error: 'hash_mismatch', expected: doc.sha256, actual });
          res.setHeader('Content-Type', TYPES[doc.kind] ?? 'application/octet-stream');
          return res.end(bytes);
        }
        if ((m = /^\/api\/documents\/(.+)\/rows$/.exec(p))) {
          const data = load();
          const id = decodeURIComponent(m[1]);
          const sheets = data.sheets[id];
          if (!sheets) return json(res, 404, { error: 'not_found' });
          const sheet = url.searchParams.get('sheet') ?? '';
          const table = sheets[sheet] ?? sheets[Object.keys(sheets)[0]];
          const around = Number(url.searchParams.get('around') ?? 2);
          const n = Number(url.searchParams.get('n') ?? 7);
          return json(res, 200, { sheet: sheet || null, sheets: Object.keys(sheets).filter(Boolean), ...window(table, around, n) });
        }
        if ((m = /^\/api\/messages\/(.+)$/.exec(p))) {
          const msg = load().messages[decodeURIComponent(m[1])];
          return msg ? json(res, 200, msg) : json(res, 404, { error: 'not_found' });
        }
        return next();
      });
    },
  };
}
