"""Regression tests for the ten verified backend bugs. No network, no credentials."""

from __future__ import annotations

import json
import threading
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import mail, radar
from backend.db import connect, write_txn
from backend.import_acme import SourceError
from backend.main import create_app
from backend.service import ApiError, Service
from tests import synthetic_acme as synth
from tests.conftest import CARTON_ALLOC, CARTON_ID, ROTOR_ID, installment_decision, load_inputs
from tests.test_api import AUTH, approved, make_settings, new_draft, split_rows
from tests.test_radar import compute, insert_unrelated_po_row_at_top, rewrite_csv


def _client(tmp_path, data_dir, mode="replay", db="fix.sqlite", **overrides):
    settings = replace(make_settings(tmp_path, data_dir, mode=mode, db=db), **overrides)
    client = TestClient(create_app(settings))
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["lastRefresh"]["result"] == "updated"
    return client, settings


# ---------------------------------------------------------------- 1. model draft outside the write lock


def test_a_model_draft_through_the_api_settles_one_ledger_row(tmp_path, data_dir, monkeypatch):
    client, settings = _client(tmp_path, data_dir, mode="live", openai_api_key="sk-test")
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "2")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"output_text": json.dumps({"body": "Model draft body."}),
                                         "usage": {"input_tokens": 1000, "output_tokens": 100}})

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(
        transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "max_retries"}))
    r = client.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["origin"] == "model" and r.json()["body"] == "Model draft body."
    conn = connect(settings.db_path)
    rows = conn.execute("SELECT status FROM spend_ledger").fetchall()
    conn.close()
    assert [row["status"] for row in rows] == ["settled"]


# ---------------------------------------------------------------- 2. one connection per request


def test_concurrent_writers_on_separate_connections_do_not_collide(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir, db="threads.sqlite")
    main_conn = connect(settings.db_path)
    Service(main_conn, settings).refresh("local")
    errors: list[BaseException] = []

    def inserts(tag: str):
        conn = connect(settings.db_path, init_schema=False)
        try:
            svc = Service(conn, settings)
            for n in range(40):
                with write_txn(conn):
                    conn.execute("INSERT INTO app_meta(key, value) VALUES (?, ?)", (f"{tag}-{n}", "x"))
                svc.list_cases()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            conn.close()

    def draft():
        conn = connect(settings.db_path, init_schema=False)
        try:
            Service(conn, settings).create_draft(CARTON_ID, CARTON_ALLOC)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            conn.close()

    threads = [threading.Thread(target=inserts, args=("a",)), threading.Thread(target=inserts, args=("b",)),
               threading.Thread(target=draft)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    count = main_conn.execute("SELECT COUNT(*) AS n FROM app_meta WHERE key LIKE 'a-%' OR key LIKE 'b-%'").fetchone()["n"]
    assert count == 80
    assert main_conn.execute("SELECT COUNT(*) AS n FROM drafts").fetchone()["n"] == 1


def test_the_refresh_lock_is_shared_between_service_instances(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir, db="shared-lock.sqlite")
    lock = threading.Lock()
    first = Service(connect(settings.db_path), settings, refresh_lock=lock)
    second = Service(connect(settings.db_path), settings, refresh_lock=lock)
    assert lock.acquire(blocking=False)
    try:
        with pytest.raises(ApiError) as exc:
            second.refresh("local")
        assert exc.value.code == "refresh_in_progress"
    finally:
        lock.release()
    assert first.refresh("local")["lastRefresh"]["result"] == "updated"


# ---------------------------------------------------------------- 3. send failures never stay in `sending`


def test_a_subject_with_a_line_break_is_rejected(tmp_path, data_dir):
    client, _ = _client(tmp_path, data_dir)
    draft = new_draft(client)
    r = client.patch(f"/api/drafts/{draft['id']}", json={"expectedRevision": draft["revision"], "subject": "Dock\nBcc: x@y.invalid"}, headers=AUTH)
    assert r.status_code == 422 and r.json()["code"] == "invalid_subject"
    r = client.patch(f"/api/drafts/{draft['id']}", json={"expectedRevision": draft["revision"], "subject": "Dock\rETA"}, headers=AUTH)
    assert r.status_code == 422 and r.json()["code"] == "invalid_subject"


def test_an_unexpected_send_error_is_recorded_as_delivery_unknown(tmp_path, data_dir, monkeypatch):
    client, settings = _client(tmp_path, data_dir, mode="live", db="send-boom.sqlite")

    class Boom:
        def send(self, **_kwargs):
            raise RuntimeError("surprise")

    monkeypatch.setattr(mail, "gmail", lambda: Boom())
    draft = new_draft(client)
    r = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert r.status_code == 200, r.text
    send = r.json()["send"]
    assert send["status"] == "delivery_unknown" and "RuntimeError" in send["failureReason"]
    assert client.get(f"/api/cases/{CARTON_ID}").json()["recordedSends"][0]["status"] == "delivery_unknown"


def test_an_unexpected_reconcile_error_keeps_delivery_unknown(tmp_path, data_dir, monkeypatch):
    from tests.test_flows import _unknown_send

    client, send_id = _unknown_send(tmp_path, data_dir, monkeypatch, "recon-boom.sqlite")

    class Boom:
        def find_sent(self, **_kwargs):
            raise KeyError("id")

    monkeypatch.setattr(mail, "gmail", lambda: Boom())
    r = client.post(f"/api/sends/{send_id}/reconcile", json={}, headers=AUTH)
    assert r.status_code == 502 and r.json()["code"] == "provider_error"
    conn = connect(make_settings(tmp_path, data_dir, mode="live", db="recon-boom.sqlite").db_path)
    assert conn.execute("SELECT status FROM sends WHERE id = ?", (send_id,)).fetchone()["status"] == "delivery_unknown"
    conn.close()


# ---------------------------------------------------------------- 4. portal errors become failed attempts


def _portal_service(tmp_path, data_dir, monkeypatch):
    monkeypatch.setenv("ACME_API_KEY", "team-token")
    monkeypatch.setenv("ACME_PORTAL_BASE_URL", "https://portal.example")
    settings = make_settings(tmp_path, data_dir, mode="live", db="portal-fix.sqlite")
    conn = connect(settings.db_path)
    return Service(conn, settings), conn


def test_a_portal_connection_error_is_a_failed_attempt(tmp_path, data_dir, monkeypatch):
    service, conn = _portal_service(tmp_path, data_dir, monkeypatch)

    def handler(request):
        raise httpx.ConnectError("down", request=request)

    result = service._refresh_portal(transport=httpx.MockTransport(handler))
    assert result["lastRefresh"]["result"] == "failed" and result["lastRefresh"]["errorCode"] == "portal_unavailable"
    row = conn.execute("SELECT result, error_code FROM refresh_attempts").fetchone()
    assert (row["result"], row["error_code"]) == ("failed", "portal_unavailable")


def test_a_portal_listing_that_is_not_json_is_an_invalid_manifest(tmp_path, data_dir, monkeypatch):
    service, _ = _portal_service(tmp_path, data_dir, monkeypatch)
    result = service._refresh_portal(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"<html>oops")))
    assert result["lastRefresh"]["result"] == "failed" and result["lastRefresh"]["errorCode"] == "invalid_manifest"


def test_a_portal_listing_with_the_wrong_shape_is_an_invalid_manifest(tmp_path, data_dir, monkeypatch):
    service, _ = _portal_service(tmp_path, data_dir, monkeypatch)
    result = service._refresh_portal(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"files": [{"nope": 1}]})))
    assert result["lastRefresh"]["errorCode"] == "invalid_manifest"


# ---------------------------------------------------------------- 5. invalid source data is a failed attempt


def test_a_plant_without_stock_rows_is_a_failed_refresh_not_a_500(tmp_path, data_dir):
    settings = replace(make_settings(tmp_path, data_dir, mode="live", db="noplant.sqlite"), plant="PLT-NONE")
    client = TestClient(create_app(settings))
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200
    assert r.json()["lastRefresh"]["result"] == "failed" and r.json()["lastRefresh"]["errorCode"] == "invalid_source"
    assert client.get("/api/cases").json()["cases"] == []


def _with_snapshot_time(data_dir, value):
    def add(header, body):
        header.append("snapshot_time")
        return [[*r, value] for r in body]

    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", add)


@pytest.mark.parametrize("value", ["06:00", "06:00:00"])
def test_snapshot_time_accepts_hhmm_and_hhmmss(data_dir, value):
    _with_snapshot_time(data_dir, value)
    assert compute(data_dir)["stockCutoff"] == "2026-12-11T06:00:00"


def test_a_bad_snapshot_time_fails_the_refresh(tmp_path, data_dir):
    _with_snapshot_time(data_dir, "bad")
    with pytest.raises(SourceError) as exc:
        load_inputs(data_dir)
    assert exc.value.code == "invalid_source"
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db="badtime.sqlite")))
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["lastRefresh"]["result"] == "failed"
    assert r.json()["lastRefresh"]["errorCode"] == "invalid_source"


def test_a_bad_receipt_time_is_invalid_source(data_dir):
    def add(header, body):
        header.append("receipt_time")
        return [[*r, "25:99"] for r in body]

    rewrite_csv(data_dir / "acme/erp/goods_receipts.csv", add)
    with pytest.raises(SourceError):
        load_inputs(data_dir)


def test_a_value_error_inside_the_transaction_records_a_failed_attempt(tmp_path, data_dir, monkeypatch):
    settings = make_settings(tmp_path, data_dir, mode="live", db="txn-fail.sqlite")
    service = Service(connect(settings.db_path), settings)

    def boom(*_a, **_k):
        raise ValueError("bad date")

    monkeypatch.setattr(radar, "compute", boom)
    result = service.refresh("local")
    assert result["lastRefresh"]["result"] == "failed" and result["lastRefresh"]["errorCode"] == "invalid_source"
    assert result["snapshotId"] is None  # the rolled-back snapshot is not active


# ---------------------------------------------------------------- 6. sender must match the recipient


def _good_extraction():
    return {"milestone": "dock_eta", "commitment": "confirmed",
            "allocations": [{"date": "2026-12-18", "time": None, "quantity": 6000}],
            "quote": "we can confirm 6,000 cartons for Friday 18 December."}


BODY = "For delivery to the Hamburg plant dock we can confirm 6,000 cartons for Friday 18 December."


def test_a_reply_from_another_sender_stays_pending():
    state, reason, *_ = Service._judge_extraction(
        _good_extraction(), BODY, {"id": "a", "quantity": 20000},
        sender="stranger@elsewhere.invalid", recipient="alex.example@suppliers.invalid")
    assert state == "needs_review" and "sender" in reason


def test_the_sender_match_ignores_case_and_display_names():
    state, *_ = Service._judge_extraction(
        _good_extraction(), BODY, {"id": "a", "quantity": 20000},
        sender="Alex Example <ALEX.Example@suppliers.invalid> ", recipient="alex.example@suppliers.invalid")
    assert state == "ready"


def test_a_manual_correction_must_name_the_recorded_sender(tmp_path, data_dir):
    client, _ = _client(tmp_path, data_dir, db="sender-fix.sqlite")
    sent = approved(client)
    proposal = client.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "pending"}, headers=AUTH).json()
    case = client.get(f"/api/cases/{CARTON_ID}").json()
    correction = {"allocationId": CARTON_ALLOC, "sendId": sent["send"]["id"], "sender": "someone.else@elsewhere.invalid",
                  "senderAttested": True, "sourceEvidenceId": proposal["evidenceIds"][0],
                  "sourceQuote": "We expect to deliver 6,000 cartons for Friday 18 December before 06:00",
                  "milestone": "dock_eta", "commitment": "confirmed", "associationReason": "planner confirms the slot"}
    r = client.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": proposal["id"],
        "allocations": [{"date": "2026-12-18", "time": "05:59", "quantity": 6000}], "evidenceIds": [],
        "manualCorrection": correction}, headers=AUTH)
    assert r.status_code == 422 and r.json()["code"] == "correction_mismatch"


# ---------------------------------------------------------------- 7. retired cases


def test_a_case_missing_from_the_newest_computation_is_retired(tmp_path, data_dir):
    client, _ = _client(tmp_path, data_dir, mode="live", db="retired.sqlite")
    assert {c["id"] for c in client.get("/api/cases").json()["cases"]} >= {CARTON_ID, ROTOR_ID}
    rotor = client.get(f"/api/cases/{ROTOR_ID}").json()
    assert rotor["retired"] is False and client.get(f"/api/cases/{CARTON_ID}").json()["retired"] is False
    rotor_alloc = rotor["allocations"][0]["id"]

    rewrite_csv(data_dir / "acme/master/bom.csv", lambda header, body: [r for r in body if r[1] != synth.ROTOR])
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    assert r.json()["lastRefresh"]["result"] == "updated"

    ids = {c["id"] for c in client.get("/api/cases").json()["cases"]}
    assert ROTOR_ID not in ids and CARTON_ID in ids
    detail = client.get(f"/api/cases/{ROTOR_ID}")
    assert detail.status_code == 200 and detail.json()["retired"] is True
    draft = client.post(f"/api/cases/{ROTOR_ID}/drafts", json={"allocationId": rotor_alloc}, headers=AUTH)
    assert draft.status_code == 409 and draft.json()["code"] == "case_retired"
    review = client.post(f"/api/cases/{ROTOR_ID}/reviews", json={
        "expectedRevision": detail.json()["revision"], "reason": "r", "targetType": "conflict", "decision": "select_status",
        "targetId": "x", "selectedClaimId": "y"}, headers=AUTH)
    assert review.status_code == 409 and review.json()["code"] == "case_retired"
    preview = client.post(f"/api/cases/{ROTOR_ID}/reviews/preview", json={
        "expectedRevision": detail.json()["revision"], "proposalId": "p", "allocations": split_rows()}, headers=AUTH)
    assert preview.status_code == 409 and preview.json()["code"] == "case_retired"


# ---------------------------------------------------------------- 8. receipts count once


RECEIPT_HEADER_ROW = ["GR-DUP", "2026-12-01", synth.PO_CARTON, "1", "SUP-S01", synth.CARTON, synth.PLANT, 20000, 5000, "DN-9", "Insp", ""]


def _add_receipts(data_dir, *quantities):
    def add(header, body):
        for q in quantities:
            row = list(RECEIPT_HEADER_ROW)
            row[8] = q
            body.append(row)
        return body

    rewrite_csv(data_dir / "acme/erp/goods_receipts.csv", add)


def test_a_receipt_repeated_on_several_rows_reduces_the_balance_once(data_dir):
    _add_receipts(data_dir, 5000, 5000)
    alloc = compute(data_dir)["cases"][CARTON_ID]["allocations"][0]
    assert alloc["quantity"] == 15000 and alloc["status"] == "credited"


def test_conflicting_quantities_for_one_receipt_withhold_the_line(data_dir):
    _add_receipts(data_dir, 5000, 4000)
    result = compute(data_dir)
    alloc = result["cases"][CARTON_ID]["allocations"][0]
    assert alloc["status"] == "excluded"
    assert alloc["reason"] == "receipt quantity conflict on this PO line: balance uncertain, withheld"
    assert any(d["kind"] == "receipt_quantity_conflict" for d in result["diagnostics"])


# ---------------------------------------------------------------- 9. allocation fields are validated


def test_preview_rejects_a_seconds_time_and_an_impossible_date(tmp_path, data_dir):
    client, _ = _client(tmp_path, data_dir, db="alloc-fix.sqlite")
    url = f"/api/cases/{CARTON_ID}/reviews/preview"
    for row in ({"date": "2026-12-18", "time": "05:59:00", "quantity": 6000},
                {"date": "2026-13-40", "time": None, "quantity": 6000},
                {"date": "20261218", "time": None, "quantity": 6000},
                {"date": "2026-12-18", "time": "24:00", "quantity": 6000}):
        r = client.post(url, json={"expectedRevision": 1, "proposalId": "p", "allocations": [row]}, headers=AUTH)
        assert r.status_code == 422 and r.json()["code"] == "invalid_request", row


def test_direct_service_calls_validate_allocation_fields():
    with pytest.raises(ApiError) as exc:
        Service._normalise_allocs([{"date": "2026-12-18", "time": "05:59:00", "quantity": 1}])
    assert exc.value.status == 422 and exc.value.code == "invalid_allocation"
    with pytest.raises(ApiError):
        Service._normalise_allocs([{"date": "2026-02-30", "time": None, "quantity": 1}])
    assert Service._normalise_allocs([{"date": "2026-12-18", "time": "05:30", "quantity": 1}])[0]["time"] == "05:30"


# ---------------------------------------------------------------- 10. next dock ETA follows the projection


def test_an_overdue_booking_has_no_next_dock_eta(data_dir):
    def late_update(header, body):
        col = header.index("updated_at")
        for row in body:
            if row[0] == "SHP-S-287":
                row[col] = "2026-12-14T10:00:00+01:00"
        return body

    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", late_update)
    assert compute(data_dir)["cases"][CARTON_ID]["nextDockEta"] is None


def test_a_reviewed_split_moves_the_next_dock_eta(data_dir):
    assert compute(data_dir)["cases"][CARTON_ID]["nextDockEta"] == "2026-12-12"
    decision = installment_decision(CARTON_ALLOC, [
        {"date": "2026-12-18", "time": "05:30", "quantity": 6000},
        {"date": "2026-12-21", "time": None, "quantity": 14000},
    ])
    assert compute(data_dir, [decision])["cases"][CARTON_ID]["nextDockEta"] == "2026-12-18T05:30:00"


# ---------------------------------------------------------------- 11. approval re-checks the case and the allocation


class _RecordingGmail:
    mailbox = "team@example.invalid"

    def __init__(self):
        self.sent: list[str] = []

    def send(self, *, to, subject, body):
        self.sent.append(to)
        return mail.SendResult(message_id="m-1", thread_id="t-1")


@pytest.fixture
def recording_gmail(monkeypatch):
    fake = _RecordingGmail()
    monkeypatch.setattr(mail, "gmail", lambda: fake)
    monkeypatch.setattr(mail, "configured_mailbox", lambda: fake.mailbox)
    return fake


def test_approval_on_a_retired_case_refuses_before_any_send(tmp_path, data_dir, recording_gmail):
    client, _ = _client(tmp_path, data_dir, mode="live", db="retired-send.sqlite")
    draft = new_draft(client)
    rewrite_csv(data_dir / "acme/master/bom.csv", lambda header, body: [r for r in body if r[1] != synth.CARTON])
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()["lastRefresh"]["result"] == "updated"
    r = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "case_retired"
    assert recording_gmail.sent == []
    case = client.get(f"/api/cases/{CARTON_ID}").json()
    assert case["recordedSends"] == [] and case["drafts"][0]["state"] == "draft"


def test_a_vanished_allocation_refuses_approval_and_new_drafts_with_409(tmp_path, data_dir, recording_gmail):
    client, _ = _client(tmp_path, data_dir, mode="live", db="vanished-send.sqlite")
    draft = new_draft(client)
    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", lambda header, body: [r for r in body if r[0] != "SHP-S-287"])
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()["lastRefresh"]["result"] == "updated"
    r = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "allocation_missing"
    assert recording_gmail.sent == []
    case = client.get(f"/api/cases/{CARTON_ID}").json()
    assert case["recordedSends"] == [] and case["drafts"][0]["state"] == "draft"
    again = client.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH)
    assert again.status_code == 409 and again.json()["code"] == "allocation_missing"


# ---------------------------------------------------------------- 12. row position does not revise a case (A7)


def test_an_unrelated_po_row_at_the_top_changes_no_case_and_keeps_a_pending_preview(tmp_path, data_dir, recording_gmail):
    client, _ = _client(tmp_path, data_dir, mode="live", db="row-shift.sqlite")
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    assert sent["status"] == "sent"
    body = "Hello. For delivery to the Hamburg plant dock we can confirm 6,000 cartons for Friday 18 December before 06:00."
    proposal = client.post(f"/api/cases/{CARTON_ID}/replies", json={
        "sendId": sent["id"], "sender": sent["recipient"], "receivedAt": "2026-12-12T11:30:00", "body": body,
        "pastedMessageReference": None}, headers=AUTH).json()
    allocations = [{"date": "2026-12-18", "time": "05:59", "quantity": 6000}, {"date": "2026-12-21", "time": None, "quantity": 14000}]
    case = client.get(f"/api/cases/{CARTON_ID}").json()
    preview = client.post(f"/api/cases/{CARTON_ID}/reviews/preview", json={
        "expectedRevision": case["revision"], "proposalId": proposal["id"], "allocations": allocations, "evidenceIds": [],
        "manualCorrection": {"allocationId": CARTON_ALLOC, "sendId": sent["id"], "sender": sent["recipient"], "senderAttested": True,
                             "sourceEvidenceId": None, "sourceQuote": "we can confirm 6,000 cartons for Friday 18 December before 06:00",
                             "milestone": "dock_eta", "commitment": "confirmed", "associationReason": "planner confirms the slot"}},
        headers=AUTH)
    assert preview.status_code == 200, preview.text
    insert_unrelated_po_row_at_top(data_dir)
    refreshed = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert refreshed["lastRefresh"]["result"] == "updated" and refreshed["changedCaseIds"] == []
    accepted = client.post(f"/api/cases/{CARTON_ID}/reviews", json={
        "expectedRevision": case["revision"], "reason": "split confirmed", "targetType": "proposal", "decision": "accept",
        "targetId": proposal["id"], "previewId": preview.json()["previewId"], "allocations": allocations}, headers=AUTH)
    assert accepted.status_code == 200, accepted.text


def test_a_later_update_to_one_shipment_revises_only_cases_whose_forecast_changed(tmp_path, data_dir):
    """The plant clock (asOf) moves for every case; a case whose forecast is unchanged keeps its revision."""
    client, _ = _client(tmp_path, data_dir, mode="live", db="asof-clock.sqlite")
    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", lambda h, b: [
        [*r[:h.index("updated_at")], "2026-12-12T09:00:00+01:00", *r[h.index("updated_at") + 1:]] if r[0] == "SHP-S-234" else r
        for r in b])
    r = client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).json()
    assert r["lastRefresh"]["result"] == "updated"
    assert r["changedCaseIds"] == []
    assert client.get(f"/api/cases/{CARTON_ID}").json()["revision"] == 1
