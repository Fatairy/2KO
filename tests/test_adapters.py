"""Chaser spend guard and portal verification. All offline, using mock transports."""

from __future__ import annotations

import hashlib
import inspect
import json
from types import SimpleNamespace

import httpx
import pytest

from backend import chaser, mail, portal
from backend.core import costlog
from backend.core.extraction import extract as X
from backend.db import connect
from backend.service import Service, Settings
from tests.conftest import CARTON_ID
from tests.test_api import AUTH, new_draft


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "ledger.sqlite")


def settings(key: str | None = "sk-test", mode: str = "live") -> Settings:
    return Settings(mode=mode, db_path="x", data_dir=None, plan_file="", plant="P", plan_start="2026-12-14",
                    plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4], operator_name="", operator_token="",
                    origins=[], openai_api_key=key, openai_model="gpt-6-luna")


PACKET = {"contactFirstName": "Alex", "poNumber": "9000000001", "poLine": "1", "quantity": 20000,
          "materialName": "Shipping carton", "plant": "Hamburg", "shipmentReference": "PO S7K", "dockEta": "2026-12-12",
          "fridayDate": "2026-12-18"}


# ---------------------------------------------------------------- chaser


def test_template_draft_carries_the_facts_and_no_invented_numbers():
    text = chaser.template_draft(PACKET)
    assert "20,000 units of Shipping carton on PO 9000000001, line 1" in text
    assert "shipment PO S7K" in text and "Hamburg plant dock" in text and "Friday's production on 18 December" in text


def test_no_key_means_no_paid_call_and_the_template_is_used(conn, monkeypatch):
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    assert chaser.generate_model_draft(conn, settings(key=None), PACKET) is None
    assert conn.execute("SELECT COUNT(*) FROM spend_ledger").fetchone()[0] == 0


def test_replay_and_unpermitted_real_fields_never_reach_the_network(conn, monkeypatch):
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "1")
    monkeypatch.delenv("OPENAI_REAL_FIELDS_PERMITTED", raising=False)
    assert chaser.generate_model_draft(conn, settings(), PACKET) is None  # live but not permitted
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    assert chaser.generate_model_draft(conn, settings(mode="replay"), PACKET) is None  # replay never calls
    assert conn.execute("SELECT COUNT(*) FROM spend_ledger").fetchone()[0] == 0


def test_unverified_pricing_refuses_the_paid_path(conn, monkeypatch):
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    monkeypatch.delenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", raising=False)
    monkeypatch.delenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", raising=False)
    assert chaser.generate_model_draft(conn, settings(), PACKET) is None
    assert conn.execute("SELECT COUNT(*) FROM spend_ledger").fetchone()[0] == 0


def test_the_ceiling_refuses_a_call_that_could_cross_ten_dollars(conn):
    expensive = (1000.0, 1000.0)  # upper bound per call is about 9.2 USD
    chaser.reserve(conn, "supplier_draft", "m", expensive)
    with pytest.raises(chaser.BudgetRefused):
        chaser.reserve(conn, "supplier_draft", "m", expensive)


def test_the_attempt_limit_is_24(conn):
    cheap = (0.000001, 0.000001)
    for _ in range(chaser.MAX_ATTEMPTS):
        chaser.reserve(conn, "supplier_draft", "m", cheap)
    with pytest.raises(chaser.BudgetRefused):
        chaser.reserve(conn, "supplier_draft", "m", cheap)


def test_a_model_draft_settles_its_reservation(conn, monkeypatch):
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "2")
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={
            "output_text": json.dumps({"body": "Model draft body."}),
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        })

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "max_retries"}))
    body = chaser.generate_model_draft(conn, settings(), PACKET)
    assert body == "Model draft body."
    assert captured["store"] is False and captured["text"]["format"]["strict"] is True
    row = conn.execute("SELECT status, actual_usd, input_tokens FROM spend_ledger").fetchone()
    assert row["status"] == "settled" and row["input_tokens"] == 1000
    assert round(row["actual_usd"], 6) == round((1000 * 1 + 100 * 2) / 1e6, 6)


def test_a_timeout_keeps_the_reservation_and_falls_back(conn, monkeypatch):
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "2")

    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "max_retries"}))
    assert chaser.generate_model_draft(conn, settings(), PACKET) is None
    status = conn.execute("SELECT status, reserved_usd FROM spend_ledger").fetchone()
    assert status["status"] == "reserved" and status["reserved_usd"] > 0  # still counted against the ceiling


# Gmail adapter tests live in tests/test_mail_mcp.py (the adapter talks to the Gmail MCP server).


# ---------------------------------------------------------------- portal


def test_portal_checks_checksums_and_refuses_redirects(tmp_path):
    content = b"stock snapshot\n"
    good = hashlib.sha256(content).hexdigest()

    def handler(request):
        if request.url.path == "/api/v1/files":
            return httpx.Response(200, json={"files": [{"path": "acme/erp/x.csv", "sha256": good, "size": len(content)}]})
        if request.url.path.startswith("/api/v1/files/"):
            return httpx.Response(200, content=b"tampered")
        return httpx.Response(404)

    client = portal.PortalClient("https://portal.example", "team-token", transport=httpx.MockTransport(handler))
    (listing,) = client.list_files()
    assert listing["path"] == "acme/erp/x.csv"
    with pytest.raises(portal.PortalError) as exc:
        client.download(listing["path"], tmp_path / "x.csv", good)
    assert exc.value.code == "checksum_mismatch"

    def redirect(request):
        return httpx.Response(302, headers={"Location": "https://elsewhere.example/evil"})

    client2 = portal.PortalClient("https://portal.example", "team-token", transport=httpx.MockTransport(redirect))
    with pytest.raises(portal.PortalError) as exc2:
        client2.download("acme/erp/x.csv", tmp_path / "y.csv", good)
    assert exc2.value.code == "redirect_refused"


def test_portal_listing_rejects_unsafe_paths(tmp_path):
    def handler(request):
        return httpx.Response(200, json=[{"path": "../../etc/passwd", "sha256": "0" * 64, "size": 1}])

    client = portal.PortalClient("https://portal.example", "team-token", transport=httpx.MockTransport(handler))
    with pytest.raises(portal.PortalError) as exc:
        client.list_files()
    assert exc.value.code == "invalid_manifest"


def test_portal_rejects_the_team_token_without_leaking_it(tmp_path):
    def handler(request):
        return httpx.Response(401)

    client = portal.PortalClient("https://portal.example", "secret-team-token", transport=httpx.MockTransport(handler))
    with pytest.raises(portal.PortalError) as exc:
        client.list_files()
    assert exc.value.code == "unauthorized"
    assert "secret-team-token" not in str(exc.value)


# ---------------------------------------------------------------- reply extraction names the PO line and shipment (A8)


REAL_CLIENT = httpx.Client  # captured before any test patches httpx.Client


def _reply_model(monkeypatch, output: dict) -> None:
    """A fake Responses endpoint for the Reply Reader: it returns the given structured output."""
    monkeypatch.setenv("OPENAI_REAL_FIELDS_PERMITTED", "yes")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK_USD", "1")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK_USD", "2")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"output_text": json.dumps(output), "usage": {"input_tokens": 100, "output_tokens": 50}})

    monkeypatch.setattr(httpx, "Client", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "max_retries"}))


def _extraction(**overrides) -> dict:
    base = {"poLineId": None, "shipmentId": None, "milestone": "dock_eta", "commitment": "confirmed",
            "allocations": [{"date": "2026-12-18", "time": "05:59", "quantity": 6000}],
            "quote": "we can confirm 6,000 cartons for Friday 18 December before 06:00"}
    return {**base, **overrides}


REPLY_BODY = "Hello. For delivery to the Hamburg plant dock we can confirm 6,000 cartons for Friday 18 December before 06:00."


def test_the_reply_schema_asks_for_the_po_line_and_shipment_both_nullable():
    props = chaser.REPLY_SCHEMA["properties"]
    assert props["poLineId"]["type"] == ["string", "null"] and props["shipmentId"]["type"] == ["string", "null"]
    assert {"poLineId", "shipmentId"} <= set(chaser.REPLY_SCHEMA["required"])


def test_a_reply_naming_another_shipment_or_line_needs_review():
    alloc = {"id": "9000000001/1@SHP-S-287", "poLineId": "9000000001/1", "shipmentId": "SHP-S-287", "quantity": 20000}
    for named in (_extraction(shipmentId="SHP-S-999"), _extraction(poLineId="9000000003/1")):
        state, reason, *_ = Service._judge_extraction(named, REPLY_BODY, alloc, sender=None, recipient=None)
        assert state == "needs_review" and "reply names a different PO line or shipment" in reason
    state, *_ = Service._judge_extraction(_extraction(poLineId="9000000001/1", shipmentId="SHP-S-287"), REPLY_BODY, alloc,
                                          sender=None, recipient=None)
    assert state == "ready"
    state, *_ = Service._judge_extraction(_extraction(), REPLY_BODY, alloc, sender=None, recipient=None)
    assert state == "ready"  # the model names neither: nothing to contradict


def test_a_paste_whose_model_names_another_shipment_stays_pending(tmp_path, data_dir, monkeypatch):
    from tests.test_fixes import _client

    class Gmail:
        mailbox = "team@example.invalid"

        def send(self, **_kwargs):
            return mail.SendResult(message_id="m-1", thread_id="t-1")

    monkeypatch.setattr(mail, "gmail", lambda: Gmail())
    monkeypatch.setattr(mail, "configured_mailbox", lambda: Gmail.mailbox)
    client, _ = _client(tmp_path, data_dir, mode="live", db="names-other.sqlite", openai_api_key="sk-test")
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    assert sent["status"] == "sent"

    def paste(body: str, output: dict) -> dict:
        _reply_model(monkeypatch, output)
        return client.post(f"/api/cases/{CARTON_ID}/replies", json={
            "sendId": sent["id"], "sender": sent["recipient"], "receivedAt": "2026-12-12T11:30:00", "body": body,
            "pastedMessageReference": None}, headers=AUTH).json()

    wrong = paste(REPLY_BODY, _extraction(shipmentId="SHP-S-999"))
    assert wrong["state"] == "needs_review" and "different PO line or shipment" in wrong["reason"]
    right = paste(REPLY_BODY + " Shipment SHP-S-287.", _extraction(shipmentId="SHP-S-287", poLineId="9000000001/1"))
    assert right["state"] == "ready"


# ---------------------------------------------------------------- the extraction tool stays in the repo and asks first (A14)


def test_the_extraction_default_output_is_inside_the_repo_and_git_ignored():
    out = X.default_out()
    assert out == X.REPO / ".local/derived/claims_extraction.json"
    for entry in ("__main__.py", "check.py", "cli.py"):
        source = (X.REPO / "backend/core/extraction" / entry).read_text(encoding="utf-8")
        assert "parents[1]" not in source, entry


def test_the_api_key_comes_from_the_repo_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(X, "REPO", tmp_path)
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-from-repo-env\n", encoding="utf-8")
    assert X.api_key() == "sk-from-repo-env"


def test_the_extractor_has_no_hard_coded_home_paths():
    assert "/Users/" not in inspect.getsource(X)


def test_a_paid_extraction_call_is_refused_without_the_organizer_permission(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_REAL_FIELDS_PERMITTED", raising=False)
    monkeypatch.setattr(X, "CACHE", tmp_path / "cache")
    doc = tmp_path / "order.pdf"
    doc.write_bytes(b"%PDF-1.4 not a real document; nothing here is read")
    monkeypatch.setattr(costlog, "tracked", lambda *a, **k: pytest.fail("a paid call was attempted"))
    with pytest.raises(SystemExit) as refused:
        X.read_document("oc", str(doc), "order.pdf")
    assert "OPENAI_REAL_FIELDS_PERMITTED=yes" in str(refused.value)


def test_the_cost_log_hard_stop_is_on_by_default_and_can_be_overridden(tmp_path, monkeypatch):
    log = tmp_path / "costs.jsonl"
    log.write_text(json.dumps({"usd": costlog.BUDGET + 1}) + "\n", encoding="utf-8")
    monkeypatch.setattr(costlog, "LOG", log)
    monkeypatch.delenv("TWOKO_HARD_STOP", raising=False)
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(usage={"input_tokens": 1, "output_tokens": 1}, model="test-model")

    with pytest.raises(RuntimeError, match="budget"):
        costlog.tracked(create, model="test-model")
    assert calls == []
    monkeypatch.setenv("TWOKO_HARD_STOP", "0")
    costlog.tracked(create, model="test-model")
    assert len(calls) == 1


# ---------------------------------------------------------------- reply names are matched normalised (round 2, item 3)

NAMED_ALLOC = {"id": "9000000001/1@SHP-S-287", "poLineId": "9000000001/1", "shipmentId": "SHP-S-287", "quantity": 20000}


@pytest.mark.parametrize("named_line", ["9000000001", " 9000000001 / 1 ", "9000000001/01"])
def test_a_bare_or_spaced_po_number_names_the_same_po_line(named_line):
    state, reason, *_ = Service._judge_extraction(_extraction(poLineId=named_line), REPLY_BODY, NAMED_ALLOC,
                                                  shipment_names=["PO S7K"])
    assert state == "ready", reason


@pytest.mark.parametrize("named_shipment", ["SHP-S-287", " sHp-s-287 ", "PO S7K", "  po   s7k "])
def test_a_shipment_is_named_by_its_id_or_booking_reference_in_any_case(named_shipment):
    state, reason, *_ = Service._judge_extraction(_extraction(shipmentId=named_shipment), REPLY_BODY, NAMED_ALLOC,
                                                  shipment_names=["PO S7K"])
    assert state == "ready", reason


@pytest.mark.parametrize("named", [{"poLineId": "9000000003"}, {"poLineId": "9000000001/2"}, {"shipmentId": "PO S1896"}])
def test_a_genuinely_different_po_or_shipment_still_needs_review(named):
    state, reason, *_ = Service._judge_extraction(_extraction(**named), REPLY_BODY, NAMED_ALLOC, shipment_names=["PO S7K"])
    assert state == "needs_review" and "reply names a different PO line or shipment" in reason


def test_a_paste_naming_the_shipment_by_its_booking_reference_is_ready(tmp_path, data_dir, monkeypatch):
    from tests.test_fixes import _client

    class Gmail:
        mailbox = "team@example.invalid"

        def send(self, **_kwargs):
            return mail.SendResult(message_id="m-2", thread_id="t-2")

    monkeypatch.setattr(mail, "gmail", lambda: Gmail())
    monkeypatch.setattr(mail, "configured_mailbox", lambda: Gmail.mailbox)
    client, _ = _client(tmp_path, data_dir, mode="live", db="booking-ref.sqlite", openai_api_key="sk-test")
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    _reply_model(monkeypatch, _extraction(poLineId="9000000001", shipmentId="  po s7k "))
    reply = client.post(f"/api/cases/{CARTON_ID}/replies", json={
        "sendId": sent["id"], "sender": sent["recipient"], "receivedAt": "2026-12-12T11:30:00", "body": REPLY_BODY,
        "pastedMessageReference": None}, headers=AUTH).json()
    assert reply["state"] == "ready", reply["reason"]
