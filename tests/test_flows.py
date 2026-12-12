"""Workflow checks from HACKATHON_PLAN.md §6 that need the service, a database or a mocked provider.

No network: Gmail and the portal are replaced by fakes and mock transports.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import import_acme, mail, portal
from backend.db import connect
from backend.main import create_app
from backend.service import ApiError, Service
from tests import synthetic_acme as synth
from tests.conftest import CARTON_ALLOC, CARTON_ID, ORIGIN
from tests.test_api import AUTH, approved, make_settings, new_draft


# ---------------------------------------------------------------- refresh concurrency and failed import


def test_an_overlapping_refresh_is_refused(tmp_path, data_dir):
    service = Service(connect(tmp_path / "busy.sqlite"), make_settings(tmp_path, data_dir, db="busy.sqlite"))
    assert service._refresh_lock.acquire(blocking=False)
    try:
        with pytest.raises(ApiError) as exc:
            service.refresh("local")
        assert exc.value.code == "refresh_in_progress" and exc.value.status == 409
    finally:
        service._refresh_lock.release()


def test_a_failed_first_import_leaves_an_empty_queue_with_the_reason(tmp_path, data_dir):
    (data_dir / "acme/erp/open_shipments.csv").unlink()
    client = TestClient(create_app(make_settings(tmp_path, data_dir, db="first-fail.sqlite")))
    body = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert body["lastRefresh"]["result"] == "failed" and body["snapshotId"] is None
    listing = client.get("/api/cases").json()
    assert listing["cases"] == [] and listing["snapshotId"] is None
    assert listing["lastRefresh"]["errorCode"] == "missing_source"


# ---------------------------------------------------------------- send recovery and reconciliation


def test_a_restart_converts_an_abandoned_send_to_delivery_unknown(tmp_path, data_dir, monkeypatch):
    monkeypatch.delenv("GMAIL_TOKEN_FILE", raising=False)
    monkeypatch.delenv("GMAIL_ACCOUNT_ID", raising=False)
    settings = make_settings(tmp_path, data_dir, mode="live", db="abandon.sqlite")
    client = TestClient(create_app(settings))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    conn = connect(settings.db_path)
    conn.execute("UPDATE sends SET status = 'sending' WHERE id = ?", (sent["send"]["id"],))
    conn.close()
    restarted = TestClient(create_app(settings))  # the single backend process resolves abandoned reservations
    row = restarted.get(f"/api/cases/{CARTON_ID}").json()["recordedSends"][0]
    assert row["status"] == "delivery_unknown"


class FakeMail:
    def __init__(self, match=None, configured=True):
        self.match = match
        self.configured = configured

    def find_sent(self, **_kwargs):
        if not self.configured:
            raise mail.MailNotConfigured("Gmail grant does not match the registered account")
        return self.match


def _unknown_send(tmp_path, data_dir, monkeypatch, db):
    monkeypatch.delenv("GMAIL_TOKEN_FILE", raising=False)
    settings = make_settings(tmp_path, data_dir, mode="live", db=db)
    client = TestClient(create_app(settings))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    conn = connect(settings.db_path)
    conn.execute("UPDATE sends SET status = 'delivery_unknown' WHERE id = ?", (sent["send"]["id"],))
    conn.close()
    return client, sent["send"]["id"]


def test_reconcile_confirms_a_unique_sent_match(tmp_path, data_dir, monkeypatch):
    client, send_id = _unknown_send(tmp_path, data_dir, monkeypatch, "recon-ok.sqlite")
    monkeypatch.setattr(mail, "gmail", lambda: FakeMail(match=mail.SentMatch(message_id="m-9", thread_id="t-9")))
    r = client.post(f"/api/sends/{send_id}/reconcile", json={}, headers=AUTH).json()
    assert r["status"] == "sent" and r["providerMessageId"] == "m-9"


def test_reconcile_keeps_the_outcome_unknown_without_a_match(tmp_path, data_dir, monkeypatch):
    client, send_id = _unknown_send(tmp_path, data_dir, monkeypatch, "recon-none.sqlite")
    monkeypatch.setattr(mail, "gmail", lambda: FakeMail(match=None))
    assert client.post(f"/api/sends/{send_id}/reconcile", json={}, headers=AUTH).json()["status"] == "delivery_unknown"


def test_reconcile_refuses_a_mismatched_mailbox(tmp_path, data_dir, monkeypatch):
    client, send_id = _unknown_send(tmp_path, data_dir, monkeypatch, "recon-mismatch.sqlite")
    monkeypatch.setattr(mail, "gmail", lambda: FakeMail(configured=False))
    r = client.post(f"/api/sends/{send_id}/reconcile", json={}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "mailbox_unavailable"


# ---------------------------------------------------------------- replay: two sends, two proposals


def test_two_simulated_sends_each_get_their_own_proposal(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, db="two-sends.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    first = approved(client)
    draft2 = new_draft(client)  # allowed: the first draft is frozen, not open
    second = client.post(f"/api/drafts/{draft2['id']}/approve-send", json={"expectedRevision": draft2["revision"]}, headers=AUTH).json()
    assert first["send"]["id"] != second["send"]["id"]
    url = f"/api/cases/{CARTON_ID}/replay-reply"
    p1 = client.post(url, json={"sendId": first["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    p2 = client.post(url, json={"sendId": second["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    assert p1["id"] != p2["id"] and p1["sendId"] != p2["sendId"]
    again = client.post(url, json={"sendId": first["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    assert again["id"] == p1["id"]  # an identical retry returns the original proposal


# ---------------------------------------------------------------- extraction gate


def _alloc(qty=20000):
    return {"id": "a", "quantity": qty}


def test_a_fabricated_quote_stays_needs_review():
    extraction = {"milestone": "dock_eta", "commitment": "confirmed",
                  "allocations": [{"date": "2026-12-18", "time": None, "quantity": 9000}], "quote": "We will ship 9000"}
    state, reason, *_ = Service._judge_extraction(extraction, "Hello, we can ship 6,000 on Friday.", _alloc())
    assert state == "needs_review" and "not verbatim" in reason


def test_a_production_completion_claim_stays_needs_review():
    body = "The cartons finished production on Friday and are ready for collection."
    extraction = {"milestone": "dispatch", "commitment": "confirmed",
                  "allocations": [{"date": "2026-12-18", "time": None, "quantity": 6000}], "quote": "finished production on Friday"}
    state, reason, *_ = Service._judge_extraction(extraction, body, _alloc())
    assert state == "needs_review" and "milestone is dispatch" in reason


def test_a_verbatim_confirmed_dock_update_is_ready():
    body = "For delivery to the Hamburg plant dock we can confirm 6,000 cartons for Friday 18 December."
    extraction = {"milestone": "dock_eta", "commitment": "confirmed",
                  "allocations": [{"date": "2026-12-18", "time": None, "quantity": 6000}],
                  "quote": "we can confirm 6,000 cartons for Friday 18 December."}
    state, *_ = Service._judge_extraction(extraction, body, _alloc())
    assert state == "ready"


# ---------------------------------------------------------------- portal: checksum retry and outage


def _portal_settings(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir, mode="live", db="portal.sqlite")
    return settings


def _listing_for(data_dir: Path, shas: dict[str, str] | None = None) -> list[dict]:
    supplier_paths = [str(p.relative_to(data_dir)) for p in data_dir.glob("suppliers/SUP-*/*.csv")]
    items = []
    for rel in import_acme.required_relpaths(synth.PLAN_FILE, supplier_paths):
        content = (data_dir / rel).read_bytes()
        sha = (shas or {}).get(rel, hashlib.sha256(content).hexdigest())
        items.append({"path": rel, "sha256": sha, "bytes": len(content), "url": f"https://portal.example/api/v1/files/{rel}"})
    return items


def test_a_file_that_changes_between_listing_and_download_is_retried_once(tmp_path, data_dir, monkeypatch):
    monkeypatch.setenv("ACME_API_KEY", "team-token")
    monkeypatch.setenv("ACME_PORTAL_BASE_URL", "https://portal.example")
    target = data_dir / "acme/erp/stock_snapshot.csv"
    old_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    target.write_text(target.read_text(encoding="utf-8").replace("31000", "30000"), encoding="utf-8")  # changed after listing
    listing_calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/files":
            listing_calls["n"] += 1
            shas = {"acme/erp/stock_snapshot.csv": old_sha} if listing_calls["n"] == 1 else None
            return httpx.Response(200, json={"count": 1, "files": _listing_for(data_dir, shas)})
        rel = request.url.path.removeprefix("/api/v1/files/")
        return httpx.Response(200, content=(data_dir / rel).read_bytes())

    service = Service(connect(tmp_path / "portal.sqlite"), _portal_settings(tmp_path, data_dir))
    result = service._refresh_portal(transport=httpx.MockTransport(handler))
    assert result["lastRefresh"]["result"] == "updated"
    assert listing_calls["n"] == 2


def test_recurring_refresh_archives_only_replaced_versions(tmp_path, data_dir, monkeypatch):
    from backend import portal

    monkeypatch.setenv("ACME_API_KEY", "team-token")
    monkeypatch.setenv("ACME_PORTAL_BASE_URL", "https://portal.example")
    archive = tmp_path / "archive"
    monkeypatch.setattr(portal, "ARCHIVE_ROOT", archive)
    archive.mkdir()
    (archive / "files.json").write_text('{"previous":true}')
    target = "acme/erp/stock_snapshot.csv"
    stock = data_dir / target
    downloads = []

    def handler(request):
        if request.url.path == "/api/v1/files":
            return httpx.Response(200, json={"files": _listing_for(data_dir)})
        rel = request.url.path.removeprefix("/api/v1/files/")
        downloads.append(rel)
        return httpx.Response(200, content=(data_dir / rel).read_bytes())

    svc = Service(connect(tmp_path / "portal.sqlite"), _portal_settings(tmp_path, data_dir))
    transport = httpx.MockTransport(handler)
    def refresh():
        return svc._refresh_portal(transport=transport)["lastRefresh"]["result"]

    assert refresh() == "updated"
    downloads.clear()
    assert refresh() == "unchanged"
    assert not downloads and not (archive / "snapshots").exists()
    versions = []
    for old, new in [("31000", "30000"), ("30000", "29000")]:
        versions.append(stock.read_bytes())
        stock.write_text(stock.read_text().replace(old, new))
        assert refresh() == "updated"
    assert downloads == [target, target]
    snapshots = sorted((archive / "snapshots").iterdir())
    assert [(s / target).read_bytes() for s in snapshots] == versions
    assert all((s / "files.json").read_text() == '{"previous":true}' for s in snapshots)


def test_a_portal_outage_keeps_the_prior_snapshot_and_local_reload_still_works(tmp_path, data_dir, monkeypatch):
    monkeypatch.setenv("ACME_API_KEY", "team-token")
    monkeypatch.setenv("ACME_PORTAL_BASE_URL", "https://portal.example")
    settings = _portal_settings(tmp_path, data_dir)
    service = Service(connect(tmp_path / "portal.sqlite"), settings)
    service.refresh("local")  # a prior local snapshot is active
    prior = service._active_snapshot_id()

    def down(request):
        return httpx.Response(503)

    result = service._refresh_portal(transport=httpx.MockTransport(down))
    assert result["lastRefresh"]["result"] == "failed"
    assert result["lastRefresh"]["errorCode"] == "portal_unavailable"
    assert result["snapshotId"] == prior
    again = service.refresh("local")  # local reload is unaffected
    assert again["lastRefresh"]["result"] == "unchanged"


# ---------------------------------------------------------------- manual correction (replay fixture, labelled)


def test_a_planner_correction_previews_and_accepts_a_pending_reply(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, db="correction.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    sent = approved(client)
    url = f"/api/cases/{CARTON_ID}/replay-reply"
    proposal = client.post(url, json={"sendId": sent["send"]["id"], "scenario": "pending"}, headers=AUTH).json()
    assert proposal["state"] == "needs_review" and "Estimate only" in proposal["reason"]
    case = client.get(f"/api/cases/{CARTON_ID}").json()
    preview_url = f"/api/cases/{CARTON_ID}/reviews/preview"
    rows = [{"date": "2026-12-18", "time": "05:59", "quantity": 6000}]
    no_correction = client.post(preview_url, json={"expectedRevision": case["revision"], "proposalId": proposal["id"],
                                                   "allocations": rows, "evidenceIds": [], "manualCorrection": None}, headers=AUTH)
    assert no_correction.status_code == 409 and no_correction.json()["code"] == "correction_required"
    correction = {"allocationId": CARTON_ALLOC, "sendId": sent["send"]["id"], "sender": sent["send"]["recipient"],
                  "senderAttested": True, "sourceEvidenceId": proposal["evidenceIds"][0],
                  "sourceQuote": "We expect to deliver 6,000 cartons for Friday 18 December before 06:00",
                  "milestone": "dock_eta", "commitment": "confirmed",
                  "associationReason": "Reply names the same send and the same Friday quantity; planner confirms the slot"}
    fabricated = dict(correction, sourceQuote="We will deliver 9,000 cartons on Monday")
    bad = client.post(preview_url, json={"expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": rows,
                                         "evidenceIds": [], "manualCorrection": fabricated}, headers=AUTH)
    assert bad.status_code == 422 and bad.json()["code"] == "quote_not_in_reply"
    pv = client.post(preview_url, json={"expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": rows,
                                        "evidenceIds": [], "manualCorrection": correction}, headers=AUTH).json()
    assert pv["forecast"]["working"]["days"][-1]["closing"] == 400
    accepted = client.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "corrected from the pending reply", "targetType": "proposal",
        "decision": "accept", "targetId": proposal["id"], "previewId": pv["previewId"], "allocations": rows}, headers=AUTH)
    assert accepted.status_code == 200
    final = accepted.json()["case"]
    stored = [p for p in final["proposals"] if p["id"] == proposal["id"]][0]
    assert stored["state"] == "accepted" and stored["manualCorrection"]["senderAttested"] is True
    assert final["working"]["days"][-1]["closing"] == 400


def test_a_seed_with_an_unknown_send_fails(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, db="unknown-send.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    r = client.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": "snd-not-approved", "scenario": "split"}, headers=AUTH)
    assert r.status_code == 404 and r.json()["code"] == "send_not_found"
