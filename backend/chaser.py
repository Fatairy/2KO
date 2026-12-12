"""Supplier Chaser: draft text, and the OpenAI spend guard that every paid call must pass.

Model use is optional. Without OPENAI_API_KEY, or without a verified price pair, drafts use the
labelled case template and no paid call is made. The ledger enforces the brief's limits:
US$10 total including reservations, 24 paid attempts, and a bounded input and output size.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from typing import Any

from .core import observability as tracing
from .db import write_txn

BUDGET_USD = 10.0
MAX_ATTEMPTS = 24
MAX_INPUT_TOKENS = 8192
MAX_OUTPUT_TOKENS = 1024
TIMEOUT_SECONDS = 10.0


def template_draft(packet: dict[str, Any]) -> str:
    friday = date.fromisoformat(packet["fridayDate"])
    friday_text = friday.strftime("%-d %B")
    qty = f"{packet['quantity']:,}"
    return (
        f"Hi {packet['contactFirstName']}, can you confirm how many of the {qty} units of {packet['materialName']} on PO "
        f"{packet['poNumber']}, line {packet['poLine']}, are allocated or dispatched on shipment "
        f"{packet['shipmentReference']}, and the expected date and time at the {packet['plant']} plant dock? "
        f"If the full quantity will arrive after the start of Friday's production on {friday_text}, "
        f"what partial quantity could reach the plant sooner?"
    )


# ---------------------------------------------------------------- spend ledger


class BudgetRefused(RuntimeError):
    pass


def _price_pair() -> tuple[float, float] | None:
    """Verified per-million-token prices for the configured model, from the environment.

    Without both values the paid path is refused: the brief requires verified pricing first.
    """
    try:
        inp = float(os.environ["OPENAI_PRICE_INPUT_PER_MTOK_USD"])
        out = float(os.environ["OPENAI_PRICE_OUTPUT_PER_MTOK_USD"])
    except (KeyError, ValueError):
        return None
    return inp, out


def upper_bound_usd(prices: tuple[float, float]) -> float:
    inp, out = prices
    return (MAX_INPUT_TOKENS * inp + MAX_OUTPUT_TOKENS * out) / 1_000_000


def reserve(conn: sqlite3.Connection, purpose: str, model: str, prices: tuple[float, float]) -> int:
    """Reserve the worst-case cost before dispatch. Refuses if it could cross the cap."""
    bound = upper_bound_usd(prices)
    with write_txn(conn):
        spent = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN status = 'settled' THEN actual_usd ELSE reserved_usd END), 0) AS total, "
            "COUNT(*) AS attempts FROM spend_ledger WHERE status IN ('reserved', 'settled')"
        ).fetchone()
        if spent["attempts"] >= MAX_ATTEMPTS:
            raise BudgetRefused("paid attempt limit reached")
        if spent["total"] + bound > BUDGET_USD:
            raise BudgetRefused("the next call could cross the US$10 ceiling")
        cur = conn.execute(
            "INSERT INTO spend_ledger(at, purpose, model, status, reserved_usd) VALUES (datetime('now'), ?, ?, 'reserved', ?)",
            (purpose, model, bound),
        )
        return cur.lastrowid


def settle(conn: sqlite3.Connection, ledger_id: int, *, actual_usd: float | None, input_tokens: int | None,
           output_tokens: int | None, released: bool = False) -> None:
    with write_txn(conn):
        if released:
            conn.execute("UPDATE spend_ledger SET status = 'released', actual_usd = 0 WHERE id = ?", (ledger_id,))
        else:
            # A timeout or unknown outcome keeps the reservation; only a returned usage settles it.
            conn.execute(
                "UPDATE spend_ledger SET status = 'settled', actual_usd = ?, input_tokens = ?, output_tokens = ? WHERE id = ?",
                (actual_usd, input_tokens, output_tokens, ledger_id),
            )


def spend_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        "SELECT COUNT(*) AS attempts, COALESCE(SUM(CASE WHEN status='settled' THEN actual_usd ELSE 0 END),0) AS settled, "
        "COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_usd ELSE 0 END),0) AS reserved FROM spend_ledger "
        "WHERE status IN ('reserved','settled')"
    ).fetchone()
    return {"attempts": row["attempts"], "settledUsd": round(row["settled"], 6), "reservedUsd": round(row["reserved"], 6),
            "ceilingUsd": BUDGET_USD}


# ---------------------------------------------------------------- model calls


DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"body": {"type": "string"}},
    "required": ["body"],
    "additionalProperties": False,
}

REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "poLineId": {"type": ["string", "null"]},
        "shipmentId": {"type": ["string", "null"]},
        "milestone": {"type": "string", "enum": ["dock_eta", "port_eta", "dispatch", "unknown"]},
        "commitment": {"type": "string", "enum": ["confirmed", "estimated", "unknown"]},
        "allocations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "date": {"type": ["string", "null"]},
                    "time": {"type": ["string", "null"]},
                    "quantity": {"type": ["integer", "null"]},
                },
                "required": ["date", "time", "quantity"],
                "additionalProperties": False,
            },
        },
        "quote": {"type": ["string", "null"]},
    },
    "required": ["poLineId", "shipmentId", "milestone", "commitment", "allocations", "quote"],
    "additionalProperties": False,
}

DRAFT_INSTRUCTIONS = (
    "Write a short, polite supplier chase email body in English. Ask for the allocated or dispatched "
    "quantity, the expected dock date and time, and the partial quantity that could arrive sooner. "
    "Do not invent numbers. Use only the facts supplied."
)

REPLY_INSTRUCTIONS = (
    "Extract facts that the supplier reply states. Set poLineId to the PO line the reply names, written as "
    "po_number/po_line, and shipmentId to the shipment or booking reference it names; use null for either when the "
    "reply does not name it. Set milestone to dock_eta only when the reply says the "
    "goods will be delivered to the plant dock. Production completion, collection or dispatch are not "
    "dock_eta; use unknown when unclear. Set commitment to confirmed only when the reply firmly commits. "
    "Write each date as YYYY-MM-DD, using the planYear from the input when the reply omits the year. "
    "Write time as HH:MM in 24-hour form. For 'before 06:00' write 05:59. Use null when no time is stated. "
    "Use null for any value the reply does not state. quote must be copied character for character from "
    "the reply, containing the sentence with the dates and quantities; never paraphrase it. Do not invent values."
)


def call_model(conn: sqlite3.Connection, *, api_key: str, model: str, purpose: str, instructions: str,
               payload: dict[str, Any], schema: dict[str, Any], schema_name: str) -> dict[str, Any] | None:
    """One Responses request under the spend ledger. Returns the parsed JSON, or None to fall back.

    The reservation is taken before dispatch and kept on a timeout or server error. Only a client
    refusal (4xx) releases it, because that call was not billed.
    """
    prices = _price_pair()
    if prices is None:
        return None
    try:
        ledger_id = reserve(conn, purpose, model, prices)
    except BudgetRefused:
        return None
    import httpx

    body = {
        "model": model,
        "instructions": instructions,
        "input": json.dumps(payload),
        "store": False,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "text": {"format": {"type": "json_schema", "name": schema_name, "strict": True, "schema": schema}},
    }
    with tracing.generation(f"chaser-{purpose}", model=model,
                            input={"instructions": instructions, "payload": payload},
                            metadata={"schema": schema_name, "ledger_id": ledger_id}) as gen:
        try:
            with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
                resp = client.post("https://api.openai.com/v1/responses",
                                   headers={"Authorization": f"Bearer {api_key}"}, json=body)
            if resp.status_code != 200:
                if resp.status_code < 500:
                    settle(conn, ledger_id, actual_usd=None, input_tokens=None, output_tokens=None, released=True)
                gen.update(level="ERROR", status_message=f"OpenAI HTTP {resp.status_code}")
                return None
            data = resp.json()
            usage = data.get("usage", {})
            cost = (usage.get("input_tokens", 0) * prices[0] + usage.get("output_tokens", 0) * prices[1]) / 1_000_000
            settle(conn, ledger_id, actual_usd=cost, input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"))
            parsed = json.loads(_output_text(data))
            gen.update(output=parsed,
                       usage_details={"input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0)},
                       cost_details={"total": cost})
            return parsed
        except Exception as exc:  # timeout, transport error or schema mismatch: keep the reservation, fall back
            gen.update(level="ERROR", status_message=f"{type(exc).__name__}: fell back to template")
            return None


def may_send_to_model(settings: Any) -> bool:
    """Paid calls need a key, live mode, and the organizer permission flag for real fields.

    Replay never calls the network. Until the organizer confirms which real fields may leave
    the machine, OPENAI_REAL_FIELDS_PERMITTED stays unset and the labelled template is used.
    Smoke tests send only synthetic packets through their own explicit entry point.
    """
    return bool(settings.openai_api_key) and settings.mode == "live" and os.environ.get("OPENAI_REAL_FIELDS_PERMITTED") == "yes"


def generate_model_draft(conn: sqlite3.Connection, settings: Any, packet: dict[str, Any]) -> str | None:
    """Model-written draft body, or None so the caller uses the labelled case template."""
    if not may_send_to_model(settings):
        return None
    out = call_model(conn, api_key=settings.openai_api_key, model=settings.openai_model, purpose="supplier_draft",
                     instructions=DRAFT_INSTRUCTIONS, payload=packet, schema=DRAFT_SCHEMA, schema_name="supplier_draft")
    body = (out or {}).get("body", "")
    return body if body.strip() else None


def extract_reply(conn: sqlite3.Connection, settings: Any, reply_body: str) -> dict[str, Any] | None:
    """Reply Reader extraction. None means no usable model output; the caller then sets needs_review."""
    if not may_send_to_model(settings):
        return None
    payload = {"reply": reply_body, "planYear": int(str(settings.plan_start)[:4] or 0)}
    return call_model(conn, api_key=settings.openai_api_key, model=settings.openai_model, purpose="reply_extraction",
                      instructions=REPLY_INSTRUCTIONS, payload=payload, schema=REPLY_SCHEMA,
                      schema_name="reply_extraction")


def _output_text(data: dict[str, Any]) -> str:
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    for item in data.get("output", []):
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                return part["text"]
    raise ValueError("no output text")
