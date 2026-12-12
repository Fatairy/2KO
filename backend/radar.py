"""Deterministic Shortage Radar.

Pure functions: normalised inputs and planner decisions in, case views and forecasts out.
Persistence and audit live in store.py. The rules follow HACKATHON_PLAN.md §3 "Normalize
before forecasting" and the baseline acceptance tests in §6.

Conventions
- Naive datetimes in Europe/Berlin local time (import_acme converts source offsets).
- A usable arrival at or before the 06:00 production cutoff counts that day. A later or
  date-only arrival counts at the next weekday cutoff. A date-only arrival is treated as
  arriving at the end of its date.
- closing = max(opening - demand, 0); unmet = max(demand - opening, 0); opening includes inbound.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable

PRODUCTION_CUTOFF = time(6, 0)
ELIGIBLE_STATUSES = {"booked", "in_transit"}
STATUS_RANK = {"booked": 0, "in_transit": 1, "arrived_port": 2}
STATUS_ALIASES = {
    "in transit": "in_transit",
    "in_transit": "in_transit",
    "arrived port": "arrived_port",
    "arrived_port": "arrived_port",
    "booked": "booked",
}
FITTED_RE = re.compile(r"fitted by supplier into\s+([A-Za-z0-9-]+)", re.IGNORECASE)
STOCK_BASIS = "book stock; release unknown (no qualification evidence supplied)"
WORKING_LABEL = "Working projection: booked deliveries and reviewed decisions"
DELAY_LABEL = "Delay scenario: unreviewed booked supply withheld"
EXCESS_REASON = "reviewed quantity exceeds the open PO balance"
UNLINKED_REASON = "unlinked receipt on this PO line: installment attribution unresolved, withheld"


# ---------------------------------------------------------------- evidence registry


class Evidence:
    """Collects evidence records during one computation.

    An ID derives from a business key (or the locator when no key is given) and the excerpt. The locator
    carries the source row number for display only, so an unrelated row inserted above does not change IDs.
    """

    def __init__(self, origin: str, captured_at: str):
        self.origin = origin
        self.captured_at = captured_at
        self.records: dict[str, dict[str, Any]] = {}

    def add(self, source_type: str, locator: str, excerpt: str, observed_at: str | None = None, *, key: str | None = None) -> str:
        eid = "ev-" + hashlib.sha256(f"{key or locator}|{excerpt}".encode("utf-8")).hexdigest()[:12]
        self.records.setdefault(
            eid,
            {
                "id": eid,
                "sourceType": source_type,
                "locator": locator,
                "excerpt": excerpt,
                "observedAt": observed_at,
                "origin": self.origin,
                "capturedAt": self.captured_at,
            },
        )
        return eid


# ---------------------------------------------------------------- time helpers


def weekdays_between(start: date, end: date, workweek: set[int]) -> list[date]:
    out, day = [], start
    while day <= end:
        if day.weekday() in workweek:
            out.append(day)
        day += timedelta(days=1)
    return out


def first_cutoff_at_or_after(instant: datetime, workweek: set[int]) -> datetime:
    """First weekday production cutoff at or after the instant."""
    candidate = datetime.combine(instant.date(), PRODUCTION_CUTOFF)
    if instant > candidate:
        candidate = datetime.combine(instant.date() + timedelta(days=1), PRODUCTION_CUTOFF)
    while candidate.weekday() not in workweek:
        candidate += timedelta(days=1)
    return candidate


def eta_instant(eta: dict[str, Any]) -> datetime:
    """Usable-at instant. Date-only values are available from the end of their date."""
    if eta["timed"]:
        return datetime.fromisoformat(eta["value"])
    return datetime.combine(date.fromisoformat(eta["value"]) + timedelta(days=1), time(0))


def is_overdue(eta: dict[str, Any], as_of: datetime) -> bool:
    if eta["timed"]:
        return datetime.fromisoformat(eta["value"]) < as_of
    return as_of.date() > date.fromisoformat(eta["value"])


def normalise_status(raw: str | None) -> str | None:
    if raw is None:
        return None
    key = raw.strip().lower()
    return STATUS_ALIASES.get(key, key.replace(" ", "_"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- the computation


def compute(
    inputs: dict[str, Any],
    decisions: Iterable[dict[str, Any]],
    *,
    captured_at: str,
    origin: str = "local_snapshot",
    preview: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute every case for one snapshot.

    decisions: accepted reviews as {"allocation_id", "installments": [{date,time,quantity}], "id"}.
    preview: an unsaved candidate decision with the same shape, used to show a before/after forecast.
    Returns {"asOf", "stockCutoff", "cases": {caseId: view}, "diagnostics": [...], "evidence": {...}}.
    """
    ev = Evidence(origin, captured_at)
    plant = inputs["plant"]
    workweek = set(inputs["workweek"])
    plan_start = date.fromisoformat(inputs["plan_start"])
    plan_end = date.fromisoformat(inputs["plan_end"])
    week = f"{plan_start.isocalendar().year}-W{plan_start.isocalendar().week:02d}"
    diagnostics: list[dict[str, str]] = []

    # 1. Stock cut and source clock -------------------------------------------------
    plant_stock = [s for s in inputs["stock"] if s["site"] == plant]
    issues = [i for i in inputs.get("data_issues", []) if i["plant"] == plant]
    # A stock row with a blank quantity still names the latest snapshot date; it is just unusable.
    stock_dates = [date.fromisoformat(s["snapshot_date"]) for s in plant_stock]
    stock_dates += [date.fromisoformat(i["snapshot_date"]) for i in issues if i["kind"] == "stock"]
    if not stock_dates:
        raise ValueError(f"no stock snapshot rows for plant {plant}")
    stock_date = max(stock_dates)
    timed = [s["snapshot_at"] for s in plant_stock if s["snapshot_date"] == stock_date.isoformat() and s.get("snapshot_at")]
    # A timed snapshot cuts at its time; a date-only snapshot cuts at the end of its date.
    stock_cut = datetime.fromisoformat(max(timed)) if timed else datetime.combine(stock_date, time(23, 59, 59))
    shipment_times = [
        datetime.fromisoformat(s["updated_at"]["value"])
        for s in inputs["shipments"]
        if s["dest_site"] == plant and s.get("updated_at")
    ]
    as_of = max([stock_cut, *shipment_times])
    active_from = max(stock_cut, as_of)
    first_sim = first_cutoff_at_or_after(stock_cut, workweek)
    sim_dates = weekdays_between(first_sim.date(), plan_end, workweek)
    horizon_dates = [d for d in sim_dates if d >= plan_start]

    # 2. Demand: Plan x BOM with supplier-fitted exclusion -----------------------------
    product_pumps = {p["product_id"]: p["pumps_per_day"] for p in inputs["products"]}
    plan_rows = {p["product_id"]: p["row"] for p in inputs["products"]}
    master_plants = {p["product_id"]: p["plants"] for p in inputs["products_master"]}
    fitted_into: dict[str, list[str]] = {}
    for note in inputs["supplier_notes"]:
        match = FITTED_RE.search(note["note"])
        if match:
            fitted_into.setdefault(note["component_id"], []).append(match.group(1))
            fitted_into[note["component_id"]] = sorted(set(fitted_into[note["component_id"]]))
    bom_by_parent: dict[str, list[dict[str, Any]]] = {}
    for row in inputs["bom"]:
        bom_by_parent.setdefault(row["parent_id"], []).append(row)

    unknown_bom: dict[str, str] = {}
    demand_rows: dict[str, dict[str, Any]] = {}
    for product, pumps in product_pumps.items():
        if plant not in master_plants.get(product, ""):
            diagnostics.append({"kind": "product_plant", "detail": f"{product} is not mapped to {plant}"})
            continue
        for row in bom_by_parent.get(product, []):
            child = row["child_id"]
            if not row["valid_from"] or not row["valid_to"]:
                unknown_bom[child] = f"BOM validity is blank ({row['row']})"
            entry = demand_rows.setdefault(child, {"products": {}, "evidence": []})
            entry["products"].setdefault(product, []).append(row)

    def valid_on(row: dict[str, Any], day: date) -> bool:
        if not row["valid_from"] or not row["valid_to"]:
            return False  # blank validity is unknown; the child is flagged unavailable
        return date.fromisoformat(row["valid_from"]) <= day <= date.fromisoformat(row["valid_to"])

    def demand_on(component: str, day: date) -> int | None:
        """Units of one component needed on one production day. None means unknown."""
        if component in unknown_bom:
            return None
        total = 0
        entry = demand_rows.get(component)
        if not entry:
            return 0
        for product, rows in entry["products"].items():
            pumps = product_pumps[product]
            for row in rows:
                if not valid_on(row, day):
                    continue
                # Supplier-fitted into a containing assembly that is an effective sibling under this product.
                if any(
                    any(r2["child_id"] == container and valid_on(r2, day) for r2 in bom_by_parent.get(product, []) if r2["parent_id"] == product)
                    for container in fitted_into.get(component, [])
                ):
                    continue
                total += pumps * row["qty_per"]
        return total

    # Cross-check against the Parts sheet (evidence only; never added again).
    parts = {p["part_id"]: p for p in inputs["parts"]}
    for part_id, part in parts.items():
        if part_id in demand_rows and not unknown_bom.get(part_id):
            computed = demand_on(part_id, plan_start)
            if computed is not None and computed != part["use_per_day"]:
                diagnostics.append({
                    "kind": "parts_cross_check",
                    "detail": f"{part_id}: BOM gives {computed}/day, Parts sheet gives {part['use_per_day']}/day",
                })

    # Rows with a blank or invalid quantity (import_acme). Only a required row makes its material unavailable (plan
    # section 3 item 7): the selected stock date, open PO lines, and receipts that affect an open balance or post-cut
    # credit. Any other such row is a diagnostic only.
    open_lines = {(p["po_number"], p["po_line"]) for p in inputs["pos"] if p["status"] == "open"}
    open_lines.update(tuple(i["po_key"]) for i in issues if i["kind"] == "po" and i["status"] == "open")
    data_missing: dict[str, str] = {}
    for issue in issues:
        if issue["kind"] == "stock":
            required = date.fromisoformat(issue["snapshot_date"]) == stock_date
        elif issue["kind"] == "po":
            required = issue["status"] == "open"
        else:
            required = (issue["gr_date"] is not None and date.fromisoformat(issue["gr_date"]) >= stock_date) or (
                issue["po_key"] is not None and tuple(issue["po_key"]) in open_lines)
        note = "required for this forecast" if required else "not required for this forecast"
        diagnostics.append({"kind": "data_missing", "detail": f"{issue['row']}: {issue['detail']} ({note})"})
        if required:
            data_missing.setdefault(issue["material_id"], f"data missing: {issue['detail']} ({issue['row']})")

    # 3. Stock per material (book stock, lots counted once) ------------------------------
    stock_by_material: dict[str, dict[str, Any]] = {}
    for row in plant_stock:
        if date.fromisoformat(row["snapshot_date"]) != stock_date:
            continue
        lots = stock_by_material.setdefault(row["material_id"], {"lots": {}, "rows": []})
        lots["rows"].append(row)
        lots["lots"].setdefault(row["batch"], set()).add(row["quantity"])

    # 4. Receipts and open PO balances ------------------------------------------------------
    # A receipt repeated on several export rows counts once. Conflicting quantities for one
    # receipt on one PO line withhold its credit and make that line's balance uncertain.
    received: dict[tuple[str, str], int] = {}
    receipt_rows: dict[tuple[str, str], list[str]] = {}
    conflict_lines: set[tuple[str, str]] = set()
    unattributed = 0
    po_receipts: dict[tuple[str, tuple[str, str]], list[dict[str, Any]]] = {}
    for gr in inputs["receipts"]:
        if gr["plant"] != plant:
            continue
        if not gr["po_number"] or not gr["po_line"]:
            unattributed += 1
            continue
        po_receipts.setdefault((gr["gr_number"], (gr["po_number"], gr["po_line"])), []).append(gr)
    for (gr_number, key), rows in sorted(po_receipts.items()):
        receipt_rows.setdefault(key, []).append(rows[0]["row"])
        if len({r["qty_received"] for r in rows}) > 1:
            conflict_lines.add(key)
            diagnostics.append({"kind": "receipt_quantity_conflict",
                                "detail": f"receipt {gr_number} has conflicting quantities on PO line {key[0]}/{key[1]}; its credit is withheld and the balance is uncertain"})
            continue
        received[key] = received.get(key, 0) + rows[0]["qty_received"]

    if unattributed:
        diagnostics.append({
            "kind": "unattributed_receipts",
            "detail": f"{unattributed} goods receipt(s) have no PO number or line; they reduce no PO balance",
        })

    # Receipts after the stock cut are stock inflows, counted once per receipt number.
    # A receipt dated before the cut is already in stock. A same-day receipt cannot be
    # ordered against the cut, so it gets no credit and is flagged.
    receipt_groups: dict[str, list[dict[str, Any]]] = {}
    for gr in inputs["receipts"]:
        if gr["plant"] == plant and gr.get("gr_date"):
            receipt_groups.setdefault(gr["gr_number"], []).append(gr)
    receipt_credit: dict[str, dict[str, Any]] = {}
    for gr_number, rows in sorted(receipt_groups.items()):
        quantities = {r["qty_received"] for r in rows}
        first = rows[0]
        gr_day = date.fromisoformat(first["gr_date"])
        if gr_day < stock_date:
            continue
        if len(quantities) > 1:
            diagnostics.append({"kind": "receipt_conflict",
                                "detail": f"receipt {gr_number} has conflicting quantities; withheld until a corrected refresh"})
            continue
        if gr_day == stock_date:
            diagnostics.append({"kind": "same_day_receipt",
                                "detail": f"receipt {gr_number} is dated on the stock date; no stock credit until the cut is known"})
            continue
        receipt_credit[gr_number] = {
            "at": first.get("receipt_at"),
            "material_id": first["material_id"],
            "po_key": (first["po_number"], first["po_line"]) if first["po_number"] and first["po_line"] else None,
            "gr_date": first["gr_date"],
            "qty": first["qty_received"],
            "row": first["row"],
        }
    link_by_receipt = {l["receiptId"]: l for l in inputs.get("receipt_links", [])}

    # Shipment and Inbound join: the W51 Inbound reference set decides what can credit supply.
    inbound_by_ref: dict[str, list[dict[str, Any]]] = {}
    for row in inputs["inbound"]:
        inbound_by_ref.setdefault(row["reference"], []).append(row)
    suppliers = inputs["suppliers"]
    shipments_by_id = {s["shipment_id"]: s for s in inputs["shipments"]}

    allocations: dict[str, dict[str, Any]] = {}
    for po in inputs["pos"]:
        if po["plant"] != plant or po["status"] != "open":
            continue
        key = (po["po_number"], po["po_line"])
        balance = po["quantity"] - received.get(key, 0)
        if balance <= 0:
            continue
        for ship in inputs["shipments"]:
            if po["po_number"] not in ship["po_numbers"] or po["material_id"] not in ship["material_ids"]:
                continue
            if ship["supplier_id"] != po["supplier_id"]:
                continue
            supplier_name = suppliers.get(po["supplier_id"], {}).get("name")
            refs = inbound_by_ref.get(ship["reference"], [])
            matched = [r for r in refs if r["part_id"] == po["material_id"] and r["supplier_name"] == supplier_name]
            aid = f"{po['po_number']}/{po['po_line']}@{ship['shipment_id']}"
            ev_ids = [
                ev.add("purchase_order", po["row"], f"PO {po['po_number']} line {po['po_line']}: {po['material_id']} x{po['quantity']}, status {po['status']}, promised {po['promised_date']}", key=f"po|{po['po_number']}|{po['po_line']}"),
                ev.add("shipment", ship["row"], f"{ship['shipment_id']} {ship['reference']} to {ship['destination']} ({ship['dest_site']}), eta {ship['eta']['value'] if ship['eta'] else 'unknown'}, status {ship['status']}", (ship.get('updated_at') or {}).get('value'), key=f"shipment|{ship['shipment_id']}"),
            ]
            for r in matched:
                ev_ids.append(ev.add("inbound", r["row"], f"Inbound {r['reference']}: {r['part_id']} x{r['quantity']}, {r['status']}", key=f"inbound|{r['reference']}|{r['part_id']}|{r['supplier_name']}"))
            if receipt_rows.get(key):
                ev_ids.append(ev.add("goods_receipt", receipt_rows[key][0], f"receipts already posted against {po['po_number']}/{po['po_line']}: {received.get(key, 0)}", key=f"receipts-posted|{po['po_number']}|{po['po_line']}"))

            reason = None
            milestone = "dock_eta" if ship["destination"] == plant and ship["dest_site"] == plant else "port_eta"
            if not matched:
                reason = "shipment reference is not in the W51 Inbound set; no supply credited"
            elif milestone != "dock_eta":
                reason = "port or airport milestone, not a plant dock arrival"
            elif ship["status"] not in ELIGIBLE_STATUSES:
                reason = f"status {ship['status']} is not an expected dock arrival"
            elif ship["eta"] is None:
                reason = "dock ETA unknown"
            allocations[aid] = {
                "id": aid,
                "po_number": po["po_number"],
                "po_line": po["po_line"],
                "po_key": key,
                "supplier_id": po["supplier_id"],
                "material_id": po["material_id"],
                "shipment_id": ship["shipment_id"],
                "balance": balance,
                "milestone": milestone,
                "eta": ship["eta"],
                "status": ship["status"],
                "excluded_reason": reason,
                "evidence_ids": ev_ids,
                "promised": po["promised_date"],
            }

    # 5. Reviewed decisions replace an allocation's booked supply ------------------------
    decisions = list(decisions)
    reviewed: dict[str, dict[str, Any]] = {}
    for dec in decisions:
        if dec.get("target_type") == "proposal" and dec.get("decision") == "accept":
            reviewed[dec["allocation_id"]] = dec
    if preview is not None:
        reviewed[preview["allocation_id"]] = preview

    # A receipt is linked only when the named installment exists in the current decisions on an allocation of
    # the same PO line and material: a booked installment when the allocation is not reviewed, otherwise one of
    # its reviewed installments. Any other link is treated as unlinked.
    valid_installments: set[str] = set()
    for aid in allocations:
        dec = reviewed.get(aid)
        if dec is None:
            valid_installments.add(f"{aid}#booked")
        else:
            valid_installments.update(f"{aid}#review-{dec['id']}-{n}" for n in range(1, len(dec["installments"]) + 1))

    def linked_installment(gr_number: str, po_key: tuple[str, str], material: str) -> str | None:
        link = link_by_receipt.get(gr_number)
        if not link:
            return None
        installment = link.get("installmentId", "")
        target = allocations.get(installment.split("#")[0])
        if installment not in valid_installments or target is None:
            return None
        if target["po_key"] != po_key or target["material_id"] != material:
            return None
        return installment

    # A valid link delivers its reviewed installment: the receipt is already credited as stock (or is in the stock
    # cut), so the installment is reduced by the receipt quantity and retired at zero.
    retired_by_installment: dict[str, int] = {}
    for (gr_number, key), rows in po_receipts.items():
        installment = linked_installment(gr_number, key, rows[0]["material_id"])
        if installment is None or len({r["qty_received"] for r in rows}) > 1:
            continue
        retired_by_installment[installment] = retired_by_installment.get(installment, 0) + rows[0]["qty_received"]

    # Unlinked receipts withhold their PO line's installments until attributable evidence says which quantity
    # was fulfilled (section 3 item 4). A reviewed split is withheld only when its remaining quantity (after valid
    # links retire their installments) exceeds the line's open balance, because only then does an unlinked receipt
    # overlap reviewed units; a split that fits the balance is credited. A booked allocation is held only for an
    # unlinked post-cut receipt: its balance already excludes receipts that are in stock.
    unlinked_lines: set[tuple[str, str]] = {
        key for (gr_number, key), rows in po_receipts.items() if linked_installment(gr_number, key, rows[0]["material_id"]) is None
    }

    def reviewed_remaining(aid: str) -> int:
        dec = reviewed[aid]
        return sum(
            max(row["quantity"] - retired_by_installment.get(f"{aid}#review-{dec['id']}-{n}", 0), 0)
            for n, row in enumerate(dec["installments"], start=1)
        )

    lines_held: set[tuple[str, str]] = set()
    for gr_number, rec in receipt_credit.items():
        if rec["po_key"] is not None and linked_installment(gr_number, rec["po_key"], rec["material_id"]) is None:
            lines_held.add(rec["po_key"])
    held_allocs: set[str] = set()
    for aid, alloc in allocations.items():
        if reviewed.get(aid) is not None:
            if alloc["po_key"] in unlinked_lines and reviewed_remaining(aid) > alloc["balance"]:
                alloc["excluded_reason"] = UNLINKED_REASON
                held_allocs.add(aid)
        elif alloc["po_key"] in lines_held and alloc["excluded_reason"] is None:
            alloc["excluded_reason"] = UNLINKED_REASON
            held_allocs.add(aid)

    for aid, alloc in allocations.items():
        if alloc["po_key"] in conflict_lines and alloc["excluded_reason"] is None:
            alloc["excluded_reason"] = "receipt quantity conflict on this PO line: balance uncertain, withheld"

    # Budget per PO line: eligible allocations may not exceed the open balance.
    eligible_by_line: dict[tuple[str, str], list[str]] = {}
    for aid, alloc in allocations.items():
        if alloc["excluded_reason"] is None:
            eligible_by_line.setdefault(alloc["po_key"], []).append(aid)
    for key, aids in eligible_by_line.items():
        if len(aids) > 1 or sum(allocations[a]["balance"] for a in aids) > allocations[aids[0]]["balance"]:
            for aid in aids:
                allocations[aid]["excluded_reason"] = "several shipments or more than the open PO balance; withheld until a reviewed decision"

    # 6. Installments: booked (working only) and reviewed (both projections) -------------
    def installment_record(alloc: dict[str, Any], *, reviewed_dec: dict[str, Any] | None) -> list[dict[str, Any]]:
        out = []
        if reviewed_dec is None:
            eta = alloc["eta"]
            out.append({
                "id": f"{alloc['id']}#booked",
                "allocation_id": alloc["id"],
                "shipment_id": alloc["shipment_id"],
                "po_line_id": f"{alloc['po_number']}/{alloc['po_line']}",
                "dock_eta": eta["value"],
                "timed": eta["timed"],
                "quantity": alloc["balance"],
                "reviewed": False,
                "evidence_ids": list(alloc["evidence_ids"]),
            })
            return out
        for index, row in enumerate(reviewed_dec["installments"]):
            timed = row.get("time") is not None
            value = f"{row['date']}T{row['time']}:00" if timed else row["date"]
            out.append({
                "id": f"{alloc['id']}#review-{reviewed_dec['id']}-{index + 1}",
                "allocation_id": alloc["id"],
                "shipment_id": alloc["shipment_id"],
                "po_line_id": f"{alloc['po_number']}/{alloc['po_line']}",
                "dock_eta": value,
                "timed": timed,
                "quantity": row["quantity"],
                "reviewed": True,
                "evidence_ids": list(reviewed_dec.get("evidence_ids", alloc["evidence_ids"])),
            })
        return out

    records_by_alloc: dict[str, list[dict[str, Any]]] = {}
    for aid, alloc in allocations.items():
        dec = reviewed.get(aid)
        if dec is not None:
            if aid in held_allocs:
                continue
            records = installment_record(alloc, reviewed_dec=dec)
            for rec in records:
                rec["quantity"] -= retired_by_installment.get(rec["id"], 0)
            records = [rec for rec in records if rec["quantity"] > 0]
        elif alloc["excluded_reason"] is None:
            records = installment_record(alloc, reviewed_dec=None)
        else:
            continue
        for rec in records:
            rec["overdue"] = is_overdue({"value": rec["dock_eta"], "timed": rec["timed"]}, as_of)
        records_by_alloc[aid] = records

    # Credited supply on one PO line may not exceed its open balance. Reviewed and booked allocations share it,
    # earliest arrival first (the earliest credited installment, then the allocation's ETA, then allocation order).
    # A whole allocation that no longer fits is excluded with the reason; installments are never trimmed.
    # Overdue installments earn no credit and do not use the balance. The delay scenario has no booked supply.
    order = {aid: n for n, aid in enumerate(allocations)}

    def fit_by_line(include_booked: bool) -> tuple[dict[str, list[dict[str, Any]]], set[str]]:
        by_line: dict[tuple[str, str], list[tuple[datetime, datetime, int, str, int]]] = {}
        for aid, records in records_by_alloc.items():
            if not include_booked and reviewed.get(aid) is None:
                continue
            alloc = allocations[aid]
            credited = [rec for rec in records if not rec["overdue"]]
            first = min((eta_instant({"value": rec["dock_eta"], "timed": rec["timed"]}) for rec in credited), default=datetime.max)
            arrival = eta_instant(alloc["eta"]) if alloc["eta"] else datetime.max
            need = sum(rec["quantity"] for rec in credited)
            by_line.setdefault(alloc["po_key"], []).append((first, arrival, order[aid], aid, need))
        kept: dict[str, list[dict[str, Any]]] = {}
        excess: set[str] = set()
        for items in by_line.values():
            remaining = allocations[items[0][3]]["balance"]
            for _first, _arrival, _order, aid, need in sorted(items, key=lambda t: t[:3]):
                if need <= remaining:
                    remaining -= need
                    kept[aid] = records_by_alloc[aid]
                else:
                    excess.add(aid)
        return kept, excess

    working_kept, working_excess = fit_by_line(include_booked=True)
    delay_kept, _ = fit_by_line(include_booked=False)

    working_inst: dict[str, list[dict[str, Any]]] = {}
    delay_inst: dict[str, list[dict[str, Any]]] = {}
    allocation_views: dict[str, list[dict[str, Any]]] = {}
    for aid, alloc in allocations.items():
        allocation_views.setdefault(alloc["material_id"], []).append(alloc)
        if aid in working_excess:
            alloc["excluded_reason"] = EXCESS_REASON
            continue
        if aid not in working_kept:
            continue
        mat = alloc["material_id"]
        kept = [rec for rec in working_kept[aid] if rec["quantity"] > 0]
        is_reviewed = reviewed.get(aid) is not None
        alloc["reviewed"] = is_reviewed
        alloc["unconfirmed"] = max(alloc["balance"] - sum(rec["quantity"] for rec in kept), 0) if is_reviewed else 0
        working_inst.setdefault(mat, []).extend(kept)
    for aid, records in delay_kept.items():
        kept = [rec for rec in records if rec["quantity"] > 0]
        if kept:
            delay_inst.setdefault(allocations[aid]["material_id"], []).extend(kept)

    # Post-cut receipts enter both projections as stock inflows, dated by the receipt day
    # (date-only, so they count at the next cutoff).
    for gr_number, rec in receipt_credit.items():
        inst = {
            "id": f"receipt:{gr_number}",
            "allocation_id": f"receipt:{gr_number}",
            "shipment_id": None,
            "po_line_id": f"{rec['po_key'][0]}/{rec['po_key'][1]}" if rec["po_key"] else None,
            "dock_eta": rec["at"] or rec["gr_date"],
            "timed": rec["at"] is not None,
            "quantity": rec["qty"],
            "reviewed": False,
            "overdue": False,
            "evidence_ids": [ev.add("goods_receipt", rec["row"], f"goods receipt {gr_number}: {rec['qty']} units on {rec['gr_date']}, after the stock cut", key=f"receipt|{gr_number}")],
        }
        working_inst.setdefault(rec["material_id"], []).append(inst)
        delay_inst.setdefault(rec["material_id"], []).append({**inst, "id": inst["id"]})

    # 7. Shipment status conflicts (tracker vs export) ----------------------------------
    tracker_by_ship = {t["shipment_id"]: t for t in inputs["tracker"] if t["shipment_id"]}
    conflicts_by_material: dict[str, list[dict[str, Any]]] = {}
    for ship in inputs["shipments"]:
        if ship["dest_site"] != plant:
            continue
        tracker = tracker_by_ship.get(ship["shipment_id"])
        if tracker is None:
            continue
        export_status = normalise_status(ship["status"])
        tracker_status = normalise_status(tracker["status"])
        if export_status == tracker_status:
            continue
        # An earlier, consistent tracker observation is chronological history, not an open conflict.
        if (tracker.get("observed_at") and ship.get("updated_at")
                and tracker["observed_at"]["value"] < ship["updated_at"]["value"]
                and STATUS_RANK.get(tracker_status) is not None
                and STATUS_RANK.get(export_status) is not None
                and STATUS_RANK[tracker_status] <= STATUS_RANK[export_status]):
            continue
        version = f"conf-{ship['shipment_id']}-{_sha(f'{tracker_status}|{export_status}|{tracker['observed_at']}')}"
        t_ev = ev.add("tracker", tracker["row"], f"Tracker {ship['shipment_id']}: status '{tracker['status']}', ETA {tracker['eta']['value'] if tracker['eta'] else 'unknown'}, observation time unknown", key=f"tracker|{ship['shipment_id']}")
        e_ev = ev.add("shipment", ship["row"], f"Shipment export {ship['shipment_id']}: status '{ship['status']}', updated {(ship.get('updated_at') or {}).get('value')}", (ship.get('updated_at') or {}).get('value'), key=f"shipment-export|{ship['shipment_id']}")
        claims = [
            {"id": f"{version}#tracker", "scope": "shipment", "poLineId": None, "shipmentId": ship["shipment_id"],
             "type": "shipment_status", "status": tracker_status, "date": None, "time": None, "quantity": None,
             "evidenceIds": [t_ev], "source": "tracker", "observedAt": (tracker.get("observed_at") or {}).get("value")},
            {"id": f"{version}#export", "scope": "shipment", "poLineId": None, "shipmentId": ship["shipment_id"],
             "type": "shipment_status", "status": export_status, "date": None, "time": None, "quantity": None,
             "evidenceIds": [e_ev], "source": "shipment_export",
             "observedAt": (ship.get("updated_at") or {}).get("value")},
        ]
        conflict = {
            "id": version,
            "shipmentId": ship["shipment_id"],
            "claimIds": [c["id"] for c in claims],
            "claims": claims,
            "kind": "shipment_status",
            "status": "open",
            "selectedClaimId": None,
            "reason": f"Tracker says '{tracker['status']}' with no observation time; export says '{ship['status']}'. Credited supply is unchanged by this choice.",
            "evidenceIds": [t_ev, e_ev],
        }
        for mat in ship["material_ids"]:
            conflicts_by_material.setdefault(mat, []).append(conflict)

    # 8. Build each case ----------------------------------------------------------------------
    cases: dict[str, dict[str, Any]] = {}
    materials = sorted(set(demand_rows) | set(unknown_bom))
    for mat in materials:
        has_demand = any(demand_on(mat, d) for d in horizon_dates) or mat in unknown_bom
        if not has_demand:
            continue
        case_id = f"{plant}:{mat}:{week}"
        unavailable = data_missing.get(mat)
        stock_total = 0
        stock_ev: list[str] = []
        if mat in unknown_bom:
            unavailable = unavailable or unknown_bom[mat]
        if mat not in stock_by_material:
            unavailable = unavailable or "no current stock row for this material in the latest snapshot"
        else:
            lots = stock_by_material[mat]["lots"]
            for batch, values in lots.items():
                if len(values) > 1:
                    unavailable = unavailable or f"batch {batch} has conflicting quantities in one snapshot"
                    break
            else:
                stock_total = sum(next(iter(v)) for v in lots.values())
            for srow in stock_by_material[mat]["rows"]:
                stock_ev.append(ev.add("stock", srow["row"], f"{srow['material_id']} batch {srow['batch'] or '(blank)'}: {srow['quantity']} on {srow['snapshot_date']}", key=f"stock|{srow['material_id']}|{srow['batch']}|{srow['snapshot_date']}"))
            if stock_total < 0:
                unavailable = unavailable or "negative stock"

        demand_ev: list[str] = []
        for product, rows in (demand_rows.get(mat, {}).get("products", {}).items()):
            if product in plan_rows:
                demand_ev.append(ev.add("plan", plan_rows[product], f"{product}: {product_pumps[product]} pumps per day", key=f"plan|{product}"))
            for row in rows:
                demand_ev.append(ev.add("bom", row["row"], f"{row['parent_id']} uses {row['child_id']} x{row['qty_per']} valid {row['valid_from']} to {row['valid_to']}", key=f"bom|{row['parent_id']}|{row['child_id']}|{row['valid_from']}|{row['valid_to']}"))
        for note_row in inputs["supplier_notes"]:
            if note_row["component_id"] == mat and FITTED_RE.search(note_row["note"]):
                demand_ev.append(ev.add("supplier_note", note_row["row"], note_row["note"], key=f"supplier-note|{note_row['component_id']}"))

        def project(installments: list[dict[str, Any]], label: str) -> dict[str, Any] | None:
            if unavailable:
                return None
            sims = []
            for rec in installments:
                if rec.get("overdue"):
                    continue
                cut = first_cutoff_at_or_after(eta_instant({"value": rec["dock_eta"], "timed": rec["timed"]}), workweek)
                cut = max(cut, first_sim)
                sims.append({**rec, "cut": cut})
            days, first_short, deficit = _simulate(stock_total, sim_dates, lambda d: demand_on(mat, d) or 0, sims, plan_start, plan_end, active_from)
            credited = []
            for rec in installments:
                if rec.get("overdue"):
                    status, reason, cdate = "excluded", "overdue: source time passed this ETA; no supply is credited until newer evidence sets a future dock ETA", None
                else:
                    cut = first_cutoff_at_or_after(eta_instant({"value": rec["dock_eta"], "timed": rec["timed"]}), workweek)
                    cut = max(cut, first_sim)
                    in_horizon = plan_start <= cut.date() <= plan_end
                    status = "credited" if in_horizon else "scheduled"
                    if rec["reviewed"]:
                        reason = "reviewed commitment"
                    elif rec["id"].startswith("receipt:"):
                        reason = "goods receipt after the stock cut"
                    else:
                        reason = "booked dock arrival in the working projection"
                    cdate = cut.date().isoformat() if in_horizon else None
                credited.append({
                    "id": rec["id"], "allocationId": rec["allocation_id"], "poLineId": rec["po_line_id"],
                    "shipmentId": rec["shipment_id"], "dockEta": rec["dock_eta"], "creditedDate": cdate,
                    "quantity": rec["quantity"], "status": status, "reason": reason, "evidenceIds": rec["evidence_ids"],
                })
            return {
                "label": label,
                "asOf": as_of.isoformat(timespec="seconds"),
                "firstShortDay": first_short,
                "deficitUnits": deficit,
                "stockBasis": STOCK_BASIS,
                "stockEvidenceIds": stock_ev,
                "creditedInstallments": credited,
                "days": days,
                "demandEvidenceIds": demand_ev,
            }

        working = project(working_inst.get(mat, []), WORKING_LABEL)
        comparison = project(delay_inst.get(mat, []), DELAY_LABEL)

        if unavailable:
            risk, scenario, first_short, deficit = "unavailable", None, None, None
        elif working and working["firstShortDay"]:
            risk, scenario = "shortage", None
            first_short, deficit = working["firstShortDay"], working["deficitUnits"]
        elif comparison and comparison["firstShortDay"]:
            risk, scenario = "conditional", DELAY_LABEL
            first_short, deficit = comparison["firstShortDay"], comparison["deficitUnits"]
        else:
            risk, scenario, first_short, deficit = "clear", None, None, (0 if working else None)

        mat_allocs = allocation_views.get(mat, [])
        milestones, alloc_out = [], []
        for alloc in sorted(mat_allocs, key=lambda a: a["id"]):
            line = f"{alloc['po_number']}/{alloc['po_line']}"
            inst_rows = [i for i in (working or {}).get("creditedInstallments", []) if i["allocationId"] == alloc["id"]]
            overdue_only = bool(inst_rows) and all(i["status"] == "excluded" for i in inst_rows)
            if alloc["excluded_reason"] and not alloc.get("reviewed"):
                status = "excluded"
            elif overdue_only:
                status = "excluded"
                alloc["excluded_reason"] = inst_rows[0]["reason"]
            elif alloc.get("reviewed") and alloc.get("unconfirmed", 0) > 0:
                status = "unconfirmed"
            else:
                status = "credited"
            alloc_out.append({
                "id": alloc["id"], "poLineId": line, "shipmentId": alloc["shipment_id"],
                "quantity": alloc["balance"], "unconfirmedUnits": alloc.get("unconfirmed", 0),
                "status": status, "reason": alloc["excluded_reason"] or ("reviewed decision" if alloc.get("reviewed") else "booked dock arrival"),
                "evidenceIds": alloc["evidence_ids"],
                "installments": [
                    {"id": i["id"], "dockEta": i["dockEta"], "creditedDate": i["creditedDate"], "quantity": i["quantity"],
                     "status": i["status"], "reason": i["reason"], "evidenceIds": i["evidenceIds"]}
                    for i in inst_rows
                ],
                "supplierId": alloc["supplier_id"],
                "promised": alloc["promised"],
            })
            milestones.append({
                "id": f"{alloc['id']}#{alloc['milestone']}", "scope": "allocation", "poLineId": line,
                "shipmentId": alloc["shipment_id"], "type": alloc["milestone"], "status": alloc["status"],
                "date": alloc["eta"]["value"][:10] if alloc["eta"] else None,
                "time": alloc["eta"]["value"][11:16] if alloc["eta"] and alloc["eta"]["timed"] else None,
                "quantity": alloc["balance"], "evidenceIds": alloc["evidence_ids"], "source": "shipment_export", "observedAt": None,
            })
            if alloc["promised"]:
                milestones.append({
                    "id": f"{alloc['id']}#promised", "scope": "po_line", "poLineId": line, "shipmentId": None,
                    "type": "promised", "status": "open", "date": alloc["promised"], "time": None,
                    "quantity": alloc["balance"], "evidenceIds": alloc["evidence_ids"][:1], "source": "purchase_order", "observedAt": None,
                })

        # Next dock ETA comes from the working projection after overdue and reviewed handling.
        next_dock = min(
            (i["dockEta"] for a in alloc_out for i in a["installments"] if i["status"] in ("credited", "scheduled")),
            default=None,
        )

        case_conflicts = conflicts_by_material.get(mat, [])
        for conflict in case_conflicts:
            ledger = {d["target_id"]: d for d in (decisions or []) if d.get("target_type") == "conflict"}
            if conflict["id"] in ledger:
                conflict["status"] = "selected"
                conflict["selectedClaimId"] = ledger[conflict["id"]]["selected_claim_id"]

        cases[case_id] = {
            "id": case_id,
            "materialId": mat,
            "materialName": (inputs["components"].get(mat) or {}).get("description") or None,
            "plant": plant,
            "risk": risk,
            "riskScenario": scenario,
            "unavailableReason": unavailable,
            "firstShortDay": first_short,
            "deficitUnits": deficit,
            "affectedLines": sorted({a["poLineId"] for a in alloc_out}),
            "nextDockEta": next_dock,
            "asOf": as_of.isoformat(timespec="seconds"),
            "stockCutoff": stock_cut.isoformat(timespec="seconds"),
            "working": working,
            "comparison": comparison,
            "milestones": milestones,
            "allocations": alloc_out,
            "conflicts": case_conflicts,
            "evidenceIds": sorted(set(stock_ev + demand_ev + [e for a in alloc_out for e in a["evidenceIds"]] + [e for c in case_conflicts for e in c["evidenceIds"]])),
        }

    return {
        "asOf": as_of.isoformat(timespec="seconds"),
        "stockCutoff": stock_cut.isoformat(timespec="seconds"),
        "cases": cases,
        "diagnostics": diagnostics,
        "evidence": ev.records,
    }


def _simulate(
    stock_open: int,
    sim_dates: list[date],
    demand_on,
    installments: list[dict[str, Any]],
    plan_start: date,
    plan_end: date,
    active_from: datetime,
) -> tuple[list[dict[str, Any]], str | None, int]:
    days: list[dict[str, Any]] = []
    prev_closing = stock_open
    first_short: str | None = None
    deficit = 0
    for day in sim_dates:
        cutoff = datetime.combine(day, PRODUCTION_CUTOFF)
        counted = [i for i in installments if i["cut"] == cutoff]
        inbound = sum(i["quantity"] for i in counted)
        demand = demand_on(day)
        opening = prev_closing + inbound
        closing = max(opening - demand, 0)
        unmet = max(demand - opening, 0)
        if day < plan_start or day > plan_end:
            prev_closing = closing
            continue
        phase = "active" if cutoff >= active_from else "prior_projection"
        if phase == "active" and unmet > 0:
            deficit += unmet
            first_short = first_short or day.isoformat()
        days.append({
            "date": day.isoformat(),
            "opening": opening,
            "inbound": inbound,
            "demand": demand,
            "closing": closing,
            "unmet": unmet,
            "phase": phase,
            "demandEvidenceIds": [],
            "countedInstallmentIds": [i["id"] for i in counted],
            "receiptEvidenceIds": [],
        })
        prev_closing = closing
    return days, first_short, deficit


# ---------------------------------------------------------------- review helpers


def preview_candidate_ok(allocation: dict[str, Any], installments: list[dict[str, Any]]) -> str | None:
    """Return a reason when a candidate split is not allowed for this allocation."""
    if not installments:
        return "at least one installment is required"
    if any(i["quantity"] <= 0 for i in installments):
        return "quantities must be positive"
    if sum(i["quantity"] for i in installments) > allocation["balance"]:
        return "quantities exceed the open PO balance"
    return None


def to_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
