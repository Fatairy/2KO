"""Pump throughput per day, built on the radar's inputs (HACKATHON_PLAN.md section 15, checkpoint D).

A pump needs all its parts, so on each production day it runs only as far as its scarcest part allows.
Parts that several pumps share draw on one stock. Behaviour follows the design prototype
(design/ux/index.html v9, branch claude/design-ux-57e310):

- Supply per part is usable stock plus each open delivery on the day it reaches the plant.
- A delivery is *certain* when it has a plant arrival we can count on: a road booking to the plant, an air
  booking or customs clearance, or a truck slot for a container already at the port. A sea container with
  only a port ETA (or a delayed one) is *unconfirmed* and is placed PORT_TO_DOCK_DAYS after its port ETA.
- Each day, every pump draws the W51 plan rate. Certain supply is used first; an unconfirmed delivery only
  fills what nothing certain can (the prototype's pegging rule).
- A pump-day is `certain` when every part is covered by certain supply, `unconfirmed` when it is covered only
  with an unconfirmed delivery, `short` otherwise. On a shared part without an allocation decision, each pump
  gets a pro-rata share; an allocation choice (preview only, no write-back in checkpoint D) serves pumps in
  the chosen order.
- Usable stock excludes lots that failed incoming inspection (an inspection report naming the goods receipt
  and "does not meet AQL" or "reject"). Components a supplier fits into another part are left out with a note.

Pure: inputs (import_acme.load_inputs) + holds in, a dict out. The route in main.py adds the holds read from
the receiving folder.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from .radar import FITTED_RE, Evidence

HORIZON_WORKDAYS = 8  # Mon 14 to Wed 23 Dec for W51: the window the design's pump view shows
PORT_TO_DOCK_DAYS = 2  # port ETA to plant dock for a sea container without a dock date (prototype rule)
CERTAIN_AIR = {"booked", "customs", "in_transit", "arrived"}
CERTAIN_ROAD = {"booked", "in_transit", "in_delivery"}
DONE = {"delivered", "received", "cancelled"}
SLOT_RE = re.compile(r"truck slot\s+(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
FAILED_RE = re.compile(r"does not meet AQL|lot (?:is )?rejected|failed (?:incoming )?inspection", re.IGNORECASE)
GR_RE = re.compile(r"inspection_report_(\d+)\.pdf$")

# Engineering changes that matter on the pump page (acme/context/engineering_change_ECN-2026-118_119.pdf).
ECN_FILE = "acme/context/engineering_change_ECN-2026-118_119.pdf"
ECN_NOTES = {
    "CMP-ECP-003": ("ECN-2026-118", "Impeller moves to rev C from 14 Dec (reinforced hub). Stock and open POs to rev B may be used up; "
                    "new POs to rev C only, confirmed in writing by the supplier."),
    "CMP-ECP-011": ("ECN-2026-119", "HV warning label moves from rev A to rev B from 14 Dec (updated text). Stock and open POs to rev A "
                    "may be used up; new POs to rev B only."),
}
STATE_RANK = {"certain": 0, "unconfirmed": 1, "short": 2}


def short_name(product_id: str) -> str:
    return product_id.replace("FG-", "")


def day_label(iso: str) -> str:
    """'2026-12-23' -> 'Wed 23 Dec'."""
    return date.fromisoformat(iso).strftime("%a %d %b").replace(" 0", " ")


# ---------------------------------------------------------------- holds (failed lots)


def read_holds(data_dir: str | Path | None, plant: str) -> list[dict[str, Any]]:
    """Failed incoming-inspection lots from acme/receiving/<plant>/inspection_report_<gr>.pdf.

    A report counts as a hold when its text says the lot does not meet AQL or is rejected. Returns
    [{grNumber, text, locator}]; unreadable files are skipped.
    """
    if not data_dir:
        return []
    folder = Path(data_dir) / "acme" / "receiving" / plant
    if not folder.is_dir():
        return []
    holds = []
    for path in sorted(folder.glob("inspection_report_*.pdf")):
        match = GR_RE.search(path.name)
        if not match:
            continue
        try:
            import pymupdf  # local import: optional for the pure computation

            with pymupdf.open(path) as doc:
                text = "".join(page.get_text() for page in doc)
        except Exception:  # noqa: BLE001 - a broken report must not break the page
            continue
        found = FAILED_RE.search(text)
        if not found:
            continue
        line = next((ln.strip() for ln in text.splitlines() if FAILED_RE.search(ln)), found.group(0))
        holds.append({"grNumber": match.group(1), "text": line, "locator": f"acme/receiving/{plant}/{path.name}"})
    return holds


# ---------------------------------------------------------------- the computation


def _workdays(start: date, count: int, workweek: set[int]) -> list[date]:
    out, day = [], start
    while len(out) < count:
        if day.weekday() in workweek:
            out.append(day)
        day += timedelta(days=1)
    return out


def _first_workday_at_or_after(day: date, workweek: set[int]) -> date:
    while day.weekday() not in workweek:
        day += timedelta(days=1)
    return day


def compute(
    inputs: dict[str, Any],
    *,
    holds: Iterable[dict[str, Any]] = (),
    allocation: dict[str, list[str]] | None = None,
    captured_at: str = "",
    horizon_workdays: int = HORIZON_WORKDAYS,
    confirmed: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Per-pump runway for the plan horizon.

    confirmed: {shipmentId: {"date": "YYYY-MM-DD", "evidenceIds": [...]}}, an arrival date a person accepted from the
    supplier's reply (supplier loop). Such a delivery counts as certain on that date.

    allocation: {materialId: [productId, ...]} serves a shared part to pumps in that order (a preview of an
    allocation decision). Returns {"asOf", "days", "pumps": {id: {...}}, "parts": {id: {...}},
    "decisions": [...], "evidence": {...}}.
    """
    ev = Evidence("local_snapshot", captured_at)
    plant = inputs["plant"]
    workweek = set(inputs["workweek"])
    plan_start = date.fromisoformat(inputs["plan_start"])
    days = _workdays(plan_start, horizon_workdays, workweek)
    allocation = allocation or {}

    # Pumps: plan rate, name, finished stock -------------------------------------------------
    names = {p["product_id"]: p.get("name") for p in inputs["products_master"]}
    master_plants = {p["product_id"]: p["plants"] for p in inputs["products_master"]}
    rate = {p["product_id"]: p["pumps_per_day"] for p in inputs["products"] if plant in master_plants.get(p["product_id"], "")}
    plan_ev = {p["product_id"]: ev.add("plan", p["row"], f"{p['product_id']}: {p['pumps_per_day']} pumps per day", key=f"plan|{p['product_id']}")
               for p in inputs["products"]}
    week_days = [d for d in days if d.isocalendar().week == plan_start.isocalendar().week]

    stock_rows = [s for s in inputs["stock"] if s["site"] == plant]
    stock_date = max(s["snapshot_date"] for s in stock_rows)
    stock_rows = [s for s in stock_rows if s["snapshot_date"] == stock_date]

    # BOM valid on the first day; supplier-fitted components are left out --------------------
    fitted: dict[str, tuple[str, dict[str, Any]]] = {}
    for note in inputs["supplier_notes"]:
        match = FITTED_RE.search(note["note"])
        if match:
            fitted[note["component_id"]] = (match.group(1), note)
    bom: dict[str, dict[str, int]] = {p: {} for p in rate}
    bom_ev: dict[tuple[str, str], str] = {}
    pump_notes: dict[str, list[dict[str, Any]]] = {p: [] for p in rate}
    for row in inputs["bom"]:
        parent, child = row["parent_id"], row["child_id"]
        if parent not in rate or not row["valid_from"] or not row["valid_to"]:
            continue
        if not (date.fromisoformat(row["valid_from"]) <= days[0] <= date.fromisoformat(row["valid_to"])):
            continue
        if child in fitted and fitted[child][0] in {r["child_id"] for r in inputs["bom"] if r["parent_id"] == parent}:
            container, note = fitted[child]
            pump_notes[parent].append({
                "kind": "left_out",
                "materialId": child,
                "text": f"{child} is left out: the supplier fits it inside {container} ({row['qty_per']} per pump), so it is never stocked here.",
                "evidenceIds": [ev.add("supplier_note", note["row"], note["note"], key=f"supplier-note|{child}")],
            })
            continue
        bom[parent][child] = bom[parent].get(child, 0) + row["qty_per"]
        bom_ev[(parent, child)] = ev.add("bom", row["row"], f"{parent} uses {child} x{row['qty_per']}", key=f"bom|{parent}|{child}|{row['valid_from']}|{row['valid_to']}")
    materials = sorted({m for parts in bom.values() for m in parts})
    users = {m: [p for p in rate if bom[p].get(m)] for m in materials}
    demand = {m: sum(bom[p][m] * rate[p] for p in users[m]) for m in materials}

    # Usable stock: lots counted once, failed lots held back ---------------------------------
    holds_by_gr = {h["grNumber"]: h for h in holds}
    parts: dict[str, dict[str, Any]] = {}
    for m in materials:
        rows = [s for s in stock_rows if s["material_id"] == m]
        lots: dict[str, int] = {}
        stock_ev, notes, held = [], [], 0
        for s in rows:
            lots.setdefault(s["batch"], s["quantity"])
            stock_ev.append(ev.add("stock", s["row"], f"{m} batch {s['batch'] or '(blank)'}: {s['quantity']} on {s['snapshot_date']}",
                                   key=f"stock|{m}|{s['batch']}|{s['snapshot_date']}"))
        for batch, qty in lots.items():
            hold = holds_by_gr.get(batch)
            if hold:
                held += qty
                notes.append({
                    "kind": "failed_lot",
                    "text": f"Lot {batch} ({qty:,} pcs) failed incoming inspection and is not counted. SAP still books it as unrestricted stock.",
                    "evidenceIds": [ev.add("inspection", hold["locator"], hold["text"], key=f"inspection|{batch}")],
                })
        if m in ECN_NOTES:
            ecn, text = ECN_NOTES[m]
            notes.append({"kind": "ecn", "text": f"{ecn}: {text}",
                          "evidenceIds": [ev.add("engineering_change", ECN_FILE, f"{ecn} {m}: {text}", key=f"ecn|{ecn}")]})
        book = sum(lots.values())
        safety = next((s.get("safety_stock") for s in rows if s.get("safety_stock") is not None), None)
        parts[m] = {
            "materialId": m,
            "name": (inputs["components"].get(m) or {}).get("description") or m,
            "bookStock": book,
            "usableStock": book - held,
            "safetyStock": safety,
            "demandPerDay": demand[m],
            "usedBy": users[m],
            "stockEvidenceIds": stock_ev,
            "notes": notes,
            "deliveries": [],
        }

    # Open PO balances per line, and each in-horizon delivery's quantity ----------------------
    received: dict[tuple[str, str], int] = {}
    seen_gr: set[tuple[str, str, str]] = set()
    for gr in inputs["receipts"]:
        if gr["plant"] != plant or not gr["po_number"] or not gr["po_line"]:
            continue
        key = (gr["gr_number"], gr["po_number"], gr["po_line"])
        if key in seen_gr:
            continue
        seen_gr.add(key)
        received[(gr["po_number"], gr["po_line"])] = received.get((gr["po_number"], gr["po_line"]), 0) + gr["qty_received"]
    po_lines = [po for po in inputs["pos"] if po["plant"] == plant and po["status"] == "open"]

    candidates = []
    for ship in inputs["shipments"]:
        if ship["dest_site"] != plant or ship["eta"] is None or ship["status"].lower() in DONE:
            continue
        arrival, certain, how = _arrival(ship, plant)
        conf = (confirmed or {}).get(ship["shipment_id"])
        if conf and conf.get("date"):
            arrival, certain, how = date.fromisoformat(conf["date"][:10]), True, f"supplier confirmed {conf['date'][:10]}"
        if arrival is None:
            continue
        candidates.append((arrival, ship, certain, how))
    candidates.sort(key=lambda c: (c[0], c[1]["shipment_id"]))
    used_lines: set[tuple[str, str]] = set()
    horizon_end = days[-1]
    for arrival, ship, certain, how in candidates:
        for m in ship["material_ids"]:
            if m not in parts:
                continue
            qty, lines, po_ev = 0, [], []
            for po in po_lines:
                key = (po["po_number"], po["po_line"])
                if po["po_number"] not in ship["po_numbers"] or po["material_id"] != m or po["supplier_id"] != ship["supplier_id"]:
                    continue
                if key in used_lines:
                    continue  # the line's balance is already on an earlier shipment
                balance = po["quantity"] - received.get(key, 0)
                if balance <= 0:
                    continue
                used_lines.add(key)
                qty += balance
                lines.append(f"{po['po_number']}/{po['po_line']}")
                po_ev.append(ev.add("purchase_order", po["row"], f"PO {po['po_number']} line {po['po_line']}: {m} x{po['quantity']}, open balance {balance}",
                                    key=f"po|{po['po_number']}|{po['po_line']}"))
            if qty <= 0:
                continue
            use_day = _first_workday_at_or_after(max(arrival, days[0]), workweek)
            ship_ev = ev.add("shipment", ship["row"], f"{ship['shipment_id']} {ship['mode']} to {ship['destination']}: eta {ship['eta']['value']}, status {ship['status']}",
                             (ship.get("updated_at") or {}).get("value"), key=f"shipment|{ship['shipment_id']}")
            parts[m]["deliveries"].append({
                "shipmentId": ship["shipment_id"],
                "mode": ship["mode"],
                "status": ship["status"],
                "qty": qty,
                "arrives": arrival.isoformat(),
                "day": use_day.isoformat() if use_day <= horizon_end else None,
                "certain": certain,
                "how": how,
                "poLines": lines,
                "supplierId": ship["supplier_id"],
                "steps": _steps(ship, plant, arrival, certain, how, ship_ev),
                "evidenceIds": [ship_ev, *po_ev, *((confirmed or {}).get(ship["shipment_id"]) or {}).get("evidenceIds", [])],
            })

    # Peg supply to the plan per part: certain first, then unconfirmed --------------------------
    peg: dict[str, list[dict[str, Any]]] = {}
    for m, part in parts.items():
        supply = [{"id": "stock", "qty": part["usableStock"], "day": days[0], "certain": True}]
        for d in part["deliveries"]:
            if d["day"]:
                supply.append({"id": d["shipmentId"], "qty": d["qty"], "day": date.fromisoformat(d["day"]), "certain": d["certain"]})
        left = [s["qty"] for s in supply]
        order = sorted(range(len(supply)), key=lambda j: (not supply[j]["certain"], supply[j]["day"]))
        rows = []
        for day in days:
            need = demand[m]
            pieces = []
            for j in order:
                s = supply[j]
                if s["day"] > day or left[j] <= 0 or need <= 0:
                    continue
                take = min(left[j], need)
                left[j] -= take
                need -= take
                pieces.append({"id": s["id"], "qty": take, "certain": s["certain"]})
            sure = sum(p["qty"] for p in pieces if p["certain"])
            covered = sum(p["qty"] for p in pieces)
            state = "short" if covered < demand[m] else ("unconfirmed" if sure < demand[m] else "certain")
            rows.append({"day": day.isoformat(), "demand": demand[m], "certain": sure, "covered": covered, "short": demand[m] - covered,
                         "state": state, "pieces": pieces})
        peg[m] = rows
        part["days"] = [{k: r[k] for k in ("day", "demand", "certain", "covered", "short", "state")} for r in rows]
        part["daysOfCover"] = round(part["usableStock"] / demand[m], 1) if demand[m] else None
        firsts = [r for r in rows if r["state"] != "certain"]
        part["certainThrough"] = days[days.index(date.fromisoformat(firsts[0]["day"])) - 1].isoformat() if firsts and firsts[0]["day"] != days[0].isoformat() else (None if firsts else days[-1].isoformat())

    def share(m: str, p: str, i: int, field: str) -> int:
        """Units of part m that pump p gets on day i from the `field` supply (certain or covered)."""
        avail = peg[m][i][field]
        need = {q: bom[q][m] * rate[q] for q in users[m]}
        order = allocation.get(m)
        if order and len(users[m]) > 1:
            for q in [*order, *[u for u in users[m] if u not in order]]:
                give = min(avail, need[q])
                if q == p:
                    return give
                avail -= give
            return 0
        total = sum(need.values())
        return need[p] if avail >= total else (avail * need[p]) // total if total else 0

    # Pump runway -------------------------------------------------------------------------------
    pumps: dict[str, dict[str, Any]] = {}
    for p in rate:
        runway = []
        for i, day in enumerate(days):
            worst, limiting, build = "certain", None, rate[p]
            for m, qty_per in bom[p].items():
                need = qty_per * rate[p]
                sure, covered = share(m, p, i, "certain"), share(m, p, i, "covered")
                state = "certain" if sure >= need else "unconfirmed" if covered >= need else "short"
                can = min(rate[p], sure // qty_per)
                if STATE_RANK[state] > STATE_RANK[worst] or (STATE_RANK[state] == STATE_RANK[worst] and state != "certain" and can < build):
                    worst, limiting = state, m
                build = min(build, can)
            depends = sorted({pc["id"] for m in ([limiting] if limiting else []) for pc in peg[m][i]["pieces"] if not pc["certain"]})
            runway.append({"day": day.isoformat(), "plan": rate[p], "buildable": build, "state": worst, "limitingPart": limiting, "dependsOn": depends})
        alone = {m: parts[m]["usableStock"] // q for m, q in bom[p].items()}
        limit = min(alone, key=lambda m: (alone[m], m))
        fg = next((s for s in stock_rows if s["material_id"] == p), None)
        first_open = next((r for r in runway if r["state"] != "certain"), None)
        pumps[p] = {
            "productId": p,
            "name": names.get(p) or p,
            "shortName": short_name(p),
            "planWeek": rate[p] * len(week_days),
            "perDay": rate[p],
            "finishedStock": fg["quantity"] if fg else 0,
            "finishedSafetyStock": fg.get("safety_stock") if fg else None,
            "canBuild": alone[limit],
            "limitingPart": limit,
            "certainUnits": sum(r["plan"] for r in runway if r["state"] == "certain"),
            "planUnits": rate[p] * len(days),
            "certainThrough": (runway[runway.index(first_open) - 1]["day"] if first_open and first_open is not runway[0] else None) if first_open else runway[-1]["day"],
            "firstOpenDay": first_open["day"] if first_open else None,
            "firstOpenState": first_open["state"] if first_open else None,
            "firstOpenPart": first_open["limitingPart"] if first_open else None,
            "dependsOn": first_open["dependsOn"] if first_open else [],
            "days": runway,
            "bom": bom[p],
            "notes": pump_notes[p],
            "evidenceIds": [plan_ev[p], *[bom_ev[(p, m)] for m in bom[p]]] + ([ev.add("stock", fg["row"], f"{p}: {fg['quantity']} finished on {fg['snapshot_date']}", key=f"stock|{p}||{fg['snapshot_date']}")] if fg else []),
        }

    decisions = _allocation_decisions(parts, peg, users, bom, rate, pumps, days, allocation)
    return {
        "asOf": stock_date,
        "days": [d.isoformat() for d in days],
        "planWeekDays": [d.isoformat() for d in week_days],
        "pumps": pumps,
        "parts": parts,
        "decisions": decisions,
        "evidence": ev.records,
    }


PAST_DISPATCH = {"in_transit", "arrived", "customs", "in_delivery", "at_port", "delayed"}
AT_PORT = {"arrived", "customs", "in_delivery", "at_port"}


def _steps(ship: dict[str, Any], plant: str, arrival: date, certain: bool, how: str, ship_ev: str) -> list[dict[str, Any]]:
    """The delivery's steps for the timeline: dispatch, port or airport, dock. Each has a date or none,
    a state (done, firm, estimate, missing) and the source it comes from."""
    status = ship["status"].lower()
    mode = ship["mode"].lower()
    eta = ship["eta"]["value"][:10]
    etd = (ship.get("etd") or "")[:10] or None
    src = "SAP shipment"
    steps = [{"key": "dispatch", "label": "dispatch", "date": etd,
              "state": "done" if status in PAST_DISPATCH else ("estimate" if etd else "missing"),
              "source": src, "evidenceIds": [ship_ev]}]
    if ship["destination"] != plant:
        where = "airport" if mode == "air" else "port"
        steps.append({"key": "port", "label": f"{where} {ship['destination']}", "date": eta,
                      "state": "done" if status in AT_PORT else "estimate", "source": src, "evidenceIds": [ship_ev]})
    known_dock = certain or ship["destination"] == plant or "slot" in how or "confirmed" in how
    steps.append({"key": "dock", "label": "dock", "date": arrival.isoformat() if known_dock else None,
                  "estimate": None if known_dock else arrival.isoformat(),
                  "state": ("firm" if certain else "estimate") if known_dock else "missing",
                  "source": src if known_dock else None, "evidenceIds": [ship_ev] if known_dock else []})
    return steps


def _arrival(ship: dict[str, Any], plant: str) -> tuple[date | None, bool, str]:
    """When a delivery reaches the plant, whether we can count on it, and why."""
    status = ship["status"].lower()
    eta = date.fromisoformat(ship["eta"]["value"][:10])
    mode = ship["mode"].lower()
    note = ship.get("note") or ""
    slot = SLOT_RE.search(note)
    if slot:
        return date.fromisoformat(slot.group(1)), True, f"truck slot {slot.group(1)}"
    if ship["destination"] == plant:
        return eta, status in CERTAIN_ROAD, f"{mode} to the plant, {status}"
    if mode == "air":
        return eta, status in CERTAIN_AIR, f"air to {ship['destination']}, {status.replace('_', ' ')}"
    dock = eta + timedelta(days=PORT_TO_DOCK_DAYS)
    return dock, False, f"port ETA {eta.isoformat()}, no dock date" + (" (delayed)" if status == "delayed" else "")


def _allocation_decisions(parts, peg, users, bom, rate, pumps, days, allocation) -> list[dict[str, Any]]:
    """A shared part whose certain supply covers some but not all pumps on a day needs an allocation choice."""
    out = []
    for m, part in parts.items():
        if len(users[m]) < 2:
            continue
        for i, row in enumerate(peg[m]):
            if row["certain"] >= row["demand"] or row["certain"] <= 0:
                continue
            need = {p: bom[p][m] * rate[p] for p in users[m]}
            depends = sorted({pc["id"] for pc in row["pieces"] if not pc["certain"]})
            # Recommend serving first the pump with the fewest days of finished stock.
            cover = {p: pumps[p]["finishedStock"] / rate[p] for p in users[m]}
            ranked = sorted(users[m], key=lambda p: (cover[p], -rate[p]))
            options = []
            for first in ranked:
                order = [first, *[p for p in ranked if p != first]]
                avail, gets = row["certain"], {}
                for p in order:
                    gets[p] = min(avail, need[p])
                    avail -= gets[p]
                options.append({
                    "id": f"{short_name(first)}-first",
                    "label": f"{short_name(first)} first",
                    "order": order,
                    "certainUnits": {p: gets[p] // bom[p][m] for p in order},
                    "effect": "; ".join(
                        f"{short_name(p)} runs {'in full' if gets[p] >= need[p] else f'{gets[p] // bom[p][m]:,} of {rate[p]:,}'} for sure"
                        for p in order),
                    "recommended": first == ranked[0],
                })
            out.append({
                "id": f"alloc-{m}-{row['day']}",
                "kind": "allocation",
                "materialId": m,
                "materialName": part["name"],
                "day": row["day"],
                "decideBy": days[i - 1].isoformat() if i > 0 else row["day"],
                "pumps": users[m],
                "need": need,
                "certainAvailable": row["certain"],
                "shortBy": row["demand"] - row["certain"],
                "dependsOn": depends,
                "headline": (f"{', '.join(short_name(p) for p in users[m])} share one stock of {part['name'].split(' (')[0].lower()}. "
                             f"On {day_label(row['day'])} certain supply covers {row['certain']:,} of {row['demand']:,}"
                             + (f" unless {', '.join(depends)} arrives." if depends else ".")),
                "reason": f"{short_name(ranked[0])} has the fewest days of finished stock ({cover[ranked[0]]:.1f}).",
                "options": options,
                "chosen": allocation.get(m, [None])[0] if allocation.get(m) else None,
                "evidenceIds": part["stockEvidenceIds"] + [e for d in part["deliveries"] if d["shipmentId"] in depends for e in d["evidenceIds"]],
            })
            break  # the first such day per part; later days follow from the same choice
    return out


# ---------------------------------------------------------------- API shapes


def list_view(result: dict[str, Any]) -> list[dict[str, Any]]:
    keys = ("productId", "name", "shortName", "planWeek", "perDay", "finishedStock", "canBuild", "limitingPart",
            "certainUnits", "planUnits", "certainThrough", "firstOpenDay", "firstOpenState", "firstOpenPart", "dependsOn")
    return [{k: p[k] for k in keys} for p in result["pumps"].values()]


def detail_view(result: dict[str, Any], product_id: str) -> dict[str, Any] | None:
    pump = result["pumps"].get(product_id)
    if pump is None:
        return None
    parts = []
    for m, qty in pump["bom"].items():
        part = result["parts"][m]
        parts.append({
            "materialId": m,
            "name": part["name"],
            "qtyPer": qty,
            "usableStock": part["usableStock"],
            "bookStock": part["bookStock"],
            "safetyStock": part["safetyStock"],
            "demandPerDay": part["demandPerDay"],
            "sharedWith": [p for p in part["usedBy"] if p != product_id],
            "deliveries": [{"day": d["day"], "arrives": d["arrives"], "qty": d["qty"], "certain": d["certain"], "shipmentId": d["shipmentId"],
                            "mode": d["mode"], "how": d["how"], "poLines": d["poLines"], "evidenceIds": d["evidenceIds"]}
                           for d in part["deliveries"]],
            "daysOfCover": part["daysOfCover"],
            "certainThrough": part["certainThrough"],
            "days": part["days"],
            "notes": part["notes"],
            "stockEvidenceIds": part["stockEvidenceIds"],
        })
    # Parts that stop being certain first come first; then the fewest days of cover.
    order = {d: i for i, d in enumerate(result["days"])}
    parts.sort(key=lambda x: (order.get(next((d["day"] for d in x["days"] if d["state"] != "certain"), ""), 99), x["daysOfCover"] or 0))
    decisions = [d for d in result["decisions"] if product_id in d["pumps"]]
    used = {e for p in parts for e in p["stockEvidenceIds"] + [i for d in p["deliveries"] for i in d["evidenceIds"]] + [i for n in p["notes"] for i in n["evidenceIds"]]}
    used |= {e for d in decisions for e in d["evidenceIds"]} | set(pump["evidenceIds"]) | {e for n in pump["notes"] for e in n["evidenceIds"]}
    summary = {k: pump[k] for k in ("productId", "name", "shortName", "planWeek", "perDay", "finishedStock", "finishedSafetyStock", "canBuild",
                                     "limitingPart", "certainUnits", "planUnits", "certainThrough", "firstOpenDay", "firstOpenState",
                                     "firstOpenPart", "dependsOn", "notes", "evidenceIds")}
    return {
        **summary,
        "asOf": result["asOf"],
        "days": pump["days"],
        "parts": parts,
        "decisions": decisions,
        "evidence": [result["evidence"][e] for e in sorted(used) if e in result["evidence"]],
    }


def supply_view(result: dict[str, Any], material_id: str) -> dict[str, Any] | None:
    """One part's supply bar: stock and each delivery on its day, plus the per-day verdict for all pumps."""
    part = result["parts"].get(material_id)
    if part is None:
        return None
    ids = set(part["stockEvidenceIds"]) | {e for d in part["deliveries"] for e in d["evidenceIds"]} | {e for n in part["notes"] for e in n["evidenceIds"]}
    return {
        "materialId": material_id,
        "name": part["name"],
        "usableStock": part["usableStock"],
        "bookStock": part["bookStock"],
        "demandPerDay": part["demandPerDay"],
        "usedBy": part["usedBy"],
        "days": part["days"],
        "deliveries": part["deliveries"],
        "notes": part["notes"],
        "stockEvidenceIds": part["stockEvidenceIds"],
        "decisions": [d for d in result["decisions"] if d["materialId"] == material_id],
        "evidence": [result["evidence"][e] for e in sorted(ids) if e in result["evidence"]],
    }
