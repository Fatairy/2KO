"""Checkpoint C: conflicts over claims. Deterministic, no AI.

A conflict is a set of claims about the same subject and field whose values differ after
normalising them (dates, number formats like "8 000" or "80:000", units, status words).
Its id is cnf:<subject type>:<subject id>:<field> (contracts/core), and it carries a status:
open -> decided (a person picked a claim, with a reason) -> reopened (the values changed since).

Three rules today (design v1.6, checkpoint C):
- oc_vs_sap       the supplier's order confirmation date vs SAP's promised date, matched on
                  PO + line (never on material alone: that was the 14-instead-of-3 bug).
- tracker_vs_erp  shipment status and port ETA: the ERP shipment export vs the manual tracker.
- scan_vs_gr      the delivery-note scan's quantity vs the SAP goods receipt for that note and
                  material. A crossed-out (superseded) value is shown beside it, never compared.

Small print vs order (round two, change 1) is not built yet.

    python -m backend.conflicts build [--db PATH]          # rebuild from the loaded claims
    python -m backend.conflicts export --out FILE [--db PATH]   # contracts/core bundle
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from .claims import _db_path, claims_bundle, now_iso
from .db import connect, get_meta, set_meta, write_txn

RULES = ("oc_vs_sap", "tracker_vs_erp", "scan_vs_gr")

# ---------------------------------------------------------------- normalising


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def norm_date(value: Any) -> str | None:
    """ISO date from 2027-02-01, 01.02.2027, 01/02/2027 (day first), 1 Feb 2027, or a timestamp."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        y, mo, d = map(int, m.groups())
    elif (m := re.match(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$", text)):
        d, mo, y = map(int, m.groups())
    elif (m := re.match(r"^(\d{1,2})\.?\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})$", text)):
        d, mo, y = int(m.group(1)), _MONTHS.get(m.group(2).lower()), int(m.group(3))
        if mo is None:
            return None
    else:
        return None
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


_UNIT = {"pcs": "pcs", "pc": "pcs", "pce": "pcs", "pieces": "pcs", "piece": "pcs", "stk": "pcs", "st": "pcs",
         "stück": "pcs", "ea": "pcs", "each": "pcs", "szt": "pcs", "件": "pcs", "个": "pcs", "ks": "pcs", "": "pcs"}


def norm_number(value: Any) -> float | None:
    """A number from 8000, "8 000", "8.000", "8,000", "80:000" (OCR of 80.000), "6,46", "19,000 pcs", "8k"."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().replace(" ", " ").replace(" ", " ")
    mult = 1.0
    m = re.match(r"^([-+]?[\d\s.,:']+)\s*([a-zäöüß件个]*)\.?$", text)
    if not m:
        return None
    digits, unit = m.group(1).strip(), m.group(2)
    if unit in ("k", "tsd", "t"):
        mult = 1000.0
    elif unit not in _UNIT:
        return None
    digits = re.sub(r"[\s']", "", digits)
    # ':' is OCR for a thousands dot; a separator followed by exactly 3 digits groups thousands.
    digits = digits.replace(":", ".")
    seps = re.findall(r"[.,]", digits)
    if seps:
        last = max(digits.rfind("."), digits.rfind(","))
        tail = digits[last + 1:]
        if len(seps) > 1 and len(set(seps)) == 2:  # 1.234,56 or 1,234.56: the last one is the decimal mark
            whole = re.sub(r"[.,]", "", digits[:last])
            digits = f"{whole}.{tail}"
        elif len(tail) == 3:  # 8.000 / 8,000 / 1.234.567: thousands
            digits = re.sub(r"[.,]", "", digits)
        else:  # 6,46 / 9.8: decimal
            digits = digits.replace(",", ".")
    try:
        return float(digits) * mult
    except ValueError:
        return None


# Status words to one stage. "delayed" is still moving: its delay shows up as an ETA conflict.
_STAGE = {
    "booked": "booked", "planned": "booked", "open": "booked",
    "in_transit": "in_transit", "transit": "in_transit", "on_water": "in_transit", "shipped": "in_transit",
    "sailing": "in_transit", "delayed": "in_transit", "late": "in_transit",
    "arrived_port": "arrived_port", "at_port": "arrived_port", "arrived": "arrived_port", "discharged": "arrived_port",
    "customs": "customs", "in_customs": "customs", "customs_clearance": "customs",
    "in_delivery": "in_delivery", "out_for_delivery": "in_delivery", "on_truck": "in_delivery",
    "delivered": "delivered", "received": "delivered",
}


def norm_status(value: Any) -> str | None:
    if value is None:
        return None
    key = re.sub(r"[\s\-]+", "_", str(value).strip().lower())
    return _STAGE.get(key, key or None)


STATUS_LABEL = {"booked": "booked", "in_transit": "in transit", "arrived_port": "at port", "customs": "in customs",
                "in_delivery": "in delivery", "delivered": "delivered"}


# ---------------------------------------------------------------- reading claims


def _claims(conn: sqlite3.Connection, where: str, args: Iterable[Any] = ()) -> list[dict[str, Any]]:
    rows = conn.execute(f"SELECT * FROM claims WHERE {where}", tuple(args)).fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"], "subject_type": r["subject_type"], "subject_id": r["subject_id"], "field": r["field"],
            "value": json.loads(r["value_json"]), "unit": r["unit"], "milestone": r["milestone"], "quote": r["quote"],
            "verification": r["verification"], "meaning": r["meaning"] or "",
            "method": json.loads(r["extracted_by_json"]).get("method"),
        })
    return out


def _evidence_ids(conn: sqlite3.Connection, claim_ids: list[str]) -> list[str]:
    out: list[str] = []
    for cid in claim_ids:
        for r in conn.execute("SELECT evidence_id FROM claim_evidence WHERE claim_id = ? ORDER BY position", (cid,)):
            if r["evidence_id"] not in out:
                out.append(r["evidence_id"])
    return out


def _tag(claim_id: str) -> str:
    return claim_id.rsplit(":", 1)[-1]


def _fmt_int(n: float) -> str:
    return f"{int(n):,}" if float(n).is_integer() else f"{n:,}"


# ---------------------------------------------------------------- rules


def _found(rule: str, kind: str, stype: str, sid: str, field: str, sides: list[dict], reason: str, delta: str | None,
           facts: dict[str, Any], normalised: list[Any], context: list[dict] | None = None, suffix: str | None = None) -> dict[str, Any]:
    return {
        "id": f"cnf:{stype}:{sid}:{suffix or field}", "rule": rule, "kind": kind, "subject_type": stype, "subject_id": sid,
        "field": field, "claim_ids": [c["id"] for c in sides], "context_ids": [c["id"] for c in (context or [])],
        "reason": reason, "delta": delta, "facts": facts,
        "fingerprint": hashlib.sha256(json.dumps([[c["id"] for c in sides], normalised], default=str).encode()).hexdigest()[:16],
    }


def rule_oc_vs_sap(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """OC 'Confirmed' date vs SAP promised date on the same PO line, when the OC names the line's material."""
    out = []
    ocs = _claims(conn, "subject_type = 'po_line' AND field = 'date' AND milestone = 'confirmed' AND verification != 'superseded'")
    by_line: dict[str, list[dict]] = defaultdict(list)
    for c in ocs:
        by_line[c["subject_id"]].append(c)
    for line, oc_claims in sorted(by_line.items()):
        sap = _claims(conn, "id = ?", (f"clm:po_line:{line}:date:sap",))
        if not sap or sap[0]["milestone"] != "promised":
            continue
        sap_c = sap[0]
        facts = {r["field"]: r["value"] for r in _claims(
            conn, "subject_type = 'po_line' AND subject_id = ? AND field IN ('material','supplier','status','quantity') AND id LIKE '%:sap'", (line,))}
        oc_mats = {r["value"] for r in _claims(
            conn, "subject_type = 'po_line' AND subject_id = ? AND field = 'material' AND id NOT LIKE '%:sap'", (line,))}
        if oc_mats and facts.get("material") and facts["material"] not in oc_mats:
            continue  # the OC line names another material: a matching problem, not a date conflict
        promised = norm_date(sap_c["value"])
        differing = [c for c in oc_claims if norm_date(c["value"]) and norm_date(c["value"]) != promised]
        if not promised or not differing:
            continue
        oc = differing[0]
        confirmed = norm_date(oc["value"])
        days = (date.fromisoformat(confirmed) - date.fromisoformat(promised)).days
        delta = f"{days:+d} d"
        oc_no = re.search(r"OC (\S+)", oc["meaning"])
        facts = {**facts, "poLine": line, "lineStatus": facts.get("status"), "history": facts.get("status") == "delivered",
                 "oc": oc_no.group(1) if oc_no else None}
        reason = f"SAP promised {promised}; supplier OC confirms {confirmed} ({days:+d} days)"
        out.append(_found("oc_vs_sap", "date", "po_line", line, "date", [sap_c, *differing], reason, delta, facts,
                          [promised, *[norm_date(c["value"]) for c in differing]]))
    return out


def rule_tracker_vs_erp(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """ERP shipment export vs the manual tracker: status (as a stage) and port ETA."""
    out = []
    erp = _claims(conn, "subject_type = 'shipment' AND milestone = 'port_eta' AND field IN ('status','date') AND id LIKE '%:erp'")
    for e in sorted(erp, key=lambda c: c["id"]):
        t = _claims(conn, "id = ?", (e["id"][: -len(":erp")] + ":tracker",))
        if not t:
            continue
        t = t[0]
        sid = e["subject_id"]
        facts = {r["field"]: r["value"] for r in _claims(
            conn, "subject_type = 'shipment' AND subject_id = ? AND field IN ('reference','po_numbers') AND id LIKE '%:erp'", (sid,))}
        facts["shipment"] = sid
        if e["field"] == "status":
            a, b = norm_status(e["value"]), norm_status(t["value"])
            if a == b:
                continue
            reason = (f"ERP shipment export says {STATUS_LABEL.get(a, a)} ({e['meaning'].split('updated ')[-1] if 'updated' in e['meaning'] else 'no time'}); "
                      f"tracker v37 says {STATUS_LABEL.get(b, b)} (no timestamp)")
            out.append(_found("tracker_vs_erp", "status", "shipment", sid, "status", [e, t], reason, "≠", facts, [a, b]))
        else:
            a, b = norm_date(e["value"]), norm_date(t["value"])
            if not a or not b or a == b:
                continue
            days = (date.fromisoformat(b) - date.fromisoformat(a)).days  # right minus left, as on the card
            reason = f"ERP shipment export ETA {a}; tracker v37 ETA {b} ({days:+d} days)"
            out.append(_found("tracker_vs_erp", "date", "shipment", sid, "date", [e, t], reason, f"{days:+d} d", facts, [a, b]))
    return out


_MAT = re.compile(r"^(CMP|PR|MAT|ACM)-[A-Z0-9-]+$")


def _note_material(c: dict[str, Any], note_material: str | None) -> str | None:
    tag = _tag(c["id"]).split("#")[0]
    if _MAT.match(tag):
        return tag
    m = re.search(r"material (\S+?)[;,\s]", c["meaning"] + " ")
    return m.group(1) if m else note_material


def rule_scan_vs_gr(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Delivery-note scan quantity vs the SAP goods receipts posted against that note, per material.

    A supplier may print its own part number (ProRotor prints PR-RA-2207 for CMP-ECP-004). When a note's
    printed parts and its receipts' materials don't match by name, they are paired one to one, or by the
    mapping learned from notes where that pairing was unambiguous. Superseded (crossed-out) values are
    never compared; they travel with the conflict as context.
    """
    grs: dict[str, dict[str, Any]] = defaultdict(dict)
    for c in _claims(conn, "subject_type = 'goods_receipt' AND field IN ('delivery_note','material','received_qty','po_line') AND id LIKE '%:sap'"):
        grs[c["subject_id"]][c["field"]] = c["value"]
        if c["field"] == "received_qty":
            grs[c["subject_id"]]["claim"] = c
    by_note: dict[str, list[dict]] = defaultdict(list)
    for gid, g in grs.items():
        if g.get("delivery_note") and g.get("claim"):
            by_note[g["delivery_note"]].append({**g, "gr": gid})

    notes: dict[str, dict[str, Any]] = {}
    for c in _claims(conn, "subject_type = 'delivery_note' AND field IN ('quantity','material','supplier')"):
        n = notes.setdefault(c["subject_id"], {"qty": [], "material": None, "supplier": None})
        if c["field"] == "quantity":
            n["qty"].append(c)
        else:
            n[c["field"]] = c["value"]

    def groups(note_id: str) -> tuple[dict[str, list[dict]], dict[str, list[dict]], dict[str, list[dict]]]:
        n = notes[note_id]
        printed: dict[str, list[dict]] = defaultdict(list)
        crossed: dict[str, list[dict]] = defaultdict(list)
        for c in n["qty"]:
            mat = _note_material(c, n["material"]) or "?"
            (crossed if c["verification"] == "superseded" else printed)[mat].append(c)
        booked: dict[str, list[dict]] = defaultdict(list)
        for g in by_note.get(note_id, []):
            booked[g.get("material") or "?"].append(g)
        return printed, crossed, booked

    # Learn supplier part -> material from notes with exactly one unmatched part and one unmatched material.
    learned: dict[str, str] = {}
    for note_id in notes:
        printed, _, booked = groups(note_id)
        left_p = [m for m in printed if m not in booked]
        left_b = [m for m in booked if m not in printed]
        if len(left_p) == 1 and len(left_b) == 1:
            learned.setdefault(left_p[0], left_b[0])

    out = []
    for note_id in sorted(notes):
        printed, crossed, booked = groups(note_id)
        if not booked:
            continue  # nothing posted against this note yet: nothing to compare
        pairs: dict[str, str] = {m: m for m in printed if m in booked}
        left_p = [m for m in printed if m not in pairs]
        left_b = [m for m in booked if m not in pairs.values()]
        for p in list(left_p):
            if len(left_p) > 1 and learned.get(p) in left_b:
                pairs[p] = learned[p]
                left_p.remove(p); left_b.remove(learned[p])
        if len(left_p) == 1 and len(left_b) == 1:  # one part and one material left: they belong together
            pairs[left_p[0]] = left_b[0]
        multi = len(pairs) > 1
        for part, mat in sorted(pairs.items()):
            scan = printed[part]
            gr_list = booked[mat]
            scan_qty = sum(norm_number(c["value"]) or 0 for c in scan)
            gr_qty = sum(norm_number(g["received_qty"]) or 0 for g in gr_list)
            if scan_qty == gr_qty:
                continue
            gr_claims = [g["claim"] for g in gr_list]
            if gr_qty and scan_qty and max(gr_qty, scan_qty) / min(gr_qty, scan_qty) in (10, 100, 1000):
                delta = f"×{int(max(gr_qty, scan_qty) / min(gr_qty, scan_qty))}"
            else:
                delta = f"{scan_qty - gr_qty:+,.0f} pcs"
            gr_names = ", ".join(g["gr"] for g in gr_list)
            reason = f"SAP goods receipt {gr_names} booked {_fmt_int(gr_qty)}; the delivery note says {_fmt_int(scan_qty)}"
            if crossed.get(part):
                reason += f" (printed {', '.join(_fmt_int(norm_number(c['value']) or 0) for c in crossed[part])} crossed out)"
            facts = {"deliveryNote": note_id, "material": mat, "printedPart": part if part != mat else None,
                     "supplier": notes[note_id]["supplier"], "goodsReceipts": [g["gr"] for g in gr_list],
                     "poLines": sorted({g.get("po_line") for g in gr_list if g.get("po_line")}),
                     "short": gr_qty < scan_qty, "overBooked": gr_qty > scan_qty}
            field = "quantity"
            out.append(_found("scan_vs_gr", "quantity", "delivery_note", note_id, field, [*gr_claims, *scan], reason, delta, facts,
                              [gr_qty, scan_qty], context=crossed.get(part), suffix=f"{field}[{mat}]" if multi else None))
    return out


def detect(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return rule_oc_vs_sap(conn) + rule_tracker_vs_erp(conn) + rule_scan_vs_gr(conn)


# ---------------------------------------------------------------- storing


def build(conn: sqlite3.Connection) -> dict[str, int]:
    """Detect conflicts and store them. Decided conflicts stay decided unless their values changed."""
    found = detect(conn)
    at = now_iso()
    counts: dict[str, int] = defaultdict(int)
    with write_txn(conn):
        seen = set()
        for f in found:
            seen.add(f["id"])
            counts[f["rule"]] += 1
            ev = _evidence_ids(conn, f["claim_ids"] + f["context_ids"])
            old = conn.execute("SELECT * FROM claim_conflicts WHERE id = ?", (f["id"],)).fetchone()
            status, selected = "open", None
            if old is not None:
                status, selected = old["status"], old["selected_claim_id"]
                if old["fingerprint"] != f["fingerprint"] and status == "decided":
                    status = "reopened"
                if selected not in f["claim_ids"]:
                    selected = None
            conn.execute(
                "INSERT INTO claim_conflicts(id, kind, rule, subject_type, subject_id, field, claim_ids_json, context_ids_json, "
                "evidence_ids_json, reason, delta, facts_json, fingerprint, status, selected_claim_id, active, first_seen_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?) ON CONFLICT(id) DO UPDATE SET kind=excluded.kind, rule=excluded.rule, "
                "claim_ids_json=excluded.claim_ids_json, context_ids_json=excluded.context_ids_json, evidence_ids_json=excluded.evidence_ids_json, "
                "reason=excluded.reason, delta=excluded.delta, facts_json=excluded.facts_json, fingerprint=excluded.fingerprint, "
                "status=excluded.status, selected_claim_id=excluded.selected_claim_id, active=1, updated_at=excluded.updated_at",
                (f["id"], f["kind"], f["rule"], f["subject_type"], f["subject_id"], f["field"], json.dumps(f["claim_ids"]),
                 json.dumps(f["context_ids"]), json.dumps(ev), f["reason"], f["delta"], json.dumps(f["facts"], default=str),
                 f["fingerprint"], status, selected, at, at),
            )
        for r in conn.execute("SELECT id FROM claim_conflicts WHERE active = 1").fetchall():
            if r["id"] not in seen:
                conn.execute("UPDATE claim_conflicts SET active = 0, updated_at = ? WHERE id = ?", (at, r["id"]))
        set_meta(conn, "conflicts_built_for", get_meta(conn, "claims_loaded_at") or "")
        set_meta(conn, "conflicts_built_at", at)
    return dict(counts)


def ensure_built(conn: sqlite3.Connection) -> None:
    """Rebuild when the claims were reloaded since the last build."""
    loaded = get_meta(conn, "claims_loaded_at")
    if loaded and get_meta(conn, "conflicts_built_for") != loaded:
        build(conn)


# ---------------------------------------------------------------- reading (API shapes)


def contract(row: sqlite3.Row) -> dict[str, Any]:
    """contracts/core Conflict."""
    return {
        "id": row["id"], "kind": row["kind"], "subject": {"type": row["subject_type"], "id": row["subject_id"]},
        "field": row["field"], "claimIds": json.loads(row["claim_ids_json"]), "status": row["status"],
        "selectedClaimId": row["selected_claim_id"], "reason": row["reason"], "evidenceIds": json.loads(row["evidence_ids_json"]),
    }


def _decisions(conn: sqlite3.Connection, conflict_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM decisions WHERE case_id IS NULL AND target_type = 'conflict' AND target_id = ? ORDER BY id", (conflict_id,)
    ).fetchall()
    ev = json.loads(_decision_evidence(conn, conflict_id) or "[]")
    out = []
    for n, r in enumerate(rows, start=1):
        out.append({
            "id": f"dec:{conflict_id}:{n}", "targetType": "conflict", "targetId": conflict_id,
            "decision": "select_claim" if r["decision"] == "select_status" else r["decision"],
            "selectedClaimId": r["selected_claim_id"], "actor": r["actor"], "reason": r["reason"], "at": r["created_at"],
            "evidenceIds": ev,
        })
    return out


def _decision_evidence(conn: sqlite3.Connection, conflict_id: str) -> str | None:
    r = conn.execute("SELECT evidence_ids_json FROM claim_conflicts WHERE id = ?", (conflict_id,)).fetchone()
    return r["evidence_ids_json"] if r else None


SIDE = {  # source tag -> (role, short label) for the card
    "sap": ("order", "SAP"), "oc": ("supplier", "Supplier OC"), "erp": ("order", "ERP"), "tracker": ("other", "Tracker"),
}


def _side_label(claim: dict[str, Any]) -> tuple[str, str]:
    tag = _tag(claim["id"])
    if claim["subject"]["type"] == "goods_receipt":
        return "order", "SAP goods receipt"
    if claim["subject"]["type"] == "delivery_note":
        return "supplier", "Delivery note"
    return SIDE.get(tag, ("other", tag))


def _mail(conn: sqlite3.Connection, facts: dict[str, Any], subject_type: str, subject_id: str) -> dict[str, Any]:
    """Chase mail about this conflict's PO lines: sent, and replies received."""
    lines: set[str] = set()
    if subject_type == "po_line":
        lines.add(subject_id)
    lines.update(facts.get("poLines") or [])
    pos = [p.strip() for p in str(facts.get("po_numbers") or "").replace(";", ",").split(",") if p.strip()]
    if not lines and not pos:
        return {"sent": 0, "received": 0, "lastSentAt": None, "lastReceivedAt": None}
    where = " OR ".join(["po_line_id = ?"] * len(lines) + ["po_line_id LIKE ?"] * len(pos))
    args = [*sorted(lines), *[f"{p}/%" for p in pos]]
    sends = conn.execute(
        f"SELECT id, sent_at, approved_at, thread_id FROM sends WHERE status IN ('sent','simulated') AND ({where})", args
    ).fetchall()
    send_ids = [s["id"] for s in sends]
    received = []
    if send_ids:
        received = conn.execute(
            f"SELECT received_at FROM proposals WHERE send_id IN ({','.join('?' * len(send_ids))})", send_ids).fetchall()
    return {
        "sent": len(sends), "received": len(received),
        "lastSentAt": max((s["sent_at"] or s["approved_at"] for s in sends), default=None),
        "lastReceivedAt": max((r["received_at"] for r in received), default=None),
    }


def view(conn: sqlite3.Connection, row: sqlite3.Row, *, with_evidence: bool = False) -> dict[str, Any]:
    """The conflict for the card: contract fields plus its sides, the stamped delta, context and history."""
    c = contract(row)
    ids = c["claimIds"] + json.loads(row["context_ids_json"])
    bundle: dict[str, Any] = {"claims": [], "evidence": [], "claimColumns": {}}
    by_id: dict[str, dict] = {}
    for cid in ids:
        r = conn.execute("SELECT subject_type, subject_id FROM claims WHERE id = ?", (cid,)).fetchone()
        if r is None:
            continue
        key = (r["subject_type"], r["subject_id"])
        if key not in by_id:
            b = claims_bundle(conn, *key)
            by_id[key] = b  # type: ignore[index]
        b = by_id[key]  # type: ignore[index]
        claim = next((x for x in b["claims"] if x["id"] == cid), None)
        if claim is None:
            continue
        bundle["claims"].append(claim)
        if cid in b["claimColumns"]:
            bundle["claimColumns"][cid] = b["claimColumns"][cid]
        for e in b["evidence"]:
            if e["id"] in claim["evidenceIds"] and e["id"] not in {x["id"] for x in bundle["evidence"]}:
                bundle["evidence"].append(e)
    claims = {x["id"]: x for x in bundle["claims"]}
    facts = json.loads(row["facts_json"])

    def side(cid: str) -> dict[str, Any] | None:
        claim = claims.get(cid)
        if claim is None:
            return None
        role, label = _side_label(claim)
        first = next((e for e in bundle["evidence"] if claim["evidenceIds"] and e["id"] == claim["evidenceIds"][0]), None)
        return {"sourceType": first["sourceType"] if first else None, "excerpt": first["excerpt"] if first else None,
                "file": first["file"] if first else None,"claimId": cid, "role": role, "label": label, "value": claim["value"], "unit": claim["unit"],
                "milestone": claim["milestone"], "verification": claim["verification"], "meaning": claim["meaning"],
                "evidenceIds": claim["evidenceIds"], "column": bundle["claimColumns"].get(cid),
                "method": claim["extractedBy"]["method"]}

    out = {
        **c, "rule": row["rule"], "delta": row["delta"], "facts": facts, "active": bool(row["active"]),
        "sides": [s for s in (side(x) for x in c["claimIds"]) if s],
        "context": [s for s in (side(x) for x in json.loads(row["context_ids_json"])) if s],
        "firstSeenAt": row["first_seen_at"], "updatedAt": row["updated_at"],
        "decisions": _decisions(conn, c["id"]),
        "mail": _mail(conn, facts, row["subject_type"], row["subject_id"]),
    }
    if with_evidence:
        out["claims"] = bundle["claims"]
        out["evidence"] = bundle["evidence"]
        out["claimColumns"] = bundle["claimColumns"]
    return out


def list_conflicts(conn: sqlite3.Connection, status: str | None = None, rule: str | None = None,
                   subject: str | None = None) -> list[dict[str, Any]]:
    where, args = ["active = 1"], []
    if status:
        statuses = [s.strip() for s in status.split(",") if s.strip()]
        if "open" in statuses and "reopened" not in statuses:
            statuses.append("reopened")  # a reopened conflict is open again
        where.append(f"status IN ({','.join('?' * len(statuses))})"); args += statuses
    if rule:
        where.append("rule = ?"); args.append(rule)
    if subject:
        stype, _, sid = subject.partition(":")
        where.append("subject_type = ? AND subject_id = ?"); args += [stype, sid]
    rows = conn.execute(f"SELECT * FROM claim_conflicts WHERE {' AND '.join(where)} ORDER BY rule, id", args).fetchall()
    return [view(conn, r) for r in rows]


def get_conflict(conn: sqlite3.Connection, conflict_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM claim_conflicts WHERE id = ?", (conflict_id,)).fetchone()
    return None if row is None else view(conn, row, with_evidence=True)


class DecisionError(ValueError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


def decide(conn: sqlite3.Connection, conflict_id: str, *, selected_claim_id: str, reason: str, actor: str,
           expected_status: str | None = None) -> dict[str, Any]:
    """A person picks the claim that holds, with a reason. Written to decisions (case_id NULL) as history."""
    if not reason.strip():
        raise DecisionError(422, "reason_required", "a reason is required")
    with write_txn(conn):
        row = conn.execute("SELECT * FROM claim_conflicts WHERE id = ?", (conflict_id,)).fetchone()
        if row is None:
            raise DecisionError(404, "not_found", f"no conflict {conflict_id}")
        if expected_status and row["status"] != expected_status:
            raise DecisionError(409, "conflict_changed", f"the conflict is {row['status']} now; reload it")
        if selected_claim_id not in json.loads(row["claim_ids_json"]):
            raise DecisionError(422, "invalid_claim", "the selected claim is not part of this conflict")
        at = now_iso()
        conn.execute(
            "INSERT INTO decisions(case_id, target_type, target_id, decision, selected_claim_id, actor, reason, created_at) "
            "VALUES (NULL, 'conflict', ?, 'select_status', ?, ?, ?, ?)",
            (conflict_id, selected_claim_id, actor, reason.strip(), at),
        )
        conn.execute("UPDATE claim_conflicts SET status = 'decided', selected_claim_id = ?, updated_at = ? WHERE id = ?",
                     (selected_claim_id, at, conflict_id))
    return get_conflict(conn, conflict_id)  # type: ignore[return-value]


def export_bundle(conn: sqlite3.Connection, status: str | None = None) -> dict[str, Any]:
    """contracts/core bundle: conflicts, their claims and evidence, and their decisions."""
    rows = conn.execute("SELECT * FROM claim_conflicts WHERE active = 1 ORDER BY id").fetchall()
    if status:
        rows = [r for r in rows if r["status"] == status]
    bundle: dict[str, list] = {"evidence": [], "claims": [], "conflicts": [], "decisions": []}
    seen_c, seen_e = set(), set()
    for r in rows:
        v = view(conn, r, with_evidence=True)
        bundle["conflicts"].append(contract(r))
        bundle["decisions"] += v["decisions"]
        for c in v["claims"]:
            if c["id"] not in seen_c:
                seen_c.add(c["id"]); bundle["claims"].append(c)
        for e in v["evidence"]:
            if e["id"] not in seen_e:
                seen_e.add(e["id"]); bundle["evidence"].append(e)
    # Conflict.evidenceIds may name evidence of context claims: those claims are exported too (above).
    return bundle


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.conflicts", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--db")
    e = sub.add_parser("export"); e.add_argument("--db"); e.add_argument("--out", required=True); e.add_argument("--status")
    args = ap.parse_args(argv)
    conn = connect(_db_path(args.db))
    if args.cmd == "build":
        print(json.dumps(build(conn), indent=2, sort_keys=True))
        return 0
    bundle = export_bundle(conn, args.status)
    Path(args.out).write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(bundle['conflicts'])} conflicts, {len(bundle['claims'])} claims, {len(bundle['evidence'])} evidence to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
