"""Background mail watch (live mode): every minute, pick up supplier emails and replies from the team Gmail.

One pass, read-only towards Gmail:
1. Supplier emails sent from the mailbox outside this app (another machine, Gmail itself) are recorded
   on their case, labelled "Imported from Gmail" (backend/mail_import.py). Only new messages whose
   subject names a chase or PO line are downloaded.
2. The Reply Reader runs for every confirmed Chaser send, exactly as the "Check Gmail replies" button does:
   new replies become supplier-reply proposals for a person to review. Replies already on file are skipped.

Supplier-loop replies are read by the loop's own background reader (backend/supplier_loop.py).
Nothing is sent and the forecast never changes here. Set MAIL_WATCH=0 to switch it off and
MAIL_WATCH_SECONDS to change the interval (default 60).
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

from . import mail, mail_import

WATCH_SECONDS = float(os.environ.get("MAIL_WATCH_SECONDS", "60"))
_pass_lock = threading.Lock()  # one pass at a time, even if a pass runs long
# The last finished pass, for the "last checked" line on the Emails and Replies pages.
_status: dict[str, Any] = {"lastCheckedAt": None, "ok": None, "error": None, "lastNewAt": None, "running": False}


def status(settings: Any) -> dict[str, Any]:
    """When the mailbox was last checked, and whether the watch is on."""
    enabled = settings.mode == "live" and os.environ.get("MAIL_WATCH", "1") == "1"
    return {**_status, "enabled": enabled, "intervalSeconds": int(WATCH_SECONDS), "mode": settings.mode}


def _record(ok: bool, error: str | None, found_new: bool) -> None:
    from .service import now_iso

    at = now_iso()
    _status.update(lastCheckedAt=at, ok=ok, error=error)
    if found_new:
        _status["lastNewAt"] = at


def run_once(settings: Any, *, adapter: mail.GmailAdapter | None = None) -> dict[str, Any]:
    """One watch pass. Returns {"imported": [...], "replies": {sendId: count}, "errors": [...]}."""
    from .db import connect
    from .service import ApiError, Service
    from .supplier_loop import Loop, init

    out: dict[str, Any] = {"imported": [], "replies": {}, "errors": []}
    adapter = adapter or mail.gmail()
    if not adapter.mailbox:
        return out
    if not _pass_lock.acquire(blocking=False):
        return out
    try:
        conn = connect(settings.db_path, init_schema=False)
        try:
            init(conn)
            svc = Service(conn, settings)
            sent = mail_import.read_sent(adapter, limit=50, skip=mail_import.known_sent_ids(conn), supplier_only=True)
            if sent:
                chases = mail_import.import_chases(svc, sent, adapter.mailbox, dry_run=False)
                out["imported"] += [r for r in chases if r["action"] == "imported"]
                if settings.data_dir:
                    loop = Loop(conn, settings.data_dir, actor=mail_import.IMPORT_ACTOR, live=True)
                    out["imported"] += [r for r in mail_import.import_loop_sends(loop, sent, dry_run=False) if r["action"] == "imported"]
            mailbox = adapter.mailbox.lower()
            for send in conn.execute("SELECT id, case_id, sender_mailbox FROM sends WHERE status = 'sent'").fetchall():
                if (send["sender_mailbox"] or "").lower() != mailbox:
                    continue
                before = conn.execute("SELECT COUNT(*) FROM proposals WHERE send_id = ?", (send["id"],)).fetchone()[0]
                try:
                    svc.sync_replies(send["case_id"], send["id"])
                except ApiError as exc:
                    # A part or delivery that left the current forecast (retired, delivered) has nothing left
                    # to file a reply against: skip that send, it is not a mailbox problem.
                    if exc.code not in ("case_retired", "allocation_missing", "sync_in_progress"):
                        out["errors"].append({"sendId": send["id"], "code": exc.code})
                    continue
                after = conn.execute("SELECT COUNT(*) FROM proposals WHERE send_id = ?", (send["id"],)).fetchone()[0]
                if after > before:
                    out["replies"][send["id"]] = after - before
        finally:
            conn.close()
    finally:
        _pass_lock.release()
    return out


def start(settings: Any) -> None:
    """Start the watch thread in live mode (MAIL_WATCH=1, the default)."""
    if settings.mode != "live" or os.environ.get("MAIL_WATCH", "1") != "1":
        return

    def loop() -> None:
        while True:
            time.sleep(WATCH_SECONDS)
            _status["running"] = True
            try:
                if not mail.gmail().mailbox:
                    _record(False, "not_configured", False)
                    continue
                result = run_once(settings)
                found_new = bool(result["imported"] or result["replies"])
                problem = result["errors"][0]["code"] if result["errors"] else None
                _record(problem is None, problem, found_new)
                if found_new or result["errors"]:
                    print(f"[mail-watch] imported {len(result['imported'])} email(s), "
                          f"{sum(result['replies'].values())} new reply(ies), errors {result['errors']}", flush=True)
            except Exception as exc:  # keep watching; the next pass retries
                _record(False, "mailbox_unavailable" if "MCP" in str(exc) or "Gmail" in str(exc) else type(exc).__name__, False)
                print(f"[mail-watch] pass failed: {type(exc).__name__}: {exc}", flush=True)
            finally:
                _status["running"] = False

    threading.Thread(target=loop, name="mail-watch", daemon=True).start()
