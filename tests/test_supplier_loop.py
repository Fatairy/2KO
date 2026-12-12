"""Supplier loop (plan section 13) on synthetic ERP rows, with Gmail and OpenAI stubbed. No network."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend import gmail_grant as gg
from backend import supplier_loop as sl
from backend.db import connect
from backend.mail import InboundMessage, SendResult
from backend.main import create_app
from tests.conftest import ORIGIN, TOKEN
from tests.test_api import make_settings

AUTH = {"Authorization": f"Bearer {TOKEN}", "Origin": ORIGIN}
PO = "4500318980/1"
CASE = f"po_date:{PO}"
SHP = "SHP-T-001"
SCHEMA = json.loads((sl.ROOT / "contracts/core/schema.json").read_text())
REPLY = ("Dear Felix,\n\nThank you for your message. We can confirm delivery of the full 19,000 pcs on "
         "2027-01-29. Unfortunately the 25 January date is not possible because of the reflow line maintenance.\n\n"
         "Best regards,\nSeo-yeon Kim\n\nOn Sat, 12 Dec 2026 at 11:00, Acme wrote:\n> please confirm 2027-01-25\n")


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    root = tmp_path / "acme-data"
    write_csv(root / sl.PO_FILE, ["po_number", "po_line", "supplier_id", "material_id", "plant", "quantity", "unit_price", "currency",
                                  "order_date", "requested_date", "promised_date", "actual_delivery_date", "status", "buyer", "incoterm", "note"],
              [{"po_number": "4500318980", "po_line": "1", "supplier_id": "SUP-T1", "material_id": "CMP-T-001", "plant": "PLT-HAM",
                "quantity": "19000", "unit_price": "1", "currency": "USD", "order_date": "2026-11-20", "requested_date": "2027-01-25",
                "promised_date": "2027-01-25", "actual_delivery_date": "", "status": "open", "buyer": "Felix Brunner",
                "incoterm": "FOB", "note": ""}])
    write_csv(root / sl.GR_FILE, ["gr_number", "gr_date", "po_number", "po_line", "supplier_id", "material_id", "plant", "qty_ordered",
                                  "qty_received", "delivery_note", "inspector", "remark"],
              [{"gr_number": "G1", "gr_date": "2026-12-01", "po_number": "4500318980", "po_line": "1", "supplier_id": "SUP-T1",
                "material_id": "CMP-T-001", "plant": "PLT-HAM", "qty_ordered": "19000", "qty_received": "1000",
                "delivery_note": "", "inspector": "", "remark": ""}])
    write_csv(root / sl.SHP_FILE, ["shipment_id", "carrier_id", "mode", "reference", "supplier_id", "po_numbers", "material_ids", "route_id",
                                   "origin", "destination", "via", "dest_site", "etd", "eta", "status", "last_lat", "last_lon", "updated_at", "note"],
              [{"shipment_id": SHP, "carrier_id": "C", "mode": "sea", "reference": "R", "supplier_id": "SUP-T1", "po_numbers": "4500318980",
                "material_ids": "CMP-T-001", "route_id": "RT", "origin": "KRPUS", "destination": "DEHAM", "via": "SGSIN",
                "dest_site": "PLT-HAM", "etd": "2026-11-18", "eta": "2026-12-26", "status": "delayed", "last_lat": "", "last_lon": "",
                "updated_at": "2026-12-12T07:00:00", "note": "ETA revised by carrier"}])
    write_csv(root / "suppliers/SUP-T1_Test/profile.csv", ["supplier_id", "name", "contact_name", "contact_email", "preferred_language"],
              [{"supplier_id": "SUP-T1", "name": "Test Electronics", "contact_name": "Seo-yeon Kim",
                "contact_email": "supplier@example.test", "preferred_language": "ko"}])
    return root


def stub_model(reply_facts: list[dict] | None = None):
    calls = []

    def model(conn, purpose, instructions, payload, schema):
        calls.append(purpose)
        if purpose == "loop_options":
            c = {"kind": "po_date" if "poLine" in payload["facts"] else "shipment_eta", "facts": payload["facts"],
                 "supplier": payload["supplier"], "evidence": [{"id": e["id"]} for e in payload["evidence"]]}
            return sl.ModelResult(sl.template_options(c), 0.0004, "model")
        facts = reply_facts if reply_facts is not None else [
            {"field": "confirmed_date", "value": "2027-01-29", "quote": "We can confirm delivery of the full 19,000 pcs on 2027-01-29.", "commitment": "firm"},
            {"field": "quantity", "value": "19000", "quote": "the full 19,000 pcs", "commitment": "firm"}]
        return sl.ModelResult({"summary": "Supplier confirms 29 Jan for all pcs.", "facts": facts}, 0.0003, "model")

    model.calls = calls
    return model


class StubGmail:
    def __init__(self, reply_body: str = REPLY):
        self.sent, self.reply_body = [], reply_body

    silent = False

    def send(self, *, to, subject, body, thread_id=None, in_reply_to=None):
        self.sent.append((to, subject, body))
        self.threading = (thread_id, in_reply_to)
        return SendResult(message_id=f"m-out-{len(self.sent)}", thread_id="t-1")

    def thread_messages(self, thread_id):
        return [InboundMessage("m-out-1", "t-1", "team@example.test", "supplier@example.test", "PO", sl.now_iso(), "x",
                               rfc_message_id="<abc@mail.gmail.com>")]

    def replies(self, thread_id, sent_message_id):
        assert thread_id == "t-1"
        if self.silent:
            return []
        return [InboundMessage("m-in-1", "t-1", "Seo-yeon Kim <supplier@example.test>", "team@example.test",
                               "Re: PO", sl.now_iso(), self.reply_body)]


def make_loop(tmp_path, data, model=None, gmail=None, live=True) -> sl.Loop:
    conn = connect(tmp_path / "loop.sqlite")
    sl.init(conn)
    g = gmail or StubGmail()
    return sl.Loop(conn, data, actor="Karim Lotfy", live=live, model=model or stub_model(), gmail=lambda: g)


def run_to_reply(loop: sl.Loop) -> dict:
    case = loop.generate_options(CASE)
    opts = case["options"]
    assert 2 <= len(opts["options"]) <= 4 and sum(o["recommended"] for o in opts["options"]) == 1
    case = loop.choose(CASE, opts["id"], "ask")
    draft = case["drafts"][0]
    assert draft["recipient"] == "supplier@example.test" and draft["state"] == "draft"
    loop.approve_send(draft["id"], draft["revision"])
    return loop.sync_replies(CASE)


def test_cases_cover_the_open_oc_line_and_the_delayed_shipment(tmp_path, data):
    ids = [c["id"] for c in make_loop(tmp_path, data).list_cases()]
    assert ids == [CASE, f"shipment_eta:{SHP}"]


def test_full_loop_send_reply_claims_update_accept(tmp_path, data):
    gmail = StubGmail()
    loop = make_loop(tmp_path, data, gmail=gmail)
    case = run_to_reply(loop)
    assert len(gmail.sent) == 1 and gmail.sent[0][0] == "supplier@example.test"
    assert case["sends"][0]["status"] == "sent" and case["sends"][0]["thread_id"] == "t-1"
    reply = case["replies"][0]
    spans = [e for e in reply["evidence"] if e["locator"]["kind"] == "message_span"]
    assert spans and all(REPLY[e["locator"]["charStart"]:e["locator"]["charEnd"]] == e["excerpt"] for e in spans)
    assert all(c["verification"] == "verified" for c in reply["claims"])
    up = [u for u in case["updates"] if u["state"] == "proposed"][0]
    assert up["fn"] == "update_po_line"
    assert up["before"] == {"confirmed_date": "2027-01-25", "quantity": 19000}
    assert up["after"] == {"confirmed_date": "2027-01-29", "quantity": 19000}
    assert any("later than the requested" in w for w in up["warnings"])
    # Nothing changes before a person accepts.
    assert case["state"]["confirmed_date"]["source"] == "erp"
    case = loop.decide(up["id"], "accept", "supplier confirmed by email")
    st = case["state"]["confirmed_date"]
    assert st["value"] == "2027-01-29" and st["source"] == "update" and st["erpValue"] == "2027-01-25"
    assert st["evidenceIds"] and all(e.startswith("ev:") and ":m" in e for e in st["evidenceIds"])
    assert case["conflict"]["status"] == "decided"
    assert [e["type"] for e in case["events"]] == ["options_generated", "option_chosen", "draft_approved", "send_sent",
                                                   "reply_read", "update_proposed", "replies_checked", "update_accepted"]


def test_bundle_matches_the_core_contract(tmp_path, data):
    loop = make_loop(tmp_path, data)
    case = run_to_reply(loop)
    loop.decide(case["updates"][0]["id"], "accept", "ok")
    b = loop.bundle(CASE)
    errors = list(Draft202012Validator(SCHEMA).iter_errors(b))
    assert not errors, errors[0].message
    ids = {x["id"] for k in ("evidence", "claims", "conflicts") for x in b[k]}
    refs = [r for c in b["claims"] for r in c["evidenceIds"]] + [r for c in b["conflicts"] for r in c["claimIds"] + c["evidenceIds"]]
    refs += [r for d in b["decisions"] for r in [d["selectedClaimId"], *d["evidenceIds"]] if r]
    assert not [r for r in refs if r not in ids]


def test_an_approved_draft_is_sent_once(tmp_path, data):
    gmail = StubGmail()
    loop = make_loop(tmp_path, data, gmail=gmail)
    case = loop.generate_options(CASE)
    case = loop.choose(CASE, case["options"]["id"], "ask")
    d = case["drafts"][0]
    loop.approve_send(d["id"], d["revision"])
    with pytest.raises(sl.LoopError) as e:
        loop.approve_send(d["id"], d["revision"])
    assert e.value.code == "already_sent" and len(gmail.sent) == 1


def test_edited_draft_needs_the_new_revision(tmp_path, data):
    gmail = StubGmail()
    loop = make_loop(tmp_path, data, gmail=gmail)
    case = loop.generate_options(CASE)
    d = loop.choose(CASE, case["options"]["id"], "ask")["drafts"][0]
    loop.edit_draft(d["id"], d["revision"], None, "Edited body")
    with pytest.raises(sl.LoopError) as e:
        loop.approve_send(d["id"], d["revision"])
    assert e.value.code == "stale_revision" and not gmail.sent
    loop.approve_send(d["id"], d["revision"] + 1)
    assert gmail.sent[0][2] == "Edited body"


def test_a_paraphrased_quote_proposes_nothing(tmp_path, data):
    model = stub_model([{"field": "confirmed_date", "value": "2027-01-29", "quote": "we will deliver on the 29th", "commitment": "firm"}])
    case = run_to_reply(make_loop(tmp_path, data, model=model))
    assert case["replies"][0]["claims"][0]["verification"] == "unverified"
    assert case["updates"] == []


def test_quotes_from_our_own_quoted_mail_are_not_evidence(tmp_path, data):
    model = stub_model([{"field": "confirmed_date", "value": "2027-01-25", "quote": "please confirm 2027-01-25", "commitment": "firm"}])
    case = run_to_reply(make_loop(tmp_path, data, model=model))
    assert case["replies"][0]["claims"][0]["verification"] == "unverified" and case["updates"] == []


def test_choosing_accept_proposes_the_oc_date_without_an_email(tmp_path, data):
    gmail = StubGmail()
    loop = make_loop(tmp_path, data, gmail=gmail)
    case = loop.generate_options(CASE)
    case = loop.choose(CASE, case["options"]["id"], "accept")
    assert case["drafts"] == [] and not gmail.sent
    up = case["updates"][0]
    assert up["after"]["confirmed_date"] == "2027-02-01" and up["source"] == "option:accept"
    with pytest.raises(sl.LoopError):
        loop.choose(CASE, case["options"]["id"], "ask")  # one choice per options set


def test_update_po_line_checks_the_po_balance(tmp_path, data):
    loop = make_loop(tmp_path, data)
    ev = ["ev:x"]
    for kw, code in [({"quantity": 20000}, "invalid_update"), ({"quantity": 500}, "invalid_update"),
                     ({"confirmed_date": "2026-11-01"}, "invalid_update"), ({"confirmed_date": "29 Jan"}, "invalid_update"),
                     ({"confirmed_date": "2027-01-25"}, "no_change")]:
        with pytest.raises(sl.LoopError) as e:
            sl.update_po_line(loop.conn, loop.erp, PO, evidence_ids=ev, **kw)
        assert e.value.code == code, kw
    with pytest.raises(sl.LoopError):
        sl.update_po_line(loop.conn, loop.erp, PO, evidence_ids=[], confirmed_date="2027-01-29")
    p = sl.update_po_line(loop.conn, loop.erp, PO, evidence_ids=ev, quantity=12000)
    assert p["after"]["quantity"] == 12000 and "7,000 pcs" in p["warnings"][0]


def test_shipment_reply_updates_eta_and_status(tmp_path, data):
    body = "Hello, the vessel now arrives Hamburg on 2026-12-28. Status: in transit, all 3 pallets on board."
    model = stub_model([{"field": "eta", "value": "2026-12-28", "quote": "the vessel now arrives Hamburg on 2026-12-28", "commitment": "estimate"},
                        {"field": "shipment_status", "value": "in_transit", "quote": "Status: in transit", "commitment": "firm"}])
    loop = make_loop(tmp_path, data, model=model)
    case = loop.paste_reply(f"shipment_eta:{SHP}", sender="supplier@example.test", body=body)
    up = case["updates"][0]
    assert up["fn"] == "update_shipment" and up["after"] == {"eta": "2026-12-28", "status": "in_transit"}
    case = loop.decide(up["id"], "accept", "ok")
    assert case["state"]["eta"]["value"] == "2026-12-28" and case["state"]["status"]["value"] == "in_transit"
    assert case["claims"][-1]["evidenceIds"][0] in {e["id"] for e in case["evidence"]}


def test_accept_refuses_a_stale_proposal(tmp_path, data):
    loop = make_loop(tmp_path, data)
    case = run_to_reply(loop)
    first = case["updates"][0]
    # Someone accepts another change to the same line first.
    loop.conn.execute("INSERT INTO loop_state VALUES ('po_line', ?, 'confirmed_date', '2027-01-27', 'upd_other', '[]', 'now')", (PO,))
    with pytest.raises(sl.LoopError) as e:
        loop.decide(first["id"], "accept", "ok")
    assert e.value.code == "state_changed"
    assert loop.decide(first["id"], "reject", "stale")["updates"][0]["state"] == "rejected"


def test_routes_need_the_operator_token_and_run_the_loop(tmp_path, data):
    app = create_app(make_settings(tmp_path, data, mode="replay"))
    app.state.loop_model = stub_model()
    client = TestClient(app)
    assert client.get("/api/loop/cases").json()["cases"][0]["id"] == CASE
    assert client.post(f"/api/loop/cases/{CASE}/options").status_code == 401
    case = client.post(f"/api/loop/cases/{CASE}/options", headers=AUTH).json()
    case = client.post(f"/api/loop/cases/{CASE}/choose", json={"optionsId": case["options"]["id"], "key": "ask"}, headers=AUTH).json()
    d = case["drafts"][0]
    case = client.post(f"/api/loop/drafts/{d['id']}/approve-send", json={"expectedRevision": 1}, headers=AUTH).json()
    assert case["sends"][0]["status"] == "simulated"  # replay never reaches Gmail
    case = client.post(f"/api/loop/cases/{CASE}/replies", json={"sender": "s@example.test", "body": REPLY}, headers=AUTH).json()
    up = case["updates"][0]
    r = client.post(f"/api/loop/updates/{up['id']}/decide", json={"decision": "accept", "reason": "ok"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["state"]["confirmed_date"]["value"] == "2027-01-29"
    assert client.post(f"/api/loop/updates/{up['id']}/decide", json={"decision": "accept"}, headers=AUTH).status_code == 409


# ------------------------------------------------------------------ Gmail grant


def _id_token(claims: dict) -> str:
    import base64

    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{enc({'alg': 'none'})}.{enc(claims)}.sig"


def tokens(email="team@example.test", verified=True, aud="cid", scope=" ".join(gg.SCOPES)):
    return {"access_token": "at", "refresh_token": "rt", "expires_in": 3599, "scope": scope,
            "id_token": _id_token({"iss": "https://accounts.google.com", "aud": aud, "sub": "123", "email": email,
                                   "email_verified": verified, "exp": time.time() + 600})}


def test_grant_checks_mailbox_scopes_and_client():
    g = gg.build_grant(tokens(), "cid", "Team@Example.test")
    assert g["account_id"] == "123" and g["refresh_token"] == "rt"
    for kw, msg in [({"email": "other@example.test"}, "registered mailbox"), ({"verified": False}, "not verified"),
                    ({"aud": "other"}, "audience"), ({"scope": "openid email"}, "gmail.send")]:
        with pytest.raises(gg.GrantError, match=msg):
            gg.build_grant(tokens(**kw), "cid", "team@example.test")


def test_grant_refreshes_before_expiry(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "secret")
    path = tmp_path / "grant.json"
    gg.write_private_json(path, {"account_id": "1", "access_token": "old", "refresh_token": "rt", "expiry": int(time.time()) + 30})
    assert oct(path.stat().st_mode & 0o777) == "0o600"

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"access_token": "new", "expires_in": 3600}).encode()

    seen = []
    grant = gg.load_fresh_grant(path, opener=lambda req, timeout: seen.append(req.data) or Resp())
    assert grant["access_token"] == "new" and b"grant_type=refresh_token" in seen[0]
    assert json.loads(path.read_text())["access_token"] == "new"
    assert gg.load_fresh_grant(path, opener=lambda *a, **k: pytest.fail("no refresh needed"))["access_token"] == "new"


def test_env_lines_keep_other_keys(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\nGMAIL_ACCOUNT_ID=old\nB=2\n")
    gg.set_env_lines(env, {"GMAIL_ACCOUNT_ID": "new", "GMAIL_TOKEN_FILE": "/x"})
    assert env.read_text().splitlines() == ["A=1", "B=2", "GMAIL_ACCOUNT_ID=new", "GMAIL_TOKEN_FILE=/x"]


def test_recorded_live_run_matches_the_core_contract():
    """The live Hwaseong run of 12 Dec (tests/recorded): its email evidence is a located span of the reply."""
    b = json.loads((Path(__file__).parent / "recorded" / "loop_live_4500318980.json").read_text())
    assert not list(Draft202012Validator(SCHEMA).iter_errors(b))
    spans = [e for e in b["evidence"] if e["locator"]["kind"] == "message_span"]
    assert spans and spans[0]["excerpt"].endswith("on 1 February 2027.")
    assert {c["field"]: c["value"] for c in b["claims"] if ":mail:" in c["id"]} == {"confirmed_date": "2027-02-01", "quantity": 19000}


# ------------------------------------------------------------------ automatic: background reader and reminders


def sent_case(loop):
    case = loop.generate_options(CASE)
    d = loop.choose(CASE, case["options"]["id"], "ask")["drafts"][0]
    return loop.approve_send(d["id"], d["revision"])


def later(hours):
    from datetime import datetime, timedelta, timezone

    return datetime.now(timezone.utc) + timedelta(hours=hours)


def test_background_tick_reads_the_reply_without_the_page(tmp_path, data):
    loop = make_loop(tmp_path, data)
    sent_case(loop)
    out = loop.tick()
    assert out["read"] == [CASE] and out["reminders"] == []
    case = loop.case(CASE)
    assert case["replies"] and case["updates"][0]["state"] == "proposed"
    assert loop.tick()["read"] == []  # read once


def test_silence_drafts_one_reminder_in_the_same_thread(tmp_path, data):
    gmail = StubGmail()
    gmail.silent = True
    loop = make_loop(tmp_path, data, gmail=gmail)
    sent_case(loop)
    assert loop.tick(now=later(1))["reminders"] == []
    assert loop.case(CASE)["reminder"]["isDue"] is False
    out = loop.tick(now=later(sl.REMINDER_HOURS + 1))
    assert len(out["reminders"]) == 1
    assert loop.tick(now=later(sl.REMINDER_HOURS + 2))["reminders"] == []  # one open draft at a time
    d = [x for x in loop.case(CASE)["drafts"] if x["state"] == "draft"][0]
    assert d["option_key"] == "reminder" and d["subject"].startswith("Re: ") and "> Dear Seo-yeon Kim" in d["body"]
    assert len(gmail.sent) == 1  # a reminder is only drafted; a person sends it
    loop.approve_send(d["id"], d["revision"])
    assert len(gmail.sent) == 2 and gmail.threading == ("t-1", "<abc@mail.gmail.com>")


def test_reminders_stop_after_the_limit_and_after_a_reply(tmp_path, data):
    gmail = StubGmail()
    gmail.silent = True
    loop = make_loop(tmp_path, data, gmail=gmail)
    sent_case(loop)
    for n in range(sl.MAX_REMINDERS):
        did = loop.tick(now=later(48 * (n + 1)))["reminders"][0]
        loop.approve_send(did, 1)
    assert loop.tick(now=later(500))["reminders"] == []
    (tmp_path / "b").mkdir()
    loop2 = make_loop(tmp_path / "b", data)
    sent_case(loop2)
    loop2.tick()
    assert loop2.tick(now=later(100))["reminders"] == []  # the supplier answered
