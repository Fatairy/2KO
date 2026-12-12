"""The background mail watch (backend/mail_watch.py): one pass on a Gmail stand-in. Never sends, never calls OpenAI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend import mail, mail_watch
from backend.main import create_app
from tests import synthetic_acme as synth
from tests.test_api import AUTH, make_settings
from tests.test_mail_mcp import search_text

MAILBOX = "team@example.invalid"
SUPPLIER = "alex.example@suppliers.invalid"
CHASE = f"[Chase C-002] Dock ETA confirmation for PO {synth.PO_CARTON}"


class WatchedGmail:
    """Sent folder with one chase and one interview email; the supplier answers the chase once."""

    def __init__(self):
        self.mailbox = MAILBOX
        self.downloads: list[str] = []
        self.replies: list[mail.ReplyMessage] = []

    def _read(self, tool, args):
        if tool == "search_gmail_messages":
            return search_text(("m-chase", "t-1", CHASE, MAILBOX, "Sat, 12 Dec 2026 11:06:44 +0100"),
                               ("m-interview", "t-2", "Quick questions about how you spot part shortages", MAILBOX,
                                "Sat, 12 Dec 2026 11:10:00 +0100"))
        if tool == "get_gmail_message_content":
            self.downloads.append(args["message_id"])
            subject = CHASE if args["message_id"] == "m-chase" else "Quick questions"
            return (f"Message ID: {args['message_id']}\nSubject: {subject}\nFrom: {MAILBOX}\nTo: {SUPPLIER}\n"
                    f"Date: Sat, 12 Dec 2026 11:06:44 +0100\n\n--- BODY ---\nPlease confirm the dock ETA.")
        raise AssertionError(tool)

    def list_replies(self, *, chase_reference, sender, since, skip_ids=frozenset(), limit=20):
        assert sender == SUPPLIER and chase_reference == "C-002"
        return [r for r in self.replies if r.message_id not in skip_ids]

    def send(self, **_):
        raise AssertionError("the watch never sends")


def test_one_pass_imports_new_supplier_emails_and_files_their_replies(tmp_path, data_dir, monkeypatch):
    settings = make_settings(tmp_path, data_dir, mode="live")
    client = TestClient(create_app(settings))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    gmail = WatchedGmail()
    monkeypatch.setattr(mail, "gmail", lambda: gmail)

    first = mail_watch.run_once(settings, adapter=gmail)
    assert [r["chaseReference"] for r in first["imported"]] == ["C-002"]
    assert gmail.downloads == ["m-chase"], "only the supplier email is downloaded, never the interview"
    assert first["replies"] == {} and first["errors"] == []

    gmail.replies.append(mail.ReplyMessage("r-1", "t-1", SUPPLIER, "2026-12-12T11:09:11", f"Re: {CHASE}",
                                           "Confirmed: 6,000 on Friday 18 Dec at 05:30, 14,000 on Monday 21 Dec."))
    second = mail_watch.run_once(settings, adapter=gmail)
    assert second["imported"] == [] and list(second["replies"].values()) == [1]
    assert gmail.downloads == ["m-chase"], "a send already on file is not downloaded again"

    third = mail_watch.run_once(settings, adapter=gmail)
    assert third == {"imported": [], "replies": {}, "errors": []}

    case = client.get(f"/api/cases/{synth.PLANT}:{synth.CARTON}:2026-W51").json()
    assert [s["chaseReference"] for s in case["recordedSends"]] == ["C-002"]
    assert [p["sender"] for p in case["proposals"]] == [SUPPLIER]


def test_the_watch_does_nothing_without_a_mailbox(tmp_path, data_dir):
    class NoMailbox:
        mailbox = None

    assert mail_watch.run_once(make_settings(tmp_path, data_dir, mode="live"), adapter=NoMailbox()) == {
        "imported": [], "replies": {}, "errors": []}


def test_the_loop_mail_feed_lists_sends_and_replies_newest_first(tmp_path, data_dir):
    import sqlite3

    from backend.supplier_loop import init

    settings = make_settings(tmp_path, data_dir, mode="live")
    client = TestClient(create_app(settings))
    conn = sqlite3.connect(settings.db_path)
    init(conn)
    with conn:
        for i, at in enumerate(["2026-12-12T09:00:00Z", "2026-12-12T10:46:32Z"]):
            conn.execute("INSERT INTO loop_sends(id, case_id, draft_id, draft_revision, recipient, subject, body, approved_by, "
                         "approved_at, status, message_id, thread_id, failure_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (f"lsn-{i}", "po_date:X/1", f"ldr-{i}", 1, SUPPLIER, f"PO X/1 #{i}", "b", "Omar", at, "sent", f"m-{i}", "t", None))
        conn.execute("INSERT INTO loop_replies(message_id, case_id, send_id, sender, received_at, subject, body, origin, summary, "
                     "evidence_json, claims_json, cost_usd, read_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     ("r-1", "po_date:X/1", "lsn-1", SUPPLIER, "2026-12-12T10:50:31Z", "Re: PO X/1", "Confirmed 1 Feb.", "gmail_metadata",
                      "Confirms 1 Feb.", "[]", "[]", None, "2026-12-12T10:51:00Z"))
    conn.close()
    feed = client.get("/api/loop/mail").json()
    assert [s["sentAt"] for s in feed["sends"]] == ["2026-12-12T11:46:32+01:00", "2026-12-12T10:00:00+01:00"]  # Berlin time
    assert [(r["id"], r["summary"], r["title"]) for r in feed["replies"]] == [("r-1", "Confirms 1 Feb.", "po_date:X/1")]


def test_the_mail_status_says_when_the_mailbox_was_last_checked(tmp_path, data_dir, monkeypatch):
    monkeypatch.setattr(mail_watch, "_status", {"lastCheckedAt": None, "ok": None, "error": None, "lastNewAt": None, "running": False})
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live")))
    first = client.get("/api/mail/status").json()
    assert first["lastCheckedAt"] is None and first["enabled"] is False  # tests switch the watch off (MAIL_WATCH=0)
    assert first["intervalSeconds"] == int(mail_watch.WATCH_SECONDS)

    mail_watch._record(True, None, found_new=True)
    checked = client.get("/api/mail/status").json()
    assert checked["ok"] is True and checked["lastCheckedAt"] == checked["lastNewAt"]

    mail_watch._record(False, "mailbox_unavailable", found_new=False)
    failed = client.get("/api/mail/status").json()
    assert (failed["ok"], failed["error"]) == (False, "mailbox_unavailable")
    assert failed["lastNewAt"] == checked["lastNewAt"], "a failed check keeps the time new mail was last found"


def test_a_send_whose_delivery_left_the_forecast_is_skipped_quietly(tmp_path, data_dir, monkeypatch):
    from backend.service import ApiError, Service

    settings = make_settings(tmp_path, data_dir, mode="live")
    client = TestClient(create_app(settings))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    gmail = WatchedGmail()
    monkeypatch.setattr(mail, "gmail", lambda: gmail)
    assert [r["chaseReference"] for r in mail_watch.run_once(settings, adapter=gmail)["imported"]] == ["C-002"]

    def gone(self, case_id, send_id):
        raise ApiError(409, "allocation_missing", "the delivery is no longer on order")

    monkeypatch.setattr(Service, "sync_replies", gone)
    assert mail_watch.run_once(settings, adapter=gmail)["errors"] == []
