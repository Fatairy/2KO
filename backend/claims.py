"""Checkpoint A: load documents, evidence and claims into SQLite (contracts/core shapes).

Two sources:
1. The extractor's output (claims_extraction.json): page_box evidence on PDFs and scans,
   plus the claims that cite it. Loaded as is; the extractor is never rerun here.
2. Every table row Omar's import reads (SAP CSVs, master data, supplier CSVs, the W51 plan,
   the shipment tracker): one table_row evidence per row, plus deterministic claims.
   Row numbers count as a spreadsheet shows them: header = row 1.

Each file becomes a document: id 'doc:' + first 12 hex of its sha256.

    ACME_DATA_DIR=... python -m backend.claims load [--db PATH] [--extraction FILE]
    ACME_DATA_DIR=... python -m backend.claims export --out FILE [--subject po_line:4500318980/1 ...]

The load is idempotent: ids are deterministic and rows are upserted. A changed file gets a
new document and new evidence ids (both carry its hash); its claims are relinked.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterator

from .db import connect, get_meta, set_meta, write_txn

ROOT = Path(__file__).resolve().parent.parent
PLAN_FILE_DEFAULT = "acme/context/weekly_plan_2026-W51.xlsx"
TRACKER_FILE = "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx"

KIND_BY_EXT = {".pdf": "pdf", ".jpg": "image", ".jpeg": "image", ".png": "image", ".csv": "csv", ".xlsx": "xlsx"}
SOURCE_TYPE_BY_KIND = {"csv": "csv", "xlsx": "xlsx", "email": "email"}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def default_data_dir() -> Path | None:
    env = os.environ.get("ACME_DATA_DIR")
    for cand in ([Path(env)] if env else []) + [ROOT / "Karim/data/raw/acme-data", ROOT / "acme-data"]:
        if (cand / "acme").is_dir():
            return cand
    return None


def default_extraction() -> Path:
    """CLAIMS_EXTRACTION, else where the extractor writes (.local/derived), else the team's earlier copy."""
    if os.environ.get("CLAIMS_EXTRACTION"):
        return Path(os.environ["CLAIMS_EXTRACTION"])
    for cand in (ROOT / ".local/derived/claims_extraction.json", ROOT / "Karim/data/derived/claims_extraction.json"):
        if cand.exists():
            return cand
    return ROOT / ".local/derived/claims_extraction.json"


# ---------------------------------------------------------------- documents


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def doc_id_for(sha_hex: str) -> str:
    return "doc:" + sha_hex[:12]


def kind_of(path: str) -> str:
    kind = KIND_BY_EXT.get(Path(path).suffix.lower())
    if kind is None:
        raise ValueError(f"unsupported document type: {path}")
    return kind


def page_count(path: Path, kind: str) -> int | None:
    if kind == "pdf":
        try:
            from pypdf import PdfReader
        except ImportError:  # optional dependency: pages stay unknown
            return None
        try:
            return len(PdfReader(str(path)).pages)
        except Exception:
            return None
    if kind == "xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            return len(wb.sheetnames)
        finally:
            wb.close()
    return 1


def resolve_in(data_dir: Path, rel: str) -> Path | None:
    """The absolute path of rel, or None when it would leave data_dir."""
    root = Path(data_dir).resolve()
    try:
        full = (root / rel).resolve()
    except (OSError, ValueError):
        return None
    return full if full.is_relative_to(root) else None


class Documents:
    """Creates document rows; hashes each file at most once per load."""

    def __init__(self, conn: sqlite3.Connection, data_dir: Path, loaded_at: str):
        self.conn, self.data_dir, self.loaded_at = conn, Path(data_dir), loaded_at
        self.current: dict[str, str] = {}  # rel -> current sha
        self.pages: dict[str, int | None] = {}
        self.created: dict[str, int] = {}

    def current_sha(self, rel: str) -> str:
        if rel not in self.current:
            self.current[rel] = sha256_file(self.data_dir / rel)
        return self.current[rel]

    def ensure(self, rel: str, sha_hex: str | None = None) -> str:
        """Document id for rel at hash sha_hex (default: the file's current hash)."""
        sha_hex = sha_hex or self.current_sha(rel)
        did = doc_id_for(sha_hex)
        if self.conn.execute("SELECT 1 FROM documents WHERE id = ?", (did,)).fetchone() is None:
            path = self.data_dir / rel
            kind = kind_of(rel)
            if rel not in self.pages:
                self.pages[rel] = page_count(path, kind) if path.exists() else None
            self.conn.execute(
                "INSERT INTO documents(id, path, kind, sha256, pages, size, loaded_at) VALUES (?,?,?,?,?,?,?)",
                (did, rel, kind, sha_hex, self.pages[rel], path.stat().st_size if path.exists() else None, self.loaded_at),
            )
            self.created[kind] = self.created.get(kind, 0) + 1
        return did


def ensure_document(conn: sqlite3.Connection, data_dir: Path, rel: str) -> str:
    return Documents(conn, data_dir, now_iso()).ensure(rel)


# ---------------------------------------------------------------- generic table reading (also used by the rows endpoint)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(timespec="minutes") if (value.hour or value.minute) else value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_table(path: Path, sheet: str | None = None) -> Iterator[tuple[str | None, int, list[str], list[str]]]:
    """Yield (sheet, row number, header, cells) for every non-empty data row.

    CSV: header is row 1, row number is the line the record ends on (csv line_num).
    XLSX: per sheet, the header is the first of the top 10 rows with the most filled cells
    (title rows above it are skipped); row numbers are the sheet's own.
    """
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            header = next(reader, None) or []
            for cells in reader:
                if any(c.strip() for c in cells):
                    yield None, reader.line_num, header, [c.strip() for c in cells]
        return
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        names = [sheet] if sheet else wb.sheetnames
        for name in names:
            if name not in wb.sheetnames:
                raise KeyError(name)
            rows = [[_cell(c) for c in r] for r in wb[name].iter_rows(values_only=True)]
            if not rows:
                continue
            top = rows[:10]
            best = max(sum(1 for c in r if c) for r in top)
            h = next(i for i, r in enumerate(top) if sum(1 for c in r if c) == best)
            header = rows[h]
            for i, cells in enumerate(rows[h + 1:], start=h + 2):
                if any(cells):
                    yield name, i, header, cells
    finally:
        wb.close()


def header_of(path: Path, sheet: str | None) -> tuple[int, list[str]]:
    """(header row number, header cells) of a CSV or one sheet."""
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            return 1, next(csv.reader(handle), [])
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        rows = [[_cell(c) for c in r] for r in wb[sheet].iter_rows(values_only=True, max_row=10)]
    finally:
        wb.close()
    if not rows:
        return 1, []
    best = max(sum(1 for c in r if c) for r in rows)
    h = next(i for i, r in enumerate(rows) if sum(1 for c in r if c) == best)
    return h + 1, rows[h]


# ---------------------------------------------------------------- table claims


def _num(text: str) -> int | float | None:
    try:
        n = float(text.replace(",", "")) if text else None
    except ValueError:
        return None
    if n is None:
        return None
    return int(n) if n.is_integer() else n


def _status(text: str) -> str:
    return text.strip().lower().replace(" ", "_")


class _Row(dict):
    """A table row by header; a column the file lacks reads as blank."""

    def __missing__(self, key: str) -> str:
        return ""


Spec = tuple  # (subject_type, subject_id, field, value, value_type, unit, milestone, quote, tag, meaning)


def _po_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    if not r["po_number"] or not r["po_line"].isdigit():
        return []
    sid = f"{r['po_number']}/{int(r['po_line'])}"
    s: list[Spec] = [
        ("po_line", sid, "quantity", _num(r["quantity"]), "number", "pcs", None, r["quantity"], "sap", "SAP order quantity"),
        ("po_line", sid, "unit_price", _num(r["unit_price"]), "number", r.get("currency") or None, None, r["unit_price"], "sap", "SAP net price"),
        ("po_line", sid, "date", r["promised_date"] or None, "date", None, "promised", r["promised_date"], "sap", "SAP promised date"),
        ("po_line", sid, "date", r["requested_date"] or None, "date", None, "requested", r["requested_date"], "sap-requested", "SAP requested date"),
        ("po_line", sid, "status", r["status"], "string", None, None, r["status"], "sap", "SAP line status"),
        ("po_line", sid, "material", r["material_id"], "string", None, None, r["material_id"], "sap", None),
        ("po_line", sid, "supplier", r["supplier_id"], "string", None, None, r["supplier_id"], "sap", None),
        ("po_line", sid, "order_date", r["order_date"] or None, "date", None, None, r["order_date"], "sap", None),
        ("po_line", sid, "incoterm", r.get("incoterm") or None, "string", None, None, r.get("incoterm"), "sap", None),
    ]
    if r.get("actual_delivery_date"):
        s.append(("po_line", sid, "date", r["actual_delivery_date"], "date", None, "received", r["actual_delivery_date"], "sap-actual", "SAP actual delivery date"))
    return s


def _gr_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    gid = r["gr_number"]
    s: list[Spec] = [
        ("goods_receipt", gid, "received_qty", _num(r["qty_received"]), "number", "pcs", None, r["qty_received"], "sap", None),
        ("goods_receipt", gid, "date", r["gr_date"], "date", None, "received", r["gr_date"], "sap", "goods receipt posting date"),
        ("goods_receipt", gid, "material", r["material_id"], "string", None, None, r["material_id"], "sap", None),
    ]
    if r.get("po_number"):
        po = f"{r['po_number']}/{int(r['po_line'])}" if r["po_line"].isdigit() else r["po_number"]
        s.append(("goods_receipt", gid, "po_line", po, "string", None, None, r["po_number"], "sap", None))
        s.append(("po_line", po, "received_qty", _num(r["qty_received"]), "number", "pcs", "received", r["qty_received"], f"gr-{gid}",
                  f"goods receipt {gid} on {r['gr_date']}"))
    if r.get("delivery_note"):
        s.append(("goods_receipt", gid, "delivery_note", r["delivery_note"], "string", None, None, r["delivery_note"], "sap", None))
    if r.get("remark"):
        s.append(("goods_receipt", gid, "remark", r["remark"], "string", None, None, r["remark"], "sap", None))
    return s


def _stock_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    bid = f"{r['site']}:{r['material_id']}:{r['batch']}"
    return [("batch", bid, "quantity", _num(r["quantity"]), "number", "pcs", None, r["quantity"], "sap",
             f"ERP book stock on {r['snapshot_date']}")]


def _shipment_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    sid = r["shipment_id"]
    return [
        ("shipment", sid, "status", r["status"], "string", None, "port_eta", r["status"], "erp", f"ERP shipment export, updated {r['updated_at']}"),
        ("shipment", sid, "date", r["eta"] or None, "date", None, "port_eta", r["eta"], "erp", "ERP ETA"),
        ("shipment", sid, "date", r["etd"] or None, "date", None, "dispatch", r["etd"], "erp-etd", "ERP ETD"),
        ("shipment", sid, "reference", r["reference"], "string", None, None, r["reference"], "erp", None),
        ("shipment", sid, "po_numbers", r["po_numbers"], "string", None, None, r["po_numbers"], "erp", None),
    ]


def _tracker_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    sid = r.get("Shipment")
    if not sid:
        return []
    return [
        ("shipment", sid, "status", _status(r["Status"]) if r.get("Status") else None, "string", None, "port_eta", r.get("Status"), "tracker",
         "manual tracker v37; no observation timestamp"),
        ("shipment", sid, "date", r.get("ETA") or None, "date", None, "port_eta", r.get("ETA"), "tracker", "tracker ETA"),
        ("shipment", sid, "date", r.get("ETD") or None, "date", None, "dispatch", r.get("ETD"), "tracker-etd", "tracker ETD"),
        ("shipment", sid, "reference", r.get("Container/AWB") or None, "string", None, None, r.get("Container/AWB"), "tracker", None),
    ]


def _product_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    pid = r["product_id"]
    return [
        ("material", pid, "plan_weekly_units", _num(r["plan_weekly_units"]), "number", "pcs", None, r["plan_weekly_units"], "master", None),
        ("material", pid, "plants", r["plants"], "string", None, None, r["plants"], "master", None),
    ]


def _bom_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    return [("material", r["parent_id"], f"bom_qty:{r['child_id']}", _num(r["qty_per"]), "number", "pcs", None, r["qty_per"], "master",
             f"valid {r['valid_from']} to {r['valid_to']}")]


def _component_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    cid = r["component_id"]
    s = [("material", cid, "description", r["description"], "string", None, None, r["description"], "master", None)]
    if r.get("drawing_rev"):
        s.append(("material", cid, "drawing_revision", r["drawing_rev"], "string", None, None, r["drawing_rev"], "master", None))
    return s


def _plan_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    sheet = ctx["sheet"]
    if sheet == "Plan" and r.get("Product"):
        p = r["Product"]
        return [
            ("material", p, "pumps_per_day", _num(r.get("Pumps per day", "")), "number", "pcs", None, r.get("Pumps per day"), "w51", "W51 plan"),
            ("material", p, "pumps_per_week", _num(r.get("Pumps per week", "")), "number", "pcs", None, r.get("Pumps per week"), "w51", "W51 plan"),
        ]
    if sheet == "Parts" and r.get("Part"):
        p = r["Part"]
        return [
            ("material", p, "use_per_day", _num(r.get("Use per day", "")), "number", "pcs", None, r.get("Use per day"), "w51", "W51 plan"),
            ("material", p, "stock_qty", _num(r.get("ERP stock", "")), "number", "pcs", None, r.get("ERP stock"), "w51", "ERP stock in the W51 plan, not counted"),
            ("material", p, "due_by_friday", _num(r.get("Due by Friday", "")), "number", "pcs", None, r.get("Due by Friday"), "w51", None),
            ("material", p, "status", r.get("Status") or None, "string", None, None, r.get("Status"), "w51", "W51 plan part status"),
        ]
    if sheet == "Inbound" and r.get("Reference"):
        ref = r["Reference"]
        sid = ctx["shipment_by_ref"].get(ref, ref)
        return [
            ("shipment", sid, "quantity", _num(r.get("Quantity", "")), "number", "pcs", None, r.get("Quantity"), "w51", f"W51 inbound {r.get('Part')}"),
            ("shipment", sid, "date", r.get("ETA") or None, "date", None, "port_eta", r.get("ETA"), "w51", "W51 inbound ETA"),
            ("shipment", sid, "status", _status(r["Status"]) if r.get("Status") else None, "string", None, "port_eta", r.get("Status"), "w51", "W51 inbound status"),
        ]
    return []


def _profile_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    sid = r["supplier_id"]
    return [
        ("supplier", sid, f, r.get(col) or None, "string", None, None, r.get(col), "profile", None)
        for f, col in [("name", "name"), ("contact_name", "contact_name"), ("contact_email", "contact_email"),
                       ("payment_terms", "payment_terms"), ("incoterm", "incoterm"), ("currency", "currency")]
        if r.get(col)
    ]


def _supplier_component_claims(r: dict[str, str], ctx: dict) -> list[Spec]:
    cid, sup = r["component_id"], ctx["supplier_id"]
    s = [
        ("material", cid, "unit_price", _num(r.get("unit_price", "")), "number", r.get("currency") or None, None, r.get("unit_price"), sup, f"{sup} catalogue price"),
        ("material", cid, "lead_time_days", _num(r.get("lead_time_days", "")), "number", "days", None, r.get("lead_time_days"), sup, None),
        ("material", cid, "moq", _num(r.get("moq", "")), "number", "pcs", None, r.get("moq"), sup, None),
    ]
    if r.get("note"):
        s.append(("material", cid, "supplier_note", r["note"], "string", None, None, r["note"], sup, f"{sup} component note"))
    return s


TABLE_SOURCES: list[tuple[str, Callable[[dict, dict], list[Spec]]]] = [
    ("acme/erp/purchase_orders_2025H2-2026.csv", _po_claims),
    ("acme/erp/goods_receipts.csv", _gr_claims),
    ("acme/erp/stock_snapshot.csv", _stock_claims),
    ("acme/erp/open_shipments.csv", _shipment_claims),
    ("acme/master/products.csv", _product_claims),
    ("acme/master/bom.csv", _bom_claims),
    ("acme/master/components.csv", _component_claims),
    (TRACKER_FILE, _tracker_claims),
]


def table_sources(data_dir: Path, plan_file: str) -> list[tuple[str, Callable, dict]]:
    out = [(rel, fn, {}) for rel, fn in TABLE_SOURCES]
    out.append((plan_file, _plan_claims, {}))
    for folder in sorted((data_dir / "suppliers").glob("SUP-*")):
        sup = folder.name[:8]
        out.append(((folder / "profile.csv").relative_to(data_dir).as_posix(), _profile_claims, {}))
        out.append(((folder / "components.csv").relative_to(data_dir).as_posix(), _supplier_component_claims, {"supplier_id": sup}))
    return [(rel, fn, ctx) for rel, fn, ctx in out if (data_dir / rel).exists()]


# ---------------------------------------------------------------- writers


def table_locator_key(row: int, sheet: str | None) -> str:
    return f"r{row}" + (f"@{sheet}" if sheet else "")


def _upsert_evidence(conn: sqlite3.Connection, ev: dict[str, Any], document_id: str, locator_str: str) -> None:
    conn.execute(
        "INSERT INTO evidence(id, case_id, source_type, locator, excerpt, observed_at, origin, captured_at, document_id, locator_json) "
        "VALUES (?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET source_type=excluded.source_type, locator=excluded.locator, excerpt=excluded.excerpt, "
        "observed_at=excluded.observed_at, document_id=excluded.document_id, locator_json=excluded.locator_json",
        (ev["id"], None, ev["sourceType"], locator_str, ev["excerpt"], ev.get("observedAt"), ev["origin"], ev["capturedAt"],
         document_id, json.dumps(ev["locator"], sort_keys=True)),
    )


def source_column(row: dict[str, str], field: str, milestone: str | None, tag: str, quote: str | None) -> str | None:
    """The header of the cell a table claim was read from: the cell holding the quote,
    tie-broken by the milestone, the field and the source tag (promised -> promised_date)."""
    if not quote:
        return None
    cands = [h for h, v in row.items() if v == quote]
    if len(cands) <= 1:
        return cands[0] if cands else None
    hints = [milestone or "", field, *field.split("_"), *tag.split("-")[1:]]
    for hint in hints:
        hit = [h for h in cands if hint and hint.lower() in h.lower()]
        if len(hit) == 1:
            return hit[0]
    return cands[0]


def _upsert_claim(conn: sqlite3.Connection, c: dict[str, Any], document_id: str | None, loaded_at: str,
                  column: str | None = None) -> None:
    conn.execute(
        "INSERT INTO claims(id, subject_type, subject_id, field, value_json, value_type, unit, milestone, quote, extracted_by_json, "
        "verification, meaning, document_id, loaded_at, source_column) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET subject_type=excluded.subject_type, subject_id=excluded.subject_id, field=excluded.field, "
        "value_json=excluded.value_json, value_type=excluded.value_type, unit=excluded.unit, milestone=excluded.milestone, "
        "quote=excluded.quote, extracted_by_json=excluded.extracted_by_json, verification=excluded.verification, "
        "meaning=excluded.meaning, document_id=excluded.document_id, loaded_at=excluded.loaded_at, source_column=excluded.source_column",
        (c["id"], c["subject"]["type"], c["subject"]["id"], c["field"], json.dumps(c["value"]), c["valueType"], c["unit"],
         c["milestone"], c["quote"], json.dumps(c["extractedBy"], sort_keys=True), c["verification"], c["meaning"],
         document_id, loaded_at, column),
    )
    conn.execute("DELETE FROM claim_evidence WHERE claim_id = ?", (c["id"],))
    conn.executemany(
        "INSERT OR IGNORE INTO claim_evidence(claim_id, evidence_id, position) VALUES (?,?,?)",
        [(c["id"], eid, i) for i, eid in enumerate(c["evidenceIds"])],
    )


def page_locator_str(file: str, loc: dict[str, Any]) -> str:
    return f"{file}#p{loc['page']}:" + ",".join(f"{v:.4f}" for v in loc["bbox"])


def load_extraction(conn: sqlite3.Connection, docs: Documents, extraction: dict[str, Any], stats: dict) -> None:
    doc_of_ev: dict[str, str] = {}
    present = [ev for ev in extraction["evidence"] if (docs.data_dir / ev["file"]).is_file()]
    if not present:  # the extraction belongs to another data folder: load nothing from it
        stats["extraction_skipped"] = "none of its files are in this data folder"
        return
    stats["extraction_missing_files"] = len({ev["file"] for ev in extraction["evidence"]} - {ev["file"] for ev in present})
    for ev in present:
        rel = ev["file"]
        sha_hex = ev["fileHash"].split(":", 1)[1]
        if (docs.data_dir / rel).exists() and docs.current_sha(rel) != sha_hex:
            stats["stale_extraction_files"].add(rel)
        did = docs.ensure(rel, sha_hex)
        doc_of_ev[ev["id"]] = did
        _upsert_evidence(conn, ev, did, page_locator_str(rel, ev["locator"]))
        stats["evidence"][ev["locator"]["kind"]] = stats["evidence"].get(ev["locator"]["kind"], 0) + 1
    for c in extraction["claims"]:
        if any(e not in doc_of_ev for e in c["evidenceIds"]):
            continue  # its source file is not here
        did = doc_of_ev.get(c["evidenceIds"][0]) if c["evidenceIds"] else None
        _upsert_claim(conn, c, did, docs.loaded_at)
        stats["claims"]["extraction"] = stats["claims"].get("extraction", 0) + 1


def load_tables(conn: sqlite3.Connection, docs: Documents, plan_file: str, stats: dict) -> None:
    data_dir = docs.data_dir
    shipment_by_ref: dict[str, str] = {}
    ship = data_dir / "acme/erp/open_shipments.csv"
    if ship.exists():
        for _, _, header, cells in read_table(ship):
            r = dict(zip(header, cells))
            shipment_by_ref[r.get("reference", "")] = r.get("shipment_id", "")
    captured = docs.loaded_at
    for rel, fn, ctx in table_sources(data_dir, plan_file):
        did = docs.ensure(rel)
        sha_hex = docs.current_sha(rel)
        kind = kind_of(rel)
        seen: set[str] = set()
        for sheet, row, header, cells in read_table(data_dir / rel):
            r = _Row({h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header) if h})
            ev_id = f"ev:{sha_hex[:12]}:{table_locator_key(row, sheet)}"
            ev = {
                "id": ev_id, "sourceType": SOURCE_TYPE_BY_KIND[kind],
                "locator": {"kind": "table_row", "sheet": sheet, "row": row, "column": None},
                "excerpt": "; ".join(f"{h}={v}" for h, v in r.items() if v),
                "observedAt": r.get("updated_at") or None, "capturedAt": captured, "origin": "source",
            }
            _upsert_evidence(conn, ev, did, f"{rel}:{sheet}!{row}" if sheet else f"{rel}:{row}")
            stats["evidence"]["table_row"] = stats["evidence"].get("table_row", 0) + 1
            for spec in fn(r, {**ctx, "sheet": sheet, "shipment_by_ref": shipment_by_ref}):
                stype, sid, field, value, vtype, unit, milestone, quote, tag, meaning = spec
                if value is None or value == "":
                    continue
                cid = f"clm:{stype}:{sid}:{field}:{tag}"
                if cid in seen:  # a second row about the same fact: keep both, tell them apart by row
                    cid = f"{cid}-r{row}"
                seen.add(cid)
                _upsert_claim(conn, {
                    "id": cid, "subject": {"type": stype, "id": sid}, "field": field, "value": value, "valueType": vtype,
                    "unit": unit, "milestone": milestone, "quote": quote or None, "evidenceIds": [ev_id],
                    "extractedBy": {"method": "deterministic", "model": None, "promptVersion": None, "costUsd": None},
                    "verification": "verified", "meaning": meaning,
                }, did, captured, source_column(r, field, milestone, tag, quote))
                stats["claims"]["table_row"] = stats["claims"].get("table_row", 0) + 1


def load_all(conn: sqlite3.Connection, data_dir: Path, *, extraction_path: Path | None = None,
             plan_file: str = PLAN_FILE_DEFAULT) -> dict[str, Any]:
    """Load the extractor output (when present) and every table row. One transaction."""
    data_dir = Path(data_dir)
    loaded_at = now_iso()
    stats: dict[str, Any] = {"evidence": {}, "claims": {}, "stale_extraction_files": set()}
    extraction = None
    if extraction_path and Path(extraction_path).exists():
        extraction = json.loads(Path(extraction_path).read_text(encoding="utf-8"))
    with write_txn(conn):
        docs = Documents(conn, data_dir, loaded_at)
        if extraction is not None:
            load_extraction(conn, docs, extraction, stats)
        load_tables(conn, docs, plan_file, stats)
        set_meta(conn, "claims_loaded_at", loaded_at)
    stats["documents_created"] = docs.created
    stats["documents"] = dict(conn.execute("SELECT kind, COUNT(*) FROM documents GROUP BY kind").fetchall())
    stats["stale_extraction_files"] = sorted(stats["stale_extraction_files"])
    stats["extraction"] = str(extraction_path) if extraction is not None else None
    return stats


def refresh(conn: sqlite3.Connection, data_dir: str | Path, *, plan_file: str = PLAN_FILE_DEFAULT,
            extraction_path: Path | None = None) -> dict[str, Any] | None:
    """Refresh step: reload when a source file or the extractor output changed. None when unchanged."""
    data_dir = Path(data_dir)
    extraction_path = extraction_path or default_extraction()
    parts = []
    for rel, _, _ in table_sources(data_dir, plan_file):
        st = (data_dir / rel).stat()
        parts.append(f"{rel}|{st.st_size}|{st.st_mtime_ns}")
    if extraction_path.exists():
        st = extraction_path.stat()
        parts.append(f"{extraction_path}|{st.st_size}|{st.st_mtime_ns}")
    key = hashlib.sha256("\n".join(parts).encode()).hexdigest()
    if get_meta(conn, "claims_source_key") == key:
        return None
    stats = load_all(conn, data_dir, extraction_path=extraction_path, plan_file=plan_file)
    with write_txn(conn):
        set_meta(conn, "claims_source_key", key)
    return stats


# ---------------------------------------------------------------- reading back (contract shapes)


def evidence_dict(row: sqlite3.Row, doc: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"], "sourceType": row["source_type"], "file": doc["path"], "fileHash": "sha256:" + doc["sha256"],
        "locator": json.loads(row["locator_json"]), "excerpt": row["excerpt"], "observedAt": row["observed_at"],
        "capturedAt": row["captured_at"], "origin": row["origin"],
    }


def claim_dict(row: sqlite3.Row, evidence_ids: list[str]) -> dict[str, Any]:
    return {
        "id": row["id"], "subject": {"type": row["subject_type"], "id": row["subject_id"]}, "field": row["field"],
        "value": json.loads(row["value_json"]), "valueType": row["value_type"], "unit": row["unit"],
        "milestone": row["milestone"], "quote": row["quote"], "evidenceIds": evidence_ids,
        "extractedBy": json.loads(row["extracted_by_json"]), "verification": row["verification"], "meaning": row["meaning"],
    }


def claims_bundle(conn: sqlite3.Connection, subject_type: str | None = None, subject_id: str | None = None) -> dict[str, Any]:
    where, args = [], []
    if subject_type:
        where.append("subject_type = ?"); args.append(subject_type)
    if subject_id:
        where.append("subject_id = ?"); args.append(subject_id)
    sql = "SELECT * FROM claims" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id"
    rows = conn.execute(sql, args).fetchall()
    links: dict[str, list[str]] = {}
    ids = [r["id"] for r in rows]
    for chunk in range(0, len(ids), 500):
        part = ids[chunk:chunk + 500]
        for l in conn.execute(
            f"SELECT claim_id, evidence_id FROM claim_evidence WHERE claim_id IN ({','.join('?' * len(part))}) ORDER BY claim_id, position", part
        ):
            links.setdefault(l["claim_id"], []).append(l["evidence_id"])
    claims = [claim_dict(r, links.get(r["id"], [])) for r in rows]
    columns = {r["id"]: r["source_column"] for r in rows if r["source_column"]}
    ev_ids = sorted({e for c in claims for e in c["evidenceIds"]})
    evidence = []
    for chunk in range(0, len(ev_ids), 500):
        part = ev_ids[chunk:chunk + 500]
        for r in conn.execute(
            "SELECT e.*, d.path AS d_path, d.sha256 AS d_sha256 FROM evidence e JOIN documents d ON d.id = e.document_id "
            f"WHERE e.id IN ({','.join('?' * len(part))}) ORDER BY e.id", part
        ):
            evidence.append(evidence_dict(r, {"path": r["d_path"], "sha256": r["d_sha256"]}))
    return {"claims": claims, "evidence": evidence, "claimColumns": columns}


# ---------------------------------------------------------------- messages


def store_message(conn: sqlite3.Connection, *, message_id: str, source: str, sender: str, recipient: str | None,
                  date: str | None, subject: str | None, body: str, thread_id: str | None = None) -> str:
    """Copy a message the reply path read into SQLite (no own transaction). Returns its document id."""
    sha_hex = hashlib.sha256(json.dumps([message_id, sender, recipient, date, subject, body]).encode("utf-8")).hexdigest()
    did = doc_id_for(sha_hex)
    at = now_iso()
    conn.execute(
        "INSERT OR IGNORE INTO documents(id, path, kind, sha256, pages, size, loaded_at) VALUES (?,?,?,?,?,?,?)",
        (did, f"{source}:{message_id}" if source == "gmail" else message_id, "email", sha_hex, 1, len(body.encode("utf-8")), at),
    )
    conn.execute(
        "INSERT INTO messages(id, thread_id, source, from_addr, to_addr, date, subject, body, document_id, captured_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
        (message_id, thread_id, source, sender, recipient, date, subject, body, did, at),
    )
    return did


# ---------------------------------------------------------------- CLI


def _db_path(arg: str | None) -> str:
    if arg:
        return arg
    mode = os.environ.get("APP_MODE", "live")
    return os.environ.get("APP_DB_PATH", str(ROOT / ".local" / f"{mode}.sqlite"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.claims", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    lo = sub.add_parser("load", help="load documents, evidence and claims")
    lo.add_argument("--db"); lo.add_argument("--extraction"); lo.add_argument("--data-dir")
    lo.add_argument("--plan-file", default=os.environ.get("ACME_PLAN_FILE", PLAN_FILE_DEFAULT))
    ex = sub.add_parser("export", help="write a contracts/core bundle (evidence + claims)")
    ex.add_argument("--db"); ex.add_argument("--out", required=True)
    ex.add_argument("--subject", action="append", default=[], help="type:id, repeatable; default: everything")
    args = ap.parse_args(argv)
    conn = connect(_db_path(args.db))
    if args.cmd == "load":
        data_dir = Path(args.data_dir) if args.data_dir else default_data_dir()
        if data_dir is None:
            print("set ACME_DATA_DIR to the acme-data folder", file=sys.stderr)
            return 2
        extraction = Path(args.extraction) if args.extraction else default_extraction()
        stats = load_all(conn, data_dir, extraction_path=extraction, plan_file=args.plan_file)
        print(json.dumps(stats, indent=2, sort_keys=True))
        return 0
    bundle: dict[str, list] = {"evidence": [], "claims": []}
    if not args.subject:
        bundle = claims_bundle(conn)
        bundle.pop("claimColumns")  # not part of the contracts/core bundle
    for subj in args.subject:
        stype, sid = subj.split(":", 1)
        part = claims_bundle(conn, stype, sid)
        bundle["claims"] += part["claims"]
        bundle["evidence"] += [e for e in part["evidence"] if e["id"] not in {x["id"] for x in bundle["evidence"]}]
    Path(args.out).write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(bundle['claims'])} claims, {len(bundle['evidence'])} evidence to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
