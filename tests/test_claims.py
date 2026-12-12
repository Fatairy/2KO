"""Checkpoint A: documents, claims, evidence and the read API.

Synthetic tests always run. Real-data tests run when the authorized snapshot is present
(ACME_DATA_DIR, or Karim/data/raw/acme-data, or ./acme-data) and the extractor output
(CLAIMS_EXTRACTION, or Karim/data/derived/claims_extraction.json). Assertions only:
nothing from the real data is written into tracked files.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import claims
from backend.db import connect, write_txn
from backend.main import create_app
from tests import synthetic_acme as synth
from tests.conftest import CARTON_ALLOC, CARTON_ID
from tests.test_api import AUTH, make_settings

ROOT = Path(__file__).resolve().parent.parent
REAL = claims.default_data_dir()
EXTRACTION = claims.default_extraction()
PO_FILE = "acme/erp/purchase_orders_2025H2-2026.csv"
needs_real = pytest.mark.skipif(
    REAL is None or not EXTRACTION.exists() or not (REAL / PO_FILE).exists(),
    reason="authorized snapshot or extractor output not present",
)


# ---------------------------------------------------------------- synthetic


@pytest.fixture
def loaded(tmp_path, data_dir):
    """A replay app whose database holds the synthetic tables as documents, evidence and claims."""
    settings = make_settings(tmp_path, data_dir)
    client = TestClient(create_app(settings))
    conn = connect(settings.db_path)
    stats = claims.load_all(conn, data_dir, plan_file=synth.PLAN_FILE)
    return client, conn, data_dir, stats


def test_tables_load_as_table_row_evidence_with_spreadsheet_rows(loaded):
    client, conn, data_dir, stats = loaded
    assert stats["evidence"]["table_row"] > 0 and stats["claims"]["table_row"] > 0
    assert set(stats["documents"]) <= {"csv", "xlsx"}
    claim = client.get("/api/claims", params={"subject_type": "po_line", "subject_id": f"{synth.PO_CARTON}/1"}).json()
    promised = next(c for c in claim["claims"] if c["milestone"] == "promised")
    ev = client.get(f"/api/evidence/{promised['evidenceIds'][0]}").json()
    row = ev["evidence"]["locator"]["row"]
    line = (data_dir / PO_FILE).read_text(encoding="utf-8").splitlines()[row - 1]  # header = row 1
    assert line.startswith(f"{synth.PO_CARTON},1,") and promised["value"] in line
    assert ev["document"]["kind"] == "csv" and ev["evidence"]["fileHash"] == "sha256:" + ev["document"]["sha256"]


def test_load_is_idempotent(loaded):
    _, conn, data_dir, _ = loaded
    before = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "evidence", "claims", "claim_evidence")]
    claims.load_all(conn, data_dir, plan_file=synth.PLAN_FILE)
    after = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "evidence", "claims", "claim_evidence")]
    assert before == after


def test_rows_window_around_a_row(loaded):
    client, conn, _, _ = loaded
    doc = conn.execute("SELECT id FROM documents WHERE path = ?", (PO_FILE,)).fetchone()["id"]
    body = client.get(f"/api/documents/{doc}/rows", params={"around": 3, "n": 3}).json()
    assert body["sheet"] is None and body["header"][:2] == ["po_number", "po_line"]
    assert [r["row"] for r in body["rows"]] == [2, 3, 4]
    assert body["total"] == len((loaded[2] / PO_FILE).read_text(encoding="utf-8").splitlines())
    tracker = conn.execute("SELECT id FROM documents WHERE path = ?", (synth.TRACKER,)).fetchone()["id"]
    body = client.get(f"/api/documents/{tracker}/rows", params={"sheet": "Tracker", "around": 2}).json()
    assert body["sheet"] == "Tracker" and body["header"][0] == "Shipment" and body["rows"][0]["row"] == 2


def test_file_is_served_with_its_content_type(loaded):
    client, conn, data_dir, _ = loaded
    doc = conn.execute("SELECT id FROM documents WHERE path = ?", (PO_FILE,)).fetchone()["id"]
    r = client.get(f"/api/documents/{doc}/file")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content == (data_dir / PO_FILE).read_bytes()


def test_changed_file_returns_409(loaded):
    client, conn, data_dir, _ = loaded
    doc = conn.execute("SELECT id FROM documents WHERE path = ?", (PO_FILE,)).fetchone()["id"]
    with (data_dir / PO_FILE).open("a", encoding="utf-8") as handle:
        handle.write("\n")
    for url in (f"/api/documents/{doc}/file", f"/api/documents/{doc}/rows"):
        r = client.get(url)
        assert r.status_code == 409 and r.json()["error"] == "hash_mismatch"
        assert r.json()["actual"] == claims.sha256_file(data_dir / PO_FILE) and r.json()["expected"] != r.json()["actual"]


def test_path_outside_data_dir_is_refused(loaded, tmp_path):
    client, conn, data_dir, _ = loaded
    secret = tmp_path / "secret.csv"
    secret.write_text("a,b\n1,2\n", encoding="utf-8")
    sha = claims.sha256_file(secret)
    with write_txn(conn):
        for i, path in enumerate([f"../{secret.name}", str(secret), "acme/../../secret.csv"]):
            conn.execute("INSERT INTO documents(id, path, kind, sha256, pages, size, loaded_at) VALUES (?,?,?,?,?,?,?)",
                         (f"doc:evil{i}", path, "csv", sha, 1, 8, "now"))
    for i in range(3):
        for url in (f"/api/documents/doc:evil{i}/file", f"/api/documents/doc:evil{i}/rows"):
            r = client.get(url)
            assert r.status_code == 403 and r.json()["error"] == "path_outside_data_dir", (url, r.text)


def test_every_evidence_row_resolves_to_a_document_synthetic(loaded):
    _, conn, _, _ = loaded
    orphans = conn.execute(
        "SELECT COUNT(*) FROM evidence e LEFT JOIN documents d ON d.id = e.document_id WHERE e.document_id IS NOT NULL AND d.id IS NULL"
    ).fetchone()[0]
    assert orphans == 0


def test_omar_evidence_ids_resolve_to_table_rows(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir)))
    assert client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH).status_code == 200
    detail = client.get(f"/api/cases/{CARTON_ID}").json()
    legacy = [e for e in detail["evidence"] if e["id"].startswith("ev-")]
    assert legacy
    for e in legacy:
        r = client.get(f"/api/evidence/{e['id']}")
        assert r.status_code == 200, (e, r.text)
        out = r.json()
        loc = out["evidence"]["locator"]
        assert loc["kind"] == "table_row" and loc["row"] >= 2
        assert out["document"]["path"] == out["evidence"]["file"] and out["document"]["kind"] in ("csv", "xlsx")
        if e["locator"].startswith(synth.PLAN_FILE):
            assert loc["sheet"] in ("Plan", "Parts", "Inbound")


def test_refresh_loads_claims(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir)
    client = TestClient(create_app(settings))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    conn = connect(settings.db_path)
    assert conn.execute("SELECT value FROM app_meta WHERE key = 'claims_refresh_error'").fetchone()[0] == ""
    assert conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0] > 0


def test_replay_reply_is_copied_into_messages(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir)))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = client.post(f"/api/cases/{CARTON_ID}/drafts", json={"allocationId": CARTON_ALLOC}, headers=AUTH).json()
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()
    proposal = client.post(f"/api/cases/{CARTON_ID}/replay-reply", json={"sendId": sent["send"]["id"], "scenario": "split"}, headers=AUTH).json()
    out = client.get(f"/api/evidence/{proposal['evidenceIds'][0]}").json()
    loc = out["evidence"]["locator"]
    assert loc["kind"] == "message_span" and out["document"]["kind"] == "email"
    msg = client.get(f"/api/messages/{loc['messageId']}").json()
    assert msg["body"][loc["charStart"]:loc["charEnd"]] == out["evidence"]["excerpt"]
    assert set(msg) == {"id", "from", "to", "date", "subject", "body"}


def test_gmail_reply_sync_copies_the_message(tmp_path, data_dir, monkeypatch):
    from tests.test_mail_mcp import FakeGmail, _live_sent, _reply

    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="gm.sqlite")
    fake.replies = [_reply(sent, message_id="18c0ffee")]
    (proposal,) = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH).json()["proposals"]
    msg = client.get("/api/messages/18c0ffee").json()
    assert msg["from"] == sent["recipient"] and msg["subject"] == f"Re: {sent['subject']}"
    assert msg["body"] == "We confirm 20,000 cartons at your dock on 21 December." and msg["date"] == "2026-12-12T11:30:00"
    out = client.get(f"/api/evidence/{proposal['evidenceIds'][0]}").json()
    assert out["evidence"]["locator"] == {"kind": "message_span", "messageId": "18c0ffee", "charStart": 0, "charEnd": len(msg["body"])}
    assert out["document"]["kind"] == "email" and out["evidence"]["file"] == "gmail:18c0ffee"


def test_an_old_evidence_table_gains_the_new_columns(tmp_path):
    import sqlite3

    db = tmp_path / "old.sqlite"
    old = sqlite3.connect(db)
    old.execute("CREATE TABLE evidence (id TEXT PRIMARY KEY, case_id TEXT, source_type TEXT NOT NULL, locator TEXT NOT NULL, "
                "excerpt TEXT NOT NULL, observed_at TEXT, origin TEXT NOT NULL, captured_at TEXT NOT NULL)")
    old.commit(); old.close()
    cols = {r["name"] for r in connect(db).execute("PRAGMA table_info(evidence)")}
    assert {"document_id", "locator_json"} <= cols


def test_extraction_for_another_data_folder_is_skipped(loaded, tmp_path):
    _, conn, data_dir, _ = loaded
    other = tmp_path / "x.json"
    other.write_text(json.dumps({"evidence": [{"id": "ev:aaaaaaaaaaaa:p1:0.1,0.1", "file": "suppliers/nowhere.pdf"}], "claims": []}))
    stats = claims.load_all(conn, data_dir, extraction_path=other, plan_file=synth.PLAN_FILE)
    assert "page_box" not in stats["evidence"] and stats["extraction_skipped"]


def test_unknown_ids_are_404(loaded):
    client, *_ = loaded
    assert client.get("/api/evidence/ev:nope").json()["error"] == "not_found"
    assert client.get("/api/documents/doc:nope/file").status_code == 404
    assert client.get("/api/messages/nope").status_code == 404


def test_oc_fixture_page_box_resolves_and_serves_pdf(loaded):
    client, _, data_dir, _ = loaded
    rel = "suppliers/SUP-0010_Hwaseong_Electronics/order_confirmations/OA26312573_4500318980.pdf"
    pdf_path = data_dir / rel
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    pdf_path.write_bytes(pdf_bytes)
    ev_id = "ev:361f58237bab:p1:0.7988,0.1613"
    r = client.get(f"/api/evidence/{ev_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["evidence"]["id"] == ev_id
    assert body["evidence"]["locator"]["kind"] == "page_box"
    assert body["document"]["kind"] == "pdf"
    assert body["document"]["path"] == rel
    file_resp = client.get(f"/api/documents/{body['document']['id']}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"
    assert file_resp.content == pdf_bytes


def test_loop_reply_message_span_resolves_via_evidence_api(loaded):
    from backend import supplier_loop

    client, conn, _, _ = loaded
    supplier_loop.init(conn)
    msg_id = "msg-loop-1"
    body_text = "We confirm 19,000 pcs for 2027-02-01."
    ev_id = "ev:loopreply123:m11-36"
    with write_txn(conn):
        claims.store_message(
            conn,
            message_id=msg_id,
            source="gmail",
            sender="supplier@example.com",
            recipient="buyer@example.com",
            date="2026-12-12T10:50:31Z",
            subject="Re: PO 4500318980/1",
            body=body_text,
        )
        conn.execute(
            "INSERT INTO loop_replies(message_id, case_id, send_id, sender, received_at, subject, body, origin, "
            "summary, evidence_json, claims_json, cost_usd, read_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                msg_id,
                "po_date:4500318980/1",
                None,
                "supplier@example.com",
                "2026-12-12T10:50:31Z",
                "Re: PO 4500318980/1",
                body_text,
                "gmail_metadata",
                "Confirmed 2027-02-01",
                json.dumps([
                    {
                        "id": ev_id,
                        "sourceType": "email",
                        "file": f"gmail:{msg_id}",
                        "fileHash": "sha256:" + "0" * 64,
                        "locator": {"kind": "message_span", "messageId": msg_id, "charStart": 11, "charEnd": 36},
                        "excerpt": body_text[11:36],
                        "observedAt": "2026-12-12T10:50:31Z",
                        "capturedAt": "2026-12-12T10:50:49Z",
                        "origin": "gmail_metadata",
                    }
                ]),
                json.dumps([
                    {
                        "id": "clm:po_line:4500318980/1:confirmed_date:mail:msg-loop-1:0",
                        "subject": {"type": "po_line", "id": "4500318980/1"},
                        "field": "confirmed_date",
                        "value": "2027-02-01",
                        "valueType": "date",
                        "unit": None,
                        "milestone": "confirmed",
                        "quote": body_text[11:36],
                        "evidenceIds": [ev_id],
                        "extractedBy": {"method": "llm", "model": "test", "promptVersion": "v1", "costUsd": 0.0},
                        "verification": "verified",
                        "meaning": "supplier confirmed date",
                    }
                ]),
                0.0,
                "2026-12-12T10:50:49Z",
            ),
        )
    r = client.get(f"/api/evidence/{ev_id}")
    assert r.status_code == 200
    out = r.json()
    assert out["evidence"]["locator"] == {"kind": "message_span", "messageId": msg_id, "charStart": 11, "charEnd": 36}
    assert out["document"]["kind"] == "email"
    assert len(out["claims"]) == 1 and out["claims"][0]["value"] == "2027-02-01"


# ---------------------------------------------------------------- real snapshot


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    db = tmp_path_factory.mktemp("claims") / "real.sqlite"
    conn = connect(db)
    stats = claims.load_all(conn, REAL, extraction_path=EXTRACTION)
    settings = make_settings(db.parent, REAL, mode="live", db=db.name)
    return TestClient(create_app(settings)), conn, stats


@needs_real
def test_real_counts(real):
    _, _, stats = real
    assert stats["evidence"]["page_box"] == 4250 and stats["claims"]["extraction"] == 5110
    assert stats["evidence"]["table_row"] > 1000
    assert {"pdf", "image", "csv", "xlsx"} <= set(stats["documents"])


@needs_real
def test_row_557_is_po_4500318980(real):
    client, conn, _ = real
    sha = claims.sha256_file(REAL / PO_FILE)
    ev_id = f"ev:{sha[:12]}:r557"
    out = client.get(f"/api/evidence/{ev_id}").json()
    assert out["evidence"]["locator"] == {"kind": "table_row", "sheet": None, "row": 557, "column": None}
    assert "po_number=4500318980" in out["evidence"]["excerpt"] and "promised_date=2027-01-25" in out["evidence"]["excerpt"]
    body = client.get("/api/claims", params={"subject_type": "po_line", "subject_id": "4500318980/1"}).json()
    sap = next(c for c in body["claims"] if c["id"] == "clm:po_line:4500318980/1:date:sap")
    assert sap["value"] == "2027-01-25" and sap["milestone"] == "promised" and sap["evidenceIds"] == [ev_id]
    cols = body["claimColumns"]
    assert cols["clm:po_line:4500318980/1:date:sap"] == "promised_date"
    assert cols["clm:po_line:4500318980/1:date:sap-requested"] == "requested_date"  # same value, told apart by milestone
    assert out["claimColumns"]["clm:po_line:4500318980/1:quantity:sap"] == "quantity"
    rows = client.get(f"/api/documents/{out['document']['id']}/rows", params={"around": 557}).json()
    mid = next(r for r in rows["rows"] if r["row"] == 557)
    assert mid["cells"][:2] == ["4500318980", "1"]
    assert mid["cells"][rows["header"].index("promised_date")] == "2027-01-25"


@needs_real
def test_hwaseong_oc_has_a_page_box_on_page_1(real):
    client, _, _ = real
    body = client.get("/api/claims", params={"subject_type": "po_line", "subject_id": "4500318980/1"}).json()
    oc = next(c for c in body["claims"] if c["id"] == "clm:po_line:4500318980/1:date:oc")
    assert oc["value"] == "2027-02-01"
    out = client.get(f"/api/evidence/{oc['evidenceIds'][0]}").json()
    assert out["evidence"]["locator"]["kind"] == "page_box" and out["evidence"]["locator"]["page"] == 1
    assert out["document"]["kind"] == "pdf" and "Hwaseong" in out["document"]["path"] and out["document"]["pages"] >= 1
    assert any(c["id"] == oc["id"] for c in out["claims"])
    assert out["siblings"] and all(s["evidence"]["locator"]["page"] == 1 for s in out["siblings"])
    r = client.get(f"/api/documents/{out['document']['id']}/file")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"


@needs_real
def test_wz_handwritten_box_has_the_superseded_sibling(real):
    client, _, _ = real
    body = client.get("/api/claims", params={"subject_type": "delivery_note", "subject_id": "WZ-261208-286"}).json()
    sup = [c for c in body["claims"] if c["verification"] == "superseded"]
    assert sup
    others = [c for c in body["claims"] if c["field"] == sup[0]["field"] and c["verification"] != "superseded" and c["evidenceIds"]]
    out = client.get(f"/api/evidence/{others[0]['evidenceIds'][0]}").json()
    sib_claims = [c for s in out["siblings"] for c in s["claims"]]
    assert any(c["id"] == sup[0]["id"] for c in sib_claims)


@needs_real
def test_every_evidence_row_resolves_to_a_document(real):
    client, conn, _ = real
    missing = conn.execute(
        "SELECT COUNT(*) FROM evidence e LEFT JOIN documents d ON d.id = e.document_id WHERE d.id IS NULL"
    ).fetchone()[0]
    assert missing == 0
    dangling = conn.execute(
        "SELECT COUNT(*) FROM claim_evidence l LEFT JOIN evidence e ON e.id = l.evidence_id WHERE e.id IS NULL"
    ).fetchone()[0]
    assert dangling == 0
    for (ev_id,) in conn.execute("SELECT id FROM evidence ORDER BY random() LIMIT 40").fetchall():
        assert client.get(f"/api/evidence/{ev_id}").status_code == 200


@needs_real
def test_export_passes_contract_validation(real, tmp_path):
    _, conn, _ = real
    bundle: dict = {"evidence": [], "claims": []}
    for stype, sid in [("po_line", "4500318980/1"), ("shipment", "SHP-2026-04234"), ("delivery_note", "WZ-261208-286")]:
        part = claims.claims_bundle(conn, stype, sid)
        bundle["claims"] += part["claims"]
        bundle["evidence"] += [e for e in part["evidence"] if e["id"] not in {x["id"] for x in bundle["evidence"]}]
    assert len(bundle["claims"]) > 10
    out = tmp_path / "sample.json"
    out.write_text(json.dumps(bundle), encoding="utf-8")
    pytest.importorskip("jsonschema")
    result = subprocess.run([sys.executable, str(ROOT / "contracts/core/validate.py"), str(out)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
