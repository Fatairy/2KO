"""API and workflow tests in replay mode, on the synthetic snapshot. No network, no credentials."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import mail
from backend.db import ConfigMismatch, connect  # noqa: F401  (ConfigMismatch: clarity of the error path)
from backend.main import create_app
from backend.service import Settings
from tests import synthetic_acme as synth
from tests.conftest import CARTON_ALLOC, CARTON_ID, ORIGIN, ROTOR_ID

AUTH = {"Origin": ORIGIN}


def make_settings(tmp_path: Path, data_dir: Path, mode: str = "replay", db: str = "app.sqlite") -> Settings:
    return Settings(
        mode=mode, db_path=str(tmp_path / db), data_dir=str(data_dir), plan_file=synth.PLAN_FILE,
        plant=synth.PLANT, plan_start="2026-12-14", plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4],
        operator_name="Replay operator" if mode == "replay" else "Test Operator",
        origins=[ORIGIN], openai_api_key=None, openai_model="gpt-6-luna",
    )


@pytest.fixture
def client(tmp_path, data_dir):
    return TestClient(create_app(make_settings(tmp_path, data_dir)))


@pytest.fixture
def refreshed(client):
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["lastRefresh"]["result"] == "updated"
    return client


def carton(client):
    return client.get(f"/api/cases/{CARTON_ID}").json()


def new_draft(client):
    r = client.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH)
    assert r.status_code == 200, r.text
    return r.json()


def approved(client):
    draft = new_draft(client)
    r = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert r.status_code == 200, r.text
    return r.json()


def split_rows():
    return [{"date": "2026-12-18", "time": "05:30", "quantity": 6000},
            {"date": "2026-12-21", "time": None, "quantity": 14000}]


# ---------------------------------------------------------------- guard and modes


def test_writes_need_no_token_but_the_configured_origin(refreshed):
    body = {"allocationId": CARTON_ALLOC}
    url = f"/api/cases/{CARTON_ID}/drafts"
    assert refreshed.post(url, json=body).status_code == 403
    assert refreshed.post(url, json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert refreshed.post(url, json=body, headers={"Origin": ORIGIN}).status_code == 200


def test_client_supplied_actor_fields_are_rejected(refreshed):
    r = refreshed.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC, "actor": "someone"}, headers=AUTH)
    assert r.status_code == 422


def test_fixture_mode_is_read_only_and_serves_contracts(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="fixture", db="fx.sqlite")))
    listing = client.get("/api/cases")
    assert listing.status_code == 200 and listing.json()["mode"] == "fixture"
    detail = client.get("/api/cases/PLT-SYN:CMP-SYN-009:2026-W51?variant=baseline")
    assert detail.status_code == 200 and detail.json()["risk"] == "conditional"
    assert client.post("/api/data/refresh", json={"source": "local"}).status_code == 403


def test_replay_refuses_portal_refresh(refreshed):
    r = refreshed.post("/api/data/refresh", json={"source": "portal"}, headers=AUTH)
    assert r.status_code == 422 and r.json()["code"] == "replay_local_only"


def test_a_live_database_cannot_be_opened_in_replay_mode(tmp_path, data_dir):
    create_app(make_settings(tmp_path, data_dir, mode="live", db="shared.sqlite"))
    with pytest.raises(SystemExit):
        create_app(make_settings(tmp_path, data_dir, mode="replay", db="shared.sqlite"))


# ---------------------------------------------------------------- refresh


def test_reimport_of_unchanged_content_is_unchanged(refreshed):
    r = refreshed.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert r["lastRefresh"]["result"] == "unchanged" and r["changedCaseIds"] == []


def test_a_missing_required_source_keeps_the_prior_snapshot(refreshed, data_dir):
    before = refreshed.get("/api/cases").json()["snapshotId"]
    (data_dir / "acme/erp/open_shipments.csv").unlink()
    r = refreshed.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert r["lastRefresh"]["result"] == "failed"
    assert r["lastRefresh"]["errorCode"] == "missing_source"
    assert r["snapshotId"] == before
    assert refreshed.get("/api/cases").json()["cases"], "the prior queue stays visible"


def test_replay_is_pinned_to_the_first_source_digest(refreshed, data_dir):
    stock = data_dir / "acme/erp/stock_snapshot.csv"
    stock.write_text(stock.read_text(encoding="utf-8").replace("31000", "30000"), encoding="utf-8")
    r = refreshed.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "replay_source_changed"


# ---------------------------------------------------------------- drafts and sends


def test_draft_carries_the_chase_prefix_and_revisions(refreshed):
    draft = new_draft(refreshed)
    assert draft["subject"].startswith("[Chase C-001] Dock ETA confirmation for PO ")
    assert draft["recipient"].endswith("suppliers.invalid")
    edited = refreshed.patch(f"/api/drafts/{draft['id']}", json={"expectedRevision": draft["revision"], "subject": "Quick question", "body": "New body"}, headers=AUTH)
    assert edited.status_code == 200
    assert edited.json()["subject"].startswith("[Chase C-001] ") and edited.json()["revision"] == draft["revision"] + 1
    stale = refreshed.patch(f"/api/drafts/{draft['id']}", json={"expectedRevision": draft["revision"], "body": "x"}, headers=AUTH)
    assert stale.status_code == 409 and stale.json()["code"] == "stale_revision"


def test_only_one_open_draft_per_allocation(refreshed):
    draft = new_draft(refreshed)
    second = refreshed.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH)
    assert second.status_code == 409 and second.json()["code"] == "open_draft_exists"
    refreshed.post(f"/api/drafts/{draft['id']}/reject", json={"expectedRevision": draft["revision"], "reason": "superseded"}, headers=AUTH)
    third = refreshed.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH)
    assert third.status_code == 200 and third.json()["chaseReference"] == "C-002"


def test_approval_sends_once_and_repeats_return_the_same_send(refreshed):
    draft = new_draft(refreshed)
    first = refreshed.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    second = refreshed.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    assert first["send"]["id"] == second["send"]["id"]
    assert first["send"]["status"] == "simulated" and first["send"]["senderMailbox"] is None
    assert len(carton(refreshed)["recordedSends"]) == 1
    edit = refreshed.patch(f"/api/drafts/{draft['id']}", json={"expectedRevision": draft["revision"], "body": "late"}, headers=AUTH)
    assert edit.status_code == 409 and edit.json()["code"] == "draft_terminal"


def test_rejected_draft_is_terminal_and_never_sends(refreshed):
    draft = new_draft(refreshed)
    rejected = refreshed.post(f"/api/drafts/{draft['id']}/reject", json={"expectedRevision": draft["revision"], "reason": "wrong contact"}, headers=AUTH)
    assert rejected.status_code == 200 and rejected.json()["state"] == "rejected"
    again = refreshed.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert again.status_code == 409
    assert carton(refreshed)["recordedSends"] == []


def test_a_changed_allocation_blocks_approval_until_a_fresh_draft(tmp_path, data_dir):
    """Live mode accepts a changed source. The approval check runs before any provider call."""
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db="changed.sqlite")))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    draft = new_draft(client)
    po = data_dir / "acme/erp/purchase_orders_2025H2-2026.csv"
    rows = list(csv.reader(po.open(encoding="utf-8")))
    for row in rows:
        if row[0] == synth.PO_CARTON:
            row[5] = "19000"
    with po.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)
    refreshed = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert refreshed["lastRefresh"]["result"] == "updated"
    r = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "allocation_changed"
    assert client.get(f"/api/cases/{CARTON_ID}").json()["recordedSends"] == []


# ---------------------------------------------------------------- replies and review


def test_replay_reply_is_ready_and_identical_retries_reuse_it(refreshed):
    sent = approved(refreshed)
    url = f"/api/cases/{CARTON_ID}/replay-reply"
    first = refreshed.post(url, json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    second = refreshed.post(url, json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    assert first["id"] == second["id"]
    assert first["state"] == "ready" and first["source"] == "replay_fixture"
    assert first["allocations"] == [{"date": "2026-12-18", "time": "05:30", "quantity": 6000},
                                    {"date": "2026-12-21", "time": None, "quantity": 14000}]


def test_split_preview_then_accept_moves_friday_to_400_once(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    case = carton(refreshed)
    preview = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": proposal["id"],
        "allocations": proposal["allocations"], "evidenceIds": proposal["evidenceIds"], "manualCorrection": None,
    }, headers=AUTH).json()
    assert preview["forecast"]["working"]["days"][-1]["closing"] == 400
    command = {"expectedRevision": case["revision"], "reason": "split accepted", "targetType": "proposal",
               "decision": "accept", "targetId": proposal["id"], "previewId": preview["previewId"], "allocations": proposal["allocations"]}
    accepted = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json=command, headers=AUTH)
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["event"]["beforeProjectionRevision"] == 1 and body["event"]["afterProjectionRevision"] == 2
    assert body["case"]["working"]["days"][-1]["closing"] == 400
    assert body["case"]["priorWorking"]["days"][-1]["closing"] == 14400
    # An identical retry returns the saved event and adds nothing.
    retry = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json=command, headers=AUTH)
    assert retry.status_code == 200 and retry.json()["event"]["id"] == body["event"]["id"]
    assert len([e for e in refreshed.get(f"/api/cases/{CARTON_ID}").json()["events"] if e["type"] == "review_accept"]) == 1


def test_preview_rejects_a_quantity_that_differs_without_a_correction(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    case = carton(refreshed)
    edited = [{"date": "2026-12-18", "time": "05:30", "quantity": 5600}, {"date": "2026-12-21", "time": None, "quantity": 14000}]
    r = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": edited,
        "evidenceIds": [], "manualCorrection": None}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "correction_required"


def test_accepting_different_rows_than_previewed_returns_409(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    case = carton(refreshed)
    preview = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": proposal["allocations"],
        "evidenceIds": [], "manualCorrection": None}, headers=AUTH).json()
    wrong = [{"date": "2026-12-18", "time": "05:30", "quantity": 5600}, {"date": "2026-12-21", "time": None, "quantity": 14400}]
    r = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "x", "targetType": "proposal", "decision": "accept",
        "targetId": proposal["id"], "previewId": preview["previewId"], "allocations": wrong}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "preview_mismatch"


def test_a_stale_case_revision_refuses_review(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    r = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": 99, "reason": "x", "targetType": "proposal", "decision": "reject", "targetId": proposal["id"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "stale_revision"


def test_rejecting_a_proposal_leaves_the_projection_revision_alone(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "slip"}, headers=AUTH).json()
    before = carton(refreshed)
    r = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": before["revision"], "reason": "not this supplier", "targetType": "proposal",
        "decision": "reject", "targetId": proposal["id"]}, headers=AUTH)
    assert r.status_code == 200
    after = r.json()["case"]
    assert after["projectionRevision"] == before["projectionRevision"]
    assert after["revision"] == before["revision"] + 1
    assert [p["state"] for p in after["proposals"]] == ["rejected"]


def test_status_selection_on_the_conflict_changes_no_supply(refreshed):
    case = refreshed.get(f"/api/cases/{ROTOR_ID}").json()
    conflict = case["conflicts"][0]
    before_supply = case["working"]
    r = refreshed.post(f"/api/cases/{ROTOR_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "carrier record is current", "targetType": "conflict",
        "decision": "select_status", "targetId": conflict["id"], "selectedClaimId": conflict["claimIds"][1]}, headers=AUTH)
    assert r.status_code == 200, r.text
    after = r.json()["case"]
    assert after["conflicts"][0]["status"] == "selected"
    assert after["working"] == before_supply
    assert after["projectionRevision"] == case["projectionRevision"]
    bad = refreshed.post(f"/api/cases/{ROTOR_ID}/reviews", json={
        "expectedRevision": after["revision"], "reason": "x", "targetType": "conflict", "decision": "select_status",
        "targetId": "conf-not-current", "selectedClaimId": "nope"}, headers=AUTH)
    assert bad.status_code == 409 and bad.json()["code"] == "conflict_not_current"


# ---------------------------------------------------------------- live gates and restart


def test_live_send_without_gmail_is_recorded_failed_before_dispatch(tmp_path, data_dir, monkeypatch):
    monkeypatch.delenv("GMAIL_TOKEN_FILE", raising=False)
    monkeypatch.delenv("GMAIL_ACCOUNT_ID", raising=False)
    live = make_settings(tmp_path, data_dir, mode="live", db="live.sqlite")
    client = TestClient(create_app(live))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    assert sent["send"]["status"] == "failed"
    assert "not configured" in sent["send"]["failureReason"]
    assert sent["send"]["providerMessageId"] is None


def test_paste_intake_needs_review_and_is_idempotent(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db="paste.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    body = {"sendId": None, "sender": "supplier@example.invalid", "receivedAt": "2026-12-12T09:00:00",
            "body": "We can deliver on Monday.", "pastedMessageReference": "paste-1"}
    first = client.post(f"/api/cases/{CARTON_ID}/replies", json=body, headers=AUTH).json()
    second = client.post(f"/api/cases/{CARTON_ID}/replies", json=body, headers=AUTH).json()
    assert first["id"] == second["id"]
    assert first["state"] == "needs_review" and first["source"] == "user_attested"
    assert first["allocations"] is None and first["preview"] is None


def test_state_survives_a_restart(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir)
    first = TestClient(create_app(settings))
    first.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    sent = approved(first)
    proposal = first.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    before = first.get(f"/api/cases/{CARTON_ID}").json()
    restarted = TestClient(create_app(settings))
    after = restarted.get(f"/api/cases/{CARTON_ID}").json()
    assert after["drafts"] == before["drafts"]
    assert after["recordedSends"] == before["recordedSends"]
    assert after["proposals"][0]["id"] == proposal["id"]
    assert after["working"] == before["working"]
    assert after["lastRefresh"]["result"] == "updated"


def test_a_reply_can_attach_only_to_a_confirmed_send(tmp_path, data_dir, monkeypatch):
    monkeypatch.delenv("GMAIL_TOKEN_FILE", raising=False)
    monkeypatch.delenv("GMAIL_ACCOUNT_ID", raising=False)
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db="confirm.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    failed = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    assert failed["send"]["status"] == "failed"
    body = {"sendId": failed["send"]["id"], "sender": "supplier@example.invalid", "receivedAt": "2026-12-12T09:00:00",
            "body": "We can deliver on Monday.", "pastedMessageReference": None}
    r = client.post(f"/api/cases/{CARTON_ID}/replies", json=body, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "send_not_confirmed"


# ---------------------------------------------------------------- unreadable source data is a failed attempt (A5)


def test_a_corrupt_workbook_is_a_failed_attempt_and_keeps_the_prior_snapshot(refreshed, data_dir):
    before = refreshed.get("/api/cases").json()
    (data_dir / synth.TRACKER).write_bytes(b"not a zip")
    r = refreshed.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["lastRefresh"]["result"] == "failed" and r.json()["lastRefresh"]["errorCode"] == "invalid_source"
    after = refreshed.get("/api/cases").json()
    assert after["snapshotId"] == before["snapshotId"] and after["cases"] == before["cases"]


def test_a_short_csv_row_is_a_failed_attempt_and_keeps_the_prior_snapshot(refreshed, data_dir):
    before = refreshed.get("/api/cases").json()
    with (data_dir / "acme/erp/purchase_orders_2025H2-2026.csv").open("a", encoding="utf-8") as fh:
        fh.write("9000000009\n")
    r = refreshed.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["lastRefresh"]["result"] == "failed" and r.json()["lastRefresh"]["errorCode"] == "invalid_source"
    after = refreshed.get("/api/cases").json()
    assert after["snapshotId"] == before["snapshotId"] and after["cases"] == before["cases"]


# ---------------------------------------------------------------- draft actions are audited (A9)


def test_draft_create_approve_and_reject_each_write_an_audit_event(refreshed):
    first = new_draft(refreshed)  # C-001
    sent = refreshed.post(f"/api/drafts/{first['id']}/approve-send", json={"expectedRevision": first["revision"]}, headers=AUTH).json()
    refreshed.post(f"/api/drafts/{first['id']}/approve-send", json={"expectedRevision": first["revision"]}, headers=AUTH)  # repeat: no new event
    second = new_draft(refreshed)  # C-002
    refreshed.post(f"/api/drafts/{second['id']}/reject", json={"expectedRevision": second["revision"], "reason": "wrong contact"}, headers=AUTH)
    refreshed.post(f"/api/drafts/{second['id']}/reject", json={"expectedRevision": second["revision"], "reason": "wrong contact"}, headers=AUTH)  # identical retry
    events = [e for e in carton(refreshed)["events"] if e["type"].startswith(("draft_", "send_"))]
    assert sorted((e["type"], e["targetId"], e["actor"]) for e in events) == sorted([
        ("draft_created", first["id"], "Replay operator"),
        ("send_approved", first["id"], "Replay operator"),
        ("draft_created", second["id"], "Replay operator"),
        ("draft_rejected", second["id"], "Replay operator"),
    ])
    by_type = {e["type"]: e for e in events if e["targetId"] == first["id"] and e["type"] == "send_approved"}
    assert "C-001" in by_type["send_approved"]["reason"] and "simulated" in by_type["send_approved"]["reason"]
    rejected = next(e for e in events if e["type"] == "draft_rejected")
    assert "C-002" in rejected["reason"] and "wrong contact" in rejected["reason"] and rejected["at"]
    assert sent["send"]["status"] == "simulated"


def test_an_accepted_proposal_shows_the_preview_it_was_accepted_with(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    case = carton(refreshed)
    body = {"expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": proposal["allocations"],
            "evidenceIds": [], "manualCorrection": None}
    first = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json=body, headers=AUTH).json()
    second = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json=body, headers=AUTH).json()
    assert first["previewId"] != second["previewId"]
    accepted = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "split accepted", "targetType": "proposal", "decision": "accept",
        "targetId": proposal["id"], "previewId": first["previewId"], "allocations": proposal["allocations"]}, headers=AUTH)
    assert accepted.status_code == 200, accepted.text
    (shown,) = accepted.json()["case"]["proposals"]
    assert shown["state"] == "accepted" and shown["previewId"] == first["previewId"]


def test_a_different_re_accept_with_a_stale_preview_is_stale_not_decision_exists(refreshed):
    sent = approved(refreshed)
    proposal = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    case = carton(refreshed)
    body = {"expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": proposal["allocations"],
            "evidenceIds": [], "manualCorrection": None}
    first = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json=body, headers=AUTH).json()
    second = refreshed.post(f"/api/cases/{CARTON_ID}/reviews/preview", json=body, headers=AUTH).json()
    accepted = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "split accepted", "targetType": "proposal", "decision": "accept",
        "targetId": proposal["id"], "previewId": first["previewId"], "allocations": proposal["allocations"]}, headers=AUTH)
    assert accepted.status_code == 200, accepted.text
    again = refreshed.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "split accepted again", "targetType": "proposal", "decision": "accept",
        "targetId": proposal["id"], "previewId": second["previewId"], "allocations": proposal["allocations"]}, headers=AUTH)
    assert again.status_code == 409 and again.json()["code"] == "stale_revision"


def test_a_replay_reply_is_received_when_it_is_recorded_and_never_before_its_send(refreshed):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    berlin = ZoneInfo("Europe/Berlin")
    sent = approved(refreshed)
    reply = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    recorded = datetime.fromisoformat(reply["receivedAt"])
    sent_local = datetime.fromisoformat(sent["send"]["sentAt"]).astimezone(berlin).replace(tzinfo=None)
    now_local = datetime.now(berlin).replace(tzinfo=None)
    assert sent_local <= recorded <= now_local
    again = refreshed.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    assert again["id"] == reply["id"]  # the fingerprint is unchanged, so a repeat still dedupes


def test_the_draft_names_the_material_and_plant_from_the_case(refreshed):
    draft = new_draft(refreshed)
    assert "Shipping carton" in draft["body"] and synth.PLANT in draft["body"]
    assert "cartons" not in draft["body"] and "Hamburg" not in draft["body"]


def test_the_draft_falls_back_to_the_material_id_without_a_description(tmp_path, data_dir):
    from tests.test_radar import rewrite_csv

    rewrite_csv(data_dir / "acme/master/components.csv", lambda h, b: [[r[0], "" if r[0] == synth.CARTON else r[1], *r[2:]] for r in b])
    client = TestClient(create_app(make_settings(tmp_path, data_dir, db="no-desc.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    assert synth.CARTON in draft["body"] and "Shipping carton" not in draft["body"]


def test_events_list_in_the_order_they_happened_even_within_one_second(refreshed, monkeypatch):
    import itertools

    import backend.service as service_module

    counter = itertools.count()
    monkeypatch.setattr(service_module, "now_iso", lambda: "2026-12-12T10:00:00+01:00")
    # Ids that sort opposite to creation order: listing must follow insertion, not the id.
    monkeypatch.setattr(service_module, "new_id", lambda prefix: f"{prefix}-{10**9 - next(counter):012d}")
    draft = new_draft(refreshed)
    refreshed.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    second = new_draft(refreshed)
    refreshed.post(f"/api/drafts/{second['id']}/reject", json={"expectedRevision": second["revision"], "reason": "wrong contact"}, headers=AUTH)
    listed = [e["type"] for e in carton(refreshed)["events"] if e["type"].startswith(("draft_", "send_"))]
    assert listed == ["draft_created", "send_approved", "draft_created", "draft_rejected"]


def test_two_reviewed_shipments_on_one_po_line_cap_at_the_line_balance_in_preview_and_accept(tmp_path, data_dir, monkeypatch):
    """Section 3 (A4): reviewed allocations on one PO line share its open balance, in preview and in accept alike.

    The API cannot create a second chaseable allocation on a line that already has one (an excluded allocation
    cannot be chased, B3), so the second proposal is seeded in the database. Everything else goes through the API.
    """
    import json

    from tests.test_radar import rewrite_csv

    class Gmail:
        mailbox = "team@example.invalid"

        def send(self, **_kwargs):
            return mail.SendResult(message_id="m-line", thread_id="t-line")

    monkeypatch.setattr(mail, "gmail", lambda: Gmail())
    monkeypatch.setattr(mail, "configured_mailbox", lambda: Gmail.mailbox)
    settings = make_settings(tmp_path, data_dir, mode="live", db="line-cap.sqlite")
    client = TestClient(create_app(settings))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    assert sent["status"] == "sent"
    quote = "we can confirm 20,000 cartons for Monday 14 December at 05:00"
    proposal = client.post(f"/api/cases/{CARTON_ID}/replies", json={
        "sendId": sent["id"], "sender": sent["recipient"], "receivedAt": "2026-12-12T11:30:00", "body": f"Hello. {quote}.",
        "pastedMessageReference": None}, headers=AUTH).json()
    slot = [{"date": "2026-12-14", "time": "05:00", "quantity": 20000}]

    def current_revision() -> int:
        return client.get(f"/api/cases/{CARTON_ID}").json()["revision"]

    def preview(proposal_id, manual):
        r = client.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
            "expectedRevision": current_revision(), "proposalId": proposal_id, "allocations": slot, "evidenceIds": [],
            "manualCorrection": manual}, headers=AUTH)
        assert r.status_code == 200, r.text
        return r.json()

    def accept(proposal_id, preview_id):
        r = client.post(f"/api/cases/{CARTON_ID}/reviews", json={
            "expectedRevision": current_revision(), "reason": "slot confirmed", "targetType": "proposal", "decision": "accept",
            "targetId": proposal_id, "previewId": preview_id, "allocations": slot}, headers=AUTH)
        assert r.status_code == 200, r.text
        return r.json()["case"]

    correction = {"allocationId": CARTON_ALLOC, "sendId": sent["id"], "sender": sent["recipient"], "senderAttested": True,
                  "sourceEvidenceId": None, "sourceQuote": quote, "milestone": "dock_eta", "commitment": "confirmed",
                  "associationReason": "planner confirms the slot"}
    accept(proposal["id"], preview(proposal["id"], correction)["previewId"])

    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", lambda h, b: [*b, [
        "SHP-S-999", "LSP-S", "road", "PO S7K", "SUP-S01", synth.PO_CARTON, synth.CARTON, "RT-1", "PL", synth.PLANT, "", synth.PLANT,
        "2026-12-11", "2026-12-13", "booked", "", "", "2026-12-11T16:00:00+01:00", ""]])
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()["lastRefresh"]["result"] == "updated"

    other = f"{synth.PO_CARTON}/1@SHP-S-999"
    conn = connect(settings.db_path)
    conn.execute(
        "INSERT INTO proposals(id, case_id, send_id, fingerprint, allocation_id, po_line_id, shipment_id, milestone, commitment, source, sender, "
        "received_at, state, allocations_json, quote, body, evidence_ids_json, preview_id, manual_json, reason, base_revision) "
        "VALUES (?,?,NULL,?,?,?,?,?,?,'user_attested',?,?,'ready',?,?,?,'[]',NULL,NULL,?,?)",
        ("prp-second-line", CARTON_ID, "seeded-second-line", other, f"{synth.PO_CARTON}/1", "SHP-S-999", "dock_eta", "confirmed",
         sent["recipient"], "2026-12-12T11:45:00", json.dumps(slot), quote, f"Hello. {quote}.", "seeded for the line-cap test",
         current_revision()))
    conn.close()

    def monday_inbound(forecast):
        return {d["date"]: d for d in forecast["days"]}["2026-12-14"]["inbound"]

    previewed = preview("prp-second-line", None)
    assert monday_inbound(previewed["forecast"]["working"]) == 20000  # the line balance, not 40,000
    case = accept("prp-second-line", previewed["previewId"])
    assert monday_inbound(case["working"]) == 20000
    allocations = {a["id"]: a for a in case["allocations"]}
    assert allocations[CARTON_ALLOC]["status"] == "credited"
    assert allocations[other]["status"] == "excluded"
    assert allocations[other]["reason"] == "reviewed quantity exceeds the open PO balance"


# ---------------------------------------------------------------- pump and supply pages: every source opens


def _evidence_ids(payload) -> set[str]:
    found: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("evidenceIds", "stockEvidenceIds") and isinstance(v, list):
                    found.update(x for x in v if isinstance(x, str))
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(payload)
    return found


def test_every_source_on_the_pump_and_supply_pages_opens(refreshed):
    pages = [refreshed.get("/api/pumps/FG-SYN-1"), refreshed.get("/api/supply"), refreshed.get(f"/api/supply/{synth.CARTON}")]
    assert all(p.status_code == 200 for p in pages), [p.text for p in pages if p.status_code != 200]
    ids = set().union(*(_evidence_ids(p.json()) for p in pages))
    assert ids, "the pages cite their sources"
    missing = sorted(i for i in ids if refreshed.get(f"/api/evidence/{i}").status_code != 200)
    assert not missing, f"{len(missing)} of {len(ids)} sources do not open: {missing[:5]}"


def test_a_source_that_cites_a_whole_pdf_opens_on_the_page_that_names_it(refreshed, tmp_path, data_dir):
    import sqlite3

    import fitz  # pymupdf

    rel = "acme/context/engineering_change_TEST.pdf"
    pdf = fitz.open()
    pdf.new_page().insert_text((72, 72), "Cover page")
    pdf.new_page().insert_text((72, 300), "ECN-2026-118: housing revision C from 21 Dec")
    pdf.save(data_dir / rel)
    conn = sqlite3.connect(tmp_path / "app.sqlite")
    with conn:
        conn.execute("INSERT INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) "
                     "VALUES ('ev-pdftest00001', NULL, 'engineering_change', ?, 'ECN-2026-118 CMP-ECP-005: rev C', NULL, 'local_snapshot', '2026-12-12')",
                     (rel,))
        conn.execute("INSERT INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at) "
                     "VALUES ('ev-pdftest00002', NULL, 'inspection', ?, 'no identifier in this file', NULL, 'local_snapshot', '2026-12-12')",
                     (rel,))
    conn.close()

    found = refreshed.get("/api/evidence/ev-pdftest00001")
    assert found.status_code == 200, found.text
    loc = found.json()["evidence"]["locator"]
    assert loc["kind"] == "page_box" and loc["page"] == 2 and loc["method"] == "pdf-text-layer"
    x0, y0, x1, y1 = loc["bbox"]
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 and (x1 - x0) < 1
    assert found.json()["document"]["path"] == rel and found.json()["evidence"]["sourceType"] == "pdf_text"

    whole = refreshed.get("/api/evidence/ev-pdftest00002").json()["evidence"]["locator"]
    assert (whole["page"], whole["bbox"]) == (1, [0, 0, 1, 1])
