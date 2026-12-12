// Supplier decisions (checkpoint E, plan section 13) in Karim E's decision card "C · recommendation first":
// the AI's 2–4 options, recommended first -> Draft option N -> the letter with one gate -> the supplier's reply
// with the claimed sentence marked -> the typed update, before/after -> a person accepts or rejects.
import { Fragment, useCallback, useEffect, useState } from 'react';
import { WriteCancelled } from './api';
import { Badge } from './components';
import { errorText, formatStampShort } from './format';
import { loopApi, type Claim, type Evidence, type LoopCase, type LoopCaseSummary, type LoopOption, type LoopReply, type LoopUpdate } from './loopApi';
import { useWriter } from './operatorToken';

const FIELD: Record<string, string> = {
  confirmed_date: 'Confirmed date',
  quantity: 'Quantity',
  status: 'Status',
  eta: 'ETA',
  shipment_status: 'Shipment status',
  partial_date: 'Partial date',
  partial_quantity: 'Partial quantity',
  date: 'Date',
};

const EFFECT: Record<LoopOption['action'], string> = {
  email_supplier: 'Asks the supplier',
  accept_supplier_date: 'Changes the date now',
  keep_sap: 'No change',
  escalate_internal: 'Goes to a colleague',
};

type Run = (label: string, action: (token: string) => Promise<LoopCase>) => Promise<void>;

/** Home card for Felix: every supplier decision that is open, one decision card each. */
export function SupplierDecisions() {
  const [cases, setCases] = useState<LoopCaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    loopApi.list().then((r) => setCases(r.cases), (e) => setError(errorText(e)));
  }, []);
  return (
    <section className="panel home-card" aria-label="Supplier decisions">
      <header className="panel-head">
        <h2>
          Supplier decisions
          {cases && <span className="home-count">{cases.length}</span>}
        </h2>
      </header>
      <div className="home-body stack">
        {error && <p className="notice notice-error">{error}</p>}
        {cases?.length === 0 && <p className="home-empty muted">No confirmation disagrees with SAP.</p>}
        {cases?.map((c) => <DecisionCard key={c.id} caseId={c.id} />)}
      </div>
    </section>
  );
}

export function DecisionCard({ caseId }: { caseId: string }) {
  const write = useWriter();
  const [data, setData] = useState<LoopCase | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pick, setPick] = useState<string | null>(null);

  const load = useCallback(() => loopApi.get(caseId).then(setData, (e) => setError(errorText(e))), [caseId]);
  useEffect(() => {
    void load();
  }, [load]);

  const run: Run = useCallback(
    async (label, action) => {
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

  if (!data) return <p className="muted small">{error ?? 'Loading…'}</p>;
  const ev = new Map(data.evidence.map((e) => [e.id, e]));
  const draft = data.drafts.find((d) => d.state === 'draft');
  const sent = data.sends.filter((s) => s.status === 'sent' || s.status === 'simulated');

  return (
    <article className="card stack" aria-label={data.title}>
      <header className="card-head">
        <h3>{data.title}</h3>
        <span className="muted small">
          {data.supplier.name} · {data.supplier.contactName}
        </span>
      </header>
      {error && <p className="notice notice-error">{error}</p>}
      {busy && (
        <p className="muted small" role="status">
          {busy}…
        </p>
      )}

      <Sources claims={data.claims.filter((c) => !c.id.includes(':mail:'))} ev={ev} />

      {!data.options ? (
        <div className="actions">
          <button type="button" className="btn primary" disabled={!!busy} onClick={() => run('Asking the AI for options', (t) => loopApi.options(caseId, t))}>
            Suggest options
          </button>
        </div>
      ) : (
        <Options data={data} busy={!!busy} pick={pick} setPick={setPick} run={run} />
      )}

      {draft && <Letter key={`${draft.id}-${draft.revision}`} draft={draft} busy={!!busy} run={run} />}

      {sent.map((s) => (
        <p key={s.id} className="notice notice-ok small">
          {s.status === 'simulated' ? 'Demo mode: simulated send' : 'Sent'} to {s.recipient}, approved by {s.approved_by} {formatStampShort(s.approved_at)}
          {s.message_id ? ` · Gmail ${s.message_id}` : ''}
        </p>
      ))}
      {sent.length > 0 && data.replies.length === 0 && (
        <div className="actions">
          {sent.some((s) => s.status === 'sent') && (
            <button type="button" className="btn" disabled={!!busy} onClick={() => run('Checking Gmail', (t) => loopApi.sync(caseId, t))}>
              Check Gmail replies
            </button>
          )}
          {data.reminder && (
            <span className="muted small">
              Gmail is checked every minute. With no reply, a reminder is drafted {formatStampShort(data.reminder.dueAt)} for you to approve.
            </span>
          )}
        </div>
      )}
      {sent.some((s) => s.status === 'simulated') && data.replies.length === 0 && <PasteReply caseId={caseId} busy={!!busy} run={run} />}

      {data.replies.map((r) => (
        <Reply key={r.message_id} r={r} />
      ))}

      {data.updates
        .filter((u) => u.state !== 'superseded')
        .map((u) => (
          <Proposal key={u.id} u={u} busy={!!busy} run={run} />
        ))}
    </article>
  );
}

function Sources({ claims, ev }: { claims: Claim[]; ev: Map<string, Evidence> }) {
  if (claims.length < 2) return null;
  return (
    <div className="claims-pair">
      {claims.map((c) => {
        const e = ev.get(c.evidenceIds[0]);
        return (
          <div key={c.id} className="claim">
            <span className="muted small">{c.meaning ?? c.milestone}</span>
            <br />
            <strong>{String(c.value)}</strong>
            <br />
            <span className="muted small">{e ? where(e) : ''}</span>
          </div>
        );
      })}
    </div>
  );
}

function where(e: Evidence): string {
  const file = e.file.split('/').pop();
  if (e.locator.kind === 'table_row') return `${file} · row ${e.locator.row}`;
  if (e.locator.kind === 'page_box') return `${file} · page ${e.locator.page}`;
  return `email ${e.locator.messageId} · characters ${e.locator.charStart}–${e.locator.charEnd}`;
}

function Options({ data, busy, pick, setPick, run }: { data: LoopCase; busy: boolean; pick: string | null; setPick: (k: string | null) => void; run: Run }) {
  const o = data.options!;
  const ordered = [...o.options].sort((a, b) => Number(b.recommended) - Number(a.recommended));
  const rec = ordered[0];
  const chosen = o.chosen_key;
  const selected = chosen ?? pick ?? rec.key;
  return (
    <article className="rec-card" aria-label="Options, recommended first">
      <header className="rec-head">
        <h4>Recommended: {rec.title.charAt(0).toLowerCase() + rec.title.slice(1)}</h4>
        <p className="muted">
          {o.reason}
          {o.origin === 'model' ? ` · suggested by the AI${o.costUsd != null ? ` for $${o.costUsd.toFixed(4)}` : ''}` : ' · template options'}
        </p>
      </header>
      <table className="rec-options">
        <caption className="sr-only">Options, recommended first</caption>
        <tbody>
          {ordered.map((opt, i) => (
            <tr key={opt.key} className={opt.key === selected ? 'is-rec' : undefined}>
              <td className="rec-n">{i + 1}</td>
              <td>
                <span className="rec-what">{opt.title}</span>
                <span className="muted small">
                  {opt.change} {opt.costRisk}
                </span>
                {opt.email && (
                  <details className="inline-details">
                    <summary className="small">The email it would send</summary>
                    <p className="small">
                      <strong>{opt.email.subject}</strong>
                    </p>
                    <p className="pre small">{opt.email.body}</p>
                  </details>
                )}
              </td>
              <td className={`rec-effect${opt.action === 'email_supplier' ? ' is-ok' : ''}`}>{EFFECT[opt.action]}</td>
              <td className="rec-act">
                {chosen === opt.key ? (
                  <Badge tone="ok">Chosen by {o.chosen_by}</Badge>
                ) : !chosen && opt.key === selected ? (
                  <button
                    type="button"
                    className="btn primary"
                    disabled={busy}
                    onClick={() => run('Recording your choice', (t) => loopApi.choose(data.id, o.id, opt.key, t))}
                  >
                    {opt.action === 'email_supplier' ? `Draft option ${i + 1}` : `Choose option ${i + 1}`}
                  </button>
                ) : !chosen ? (
                  <button type="button" className="btn small-btn" disabled={busy} onClick={() => setPick(opt.key)}>
                    Choose another
                  </button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </article>
  );
}

function Letter({ draft, busy, run }: { draft: LoopCase['drafts'][number]; busy: boolean; run: Run }) {
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  return (
    <section className="step stack" aria-label="Email for approval">
      <h4 className="send-title">{draft.option_key === 'reminder' ? 'Reminder, drafted because no reply came' : 'Email for approval'}</h4>
      <p className="small">
        <strong>To</strong> {draft.recipient}
      </p>
      {editing ? (
        <>
          <label className="field-block">
            Subject
            <input value={subject} onChange={(e) => setSubject(e.target.value)} />
          </label>
          <label className="field-block">
            Body
            <textarea rows={9} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
        </>
      ) : (
        <>
          <p className="small">
            <strong>Subject</strong> {draft.subject}
          </p>
          <p className="pre excerpt">{draft.body}</p>
        </>
      )}
      <div className="actions">
        {editing ? (
          <button
            type="button"
            className="btn primary"
            disabled={busy}
            onClick={() => {
              setEditing(false);
              void run('Saving the edit', (t) => loopApi.editDraft(draft.id, draft.revision, subject, body, t));
            }}
          >
            Save edit
          </button>
        ) : (
          <>
            <button
              type="button"
              className="btn primary"
              disabled={busy}
              onClick={() => {
                if (window.confirm(`Send this exact email to ${draft.recipient}?\n\n${draft.subject}\n\n${draft.body}`)) {
                  void run('Sending', (t) => loopApi.approveSend(draft.id, draft.revision, t));
                }
              }}
            >
              Approve and send
            </button>
            <button type="button" className="btn" disabled={busy} onClick={() => setEditing(true)}>
              Edit
            </button>
          </>
        )}
      </div>
    </section>
  );
}

function PasteReply({ caseId, busy, run }: { caseId: string; busy: boolean; run: Run }) {
  const [sender, setSender] = useState('');
  const [body, setBody] = useState('');
  return (
    <details className="inline-details">
      <summary className="small">Demo mode: paste the supplier's reply</summary>
      <label className="field-block">
        From
        <input value={sender} onChange={(e) => setSender(e.target.value)} />
      </label>
      <label className="field-block">
        Reply
        <textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} />
      </label>
      <div className="actions">
        <button type="button" className="btn" disabled={busy || !body.trim()} onClick={() => run('Reading the reply', (t) => loopApi.paste(caseId, sender || 'supplier', body, t))}>
          Read reply
        </button>
      </div>
    </details>
  );
}

function Reply({ r }: { r: LoopReply }) {
  const spans = r.evidence
    .filter((e) => e.locator.kind === 'message_span')
    .map((e) => ({ id: e.id, a: e.locator.charStart!, b: e.locator.charEnd! }))
    .sort((x, y) => x.a - y.a);
  const parts: JSX.Element[] = [];
  let at = 0;
  spans.forEach((s, i) => {
    if (s.a < at) return;
    parts.push(<Fragment key={`t${i}`}>{r.body.slice(at, s.a)}</Fragment>);
    parts.push(
      <mark key={s.id} className="marker" id={`ev-${s.id}`}>
        {r.body.slice(s.a, s.b)}
      </mark>,
    );
    at = s.b;
  });
  parts.push(<Fragment key="end">{r.body.slice(at)}</Fragment>);
  return (
    <section className="step stack" aria-label="Supplier reply">
      <h4 className="send-title">Reply from {r.sender}</h4>
      <p className="muted small">
        {formatStampShort(r.received_at)} · {r.origin === 'gmail_metadata' ? `Gmail ${r.message_id}` : 'pasted reply'}
        {r.cost_usd != null ? ` · read for $${r.cost_usd.toFixed(4)}` : ''}
      </p>
      {r.summary && <p className="review-sentence">{r.summary}</p>}
      <div className="pre reply-quote">{parts}</div>
      <ul className="plain-list small">
        {r.claims.map((c) => (
          <li key={c.id}>
            {FIELD[c.field] ?? c.field}: <strong>{String(c.value)}</strong>{' '}
            <Badge tone={c.verification === 'verified' ? 'ok' : 'warn'}>{c.verification === 'verified' ? 'found in the email' : 'not found, check it'}</Badge>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Proposal({ u, busy, run }: { u: LoopUpdate; busy: boolean; run: Run }) {
  const args = Object.entries(u.args)
    .filter(([, v]) => v !== null)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(', ');
  return (
    <section className="step stack before-after" aria-label="Proposed change">
      <h4 className="send-title">
        Proposed change{' '}
        <Badge tone={u.state === 'accepted' ? 'ok' : u.state === 'rejected' ? 'risk' : 'warn'}>
          {u.state === 'proposed' ? 'waiting for your decision' : `${u.state} by ${u.decided_by}`}
        </Badge>
      </h4>
      <p className="muted small">
        <code>
          {u.fn}({args})
        </code>
      </p>
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Now</th>
            <th scope="col">After</th>
          </tr>
        </thead>
        <tbody>
          {Object.keys(u.after).map((k) => (
            <tr key={k}>
              <td>{FIELD[k] ?? k}</td>
              <td>{u.after[k] !== u.before[k] ? <s>{String(u.before[k])}</s> : String(u.before[k])}</td>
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
      {u.state === 'proposed' && (
        <div className="actions">
          <button type="button" className="btn primary" disabled={busy} onClick={() => run('Applying the change', (t) => loopApi.decide(u.id, 'accept', 'accepted from the supplier reply', t))}>
            Accept change
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => run('Rejecting', (t) => loopApi.decide(u.id, 'reject', 'rejected', t))}>
            Reject
          </button>
        </div>
      )}
    </section>
  );
}
