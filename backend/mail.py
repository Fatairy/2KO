"""Gmail adapter. The only module that talks to Gmail.

Live delivery needs an OAuth grant for the registered mailbox. This module refuses to dispatch
unless GMAIL_TOKEN_FILE points to a grant whose account matches GMAIL_ACCOUNT_ID, so an
unconfigured demo records `failed` before any provider call. Reading uses a separate grant
scope (gmail.readonly) and this adapter exposes no send path for the Reply Reader.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

from backend import gmail_grant
from typing import Any

SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
LIST_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


class MailNotConfigured(RuntimeError):
    """No verified Gmail grant is configured. Raised before any provider call."""


class DispatchUnknown(RuntimeError):
    """The provider may have accepted the message but no conclusive acknowledgement arrived."""


@dataclass
class SendResult:
    message_id: str
    thread_id: str


@dataclass
class SentMatch:
    message_id: str
    thread_id: str


class GmailAdapter:
    def __init__(self, *, token_file: str | None, account_id: str | None, transport: Any = None):
        self.token_file = token_file
        self.account_id = account_id
        self.transport = transport

    @classmethod
    def from_env(cls) -> "GmailAdapter":
        return cls(token_file=os.environ.get("GMAIL_TOKEN_FILE"), account_id=os.environ.get("GMAIL_ACCOUNT_ID"))

    def _grant(self) -> dict[str, Any]:
        if not self.token_file or not self.account_id:
            raise MailNotConfigured("Gmail is not configured (GMAIL_TOKEN_FILE and GMAIL_ACCOUNT_ID); live delivery is pending")
        path = Path(self.token_file)
        if not path.exists():
            raise MailNotConfigured("Gmail grant file is missing; complete the OAuth authorization first")
        try:
            grant = gmail_grant.load_fresh_grant(path, Path(__file__).resolve().parent.parent / ".env")
        except (OSError, ValueError) as exc:
            raise MailNotConfigured("Gmail grant file cannot be read; complete the OAuth authorization again") from exc
        except gmail_grant.GrantError as exc:
            raise MailNotConfigured(f"Gmail grant could not be refreshed: {exc}") from exc
        if not isinstance(grant, dict) or grant.get("account_id") != self.account_id or not grant.get("access_token"):
            raise MailNotConfigured("Gmail grant does not match the registered account")
        return grant

    def _client(self):
        import httpx

        return httpx.Client(timeout=10.0, transport=self.transport)

    def send(self, *, to: str, subject: str, body: str, thread_id: str | None = None,
             in_reply_to: str | None = None) -> SendResult:
        """Send one message; with thread_id and in_reply_to it lands in that Gmail thread (a reminder)."""
        # Everything before the request is a refusal: nothing has reached Gmail yet.
        grant = self._grant()
        try:
            message = EmailMessage()
            message["To"] = to
            if in_reply_to:
                message["In-Reply-To"] = in_reply_to
                message["References"] = in_reply_to
            message["Subject"] = subject
            message.set_content(body)
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        except Exception as exc:
            raise MailNotConfigured(f"the message could not be built: {type(exc).__name__}") from exc
        try:
            with self._client() as client:
                resp = client.post(SEND_URL, headers={"Authorization": f"Bearer {grant['access_token']}"}, json={"raw": raw, **({"threadId": thread_id} if thread_id else {})})
        except Exception as exc:  # the request may have reached Gmail: never retry the send
            raise DispatchUnknown(f"no acknowledgement from Gmail: {type(exc).__name__}") from exc
        # From here on the request was sent: any surprise is an unknown outcome, never a retry.
        if resp.status_code == 200:
            try:
                data = resp.json()
                return SendResult(message_id=str(data["id"]), thread_id=str(data.get("threadId", "")))
            except Exception as exc:
                raise DispatchUnknown("Gmail returned HTTP 200 without a usable message id; outcome unknown") from exc
        if resp.status_code in (400, 401, 403, 404):
            raise MailNotConfigured(f"Gmail rejected the request before delivery (HTTP {resp.status_code})")
        raise DispatchUnknown(f"Gmail returned HTTP {resp.status_code}; outcome unknown")

    def find_sent(self, *, chase_reference: str, recipient: str, subject: str) -> SentMatch | None:
        grant = self._grant()
        query = f'in:sent to:{recipient} subject:"{subject}"'
        with self._client() as client:
            resp = client.get(LIST_URL, headers={"Authorization": f"Bearer {grant['access_token']}"},
                              params={"q": query, "maxResults": 5})
        if resp.status_code != 200:
            raise MailNotConfigured(f"Sent lookup failed (HTTP {resp.status_code})")
        matches = resp.json().get("messages", [])
        if len(matches) != 1:
            return None  # zero or several matches keep the outcome unknown
        return SentMatch(message_id=matches[0]["id"], thread_id=matches[0].get("threadId", ""))

    def thread_messages(self, thread_id: str) -> list["InboundMessage"]:
        """Every message in a Gmail thread, oldest first (gmail.readonly)."""
        grant = self._grant()
        with self._client() as client:
            resp = client.get(f"{LIST_URL.rsplit('/', 1)[0]}/threads/{thread_id}",
                              headers={"Authorization": f"Bearer {grant['access_token']}"}, params={"format": "full"})
        if resp.status_code != 200:
            raise MailNotConfigured(f"thread lookup failed (HTTP {resp.status_code})")
        return [parse_message(m) for m in resp.json().get("messages", [])]


    def replies(self, thread_id: str, sent_message_id: str) -> list["InboundMessage"]:
        """Messages in the thread other than ours: the supplier's replies."""
        mailbox = (self._grant().get("email") or "").lower()
        return [m for m in self.thread_messages(thread_id)
                if m.message_id != sent_message_id and mailbox not in m.sender.lower()]


def gmail() -> GmailAdapter:
    return GmailAdapter.from_env()


@dataclass
class InboundMessage:
    message_id: str
    thread_id: str
    sender: str
    to: str
    subject: str
    received_at: str  # ISO 8601 UTC, from Gmail's internalDate
    body: str  # text/plain part, CRLF normalised to LF; char spans index into this string
    rfc_message_id: str = ""  # the Message-ID header, for In-Reply-To


def _plain_text(payload: dict[str, Any]) -> str:
    """The first text/plain part of a Gmail message payload."""
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        data = payload["body"]["data"]
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace").replace("\r\n", "\n")
    for part in payload.get("parts", []) or []:
        text = _plain_text(part)
        if text:
            return text
    return ""


def parse_message(data: dict[str, Any]) -> InboundMessage:
    from datetime import datetime, timezone

    headers = {h["name"].lower(): h["value"] for h in data.get("payload", {}).get("headers", [])}
    at = datetime.fromtimestamp(int(data.get("internalDate", "0")) / 1000, tz=timezone.utc)
    return InboundMessage(
        message_id=str(data["id"]), thread_id=str(data.get("threadId", "")), sender=headers.get("from", ""),
        to=headers.get("to", ""), subject=headers.get("subject", ""),
        received_at=at.strftime("%Y-%m-%dT%H:%M:%SZ"), body=_plain_text(data.get("payload", {})),
        rfc_message_id=headers.get("message-id", ""),
    )

