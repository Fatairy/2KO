"""Chaser spend guard, Gmail adapter refusals and portal verification. All offline, using mock transports."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from backend import chaser, mail, portal
from backend.db import connect
from backend.service import Settings


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "ledger.sqlite")


def settings(key: str | None = "sk-test", mode: str = "live") -> Settings:
    return Settings(mode=mode, db_path="x", data_dir=None, plan_file="", plant="P", plan_start="2026-12-14",
                    plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4], operator_name="", operator_token="",
                    origins=[], openai_api_key=key, openai_model="gpt-6-luna")


PACKET = {"contactFirstName": "Alex", "poNumber": "9000000001", "poLine": "1", "quantity": 20000,
          "shipmentReference": "PO S7K", "dockEta": "2026-12-12", "fridayDate": "2026-12-18"}


# ---------------------------------------------------------------- chaser


def test_template_draft_carries_the_facts_and_no_invented_numbers():
    text = chaser.template_draft(PACKET)
    assert "20,000 cartons on PO 9000000001, line 1" in text
    assert "shipment PO S7K" in text and "Friday's production on 18 December" in text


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


# ---------------------------------------------------------------- Gmail


def _grant(tmp_path: Path, account: str = "acct-1") -> str:
    path = tmp_path / "grant.json"
    path.write_text(json.dumps({"account_id": account, "access_token": "tok"}), encoding="utf-8")
    return str(path)


def test_gmail_without_configuration_refuses_before_any_request(tmp_path, monkeypatch):
    monkeypatch.delenv("GMAIL_TOKEN_FILE", raising=False)
    monkeypatch.delenv("GMAIL_ACCOUNT_ID", raising=False)
    with pytest.raises(mail.MailNotConfigured):
        mail.GmailAdapter.from_env().send(to="a@b.invalid", subject="s", body="b")


def test_gmail_refuses_a_grant_for_another_account(tmp_path):
    adapter = mail.GmailAdapter(token_file=_grant(tmp_path, "other"), account_id="registered")
    with pytest.raises(mail.MailNotConfigured):
        adapter.send(to="a@b.invalid", subject="s", body="b")


def test_gmail_success_returns_provider_ids(tmp_path):
    def handler(request):
        payload = json.loads(request.content)
        raw = base64.urlsafe_b64decode(payload["raw"]).decode()
        assert "Subject: [Chase C-001]" in raw
        return httpx.Response(200, json={"id": "m-1", "threadId": "t-1"})

    adapter = mail.GmailAdapter(token_file=_grant(tmp_path), account_id="acct-1", transport=httpx.MockTransport(handler))
    result = adapter.send(to="a@b.invalid", subject="[Chase C-001] Dock", body="hello")
    assert (result.message_id, result.thread_id) == ("m-1", "t-1")


def test_gmail_connection_loss_after_dispatch_is_unknown_not_retried(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ReadTimeout("no answer", request=request)

    adapter = mail.GmailAdapter(token_file=_grant(tmp_path), account_id="acct-1", transport=httpx.MockTransport(handler))
    with pytest.raises(mail.DispatchUnknown):
        adapter.send(to="a@b.invalid", subject="s", body="b")
    assert calls["n"] == 1  # one provider attempt per approved draft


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
