"""Pump throughput (checkpoint D): synthetic checks of the rules, then the 12 Dec numbers on real data.

The real-data tests read ACME_DATA_DIR (or ./acme-data) and are skipped when the snapshot is absent.
Only assertions are written here; no real data is copied into tracked files.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend import import_acme, pumps
from tests.conftest import load_inputs

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- synthetic


def test_synthetic_snapshot_runs(data_dir):
    result = pumps.compute(load_inputs(data_dir))
    listed = pumps.list_view(result)
    assert listed, "every planned pump is listed"
    for pump in listed:
        detail = pumps.detail_view(result, pump["productId"])
        assert len(detail["days"]) == pumps.HORIZON_WORKDAYS
        assert all(d["buildable"] <= d["plan"] for d in detail["days"])
        assert {d["state"] for d in detail["days"]} <= {"certain", "unconfirmed", "short"}


def _mini_inputs(stock_005: int, *, slot_note: str | None = None) -> dict:
    """Two pumps sharing one housing, one sea container with only a port ETA."""
    bom = [
        {"parent_id": "FG-A", "child_id": "H", "qty_per": 1, "valid_from": "2024-01-01", "valid_to": "9999-12-31", "row": "bom:2"},
        {"parent_id": "FG-B", "child_id": "H", "qty_per": 1, "valid_from": "2024-01-01", "valid_to": "9999-12-31", "row": "bom:3"},
        {"parent_id": "FG-B", "child_id": "X", "qty_per": 2, "valid_from": "2024-01-01", "valid_to": "9999-12-31", "row": "bom:4"},
    ]
    stock = [
        {"site": "P", "material_id": "H", "batch": "1", "quantity": stock_005, "snapshot_date": "2026-12-12", "row": "s:2", "safety_stock": 10},
        {"site": "P", "material_id": "X", "batch": "2", "quantity": 10_000, "snapshot_date": "2026-12-12", "row": "s:3"},
        {"site": "P", "material_id": "X", "batch": "3", "quantity": 400, "snapshot_date": "2026-12-12", "row": "s:4"},
        {"site": "P", "material_id": "FG-A", "batch": "", "quantity": 100, "snapshot_date": "2026-12-12", "row": "s:5"},
        {"site": "P", "material_id": "FG-B", "batch": "", "quantity": 900, "snapshot_date": "2026-12-12", "row": "s:6"},
    ]
    return {
        "plant": "P", "workweek": [0, 1, 2, 3, 4], "plan_start": "2026-12-14", "plan_end": "2026-12-18",
        "products": [{"product_id": "FG-A", "pumps_per_day": 100, "row": "plan:2"}, {"product_id": "FG-B", "pumps_per_day": 300, "row": "plan:3"}],
        "products_master": [{"product_id": "FG-A", "name": "Pump A", "plants": "P", "row": "pm:2"}, {"product_id": "FG-B", "name": "Pump B", "plants": "P", "row": "pm:3"}],
        "bom": bom, "stock": stock, "components": {"H": {"description": "Housing"}, "X": {"description": "Bracket"}},
        "supplier_notes": [],
        "pos": [{"po_number": "PO1", "po_line": "1", "supplier_id": "S", "material_id": "H", "plant": "P", "quantity": 5000, "status": "open", "row": "po:2", "promised_date": None}],
        "receipts": [],
        "shipments": [{"shipment_id": "SHP-1", "reference": "R", "supplier_id": "S", "po_numbers": ["PO1"], "material_ids": ["H"], "mode": "sea",
                       "destination": "DEHAM", "dest_site": "P", "eta": {"value": "2026-12-12", "timed": False}, "status": "in_transit",
                       "updated_at": None, "note": slot_note, "row": "sh:2"}],
    }


def test_scarcest_part_and_shared_stock():
    # 400 a day for both pumps; 2,800 covers seven days, the container (port ETA, no dock date) is unconfirmed.
    result = pumps.compute(_mini_inputs(2_900))
    a = pumps.detail_view(result, "FG-A")
    assert [d["state"] for d in a["days"]] == ["certain"] * 7 + ["unconfirmed"]
    assert a["days"][-1]["dependsOn"] == ["SHP-1"]
    assert a["certainUnits"] == 700
    # Can-build from stock alone: the pump's scarcest part, ignoring the other pump.
    b = pumps.detail_view(result, "FG-B")
    assert (b["canBuild"], b["limitingPart"]) == (2_900, "H")
    assert b["parts"][0]["sharedWith"] == ["FG-A"]
    # One allocation decision on the shared part, recommending the pump with fewer days of finished stock.
    [decision] = result["decisions"]
    assert decision["materialId"] == "H" and decision["day"] == "2026-12-23"
    assert decision["certainAvailable"] == 100 and decision["shortBy"] == 300
    assert decision["options"][0]["label"] == "A first" and decision["options"][0]["recommended"]


def test_allocation_preview_serves_the_chosen_pump_first():
    result = pumps.compute(_mini_inputs(2_900), allocation={"H": ["FG-B"]})
    b = pumps.detail_view(result, "FG-B")
    a = pumps.detail_view(result, "FG-A")
    assert b["days"][-1]["buildable"] == 100  # gets the 100 left; needs 300
    assert a["days"][-1]["buildable"] == 0


def test_truck_slot_makes_a_port_container_certain():
    result = pumps.compute(_mini_inputs(2_900, slot_note="truck slot 2026-12-14 07:30"))
    a = pumps.detail_view(result, "FG-A")
    assert all(d["state"] == "certain" for d in a["days"])
    assert result["decisions"] == []


def test_supplier_confirmed_arrival_is_certain():
    # A person accepted the supplier's reply in the loop: the container is certain on the confirmed day.
    result = pumps.compute(_mini_inputs(2_900), confirmed={"SHP-1": {"date": "2026-12-15", "evidenceIds": ["ev:reply"]}})
    a = pumps.detail_view(result, "FG-A")
    assert all(d["state"] == "certain" for d in a["days"])
    [d] = a["parts"][0]["deliveries"]
    assert (d["day"], d["certain"], d["how"]) == ("2026-12-15", True, "supplier confirmed 2026-12-15")
    assert "ev:reply" in d["evidenceIds"]
    assert result["decisions"] == []


def test_failed_lot_is_not_usable():
    holds = [{"grNumber": "3", "text": "Lot does not meet AQL.", "locator": "acme/receiving/P/inspection_report_3.pdf"}]
    result = pumps.compute(_mini_inputs(2_900), holds=holds)
    part = next(p for p in pumps.detail_view(result, "FG-B")["parts"] if p["materialId"] == "X")
    assert (part["bookStock"], part["usableStock"]) == (10_400, 10_000)
    assert part["notes"][0]["kind"] == "failed_lot"


# ---------------------------------------------------------------- real 12 Dec snapshot


def _real_dir() -> Path | None:
    for candidate in (os.environ.get("ACME_DATA_DIR"), str(ROOT / "acme-data")):
        if candidate and (Path(candidate) / "acme" / "erp" / "stock_snapshot.csv").exists():
            return Path(candidate)
    return None


REAL = _real_dir()
real = pytest.mark.skipif(REAL is None, reason="authorized local snapshot not present (ACME_DATA_DIR or ./acme-data)")


@pytest.fixture(scope="module")
def real_result():
    inputs = import_acme.load_inputs(REAL, plan_file="acme/context/weekly_plan_2026-W51.xlsx", plant="PLT-HAM",
                                     plan_start="2026-12-14", plan_end="2026-12-18", workweek=[0, 1, 2, 3, 4])
    return inputs, pumps.compute(inputs, holds=pumps.read_holds(REAL, "PLT-HAM"))


@real
def test_real_list_numbers(real_result):
    _, result = real_result
    by_id = {p["productId"]: p for p in pumps.list_view(result)}
    assert {k: (v["canBuild"], v["limitingPart"]) for k, v in by_id.items()} == {
        "FG-ECP-12": (14_062, "CMP-ECP-002"),
        "FG-ECP-48": (49_627, "CMP-ECP-009"),
        "FG-ECP-HV": (7_065, "CMP-ECP-007"),
    }
    assert {k: v["planWeek"] for k, v in by_id.items()} == {"FG-ECP-12": 8_000, "FG-ECP-48": 24_000, "FG-ECP-HV": 4_500}
    assert {k: v["finishedStock"] for k, v in by_id.items()} == {"FG-ECP-12": 6_938, "FG-ECP-48": 14_800, "FG-ECP-HV": 2_135}


@real
def test_real_runway_certain_through_tue_22(real_result):
    _, result = real_result
    for pid, ship in (("FG-ECP-12", "SHP-2026-04243"), ("FG-ECP-48", "SHP-2026-04243"), ("FG-ECP-HV", "SHP-2026-04246")):
        detail = pumps.detail_view(result, pid)
        assert detail["certainThrough"] == "2026-12-22", pid
        last = detail["days"][-1]
        assert (last["day"], last["state"], last["dependsOn"]) == ("2026-12-23", "unconfirmed", [ship]), pid
    assert pumps.detail_view(result, "FG-ECP-48")["certainUnits"] == 33_600


@real
def test_real_usable_stock_and_notes(real_result):
    _, result = real_result
    hv = pumps.detail_view(result, "FG-ECP-HV")
    housing = next(p for p in hv["parts"] if p["materialId"] == "CMP-ECP-007")
    assert (housing["bookStock"], housing["usableStock"]) == (8_465, 7_065)
    assert any(n["kind"] == "failed_lot" and "5000413585" in n["text"] for n in housing["notes"])
    assert next(p for p in hv["parts"] if p["materialId"] == "CMP-ECP-006")["qtyPer"] == 2
    assert all(p["materialId"] != "CMP-MAG-005" for p in hv["parts"])
    assert any(n["materialId"] == "CMP-MAG-005" and "CMP-ECP-004" in n["text"] for n in hv["notes"])
    notes = {p["materialId"]: " ".join(n["text"] for n in p["notes"]) for p in hv["parts"]}
    assert "ECN-2026-118" in notes["CMP-ECP-003"] and "rev C" in notes["CMP-ECP-003"]
    assert "ECN-2026-119" in notes["CMP-ECP-011"] and "rev B" in notes["CMP-ECP-011"]
    shared = {p["materialId"]: p["sharedWith"] for p in pumps.detail_view(result, "FG-ECP-48")["parts"]}
    assert shared["CMP-ECP-001"] == ["FG-ECP-HV"]
    for m in ("CMP-ECP-003", "CMP-ECP-004", "CMP-ECP-008", "CMP-ECP-009", "CMP-ECP-010"):
        assert sorted(shared[m]) == ["FG-ECP-12", "FG-ECP-HV"], m


@real
def test_real_housing_allocation_decision(real_result):
    inputs, result = real_result
    [decision] = result["decisions"]
    assert (decision["materialId"], decision["day"]) == ("CMP-ECP-005", "2026-12-23")
    assert (decision["certainAvailable"], decision["shortBy"]) == (5_962, 438)
    assert decision["dependsOn"] == ["SHP-2026-04243"]
    assert decision["options"][0]["label"] == "ECP-48 first" and decision["options"][0]["recommended"]
    after = pumps.compute(inputs, holds=pumps.read_holds(REAL, "PLT-HAM"), allocation={"CMP-ECP-005": ["FG-ECP-48", "FG-ECP-12"]})
    assert pumps.detail_view(after, "FG-ECP-48")["certainUnits"] == 38_400
    assert pumps.detail_view(after, "FG-ECP-12")["days"][-1]["buildable"] == 1_162
