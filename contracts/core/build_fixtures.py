"""Build the stream-0 fixtures from the local Acme data.

    ACME_DATA_DIR=Karim/data/raw/acme-data python -I contracts/core/build_fixtures.py

Writes contracts/core/fixtures/*.json. The boxes come from Karim/research/locate.py
(run 12 Dec). Stream 2 (tracing) must reproduce them: that is its acceptance test.
Raw data is not committed; only these small excerpts are.
"""
import csv, hashlib, json, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
DATA = pathlib.Path(os.environ.get("ACME_DATA_DIR", ROOT / "Karim/data/raw/acme-data"))
OUT = pathlib.Path(__file__).resolve().parent / "fixtures"
CAPTURED = "2026-12-12T00:00:00+01:00"

def sha(rel):
    return "sha256:" + hashlib.sha256((DATA / rel).read_bytes()).hexdigest()

def ev_page(rel, source_type, page, bbox, method, excerpt, conf=None, observed=None):
    h = sha(rel)
    loc = {"kind": "page_box", "page": page, "bbox": bbox, "method": method}
    if conf is not None:
        loc["ocrConf"] = conf
    return {"id": f"ev:{h[7:19]}:p{page}:{bbox[0]:.4f},{bbox[1]:.4f}", "sourceType": source_type, "file": rel,
            "fileHash": h, "locator": loc, "excerpt": excerpt, "observedAt": observed,
            "capturedAt": CAPTURED, "origin": "source"}

def ev_row(rel, source_type, row, excerpt, sheet=None, column=None, observed=None):
    h = sha(rel)
    key = f"r{row}" + (f"@{sheet}" if sheet else "")
    return {"id": f"ev:{h[7:19]}:{key}", "sourceType": source_type, "file": rel, "fileHash": h,
            "locator": {"kind": "table_row", "sheet": sheet, "row": row, "column": column},
            "excerpt": excerpt, "observedAt": observed, "capturedAt": CAPTURED, "origin": "source"}

def claim(cid, subject, field, value, vtype, unit, milestone, quote, ev, method, verification="verified", meaning=None, model=None):
    return {"id": cid, "subject": subject, "field": field, "value": value, "valueType": vtype, "unit": unit,
            "milestone": milestone, "quote": quote, "evidenceIds": [e["id"] for e in ev],
            "extractedBy": {"method": method, "model": model, "promptVersion": None, "costUsd": None},
            "verification": verification, "meaning": meaning}

def csv_row(rel, key_cols, key_vals):
    with open(DATA / rel, newline="") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            if all(r[c] == v for c, v in zip(key_cols, key_vals)):
                return i, r
    raise SystemExit(f"row not found in {rel}: {key_vals}")

def dump(name, bundle):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
    print("wrote", OUT / name)

# ---------- 1. located examples (tracing acceptance) ----------
oc_dg = "suppliers/SUP-0019_Dongguan_Precision_Housings/order_confirmations/OA26999440_4500318960.pdf"
wz = "acme/receiving/PLT-HAM/20261209_WZ-261208-286.jpg"
sn = "acme/receiving/PLT-HAM/20261208_SN-261102-355.jpg"
e1 = ev_page(oc_dg, "pdf_text", 1, [0.5678, 0.1933, 0.5956, 0.2034], "pdf-text-layer", "6.46")
e2 = ev_page(wz, "scan_image", 1, [0.6118, 0.2876, 0.7229, 0.3113], "apple-vision-ocr", "8 000", 1.0)
e3 = ev_page(wz, "scan_image", 1, [0.6016, 0.2587, 0.6674, 0.2747], "apple-vision-ocr", "80:000", 1.0)
e4 = ev_page(sn, "scan_image", 1, [0.6077, 0.2615, 0.6674, 0.2763], "apple-vision-ocr", "24,000", 1.0)
dump("located-examples.json", {
    "evidence": [e1, e2, e3, e4],
    "claims": [
        claim("clm:po_line:4500318960/2:unit_price:oc", {"type": "po_line", "id": "4500318960/2"}, "unit_price", 6.46,
              "number", "CNY", None, "6.46", [e1], "deterministic",
              meaning="OC item 00020; the same price appears on item 00010, so locate inside the row of anchor 00020"),
        claim("clm:delivery_note:WZ-261208-286:quantity:handwritten", {"type": "delivery_note", "id": "WZ-261208-286"}, "quantity", 8000,
              "number", "pcs", None, "8 000", [e2], "llm", model="gpt-4.1-mini",
              meaning="handwritten correction; PO 4500318976/1 CMP-ECP-011 HV Warning Label Set; matches SAP 8,000"),
        claim("clm:delivery_note:WZ-261208-286:quantity:printed", {"type": "delivery_note", "id": "WZ-261208-286"}, "quantity", 80000,
              "number", "pcs", None, "80:000", [e3], "llm", verification="superseded", model="gpt-4.1-mini",
              meaning="printed value, crossed out on the note; OCR reads it as '80:000'"),
        claim("clm:delivery_note:SN-261102-355:quantity", {"type": "delivery_note", "id": "SN-261102-355"}, "quantity", 24000,
              "number", "pcs", None, "24,000", [e4], "ocr",
              meaning="under a red stamp; PO 4500318950/1 CMP-ECP-003 Guangzhou ProRotor"),
    ],
})

# ---------- 2. conflicts ----------
shp_rel = "acme/erp/open_shipments.csv"
row, r = csv_row(shp_rel, ["shipment_id"], ["SHP-2026-04234"])
s1 = ev_row(shp_rel, "csv", row, f"shipment_id={r['shipment_id']}; status={r['status']}; eta={r['eta']}; updated_at={r['updated_at']}; note={r['note']}",
            column="status", observed=r["updated_at"])
trk = "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx"
s2 = ev_row(trk, "xlsx", 2, "Shipment=SHP-2026-04234; ETA=2026-12-10; Status=in transit; Comment=RP: call terminal", sheet="Tracker", column="Status")
c_shp_a = claim("clm:shipment:SHP-2026-04234:status:erp", {"type": "shipment", "id": "SHP-2026-04234"}, "status", "arrived_port",
                "string", None, "port_eta", r["status"], [s1], "deterministic", verification="disputed",
                meaning="ERP shipment export, carrier-fed, timestamped 2026-12-11 15:00")
c_shp_b = claim("clm:shipment:SHP-2026-04234:status:tracker", {"type": "shipment", "id": "SHP-2026-04234"}, "status", "in_transit",
                "string", None, "port_eta", "in transit", [s2], "deterministic", verification="disputed",
                meaning="Raj's manual tracker v37; no observation timestamp")
po_rel = "acme/erp/purchase_orders_2025H2-2026.csv"
row, p = csv_row(po_rel, ["po_number", "po_line"], ["4500318980", "1"])
s3 = ev_row(po_rel, "csv", row, f"po_number={p['po_number']}; po_line={p['po_line']}; promised_date={p['promised_date']}; status={p['status']}; buyer={p['buyer']}", column="promised_date")
oc_hw = "suppliers/SUP-0010_Hwaseong_Electronics/order_confirmations/OA26312573_4500318980.pdf"
s4 = ev_page(oc_hw, "pdf_text", 1, [0.7988, 0.1613, 0.8718, 0.1714], "pdf-text-layer", "2027-02-01")
c_po_a = claim("clm:po_line:4500318980/1:date:sap", {"type": "po_line", "id": "4500318980/1"}, "date", p["promised_date"],
               "date", None, "promised", p["promised_date"], [s3], "deterministic", verification="disputed", meaning="SAP promised date")
c_po_b = claim("clm:po_line:4500318980/1:date:oc", {"type": "po_line", "id": "4500318980/1"}, "date", "2027-02-01",
               "date", None, "confirmed", "2027-02-01", [s4], "deterministic", verification="disputed",
               meaning="Hwaseong order confirmation OA26312573")
k1 = {"id": "cnf:shipment:SHP-2026-04234:status", "kind": "status", "subject": {"type": "shipment", "id": "SHP-2026-04234"},
      "field": "status", "claimIds": [c_shp_a["id"], c_shp_b["id"]], "status": "open", "selectedClaimId": None,
      "reason": "ERP export says arrived_port (2026-12-11 15:00); tracker v37 says in transit (no timestamp)",
      "evidenceIds": [s1["id"], s2["id"]]}
k2 = {"id": "cnf:po_line:4500318980/1:date", "kind": "date", "subject": {"type": "po_line", "id": "4500318980/1"},
      "field": "date", "claimIds": [c_po_a["id"], c_po_b["id"]], "status": "open", "selectedClaimId": None,
      "reason": "SAP promised 2027-01-25; supplier OC confirms 2027-02-01 (+7 days)",
      "evidenceIds": [s3["id"], s4["id"]]}
dump("conflicts.json", {"evidence": [s1, s2, s3, s4], "claims": [c_shp_a, c_shp_b, c_po_a, c_po_b], "conflicts": [k1, k2]})

# ---------- 3. example decisions (what Acme told us; for UI and history tests) ----------
dump("decisions.json", {"decisions": [
    {"id": "dec:cnf:shipment:SHP-2026-04234:status:1", "targetType": "conflict", "targetId": k1["id"], "decision": "select_claim",
     "selectedClaimId": c_shp_a["id"], "actor": "Raj Patel", "reason": "Raj by email, 11 Dec: \"the carrier is right\"; tracker is stale",
     "at": "2026-12-11T22:58:00+01:00", "evidenceIds": [s1["id"]]},
    {"id": "dec:cnf:po_line:4500318980/1:date:1", "targetType": "conflict", "targetId": k2["id"], "decision": "select_claim",
     "selectedClaimId": c_po_b["id"], "actor": "Felix Brunner", "reason": "Felix by email, 11 Dec: the OC is the current promise; SAP is stale",
     "at": "2026-12-11T22:58:00+01:00", "evidenceIds": [s4["id"]]},
]})

# ---------- 4. answer key: OC confirms a later date than SAP promised_date ----------
# Method (agreed with client-liaison, 12 Dec): OC item 000N0 -> po_line N, material must match,
# OC "Confirmed" column vs SAP promised_date; one OC PDF per PO. Result: exactly 3 lines.
KEY = [
    ("4500318980", "1", "suppliers/SUP-0010_Hwaseong_Electronics/order_confirmations/OA26312573_4500318980.pdf", "2027-02-01", [0.7988, 0.1613, 0.8718, 0.1714]),
    ("4500318726", "1", "suppliers/SUP-0011_Boise_Semi/order_confirmations/OA25451443_4500318726.pdf", "2026-01-19", [0.7988, 0.2028, 0.8718, 0.2167]),
    ("4500318822", "1", "suppliers/SUP-0028_Karton_Nowak/order_confirmations/OA26467474_4500318822.pdf", "2026-05-18", [0.7988, 0.1725, 0.8718, 0.1864]),
]
ev_k, cl_k, cf_k = [], [], []
for po_n, line, oc_rel, oc_date, box in KEY:
    row, p = csv_row(po_rel, ["po_number", "po_line"], [po_n, line])
    es = ev_row(po_rel, "csv", row, f"po_number={po_n}; po_line={line}; material_id={p['material_id']}; promised_date={p['promised_date']}; status={p['status']}", column="promised_date")
    eo = ev_page(oc_rel, "pdf_text", 1, box, "pdf-text-layer", oc_date)
    subj = {"type": "po_line", "id": f"{po_n}/{line}"}
    a = claim(f"clm:po_line:{po_n}/{line}:date:sap", subj, "date", p["promised_date"], "date", None, "promised", p["promised_date"], [es], "deterministic", verification="disputed", meaning=f"SAP promised date; PO status {p['status']}")
    b = claim(f"clm:po_line:{po_n}/{line}:date:oc", subj, "date", oc_date, "date", None, "confirmed", oc_date, [eo], "deterministic", verification="disputed", meaning="supplier OC 'Confirmed' column")
    ev_k += [es, eo]; cl_k += [a, b]
    cf_k.append({"id": f"cnf:po_line:{po_n}/{line}:date", "kind": "date", "subject": subj, "field": "date", "claimIds": [a["id"], b["id"]],
                 "status": "open", "selectedClaimId": None, "reason": f"SAP promised {p['promised_date']}; OC confirms {oc_date}", "evidenceIds": [es["id"], eo["id"]]})
dump("oc-later-than-sap.json", {"evidence": ev_k, "claims": cl_k, "conflicts": cf_k})
