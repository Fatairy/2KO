"""Importing supplier emails sent outside this database (backend/mail_import.py). No network: sends are given directly."""

from __future__ import annotations

from backend import mail_import
from backend.db import connect
from backend.service import Service
from tests import synthetic_acme as synth
from tests.test_api import AUTH, make_settings

from fastapi.testclient import TestClient

from backend.main import create_app


def _sent(mid: str, subject: str, at: str, to: str = "alex.example@suppliers.invalid") -> mail_import.SentEmail:
    return mail_import.SentEmail(mid, "t-" + mid, to, subject, "Please confirm the dock ETA.", at)


def _service(tmp_path, data_dir) -> Service:
    settings = make_settings(tmp_path, data_dir, mode="live")
    client = TestClient(create_app(settings))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    return Service(connect(settings.db_path, init_schema=False), settings)


def test_a_chase_sent_outside_the_app_is_recorded_once_and_labelled(tmp_path, data_dir):
    svc = _service(tmp_path, data_dir)
    po = synth.PO_CARTON
    sent = [
        _sent("m-1", f"[Chase C-002] Dock ETA confirmation for PO {po}", "2026-12-12T11:06:44"),
        _sent("m-2", f"[Chase C-002] Dock ETA confirmation for PO {po}", "2026-12-12T11:24:00"),  # a resend: same chase
        _sent("m-3", "Quick questions about how you spot part shortages", "2026-12-12T11:30:00"),  # no PO: left alone
        _sent("m-4", "[Chase C-009] Dock ETA confirmation for PO 999999999", "2026-12-12T11:40:00"),  # no case has it
    ]
    out = mail_import.import_chases(svc, sent, "team@example.invalid", dry_run=False)
    assert [(r["chaseReference"], r["action"]) for r in out] == [("C-002", "imported"), ("C-009", "skipped: no open case has this PO")]

    send = svc.conn.execute("SELECT * FROM sends").fetchone()
    assert (send["status"], send["provider_message_id"], send["sent_at"]) == ("sent", "m-1", "2026-12-12T11:06:44")
    assert send["actor"] == mail_import.IMPORT_ACTOR and send["sender_mailbox"] == "team@example.invalid"
    draft = svc.conn.execute("SELECT * FROM drafts WHERE id = ?", (send["draft_id"],)).fetchone()
    assert (draft["state"], draft["origin"], draft["chase_reference"]) == ("frozen", "gmail_import", "C-002")
    event = svc.conn.execute("SELECT * FROM events WHERE type = 'send_imported'").fetchone()
    assert event is not None and "m-1" in event["reason"]

    again = mail_import.import_chases(svc, sent, "team@example.invalid", dry_run=False)
    assert again[0]["action"] == "already on file"
    assert svc.conn.execute("SELECT COUNT(*) FROM sends").fetchone()[0] == 1


def test_a_dry_run_writes_nothing(tmp_path, data_dir):
    svc = _service(tmp_path, data_dir)
    sent = [_sent("m-1", f"[Chase C-002] Dock ETA confirmation for PO {synth.PO_CARTON}", "2026-12-12T11:06:44")]
    assert mail_import.import_chases(svc, sent, "team@example.invalid", dry_run=True)[0]["action"] == "would import"
    assert svc.conn.execute("SELECT COUNT(*) FROM sends").fetchone()[0] == 0


def test_loop_times_are_stored_in_utc():
    assert mail_import._utc_z("2026-12-12T11:46:32") == "2026-12-12T10:46:32Z"  # Berlin is UTC+1 in December
