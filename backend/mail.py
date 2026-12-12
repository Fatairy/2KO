"""Gmail adapter. The only module that talks to Gmail.

Gmail is reached through the Google Workspace MCP server (`workspace-mcp`), which runs as a separate
local process (`python -m backend.mail serve`) and holds the OAuth grant for the registered mailbox.
This module refuses before any provider call unless `GMAIL_ACCOUNT_ID` names that mailbox, so an
unconfigured demo records `failed` without contacting Gmail.

Delivery rules (plan section 4): one tools/call per approved draft and never a retry. A failure to
reach the MCP server or a sign-in request happens before the send tool runs, so it is a refusal
(`MailNotConfigured`). Anything after the send request may have reached Gmail, so it is
`DispatchUnknown`, including a tool error, because the MCP server reports errors as text without
the provider status code. The Reply Reader uses only the read tools.

    python -m backend.mail serve    # start the MCP server (OAuth client from .env)
    python -m backend.mail check    # read-only probe: is the mailbox signed in?
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Literal
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
MCP_PACKAGE = "workspace-mcp==2.10.1"  # pinned: the adapter parses this version's text output
DEFAULT_PORT = 8765  # the backend uses 8000
DEFAULT_URL = f"http://127.0.0.1:{DEFAULT_PORT}/mcp"
CALL_TIMEOUT_S = 60.0
LOCAL_TZ = ZoneInfo("Europe/Berlin")
EXCERPT_LIMIT = 4000
SIGN_IN_MARKERS = ("ACTION REQUIRED", "Authorization URL", "start_google_auth")


class MailNotConfigured(RuntimeError):
    """No usable Gmail connection or grant. Raised before the send tool runs."""


class DispatchUnknown(RuntimeError):
    """The send request may have reached Gmail but no conclusive acknowledgement arrived."""


class McpUnavailable(RuntimeError):
    """The MCP session could not be opened, so no tool request was sent."""


class McpCallFailed(RuntimeError):
    """The tool request was sent but no result came back."""


@dataclass
class SendResult:
    message_id: str
    thread_id: str


@dataclass
class SentMatch:
    message_id: str
    thread_id: str


@dataclass
class ReplyMessage:
    message_id: str
    thread_id: str
    sender: str  # bare address from the From header
    received_at: str  # Europe/Berlin local time, ISO seconds, no offset (same as pasted replies)
    subject: str
    body: str  # quoted history stripped, capped at EXCERPT_LIMIT characters; "" when no text body
    recipient: str = ""  # bare address from the To header, when present
    to: str = ""  # the To header as Gmail shows it (for the SQLite copy of the message)


@dataclass(frozen=True)
class ContactMessage:
    message_id: str
    thread_id: str | None
    rfc_message_id: str | None
    direction: Literal["sent", "received"]
    at: str | None
    subject: str
    body: str


ToolCaller = Callable[[str, dict[str, Any]], tuple[bool, str]]


class McpToolCaller:
    """Calls one tool per MCP session over streamable HTTP. Returns (is_error, text)."""

    def __init__(self, url: str, timeout_s: float = CALL_TIMEOUT_S):
        self.url = url
        self.timeout_s = timeout_s

    def __call__(self, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
        import asyncio

        return asyncio.run(self._call(name, arguments))

    async def _call(self, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
        try:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client
        except ImportError as exc:  # before any request: a refusal, never an unknown send
            raise McpUnavailable("the mcp package is not installed: run pip install -r requirements.txt") from exc

        stage = "connect"
        outcome: tuple[bool, str] | None = None
        try:
            async with streamable_http_client(self.url) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    stage = "call"  # from here the request may reach the server
                    result = await session.call_tool(name, arguments, read_timeout_seconds=self.timeout_s)
                    text = "\n".join(getattr(c, "text", "") for c in (getattr(result, "content", None) or []))
                    outcome = (bool(getattr(result, "is_error", False)), text)
        except Exception as exc:  # includes exception groups from the transport's task group
            if outcome is not None:
                return outcome  # the result arrived; only closing the session failed
            cause = _root_cause(exc)
            if stage == "connect":
                raise McpUnavailable(
                    f"cannot reach the Gmail MCP server at {self.url} ({cause}). "
                    "Is it running? Start it with `python -m backend.mail serve`") from exc
            raise McpCallFailed(f"no result from the Gmail MCP server ({cause})") from exc
        if outcome is None:
            raise McpCallFailed("the Gmail MCP server closed the session without a result")
        return outcome


def _root_cause(exc: BaseException) -> str:
    """The innermost error behind exception groups, as 'Type: message'."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    text = str(exc).strip()
    return f"{type(exc).__name__}: {text[:120]}" if text else type(exc).__name__


# ---------------------------------------------------------------- parsing of workspace-mcp output

def _sign_in_message(text: str) -> str:
    url = re.search(r"Authorization URL:\s*(\S+)", text)
    hint = f" Open {url.group(1)} to sign in" if url else " Run `python -m backend.mail check` to get the sign-in link"
    return "The registered Gmail mailbox is not signed in to the MCP server." + hint + ", then retry."


def _needs_sign_in(text: str) -> bool:
    return any(marker in text for marker in SIGN_IN_MARKERS)


def parse_search(text: str) -> list[dict[str, str]]:
    """Parse search_gmail_messages output into [{id, thread_id, subject, from, date}]."""
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        start = re.match(r"^\s*\d+\.\s+Message ID:\s*(\S+)", line)
        if start:
            rows.append({"id": start.group(1)})
            continue
        if not rows:
            continue
        field = re.match(r"^\s+(Thread ID|Subject|From|Date):\s*(.*)$", line)
        if field:
            key = {"Thread ID": "thread_id", "Subject": "subject", "From": "from", "Date": "date"}[field.group(1)]
            rows[-1][key] = field.group(2).strip()
    return rows


def parse_message(text: str) -> dict[str, str]:
    """Parse get_gmail_message_content output into headers plus the text body."""
    head, marker, rest = text.partition("\n--- BODY ---\n")
    headers: dict[str, str] = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in ("Message ID", "Message-ID", "Subject", "From", "Date", "To", "Cc"):
            headers.setdefault(key.strip(), value.strip())
    body = rest.split("\n--- ATTACHMENTS ---", 1)[0] if marker else ""
    if body.strip() == "[No text/plain body found]":
        body = ""
    return {**headers, "body": body}


_QUOTE_START = re.compile(
    r"^(On .+wrote:|Am .+schrieb.*:|W dniu .+napisał.*:|-{2,}\s*(Original Message|Ursprüngliche Nachricht).*|From:\s.+|Von:\s.+|>.*)$",
    re.IGNORECASE,
)


def strip_quoted(body: str) -> str:
    """Keep the new text of a reply: stop at the first quoted-history line, cap the excerpt."""
    kept: list[str] = []
    for line in body.replace("\r\n", "\n").split("\n"):
        if _QUOTE_START.match(line.strip()):
            break
        kept.append(line)
    return "\n".join(kept).strip()[:EXCERPT_LIMIT]


def _mail_date(date_header: str) -> datetime | None:
    try:
        parsed = parsedate_to_datetime(date_header)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _local_iso(date_header: str) -> str | None:
    parsed = _mail_date(date_header)
    return parsed.astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M:%S") if parsed else None


def _epoch(iso: str) -> int:
    moment = datetime.fromisoformat(iso)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=LOCAL_TZ)
    return int(moment.timestamp())


def _query_value(value: str) -> str:
    return value.replace('"', "").strip()


# ---------------------------------------------------------------- adapter

class GmailAdapter:
    def __init__(self, *, account: str | None, caller: ToolCaller | None = None, url: str | None = None):
        self.account = (account or "").strip() or None
        self.url = url or DEFAULT_URL
        self._caller = caller

    @classmethod
    def from_env(cls) -> "GmailAdapter":
        return cls(account=os.environ.get("GMAIL_ACCOUNT_ID"), url=os.environ.get("GMAIL_MCP_URL") or DEFAULT_URL)

    @property
    def mailbox(self) -> str | None:
        return self.account

    def _call(self, name: str, arguments: dict[str, Any]) -> tuple[bool, str]:
        if not self.account:
            raise MailNotConfigured("Gmail is not configured (GMAIL_ACCOUNT_ID); live delivery is pending")
        caller = self._caller or McpToolCaller(self.url)
        return caller(name, {"user_google_email": self.account, **arguments})

    def _read(self, name: str, arguments: dict[str, Any]) -> str:
        """A read tool call. Connection and sign-in problems are MailNotConfigured."""
        try:
            is_error, text = self._call(name, arguments)
        except McpUnavailable as exc:
            raise MailNotConfigured(str(exc)) from exc
        if is_error:
            if _needs_sign_in(text):
                raise MailNotConfigured(_sign_in_message(text))
            raise RuntimeError(f"{name} failed: {text[:300]}")
        return text

    def search_contact(self, contact_email: str, *, limit: int = 20) -> list[dict[str, str]]:
        address = _query_value(contact_email)
        query = f"{{from:{address} to:{address} cc:{address}}}"
        return parse_search(self._read("search_gmail_messages", {"query": query, "page_size": limit}))[:limit]

    def read_contact_message(self, message_id: str, thread_id: str | None, contact_email: str) -> ContactMessage | None:
        text = self._read("get_gmail_message_content", {
            "message_id": message_id, "format": "full", "body_format": "text", "include_headers": True,
        })
        msg = parse_message(text)
        sender = parseaddr(msg.get("From", ""))[1].lower()
        # Workspace MCP uses a placeholder when a header is missing. Parse each header independently.
        recipients = {
            address.lower()
            for header in ("To", "Cc")
            for _, address in getaddresses([msg.get(header, "")])
            if address
        }
        mailbox = (self.mailbox or "").lower()
        contact = contact_email.lower()
        if sender == mailbox and contact in recipients:
            direction: Literal["sent", "received"] = "sent"
        elif sender == contact and mailbox in recipients:
            direction = "received"
        else:
            return None
        rfc_message_id = msg.get("Message-ID", "")
        at = _mail_date(msg.get("Date", ""))
        return ContactMessage(
            message_id=message_id, thread_id=thread_id or None,
            rfc_message_id=rfc_message_id if re.fullmatch(r"<[^<>\s]+@[^<>\s]+>", rfc_message_id) else None,
            direction=direction, at=at.astimezone(LOCAL_TZ).isoformat(timespec="seconds") if at else None,
            subject=msg.get("Subject", ""), body=msg.get("body", "")[:20_000],
        )

    def send(self, *, to: str, subject: str, body: str, thread_id: str | None = None,
             in_reply_to: str | None = None, include_signature: bool = True) -> SendResult:
        """One send_gmail_message call. With thread_id the message is a reply in that thread (a reminder)."""
        # Everything before the tool request is a refusal: nothing has reached Gmail yet.
        if any(ch in value for value in (to, subject) for ch in "\r\n"):
            raise MailNotConfigured("the message could not be built: a header contains a line break")
        name, address = parseaddr(to)
        if not address or "@" not in address or "," in to:
            raise MailNotConfigured("the message could not be built: the recipient is not one address")
        try:
            arguments: dict[str, Any] = {"to": to, "subject": subject, "body": body, "body_format": "plain"}
            if thread_id:
                arguments["thread_id"] = thread_id
            if in_reply_to:
                arguments["in_reply_to"] = in_reply_to
            if not include_signature:
                arguments["include_signature"] = False
            is_error, text = self._call("send_gmail_message", arguments)
        except McpUnavailable as exc:
            raise MailNotConfigured(str(exc)) from exc
        except MailNotConfigured:
            raise
        except Exception as exc:  # the request may have reached Gmail: never retry the send
            raise DispatchUnknown(f"no acknowledgement from Gmail: {type(exc).__name__}") from exc
        if is_error:
            if _needs_sign_in(text):  # the server checks the grant before it sends anything
                raise MailNotConfigured(_sign_in_message(text))
            raise DispatchUnknown(f"the Gmail MCP server reported an error; outcome unknown: {text[:300]}")
        found = re.search(r"Message ID:\s*([A-Za-z0-9_-]+)", text)
        if not found:
            raise DispatchUnknown("the Gmail MCP server returned no message id; outcome unknown")
        message_id = found.group(1)
        return SendResult(message_id=message_id, thread_id=thread_id or self._thread_of(message_id, to, subject))

    def _thread_of(self, message_id: str, to: str, subject: str) -> str:
        """Best effort: the send tool returns no thread id. A failure here never changes the send."""
        try:
            rows = parse_search(self._read("search_gmail_messages", {
                "query": f'in:sent to:{_query_value(parseaddr(to)[1])} subject:"{_query_value(subject)}"', "page_size": 5}))
        except Exception:
            return ""
        return next((r.get("thread_id", "") for r in rows if r["id"] == message_id), "")

    def find_sent(self, *, chase_reference: str, recipient: str, subject: str) -> SentMatch | None:
        text = self._read("search_gmail_messages", {
            "query": f'in:sent to:{_query_value(recipient)} subject:"{_query_value(chase_reference)}"',
            "page_size": 5, "include_headers": True})
        matches = [r for r in parse_search(text) if r.get("subject", subject) == subject]
        if len(matches) != 1:
            return None  # zero or several matches keep the outcome unknown
        return SentMatch(message_id=matches[0]["id"], thread_id=matches[0].get("thread_id", ""))

    def list_replies(self, *, chase_reference: str, sender: str, since: str, limit: int = 20,
                     skip_ids: frozenset[str] | set[str] = frozenset()) -> list[ReplyMessage]:
        """Replies from the expected supplier that carry the chase reference, received since `since`.

        Messages in `skip_ids` (already on file) are not downloaded again, so a repeated check
        costs one search call when nothing new arrived.
        """
        after = _epoch(since) - 60
        query = f'from:{_query_value(sender)} subject:"{_query_value(chase_reference)}" -in:sent after:{after}'
        rows = parse_search(self._read("search_gmail_messages", {"query": query, "page_size": limit}))
        replies: list[ReplyMessage] = []
        for row in rows[:limit]:
            if row["id"] in skip_ids:
                continue
            msg = parse_message(self._read("get_gmail_message_content", {
                "message_id": row["id"], "format": "full", "body_format": "text", "include_headers": True}))
            address = parseaddr(msg.get("From", ""))[1].lower()
            received = _local_iso(msg.get("Date", ""))
            if not address or received is None:
                continue  # unreadable headers: not attributable, leave it in the mailbox
            replies.append(ReplyMessage(
                message_id=row["id"], thread_id=row.get("thread_id", ""), sender=address, received_at=received,
                subject=msg.get("Subject", ""), body=strip_quoted(msg.get("body", "")),
                recipient=parseaddr(msg.get("To", ""))[1].lower(), to=msg.get("To", "")))
        return replies


def gmail() -> GmailAdapter:
    return GmailAdapter.from_env()


def configured_mailbox() -> str | None:
    return GmailAdapter.from_env().mailbox


# ---------------------------------------------------------------- command line

def _local_config() -> dict[str, str]:
    """Environment first, then .env, then the google-workspace block of the repo-root mcp.json."""
    values: dict[str, str] = {}
    env_file = ROOT / ".env"
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if value.strip():
                    values[key.strip()] = value.strip().strip('"').strip("'")
    mcp_file = ROOT / "mcp.json"
    if mcp_file.exists():
        block = json.loads(mcp_file.read_text(encoding="utf-8")).get("mcpServers", {}).get("google-workspace", {})
        for key, value in (block.get("env") or {}).items():
            if value and "YOUR_" not in value:
                values.setdefault(key, value)
    values.update({k: v for k, v in os.environ.items() if v})
    suffix = ".apps.googleusercontent.com"
    cid = values.get("GOOGLE_OAUTH_CLIENT_ID", "")
    while cid.endswith(suffix + suffix):
        cid = cid[: -len(suffix)]
    if cid:
        values["GOOGLE_OAUTH_CLIENT_ID"] = cid
    return values


def _serve() -> None:
    cfg = _local_config()
    missing = [k for k in ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET") if not cfg.get(k)]
    if missing:
        sys.exit(f"Missing {', '.join(missing)} in .env")
    port = cfg.get("GMAIL_MCP_PORT", str(DEFAULT_PORT))
    env = dict(os.environ)
    env.update({
        "GOOGLE_OAUTH_CLIENT_ID": cfg["GOOGLE_OAUTH_CLIENT_ID"],
        "GOOGLE_OAUTH_CLIENT_SECRET": cfg["GOOGLE_OAUTH_CLIENT_SECRET"],
        "WORKSPACE_MCP_PORT": port,
        "WORKSPACE_MCP_HOST": "127.0.0.1",  # local only: the server has no client authentication
        "OAUTHLIB_INSECURE_TRANSPORT": "1",  # the OAuth callback is plain http on localhost
    })
    if cfg.get("GMAIL_ACCOUNT_ID"):
        env["USER_GOOGLE_EMAIL"] = cfg["GMAIL_ACCOUNT_ID"]
    print(f"Starting {MCP_PACKAGE} on http://127.0.0.1:{port}/mcp with Gmail read and send scopes only", flush=True)
    os.execvpe("uvx", ["uvx", MCP_PACKAGE, "--transport", "streamable-http", "--permissions", "gmail:readonly+send"], env)


def _check() -> None:
    cfg = _local_config()
    account = cfg.get("GMAIL_ACCOUNT_ID")
    url = cfg.get("GMAIL_MCP_URL") or DEFAULT_URL
    if not account:
        sys.exit("Set GMAIL_ACCOUNT_ID in .env to the registered Gmail address")
    adapter = GmailAdapter(account=account, url=url)
    try:
        text = adapter._read("search_gmail_messages", {"query": "in:inbox", "page_size": 1})
    except MailNotConfigured as exc:
        sys.exit(str(exc))
    print(f"Gmail MCP OK: {account} is signed in at {url}. Inbox sample: {len(parse_search(text))} message(s).")


if __name__ == "__main__":
    commands = {"serve": _serve, "check": _check}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit("usage: python -m backend.mail serve | check")
    commands[sys.argv[1]]()
