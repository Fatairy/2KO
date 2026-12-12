// Supplier loop (plan section 13): AI options -> a person picks -> approve & send -> reply -> traced claims
// -> typed update with before/after -> a person accepts -> state shows the email sentence as its source.
import { Fragment, useCallback, useEffect, useState } from 'react';
import { WriteCancelled } from './api';
import { errorText, formatStamp } from './format';
import { loopApi, type Claim, type Evidence, type LoopCase, type LoopCaseSummary, type LoopReply, type LoopUpdate } from './loopApi';
import { useWriter } from './operatorToken';

const FIELD_LABEL: Record<string, string> = {
  confirmed_date: 'Confirmed date',
  quantity: 'Quantity (pcs)',
  status: 'Status',
  eta: 'ETA',
  shipment_status: 'Shipment status',
  partial_date: 'Partial date',
  partial_quantity: 'Partial quantity',
  date: 'Date',
};

const ACTION_LABEL: Record<string, string> = {
  email_supplier: 'Email the supplier',
  accept_supplier_date: 'Accept the supplier date',
  keep_sap: 'Keep SAP',
  escalate_internal: 'Escalate internally',
};

export function LoopListPage() {
  const [cases, setCases] = useState<LoopCaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    loopApi.list().then((r) => setCases(r.cases), (e) => setError(errorText(e)));
  }, []);
  return (
    <section>
      <div className="page-head">
        <h1>Supplier loop</h1>
        <p className="lede">Cases where the supplier has to settle a disagreement. The AI suggests options, you choose, approve the email, and accept what the reply changes.</p>
      </div>
      {error && <p className="notice notice-error">{error}</p>}
      {cases && (
        <ul className="review-list">
          {cases.map((c) => (
            <li key={c.id} className="review-row">
              <a href={`#/loop/${encodeURIComponent(c.id)}`}>
                <strong>{c.title}</strong>
              </a>
              <span className="muted"> · {c.supplier}</span>{' '}
              {c.pendingUpdates > 0 && <span className="badge badge-warn">Update waiting for you</span>}
              {c.reminderReady && <span className="badge badge-warn">Reminder ready to approve</span>}
              {c.updated && <span className="badge badge-ok">Updated from supplier reply</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function LoopCasePage({ caseId }: { caseId: string }) {
  const write = useWriter();
  const [data, setData] = useState<LoopCase | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [focus, setFocus] = useState<string | null>(null);

  const load = useCallback(() => loopApi.get(caseId).then(setData, (e) => setError(errorText(e))), [caseId]);
  useEffect(() => {
    void load();
  }, [load]);

  const run = useCallback(
    async (label: string, action: (token: string) => Promise<LoopCase>) => {
      setBusy(label);
      setError(null);
      try {
        setData(await write(action));
      } catch (e) {
        if (!(e instanceof WriteCancelled)) setError(errorText(e));
        void load();
      } finally {
        setBusy(null);
      }
    },
    [write, load],
  );

  // Reply Reader: while a sent email waits for its answer, check Gmail every 60 s.
  const waiting = !!data && data.sends.some((s) => s.status === 'sent') && data.replies.length === 0;
  useEffect(() => {
    if (!waiting) return;
    const t = window.setInterval(() => void run('Checking Gmail', (tk) => loopApi.sync(caseId, tk)), 60_000);
    return () => window.clearInterval(t);
  }, [waiting, caseId, run]);

  if (!data) return <p>{error ?? 'Loading…'}</p>;
  const ev = new Map(data.evidence.map((e) => [e.id, e]));
  const showEvidence = (id: string) => {
    setFocus(id);
    window.setTimeout(() => document.getElementById(`ev-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 50);
  };
  const draft = data.drafts.find((d) => d.state === 'draft');
  const proposed = data.updates.filter((u) => u.state === 'proposed');

  return (
    <article className="loop">
      <p className="crumbs">
        <a href="#/loop">Supplier loop</a>
      </p>
      <h1>{data.title}</h1>
      <p className="muted">
        {data.supplier.name} · {data.supplier.contactName} &lt;{data.supplier.contactEmail}&gt;
      </p>
      {error && <p className="notice notice-error">{error}</p>}
      {busy && <p className="notice">{busy}…</p>}

      <section className="loop-block">
        <h2>Current state</h2>
        <table className="data-table">
          <thead>
            <tr>
              <th>Field</th>
              <th>Value</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.state).map(([field, st]) => (
              <tr key={field} className={st.source === 'update' ? 'loop-changed' : undefined}>
                <td>{FIELD_LABEL[field] ?? field}</td>
                <td>
                  <strong>{String(st.value)}</strong>
                  {st.source === 'update' && st.erpValue !== st.value && <span className="muted"> (SAP: {String(st.erpValue)})</span>}
                </td>
                <td>
                  {st.evidenceIds.map((id) => (
                    <EvidenceLink key={id} e={ev.get(id)} id={id} onShow={showEvidence} />
                  ))}
                  {st.source === 'update' && <span className="badge badge-ok">accepted from reply</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data.conflict && (
          <p className={data.conflict.status === 'open' ? 'callout' : 'notice'}>
            {data.conflict.status === 'open' ? 'Sources disagree: ' : 'Decided: '}
            {data.conflict.reason}
          </p>
        )}
        <ClaimList claims={data.claims.filter((c) => !c.id.includes(':mail:'))} ev={ev} onShow={showEvidence} />
      </section>

      <section className="loop-block">
        <h2>1 · Options</h2>
        {!data.options && (
          <button className="btn primary" disabled={!!busy} onClick={() => run('Asking the AI for options', (t) => loopApi.options(caseId, t))}>
            Suggest options
          </button>
        )}
        {data.options && (
          <>
            <p className="muted small">
              {data.options.origin === 'model' ? 'Suggested by the AI' : 'Template options (no model)'}
              {data.options.costUsd != null && ` · $${data.options.costUsd.toFixed(4)}`} · {data.options.reason}
            </p>
            <div className="loop-options">
              {data.options.options.map((o) => {
                const chosen = data.options!.chosen_key === o.key;
                return (
                  <div key={o.key} className={`loop-option${o.recommended ? ' recommended' : ''}${chosen ? ' chosen' : ''}`}>
                    <div className="loop-option-head">
                      <strong>{o.title}</strong>
                      {o.recommended && <span className="badge badge-ok">Recommended</span>}
                      {chosen && <span className="badge">Chosen by {data.options!.chosen_by}</span>}
                    </div>
                    <p className="small muted">{ACTION_LABEL[o.action]}</p>
                    <p>{o.change}</p>
                    <p className="small">
                      <strong>Cost and risk:</strong> {o.costRisk}
                    </p>
                    <p className="small">
                      {o.evidenceIds.map((id) => (
                        <EvidenceLink key={id} e={ev.get(id)} id={id} onShow={showEvidence} />
                      ))}
                    </p>
                    {o.email && (
                      <details>
                        <summary className="small">Email it would send</summary>
                        <p className="small">
                          <strong>{o.email.subject}</strong>
                        </p>
                        <p className="pre small">{o.email.body}</p>
                      </details>
                    )}
                    {!data.options!.chosen_key && (
                      <button
                        className={`btn small-btn${o.recommended ? ' primary' : ''}`}
                        disabled={!!busy}
                        onClick={() => run('Recording your choice', (t) => loopApi.choose(caseId, data.options!.id, o.key, t))}
                      >
                        Choose this
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </>
        )}
      </section>

      {(draft || data.sends.length > 0) && (
        <section className="loop-block">
          <h2>2 · Email</h2>
          {draft?.option_key === 'reminder' && (
            <p className="callout">No reply came, so a reminder was drafted automatically in the same thread. It is sent only when you approve it.</p>
          )}
          {data.reminder && !draft && (
            <p className="muted small">
              No reply yet. If none arrives, a reminder is drafted at {formatStamp(data.reminder.dueAt)} for you to approve.
            </p>
          )}
          {draft && <DraftEditor key={`${draft.id}-${draft.revision}`} draft={draft} busy={!!busy} caseId={caseId} run={run} />}
          {data.sends.map((s) => (
            <div key={s.id} className="notice">
              <strong>{s.status === 'sent' ? 'Sent' : s.status === 'simulated' ? 'Simulated send (demo mode)' : s.status}</strong> to {s.recipient} ·
              approved by {s.approved_by} {formatStamp(s.approved_at)}
              {s.message_id && <span className="muted small"> · Gmail message {s.message_id}</span>}
              {s.failure_reason && <p className="warn-text">{s.failure_reason}</p>}
            </div>
          ))}
          {data.sends.some((s) => s.status === 'sent') && (
            <div className="actions">
              <button className="btn" disabled={!!busy} onClick={() => run('Checking Gmail', (t) => loopApi.sync(caseId, t))}>
                Check Gmail replies
              </button>
              {waiting && <span className="muted small">Gmail is checked every minute in the background, even with this page closed.</span>}
            </div>
          )}
          {data.sends.some((s) => s.status === 'simulated') && <PasteReply caseId={caseId} busy={!!busy} run={run} />}
        </section>
      )}

      {data.replies.length > 0 && (
        <section className="loop-block">
          <h2>3 · Supplier reply</h2>
          {data.replies.map((r) => (
            <ReplyView key={r.message_id} r={r} focus={focus} />
          ))}
        </section>
      )}

      {data.updates.length > 0 && (
        <section className="loop-block">
          <h2>4 · Proposed change</h2>
          {data.updates.map((u) => (
            <UpdateCard key={u.id} u={u} ev={ev} onShow={showEvidence} busy={!!busy} run={run} pending={proposed.includes(u)} />
          ))}
        </section>
      )}

      <section className="loop-block">
        <h2>History</h2>
        <ol className="plain-list small">
          {data.events.map((e) => (
            <li key={e.id}>
              {formatStamp(e.at)} · {e.actor} · {e.type.replace(/_/g, ' ')}
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}

type Run = (label: string, action: (token: string) => Promise<LoopCase>) => Promise<void>;

function DraftEditor({ draft, busy, caseId, run }: { draft: LoopCase['drafts'][number]; busy: boolean; caseId: string; run: Run }) {
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const dirty = subject !== draft.subject || body !== draft.body;
  void caseId;
  return (
    <div>
      <p>
        <strong>To:</strong> {draft.recipient}
      </p>
      <label className="field-block">
        Subject
        <input value={subject} onChange={(e) => setSubject(e.target.value)} />
      </label>
      <label className="field-block">
        Body
        <textarea rows={10} value={body} onChange={(e) => setBody(e.target.value)} />
      </label>
      <div className="actions">
        {dirty && (
          <button className="btn" disabled={busy} onClick={() => run('Saving the draft', (t) => loopApi.editDraft(draft.id, draft.revision, subject, body, t))}>
            Save edit
          </button>
        )}
        <button
          className="btn primary"
          disabled={busy || dirty}
          onClick={() => {
            if (window.confirm(`Send this exact email to ${draft.recipient}?\n\n${draft.subject}\n\n${draft.body}`)) {
              void run('Sending', (t) => loopApi.approveSend(draft.id, draft.revision, t));
            }
          }}
        >
          Approve & send
        </button>
        {dirty && <span className="muted small">Save the edit before approving.</span>}
      </div>
    </div>
  );
}

function PasteReply({ caseId, busy, run }: { caseId: string; busy: boolean; run: Run }) {
  const [sender, setSender] = useState('');
  const [body, setBody] = useState('');
  return (
    <details>
      <summary className="small">Paste a supplier reply (demo mode)</summary>
      <label className="field-block">
        From
        <input value={sender} onChange={(e) => setSender(e.target.value)} />
      </label>
      <label className="field-block">
        Reply
        <textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} />
      </label>
      <button className="btn" disabled={busy || !body.trim()} onClick={() => run('Reading the reply', (t) => loopApi.paste(caseId, sender || 'pasted', body, t))}>
        Read reply
      </button>
    </details>
  );
}

function ReplyView({ r, focus }: { r: LoopReply; focus: string | null }) {
  const spans = r.evidence
    .filter((e) => e.locator.kind === 'message_span')
    .map((e) => ({ id: e.id, a: e.locator.charStart!, b: e.locator.charEnd! }))
    .sort((x, y) => x.a - y.a);
  const parts: JSX.Element[] = [];
  let at = 0;
  spans.forEach((s, i) => {
    if (s.a < at) return; // overlapping span: the first one wins
    parts.push(<Fragment key={`t${i}`}>{r.body.slice(at, s.a)}</Fragment>);
    parts.push(
      <mark key={s.id} id={`ev-${s.id}`} className={focus === s.id ? 'loop-mark focus' : 'loop-mark'}>
        {r.body.slice(s.a, s.b)}
      </mark>,
    );
    at = s.b;
  });
  parts.push(<Fragment key="end">{r.body.slice(at)}</Fragment>);
  return (
    <div className="loop-reply">
      <p className="small muted">
        From {r.sender} · {formatStamp(r.received_at)} · {r.origin === 'gmail_metadata' ? `Gmail message ${r.message_id}` : 'pasted'}
        {r.cost_usd != null && ` · read for $${r.cost_usd.toFixed(4)}`}
      </p>
      {r.summary && <p>{r.summary}</p>}
      <div className="loop-mail pre">{parts}</div>
      <ClaimList claims={r.claims} ev={new Map(r.evidence.map((e) => [e.id, e]))} />
    </div>
  );
}

function UpdateCard({ u, ev, onShow, busy, run, pending }: { u: LoopUpdate; ev: Map<string, Evidence>; onShow: (id: string) => void; busy: boolean; run: Run; pending: boolean }) {
  const [reason, setReason] = useState('');
  const args = Object.entries(u.args)
    .filter(([, v]) => v !== null)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(', ');
  return (
    <div className={`loop-update ${u.state}`}>
      <p>
        <code>
          {u.fn}({args})
        </code>{' '}
        <span className="badge">{u.state}</span>
        {u.decided_by && (
          <span className="muted small">
            {' '}
            by {u.decided_by} {formatStamp(u.decided_at)}
          </span>
        )}
      </p>
      <table className="data-table">
        <thead>
          <tr>
            <th>Field</th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          {Object.keys(u.after).map((k) => (
            <tr key={k} className={u.after[k] !== u.before[k] ? 'loop-changed' : undefined}>
              <td>{FIELD_LABEL[k] ?? k}</td>
              <td>{String(u.before[k])}</td>
              <td>
                <strong>{String(u.after[k])}</strong>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {u.warnings.map((w) => (
        <p key={w} className="warn-text small">
          {w}
        </p>
      ))}
      <p className="small">
        Evidence:{' '}
        {u.evidence_ids.map((id) => (
          <EvidenceLink key={id} e={ev.get(id)} id={id} onShow={onShow} />
        ))}
      </p>
      {pending && (
        <div className="actions">
          <input placeholder="Reason (optional)" value={reason} onChange={(e) => setReason(e.target.value)} />
          <button className="btn primary" disabled={busy} onClick={() => run('Applying the change', (t) => loopApi.decide(u.id, 'accept', reason || 'accepted', t))}>
            Accept change
          </button>
          <button className="btn danger" disabled={busy} onClick={() => run('Rejecting', (t) => loopApi.decide(u.id, 'reject', reason || 'rejected', t))}>
            Reject
          </button>
        </div>
      )}
    </div>
  );
}

function ClaimList({ claims, ev, onShow }: { claims: Claim[]; ev: Map<string, Evidence>; onShow?: (id: string) => void }) {
  if (!claims.length) return null;
  return (
    <ul className="evidence-list small">
      {claims.map((c) => (
        <li key={c.id}>
          <strong>{FIELD_LABEL[c.field] ?? c.field}</strong>
          {c.milestone && <span className="muted"> ({c.milestone})</span>}: <strong>{String(c.value)}</strong>{' '}
          <span className={c.verification === 'verified' ? 'badge badge-ok' : c.verification === 'disputed' ? 'badge badge-warn' : 'badge badge-risk'}>
            {c.verification}
          </span>
          {c.quote && <span className="muted"> “{c.quote}”</span>}{' '}
          {onShow && c.evidenceIds.map((id) => <EvidenceLink key={id} e={ev.get(id)} id={id} onShow={onShow} />)}
          {c.meaning && <span className="muted"> · {c.meaning}</span>}
        </li>
      ))}
    </ul>
  );
}

function EvidenceLink({ e, id, onShow }: { e: Evidence | undefined; id: string; onShow: (id: string) => void }) {
  if (!e) return <span className="muted small">{id} </span>;
  const where =
    e.locator.kind === 'message_span'
      ? 'Supplier email'
      : e.locator.kind === 'table_row'
        ? `${e.file.split('/').pop()} row ${e.locator.row}`
        : `${e.file.split('/').pop()} p.${e.locator.page}`;
  return (
    <button className="link-btn loop-ev" title={e.excerpt} onClick={() => onShow(id)}>
      {where}: “{e.excerpt.length > 60 ? `${e.excerpt.slice(0, 60)}…` : e.excerpt}”
    </button>
  );
}
