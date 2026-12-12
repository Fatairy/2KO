"""Read the Acme snapshot into plain, JSON-serialisable inputs.

Only the columns in HACKATHON_PLAN.md §3 are read. Every row keeps its source row number
so evidence can point back to it. Nothing here decides forecast rules; radar.py does that.
"""

from __future__ import annotations

import csv
import glob
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl

BERLIN = ZoneInfo("Europe/Berlin")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class SourceError(RuntimeError):
    """A required source is missing or invalid. The refresh keeps the prior snapshot."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- small parsers


def _str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int(value: Any, where: str) -> int:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise SourceError("invalid_source", f"{where}: not a number: {value!r}") from exc
    if number != int(number):
        raise SourceError("invalid_source", f"{where}: not an integer: {value!r}")
    return int(number)


def _quantity(value: Any) -> int | None:
    """A whole-number quantity, or None when blank or not whole. The caller records a data issue instead of failing."""
    text = _str(value)
    if text is None:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number.is_integer() else None


def _data_issue(kind: str, material: str, plant: str, locator: str, detail: str, **fields: Any) -> dict[str, Any]:
    """A row whose quantity is blank or not whole. Radar decides whether the row is required for the forecast."""
    return {"kind": kind, "material_id": material, "plant": plant, "row": locator, "detail": detail, **fields}


def _po_line_text(value: Any) -> str | None:
    text = _str(value)
    if text is None:
        return None
    return str(int(text)) if text.isdigit() else text


TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def _time(value: Any, where: str) -> str | None:
    """Return HH:MM:SS for an optional HH:MM or HH:MM:SS cell; blank is None; anything else is invalid."""
    text = _str(value)
    if text is None:
        return None
    match = TIME_RE.match(text)
    if match:
        hour, minute, second = int(match[1]), int(match[2]), int(match[3] or 0)
        if hour < 24 and minute < 60 and second < 60:
            return f"{hour:02d}:{minute:02d}:{second:02d}"
    raise SourceError("invalid_source", f"{where}: not a time of day (HH:MM or HH:MM:SS): {text!r}")


def _receipt_at(row: dict[str, Any]) -> str | None:
    stamp = _time(row.get("receipt_time"), f"GR {row['gr_number']} receipt_time")
    return f"{_date(row['gr_date'])}T{stamp}" if stamp else None


def _date(value: Any) -> str | None:
    """Return an ISO date string, or None when blank. Accepts date objects from workbooks."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    if not DATE_RE.match(text):
        raise SourceError("invalid_source", f"not an ISO date: {text!r}")
    return text


def _instant(value: Any) -> dict[str, Any] | None:
    """Parse a source timestamp.

    Returns {"value": naive Europe/Berlin ISO string, "timed": bool}. Date-only values keep
    timed=False so the forecast can apply date-only rules. Blank values return None.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        local = value.astimezone(BERLIN).replace(tzinfo=None) if value.tzinfo else value
        return {"value": local.isoformat(timespec="seconds"), "timed": True}
    if isinstance(value, date):
        return {"value": value.isoformat(), "timed": False}
    text = str(value).strip()
    if not text:
        return None
    if DATE_RE.match(text):
        return {"value": text, "timed": False}
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise SourceError("invalid_source", f"not a timestamp: {text!r}") from exc
    local = parsed.astimezone(BERLIN).replace(tzinfo=None) if parsed.tzinfo else parsed
    return {"value": local.isoformat(timespec="seconds"), "timed": True}


def _split_tokens(value: str | None) -> list[str]:
    if not value:
        return []
    seen: list[str] = []
    for token in value.split("|"):
        token = token.strip()
        if token and token not in seen:
            seen.append(token)
    return seen


def _csv_rows(path: Path, required: list[str]) -> list[dict[str, Any]]:
    if not path.exists():
        raise SourceError("missing_source", f"required file missing: {path.name}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [col for col in required if col not in (reader.fieldnames or [])]
        if missing:
            raise SourceError("invalid_source", f"{path.name}: missing columns {missing}")
        rows = []
        for record in reader:
            record = dict(record)
            short = [col for col in required if record.get(col) is None]  # DictReader fills a short row with None
            if short:
                raise SourceError("invalid_source", f"{path.name}:{reader.line_num}: row is missing columns {short}")
            record["_row"] = reader.line_num
            rows.append(record)
    return rows


def _sheet_rows(path: Path, sheet: str, header_first_cell: str, required: list[str]) -> list[dict[str, Any]]:
    """Find the header row by its first cell, so presentation rows above it are ignored."""
    if not path.exists():
        raise SourceError("missing_source", f"required workbook missing: {path.name}")
    try:
        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises several types for a corrupt or non-xlsx file
        raise SourceError("invalid_source", f"{path.name}: not a readable workbook") from exc
    try:
        if sheet not in workbook.sheetnames:
            raise SourceError("invalid_source", f"{path.name}: sheet {sheet!r} not found")
        try:
            rows = list(workbook[sheet].iter_rows(values_only=True))
        except Exception as exc:
            raise SourceError("invalid_source", f"{path.name}: sheet {sheet!r} cannot be read") from exc
    finally:
        workbook.close()
    header_index = None
    for index, row in enumerate(rows):
        if row and row[0] is not None and str(row[0]).strip() == header_first_cell:
            header_index = index
            break
    if header_index is None:
        raise SourceError("invalid_source", f"{path.name}: header {header_first_cell!r} not found")
    header = [str(c).strip() if c is not None else "" for c in rows[header_index]]
    missing = [col for col in required if col not in header]
    if missing:
        raise SourceError("invalid_source", f"{path.name}:{sheet}: missing columns {missing}")
    out: list[dict[str, Any]] = []
    for offset, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        if not row or all(c is None or str(c).strip() == "" for c in row):
            continue
        record = {header[i]: row[i] for i in range(min(len(header), len(row))) if header[i]}
        record["_row"] = f"{sheet}!{offset}"
        out.append(record)
    return out


# ---------------------------------------------------------------- manifest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rel(data_dir: Path, path: Path) -> str:
    return path.relative_to(data_dir).as_posix()


FIXED_REQUIRED = [
    "acme/erp/purchase_orders_2025H2-2026.csv",
    "acme/erp/goods_receipts.csv",
    "acme/erp/stock_snapshot.csv",
    "acme/erp/open_shipments.csv",
    "acme/master/products.csv",
    "acme/master/bom.csv",
    "acme/master/components.csv",
    "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx",
]


def required_relpaths(plan_file: str, supplier_relpaths: list[str]) -> list[str]:
    """Relative paths that define the forecast input set. Documents outside this list are ignored."""
    suppliers = sorted(p for p in supplier_relpaths if p.startswith("suppliers/") and p.endswith(("profile.csv", "components.csv")))
    return [*FIXED_REQUIRED, plan_file, *suppliers]


def required_paths(data_dir: Path, plan_file: str) -> list[Path]:
    suppliers = [str(p.relative_to(data_dir)) for p in data_dir.glob("suppliers/SUP-*/*.csv")]
    return [data_dir / rel for rel in required_relpaths(plan_file, suppliers)]


def build_manifest(data_dir: Path, plan_file: str) -> list[dict[str, Any]]:
    manifest = []
    optional = [data_dir / "acme/erp/receipt_installment_links.json"]  # synthetic normalised fixture, when present
    for path in [*required_paths(data_dir, plan_file), *[p for p in optional if p.exists()]]:
        if not path.exists():
            raise SourceError("missing_source", f"required file missing: {_rel(data_dir, path) if path.is_absolute() and data_dir in path.parents else path.name}")
        manifest.append({"path": _rel(data_dir, path), "sha256": _sha256(path), "size": path.stat().st_size})
    return manifest


# ---------------------------------------------------------------- loader


def load_inputs(
    data_dir: str | Path,
    *,
    plan_file: str,
    plant: str,
    plan_start: str,
    plan_end: str,
    workweek: list[int],
) -> dict[str, Any]:
    """Load and normalise the snapshot. Raises SourceError for any missing or invalid input."""
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        raise SourceError("missing_source", f"data directory not found: {data_dir.name}")
    manifest = build_manifest(data_dir, plan_file)
    acme = data_dir / "acme"

    po_rows = _csv_rows(acme / "erp/purchase_orders_2025H2-2026.csv", [
        "po_number", "po_line", "supplier_id", "material_id", "plant", "quantity",
        "requested_date", "promised_date", "status",
    ])
    gr_rows = _csv_rows(acme / "erp/goods_receipts.csv", [
        "gr_number", "gr_date", "po_number", "po_line", "material_id", "plant", "qty_received",
    ])
    stock_rows = _csv_rows(acme / "erp/stock_snapshot.csv", [
        "snapshot_date", "site", "material_id", "batch", "quantity",
    ])
    ship_rows = _csv_rows(acme / "erp/open_shipments.csv", [
        "shipment_id", "reference", "supplier_id", "po_numbers", "material_ids", "mode",
        "destination", "dest_site", "eta", "status", "updated_at",
    ])
    product_rows = _csv_rows(acme / "master/products.csv", ["product_id", "plants"])
    bom_rows = _csv_rows(acme / "master/bom.csv", ["parent_id", "child_id", "qty_per", "valid_from", "valid_to"])
    component_rows = _csv_rows(acme / "master/components.csv", ["component_id", "description"])

    plan_rows = _sheet_rows(data_dir / plan_file, "Plan", "Product", ["Product", "Pumps per day"])
    parts_rows = _sheet_rows(data_dir / plan_file, "Parts", "Part", ["Part", "Use per day", "ERP stock"])
    inbound_rows = _sheet_rows(data_dir / plan_file, "Inbound", "Supplier", [
        "Supplier", "Part", "Quantity", "Reference", "ETA", "Status",
    ])
    tracker_rows = _sheet_rows(
        acme / "logistics/open_shipments_tracker_v37_FINAL_final2.xlsx",
        "Tracker", "Shipment", ["Shipment", "POs", "ETA", "Status"],
    )

    supplier_profiles: dict[str, dict[str, Any]] = {}
    supplier_notes: list[dict[str, Any]] = []
    for folder in sorted(glob.glob(str(data_dir / "suppliers" / "SUP-*"))):
        folder_path = Path(folder)
        profile = _csv_rows(folder_path / "profile.csv", ["supplier_id", "name", "contact_name", "contact_email"])
        for row in profile:
            supplier_profiles[row["supplier_id"].strip()] = {
                "name": row["name"].strip(),
                "contact_name": _str(row["contact_name"]),
                "contact_email": _str(row["contact_email"]),
                "row": f"{_rel(data_dir, folder_path / 'profile.csv')}:{row['_row']}",
            }
        components = _csv_rows(folder_path / "components.csv", ["component_id", "note"])
        for row in components:
            note = _str(row["note"])
            if note:
                supplier_notes.append({
                    "supplier_id": profile[0]["supplier_id"].strip() if profile else folder_path.name[:8],
                    "component_id": row["component_id"].strip(),
                    "note": note,
                    "row": f"{_rel(data_dir, folder_path / 'components.csv')}:{row['_row']}",
                })

    products = []
    for row in plan_rows:
        product = _str(row["Product"])
        if not product or product.startswith("Weekly"):
            continue
        pumps = _int(row["Pumps per day"], f"{plan_file} Plan {product}")
        products.append({"product_id": product, "pumps_per_day": pumps, "row": f"{plan_file}!{row['_row']}"})

    parts = [
        {
            "part_id": _str(r["Part"]),
            "use_per_day": _int(r["Use per day"], f"Parts {r['Part']}"),
            "erp_stock": _int(r["ERP stock"], f"Parts {r['Part']} ERP stock"),
            "row": f"{plan_file}!{r['_row']}",
        }
        for r in parts_rows
        if _str(r["Part"])
    ]

    bom = []
    for row in bom_rows:
        bom.append({
            "parent_id": row["parent_id"].strip(),
            "child_id": row["child_id"].strip(),
            "qty_per": _int(row["qty_per"], f"bom {row['parent_id']}>{row['child_id']}"),
            "valid_from": _date(row["valid_from"]),
            "valid_to": _date(row["valid_to"]),
            "row": f"acme/master/bom.csv:{row['_row']}",
        })

    # Only rows for the configured plant are used. A blank or non-whole quantity on one of them is a data
    # issue for that material (radar marks it unavailable); it does not fail the whole import.
    data_issues: list[dict[str, Any]] = []
    stock = []
    for row in stock_rows:
        if row["site"].strip() != plant:
            continue
        snapshot_date = _date(row["snapshot_date"])
        snapshot_time = _time(row.get("snapshot_time"), f"stock {row['material_id']} snapshot_time")  # optional; absent means end of day
        locator = f"acme/erp/stock_snapshot.csv:{row['_row']}"
        quantity = _quantity(row["quantity"])
        if quantity is None:
            data_issues.append(_data_issue("stock", row["material_id"].strip(), plant, locator,
                                           "stock quantity is blank or not a whole number", snapshot_date=snapshot_date))
            continue
        stock.append({
            "site": row["site"].strip(),
            "material_id": row["material_id"].strip(),
            "batch": row["batch"].strip(),
            "quantity": quantity,
            "snapshot_date": snapshot_date,
            "snapshot_at": f"{snapshot_date}T{snapshot_time}" if snapshot_time else None,
            # Optional column; the Pumps page shows it beside usable stock.
            "safety_stock": _quantity(row.get("safety_stock")),
            "row": locator,
        })

    pos = []
    for row in po_rows:
        if row["plant"].strip() != plant:
            continue
        locator = f"acme/erp/purchase_orders_2025H2-2026.csv:{row['_row']}"
        quantity = _quantity(row["quantity"])
        if quantity is None:
            data_issues.append(_data_issue("po", row["material_id"].strip(), plant, locator, "PO quantity is blank or not a whole number",
                                           status=row["status"].strip(), po_key=[row["po_number"].strip(), _po_line_text(row["po_line"])]))
            continue
        pos.append({
            "po_number": row["po_number"].strip(),
            "po_line": str(int(row["po_line"])),
            "supplier_id": row["supplier_id"].strip(),
            "material_id": row["material_id"].strip(),
            "plant": row["plant"].strip(),
            "quantity": quantity,
            "requested_date": _date(row["requested_date"]),
            "promised_date": _date(row["promised_date"]),
            "status": row["status"].strip(),
            "row": locator,
        })

    receipts = []
    for row in gr_rows:
        if row["plant"].strip() != plant:
            continue
        locator = f"acme/erp/goods_receipts.csv:{row['_row']}"
        qty_received = _quantity(row["qty_received"])
        if qty_received is None:
            po_number, po_line = _str(row["po_number"]), _po_line_text(row["po_line"])
            data_issues.append(_data_issue("gr", row["material_id"].strip(), plant, locator, "goods receipt quantity is blank or not a whole number",
                                           gr_date=_date(row["gr_date"]), po_key=[po_number, po_line] if po_number and po_line else None))
            continue
        receipts.append({
            "gr_number": row["gr_number"].strip(),
            "gr_date": _date(row["gr_date"]),
            # Optional receipt time (HH:MM). Without it a receipt counts at the next cutoff after its day.
            "receipt_at": _receipt_at(row),
            # Blank PO numbers are kept as unattributed receipts; radar reports them as diagnostics.
            "po_number": _str(row["po_number"]),
            "po_line": str(int(row["po_line"])) if _str(row["po_line"]) else None,
            "material_id": row["material_id"].strip(),
            "plant": row["plant"].strip(),
            "qty_received": qty_received,
            "row": locator,
        })

    shipments = []
    for row in ship_rows:
        shipments.append({
            "shipment_id": row["shipment_id"].strip(),
            "reference": row["reference"].strip(),
            "supplier_id": row["supplier_id"].strip(),
            "po_numbers": _split_tokens(row["po_numbers"]),
            "material_ids": _split_tokens(row["material_ids"]),
            "mode": row["mode"].strip(),
            "destination": row["destination"].strip(),
            "dest_site": row["dest_site"].strip(),
            "eta": _instant(row["eta"]),
            "etd": _str(row.get("etd")),  # optional; the timeline draws the dispatch step from it
            "status": row["status"].strip(),
            "updated_at": _instant(row["updated_at"]),
            "note": _str(row.get("note")),  # optional; the Pumps page reads a truck slot from it
            "row": f"acme/erp/open_shipments.csv:{row['_row']}",
        })

    tracker = []
    for row in tracker_rows:
        tracker.append({
            "shipment_id": _str(row["Shipment"]),
            "reference": _str(row.get("Container/AWB")),
            "pos": _split_tokens(_str(row["POs"]).replace(",", "|") if _str(row["POs"]) else None),
            "eta": _instant(row["ETA"]),
            "status": _str(row["Status"]),
            # Optional column: the tracker has no observation time in the supplied file.
            "observed_at": _instant(row.get("Observed") or row.get("Observation time")),
            "row": f"acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx:{row['_row']}",
        })

    inbound = [
        {
            "supplier_name": _str(r["Supplier"]),
            "part_id": _str(r["Part"]),
            "quantity": _int(r["Quantity"], f"Inbound {r['Reference']}"),
            "mode": _str(r.get("Mode")),
            "reference": _str(r["Reference"]),
            "eta": _instant(r["ETA"]),
            "status": _str(r["Status"]),
            "row": f"{plan_file}!{r['_row']}",
        }
        for r in inbound_rows
        if _str(r["Reference"])
    ]

    components = {
        row["component_id"].strip(): {"description": _str(row["description"]) or "", "row": f"acme/master/components.csv:{row['_row']}"}
        for row in component_rows
    }

    links_path = acme / "erp/receipt_installment_links.json"
    receipt_links = json.loads(links_path.read_text(encoding="utf-8")) if links_path.exists() else []

    return {
        "plant": plant,
        "receipt_links": receipt_links,
        "plan_start": plan_start,
        "plan_end": plan_end,
        "workweek": list(workweek),
        "plan_file": plan_file,
        "manifest": manifest,
        "products": products,
        "parts": parts,
        "bom": bom,
        "components": components,
        "suppliers": supplier_profiles,
        "supplier_notes": supplier_notes,
        "stock": stock,
        "pos": pos,
        "receipts": receipts,
        "shipments": shipments,
        "tracker": tracker,
        "inbound": inbound,
        "data_issues": data_issues,
        "products_master": [
            {"product_id": _str(r["product_id"]), "name": _str(r.get("name")), "plants": _str(r["plants"]) or "", "row": f"acme/master/products.csv:{r['_row']}"}
            for r in product_rows
        ],
    }


def digest_of(manifest: list[dict[str, Any]]) -> str:
    """Stable digest over the manifest. Identical bytes give an identical digest."""
    joined = "\n".join(f"{m['path']}|{m['sha256']}|{m['size']}" for m in sorted(manifest, key=lambda m: m["path"]))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()
