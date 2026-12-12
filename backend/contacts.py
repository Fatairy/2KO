"""The supplier address book and human-initiated correspondence."""

from __future__ import annotations

import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import mail
from .db import write_txn
from .service import ApiError, Service, Settings, now_iso


@dataclass(frozen=True)
class Contact:
    id: str
    name: str
    company: str
    role: str
    category: str
    location: str
    email: str


CONTACTS = {
    contact.id: contact for contact in (
        Contact("SUP-0011", "Megan Ortiz", "Boise Semiconductor Inc.", "Customer Service and Account Manager",
                "Electronics", "Boise, US", "m.ortiz.boise-semi@suppliers.juliansibbing.de"),
        Contact("SUP-0019", "Chen Jie", "Dongguan Precision Housings Co., Ltd.", "Sales Manager",
                "Castings", "Dongguan, CN", "chen.jie.dg-precision@suppliers.juliansibbing.de"),
        Contact("SUP-0029", "Lin Hui", "Guangzhou ProRotor Motor Parts Co., Ltd.", "Customer Service Manager",
                "Motor Parts", "Guangzhou, CN", "lin.hui.prorotor@suppliers.juliansibbing.de"),
        Contact("SUP-0010", "Seo-yeon Kim", "Hwaseong Electronics Co., Ltd.", "Sales Manager",
                "Electronics", "Hwaseong, KR", "sy.kim.hwaseong-electronics@suppliers.juliansibbing.de"),
        Contact("SUP-0028", "Agnieszka Nowak", "Karton Nowak Sp. z o.o.", "Key Account Manager",
                "Packaging & Print", "Poznań, PL", "a.nowak.karton-nowak@suppliers.juliansibbing.de"),
        Contact("SUP-0018", "Rohan Deshmukh", "Pune Diecast Works Pvt. Ltd.", "Director Sales & Key Accounts",
                "Castings", "Pune, IN", "rohan.d.pune-diecast@suppliers.juliansibbing.de"),
    )
}

HISTORY_LIMIT = 20
UNAVAILABLE = "Gmail history is unavailable. Check the mailbox connection and reload."
UNKNOWN = "Gmail could not confirm delivery. Check Sent before sending again."
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")]


class ContactSend(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requestId: Identifier
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)
    replyToMessageId: Identifier | None = None

    @field_validator("subject")
    @classmethod
    def subject_on_one_line(cls, value: str) -> str:
        if not value.strip() or "\r" in value or "\n" in value:
            raise ValueError("Enter a subject on one line.")
        return value

    @field_validator("body")
    @classmethod
    def nonempty_body(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a message.")
        return value


def contact_by_id(supplier_id: str) -> Contact:
    try:
        return CONTACTS[supplier_id]
    except KeyError:
        raise ApiError(404, "contact_not_found", "Supplier contact not found.") from None


def message_out(message: mail.ContactMessage) -> dict[str, Any]:
    return {
        "id": message.message_id, "threadId": message.thread_id, "direction": message.direction,
        "subject": message.subject, "body": message.body, "at": message.at,
    }


def history(svc: Service, contact: Contact, adapter: mail.GmailAdapter) -> dict[str, Any]:
    if not adapter.mailbox:
        return {"messages": [], "warning": "Configure the team Gmail mailbox to see supplier correspondence."}
    confirmed = svc.conn.execute(
        "SELECT * FROM contact_sends WHERE supplier_id = ? AND sender_mailbox = ? AND status = 'sent' "
        "ORDER BY sent_at DESC, request_id DESC LIMIT ?",
        (contact.id, adapter.mailbox.lower(), HISTORY_LIMIT),
    )
    messages = {
        row["provider_message_id"]: {
            "id": row["provider_message_id"], "threadId": row["thread_id"], "direction": "sent",
            "subject": row["subject"], "body": row["body"], "at": row["sent_at"],
        }
        for row in confirmed
    }
    warning = None
    try:
        rows = adapter.search_contact(contact.email, limit=HISTORY_LIMIT)
    except RuntimeError:
        rows = []
        warning = UNAVAILABLE

    def load(row: dict[str, str]) -> mail.ContactMessage | None:
        return adapter.read_contact_message(row["id"], row.get("thread_id"), contact.email)

    if rows:
        # Each fetch has its own MCP session. Bound concurrency and keep any successful reads.
        with ThreadPoolExecutor(max_workers=4) as executor:
            reads = [executor.submit(load, row) for row in rows]
            for read in reads:
                try:
                    value = read.result()
                except RuntimeError:
                    warning = "Some Gmail messages could not be loaded. Reload to try again."
                    continue
                if value:
                    messages[value.message_id] = message_out(value)
    def sort_key(message: dict[str, Any]) -> tuple[float, str]:
        at = message["at"]
        return datetime.fromisoformat(at).timestamp() if at else float("-inf"), message["id"]

    ordered = sorted(messages.values(), key=sort_key, reverse=True)
    return {"messages": ordered[:HISTORY_LIMIT], "warning": warning}


def send_result(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "status": row["status"], "messageId": row["provider_message_id"],
        "threadId": row["thread_id"], "detail": row["failure_reason"],
    }


def prior_send(conn: sqlite3.Connection, payload: ContactSend, contact: Contact, mailbox: str) -> sqlite3.Row | None:
    row = conn.execute("SELECT * FROM contact_sends WHERE request_id = ?", (payload.requestId,)).fetchone()
    if row is not None:
        expected = (contact.id, mailbox, contact.email, payload.subject, payload.body, payload.replyToMessageId)
        if tuple(row[key] for key in ("supplier_id", "sender_mailbox", "recipient", "subject", "body", "reply_to")) != expected:
            raise ApiError(409, "request_id_conflict", "This send request was used for a different message.")
    return row


def reply_target(adapter: mail.GmailAdapter, contact: Contact, message_id: str) -> mail.ContactMessage:
    try:
        row = next((row for row in adapter.search_contact(contact.email, limit=HISTORY_LIMIT)
                    if row["id"] == message_id), None)
        target = adapter.read_contact_message(message_id, row.get("thread_id"), contact.email) if row else None
    except RuntimeError as exc:
        raise ApiError(502, "reply_unavailable", "Gmail could not verify this reply. Reload the conversation.") from exc
    if not target or target.direction != "received" or not target.thread_id:
        raise ApiError(422, "reply_not_found", "Choose a received message from this supplier's conversation.")
    return target


def thread_subject(subject: str) -> str:
    subject = re.sub(r"^(?:\s*re\s*:\s*)+", "", subject.strip(), flags=re.IGNORECASE)
    return " ".join(subject.split()).casefold()


def send_contact(svc: Service, contact: Contact, payload: ContactSend, adapter: mail.GmailAdapter) -> dict[str, Any]:
    if not adapter.mailbox:
        raise ApiError(409, "mailbox_unavailable", "Configure the team Gmail mailbox to send email.")
    mailbox = adapter.mailbox.lower()
    existing = prior_send(svc.conn, payload, contact, mailbox)
    if existing is not None:
        return send_result(existing)

    target = reply_target(adapter, contact, payload.replyToMessageId) if payload.replyToMessageId else None
    if target and thread_subject(payload.subject) != thread_subject(target.subject or "(no subject)"):
        raise ApiError(422, "reply_subject_changed", "Use the original subject to reply in this Gmail thread.")
    with write_txn(svc.conn):
        existing = prior_send(svc.conn, payload, contact, mailbox)
        if existing is not None:
            return send_result(existing)
        svc.conn.execute(
            "INSERT INTO contact_sends (request_id, supplier_id, sender_mailbox, recipient, subject, body, reply_to, "
            "actor, approved_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'sending')",
            (payload.requestId, contact.id, mailbox, contact.email, payload.subject, payload.body,
             payload.replyToMessageId, svc.settings.actor, now_iso()),
        )

    try:
        sent = adapter.send(to=contact.email, subject=payload.subject, body=payload.body,
                            thread_id=target.thread_id if target else None,
                            in_reply_to=target.rfc_message_id if target else None, include_signature=False)
        outcome = ("sent", sent.message_id, sent.thread_id or None, now_iso(), None)
    except mail.MailNotConfigured:
        outcome = ("failed", None, None, None, "Gmail could not send the message. Check the mailbox connection.")
    except Exception:
        # Once the provider call starts, ambiguous errors must never trigger another dispatch.
        outcome = ("delivery_unknown", None, None, None, UNKNOWN)

    with write_txn(svc.conn):
        svc.conn.execute(
            "UPDATE contact_sends SET status = ?, provider_message_id = ?, thread_id = ?, sent_at = ?, failure_reason = ? "
            "WHERE request_id = ?", (*outcome, payload.requestId),
        )
        return send_result(svc.conn.execute(
            "SELECT * FROM contact_sends WHERE request_id = ?", (payload.requestId,),
        ).fetchone())


def register(app: FastAPI, settings: Settings, guard, open_service, need) -> None:
    @app.get("/api/contacts")
    def list_contacts() -> dict[str, Any]:
        return {"contacts": [asdict(contact) for contact in CONTACTS.values()],
                "mailEnabled": settings.mode == "live" and bool(mail.gmail().mailbox)}

    @app.get("/api/contacts/{supplier_id}/messages")
    def contact_messages(supplier_id: str, svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        contact = contact_by_id(supplier_id)
        if settings.mode != "live":
            return {"messages": [], "warning": "Supplier correspondence is available in live mode."}
        return history(need(svc), contact, mail.gmail())

    @app.post("/api/contacts/{supplier_id}/send")
    def contact_send(supplier_id: str, body: ContactSend, request: Request,
                     svc: Service | None = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        if settings.mode != "live":
            raise ApiError(403, "live_only", "Sending supplier email requires live mode.")
        return send_contact(need(svc), contact_by_id(supplier_id), body, mail.gmail())
