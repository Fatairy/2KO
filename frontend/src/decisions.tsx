// Supplier decisions (checkpoint E, plan section 13) as Karim E's decision card "C · recommendation first".
// One line per step, one big button per step; cost, risk, evidence and mail text sit behind Details or an (i).
import { Fragment, useCallback, useEffect, useState } from 'react';
import { WriteCancelled } from './api';
import { Disclosure, MailIcon } from './components';
import { errorText, formatStampShort } from './format';
import { loopApi, type Claim, type Evidence, type LoopCase, type LoopCaseSummary, type LoopOption, type LoopReply, type LoopUpdate } from './loopApi';
import { useWriter } from './operatorToken';

const FIELD: Record<string, string> = {
  confirmed_date: 'Date',
  quantity: 'Quantity',
  status: 'Status',
  eta: 'ETA',
  shipment_status: 'Shipment',
  partial_date: 'Partial date',
  partial_quantity: 'Partial qty',
  date: 'Date',
};

const EFFECT: Record<LoopOption['action'], string> = {
  email_supplier: 'Asks the supplier',
  accept_supplier_date: 'Changes the date now',
  keep_sap: 'No change',
  escalate_internal: 'Goes to a colleague',
};

type Run = (label: string, action: (token: string) => Promise<LoopCase>) => Promise<void>;

/** Home card for Felix: every open supplier decision, one decision card each. */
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
  const ms = data.mailState;

  return (
    <article className="card stack" aria-label={data.title} aria-busy={busy ? true : undefined}>
      <header className="card-head">
        <h3>
          {ms && <MailIcon dir={ms.state === 'replied' ? 'received' : 'sent'} state={ms.state} />} {data.title}
        </h3>
        <span className="muted small" title={`${data.supplier.contactName} · ${data.supplier.contactEmail}`}>
          {data.supplier.name}
        </span>
      </header>
      {error && <p className="notice notice-error">{error}</p>}

      {!data.options ? (
        <div className="actions">
          <button type="button" className="btn primary large" disabled={!!busy} onClick={() => run('options', (t) => loopApi.options(caseId, t))}>
            {busy === 'options' ? 'Thinking…' : 'Suggest options'}
          </button>
        </div>
      ) : (
        <Options data={data} ev={ev} busy={!!busy} run={run} />
      )}

      {draft && <Letter key={`${draft.id}-${draft.revision}`} draft={draft} busy={!!busy} run={run} />}

      {sent.map((s) => (
        <p key={s.id} className="loop-line small">
          <MailIcon dir="sent" state={data.replies.length ? undefined : ms?.state === 'reminder_due' ? 'reminder_due' : 'waiting'} />
          <span className="grow">
            {s.recipient}
            {s.status === 'simulated' && <span className="muted"> · demo</span>}
          </span>
          <span className="muted" title={`Approved by ${s.approved_by}${s.message_id ? ` · Gmail ${s.message_id}` : ''}`}>
            {formatStampShort(s.approved_at)}
          </span>
        </p>
      ))}
      {sent.length > 0 && data.replies.length === 0 && (
        <div className="actions">
          {sent.some((s) => s.status === 'sent') && (
            <button type="button" className="btn small-btn" disabled={!!busy} onClick={() => run('sync', (t) => loopApi.sync(caseId, t))}>
              Check now
            </button>
          )}
          {data.reminder && (
            <span className="info" title={`Gmail is checked every minute. With no reply, a reminder is drafted ${formatStampShort(data.reminder.dueAt)} for your approval.`}>
              (i)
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

function where(e: Evidence): string {
  const file = e.file.split('/').pop();
  if (e.locator.kind === 'table_row') return `${file} · row ${e.locator.row}`;
  if (e.locator.kind === 'page_box') return `${file} · page ${e.locator.page}`;
  return `email ${e.locator.messageId} · characters ${e.locator.charStart}–${e.locator.charEnd}`;
}

function Options({ data, ev, busy, run }: { data: LoopCase; ev: Map<string, Evidence>; busy: boolean; run: Run }) {
  const o = data.options!;
  const ordered = [...o.options].sort((a, b) => Number(b.recommended) - Number(a.recommended));
  const rec = ordered[0];
  const chosen = o.chosen_key;
  const sources: Claim[] = data.claims.filter((c) => !c.id.includes(':mail:'));
  const choose = (opt: LoopOption) => run('choose', (t) => loopApi.choose(data.id, o.id, opt.key, t));
  return (
    <article className="rec-card" aria-label="Options, recommended first">
      <header className="rec-head">
        <h4>
          Recommended: {rec.title.charAt(0).toLowerCase() + rec.title.slice(1)}{' '}
          <span className="info" title={o.reason}>
            (i)
          </span>
        </h4>
      </header>
      <table className="rec-options">
        <caption className="sr-only">Options, recommended first</caption>
        <tbody>
          {ordered.map((opt, i) => (
            <tr key={opt.key} className={(chosen ?? rec.key) === opt.key ? 'is-rec' : undefined}>
              <td className="rec-n">{i + 1}</td>
              <td>
                <span className="rec-what">{opt.title}</span>
              </td>
              <td className={`rec-effect${opt.action === 'email_supplier' ? ' is-ok' : ''}`}>{EFFECT[opt.action]}</td>
              <td className="rec-act">
                {chosen === opt.key ? (
                  <span className="muted small" title={`Chosen by ${o.chosen_by}`}>
                    ✓
                  </span>
                ) : chosen ? null : i === 0 ? (
                  <button type="button" className="btn primary large" disabled={busy} onClick={() => void choose(opt)}>
                    {opt.action === 'email_supplier' ? `Draft option ${i + 1}` : `Choose option ${i + 1}`}
                  </button>
                ) : (
                  <button type="button" className="btn small-btn" disabled={busy} onClick={() => void choose(opt)}>
                    Choose
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Disclosure title="Details" hint={o.origin === 'model' ? `AI${o.costUsd != null ? ` · $${o.costUsd.toFixed(4)}` : ''}` : 'template'}>
        <ul className="plain-list small stack">
          {sources.map((c) => {
            const e = ev.get(c.evidenceIds[0]);
            return (
              <li key={c.id}>
                {c.meaning ?? c.milestone}: <strong>{String(c.value)}</strong> <span className="muted">{e ? where(e) : ''}</span>
              </li>
            );
          })}
          {ordered.map((opt, i) => (
            <li key={opt.key}>
              <strong>{i + 1}.</strong> {opt.change} <span className="muted">{opt.costRisk}</span>
              {opt.email && (
                <p className="pre excerpt">
                  {opt.email.subject}
                  {'\n\n'}
                  {opt.email.body}
                </p>
              )}
            </li>
          ))}
        </ul>
      </Disclosure>
    </article>
  );
}

function Letter({ draft, busy, run }: { draft: LoopCase['drafts'][number]; busy: boolean; run: Run }) {
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const reminder = draft.option_key === 'reminder';
  return (
    <section className="stack" aria-label="Email for approval">
      <p className="loop-line">
        <MailIcon dir="sent" state={reminder ? 'reminder_due' : 'draft'} title={reminder ? 'Reminder: no reply came' : 'Email for approval'} />
        <span className="grow">
          <strong>{draft.subject}</strong> <span className="muted small">→ {draft.recipient}</span>
        </span>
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
        <Disclosure title="Email text">
          <p className="pre excerpt">{draft.body}</p>
        </Disclosure>
      )}
      <div className="actions">
        {editing ? (
          <button
            type="button"
            className="btn primary large"
            disabled={busy}
            onClick={() => {
              setEditing(false);
              void run('edit', (t) => loopApi.editDraft(draft.id, draft.revision, subject, body, t));
            }}
          >
            Save
          </button>
        ) : (
          <>
            <button
              type="button"
              className="btn primary large"
              disabled={busy}
              onClick={() => {
                if (window.confirm(`Send this exact email to ${draft.recipient}?\n\n${draft.subject}\n\n${draft.body}`)) {
                  void run('send', (t) => loopApi.approveSend(draft.id, draft.revision, t));
                }
              }}
            >
              Approve &amp; send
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
    <Disclosure title="Paste a reply" hint="demo">
      <label className="field-block">
        From
        <input value={sender} onChange={(e) => setSender(e.target.value)} />
      </label>
      <label className="field-block">
        Reply
        <textarea rows={6} value={body} onChange={(e) => setBody(e.target.value)} />
      </label>
      <div className="actions">
        <button type="button" className="btn" disabled={busy || !body.trim()} onClick={() => run('paste', (t) => loopApi.paste(caseId, sender || 'supplier', body, t))}>
          Read reply
        </button>
      </div>
    </Disclosure>
  );
}

/** The reply body with the given spans marked. */
function Marked({ body, spans }: { body: string; spans: { id: string; a: number; b: number }[] }) {
  const parts: JSX.Element[] = [];
  let at = 0;
  [...spans]
    .sort((x, y) => x.a - y.a)
    .forEach((s, i) => {
      if (s.a < at) return;
      parts.push(<Fragment key={`t${i}`}>{body.slice(at, s.a)}</Fragment>);
      parts.push(
        <mark key={s.id} className="marker">
          {body.slice(s.a, s.b)}
        </mark>,
      );
      at = s.b;
    });
  parts.push(<Fragment key="end">{body.slice(at)}</Fragment>);
  return <div className="pre reply-quote">{parts}</div>;
}

function Reply({ r }: { r: LoopReply }) {
  const [open, setOpen] = useState<string | null>(null);
  const span = (ids: string[]) =>
    r.evidence
      .filter((e) => ids.includes(e.id) && e.locator.kind === 'message_span')
      .map((e) => ({ id: e.id, a: e.locator.charStart!, b: e.locator.charEnd! }));
  const shown = r.claims.find((c) => c.id === open);
  return (
    <section className="stack" aria-label="Supplier reply">
      <p className="loop-line">
        <MailIcon dir="received" state="replied" />
        {r.claims.map((c) => (
          <span key={c.id} className="small">
            {FIELD[c.field] ?? c.field} <strong className={c.verification === 'verified' ? undefined : 'warn-text'}>{String(c.value)}</strong>
            <button
              type="button"
              className="mail-btn"
              aria-expanded={open === c.id}
              title={c.verification === 'verified' ? 'Show the sentence in the email' : 'Not found word for word: check the email'}
              onClick={() => setOpen(open === c.id ? null : c.id)}
            >
              <MailIcon dir="received" title="Show the sentence in the email" />
            </button>
          </span>
        ))}
        <span className="grow" />
        <span className="muted small" title={`${r.sender}${r.cost_usd != null ? ` · read for $${r.cost_usd.toFixed(4)}` : ''}${r.summary ? `\n${r.summary}` : ''}`}>
          {formatStampShort(r.received_at)}
        </span>
      </p>
      {shown && <Marked body={r.body} spans={span(shown.evidenceIds)} />}
      {!shown && (
        <Disclosure title="Whole email">
          <Marked body={r.body} spans={span(r.evidence.map((e) => e.id))} />
        </Disclosure>
      )}
    </section>
  );
}

function Proposal({ u, busy, run }: { u: LoopUpdate; busy: boolean; run: Run }) {
  const changed = Object.keys(u.after).filter((k) => u.after[k] !== u.before[k]);
  const args = Object.entries(u.args)
    .filter(([, v]) => v !== null)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(', ');
  return (
    <section className="stack" aria-label="Proposed change">
      <p className="loop-line">
        {changed.map((k) => (
          <span key={k}>
            {FIELD[k] ?? k} <s className="muted">{String(u.before[k])}</s> → <strong>{String(u.after[k])}</strong>
          </span>
        ))}
        {changed.length === 0 && <span className="muted">No field changes</span>}
        {u.warnings.length > 0 && (
          <span className="info warn-text" title={u.warnings.join('\n')}>
            ⚠
          </span>
        )}
        <span className="info" title={`${u.fn}(${args})`}>
          (i)
        </span>
      </p>
      {u.state === 'proposed' ? (
        <div className="actions">
          <button type="button" className="btn primary large" disabled={busy} onClick={() => run('accept', (t) => loopApi.decide(u.id, 'accept', 'accepted from the supplier reply', t))}>
            Accept update
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => run('reject', (t) => loopApi.decide(u.id, 'reject', 'rejected', t))}>
            Reject
          </button>
        </div>
      ) : (
        <p className={`small ${u.state === 'accepted' ? 'muted' : 'warn-text'}`} title={u.decided_at ? formatStampShort(u.decided_at) : undefined}>
          {u.state === 'accepted' ? '✓ Accepted' : '✕ Rejected'} by {u.decided_by}
        </p>
      )}
    </section>
  );
}
