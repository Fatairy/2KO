"""Import supplier emails that were sent from the team mailbox outside this database, then read their replies.

The team sent real chases from other machines (each with its own local database), so this database has
no record of them and the Reply Reader never looks for their replies. This command reads the mailbox
(read-only, through the same Gmail MCP adapter) and records each supplier email it can attribute:

- "[Chase C-002] Dock ETA confirmation for PO 4500318981" -> a frozen draft plus a `sent` send on the
  case whose delivery on order has that PO (the Chaser's four steps). One record per chase reference:
  the earliest message; a later resend with the same reference is the same chase.
- "PO 4500318980/1 – …" -> a `sent` send on the supplier-loop case `po_date:4500318980/1`.

Every imported record says it was sent outside the app ("imported from Gmail"), with the Gmail date and
message id; nothing claims an approval that did not happen here. Emails that name no PO (interviews,
notifications) are left alone. Then the normal Reply Reader runs for each imported send, so replies are
filed exactly as a "Check Gmail replies" press would file them (the model reads them when configured).

    .venv/bin/python -m backend.mail_import [--dry-run] [--no-replies]

Idempotent: a chase reference or Gmail message already on file is skipped. Nothing is ever sent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from email.utils import parseaddr
from typing import Any

from . import mail

IMPORT_ACTOR = "Imported from Gmail (sent outside this app)"
CHASE_SUBJECT = re.compile(r"^\[Chase (?P<ref>C-\d+)\].*?\bPO (?P<po>\d{6,})(?:/(?P<line>\d+))?\b")
LOOP_SUBJECT = re.compile(r"^PO (?P<po>\d{6,})/(?P<line>\d+)\b")


@dataclass
class SentEmail:
    message_id: str
    thread_id: str
    recipient: str
    subject: str
    body: str
    sent_at: str  # Europe/Berlin local ISO, as the Reply Reader uses


def is_supplier_subject(subject: str) -> bool:
    return bool(CHASE_SUBJECT.match(subject) or LOOP_SUBJECT.match(subject))


def known_sent_ids(conn) -> set[str]:
    """Gmail ids of sends already on file (Chaser and supplier loop)."""
    ids = {r[0] for r in conn.execute("SELECT provider_message_id FROM sends WHERE provider_message_id IS NOT NULL")}
    try:
        ids |= {r[0] for r in conn.execute("SELECT message_id FROM loop_sends WHERE message_id IS NOT NULL")}
    except Exception:  # no supplier-loop tables yet
        pass
    return ids


def read_sent(adapter: mail.GmailAdapter, limit: int = 100, *, skip: set[str] | frozenset[str] = frozenset(),
              supplier_only: bool = False) -> list[SentEmail]:
    """Sent messages in the mailbox, oldest first. Read-only.

    skip: Gmail ids already on file, never downloaded again. supplier_only: download only messages whose
    subject (from the search result) looks like a supplier chase, so a repeated check stays cheap.
    """
    rows = mail.parse_search(adapter._read("search_gmail_messages", {"query": "in:sent", "page_size": limit, "include_headers": True}))
    out: list[SentEmail] = []
    for row in rows:
        if row["id"] in skip:
            continue
        if supplier_only and row.get("subject") is not None and not is_supplier_subject(row["subject"]):
            continue
        msg = mail.parse_message(adapter._read("get_gmail_message_content", {
            "message_id": row["id"], "format": "full", "body_format": "text", "include_headers": True}))
        sent_at = mail._local_iso(msg.get("Date", ""))
        recipient = parseaddr(msg.get("To", ""))[1].lower()
        if not sent_at or not recipient:
            continue
        out.append(SentEmail(row["id"], row.get("thread_id", ""), recipient, msg.get("Subject", ""), msg.get("body", ""), sent_at))
    return sorted(out, key=lambda m: (m.sent_at, m.message_id))


def _utc_z(local_iso: str) -> str:
    """Europe/Berlin local ISO (the Chaser's clock) -> UTC 'YYYY-MM-DDTHH:MM:SSZ' (the supplier loop's clock)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    t = datetime.fromisoformat(local_iso)
    if t.tzinfo is None:
        t = t.replace(tzinfo=ZoneInfo("Europe/Berlin"))
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fingerprint(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _chase_target(svc: Any, po: str, line: str | None) -> tuple[str, dict[str, Any]] | None:
    """(case id, allocation) for the delivery on order with this PO (and line, when the subject names one)."""
    for row in svc.conn.execute("SELECT id, detail_json FROM cases ORDER BY id"):
        if svc._is_retired(row["id"]):
            continue
        detail = json.loads(row["detail_json"])
        for alloc in detail.get("allocations", []):
            po_line = alloc.get("poLineId") or ""
            number, _, alloc_line = po_line.partition("/")
            if number == po and (line is None or alloc_line == line):
                return row["id"], alloc
    return None


def import_chases(svc: Any, sent: list[SentEmail], mailbox: str, *, dry_run: bool) -> list[dict[str, Any]]:
    """Record the Chaser emails; returns [{caseId, sendId, chaseReference, messageId, action}]."""
    from .db import write_txn
    from .service import new_id

    done: list[dict[str, Any]] = []
    seen_refs: set[str] = set()
    for m in sent:
        hit = CHASE_SUBJECT.match(m.subject)
        if not hit or hit["ref"] in seen_refs:
            continue
        seen_refs.add(hit["ref"])
        target = _chase_target(svc, hit["po"], hit["line"])
        entry = {"chaseReference": hit["ref"], "messageId": m.message_id, "subject": m.subject}
        if target is None:
            done.append({**entry, "action": "skipped: no open case has this PO"})
            continue
        case_id, alloc = target
        existing = svc.conn.execute("SELECT d.id, s.id AS send_id FROM drafts d LEFT JOIN sends s ON s.draft_id = d.id "
                                    "WHERE d.chase_reference = ?", (hit["ref"],)).fetchone()
        if existing is not None:
            done.append({**entry, "caseId": case_id, "sendId": existing["send_id"], "action": "already on file"})
            continue
        if dry_run:
            done.append({**entry, "caseId": case_id, "action": "would import"})
            continue
        draft_id, send_id = new_id("drf"), new_id("snd")
        with write_txn(svc.conn):
            svc.conn.execute(
                "INSERT INTO drafts(id, case_id, allocation_id, po_line_id, recipient, subject, body, chase_reference, revision, state, "
                "origin, fingerprint, evidence_ids_json, reject_reason, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (draft_id, case_id, alloc["id"], alloc["poLineId"], m.recipient, m.subject, m.body, hit["ref"], 1, "frozen",
                 "gmail_import", _fingerprint("gmail_import", m.message_id), "[]", None, m.sent_at, m.sent_at))
            svc.conn.execute(
                "INSERT INTO sends(id, case_id, allocation_id, po_line_id, draft_id, draft_revision, sender_mailbox, google_account_id, "
                "recipient, subject, body, chase_reference, approved_at, sent_at, actor, status, provider_message_id, thread_id, failure_reason) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (send_id, case_id, alloc["id"], alloc["poLineId"], draft_id, 1, mailbox, None, m.recipient, m.subject, m.body,
                 hit["ref"], m.sent_at, m.sent_at, IMPORT_ACTOR, "sent", m.message_id, m.thread_id, None))
            svc._append_event(case_id, "send_imported", IMPORT_ACTOR, m.sent_at,
                              f"chase {hit['ref']} sent outside this app; Gmail message {m.message_id}", draft_id, None, None, [])
        done.append({**entry, "caseId": case_id, "sendId": send_id, "action": "imported"})
    return done


def import_loop_sends(loop: Any, sent: list[SentEmail], *, dry_run: bool) -> list[dict[str, Any]]:
    """Record the supplier-loop emails; returns [{caseId, sendId, messageId, action}]."""
    from .db import write_txn
    from .service import new_id as loop_new_id
    from .supplier_loop import case_ids

    known_cases = set(case_ids(loop.erp))
    done: list[dict[str, Any]] = []
    for m in sent:
        hit = LOOP_SUBJECT.match(m.subject)
        if not hit:
            continue
        case_id = f"po_date:{hit['po']}/{hit['line']}"
        entry = {"caseId": case_id, "messageId": m.message_id, "subject": m.subject}
        if case_id not in known_cases:
            done.append({**entry, "action": "skipped: no supplier-loop case for this PO line"})
            continue
        existing = loop.conn.execute("SELECT id FROM loop_sends WHERE message_id = ?", (m.message_id,)).fetchone()
        if existing is not None:
            done.append({**entry, "sendId": existing["id"], "action": "already on file"})
            continue
        if dry_run:
            done.append({**entry, "action": "would import"})
            continue
        draft_id, send_id, at = loop_new_id("ldr"), loop_new_id("lsn"), _utc_z(m.sent_at)
        with write_txn(loop.conn):
            loop.conn.execute(
                "INSERT INTO loop_drafts(id, case_id, options_id, option_key, recipient, subject, body, revision, state, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (draft_id, case_id, "gmail-import", "imported", m.recipient, m.subject, m.body, 1, "sent", at, at))
            loop.conn.execute(
                "INSERT INTO loop_sends(id, case_id, draft_id, draft_revision, recipient, subject, body, approved_by, approved_at, status, "
                "message_id, thread_id, failure_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (send_id, case_id, draft_id, 1, m.recipient, m.subject, m.body, IMPORT_ACTOR, at, "sent",
                 m.message_id, m.thread_id, None))
            loop._event(case_id, "send_imported", {"sendId": send_id, "messageId": m.message_id, "threadId": m.thread_id})
        done.append({**entry, "sendId": send_id, "action": "imported"})
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.mail_import", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="show what would be imported; write nothing")
    ap.add_argument("--no-replies", action="store_true", help="import the sends only; do not read replies")
    args = ap.parse_args(argv)

    from .db import connect
    from .main import settings_from_env
    from .service import ApiError, Service
    from .supplier_loop import Loop, LoopError, init, openai_call

    settings = settings_from_env()
    if settings.mode != "live":
        sys.exit("APP_MODE must be live: imported emails are real sends")
    adapter = mail.gmail()
    if not adapter.mailbox:
        sys.exit("Set GMAIL_ACCOUNT_ID to the team mailbox")
    sent = read_sent(adapter)
    conn = connect(settings.db_path, init_schema=False)
    try:
        init(conn)
        svc = Service(conn, settings)
        loop = Loop(conn, settings.data_dir, actor=IMPORT_ACTOR, live=True, model=openai_call)
        chases = import_chases(svc, sent, adapter.mailbox, dry_run=args.dry_run)
        loops = import_loop_sends(loop, sent, dry_run=args.dry_run)
        for row in chases + loops:
            print(f"{row['action']:<28} {row.get('caseId', '-'):<40} {row['messageId']}  {row['subject'][:70]}")
        if args.dry_run or args.no_replies:
            return 0
        print("\nReading replies (Reply Reader, read-only towards Gmail):")
        for row in chases:
            if row.get("sendId"):
                try:
                    found = svc.sync_replies(row["caseId"], row["sendId"])["proposals"]
                    print(f"  {row['chaseReference']}: {len(found)} reply proposal(s) on file")
                except ApiError as exc:
                    print(f"  {row['chaseReference']}: {exc.code}: {exc.message}")
        for case_id in dict.fromkeys(r["caseId"] for r in loops if r.get("sendId")):
            try:
                case = loop.sync_replies(case_id)
                print(f"  {case_id}: {len(case.get('replies', []))} reply(ies) on file")
            except LoopError as exc:
                print(f"  {case_id}: {exc.code}: {exc.message}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
