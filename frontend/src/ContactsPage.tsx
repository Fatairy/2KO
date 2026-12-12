import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, ApiError, type ContactMessage, type SupplierContact } from './api';
import { errorText, formatStampShort } from './format';
import { PageHead } from './PageHead';
import './contacts.css';

const searchText = (value: string) => value.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
const noSubject = '(No subject)';
const maxSubject = 200;
const maxBody = 20_000;

/** Milliseconds since the epoch, comparable across time zones; a message without a date sorts last. */
const stamp = (message: ContactMessage) => {
  const t = message.at ? Date.parse(message.at) : NaN;
  return Number.isNaN(t) ? -Infinity : t;
};
const newestFirst = (a: ContactMessage, b: ContactMessage) => stamp(b) - stamp(a) || b.id.localeCompare(a.id);

/** Conversations newest first, and inside each one the newest message first. */
function conversations(messages: ContactMessage[]) {
  const grouped = new Map<string, ContactMessage[]>();
  for (const message of messages) {
    const id = message.threadId ? `thread-${message.threadId}` : `message-${message.id}`;
    const group = grouped.get(id);
    if (group) group.push(message);
    else grouped.set(id, [message]);
  }
  const threads = [...grouped.entries()].map(([id, group]) => [id, [...group].sort(newestFirst)] as [string, ContactMessage[]]);
  return threads.sort(([, a], [, b]) => newestFirst(a[0], b[0]));
}

export function ContactsPage() {
  const [directory, setDirectory] = useState<Awaited<ReturnType<typeof api.contacts>> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState('');

  useEffect(() => {
    let active = true;
    setError(null);
    api.contacts().then(result => {
      if (active) setDirectory(result);
    }, err => {
      if (active) setError(errorText(err));
    });
    return () => { active = false; };
  }, [attempt]);

  const contacts = directory?.contacts ?? [];
  const term = searchText(query.trim());
  const matches = contacts.filter(contact =>
    [contact.name, contact.company, contact.role, contact.category, contact.location, contact.email]
      .some(value => searchText(value).includes(term)),
  );
  const selected = contacts.find(contact => contact.id === selectedId) ?? contacts[0];

  return <>
    <PageHead title="Contacts" lead="Find supplier contacts and manage their email conversations from one place." />
    <div className="contacts-layout">
      <section className="panel contacts-directory" aria-labelledby="supplier-directory-heading">
        <div className="contacts-panel-pad contacts-directory-head">
          <h2 id="supplier-directory-heading">Supplier directory</h2>
          <label className="field-block contacts-search">
            <span>Search contacts</span>
            <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Name, company or email" />
          </label>
        </div>
        {error ? <div className="contacts-panel-pad contacts-state">
          <div className="notice notice-error" role="alert">{error}</div>
          <button type="button" className="btn small-btn" onClick={() => setAttempt(n => n + 1)}>Try again</button>
        </div> : !directory ? <p className="contacts-panel-pad muted" role="status">Loading contacts…</p> :
          matches.length === 0 ? <p className="contacts-panel-pad muted" role="status">{term ? 'No supplier contacts match your search.' : 'No supplier contacts are available.'}</p> :
          <ul className="contacts-directory-list">
            {matches.map(contact => <li key={contact.id}>
              <button type="button" className="contacts-contact" aria-pressed={selected?.id === contact.id} onClick={() => setSelectedId(contact.id)}>
                <span className="contacts-contact-name">{contact.name}</span>
                <span className="contacts-company">{contact.company}</span>
                <span className="small muted">{contact.location} · {contact.category}</span>
              </button>
            </li>)}
          </ul>}
      </section>
      {selected && directory && <SupplierInbox key={selected.id} contact={selected} mailEnabled={directory.mailEnabled} />}
    </div>
  </>;
}

type NewMessage = { subject: string; body: string; replyToMessageId: string | null };
type Notice = { tone: 'ok' | 'error'; text: string };
type Delivery = 'ready' | 'sending' | 'unknown' | 'connection_lost';

function SupplierInbox({ contact, mailEnabled }: { contact: SupplierContact; mailEnabled: boolean }) {
  const [mail, setMail] = useState<Awaited<ReturnType<typeof api.contactMessages>> | null>(null);
  const [mailError, setMailError] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState<NewMessage | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [delivery, setDelivery] = useState<Delivery>('ready');
  const [submitting, setSubmitting] = useState(false);
  const requestId = useRef<string | null>(null);
  const busy = useRef(false);
  const firstField = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setMailError(null);
    api.contactMessages(contact.id).then(result => {
      if (active) { setMail(result); setLoading(false); }
    }, err => {
      if (active) { setMailError(errorText(err)); setLoading(false); }
    });
    return () => { active = false; };
  }, [contact.id, refresh]);

  const drafting = draft !== null;
  useEffect(() => {
    if (drafting) firstField.current?.focus();
  }, [drafting]);

  const openCompose = (reply?: ContactMessage) => {
    requestId.current = null;
    setDelivery('ready');
    setNotice(null);
    setDraft({ subject: reply?.subject ?? '', body: '', replyToMessageId: reply?.id ?? null });
  };

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy.current || !mailEnabled || !draft?.subject.trim() || !draft.body.trim()) return;
    busy.current = true;
    setSubmitting(true);
    try {
      const id = requestId.current ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
      requestId.current = id;
      const result = await api.sendContactMessage(contact.id, { ...draft, requestId: id });
      if (result.status === 'sent') {
        setNotice({ tone: 'ok', text: `Email sent to ${contact.name}.` });
        setDraft(null);
        setRefresh(n => n + 1);
      } else if (result.status === 'failed') {
        requestId.current = null;
        setDelivery('ready');
        setNotice({ tone: 'error', text: result.detail ?? 'Email delivery failed. Review the message and try again.' });
      } else if (result.status === 'delivery_unknown') {
        setDelivery('unknown');
        setNotice({ tone: 'error', text: 'Gmail delivery is unconfirmed. Refresh the conversation and check Sent before sending again.' });
      } else {
        setDelivery('sending');
        setNotice({ tone: 'error', text: 'Email is still being sent. Check the send status in a moment.' });
      }
    } catch (err) {
      if (err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 408) {
        requestId.current = null;
        setDelivery('ready');
        setNotice({ tone: 'error', text: errorText(err) });
      } else {
        setDelivery('connection_lost');
        setNotice({ tone: 'error', text: 'The send result could not be confirmed. Retry the same request to recover its status.' });
      }
    } finally {
      busy.current = false;
      setSubmitting(false);
    }
  };

  const term = searchText(query.trim());
  const threads = conversations(mail?.messages ?? []).filter(([, group]) => !term || group.some(message =>
    searchText(`${message.subject} ${message.body}`).includes(term),
  ));
  const frozen = delivery !== 'ready' || submitting;
  const warning = mailError ?? mail?.warning;
  const sendLabel = submitting ? 'Sending…' : delivery === 'sending' ? 'Check send status' :
    delivery === 'connection_lost' ? 'Retry same send' : 'Send email';

  return <section className="panel contacts-inbox" aria-labelledby="contact-heading">
    <header className="contacts-panel-pad contacts-inbox-head">
      <div>
        <h2 id="contact-heading">{contact.name}</h2>
        <p>{contact.role}, {contact.company}</p>
        <p className="contacts-address muted">{contact.email}</p>
      </div>
      <button type="button" className="btn primary" onClick={() => openCompose()} disabled={!mailEnabled || drafting}>Write email</button>
    </header>
    <div className="contacts-panel-pad contacts-inbox-content">
      {notice && <div className={`notice notice-${notice.tone}`} role={notice.tone === 'error' ? 'alert' : 'status'}>{notice.text}</div>}
      {!mailEnabled && <p className="muted small">Connect the team Gmail mailbox in live mode to send email.</p>}
      {draft && <form className="contacts-compose" onSubmit={send} aria-labelledby="compose-heading">
        <h3 id="compose-heading">{draft.replyToMessageId ? 'Reply to conversation' : 'New email'}</h3>
        <p className="contacts-address"><strong>To</strong> {contact.name} &lt;{contact.email}&gt;</p>
        <label className="field-block">
          <span>Subject</span>
          <input type="text" ref={node => { if (!draft.replyToMessageId) firstField.current = node; }} required value={draft.subject} maxLength={maxSubject}
            disabled={frozen} readOnly={Boolean(draft.replyToMessageId)} onChange={event => setDraft({ ...draft, subject: event.target.value })} />
        </label>
        <label className="field-block">
          <span>Message</span>
          <textarea ref={node => { if (draft.replyToMessageId) firstField.current = node; }} required value={draft.body} maxLength={maxBody} rows={6}
            disabled={frozen} onChange={event => setDraft({ ...draft, body: event.target.value })} />
        </label>
        <div className="contacts-compose-actions">
          {delivery !== 'unknown' && <button className="btn primary" type="submit" disabled={submitting || !draft.subject.trim() || !draft.body.trim()}>{sendLabel}</button>}
          <button className="btn" type="button" disabled={submitting} onClick={() => setDraft(null)}>{frozen ? 'Close' : 'Cancel'}</button>
        </div>
      </form>}
      <div className="contacts-mail-tools">
        <label className="field-block contacts-search">
          <span>Search recent emails and replies</span>
          <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Find a subject or message" />
        </label>
        <button type="button" className="btn small-btn" disabled={loading || !mailEnabled} onClick={() => setRefresh(n => n + 1)}>{loading ? 'Checking mail…' : 'Refresh mail'}</button>
      </div>
      {warning && <div className="notice notice-error" role="status">{warning}</div>}
      {loading && !mail && <p className="muted" role="status">Loading supplier conversations…</p>}
      {!loading && !warning && threads.length === 0 && <p className="muted" role="status">{term ? 'No conversations match your search.' : 'No emails or replies on file for this supplier.'}</p>}
      {threads.length > 0 && <div className="contacts-threads" aria-label="Supplier conversations">
        {threads.map(([id, group], index) => {
          const latest = group[0];
          const reply = group.find(message => message.direction === 'received' && message.threadId && message.subject.trim() && message.subject.length <= maxSubject);
          return <details className="contacts-thread" key={id} open={index === 0 || Boolean(term)}>
            <summary>
              <strong>{latest.subject || noSubject}</strong>
              <span className="muted small">{group.length} {group.length === 1 ? 'message' : 'messages'}{latest.at && ` · ${formatStampShort(latest.at)}`}</span>
            </summary>
            <div className="contacts-thread-content">
              {group.map(message => <article className="contacts-message" key={message.id}>
                <header className="small">
                  <strong className={message.direction === 'received' ? 'contacts-received' : undefined}>{message.direction === 'received' ? 'Supplier reply' : 'Sent email'}</strong>
                  {message.at && <time className="muted" dateTime={message.at}>{formatStampShort(message.at)}</time>}
                </header>
                {message.subject && message.subject !== latest.subject && <h4>{message.subject}</h4>}
                <p>{message.body || 'No plain-text message body.'}</p>
              </article>)}
              {reply && mailEnabled && <button type="button" className="btn small-btn" disabled={drafting} onClick={() => openCompose(reply)}>Reply to thread</button>}
            </div>
          </details>;
        })}
      </div>}
    </div>
  </section>;
}
