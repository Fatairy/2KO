"""Supplier loop (plan section 13) on synthetic ERP rows, with Gmail and OpenAI stubbed. No network."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend import supplier_loop as sl
from backend.db import connect
from backend.mail import ReplyMessage, SendResult, strip_quoted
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


def berlin_now() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%dT%H:%M:%S")


class StubGmail:
    """The MCP adapter's interface: send (thread_id for reminders) and list_replies (quoted history stripped)."""

    silent = False

    def __init__(self, reply_body: str = REPLY):
        self.sent, self.reply_body, self.threading, self.searches = [], reply_body, None, []

    def send(self, *, to, subject, body, thread_id=None):
        self.sent.append((to, subject, body))
        self.threading = thread_id
        return SendResult(message_id=f"m-out-{len(self.sent)}", thread_id=thread_id or "t-1")

    def list_replies(self, *, chase_reference, sender, since, limit=20, skip_ids=frozenset()):
        self.searches.append((chase_reference, sender))
        if self.silent or "m-in-1" in skip_ids:
            return []
        return [ReplyMessage("m-in-1", "t-1", sender, berlin_now(), "Re: " + chase_reference,
                             strip_quoted(self.reply_body), to="team@example.test")]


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
    assert len(gmail.sent) == 2 and gmail.threading == "t-1"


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


def test_a_read_reply_is_copied_to_messages_and_served(tmp_path, data):
    app = create_app(make_settings(tmp_path, data, mode="replay"))
    app.state.loop_model = stub_model()
    client = TestClient(app)
    case = client.post(f"/api/loop/cases/{CASE}/options", headers=AUTH).json()
    case = client.post(f"/api/loop/cases/{CASE}/choose", json={"optionsId": case["options"]["id"], "key": "ask"}, headers=AUTH).json()
    client.post(f"/api/loop/drafts/{case['drafts'][0]['id']}/approve-send", json={"expectedRevision": 1}, headers=AUTH)
    case = client.post(f"/api/loop/cases/{CASE}/replies", json={"sender": "s@example.test", "body": REPLY}, headers=AUTH).json()
    span = next(e for e in case["replies"][0]["evidence"] if e["locator"]["kind"] == "message_span")
    msg = client.get(f"/api/messages/{span['locator']['messageId']}").json()
    assert set(msg) == {"id", "from", "to", "date", "subject", "body"}
    assert msg["body"][span["locator"]["charStart"]:span["locator"]["charEnd"]] == span["excerpt"]
    assert client.get("/api/messages/nope").status_code == 404


def test_gmail_replies_are_searched_by_subject_and_copied(tmp_path, data):
    gmail = StubGmail()
    loop = make_loop(tmp_path, data, gmail=gmail)
    run_to_reply(loop)
    phrase, sender = gmail.searches[0]
    assert phrase == "PO 4500318980/1: please confirm delivery date" and sender == "supplier@example.test"
    row = loop.conn.execute("SELECT * FROM messages WHERE id = 'm-in-1'").fetchone()
    assert row["recipient"] == "team@example.test" and row["date"].endswith("Z") and "On Sat" not in row["body"]


def test_apply_review_decision_is_the_only_state_writer(tmp_path, data):
    loop = make_loop(tmp_path, data)
    case = run_to_reply(loop)
    uid = case["updates"][0]["id"]
    assert sl.apply_review_decision(loop.conn, loop.erp, uid, "accept", actor="Felix Brunner", reason="ok") == CASE
    st = loop.case(CASE)["state"]["confirmed_date"]
    assert st["value"] == "2027-01-29" and st["source"] == "update"
    with pytest.raises(sl.LoopError):
        sl.apply_review_decision(loop.conn, loop.erp, uid, "accept", actor="Felix Brunner", reason="again")


def test_demo_mode_reads_the_recorded_hwaseong_reply_by_rule(tmp_path, data):
    body = ("Our order confirmation for PO 4500318980 item 00010 is 19,000 pcs of CMP-ECP-001 for delivery on 1 February 2027. "
            "This is the firm date in our record.\n\nI will check with production whether any partial quantity can be made "
            "available for 25 January and return to you after their review.")
    loop = make_loop(tmp_path, data, model=sl.rule_reader)
    case = loop.paste_reply(CASE, sender="s@example.test", body=body)
    claims = {c["field"]: c for c in case["replies"][0]["claims"]}
    assert claims["confirmed_date"]["value"] == "2027-02-01" and claims["quantity"]["value"] == 19000
    assert all(c["verification"] == "verified" and c["extractedBy"]["method"] == "deterministic" for c in claims.values())
    assert case["updates"][0]["after"]["confirmed_date"] == "2027-02-01"  # the "will check" sentence is no commitment


def test_mail_state_follows_the_loop(tmp_path, data):
    gmail = StubGmail()
    gmail.silent = True
    loop = make_loop(tmp_path, data, gmail=gmail)
    assert loop.mail_states() == {"poLines": {}, "shipments": {}}
    case = loop.generate_options(CASE)
    case = loop.choose(CASE, case["options"]["id"], "ask")
    assert loop.mail_states()["poLines"][PO]["state"] == "draft"
    loop.approve_send(case["drafts"][0]["id"], 1)
    st = loop.mail_states()["poLines"][PO]
    assert st["state"] == "waiting" and st["lastSentMessageId"] == "m-out-1" and st["reminderDueAt"]
    loop.tick(now=later(sl.REMINDER_HOURS + 1))
    assert loop.mail_states()["poLines"][PO]["state"] == "reminder_due"
    gmail.silent = False
    loop.sync_replies(CASE)
    st = loop.mail_states()["poLines"][PO]
    assert st["state"] == "replied" and st["lastReplyMessageId"] == "m-in-1" and st["pendingUpdateId"]
