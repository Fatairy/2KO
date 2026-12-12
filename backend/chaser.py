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
        f"Hi {packet['contactFirstName']}, can you confirm how many of the {qty} cartons on PO "
        f"{packet['poNumber']}, line {packet['poLine']}, are allocated or dispatched on shipment "
        f"{packet['shipmentReference']}, and the expected date and time at the Hamburg plant dock? "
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


# ---------------------------------------------------------------- model draft


DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"body": {"type": "string"}},
    "required": ["body"],
    "additionalProperties": False,
}


def generate_model_draft(conn: sqlite3.Connection, settings: Any, packet: dict[str, Any]) -> str | None:
    """Return a model-written draft body, or None so the caller uses the case template.

    No network call happens unless a key is configured, the price pair is verified, and the
    ledger accepts a reservation. Any failure returns None and the template is used instead.
    """
    if not settings.openai_api_key:
        return None
    prices = _price_pair()
    if prices is None:
        return None
    try:
        ledger_id = reserve(conn, "supplier_draft", settings.openai_model, prices)
    except BudgetRefused:
        return None
    import httpx

    instructions = (
        "Write a short, polite supplier chase email body in English. Ask for the allocated or dispatched "
        "quantity, the expected dock date and time, and the partial quantity that could arrive sooner. "
        "Do not invent numbers. Use only the facts supplied."
    )
    payload = {
        "model": settings.openai_model,
        "instructions": instructions,
        "input": json.dumps(packet),
        "store": False,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "text": {"format": {"type": "json_schema", "name": "supplier_draft", "strict": True, "schema": DRAFT_SCHEMA}},
    }
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            resp = client.post(
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json=payload,
            )
        if resp.status_code != 200:
            # A client-side refusal (4xx) was not billed, so its reservation is released.
            # A server error may still have been billed, so its reservation stays counted.
            if resp.status_code < 500:
                settle(conn, ledger_id, actual_usd=None, input_tokens=None, output_tokens=None, released=True)
            return None
        data = resp.json()
        usage = data.get("usage", {})
        cost = (usage.get("input_tokens", 0) * prices[0] + usage.get("output_tokens", 0) * prices[1]) / 1_000_000
        settle(conn, ledger_id, actual_usd=cost, input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"))
        text = _output_text(data)
        body = json.loads(text)["body"]
        return body if body.strip() else None
    except Exception:  # timeout, transport error or schema mismatch: keep the reservation, fall back
        return None


def _output_text(data: dict[str, Any]) -> str:
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    for item in data.get("output", []):
        for part in item.get("content", []):
            if part.get("type") == "output_text":
                return part["text"]
    raise ValueError("no output text")
