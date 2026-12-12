"""Explicit live OpenAI smoke test: one Supplier Chaser draft and one Reply Reader extraction.

Synthetic data only. No Acme field, supplier name or real reply is sent. Every call is recorded in
the shared spend ledger at .local/spend-ledger.sqlite, which survives restarts and enforces the
US$10 ceiling and the 24-attempt limit.

Usage (repository root):
  .venv/bin/python tests/live_smoke.py --confirm-spend

Prices must be set explicitly so the cost bound is known (verified on the OpenAI pricing page,
standard tier, short context): OPENAI_PRICE_INPUT_PER_MTOK_USD=0.10 and
OPENAI_PRICE_OUTPUT_PER_MTOK_USD=0.50 for gpt-6-luna. The script refuses to run without them.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import chaser  # noqa: E402
from backend.db import connect  # noqa: E402
from backend.main import load_dotenv  # noqa: E402
from backend.service import Settings  # noqa: E402

SYNTHETIC_PACKET = {
    "contactFirstName": "Alex",
    "poNumber": "9000000001",
    "poLine": "1",
    "quantity": 20000,
    "shipmentReference": "SYN-REF-1",
    "dockEta": "2026-12-12",
    "fridayDate": "2026-12-18",
}
SYNTHETIC_REPLY = (
    "Hello planner, the booked load is delayed at our side. For delivery to the Hamburg plant dock, "
    "we can confirm 6,000 cartons for Friday 18 December before 06:00 and the remaining 14,000 for "
    "Monday 21 December. Best regards."
)
SYNTHETIC_PLAN_YEAR = 2026
SYNTHETIC_REPLY_NOT_DOCK = (
    "Hello planner, the cartons finished production yesterday and are waiting for collection. "
    "We will confirm a delivery date later."
)


def main() -> int:
    if "--confirm-spend" not in sys.argv:
        print("refusing to spend: pass --confirm-spend to run the two synthetic calls")
        return 2
    load_dotenv(ROOT / ".env")
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        print("OPENAI_API_KEY is not set; live smoke skipped (no spend)")
        return 3
    prices = chaser._price_pair()
    if prices is None:
        print("verified prices are not set; live smoke refused (no spend)")
        return 4
    model = os.environ.get("OPENAI_MODEL", "gpt-6-luna")
    os.environ["OPENAI_REAL_FIELDS_PERMITTED"] = "no"  # synthetic only; the live gate stays closed

    ledger_path = ROOT / ".local" / "spend-ledger.sqlite"
    conn = connect(ledger_path)
    settings = Settings(mode="live", db_path=str(ledger_path), data_dir=None, plan_file="", plant="", plan_start="",
                        plan_end="", workweek=[0], operator_name="", operator_token="", origins=[],
                        openai_api_key=key, openai_model=model)
    results = []

    # Role 1: Supplier Chaser draft. Call the request helper directly so the live-mode gate is not needed.
    draft = chaser.call_model(conn, api_key=key, model=model, purpose="smoke_supplier_draft",
                              instructions=chaser.DRAFT_INSTRUCTIONS, payload=SYNTHETIC_PACKET,
                              schema=chaser.DRAFT_SCHEMA, schema_name="supplier_draft")
    body = (draft or {}).get("body", "")
    results.append(("supplier_draft", bool(body.strip()), "non-empty body under strict schema"))

    # Role 2: Reply Reader extraction on a synthetic confirmation.
    extract = chaser.call_model(conn, api_key=key, model=model, purpose="smoke_reply_extraction",
                                instructions=chaser.REPLY_INSTRUCTIONS, payload={"reply": SYNTHETIC_REPLY, "planYear": SYNTHETIC_PLAN_YEAR},
                                schema=chaser.REPLY_SCHEMA, schema_name="reply_extraction")
    quote = (extract or {}).get("quote") or ""
    results.append(("reply_extraction_confirmed",
                    bool(extract) and extract.get("milestone") == "dock_eta" and extract.get("commitment") == "confirmed"
                    and [a.get("date") for a in extract.get("allocations", [])] == ["2026-12-18", "2026-12-21"]
                    and [a.get("quantity") for a in extract.get("allocations", [])] == [6000, 14000]
                    and quote and quote in SYNTHETIC_REPLY,
                    "dock_eta, confirmed, ISO dates 2026-12-18 and 2026-12-21, quantities 6000 and 14000, quote verbatim"))

    # Role 2 negative case: production completion must not become a dock arrival.
    negative = chaser.call_model(conn, api_key=key, model=model, purpose="smoke_reply_extraction_negative",
                                 instructions=chaser.REPLY_INSTRUCTIONS, payload={"reply": SYNTHETIC_REPLY_NOT_DOCK, "planYear": SYNTHETIC_PLAN_YEAR},
                                 schema=chaser.REPLY_SCHEMA, schema_name="reply_extraction")
    results.append(("reply_extraction_not_dock",
                    bool(negative) and negative.get("milestone") != "dock_eta",
                    "production completion or collection is not dock_eta"))

    print(f"model: {model}  (no key value printed)")
    for name, ok, what in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {what}")
    summary = chaser.spend_summary(conn)
    print(f"spend ledger: attempts={summary['attempts']} settled_usd={summary['settledUsd']} "
          f"reserved_usd={summary['reservedUsd']} ceiling_usd={summary['ceilingUsd']}")
    conn.close()
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
