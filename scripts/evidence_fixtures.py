"""Build the evidence-viewer fixture (checkpoint B) from local Acme files.

The fixture answers the four evidence routes of the design contract
(/api/evidence/{id}, /api/documents/{id}/file, /api/documents/{id}/rows, /api/messages/{id})
while checkpoint A's backend is not ready. The Vite dev server serves it when
EVIDENCE_FIXTURES points at the JSON this script writes (see frontend/dev/evidenceFixtures.ts).

The output holds Acme data, so it goes to .local/ (git-ignored) and is never committed.

    .venv/bin/python scripts/evidence_fixtures.py \
        --data Karim/data/raw/acme-data \
        --extraction Karim/data/derived/claims_extraction.json \
        --replies ../2KO-supplier-loop/.local/live-loop.sqlite \
        --out .local/evidence-fixtures.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

PO_CSV = "acme/erp/purchase_orders_2025H2-2026.csv"
TRACKER = "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx"
OC_PDF = "suppliers/SUP-0010_Hwaseong_Electronics/order_confirmations/OA26312573_4500318980.pdf"
SCAN = "acme/receiving/PLT-HAM/20261209_WZ-261208-286.jpg"
REPLY_ID = "1a269e036d26bb30"


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def doc_id(file: str) -> str:
    return "doc:" + hashlib.sha1(file.encode()).hexdigest()[:12]


def pdf_pages(path: Path) -> int | None:
    try:
        import pymupdf  # only to count pages for the fixture

        with pymupdf.open(path) as pdf:
            return pdf.page_count
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--extraction", required=True, type=Path)
    ap.add_argument("--replies", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    data = a.data.resolve()

    extraction = json.loads(a.extraction.read_text())
    ev_by_file: dict[str, list[dict]] = {}
    for e in extraction["evidence"]:
        ev_by_file.setdefault(e["file"], []).append(e)
    claims_by_ev: dict[str, list[dict]] = {}
    for c in extraction["claims"]:
        for eid in c["evidenceIds"]:
            claims_by_ev.setdefault(eid, []).append(c)

    documents: dict[str, dict] = {}
    evidence: dict[str, dict] = {}
    sheets: dict[str, dict] = {}
    messages: dict[str, dict] = {}

    def add_doc(file: str, kind: str, *, sha: str | None = None, pages: int | None = None, path: Path | None = None) -> str:
        p = path or data / file
        did = doc_id(file + (sha or ""))
        documents[did] = {
            "id": did,
            "path": file,
            "absPath": str(p),
            "kind": kind,
            "sha256": sha or (sha256(p) if p.exists() else None),
            "pages": pages if pages is not None else (pdf_pages(p) if kind == "pdf" and p.exists() else 1),
        }
        return did

    def add_page_ev(e: dict, did: str, *, as_id: str | None = None, **extra) -> None:
        same = [s for s in ev_by_file.get(e["file"], []) if s["id"] != e["id"]]
        rec = dict(e, **extra)
        if as_id:
            rec["id"] = as_id
        evidence[rec["id"]] = {
            "evidence": rec,
            "document": documents[did],
            "claims": claims_by_ev.get(e["id"], []),
            "siblings": [{"evidence": s, "claims": claims_by_ev.get(s["id"], [])} for s in same],
        }

    # 1. Hwaseong OC, page 1, box on 2027-02-01
    oc_doc = add_doc(OC_PDF, "pdf")
    oc_ev = next(e for e in ev_by_file[OC_PDF] if e["excerpt"] == "2027-02-01")
    add_page_ev(oc_ev, oc_doc)

    # 2. Scan WZ-261208-286: 8 000 verified, 80:000 superseded
    scan_doc = add_doc(SCAN, "image")
    scan_ev = next(e for e in ev_by_file[SCAN] if e["excerpt"] == "8 000")
    add_page_ev(scan_ev, scan_doc)

    # 3. SAP CSV row 557 (Excel numbering, header = row 1)
    with (data / PO_CSV).open(newline="") as fh:
        rows = list(csv.reader(fh))
    po_doc = add_doc(PO_CSV, "csv")
    sheets[po_doc] = {"": {"header": rows[0], "rows": rows[1:]}}
    po_row = 557
    po_cells = dict(zip(rows[0], rows[po_row - 1]))
    evidence["ev:70e0f18d3700:r557"] = {
        "evidence": {
            "id": "ev:70e0f18d3700:r557",
            "sourceType": "csv",
            "file": PO_CSV,
            "fileHash": documents[po_doc]["sha256"],
            "locator": {"kind": "table_row", "sheet": None, "row": po_row, "column": "promised_date"},
            "excerpt": "; ".join(f"{k}={po_cells[k]}" for k in ("po_number", "po_line", "material_id", "quantity", "promised_date", "status")),
            "observedAt": None,
            "capturedAt": "2026-12-12T10:50:54Z",
            "origin": "source",
        },
        "document": documents[po_doc],
        "claims": [
            {
                "id": "clm:po_line:4500318980/1:date:sap",
                "subject": {"type": "po_line", "id": "4500318980/1"},
                "field": "date",
                "value": po_cells["promised_date"],
                "valueType": "date",
                "unit": None,
                "milestone": "promised",
                "quote": po_cells["promised_date"],
                "evidenceIds": ["ev:70e0f18d3700:r557"],
                "extractedBy": {"method": "deterministic"},
                "verification": "disputed",
                "meaning": "SAP promised date",
            }
        ],
        "siblings": [],
    }

    # 4. Tracker XLSX, sheet Tracker, row 2, Status
    import openpyxl

    wb = openpyxl.load_workbook(data / TRACKER, read_only=True, data_only=True)
    tr_doc = add_doc(TRACKER, "xlsx")
    sheets[tr_doc] = {}
    for ws in wb.worksheets:
        vals = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
        sheets[tr_doc][ws.title] = {"header": vals[0] if vals else [], "rows": vals[1:]}
    tr = sheets[tr_doc]["Tracker"]
    tr_cells = dict(zip(tr["header"], tr["rows"][0]))
    evidence["ev:tracker:Tracker:r2"] = {
        "evidence": {
            "id": "ev:tracker:Tracker:r2",
            "sourceType": "xlsx",
            "file": TRACKER,
            "fileHash": documents[tr_doc]["sha256"],
            "locator": {"kind": "table_row", "sheet": "Tracker", "row": 2, "column": "Status"},
            "excerpt": f"Shipment={tr_cells['Shipment']}; Status={tr_cells['Status']}",
            "observedAt": None,
            "capturedAt": "2026-12-12T10:00:00Z",
            "origin": "source",
        },
        "document": documents[tr_doc],
        "claims": [
            {
                "id": f"clm:shipment:{tr_cells['Shipment']}:status:tracker",
                "subject": {"type": "shipment", "id": tr_cells["Shipment"]},
                "field": "status",
                "value": tr_cells["Status"],
                "valueType": "string",
                "unit": None,
                "milestone": None,
                "quote": tr_cells["Status"],
                "evidenceIds": ["ev:tracker:Tracker:r2"],
                "extractedBy": {"method": "deterministic"},
                "verification": "disputed",
                "meaning": "Raj's tracker status (ERP: in_delivery)",
            }
        ],
        "siblings": [],
    }

    # 5. Email span from the saved Hwaseong reply (supplier loop's SQLite copy)
    if a.replies and a.replies.exists():
        con = sqlite3.connect(a.replies)
        con.row_factory = sqlite3.Row
        r = con.execute("select * from loop_replies where message_id = ?", (REPLY_ID,)).fetchone()
        if r:
            messages[REPLY_ID] = {
                "id": REPLY_ID,
                "from": r["sender"],
                "to": "Felix Brunner <felix.brunner@acme.example>",
                "date": r["received_at"],
                "subject": r["subject"],
                "body": r["body"],
            }
            for e in json.loads(r["evidence_json"]):
                claims = [c for c in json.loads(r["claims_json"]) if e["id"] in c["evidenceIds"]]
                evidence[e["id"]] = {"evidence": e, "document": None, "claims": claims, "siblings": []}
            # Hard state: a quote the message does not contain
            evidence["fx:quote-not-found"] = {
                "evidence": dict(
                    evidence["ev:4fea8b517b29:m14-127"]["evidence"],
                    id="fx:quote-not-found",
                    excerpt="We can ship 19,500 pcs on 30 January 2027.",
                ),
                "document": None,
                "claims": [],
                "siblings": [],
            }

    # Hard state: the file is no longer on disk
    miss_doc = add_doc("acme/receiving/PLT-HAM/20261209_WZ-261208-999.jpg", "image", sha=scan_ev["fileHash"])
    evidence["fx:file-missing"] = dict(evidence[scan_ev["id"]], document=documents[miss_doc])
    evidence["fx:file-missing"]["evidence"] = dict(scan_ev, id="fx:file-missing", file=documents[miss_doc]["path"])

    # Hard state: the file changed after a sync (stored hash differs from the file on disk)
    stale_doc = add_doc(OC_PDF, "pdf", sha="sha256:" + "1" * 64)
    add_page_ev(oc_ev, stale_doc, as_id="fx:hash-changed", fileHash="sha256:" + "1" * 64)

    # Hard state: a 300-row sheet, lit near the end (synthetic values)
    long_doc = "doc:synthetic-300"
    documents[long_doc] = {"id": long_doc, "path": "synthetic/long_sheet.csv", "absPath": "", "kind": "csv", "sha256": "sha256:synthetic", "pages": 1}
    header = ["po_number", "po_line", "material_id", "quantity", "promised_date", "status", "note"]
    sheets[long_doc] = {
        "": {
            "header": header,
            "rows": [[f"45009{i:05d}", "1", f"CMP-TST-{i % 17:03d}", str(1000 + i * 10), f"2027-0{1 + i % 9}-{1 + i % 28:02d}", "open", ""] for i in range(299)],
        }
    }
    evidence["fx:long-sheet"] = {
        "evidence": {
            "id": "fx:long-sheet",
            "sourceType": "csv",
            "file": "synthetic/long_sheet.csv",
            "fileHash": "sha256:synthetic",
            "locator": {"kind": "table_row", "sheet": None, "row": 287, "column": "quantity"},
            "excerpt": "synthetic row 287",
            "observedAt": None,
            "capturedAt": "2026-12-12T12:00:00Z",
            "origin": "replay_fixture",
        },
        "document": documents[long_doc],
        "claims": [],
        "siblings": [],
    }

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"evidence": evidence, "documents": documents, "sheets": sheets, "messages": messages}, ensure_ascii=False))
    print(f"wrote {a.out}: {len(evidence)} evidence, {len(documents)} documents, {len(messages)} messages")
    for k in evidence:
        print("  ", k)


if __name__ == "__main__":
    main()
