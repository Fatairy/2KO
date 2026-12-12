"""Checkpoint C: conflicts over claims.

Synthetic tests always run: claims are written straight into a fresh database. Real-data tests
run when the authorized snapshot and the extractor output are present (see test_claims.py) and
only assert; nothing from the real data is written into tracked files.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import claims, conflicts
from backend.conflicts import norm_date, norm_number, norm_status
from backend.db import connect, set_meta, write_txn
from backend.main import create_app
from tests.test_api import AUTH, make_settings

ROOT = Path(__file__).resolve().parent.parent
REAL = claims.default_data_dir()
EXTRACTION = claims.default_extraction()
needs_real = pytest.mark.skipif(
    REAL is None or not EXTRACTION.exists() or not (REAL / "acme/erp/purchase_orders_2025H2-2026.csv").exists(),
    reason="authorized snapshot or extractor output not present",
)


# ---------------------------------------------------------------- normalising


@pytest.mark.parametrize("raw,expected", [
    ("8 000", 8000), ("8 000", 8000), ("8.000", 8000), ("8,000", 8000), ("80:000", 80000), ("80.000", 80000),
    ("19,000 pcs", 19000), ("19 000 PCS", 19000), ("6,46", 6.46), ("9.8", 9.8), ("1.234,56", 1234.56), ("8k", 8000),
    (8000, 8000), ("abc", None), ("12 kg", None),
])
def test_numbers_normalise(raw, expected):
    assert norm_number(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("2027-02-01", "2027-02-01"), ("01.02.2027", "2027-02-01"), ("1/2/2027", "2027-02-01"),
    ("1 Feb 2027", "2027-02-01"), ("2027-02-01T07:30:00+01:00", "2027-02-01"), ("31.02.2027", None), ("soon", None),
])
def test_dates_normalise(raw, expected):
    assert norm_date(raw) == expected


def test_status_words_map_to_one_stage():
    assert norm_status("in transit") == norm_status("in_transit") == norm_status("In-Transit") == norm_status("delayed")
    assert norm_status("in_delivery") != norm_status("in transit")


# ---------------------------------------------------------------- synthetic claims


class Store:
    """Writes claims with one table_row evidence each into a fresh database."""

    def __init__(self, conn):
        self.conn, self.n = conn, 0
        with write_txn(conn):
            conn.execute("INSERT INTO documents(id, path, kind, sha256, pages, size, loaded_at) VALUES "
                         "('doc:aaaaaaaaaaaa','synthetic.csv','csv',?,1,1,'2026-12-12T00:00:00+01:00')", ("a" * 64,))

    def claim(self, stype, sid, field, value, tag, *, milestone=None, verification="verified", meaning=None, method="deterministic"):
        self.n += 1
        ev = {"id": f"ev:aaaaaaaaaaaa:r{self.n + 1}", "sourceType": "csv",
              "locator": {"kind": "table_row", "sheet": None, "row": self.n + 1, "column": None},
              "excerpt": f"{sid} {field}={value}", "observedAt": None, "capturedAt": "2026-12-12T00:00:00+01:00", "origin": "source"}
        cid = f"clm:{stype}:{sid}:{field}:{tag}"
        with write_txn(self.conn):
            claims._upsert_evidence(self.conn, ev, "doc:aaaaaaaaaaaa", f"synthetic.csv:{self.n + 1}")
            claims._upsert_claim(self.conn, {
                "id": cid, "subject": {"type": stype, "id": sid}, "field": field, "value": value,
                "valueType": "number" if isinstance(value, (int, float)) else "string", "unit": None, "milestone": milestone,
                "quote": str(value), "evidenceIds": [ev["id"]],
                "extractedBy": {"method": method, "model": None, "promptVersion": None, "costUsd": None},
                "verification": verification, "meaning": meaning,
            }, "doc:aaaaaaaaaaaa", "2026-12-12T00:00:00+01:00")
        return cid

    def po_line(self, line, material, promised, status="open", oc_date=None, oc_material=None):
        self.claim("po_line", line, "date", promised, "sap", milestone="promised")
        self.claim("po_line", line, "material", material, "sap")
        self.claim("po_line", line, "status", status, "sap")
        if oc_date:
            self.claim("po_line", line, "date", oc_date, "oc", milestone="confirmed", method="llm",
                       meaning=f"OC OA1 item 00010 {oc_material or material}")
            self.claim("po_line", line, "material", oc_material or material, "oc", method="llm")

    def gr(self, gr, note, material, qty, po_line):
        self.claim("goods_receipt", gr, "received_qty", qty, "sap")
        self.claim("goods_receipt", gr, "material", material, "sap")
        self.claim("goods_receipt", gr, "delivery_note", note, "sap")
        self.claim("goods_receipt", gr, "po_line", po_line, "sap")

    def loaded(self):
        with write_txn(self.conn):
            set_meta(self.conn, "claims_loaded_at", f"t{self.n}")


@pytest.fixture
def store(tmp_path):
    return Store(connect(tmp_path / "c.sqlite"))


def _ids(conn):
    return {c["id"]: c for c in conflicts.detect(conn)}


def test_oc_date_vs_sap_matches_on_po_line_never_on_material(store):
    store.po_line("4500000001/1", "CMP-X", "2027-01-25", oc_date="01.02.2027")       # later: conflict
    store.po_line("4500000002/1", "CMP-X", "2026-01-05", status="delivered", oc_date="2026-01-19")  # delivered: history
    store.po_line("4500000003/1", "CMP-X", "2027-03-01", oc_date="2027-03-01")        # agrees
    store.po_line("4500000004/1", "CMP-X", "2027-03-01")                              # no OC
    store.po_line("4500000005/1", "CMP-X", "2027-03-01", oc_date="2027-04-01", oc_material="CMP-Y")  # OC names another part
    found = _ids(store.conn)
    assert set(found) == {"cnf:po_line:4500000001/1:date", "cnf:po_line:4500000002/1:date"}
    c = found["cnf:po_line:4500000001/1:date"]
    assert c["kind"] == "date" and c["delta"] == "+7 d" and c["claim_ids"][0].endswith(":sap")
    assert found["cnf:po_line:4500000002/1:date"]["facts"]["history"] is True


def test_tracker_vs_erp_status_and_eta(store):
    s = "SHP-2026-00001"
    store.claim("shipment", s, "status", "in_delivery", "erp", milestone="port_eta", meaning="ERP shipment export, updated 2026-12-12T07:50")
    store.claim("shipment", s, "status", "in_transit", "tracker", milestone="port_eta")
    store.claim("shipment", s, "status", "arrived_port", "w51", milestone="port_eta")  # the W51 plan is not compared
    t = "SHP-2026-00002"
    store.claim("shipment", t, "status", "delayed", "erp", milestone="port_eta")      # delayed is still in transit
    store.claim("shipment", t, "status", "in transit", "tracker", milestone="port_eta")
    store.claim("shipment", t, "date", "2026-12-26", "erp", milestone="port_eta")
    store.claim("shipment", t, "date", "24.12.2026", "tracker", milestone="port_eta")
    found = _ids(store.conn)
    assert set(found) == {f"cnf:shipment:{s}:status", f"cnf:shipment:{t}:date"}
    assert found[f"cnf:shipment:{s}:status"]["claim_ids"] == [f"clm:shipment:{s}:status:erp", f"clm:shipment:{s}:status:tracker"]
    assert found[f"cnf:shipment:{t}:date"]["delta"] == "-2 d"


def test_short_delivery_is_a_conflict(store):
    store.claim("delivery_note", "DN-1", "quantity", 5000, "llm", method="llm", meaning="material CMP-X; PO 4500000001")
    store.claim("delivery_note", "DN-1", "material", "CMP-X", "llm", method="llm")
    store.gr("5000000001", "DN-1", "CMP-X", 4600, "4500000001/1")
    found = _ids(store.conn)
    c = found["cnf:delivery_note:DN-1:quantity"]
    assert c["kind"] == "quantity" and c["delta"] == "+400 pcs" and c["facts"]["short"] is True


def test_superseded_printed_value_is_never_compared(store):
    # Printed 8,000 crossed out, handwritten 7,600 holds, and SAP booked 7,600: no conflict.
    store.claim("delivery_note", "WZ-1", "quantity", 8000, "printed", verification="superseded", method="llm", meaning="material CMP-X")
    store.claim("delivery_note", "WZ-1", "quantity", "7 600", "handwritten", method="llm", meaning="material CMP-X")
    store.gr("5000000002", "WZ-1", "CMP-X", 7600, "4500000002/1")
    # The WZ-261208-286 pattern: SAP booked the crossed-out 80,000, the note holds 8,000.
    store.claim("delivery_note", "WZ-2", "quantity", "80:000", "printed", verification="superseded", method="llm", meaning="material CMP-Y")
    store.claim("delivery_note", "WZ-2", "quantity", "8 000", "handwritten", method="llm", meaning="material CMP-Y")
    store.gr("5000000003", "WZ-2", "CMP-Y", 80000, "4500000003/1")
    found = _ids(store.conn)
    assert set(found) == {"cnf:delivery_note:WZ-2:quantity"}
    c = found["cnf:delivery_note:WZ-2:quantity"]
    assert "clm:delivery_note:WZ-2:quantity:printed" not in c["claim_ids"]
    assert c["context_ids"] == ["clm:delivery_note:WZ-2:quantity:printed"] and c["delta"] == "×10"


def test_supplier_part_numbers_map_to_the_receipts_material(store):
    # ProRotor prints its own part number; the receipt carries Acme's material. Equal quantities: no conflict.
    store.claim("delivery_note", "SN-1", "quantity", 41500, "llm", method="llm", meaning="material PR-RA-2207; PO 1")
    store.claim("delivery_note", "SN-1", "material", "PR-RA-2207", "llm", method="llm")
    store.gr("5000000004", "SN-1", "CMP-ECP-004", 41500, "4500000004/1")
    store.claim("delivery_note", "SN-2", "quantity", 39000, "PR-RA-2207", method="llm", meaning="material PR-RA-2207; PO 2")
    store.claim("delivery_note", "SN-2", "quantity", 26000, "PR-IM-0312", method="llm", meaning="material PR-IM-0312; PO 2")
    store.gr("5000000005", "SN-2", "CMP-ECP-004", 39000, "4500000005/2")
    store.gr("5000000006", "SN-2", "CMP-ECP-003", 26500, "4500000005/1")
    found = _ids(store.conn)
    assert set(found) == {"cnf:delivery_note:SN-2:quantity[CMP-ECP-003]"}


def test_build_decide_and_reopen(store):
    store.po_line("4500000001/1", "CMP-X", "2027-01-25", oc_date="2027-02-01")
    store.loaded()
    conn = store.conn
    conflicts.ensure_built(conn)
    cid = "cnf:po_line:4500000001/1:date"
    assert [c["id"] for c in conflicts.list_conflicts(conn, "open")] == [cid]
    with pytest.raises(conflicts.DecisionError):
        conflicts.decide(conn, cid, selected_claim_id="clm:po_line:4500000001/1:date:oc", reason=" ", actor="Felix")
    out = conflicts.decide(conn, cid, selected_claim_id="clm:po_line:4500000001/1:date:oc",
                           reason="Supplier confirmed in writing", actor="Felix")
    assert out["status"] == "decided" and out["selectedClaimId"].endswith(":oc")
    assert [d["reason"] for d in out["decisions"]] == ["Supplier confirmed in writing"]
    assert out["decisions"][0]["id"] == f"dec:{cid}:1" and out["decisions"][0]["decision"] == "select_claim"
    row = conn.execute("SELECT case_id FROM decisions").fetchone()
    assert row["case_id"] is None
    assert conflicts.list_conflicts(conn, "open") == []
    conflicts.build(conn)  # same values: stays decided
    assert conflicts.get_conflict(conn, cid)["status"] == "decided"
    store.claim("po_line", "4500000001/1", "date", "2027-02-08", "oc", milestone="confirmed", method="llm", meaning="OC OA2")
    conflicts.build(conn)  # the OC moved again: reopened, and listed as open
    assert conflicts.get_conflict(conn, cid)["status"] == "reopened"
    assert [c["id"] for c in conflicts.list_conflicts(conn, "open")] == [cid]
    store.claim("po_line", "4500000001/1", "date", "2027-01-25", "oc", milestone="confirmed", method="llm", meaning="OC OA3")
    conflicts.build(conn)  # now they agree: no longer active
    assert conflicts.list_conflicts(conn) == []


def test_export_validates_against_contracts_core(store, tmp_path):
    store.po_line("4500000001/1", "CMP-X", "2027-01-25", oc_date="2027-02-01")
    store.claim("delivery_note", "WZ-2", "quantity", "80:000", "printed", verification="superseded", method="llm", meaning="material CMP-Y")
    store.claim("delivery_note", "WZ-2", "quantity", "8 000", "handwritten", method="llm", meaning="material CMP-Y")
    store.gr("5000000003", "WZ-2", "CMP-Y", 80000, "4500000003/1")
    conflicts.build(store.conn)
    conflicts.decide(store.conn, "cnf:po_line:4500000001/1:date", selected_claim_id="clm:po_line:4500000001/1:date:sap",
                     reason="Keep SAP", actor="Felix")
    out = tmp_path / "bundle.json"
    out.write_text(json.dumps(conflicts.export_bundle(store.conn)), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(ROOT / "contracts/core/validate.py"), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- API


@pytest.fixture
def api(tmp_path, data_dir):
    settings = make_settings(tmp_path, data_dir)
    client = TestClient(create_app(settings))
    store = Store(connect(settings.db_path))
    store.po_line("4500000001/1", "CMP-X", "2027-01-25", oc_date="2027-02-01")
    store.claim("shipment", "SHP-1", "status", "in_delivery", "erp", milestone="port_eta")
    store.claim("shipment", "SHP-1", "status", "in transit", "tracker", milestone="port_eta")
    store.loaded()
    return client


def test_api_lists_gets_and_decides(api):
    body = api.get("/api/conflicts", params={"status": "open"}).json()
    ids = [c["id"] for c in body["conflicts"]]
    assert ids == ["cnf:po_line:4500000001/1:date", "cnf:shipment:SHP-1:status"]
    po = body["conflicts"][0]
    assert [s["label"] for s in po["sides"]] == ["SAP", "Supplier OC"] and all(s["evidenceIds"] for s in po["sides"])
    assert po["mail"] == {"sent": 0, "received": 0, "lastSentAt": None, "lastReceivedAt": None}

    one = api.get("/api/conflicts/cnf:po_line:4500000001/1:date").json()  # the slash in the PO line stays in the path
    assert one["id"] == "cnf:po_line:4500000001/1:date" and {e["id"] for e in one["evidence"]} == set(one["evidenceIds"])
    assert api.get("/api/conflicts/cnf:nope").status_code == 404

    url = "/api/conflicts/cnf:po_line:4500000001/1:date/decision"
    body = {"selectedClaimId": "clm:po_line:4500000001/1:date:oc", "reason": "OC is binding"}
    assert api.post(url, json=body).status_code == 401
    r = api.post(url, json=body, headers=AUTH)
    assert r.status_code == 200 and r.json()["status"] == "decided" and r.json()["decisions"][0]["actor"] == "Replay operator"
    assert api.post(url, json={**body, "selectedClaimId": "clm:other"}, headers=AUTH).status_code == 422
    assert [c["id"] for c in api.get("/api/conflicts", params={"status": "open"}).json()["conflicts"]] == ["cnf:shipment:SHP-1:status"]


# ---------------------------------------------------------------- real data


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    conn = connect(tmp_path_factory.mktemp("real") / "real.sqlite")
    claims.load_all(conn, REAL, extraction_path=EXTRACTION)
    conflicts.build(conn)
    return conn


@needs_real
def test_real_exactly_three_oc_lines(real):
    oc = conflicts.list_conflicts(real, rule="oc_vs_sap")
    assert {c["subject"]["id"]: c["facts"]["lineStatus"] for c in oc} == {
        "4500318980/1": "open", "4500318726/1": "delivered", "4500318822/1": "delivered"}
    hw = next(c for c in oc if c["subject"]["id"] == "4500318980/1")
    assert [s["value"] for s in hw["sides"]] == ["2027-01-25", "2027-02-01"] and hw["delta"] == "+7 d"
    assert any(e.endswith(":r557") for e in hw["evidenceIds"])  # SAP row 557, as Excel shows it (hash follows the file)


@needs_real
def test_real_shp_04234_erp_vs_tracker(real):
    c = conflicts.get_conflict(real, "cnf:shipment:SHP-2026-04234:status")
    assert c is not None and c["status"] == "open"
    # The 12 Dec export says in_delivery (the 11 Dec contract fixture still has arrived_port).
    assert [s["value"] for s in c["sides"]] == ["in_delivery", "in_transit"]
    assert any(e.endswith("@Tracker") for e in c["evidenceIds"])


@needs_real
def test_real_wz_superseded_value_is_no_conflict(real):
    printed = "clm:delivery_note:WZ-261208-286:quantity:printed"
    for c in conflicts.list_conflicts(real):
        assert printed not in c["claimIds"]
    wz = conflicts.get_conflict(real, "cnf:delivery_note:WZ-261208-286:quantity")
    # SAP booked the crossed-out 80,000; the handwritten 8,000 holds. The printed value is context only.
    assert wz is not None and [s["value"] for s in wz["sides"]] == [80000, 8000]
    assert [s["claimId"] for s in wz["context"]] == [printed] and wz["delta"] == "×10"


@needs_real
def test_real_export_validates(real, tmp_path):
    out = tmp_path / "real-conflicts.json"
    out.write_text(json.dumps(conflicts.export_bundle(real)), encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", str(ROOT / "contracts/core/validate.py"), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
