"""Supplier loop (plan section 13): options -> chosen draft -> approve & send -> reply -> claims -> typed update -> accept.

One case is one subject with a disagreement worth asking the supplier about:
  * `po_date`      an open PO line whose supplier confirmation (OC) states a later date than SAP
  * `shipment_eta` a delayed shipment whose ETA moved

The AI proposes 2-4 options with one recommendation; a person picks one. An email option becomes a draft
that a person approves before the single Gmail send. The Reply Reader reads the thread, the model extracts
facts with verbatim quotes, every quote is located as a `message_span` (contracts/core) and the facts
become a call to a typed update function (`update_po_line`, `update_shipment`). That call is validated
against current state and previewed before/after; only a person's accept applies it.

Mail goes only through the Google Workspace MCP adapter (backend/mail.py). Every reply read is copied into
the `messages` table (GET /api/messages/{id}); message_span offsets index that stored body.
Shares the backend's database connection, spend ledger (chaser.reserve/settle), Gmail adapter (mail.py),
operator guard and the project cost log (backend/core/costlog.py). Its own tables are prefixed `loop_`.
"""


import csv
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import chaser, mail
from .db import write_txn

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "contracts" / "core" / "fixtures"
PO_FILE = "acme/erp/purchase_orders_2025H2-2026.csv"
GR_FILE = "acme/erp/goods_receipts.csv"
SHP_FILE = "acme/erp/open_shipments.csv"
DEFAULT_MODEL = "gpt-5.6-luna"  # experiments/extraction/RESULTS.md winner; one setting for the whole app


def model_name() -> str:
    """OPENAI_MODEL, read at call time so .env (loaded by main) applies."""
    return os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
PROMPT_VERSION = "loop-v1"
REMINDER_HOURS = float(os.environ.get("LOOP_REMINDER_HOURS", "24"))  # silence before a reminder is drafted
MAX_REMINDERS = int(os.environ.get("LOOP_MAX_REMINDERS", "2"))  # per case
POLL_SECONDS = float(os.environ.get("LOOP_POLL_SECONDS", "60"))  # background Reply Reader
BACKGROUND_ACTOR = "Reply Reader (automatic)"
_sync_lock = threading.Lock()  # the page and the background reader never read the same thread at once
SHIPMENT_STATUSES = ["booked", "in_transit", "delayed", "arrived_port", "customs", "in_delivery", "delivered"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS loop_options (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, options_json TEXT NOT NULL, reason TEXT,
    origin TEXT NOT NULL, cost_usd REAL, created_at TEXT NOT NULL, chosen_key TEXT, chosen_by TEXT, chosen_at TEXT
);
CREATE TABLE IF NOT EXISTS loop_drafts (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, options_id TEXT NOT NULL, option_key TEXT NOT NULL,
    recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, revision INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('draft', 'sent', 'rejected')), created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loop_sends (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, draft_id TEXT NOT NULL UNIQUE, draft_revision INTEGER NOT NULL,
    recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, approved_by TEXT NOT NULL, approved_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('sending', 'sent', 'simulated', 'failed', 'delivery_unknown')),
    message_id TEXT, thread_id TEXT, failure_reason TEXT
);
CREATE TABLE IF NOT EXISTS loop_replies (
    message_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, send_id TEXT, sender TEXT NOT NULL, received_at TEXT NOT NULL,
    subject TEXT, body TEXT NOT NULL, origin TEXT NOT NULL, summary TEXT, evidence_json TEXT NOT NULL,
    claims_json TEXT NOT NULL, cost_usd REAL, read_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loop_updates (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL, fn TEXT NOT NULL, args_json TEXT NOT NULL, before_json TEXT NOT NULL,
    after_json TEXT NOT NULL, warnings_json TEXT NOT NULL, evidence_ids_json TEXT NOT NULL, claim_ids_json TEXT NOT NULL,
    source TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('proposed', 'accepted', 'rejected', 'superseded')),
    decided_by TEXT, decided_at TEXT, reason TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loop_state (
    subject_type TEXT NOT NULL, subject_id TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
    update_id TEXT NOT NULL, evidence_ids_json TEXT NOT NULL, at TEXT NOT NULL,
    PRIMARY KEY (subject_type, subject_id, field)
);
CREATE TABLE IF NOT EXISTS loop_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, type TEXT NOT NULL, actor TEXT NOT NULL,
    at TEXT NOT NULL, detail_json TEXT NOT NULL
);
"""


class LoopError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _id(prefix: str, *parts: str) -> str:
    return f"{prefix}_" + hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


def _utc(local_iso: str) -> str:
    """The adapter's Europe/Berlin local time as UTC 'Z', the loop's timestamp format."""
    from zoneinfo import ZoneInfo

    moment = datetime.fromisoformat(local_iso)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("Europe/Berlin"))
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


# ------------------------------------------------------------------ ERP view


class Erp:
    """The CSV exports with their file hashes and 1-based line numbers (the contracts' table_row)."""

    def __init__(self, data_dir: str | Path):
        self.root = Path(data_dir)
        self.po = self._rows(PO_FILE)
        self.gr = self._rows(GR_FILE)
        self.shp = self._rows(SHP_FILE)
        self.suppliers = {}
        for prof in sorted(self.root.glob("suppliers/SUP-*/profile.csv")):
            with prof.open(newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    self.suppliers[r["supplier_id"]] = r

    def _rows(self, rel: str) -> dict[str, Any]:
        path = self.root / rel
        raw = path.read_bytes()
        with path.open(newline="", encoding="utf-8") as fh:
            rows = [(i, r) for i, r in enumerate(csv.DictReader(fh), start=2)]
        return {"rel": rel, "sha": hashlib.sha256(raw).hexdigest(), "rows": rows}

    def po_line(self, po_line_id: str) -> tuple[int, dict[str, str]]:
        po, _, line = po_line_id.partition("/")
        for i, r in self.po["rows"]:
            if r["po_number"] == po and r["po_line"] == line:
                return i, r
        raise LoopError(404, "po_line_not_found", f"no PO line {po_line_id}")

    def received(self, po_line_id: str) -> int:
        po, _, line = po_line_id.partition("/")
        return sum(int(float(r["qty_received"] or 0)) for _, r in self.gr["rows"] if r["po_number"] == po and r["po_line"] == line)

    def shipment(self, shipment_id: str) -> tuple[int, dict[str, str]]:
        for i, r in self.shp["rows"]:
            if r["shipment_id"] == shipment_id:
                return i, r
        raise LoopError(404, "shipment_not_found", f"no shipment {shipment_id}")

    def row_evidence(self, table: dict[str, Any], row: int, column: str, excerpt: str) -> dict[str, Any]:
        return {"id": f"ev:{table['sha'][:12]}:r{row}", "sourceType": "csv", "file": table["rel"],
                "fileHash": f"sha256:{table['sha']}",
                "locator": {"kind": "table_row", "sheet": None, "row": row, "column": column},
                "excerpt": excerpt, "observedAt": None, "capturedAt": now_iso(), "origin": "source"}


# ------------------------------------------------------------------ cases


def _overrides(conn: sqlite3.Connection, subject_type: str, subject_id: str) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT * FROM loop_state WHERE subject_type = ? AND subject_id = ?", (subject_type, subject_id))
    return {r["field"]: {"value": r["value"], "updateId": r["update_id"], "evidenceIds": json.loads(r["evidence_ids_json"]),
                         "at": r["at"]} for r in rows}


def _oc_fixture() -> dict[str, Any]:
    path = FIXTURES / "oc-later-than-sap.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"evidence": [], "claims": []}


def case_ids(erp: Erp) -> list[str]:
    ids = []
    for c in _oc_fixture()["claims"]:
        if c["subject"]["type"] == "po_line" and c["id"].endswith(":oc"):
            try:
                _, row = erp.po_line(c["subject"]["id"])
            except LoopError:
                continue
            if row["status"] == "open":
                ids.append(f"po_date:{c['subject']['id']}")
    for _, r in erp.shp["rows"]:
        if r["status"] == "delayed" and r["dest_site"] == "PLT-HAM":
            ids.append(f"shipment_eta:{r['shipment_id']}")
    return ids


def build_case(conn: sqlite3.Connection, erp: Erp, case_id: str) -> dict[str, Any]:
    """Facts, evidence and current state of one case. State = ERP row + accepted loop updates."""
    kind, _, subject_id = case_id.partition(":")
    evidence: list[dict[str, Any]] = []
    claims: list[dict[str, Any]] = []
    if kind == "po_date":
        row_no, r = erp.po_line(subject_id)
        sap_ev = erp.row_evidence(erp.po, row_no, "promised_date",
                                  f"po_number={r['po_number']}; po_line={r['po_line']}; material_id={r['material_id']}; "
                                  f"quantity={r['quantity']}; promised_date={r['promised_date']}; status={r['status']}")
        evidence.append(sap_ev)
        fx = _oc_fixture()
        oc_claim = next(c for c in fx["claims"] if c["subject"]["id"] == subject_id and c["id"].endswith(":oc"))
        evidence += [e for e in fx["evidence"] if e["id"] in oc_claim["evidenceIds"]]
        claims.append({"id": f"clm:po_line:{subject_id}:date:sap", "subject": {"type": "po_line", "id": subject_id},
                       "field": "date", "value": r["promised_date"], "valueType": "date", "unit": None, "milestone": "promised",
                       "quote": r["promised_date"], "evidenceIds": [sap_ev["id"]],
                       "extractedBy": {"method": "deterministic", "model": None, "promptVersion": None, "costUsd": None},
                       "verification": "disputed", "meaning": "SAP promised date"})
        claims.append(dict(oc_claim, verification="disputed"))
        supplier = erp.suppliers.get(r["supplier_id"], {})
        received = erp.received(subject_id)
        base = {"confirmed_date": r["promised_date"], "quantity": int(float(r["quantity"])), "status": r["status"]}
        field_ev = {"confirmed_date": [sap_ev["id"]], "quantity": [sap_ev["id"]], "status": [sap_ev["id"]]}
        facts = {"poLine": subject_id, "material": r["material_id"], "orderedQty": int(float(r["quantity"])),
                 "receivedQty": received, "orderDate": r["order_date"], "requestedDate": r["requested_date"],
                 "sapPromisedDate": r["promised_date"], "supplierConfirmedDate": oc_claim["value"],
                 "buyer": r["buyer"], "incoterm": r["incoterm"]}
        title = f"PO {subject_id}: supplier confirms {oc_claim['value']}, SAP says {r['promised_date']}"
        subject = {"type": "po_line", "id": subject_id}
        conflict = {"id": f"cnf:po_line:{subject_id}:date", "kind": "date", "subject": subject, "field": "date",
                    "claimIds": [c["id"] for c in claims], "status": "open", "selectedClaimId": None,
                    "reason": "the supplier's order confirmation states a later date than SAP",
                    "evidenceIds": [e["id"] for e in evidence]}
    elif kind == "shipment_eta":
        row_no, r = erp.shipment(subject_id)
        ev = erp.row_evidence(erp.shp, row_no, "eta", f"shipment_id={r['shipment_id']}; po_numbers={r['po_numbers']}; "
                              f"etd={r['etd']}; eta={r['eta']}; status={r['status']}; updated_at={r['updated_at']}; note={r['note']}")
        evidence.append(ev)
        claims.append({"id": f"clm:shipment:{subject_id}:eta:erp", "subject": {"type": "shipment", "id": subject_id},
                       "field": "date", "value": r["eta"], "valueType": "date", "unit": None, "milestone": "port_eta",
                       "quote": r["eta"], "evidenceIds": [ev["id"]],
                       "extractedBy": {"method": "deterministic", "model": None, "promptVersion": None, "costUsd": None},
                       "verification": "verified", "meaning": r["note"] or None})
        supplier = erp.suppliers.get(r["supplier_id"], {})
        base = {"eta": r["eta"], "status": r["status"]}
        field_ev = {"eta": [ev["id"]], "status": [ev["id"]]}
        facts = {"shipment": subject_id, "poNumbers": r["po_numbers"].split("|"), "material": r["material_ids"],
                 "mode": r["mode"], "route": f"{r['origin']} -> {r['destination']} via {r['via']}", "etd": r["etd"],
                 "eta": r["eta"], "status": r["status"], "carrierNote": r["note"], "updatedAt": r["updated_at"]}
        title = f"Shipment {subject_id} is {r['status']}: ETA {r['eta']}"
        subject = {"type": "shipment", "id": subject_id}
        conflict = None
    else:
        raise LoopError(404, "case_not_found", f"no supplier-loop case {case_id}")
    over = _overrides(conn, subject["type"], subject_id)
    state = {}
    for field, value in base.items():
        if field in over:
            state[field] = {"value": over[field]["value"], "source": "update", "updateId": over[field]["updateId"],
                            "evidenceIds": over[field]["evidenceIds"], "erpValue": value}
        else:
            state[field] = {"value": value, "source": "erp", "updateId": None, "evidenceIds": field_ev[field], "erpValue": value}
    return {"id": case_id, "kind": kind, "title": title, "subject": subject,
            "supplier": {"id": supplier.get("supplier_id"), "name": supplier.get("name"), "contactName": supplier.get("contact_name"),
                         "contactEmail": supplier.get("contact_email"), "language": supplier.get("preferred_language")},
            "facts": facts, "state": state, "evidence": evidence, "claims": claims, "conflict": conflict}


# ------------------------------------------------------------------ model calls


@dataclass
class ModelResult:
    data: dict[str, Any]
    cost_usd: float | None
    origin: str  # model | template


ModelFn = Callable[[sqlite3.Connection, str, str, dict[str, Any], dict[str, Any]], ModelResult]


def openai_key() -> str | None:
    """The key comes only from the environment (the repo .env, loaded by main)."""
    return os.environ.get("OPENAI_API_KEY") or None


def openai_call(conn: sqlite3.Connection, purpose: str, instructions: str, payload: dict[str, Any],
                schema: dict[str, Any]) -> ModelResult:
    """One Structured Outputs call under the backend's spend ledger, logged to the project cost log."""
    import httpx

    from .core import costlog

    key = openai_key()
    if not key:
        raise LoopError(409, "model_unavailable", "no OpenAI key configured")
    if os.environ.get("OPENAI_REAL_FIELDS_PERMITTED") != "yes":  # the same gate as chaser.py and the extractor
        raise LoopError(409, "openai_not_permitted", "set OPENAI_REAL_FIELDS_PERMITTED=yes in .env to send Acme fields to OpenAI")
    MODEL = model_name()
    price = costlog.price_for(MODEL)
    pair = (price["input"], price["output"]) if price else (1.0, 5.0)
    try:
        ledger = chaser.reserve(conn, f"loop_{purpose}", MODEL, pair)
    except chaser.BudgetRefused as exc:
        raise LoopError(409, "budget_refused", str(exc))
    body = {"model": MODEL, "instructions": instructions, "input": json.dumps(payload, ensure_ascii=False), "store": False,
            "reasoning": {"effort": "none"}, "max_output_tokens": 3000,
            "text": {"format": {"type": "json_schema", "name": purpose, "strict": True, "schema": schema}}}
    from .core import observability as tracing

    with tracing.generation(f"loop-{purpose}", model=MODEL, input={"instructions": instructions, "payload": payload},
                            metadata={"ledger_id": ledger, "prompt": PROMPT_VERSION}) as gen:
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post("https://api.openai.com/v1/responses", headers={"Authorization": f"Bearer {key}"}, json=body)
        except Exception as exc:
            gen.update(level="ERROR", status_message=type(exc).__name__)
            raise LoopError(502, "model_error", f"OpenAI request failed: {type(exc).__name__}")
        if resp.status_code != 200:
            if resp.status_code < 500:
                chaser.settle(conn, ledger, actual_usd=None, input_tokens=None, output_tokens=None, released=True)
            gen.update(level="ERROR", status_message=f"OpenAI HTTP {resp.status_code}")
            raise LoopError(502, "model_error", f"OpenAI returned HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        usage = data.get("usage", {})
        rec = costlog.log_usage(MODEL, usage, task=f"loop-{purpose}")
        chaser.settle(conn, ledger, actual_usd=rec["usd"] or 0.0, input_tokens=usage.get("input_tokens"),
                      output_tokens=usage.get("output_tokens"))
        out = json.loads(chaser._output_text(data))
        gen.update(output=out, usage_details={"input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0)},
                   cost_details={"total": rec["usd"] or 0.0})
    return ModelResult(out, rec["usd"], "model")


# ------------------------------------------------------------------ options

OPTIONS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["options", "recommendationReason"],
    "properties": {
        "recommendationReason": {"type": "string"},
        "options": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["key", "title", "action", "change", "costRisk", "evidenceIds", "recommended", "email"],
            "properties": {
                "key": {"type": "string"}, "title": {"type": "string"},
                "action": {"type": "string", "enum": ["email_supplier", "accept_supplier_date", "keep_sap", "escalate_internal"]},
                "change": {"type": "string"}, "costRisk": {"type": "string"},
                "evidenceIds": {"type": "array", "items": {"type": "string"}},
                "recommended": {"type": "boolean"},
                "email": {"type": ["object", "null"], "additionalProperties": False, "required": ["subject", "body"],
                          "properties": {"subject": {"type": "string"}, "body": {"type": "string"}}},
            }}},
    },
}

OPTIONS_INSTRUCTIONS = (
    "You help a procurement buyer at Acme's Hamburg plant decide what to do about one supplier case. "
    "Propose 2 to 4 distinct options. Each option states the change it makes, its cost and risk in one or two "
    "sentences, the evidence ids (only from the given evidence list) it relies on, and whether it is the one you "
    "recommend: exactly one option is recommended. Options with action email_supplier include the email to send: "
    "English, under 120 words, polite, addressed to the supplier contact by name, signed with the buyer's name and "
    "'Acme Procurement'. The email names the PO line and material, states the discrepancy with both values and where "
    "each comes from (e.g. 'your order confirmation states ..., our order requests ...'), and asks for exactly what "
    "settles the case: a firm date and the quantity for that date, and whether a partial quantity could still arrive "
    "by our date. Other actions have email null. Use only the facts given; never invent numbers, prices, dates or names."
)


def template_options(case: dict[str, Any]) -> dict[str, Any]:
    """Labelled, deterministic options when no model is available (tests, replay)."""
    f, sup, ev = case["facts"], case["supplier"], [e["id"] for e in case["evidence"]]
    first = (sup.get("contactName") or "").split(" ")[-1] or "there"
    if case["kind"] == "po_date":
        body = (f"Dear {sup.get('contactName')},\n\nYour order confirmation for PO {f['poLine']} ({f['material']}, "
                f"{f['orderedQty']:,} pcs) states {f['supplierConfirmedDate']}, while our order requests "
                f"{f['sapPromisedDate']}. Could you confirm the date you will deliver and the quantity, or tell us what "
                f"quantity could still ship by {f['sapPromisedDate']}?\n\nBest regards,\n{f['buyer']}\nAcme Procurement")
        return {"recommendationReason": "Only the supplier can say whether the earlier date is still possible.", "options": [
            {"key": "ask", "title": "Ask the supplier to confirm a firm date", "action": "email_supplier",
             "change": "No change until the supplier answers.", "costRisk": "One email; the line stays uncertain until they reply.",
             "evidenceIds": ev, "recommended": True, "email": {"subject": f"PO {f['poLine']}: please confirm delivery date", "body": body}},
            {"key": "accept", "title": f"Accept the confirmed {f['supplierConfirmedDate']}", "action": "accept_supplier_date",
             "change": f"Confirmed date becomes {f['supplierConfirmedDate']}.", "costRisk": "No email; plans one week later.",
             "evidenceIds": ev, "recommended": False, "email": None},
            {"key": "keep", "title": "Keep the SAP date", "action": "keep_sap", "change": "Nothing changes.",
             "costRisk": "Risk: the plan counts on a date the supplier has not confirmed.", "evidenceIds": ev[:1],
             "recommended": False, "email": None}]}
    body = (f"Dear {sup.get('contactName')},\n\nShipment {f['shipment']} (PO {', '.join(f['poNumbers'])}) now shows ETA "
            f"{f['eta']}. Could you confirm the new arrival date and whether the full quantity is on board?\n\n"
            f"Best regards,\nAcme Procurement")
    return {"recommendationReason": "The carrier changed the ETA; the supplier can confirm what is on board.", "options": [
        {"key": "ask", "title": "Ask the supplier to confirm ETA and quantity", "action": "email_supplier",
         "change": "No change until they reply.", "costRisk": "One email.", "evidenceIds": ev, "recommended": True,
         "email": {"subject": f"Shipment {f['shipment']}: please confirm ETA", "body": body}},
        {"key": "accept", "title": f"Accept ETA {f['eta']}", "action": "accept_supplier_date", "change": "Nothing to change.",
         "costRisk": "No confirmation of quantity.", "evidenceIds": ev, "recommended": False, "email": None}]}


def check_options(out: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    opts = out.get("options") or []
    if not 2 <= len(opts) <= 4:
        raise LoopError(502, "bad_options", f"expected 2-4 options, got {len(opts)}")
    if sum(1 for o in opts if o["recommended"]) != 1:
        raise LoopError(502, "bad_options", "exactly one option must be recommended")
    known = {e["id"] for e in case["evidence"]}
    keys = set()
    for o in opts:
        o["evidenceIds"] = [e for e in o["evidenceIds"] if e in known]
        if o["key"] in keys:
            o["key"] = f"{o['key']}-{len(keys)}"
        keys.add(o["key"])
        if o["action"] == "email_supplier" and not o.get("email"):
            raise LoopError(502, "bad_options", f"option {o['key']} emails the supplier without an email")
        if o["action"] != "email_supplier":
            o["email"] = None
    return out


# ------------------------------------------------------------------ reply extraction

REPLY_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["summary", "facts"],
    "properties": {
        "summary": {"type": "string"},
        "facts": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["field", "value", "quote", "commitment"],
            "properties": {
                "field": {"type": "string", "enum": ["confirmed_date", "quantity", "eta", "shipment_status", "partial_date", "partial_quantity"]},
                "value": {"type": "string"},
                "quote": {"type": "string"},
                "commitment": {"type": "string", "enum": ["firm", "estimate", "conditional"]},
            }}},
    },
}

REPLY_INSTRUCTIONS = (
    "Extract the facts a supplier's email reply states about the case. Fields: confirmed_date (the delivery date "
    "the supplier commits to for the PO line), quantity (pcs for that date), partial_date and partial_quantity (an "
    "earlier part-delivery), eta (shipment arrival date), shipment_status (one of: " + ", ".join(SHIPMENT_STATUSES) + "). "
    "Dates as YYYY-MM-DD, using the year of the case when the reply omits it. Quantities as plain integers. "
    "quote must be copied character for character from the reply (the shortest sentence or clause that states the "
    "value); never paraphrase. Leave out any fact the reply does not state. Ignore quoted text from our own email."
)


_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}


def rule_reader(conn: sqlite3.Connection, purpose: str, instructions: str, payload: dict[str, Any], schema: dict[str, Any]) -> ModelResult:
    """Demo-mode reader without a model: options from the template, reply facts from dates and 'pcs' by rule.

    Each fact's quote is the whole sentence it came from, so it is located like a model quote. Labelled
    'template' and cost None, so the UI and the claims (method 'deterministic') say no model read it.
    """
    if purpose == "loop_options":
        c = {"kind": "po_date" if "poLine" in payload["facts"] else "shipment_eta", "facts": payload["facts"],
             "supplier": payload["supplier"], "evidence": [{"id": e["id"]} for e in payload["evidence"]]}
        return ModelResult(template_options(c), None, "template")
    text, facts = payload["reply"], []
    year = str(payload["facts"].get("orderDate") or payload["facts"].get("etd") or "2026")[:4]
    shipment = "shipment" in payload["facts"]
    for sentence in re.findall(r"[^.!?\n]+[.!?]?", text):
        sentence = sentence.strip()
        if re.search(r"\b(check|review|will try|may|might|hope)\b", sentence, re.I):
            continue  # not a commitment
        day = None
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", sentence)
        if m:
            day = m.group(0)
        else:
            m = re.search(r"\b(\d{1,2})\.? (" + "|".join(_MONTHS) + r")(?: (\d{4}))?", sentence, re.I)
            if m:
                day = f"{m.group(3) or year}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
        qty = re.search(r"\b(\d{1,3}(?:[ ,.]\d{3})+|\d+) ?(?:pcs|pieces|units)\b", sentence, re.I)
        if day and not any(f["field"] in ("confirmed_date", "eta") for f in facts):
            facts.append({"field": "eta" if shipment else "confirmed_date", "value": day, "quote": sentence, "commitment": "firm"})
        if qty and not shipment and not any(f["field"] == "quantity" for f in facts):
            facts.append({"field": "quantity", "value": re.sub(r"\D", "", qty.group(1)), "quote": sentence, "commitment": "firm"})
    return ModelResult({"summary": "Read by rule in demo mode (no model).", "facts": facts}, None, "template")


def locate_quote(body: str, quote: str) -> tuple[int, int] | None:
    """Char span of quote in body: exact first, then ignoring runs of whitespace."""
    if not quote:
        return None
    i = body.find(quote)
    if i >= 0:
        return i, i + len(quote)
    parts = [re.escape(p) for p in quote.split()]
    if not parts:
        return None
    m = re.search(r"\s+".join(parts), body)
    return (m.start(), m.end()) if m else None


def _own_text(body: str) -> str:
    """The reply without the quoted original ('On ... wrote:' and '>' lines). Spans still index the full body."""
    cut = re.search(r"^(On .+wrote:|-{2,} ?Original Message|From: .+)$", body, flags=re.M)
    return body[: cut.start()] if cut else body


def reply_claims(case: dict[str, Any], message_id: str, body: str, out: dict[str, Any], origin: str,
                 received_at: str, cost: float | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    body_sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    own_end = len(_own_text(body))
    evidence, claims = {}, []
    facts = out.get("facts") or []
    per = round(cost / len(facts), 6) if cost and facts else None
    for n, fact in enumerate(facts):
        span = locate_quote(body[:own_end], fact["quote"])
        ev_ids = []
        if span:
            eid = f"ev:{body_sha[:12]}:m{span[0]}-{span[1]}"
            evidence[eid] = {"id": eid, "sourceType": "email", "file": f"gmail:{message_id}", "fileHash": f"sha256:{body_sha}",
                             "locator": {"kind": "message_span", "messageId": message_id, "charStart": span[0], "charEnd": span[1]},
                             "excerpt": body[span[0]:span[1]], "observedAt": received_at, "capturedAt": now_iso(), "origin": origin}
            ev_ids.append(eid)
        field = fact["field"]
        vtype = "number" if field in ("quantity", "partial_quantity") else "string" if field == "shipment_status" else "date"
        value: Any = fact["value"]
        if vtype == "number":
            digits = re.sub(r"[^\d]", "", str(value))
            value = int(digits) if digits else None
        milestone = {"confirmed_date": "confirmed", "partial_date": "confirmed", "eta": "port_eta"}.get(field)
        claims.append({"id": f"clm:{case['subject']['type']}:{case['subject']['id']}:{field}:mail:{message_id}:{n}",
                       "subject": case["subject"], "field": field, "value": value, "valueType": vtype,
                       "unit": "pcs" if vtype == "number" else None, "milestone": milestone, "quote": fact["quote"],
                       "evidenceIds": ev_ids,
                       "extractedBy": {"method": "llm" if cost is not None else "deterministic", "model": model_name() if cost is not None else None,
                                       "promptVersion": PROMPT_VERSION, "costUsd": per},
                       "verification": "verified" if span else "unverified",
                       "meaning": f"{fact['commitment']} commitment" + ("" if span else "; quote not found in the reply, a person checks it")})
    return list(evidence.values()), claims


# ------------------------------------------------------------------ typed update functions


def _iso(value: Any, name: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise LoopError(422, "invalid_update", f"{name} must be a date YYYY-MM-DD, got {value!r}")


def update_po_line(conn: sqlite3.Connection, erp: Erp, po_line_id: str, *, confirmed_date: str | None = None,
                   quantity: int | None = None, evidence_ids: list[str]) -> dict[str, Any]:
    """Propose a new confirmed date and/or quantity for an open PO line. Returns before/after; applies nothing."""
    _, row = erp.po_line(po_line_id)
    if row["status"] not in ("open", "awaiting_approval", "partially_delivered"):
        raise LoopError(422, "invalid_update", f"PO line {po_line_id} is {row['status']}")
    if not evidence_ids:
        raise LoopError(422, "invalid_update", "an update needs located evidence")
    cur = build_case(conn, erp, f"po_date:{po_line_id}")["state"] if _has_oc(po_line_id) else None
    before = {"confirmed_date": (cur or {}).get("confirmed_date", {}).get("value", row["promised_date"]),
              "quantity": int(float(row["quantity"]))}
    after, warnings = dict(before), []
    if confirmed_date is not None:
        d = _iso(confirmed_date, "confirmed_date")
        if d < row["order_date"]:
            raise LoopError(422, "invalid_update", f"confirmed date {d} is before the order date {row['order_date']}")
        if d > row["requested_date"]:
            warnings.append(f"{d} is later than the requested date {row['requested_date']}")
        after["confirmed_date"] = d
    if quantity is not None:
        q = int(quantity)
        ordered, received = int(float(row["quantity"])), erp.received(po_line_id)
        if q <= 0 or q > ordered:
            raise LoopError(422, "invalid_update", f"quantity {q} is outside the PO line (ordered {ordered})")
        if q < received:
            raise LoopError(422, "invalid_update", f"quantity {q} is below the {received} already received")
        if q < ordered:
            warnings.append(f"{ordered - q:,} pcs of the {ordered:,} ordered are not covered by this date")
        after["quantity"] = q
    if after == before:
        raise LoopError(422, "no_change", "the reply confirms the current state; nothing to update")
    return {"fn": "update_po_line", "args": {"po_line_id": po_line_id, "confirmed_date": confirmed_date, "quantity": quantity},
            "subject": {"type": "po_line", "id": po_line_id}, "before": before, "after": after, "warnings": warnings}


def update_shipment(conn: sqlite3.Connection, erp: Erp, shipment_id: str, *, eta: str | None = None,
                    status: str | None = None, evidence_ids: list[str]) -> dict[str, Any]:
    """Propose a new ETA and/or status for a shipment. Returns before/after; applies nothing."""
    _, row = erp.shipment(shipment_id)
    if not evidence_ids:
        raise LoopError(422, "invalid_update", "an update needs located evidence")
    over = _overrides(conn, "shipment", shipment_id)
    before = {"eta": over.get("eta", {}).get("value", row["eta"]), "status": over.get("status", {}).get("value", row["status"])}
    after, warnings = dict(before), []
    if eta is not None:
        d = _iso(eta, "eta")
        if d < row["etd"]:
            raise LoopError(422, "invalid_update", f"ETA {d} is before departure {row['etd']}")
        after["eta"] = d
    if status is not None:
        if status not in SHIPMENT_STATUSES:
            raise LoopError(422, "invalid_update", f"unknown shipment status {status!r}")
        if SHIPMENT_STATUSES.index(status) < SHIPMENT_STATUSES.index(before["status"]) and before["status"] != "delayed":
            warnings.append(f"status moves back from {before['status']} to {status}")
        after["status"] = status
    if after == before:
        raise LoopError(422, "no_change", "the reply confirms the current state; nothing to update")
    return {"fn": "update_shipment", "args": {"shipment_id": shipment_id, "eta": eta, "status": status},
            "subject": {"type": "shipment", "id": shipment_id}, "before": before, "after": after, "warnings": warnings}


UPDATE_FNS = {"update_po_line": update_po_line, "update_shipment": update_shipment}


def _has_oc(po_line_id: str) -> bool:
    return any(c["subject"]["id"] == po_line_id and c["id"].endswith(":oc") for c in _oc_fixture()["claims"])


def call_for_claims(case: dict[str, Any], claims: list[dict[str, Any]]) -> tuple[str, dict[str, Any], list[str], list[str]] | None:
    """The agent's update call for a reply: (fn, kwargs, evidence ids, claim ids) from verified claims only."""
    ok = [c for c in claims if c["verification"] == "verified" and c["value"] not in (None, "")]
    pick = {c["field"]: c for c in ok}
    if case["kind"] == "po_date":
        kw = {}
        if "confirmed_date" in pick:
            kw["confirmed_date"] = pick["confirmed_date"]["value"]
        if "quantity" in pick:
            kw["quantity"] = pick["quantity"]["value"]
        used = [pick[f] for f in ("confirmed_date", "quantity") if f in pick]
        fn, sid = "update_po_line", case["subject"]["id"]
        kw = {"po_line_id": sid, **kw}
    else:
        kw = {}
        if "eta" in pick:
            kw["eta"] = pick["eta"]["value"]
        if "shipment_status" in pick:
            kw["status"] = pick["shipment_status"]["value"]
        used = [pick[f] for f in ("eta", "shipment_status") if f in pick]
        fn = "update_shipment"
        kw = {"shipment_id": case["subject"]["id"], **kw}
    if not used:
        return None
    return fn, kw, sorted({e for c in used for e in c["evidenceIds"]}), [c["id"] for c in used]


# ------------------------------------------------------------------ the loop


class Loop:
    def __init__(self, conn: sqlite3.Connection, data_dir: str | Path, *, actor: str, live: bool,
                 model: ModelFn | None = None, gmail: Callable[[], Any] = mail.gmail):
        self.conn, self.erp, self.actor, self.live = conn, Erp(data_dir), actor, live
        self.model = model
        self.gmail = gmail

    def _event(self, case_id: str, etype: str, detail: dict[str, Any]) -> None:
        self.conn.execute("INSERT INTO loop_events(case_id, type, actor, at, detail_json) VALUES (?,?,?,?,?)",
                          (case_id, etype, self.actor, now_iso(), json.dumps(detail, ensure_ascii=False)))

    # ---- reads
    def list_cases(self) -> list[dict[str, Any]]:
        out = []
        for cid in case_ids(self.erp):
            c = build_case(self.conn, self.erp, cid)
            pending = self.conn.execute("SELECT COUNT(*) FROM loop_updates WHERE case_id = ? AND state = 'proposed'", (cid,)).fetchone()[0]
            out.append({"id": cid, "kind": c["kind"], "title": c["title"], "supplier": c["supplier"]["name"],
                        "pendingUpdates": pending, "reminderReady": bool(self.conn.execute("SELECT 1 FROM loop_drafts WHERE case_id = ? AND option_key = 'reminder' AND state = 'draft'", (cid,)).fetchone()), "updated": any(v["source"] == "update" for v in c["state"].values())})
        return out

    def mail_state(self, case_id: str) -> dict[str, Any] | None:
        """Where the mail of one case stands, for icons: draft, waiting, reminder_due, replied (or None)."""
        last = self.conn.execute("SELECT * FROM loop_sends WHERE case_id = ? AND status IN ('sent', 'simulated') "
                                 "ORDER BY approved_at DESC, rowid DESC LIMIT 1", (case_id,)).fetchone()
        draft = self.conn.execute("SELECT option_key FROM loop_drafts WHERE case_id = ? AND state = 'draft'", (case_id,)).fetchone()
        reply = self.conn.execute("SELECT message_id, received_at FROM loop_replies WHERE case_id = ? ORDER BY received_at DESC LIMIT 1",
                                  (case_id,)).fetchone()
        pending = self.conn.execute("SELECT id FROM loop_updates WHERE case_id = ? AND state = 'proposed'", (case_id,)).fetchone()
        if last is None and draft is None:
            return None
        replied = bool(reply and last and reply["received_at"] >= last["approved_at"])
        due = self.reminder_due(case_id)
        if replied:
            state = "replied"
        elif draft is not None:
            state = "reminder_due" if draft["option_key"] == "reminder" else "draft"
        elif due and due["isDue"]:
            state = "reminder_due"
        else:
            state = "waiting"
        return {"caseId": case_id, "state": state,
                "lastSentAt": last["approved_at"] if last else None, "lastSentMessageId": last["message_id"] if last else None,
                "lastReplyAt": reply["received_at"] if reply else None, "lastReplyMessageId": reply["message_id"] if reply else None,
                "reminderDueAt": due["dueAt"] if due else None, "pendingUpdateId": pending["id"] if pending else None}

    def mail_feed(self) -> dict[str, Any]:
        """Every supplier-loop email and reply, newest first, for the Emails and Replies pages.

        Times are Europe/Berlin with their offset ("…+01:00"), like the Chaser's mail, so the pages show the
        planner's clock and still sort correctly against Chaser rows.
        """
        from zoneinfo import ZoneInfo

        def berlin(at: str | None) -> str | None:
            if not at:
                return at
            try:
                t = datetime.fromisoformat(at.replace("Z", "+00:00"))
            except ValueError:
                return at
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            return t.astimezone(ZoneInfo("Europe/Berlin")).isoformat(timespec="seconds")

        titles: dict[str, dict[str, Any]] = {}

        def about(cid: str) -> dict[str, Any]:
            if cid not in titles:
                try:
                    c = build_case(self.conn, self.erp, cid)
                    titles[cid] = {"title": c["title"], "supplier": c["supplier"]["name"]}
                except Exception:  # a case the current data no longer has: still list its mail
                    titles[cid] = {"title": cid, "supplier": None}
            return titles[cid]

        sends = [{"id": r["id"], "caseId": r["case_id"], **about(r["case_id"]), "recipient": r["recipient"],
                  "subject": r["subject"], "status": r["status"], "approvedBy": r["approved_by"], "sentAt": berlin(r["approved_at"])}
                 for r in self.conn.execute("SELECT * FROM loop_sends WHERE status IN ('sent', 'simulated', 'delivery_unknown') "
                                            "ORDER BY approved_at DESC, rowid DESC")]
        replies = []
        for r in self.conn.execute("SELECT * FROM loop_replies ORDER BY received_at DESC, rowid DESC"):
            pending = self.conn.execute("SELECT id FROM loop_updates WHERE case_id = ? AND state = 'proposed' LIMIT 1",
                                        (r["case_id"],)).fetchone()
            replies.append({"id": r["message_id"], "caseId": r["case_id"], **about(r["case_id"]), "sender": r["sender"],
                            "subject": r["subject"], "receivedAt": berlin(r["received_at"]), "summary": r["summary"],
                            "body": (r["body"] or "")[:400], "origin": r["origin"],
                            "pendingUpdateId": pending["id"] if pending else None})
        return {"sends": sends, "replies": replies}

    def mail_states(self) -> dict[str, Any]:
        """Mail state keyed by PO line and by shipment, for the timeline (session D)."""
        out: dict[str, dict[str, Any]] = {"poLines": {}, "shipments": {}}
        # Listed cases, plus any case the timeline opened itself (an unconfirmed shipment chased from its pin).
        active = [r[0] for r in self.conn.execute("SELECT DISTINCT case_id FROM loop_drafts ORDER BY case_id")]
        for cid in dict.fromkeys(case_ids(self.erp) + active):
            st = self.mail_state(cid)
            if st is None:
                continue
            kind, _, sid = cid.partition(":")
            out["poLines" if kind == "po_date" else "shipments"][sid] = st
        return out

    def case(self, case_id: str) -> dict[str, Any]:
        c = build_case(self.conn, self.erp, case_id)
        q = lambda sql: [dict(r) for r in self.conn.execute(sql, (case_id,))]  # noqa: E731
        opts = q("SELECT * FROM loop_options WHERE case_id = ? ORDER BY created_at DESC LIMIT 1")
        c["options"] = None if not opts else {**{k: opts[0][k] for k in ("id", "reason", "origin", "chosen_key", "chosen_by", "chosen_at")},
                                              "costUsd": opts[0]["cost_usd"], "options": json.loads(opts[0]["options_json"])}
        c["drafts"] = q("SELECT * FROM loop_drafts WHERE case_id = ? ORDER BY created_at")
        c["sends"] = q("SELECT * FROM loop_sends WHERE case_id = ? ORDER BY approved_at")
        replies = q("SELECT * FROM loop_replies WHERE case_id = ? ORDER BY received_at")
        for r in replies:
            r["evidence"], r["claims"] = json.loads(r.pop("evidence_json")), json.loads(r.pop("claims_json"))
            c["evidence"] += r["evidence"]
            c["claims"] += r["claims"]
        c["replies"] = replies
        ups = q("SELECT * FROM loop_updates WHERE case_id = ? ORDER BY created_at")
        for u in ups:
            for k in ("args", "before", "after", "warnings", "evidence_ids", "claim_ids"):
                u[k] = json.loads(u.pop(f"{k}_json"))
        c["updates"] = ups
        c["reminder"] = self.reminder_due(case_id)
        c["mailState"] = self.mail_state(case_id)
        c["events"] = [{**e, "detail": json.loads(e.pop("detail_json"))} for e in q("SELECT * FROM loop_events WHERE case_id = ? ORDER BY id")]
        accepted = [u for u in ups if u["state"] == "accepted"]
        c["decisions"] = [{"id": f"dec:{u['id']}", "targetType": "proposal", "targetId": u["id"], "decision": "accept",
                           "selectedClaimId": (u["claim_ids"] or [None])[0], "actor": u["decided_by"], "reason": u["reason"] or "",
                           "at": u["decided_at"], "evidenceIds": u["evidence_ids"]} for u in accepted]
        if c["conflict"] and accepted:
            c["conflict"] = {**c["conflict"], "status": "decided", "selectedClaimId": accepted[-1]["claim_ids"][0] if accepted[-1]["claim_ids"] else None,
                             "reason": f"{accepted[-1]['decided_by']} accepted {accepted[-1]['fn']} from the supplier's reply",
                             "evidenceIds": c["conflict"]["evidenceIds"] + accepted[-1]["evidence_ids"],
                             "claimIds": c["conflict"]["claimIds"] + [x for x in accepted[-1]["claim_ids"] if x not in c["conflict"]["claimIds"]]}
        return c

    def bundle(self, case_id: str) -> dict[str, Any]:
        """The case in contracts/core shapes, for validate.py."""
        c = self.case(case_id)
        return {"evidence": list({e["id"]: e for e in c["evidence"]}.values()), "claims": c["claims"],
                "conflicts": [c["conflict"]] if c["conflict"] else [], "decisions": c["decisions"]}

    # ---- options
    def generate_options(self, case_id: str) -> dict[str, Any]:
        c = build_case(self.conn, self.erp, case_id)
        payload = {"case": c["title"], "today": date.today().isoformat(), "facts": c["facts"], "currentState": {k: v["value"] for k, v in c["state"].items()},
                   "supplier": {"name": c["supplier"]["name"], "contactName": c["supplier"]["contactName"], "language": c["supplier"]["language"]},
                   "evidence": [{"id": e["id"], "source": e["file"], "excerpt": e["excerpt"]} for e in c["evidence"]]}
        if self.model is None:
            res = ModelResult(template_options(c), None, "template")
        else:
            res = self.model(self.conn, "loop_options", OPTIONS_INSTRUCTIONS, payload, OPTIONS_SCHEMA)
        out = check_options(res.data, c)
        oid = _id("opt", case_id, now_iso(), json.dumps(out))
        with write_txn(self.conn):
            self.conn.execute("INSERT INTO loop_options(id, case_id, options_json, reason, origin, cost_usd, created_at) VALUES (?,?,?,?,?,?,?)",
                              (oid, case_id, json.dumps(out["options"], ensure_ascii=False), out["recommendationReason"], res.origin, res.cost_usd, now_iso()))
            self._event(case_id, "options_generated", {"optionsId": oid, "origin": res.origin, "costUsd": res.cost_usd,
                                                       "recommended": next(o["key"] for o in out["options"] if o["recommended"])})
        return self.case(case_id)

    def choose(self, case_id: str, options_id: str, key: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM loop_options WHERE id = ? AND case_id = ?", (options_id, case_id)).fetchone()
        if row is None:
            raise LoopError(404, "options_not_found", "no such options for this case")
        if row["chosen_key"]:
            raise LoopError(409, "already_chosen", f"option {row['chosen_key']} was already chosen")
        opt = next((o for o in json.loads(row["options_json"]) if o["key"] == key), None)
        if opt is None:
            raise LoopError(404, "option_not_found", f"no option {key}")
        c = build_case(self.conn, self.erp, case_id)
        with write_txn(self.conn):
            self.conn.execute("UPDATE loop_options SET chosen_key = ?, chosen_by = ?, chosen_at = ? WHERE id = ?",
                              (key, self.actor, now_iso(), options_id))
            self._event(case_id, "option_chosen", {"optionsId": options_id, "key": key, "action": opt["action"], "title": opt["title"]})
            if opt["action"] == "email_supplier":
                to = c["supplier"]["contactEmail"]
                if not to:
                    raise LoopError(409, "no_recipient", "the supplier has no contact email")
                did = _id("ldr", case_id, options_id, key)
                self.conn.execute("INSERT INTO loop_drafts(id, case_id, options_id, option_key, recipient, subject, body, revision, state, created_at, updated_at) "
                                  "VALUES (?,?,?,?,?,?,?,1,'draft',?,?)",
                                  (did, case_id, options_id, key, to, opt["email"]["subject"], opt["email"]["body"], now_iso(), now_iso()))
        if opt["action"] == "accept_supplier_date" and c["kind"] == "po_date":
            oc = next(cl for cl in c["claims"] if cl["id"].endswith(":oc"))
            self._propose(c, "update_po_line", {"po_line_id": c["subject"]["id"], "confirmed_date": oc["value"]},
                          oc["evidenceIds"], [oc["id"]], source=f"option:{key}")
        return self.case(case_id)

    def edit_draft(self, draft_id: str, expected_revision: int, subject: str | None, body: str | None) -> dict[str, Any]:
        d = self._draft(draft_id)
        if d["state"] != "draft":
            raise LoopError(409, "draft_terminal", f"draft is {d['state']}")
        if d["revision"] != expected_revision:
            raise LoopError(409, "stale_revision", "draft changed; reload")
        with write_txn(self.conn):
            self.conn.execute("UPDATE loop_drafts SET subject = ?, body = ?, revision = revision + 1, updated_at = ? WHERE id = ?",
                              (subject if subject is not None else d["subject"], body if body is not None else d["body"], now_iso(), draft_id))
            self._event(d["case_id"], "draft_edited", {"draftId": draft_id, "revision": expected_revision + 1})
        return self.case(d["case_id"])

    def reject_draft(self, draft_id: str, expected_revision: int) -> dict[str, Any]:
        """A person rejects a draft: nothing is sent, and the draft stays in the case history as rejected."""
        with write_txn(self.conn):
            d = self._draft(draft_id)
            if d["state"] != "draft":
                raise LoopError(409, "draft_terminal", f"draft is {d['state']}")
            if d["revision"] != expected_revision:
                raise LoopError(409, "stale_revision", "draft changed; reload")
            self.conn.execute("UPDATE loop_drafts SET state = 'rejected', updated_at = ? WHERE id = ?", (now_iso(), draft_id))
            self._event(d["case_id"], "draft_rejected", {"draftId": draft_id, "revision": expected_revision})
        return self.case(d["case_id"])

    def _draft(self, draft_id: str) -> sqlite3.Row:
        d = self.conn.execute("SELECT * FROM loop_drafts WHERE id = ?", (draft_id,)).fetchone()
        if d is None:
            raise LoopError(404, "draft_not_found", f"no draft {draft_id}")
        return d

    # ---- approve & send (one provider attempt per approved draft, never retried)
    def approve_send(self, draft_id: str, expected_revision: int) -> dict[str, Any]:
        with write_txn(self.conn):
            d = self._draft(draft_id)
            if self.conn.execute("SELECT 1 FROM loop_sends WHERE draft_id = ?", (draft_id,)).fetchone():
                raise LoopError(409, "already_sent", "this draft was already approved")
            if d["state"] != "draft":
                raise LoopError(409, "draft_terminal", f"draft is {d['state']}")
            if d["revision"] != expected_revision:
                raise LoopError(409, "stale_revision", "the draft changed since you reviewed it")
            sid = _id("lsn", draft_id)
            self.conn.execute("INSERT INTO loop_sends(id, case_id, draft_id, draft_revision, recipient, subject, body, approved_by, approved_at, status) "
                              "VALUES (?,?,?,?,?,?,?,?,?,?)", (sid, d["case_id"], draft_id, d["revision"], d["recipient"], d["subject"], d["body"],
                                                               self.actor, now_iso(), "sending" if self.live else "simulated"))
            self.conn.execute("UPDATE loop_drafts SET state = 'sent', updated_at = ? WHERE id = ?", (now_iso(), draft_id))
            self._event(d["case_id"], "draft_approved", {"draftId": draft_id, "revision": d["revision"], "recipient": d["recipient"]})
        if self.live:
            try:
                threading_kw = self._thread_of(d) if d["option_key"] == "reminder" else {}
                r = self.gmail().send(to=d["recipient"], subject=d["subject"], body=d["body"], **threading_kw)
                outcome = ("sent", r.message_id, r.thread_id, None)
            except mail.MailNotConfigured as exc:
                outcome = ("failed", None, None, str(exc))
            except Exception as exc:  # the provider may have the message: never retry
                outcome = ("delivery_unknown", None, None, f"{type(exc).__name__}: {exc}")
            with write_txn(self.conn):
                self.conn.execute("UPDATE loop_sends SET status = ?, message_id = ?, thread_id = ?, failure_reason = ? WHERE id = ?",
                                  (*outcome, sid))
                self._event(d["case_id"], f"send_{outcome[0]}", {"sendId": sid, "messageId": outcome[1], "threadId": outcome[2]})
        return self.case(d["case_id"])

    # ---- replies
    def sync_replies(self, case_id: str) -> dict[str, Any]:
        with _sync_lock:
            return self._sync(case_id)

    def _sync(self, case_id: str) -> dict[str, Any]:
        sends = self.conn.execute("SELECT * FROM loop_sends WHERE case_id = ? AND status = 'sent'", (case_id,)).fetchall()
        if not sends:
            raise LoopError(409, "nothing_sent", "no sent email in this case to read replies for")
        new = 0
        known = {r[0] for r in self.conn.execute("SELECT message_id FROM loop_replies")}
        searched: set[str] = set()
        for s in sends:
            phrase = re.sub(r"^(re|aw|fwd?):\s*", "", s["subject"], flags=re.I)
            if phrase in searched:
                continue  # a reminder shares its subject with the first email
            searched.add(phrase)
            first = self.conn.execute("SELECT MIN(approved_at) FROM loop_sends WHERE case_id = ? AND status = 'sent'", (case_id,)).fetchone()[0]
            try:
                replies = self.gmail().list_replies(chase_reference=phrase, sender=s["recipient"], since=first, skip_ids=known)
            except mail.MailNotConfigured as exc:
                raise LoopError(409, "mailbox_unavailable", str(exc))
            except Exception as exc:
                raise LoopError(502, "mailbox_error", f"reading Gmail failed: {exc}")
            for m in replies:
                if m.message_id in known:
                    continue
                known.add(m.message_id)
                at = _utc(m.received_at)
                self._copy_message(m.message_id, m.thread_id, m.sender, m.to, at, m.subject, m.body, "gmail_metadata", case_id)
                self._ingest(case_id, s["id"], m.message_id, m.sender, at, m.subject, m.body, "gmail_metadata")
                new += 1
        if new or self.actor != BACKGROUND_ACTOR:  # the minute-by-minute background check leaves no empty entries
            with write_txn(self.conn):
                self._event(case_id, "replies_checked", {"new": new})
        return self.case(case_id)

    def _copy_message(self, mid: str, thread_id: str | None, sender: str, to: str | None, date: str,
                      subject: str | None, body: str, origin: str, case_id: str) -> None:
        """The SQLite copy of a read message; evidence spans index its body."""
        from .claims import store_message  # one messages table: checkpoint A's
        source = "gmail" if "gmail" in origin else ("paste" if ("paste" in origin or "user" in origin) else "replay")
        with write_txn(self.conn):
            store_message(self.conn, message_id=mid, source=source, sender=sender, recipient=to,
                          date=date, subject=subject, body=body, thread_id=thread_id)

    # ---- automatic: reminders on silence, background Reply Reader
    def _thread_of(self, draft: sqlite3.Row) -> dict[str, Any]:
        """The Gmail thread a reminder belongs to; the MCP server sets In-Reply-To from it."""
        orig = self.conn.execute("SELECT * FROM loop_sends WHERE id = ?", (draft["options_id"],)).fetchone()
        return {"thread_id": orig["thread_id"]} if orig is not None and orig["thread_id"] else {}

    def reminder_due(self, case_id: str, now: datetime | None = None) -> dict[str, Any] | None:
        """The send that has waited past REMINDER_HOURS without a reply, if a reminder may be drafted for it."""
        last = self.conn.execute("SELECT * FROM loop_sends WHERE case_id = ? AND status IN ('sent', 'simulated') "
                                 "ORDER BY approved_at DESC, rowid DESC LIMIT 1", (case_id,)).fetchone()
        if last is None:
            return None
        if self.conn.execute("SELECT 1 FROM loop_replies WHERE case_id = ? AND received_at >= ?", (case_id, last["approved_at"])).fetchone():
            return None
        if self.conn.execute("SELECT 1 FROM loop_drafts WHERE case_id = ? AND state = 'draft'", (case_id,)).fetchone():
            return None
        sent_reminders = self.conn.execute("SELECT COUNT(*) FROM loop_drafts WHERE case_id = ? AND option_key = 'reminder'", (case_id,)).fetchone()[0]
        if sent_reminders >= MAX_REMINDERS:
            return None
        sent_at = datetime.strptime(last["approved_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        due = sent_at.timestamp() + REMINDER_HOURS * 3600
        return {"send": dict(last), "dueAt": datetime.fromtimestamp(due, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "isDue": (now or datetime.now(timezone.utc)).timestamp() >= due}

    def draft_reminder(self, case_id: str, send: dict[str, Any]) -> str:
        """A short follow-up in the same thread. Drafted automatically; a person approves it like any email."""
        c = build_case(self.conn, self.erp, case_id)
        lines = [l for l in send["body"].rstrip().splitlines()]
        sign = "\n".join(lines[-2:]) if len(lines) >= 2 else "Acme Procurement"
        when = send["approved_at"][:10]
        quoted = "\n".join("> " + l for l in send["body"].splitlines())
        body = (f"Dear {c['supplier']['contactName']},\n\nA short reminder about my email of {when} below. "
                f"Could you let us know by return?\n\nBest regards,\n{sign}\n\nOn {when}, Acme Procurement wrote:\n{quoted}\n")
        subject = send["subject"] if send["subject"].lower().startswith("re:") else f"Re: {send['subject']}"
        did = _id("ldr", case_id, send["id"], "reminder")
        with write_txn(self.conn):
            self.conn.execute("INSERT INTO loop_drafts(id, case_id, options_id, option_key, recipient, subject, body, revision, state, created_at, updated_at) "
                              "VALUES (?,?,?,'reminder',?,?,?,1,'draft',?,?)",
                              (did, case_id, send["id"], send["recipient"], subject, body, now_iso(), now_iso()))
            self._event(case_id, "reminder_drafted", {"draftId": did, "followsSend": send["id"], "silentHours": REMINDER_HOURS})
        return did

    def tick(self, now: datetime | None = None) -> dict[str, Any]:
        """One background pass: read new replies for every case with a sent email, then draft due reminders."""
        out = {"read": [], "reminders": [], "errors": []}
        cases = [r[0] for r in self.conn.execute("SELECT DISTINCT case_id FROM loop_sends WHERE status IN ('sent', 'simulated')")]
        for cid in cases:
            if self.live and self.conn.execute("SELECT 1 FROM loop_sends WHERE case_id = ? AND status = 'sent'", (cid,)).fetchone():
                before = self.conn.execute("SELECT COUNT(*) FROM loop_replies WHERE case_id = ?", (cid,)).fetchone()[0]
                try:
                    with _sync_lock:
                        self._sync(cid)
                except LoopError as exc:
                    out["errors"].append({"case": cid, "code": exc.code})
                    continue
                if self.conn.execute("SELECT COUNT(*) FROM loop_replies WHERE case_id = ?", (cid,)).fetchone()[0] > before:
                    out["read"].append(cid)
            due = self.reminder_due(cid, now)
            if due and due["isDue"]:
                out["reminders"].append(self.draft_reminder(cid, due["send"]))
        return out

    def paste_reply(self, case_id: str, *, sender: str, body: str, received_at: str | None = None, origin: str = "user_attested") -> dict[str, Any]:
        mid = "paste-" + hashlib.sha256(body.encode()).hexdigest()[:16]
        send = self.conn.execute("SELECT id FROM loop_sends WHERE case_id = ? ORDER BY approved_at DESC LIMIT 1", (case_id,)).fetchone()
        if self.conn.execute("SELECT 1 FROM loop_replies WHERE message_id = ?", (mid,)).fetchone():
            raise LoopError(409, "duplicate_reply", "this reply was already read")
        at = received_at or now_iso()
        self._copy_message(mid, None, sender, None, at, None, body, origin, case_id)
        self._ingest(case_id, send["id"] if send else None, mid, sender, at, None, body, origin)
        return self.case(case_id)

    def _ingest(self, case_id: str, send_id: str | None, message_id: str, sender: str, received_at: str,
                subject: str | None, body: str, origin: str) -> None:
        c = build_case(self.conn, self.erp, case_id)
        payload = {"case": c["title"], "facts": c["facts"], "reply": _own_text(body)}
        if self.model is None:
            raise LoopError(409, "model_unavailable", "reply extraction needs the model")
        res = self.model(self.conn, "loop_reply", REPLY_INSTRUCTIONS, payload, REPLY_SCHEMA)
        evidence, claims = reply_claims(c, message_id, body, res.data, origin, received_at, res.cost_usd)
        with write_txn(self.conn):
            self.conn.execute("INSERT INTO loop_replies(message_id, case_id, send_id, sender, received_at, subject, body, origin, summary, "
                              "evidence_json, claims_json, cost_usd, read_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (message_id, case_id, send_id, sender, received_at, subject, body, origin, res.data.get("summary"),
                               json.dumps(evidence, ensure_ascii=False), json.dumps(claims, ensure_ascii=False), res.cost_usd, now_iso()))
            self._event(case_id, "reply_read", {"messageId": message_id, "claims": len(claims),
                                                "verified": sum(1 for x in claims if x["verification"] == "verified"), "costUsd": res.cost_usd})
        call = call_for_claims(c, claims)
        if call:
            fn, kw, ev_ids, claim_ids = call
            self._propose(c, fn, kw, ev_ids, claim_ids, source=f"reply:{message_id}")

    def _propose(self, c: dict[str, Any], fn: str, kw: dict[str, Any], ev_ids: list[str], claim_ids: list[str], *, source: str) -> None:
        args = dict(kw)
        subject_arg = args.pop("po_line_id", None) or args.pop("shipment_id")
        try:
            prop = UPDATE_FNS[fn](self.conn, self.erp, subject_arg, evidence_ids=ev_ids, **args)
        except LoopError as exc:
            with write_txn(self.conn):
                self._event(c["id"], "update_refused", {"fn": fn, "args": kw, "code": exc.code, "message": exc.message})
            return
        uid = _id("upd", c["id"], source, json.dumps(kw, sort_keys=True))
        with write_txn(self.conn):
            self.conn.execute("UPDATE loop_updates SET state = 'superseded' WHERE case_id = ? AND state = 'proposed'", (c["id"],))
            self.conn.execute("INSERT OR IGNORE INTO loop_updates(id, case_id, fn, args_json, before_json, after_json, warnings_json, evidence_ids_json, "
                              "claim_ids_json, source, state, created_at) VALUES (?,?,?,?,?,?,?,?,?,?, 'proposed', ?)",
                              (uid, c["id"], fn, json.dumps(prop["args"]), json.dumps(prop["before"]), json.dumps(prop["after"]),
                               json.dumps(prop["warnings"]), json.dumps(ev_ids), json.dumps(claim_ids), source, now_iso()))
            self._event(c["id"], "update_proposed", {"updateId": uid, "fn": fn, "args": prop["args"], "before": prop["before"], "after": prop["after"]})

    # ---- a person decides (the only path that changes state)
    def decide(self, update_id: str, decision: str, reason: str) -> dict[str, Any]:
        return self.case(apply_review_decision(self.conn, self.erp, update_id, decision, actor=self.actor, reason=reason))


def apply_review_decision(conn: sqlite3.Connection, erp: Erp, update_id: str, decision: str, *, actor: str, reason: str) -> str:
    """The only path that changes loop state: a person accepts or rejects a proposed typed update.

    Accept re-runs the update function against current state and refuses when the state moved since the
    proposal. Returns the case id.
    """
    u = conn.execute("SELECT * FROM loop_updates WHERE id = ?", (update_id,)).fetchone()
    if u is None:
        raise LoopError(404, "update_not_found", f"no update {update_id}")
    if u["state"] != "proposed":
        raise LoopError(409, "update_terminal", f"update is {u['state']}")
    if decision not in ("accept", "reject"):
        raise LoopError(422, "invalid_decision", "decision is accept or reject")
    if decision == "accept":
        args = json.loads(u["args_json"])
        subject_arg = args.pop("po_line_id", None) or args.pop("shipment_id")
        kw = {k: v for k, v in args.items() if v is not None}
        fresh = UPDATE_FNS[u["fn"]](conn, erp, subject_arg, evidence_ids=json.loads(u["evidence_ids_json"]), **kw)
        if fresh["before"] != json.loads(u["before_json"]):
            raise LoopError(409, "state_changed", "the state changed since this update was proposed; read the reply again")
    with write_txn(conn):
        conn.execute("UPDATE loop_updates SET state = ?, decided_by = ?, decided_at = ?, reason = ? WHERE id = ?",
                          ("accepted" if decision == "accept" else "rejected", actor, now_iso(), reason, update_id))
        if decision == "accept":
            before = json.loads(u["before_json"])
            for field, value in fresh["after"].items():
                if value != before.get(field):
                    conn.execute("INSERT INTO loop_state(subject_type, subject_id, field, value, update_id, evidence_ids_json, at) "
                                      "VALUES (?,?,?,?,?,?,?) ON CONFLICT(subject_type, subject_id, field) DO UPDATE SET "
                                      "value = excluded.value, update_id = excluded.update_id, evidence_ids_json = excluded.evidence_ids_json, at = excluded.at",
                                      (fresh["subject"]["type"], fresh["subject"]["id"], field, str(value), update_id, u["evidence_ids_json"], now_iso()))
        conn.execute("INSERT INTO loop_events(case_id, type, actor, at, detail_json) VALUES (?,?,?,?,?)",
                     (u["case_id"], f"update_{decision}ed", actor, now_iso(), json.dumps({"updateId": update_id, "reason": reason})))
        if decision == "accept":
            _settle_conflicts(conn, fresh["subject"], fresh["after"], json.loads(u["before_json"]), actor=actor, update_id=update_id)
    return u["case_id"]


DATE_FIELDS = {"confirmed_date": "date", "eta": "date"}


def _settle_conflicts(conn: sqlite3.Connection, subject: dict[str, Any], after: dict[str, Any], before: dict[str, Any], *,
                      actor: str, update_id: str) -> None:
    """An accepted supplier reply also decides the open claim conflict on the same field (Karim, 12 Dec).

    The conflict's own claim with the accepted value is selected, so the decision points at a source already
    in the conflict; the reply's evidence stays on the loop update. No matching claim: the conflict stays open.
    Runs inside the caller's write transaction.
    """
    try:
        rows = conn.execute("SELECT id, field, claim_ids_json FROM claim_conflicts WHERE active = 1 AND status IN ('open', 'reopened') "
                            "AND subject_type = ? AND subject_id = ?", (subject["type"], subject["id"])).fetchall()
    except sqlite3.OperationalError:  # no claim tables in this database
        return
    at = now_iso()
    for field, value in after.items():
        cfield = DATE_FIELDS.get(field)
        if not cfield:
            continue
        for r in (x for x in rows if x["field"] == cfield):
            ids = json.loads(r["claim_ids_json"])
            marks = ",".join("?" * len(ids))
            pick = next((c["id"] for c in conn.execute(f"SELECT id, value_json FROM claims WHERE id IN ({marks})", ids)
                         if str(json.loads(c["value_json"]))[:10] == str(value)[:10]), None)
            if not pick:
                continue
            why = f"Supplier reply accepted ({update_id}): {field.replace('_', ' ')} {before.get(field)} -> {value}"
            conn.execute("INSERT INTO decisions(case_id, target_type, target_id, decision, selected_claim_id, actor, reason, created_at) "
                         "VALUES (NULL, 'conflict', ?, 'select_status', ?, ?, ?, ?)", (r["id"], pick, actor, why, at))
            conn.execute("UPDATE claim_conflicts SET status = 'decided', selected_claim_id = ?, updated_at = ? WHERE id = ?", (pick, at, r["id"]))


# ------------------------------------------------------------------ routes


def register(app: Any, settings: Any, guard: Callable, open_service: Callable, need: Callable) -> None:
    from fastapi import Depends, Request
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel, ConfigDict

    class Body(BaseModel):
        model_config = ConfigDict(extra="forbid")

    class Choose(Body):
        optionsId: str
        key: str

    class DraftEdit(Body):
        expectedRevision: int
        subject: str | None = None
        body: str | None = None

    class Approve(Body):
        expectedRevision: int

    class Paste(Body):
        sender: str
        body: str
        receivedAt: str | None = None

    class Decide(Body):
        decision: str
        reason: str = ""

    model_fn: ModelFn | None = openai_call if settings.mode == "live" else rule_reader

    def loop(svc: Any) -> Loop:
        s = need(svc)
        if not settings.data_dir:
            raise LoopError(409, "no_data", "ACME_DATA_DIR is not set")
        init(s.conn)
        return Loop(s.conn, settings.data_dir, actor=settings.actor, live=settings.mode == "live", model=app.state.loop_model or model_fn)

    app.state.loop_model = None  # tests inject a stub here

    def background() -> None:
        from .db import connect

        while True:
            time.sleep(POLL_SECONDS)
            try:
                conn = connect(settings.db_path, init_schema=False)
                try:
                    init(conn)
                    Loop(conn, settings.data_dir, actor=BACKGROUND_ACTOR, live=True, model=app.state.loop_model or model_fn).tick()
                finally:
                    conn.close()
            except Exception as exc:  # keep reading; the next pass retries
                print(f"[supplier-loop] background pass failed: {type(exc).__name__}: {exc}", flush=True)

    if settings.mode == "live" and settings.data_dir and os.environ.get("LOOP_BACKGROUND", "1") == "1":
        threading.Thread(target=background, name="loop-reply-reader", daemon=True).start()

    @app.exception_handler(LoopError)
    async def loop_error(_req: Any, exc: LoopError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})

    @app.get("/api/loop/cases")
    def cases(svc: Any = Depends(open_service)) -> dict[str, Any]:
        return {"cases": loop(svc).list_cases(), "mode": settings.mode}

    @app.get("/api/loop/cases/{case_id:path}/bundle")
    def bundle(case_id: str, svc: Any = Depends(open_service)) -> dict[str, Any]:
        return loop(svc).bundle(case_id)

    @app.get("/api/loop/cases/{case_id:path}")
    def case(case_id: str, svc: Any = Depends(open_service)) -> dict[str, Any]:
        return loop(svc).case(case_id)

    @app.post("/api/loop/cases/{case_id:path}/options")
    def options(case_id: str, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).generate_options(case_id)

    @app.post("/api/loop/cases/{case_id:path}/choose")
    def choose(case_id: str, body: Choose, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).choose(case_id, body.optionsId, body.key)

    @app.patch("/api/loop/drafts/{draft_id}")
    def edit(draft_id: str, body: DraftEdit, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).edit_draft(draft_id, body.expectedRevision, body.subject, body.body)

    @app.post("/api/loop/drafts/{draft_id}/approve-send")
    def approve(draft_id: str, body: Approve, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).approve_send(draft_id, body.expectedRevision)

    @app.post("/api/loop/drafts/{draft_id}/reject")
    def reject(draft_id: str, body: Approve, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).reject_draft(draft_id, body.expectedRevision)

    @app.post("/api/loop/cases/{case_id:path}/replies/sync")
    def sync(case_id: str, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).sync_replies(case_id)

    @app.post("/api/loop/cases/{case_id:path}/replies")
    def paste(case_id: str, body: Paste, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).paste_reply(case_id, sender=body.sender, body=body.body, received_at=body.receivedAt)

    @app.get("/api/loop/mail")
    def mail_feed(svc: Any = Depends(open_service)) -> dict[str, Any]:
        return loop(svc).mail_feed()

    @app.get("/api/loop/mail-state")
    def mail_state(svc: Any = Depends(open_service)) -> dict[str, Any]:
        return loop(svc).mail_states()

    @app.post("/api/loop/tick")
    def tick(request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).tick()

    @app.post("/api/loop/updates/{update_id}/decide")
    def decide(update_id: str, body: Decide, request: Request, svc: Any = Depends(open_service)) -> dict[str, Any]:
        guard(request)
        return loop(svc).decide(update_id, body.decision, body.reason)
