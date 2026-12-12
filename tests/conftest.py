"""Shared fixtures. Tests use the synthetic snapshot; real-data tests live in test_real_snapshot.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("MAIL_WATCH", "0")  # tests never start the background Gmail watch
os.environ.setdefault("LOOP_BACKGROUND", "0")  # nor the supplier loop's background reader
os.environ.setdefault("PORTAL_REFRESH_MINUTES", "0")  # nor the hourly portal refresh
sys.path.insert(0, str(ROOT))

from tests import synthetic_acme as synth  # noqa: E402
from backend import import_acme  # noqa: E402

PLAN_KW = dict(
    plan_file=synth.PLAN_FILE,
    plant=synth.PLANT,
    plan_start="2026-12-14",
    plan_end="2026-12-18",
    workweek=[0, 1, 2, 3, 4],
)
CAPTURED = "2026-12-12T00:00:00"
CARTON_ID = f"{synth.PLANT}:{synth.CARTON}:2026-W51"
ROTOR_ID = f"{synth.PLANT}:{synth.ROTOR}:2026-W51"
CARTON_ALLOC = f"{synth.PO_CARTON}/1@SHP-S-287"
ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture(autouse=True)
def _no_real_gmail(monkeypatch):
    """No test may reach a real Gmail MCP server, so no test can send an email.

    Tests that need Gmail build a GmailAdapter with a fake caller or replace mail.gmail.
    """
    from backend import mail

    monkeypatch.delenv("GMAIL_ACCOUNT_ID", raising=False)
    monkeypatch.setenv("GMAIL_MCP_URL", "http://127.0.0.1:9/mcp")

    def refuse(self, name, arguments):
        raise AssertionError(f"a test tried to call the real Gmail MCP server ({name})")

    monkeypatch.setattr(mail.McpToolCaller, "__call__", refuse)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return synth.build(tmp_path / "data")


def load_inputs(data: Path, **overrides):
    return import_acme.load_inputs(data, **{**PLAN_KW, **overrides})


def installment_decision(allocation_id: str, installments: list[dict], decision_id: str = "1") -> dict:
    return {
        "id": decision_id,
        "target_type": "proposal",
        "decision": "accept",
        "allocation_id": allocation_id,
        "installments": installments,
    }
