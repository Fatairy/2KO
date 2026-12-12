"""Forecast rules from HACKATHON_PLAN.md §3 and the baseline acceptance tests in §6.

These run on the synthetic snapshot, which mirrors the W51 carton arithmetic.
"""

from __future__ import annotations

import csv
from pathlib import Path

from backend import radar
from tests import synthetic_acme as synth
from tests.conftest import CAPTURED, CARTON_ALLOC, CARTON_ID, ROTOR_ID, installment_decision, load_inputs


def compute(data: Path, decisions=(), **overrides):
    return radar.compute(load_inputs(data, **overrides), list(decisions), captured_at=CAPTURED)


def days_by_date(forecast):
    return {d["date"]: d for d in forecast["days"]}


def rewrite_csv(path: Path, mutate) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    header, body = rows[0], rows[1:]
    body = mutate(header, body)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(body)


def test_booked_carton_arithmetic_on_time(data_dir):
    carton = compute(data_dir)["cases"][CARTON_ID]
    days = days_by_date(carton["working"])
    monday = days["2026-12-14"]
    assert (monday["opening"], monday["inbound"], monday["demand"], monday["closing"], monday["unmet"]) == (51000, 20000, 7320, 43680, 0)
    assert days["2026-12-18"]["closing"] == 14400
    assert carton["working"]["firstShortDay"] is None
    assert carton["risk"] == "conditional"


def test_delay_scenario_is_the_comparison_shortage(data_dir):
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["comparison"]["firstShortDay"] == "2026-12-18"
    assert carton["comparison"]["deficitUnits"] == 5600
    assert carton["riskScenario"] and "Delay scenario" in carton["riskScenario"]


def test_approved_slip_to_21_december_gives_5600_friday_unmet(data_dir):
    decision = installment_decision(CARTON_ALLOC, [{"date": "2026-12-21", "time": None, "quantity": 20000}])
    carton = compute(data_dir, [decision])["cases"][CARTON_ID]
    assert carton["working"]["firstShortDay"] == "2026-12-18"
    assert carton["working"]["deficitUnits"] == 5600
    assert carton["risk"] == "shortage"


def test_reviewed_split_6000_before_shift_closes_friday_at_400(data_dir):
    decision = installment_decision(CARTON_ALLOC, [
        {"date": "2026-12-18", "time": "05:30", "quantity": 6000},
        {"date": "2026-12-21", "time": None, "quantity": 14000},
    ])
    carton = compute(data_dir, [decision])["cases"][CARTON_ID]
    friday = days_by_date(carton["working"])["2026-12-18"]
    assert friday["closing"] == 400
    assert friday["unmet"] == 0
    statuses = {i["dockEta"]: i["status"] for i in carton["allocations"][0]["installments"]}
    assert statuses == {"2026-12-18T05:30:00": "credited", "2026-12-21": "scheduled"}
    assert carton["allocations"][0]["unconfirmedUnits"] == 0


def test_six_thousand_only_leaves_fourteen_thousand_unconfirmed(data_dir):
    decision = installment_decision(CARTON_ALLOC, [{"date": "2026-12-18", "time": "05:30", "quantity": 6000}])
    allocation = compute(data_dir, [decision])["cases"][CARTON_ID]["allocations"][0]
    assert allocation["status"] == "unconfirmed"
    assert allocation["unconfirmedUnits"] == 14000


def test_friday_cutoff_boundary_5600_and_5599(data_dir):
    """Before Friday's 06:00 cutoff: 5,600 clears Friday, 5,599 leaves one unit short."""
    for quantity, expected_unmet in ((5600, 0), (5599, 1)):
        decision = installment_decision(CARTON_ALLOC, [{"date": "2026-12-18", "time": "05:59", "quantity": quantity}])
        friday = days_by_date(compute(data_dir, [decision])["cases"][CARTON_ID]["working"])["2026-12-18"]
        assert friday["unmet"] == expected_unmet


def test_date_only_friday_delivery_gets_no_friday_credit(data_dir):
    decision = installment_decision(CARTON_ALLOC, [{"date": "2026-12-18", "time": None, "quantity": 5600}])
    friday = days_by_date(compute(data_dir, [decision])["cases"][CARTON_ID]["working"])["2026-12-18"]
    assert friday["inbound"] == 0
    assert friday["unmet"] == 7320 - 1720


def test_two_active_days_each_missing_demand_give_14640(data_dir):
    """Zero carton stock and a two-day horizon: each active day misses 7,320 cartons."""

    def zero_carton(header, body):
        return [[*r[:4], "0", *r[5:]] if r[2] == synth.CARTON else r for r in body]

    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", zero_carton)
    carton = compute(data_dir, plan_end="2026-12-15")["cases"][CARTON_ID]
    assert carton["comparison"]["deficitUnits"] == 14640  # delay scenario: no booked supply
    assert carton["comparison"]["firstShortDay"] == "2026-12-14"


def test_same_snapshot_gives_the_same_forecast(data_dir):
    first = compute(data_dir)["cases"][CARTON_ID]
    second = compute(data_dir)["cases"][CARTON_ID]
    assert first["working"] == second["working"]
    assert first["comparison"] == second["comparison"]


def test_overdue_booking_is_excluded_with_reason(data_dir):
    shipments = data_dir / "acme/erp/open_shipments.csv"

    def late_update(header, body):
        col = header.index("updated_at")
        for row in body:
            if row[0] == "SHP-S-287":
                row[col] = "2026-12-14T10:00:00+01:00"
        return body

    rewrite_csv(shipments, late_update)
    carton = compute(data_dir)["cases"][CARTON_ID]
    alloc = carton["allocations"][0]
    assert alloc["status"] == "excluded"
    assert carton["working"]["creditedInstallments"][0]["status"] == "excluded"
    assert "overdue" in carton["working"]["creditedInstallments"][0]["reason"]


def test_missing_current_stock_row_is_unavailable(data_dir):
    def drop_carton(header, body):
        return [r for r in body if r[2] != synth.CARTON]

    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", drop_carton)
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["risk"] == "unavailable"
    assert carton["working"] is None and carton["comparison"] is None
    assert carton["firstShortDay"] is None and carton["deficitUnits"] is None
    assert "no current stock row" in carton["unavailableReason"]


def test_blank_bom_validity_is_unknown_and_unavailable(data_dir):
    def blank_valid_to(header, body):
        col = header.index("valid_to")
        for row in body:
            if row[1] == synth.CARTON:
                row[col] = ""
        return body

    rewrite_csv(data_dir / "acme/master/bom.csv", blank_valid_to)
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["risk"] == "unavailable"
    assert "BOM validity is blank" in carton["unavailableReason"]


def test_identical_duplicate_stock_lot_counts_once(data_dir):
    synth.build(data_dir.parent / "dup", duplicate_stock="same")
    carton = compute(data_dir.parent / "dup")["cases"][CARTON_ID]
    assert carton["working"]["days"][0]["opening"] == 51000


def test_conflicting_duplicate_stock_lot_is_unavailable(data_dir):
    synth.build(data_dir.parent / "conflict", duplicate_stock="conflict")
    carton = compute(data_dir.parent / "conflict")["cases"][CARTON_ID]
    assert carton["risk"] == "unavailable"
    assert "conflicting quantities" in carton["unavailableReason"]


def test_status_conflict_is_attached_to_rotor_and_leaves_supply_unchanged(data_dir):
    out = compute(data_dir)
    rotor = out["cases"][ROTOR_ID]
    assert rotor["risk"] == "clear"
    (conflict,) = rotor["conflicts"]
    assert conflict["shipmentId"] == "SHP-S-234"
    tracker, export = conflict["claims"]
    assert (tracker["source"], tracker["status"], tracker["observedAt"]) == ("tracker", "in_transit", None)
    assert (export["source"], export["status"]) == ("shipment_export", "arrived_port")
    assert export["observedAt"] == "2026-12-11T15:00:00"


def test_selecting_a_status_claim_changes_no_supply(data_dir):
    baseline = compute(data_dir)["cases"][ROTOR_ID]
    conflict = baseline["conflicts"][0]
    selected = [{"id": "sel", "target_type": "conflict", "decision": "select_status",
                 "target_id": conflict["id"], "selected_claim_id": conflict["claimIds"][1]}]
    after = compute(data_dir, selected)["cases"][ROTOR_ID]
    assert after["conflicts"][0]["status"] == "selected"
    assert after["working"] == baseline["working"]


def test_port_arrival_gives_no_dock_credit(data_dir):
    rotor = compute(data_dir)["cases"][ROTOR_ID]
    assert rotor["allocations"][0]["status"] == "excluded"
    assert "port or airport" in rotor["allocations"][0]["reason"]


def test_later_po_outside_the_reference_set_is_excluded(data_dir):
    carton = compute(data_dir)["cases"][CARTON_ID]
    later = [a for a in carton["allocations"] if a["poLineId"].startswith(synth.PO_LATER)]
    assert later and later[0]["status"] == "excluded"
    assert "not in the W51 Inbound set" in later[0]["reason"]


def test_fitted_magnet_has_zero_standalone_demand(data_dir):
    out = compute(data_dir)
    assert f"{synth.PLANT}:{synth.MAGNET}:2026-W51" not in out["cases"]
    parts_checks = [d for d in out["diagnostics"] if d["kind"] == "parts_cross_check"]
    assert any(synth.MAGNET in d["detail"] for d in parts_checks)


def test_unattributed_receipt_is_a_diagnostic_not_a_balance(data_dir):
    out = compute(data_dir)
    assert any(d["kind"] == "unattributed_receipts" for d in out["diagnostics"])
    carton = out["cases"][CARTON_ID]
    assert carton["allocations"][0]["quantity"] == 20000


def test_evidence_ids_are_deterministic_and_resolve(data_dir):
    out = compute(data_dir)
    again = compute(data_dir)
    assert set(out["evidence"]) == set(again["evidence"])
    carton = out["cases"][CARTON_ID]
    assert all(eid in out["evidence"] for eid in carton["evidenceIds"])


def test_two_eligible_shipments_on_one_po_line_are_both_withheld(data_dir):
    """Two shipments cannot credit one PO line twice: the line's balance is 20,000."""
    path = data_dir / "acme/erp/open_shipments.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    header, body = rows[0], rows[1:]
    copy = next(r for r in body if r[0] == "SHP-S-287")
    second = list(copy)
    second[0] = "SHP-S-288"
    second[header.index("eta")] = "2026-12-13"
    body.append(second)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([header, *body])
    carton = compute(data_dir)["cases"][CARTON_ID]
    lines = [a for a in carton["allocations"] if a["poLineId"] == f"{synth.PO_CARTON}/1"]
    assert len(lines) == 2
    assert all(a["status"] == "excluded" and "several shipments" in a["reason"] for a in lines)
    assert carton["working"]["firstShortDay"] == "2026-12-18"  # no supply credited; Friday is 5,600 short


def test_a_shipment_naming_a_closed_po_cannot_credit_supply(data_dir):
    def close_carton_po(header, body):
        col = header.index("status")
        for row in body:
            if row[0] == synth.PO_CARTON:
                row[col] = "closed"
        return body

    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", close_carton_po)
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert not [a for a in carton["allocations"] if a["poLineId"] == f"{synth.PO_CARTON}/1"]
    assert carton["risk"] == "shortage"
    assert carton["working"]["firstShortDay"] == "2026-12-18"


def test_earlier_tracker_observation_turns_the_conflict_into_history(data_dir):
    """Adding a tracker observation time before the export's time makes the conflict history."""
    import openpyxl

    tracker_path = data_dir / "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx"
    assert compute(data_dir)["cases"][ROTOR_ID]["conflicts"], "baseline: the conflict is open"
    wb = openpyxl.load_workbook(tracker_path)
    ws = wb.active
    ws.cell(row=1, column=13, value="Observed")
    ws.cell(row=2, column=13, value="2026-12-11T09:00:00")
    wb.save(tracker_path)
    rotor = compute(data_dir)["cases"][ROTOR_ID]
    assert rotor["conflicts"] == []
    assert rotor["allocations"][0]["status"] == "excluded"  # ETA, status and quantity are unchanged


def write_stock(data_dir: Path, snapshot_date: str, carton_qty: int, snapshot_time: str | None = None) -> None:
    """Rewrite the plant's stock rows to one date; the carton quantity is set; time is optional."""
    path = data_dir / "acme/erp/stock_snapshot.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    header, body = rows[0], rows[1:]
    out = []
    for r in body:
        r = list(r)
        r[header.index("snapshot_date")] = snapshot_date
        if r[header.index("material_id")] == synth.CARTON:
            r[header.index("quantity")] = str(carton_qty)
        out.append(r)
    if snapshot_time is not None:
        header = [*header, "snapshot_time"]
        out = [[*r, snapshot_time] for r in out]
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([header, *out])


def add_receipt(data_dir: Path, gr_number: str, gr_date: str, po: str, line: str, qty: int) -> None:
    path = data_dir / "acme/erp/goods_receipts.csv"
    with path.open("a", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerow([gr_number, gr_date, po, line, "SUP-S01", synth.CARTON, synth.PLANT, qty, qty, "DN", "Insp", ""])


def test_timed_snapshot_before_the_cutoff_starts_that_day(data_dir):
    write_stock(data_dir, "2026-12-16", 31000, snapshot_time="05:00")
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["working"]["days"][0]["date"] == "2026-12-16"


def test_date_only_snapshot_on_the_same_day_starts_the_next_day(data_dir):
    write_stock(data_dir, "2026-12-16", 31000)
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["working"]["days"][0]["date"] == "2026-12-17"


def test_unlinked_post_cut_receipt_is_credited_once_and_holds_its_installment(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    carton = compute(data_dir)["cases"][CARTON_ID]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (37000, 6000)  # 31,000 + the receipt; installment withheld
    line = [a for a in carton["allocations"] if a["id"].startswith(f"{synth.PO_CARTON}/1@")][0]
    assert line["status"] == "excluded" and "unlinked receipt" in line["reason"]


def test_receipt_already_in_a_refreshed_stock_cut_is_not_counted_again(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    write_stock(data_dir, "2026-12-13", 37000)  # the cut now includes the 6,000
    carton = compute(data_dir)["cases"][CARTON_ID]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert monday["opening"] == 37000  # the receipt is in opening stock once; not added again
    assert monday["inbound"] == 0      # the 14,000 balance is now overdue: its ETA (12 Dec) passed before the 13 Dec cut
    line = [a for a in carton["allocations"] if a["id"].startswith(f"{synth.PO_CARTON}/1@")][0]
    assert line["status"] == "excluded" and "overdue" in line["reason"]


def test_same_day_receipt_gets_no_credit_and_is_flagged(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-11", synth.PO_CARTON, "1", 6000)
    out = compute(data_dir)
    assert any(d["kind"] == "same_day_receipt" for d in out["diagnostics"])
    monday = days_by_date(out["cases"][CARTON_ID]["working"])["2026-12-14"]
    assert monday["inbound"] == 14000  # the 14,000 balance only; the same-day receipt adds nothing


def test_a_valid_receipt_installment_link_lifts_the_hold(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    (data_dir / "acme/erp/receipt_installment_links.json").write_text(
        '[{"receiptId": "GR-3", "installmentId": "' + f"{synth.PO_CARTON}/1@SHP-S-287" + '#booked", "evidenceId": "ev-link"}]',
        encoding="utf-8")
    carton = compute(data_dir)["cases"][CARTON_ID]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (51000, 20000)  # 6,000 receipt + 14,000 installment


def test_a_later_shipment_update_marks_earlier_days_as_elapsed(data_dir):
    """Sunday stock with a Thursday shipment update: Monday's projected shortage is elapsed, not active."""
    write_stock(data_dir, "2026-12-13", 31000)
    shipments = data_dir / "acme/erp/open_shipments.csv"

    def thursday_update(header, body):
        col = header.index("updated_at")
        for row in body:
            if row[0] == "SHP-S-234":
                row[col] = "2026-12-17T10:00:00+01:00"
        return body

    rewrite_csv(shipments, thursday_update)
    carton = compute(data_dir, plan_end="2026-12-18")["cases"][CARTON_ID]
    days = days_by_date(carton["working"])
    assert days["2026-12-14"]["phase"] == "prior_projection"
    assert days["2026-12-18"]["phase"] == "active"


def test_duplicate_stock_lots_give_the_same_result_in_either_row_order(data_dir):
    """Two conflicting quantities for one lot: unavailable, whichever row comes first."""
    results = []
    for index, label in enumerate(("forward", "reversed")):
        target = data_dir.parent / f"order-{label}"
        synth.build(target, duplicate_stock="conflict")
        stock = target / "acme/erp/stock_snapshot.csv"
        rows = list(csv.reader(stock.open(encoding="utf-8")))
        header, body = rows[0], rows[1:]
        if label == "reversed":
            body = list(reversed(body))
        with stock.open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows([header, *body])
        carton = compute(target)["cases"][CARTON_ID]
        results.append((carton["risk"], carton["unavailableReason"]))
    assert results[0] == results[1]
    assert results[0][0] == "unavailable"


def add_timed_receipt(data_dir: Path, gr_number: str, gr_date: str, receipt_time: str | None, qty: int) -> None:
    """Append a receipt with no PO line (so it holds no installment) and an optional time."""
    path = data_dir / "acme/erp/goods_receipts.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    header, body = rows[0], rows[1:]
    if "receipt_time" not in header:
        header = [*header, "receipt_time"]
        body = [[*r, ""] for r in body]
    new = [""] * len(header)
    for name, value in {"gr_number": gr_number, "gr_date": gr_date, "po_number": "", "po_line": "",
                        "supplier_id": "SUP-S01", "material_id": synth.CARTON, "plant": synth.PLANT,
                        "qty_ordered": str(qty), "qty_received": str(qty), "delivery_note": "DN",
                        "inspector": "Insp", "remark": "", "receipt_time": receipt_time or ""}.items():
        new[header.index(name)] = value
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([header, *body, new])


def test_a_timed_receipt_counts_its_day_and_a_date_only_receipt_counts_the_next_cutoff(data_dir):
    write_stock(data_dir, "2026-12-11", 0)  # no stock: the receipts are the only supply
    add_timed_receipt(data_dir, "GR-T", "2026-12-14", "05:00", 10)
    carton = compute(data_dir)["cases"][CARTON_ID]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (20010, 20010)  # 20,000 booked + the 10 timed before 06:00: both count Monday
    add_timed_receipt(data_dir, "GR-D", "2026-12-15", None, 4)
    carton = compute(data_dir)["cases"][CARTON_ID]
    tuesday = days_by_date(carton["working"])["2026-12-15"]
    assert tuesday["inbound"] == 0  # date-only Tuesday receipt counts at the next cutoff (Wednesday)
    assert days_by_date(carton["working"])["2026-12-16"]["inbound"] == 4


def test_housing_port_eta_with_a_po_promise_shows_both_and_gives_no_dock_credit(data_dir):
    rotor = compute(data_dir)["cases"][ROTOR_ID]
    types = {m["type"]: m for m in rotor["milestones"]}
    assert types["port_eta"]["date"] == "2026-12-10"
    assert types["promised"]["date"] == "2026-12-12"
    assert all(i["status"] != "credited" for a in rotor["allocations"] for i in a["installments"])
    assert rotor["nextDockEta"] is None


def test_cases_carry_the_component_description_as_their_name(data_dir):
    out = compute(data_dir)
    assert out["cases"][CARTON_ID]["materialName"] == "Shipping carton"
    assert out["cases"][ROTOR_ID]["materialName"] == "Rotor assembly"


# ---------------------------------------------------------------- reviewed splits and receipts (A3, A4)

SPLIT = [{"date": "2026-12-18", "time": "05:30", "quantity": 6000}, {"date": "2026-12-21", "time": None, "quantity": 14000}]


def link_receipt(data_dir: Path, gr_number: str, installment_id: str) -> None:
    (data_dir / "acme/erp/receipt_installment_links.json").write_text(
        '[{"receiptId": "' + gr_number + '", "installmentId": "' + installment_id + '", "evidenceId": "ev-link"}]',
        encoding="utf-8")


def test_a_linked_receipt_retires_its_installment_and_the_rest_counts_once(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    link_receipt(data_dir, "GR-3", f"{CARTON_ALLOC}#review-1-1")
    carton = compute(data_dir, [installment_decision(CARTON_ALLOC, SPLIT)])["cases"][CARTON_ID]
    alloc = carton["allocations"][0]
    assert alloc["status"] == "credited" and alloc["unconfirmedUnits"] == 0
    assert [(i["id"], i["quantity"]) for i in alloc["installments"]] == [(f"{CARTON_ALLOC}#review-1-2", 14000)]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (37000, 6000)  # the receipt only; the 6,000 installment is retired


def test_a_stock_refresh_that_includes_a_linked_receipt_does_not_count_it_twice(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    link_receipt(data_dir, "GR-3", f"{CARTON_ALLOC}#review-1-1")
    write_stock(data_dir, "2026-12-13", 37000)  # the cut now includes the 6,000
    carton = compute(data_dir, [installment_decision(CARTON_ALLOC, SPLIT)])["cases"][CARTON_ID]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (37000, 0)
    alloc = carton["allocations"][0]
    assert alloc["status"] == "credited"
    assert [i["id"] for i in alloc["installments"]] == [f"{CARTON_ALLOC}#review-1-2"]


def test_an_unlinked_receipt_withholds_the_reviewed_installments_until_linked(data_dir):
    """HACKATHON_PLAN.md section 3: an unlinked partial receipt withholds the affected installments.

    The receipt still counts once as stock and reduces the balance; no installment is credited.
    """
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    carton = compute(data_dir, [installment_decision(CARTON_ALLOC, SPLIT)])["cases"][CARTON_ID]
    alloc = carton["allocations"][0]
    assert alloc["status"] == "excluded" and "unlinked receipt" in alloc["reason"]
    monday = days_by_date(carton["working"])["2026-12-14"]
    assert (monday["opening"], monday["inbound"]) == (37000, 6000)


def add_second_shipment(data_dir: Path) -> None:
    """A second booked shipment on the same PO line and material, as in the duplicate-shipment case."""
    def add(header, body):
        body.append(["SHP-S-999", "LSP-S", "road", "PO S7K", "SUP-S01", synth.PO_CARTON, synth.CARTON, "RT-1", "PL", synth.PLANT, "",
                     synth.PLANT, "2026-12-11", "2026-12-13", "booked", "", "", "2026-12-11T16:00:00+01:00", ""])
        return body

    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", add)


def test_two_reviewed_shipments_on_one_po_line_share_its_balance(data_dir):
    add_second_shipment(data_dir)
    other = f"{synth.PO_CARTON}/1@SHP-S-999"
    decisions = [
        installment_decision(CARTON_ALLOC, [{"date": "2026-12-14", "time": "05:00", "quantity": 20000}], "1"),
        installment_decision(other, [{"date": "2026-12-14", "time": "05:00", "quantity": 20000}], "2"),
    ]
    carton = compute(data_dir, decisions)["cases"][CARTON_ID]
    by_shipment = {a["shipmentId"]: a for a in carton["allocations"] if a["poLineId"] == f"{synth.PO_CARTON}/1"}
    assert by_shipment["SHP-S-287"]["status"] == "credited"  # earliest arrival takes the 20,000 balance
    assert by_shipment["SHP-S-999"]["status"] == "excluded"
    assert by_shipment["SHP-S-999"]["reason"] == "reviewed quantity exceeds the open PO balance"
    assert days_by_date(carton["working"])["2026-12-14"]["inbound"] == 20000


# ---------------------------------------------------------------- one bad quantity marks one material (A6)


def test_blank_quantities_on_other_plants_rows_are_ignored(data_dir):
    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", lambda h, b: [*b, ["2026-12-11", "PLT-OTHER", "CMP-X", "B", "", "PC", 0, 0, ""]])
    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", lambda h, b: [
        *b, ["9000000005", 1, "SUP-X", synth.CARTON, "PLT-OTHER", "", 0.1, "EUR", "2026-11-01", "2026-12-12", "2026-12-12", "", "open", "", "DAP", ""]])
    rewrite_csv(data_dir / "acme/erp/goods_receipts.csv", lambda h, b: [
        *b, ["GR-X", "2026-12-12", "", "", "SUP-X", synth.CARTON, "PLT-OTHER", 0, "", "DN", "Insp", ""]])
    out = compute(data_dir)
    assert out["cases"][CARTON_ID]["risk"] == "conditional"
    assert out["cases"][CARTON_ID]["working"]["days"][0]["opening"] == 51000


def test_a_blank_quantity_on_the_plant_makes_only_that_material_unavailable(data_dir):
    def blank_rotor_stock(header, body):
        col = header.index("quantity")
        for row in body:
            if row[2] == synth.ROTOR and row[1] == synth.PLANT:
                row[col] = ""
        return body

    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", blank_rotor_stock)
    out = compute(data_dir)
    rotor = out["cases"][ROTOR_ID]
    assert rotor["risk"] == "unavailable" and rotor["working"] is None
    assert "data missing" in rotor["unavailableReason"] and "stock_snapshot.csv" in rotor["unavailableReason"]
    assert out["cases"][CARTON_ID]["risk"] == "conditional"  # other materials still compute
    assert any(d["kind"] == "data_missing" for d in out["diagnostics"])


def test_a_blank_po_quantity_makes_its_material_unavailable_with_a_row_reference(data_dir):
    def blank_rotor_po(header, body):
        col = header.index("quantity")
        for row in body:
            if row[0] == synth.PO_ROTOR:
                row[col] = ""
        return body

    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", blank_rotor_po)
    out = compute(data_dir)
    assert out["cases"][ROTOR_ID]["risk"] == "unavailable"
    assert "purchase_orders_2025H2-2026.csv:" in out["cases"][ROTOR_ID]["unavailableReason"]
    assert out["cases"][CARTON_ID]["risk"] == "conditional"


# ---------------------------------------------------------------- row position does not change evidence (A7)


def insert_unrelated_po_row_at_top(data_dir: Path) -> None:
    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", lambda h, b: [
        ["9000000077", 1, "SUP-S09", "CMP-ZZZ", "PLT-OTHER", 5, 1, "EUR", "2026-11-01", "2026-12-12", "2026-12-12", "", "open", "", "DAP", ""],
        *b])


def test_an_unrelated_po_row_at_the_top_keeps_the_carton_evidence_ids(data_dir):
    before = compute(data_dir)["cases"][CARTON_ID]
    insert_unrelated_po_row_at_top(data_dir)
    after = compute(data_dir)["cases"][CARTON_ID]
    assert after["evidenceIds"] == before["evidenceIds"]
    assert after["allocations"] == before["allocations"]
    assert after["working"] == before["working"] and after["comparison"] == before["comparison"]


# ---------------------------------------------------------------- unlinked receipts never double count a split (round 2, item 1)


def _split_carton(data_dir, **kw):
    return compute(data_dir, [installment_decision(CARTON_ALLOC, SPLIT)], **kw)["cases"][CARTON_ID]


def test_an_unlinked_pre_cut_receipt_withholds_the_split_instead_of_double_counting(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    write_stock(data_dir, "2026-12-13", 37000)  # the cut already includes the 6,000
    carton = _split_carton(data_dir)
    alloc = carton["allocations"][0]
    assert alloc["status"] == "excluded" and "unlinked receipt" in alloc["reason"]
    friday = days_by_date(carton["working"])["2026-12-18"]
    assert (friday["opening"], friday["inbound"]) == (7720, 0)


def test_an_unlinked_receipt_withholds_a_split_whose_shipment_later_became_ineligible(data_dir):
    def in_delivery(header, body):
        for row in body:
            if row[0] == "SHP-S-287":
                row[header.index("status")] = "in_delivery"
        return body

    rewrite_csv(data_dir / "acme/erp/open_shipments.csv", in_delivery)
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    carton = _split_carton(data_dir)
    assert carton["allocations"][0]["status"] == "excluded" and "unlinked receipt" in carton["allocations"][0]["reason"]
    assert days_by_date(carton["working"])["2026-12-18"]["opening"] == 7720


def test_a_link_to_an_installment_that_does_not_exist_counts_as_unlinked(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    link_receipt(data_dir, "GR-3", f"{CARTON_ALLOC}#review-OLD-1")
    carton = _split_carton(data_dir)
    assert carton["allocations"][0]["status"] == "excluded" and "unlinked receipt" in carton["allocations"][0]["reason"]
    assert days_by_date(carton["working"])["2026-12-18"]["opening"] == 7720


def test_a_same_day_unlinked_receipt_withholds_the_split_until_it_is_linked(data_dir):
    """Section 3 item 3: a same-day receipt whose inclusion cannot be matched gets no stock credit and is not netted into a split."""
    add_receipt(data_dir, "GR-3", "2026-12-11", synth.PO_CARTON, "1", 6000)
    carton = _split_carton(data_dir)
    assert carton["allocations"][0]["status"] == "excluded" and "unlinked receipt" in carton["allocations"][0]["reason"]
    assert days_by_date(carton["working"])["2026-12-18"]["opening"] == 1720


def test_a_valid_link_to_an_existing_installment_still_retires_it(data_dir):
    add_receipt(data_dir, "GR-3", "2026-12-12", synth.PO_CARTON, "1", 6000)
    link_receipt(data_dir, "GR-3", f"{CARTON_ALLOC}#review-1-1")
    carton = _split_carton(data_dir)
    assert carton["allocations"][0]["status"] == "credited"
    assert days_by_date(carton["working"])["2026-12-18"]["opening"] == 7720


# ---------------------------------------------------------------- only required rows make a material unavailable (round 2, item 2)


def test_a_blank_quantity_on_a_closed_po_line_is_a_diagnostic_and_the_material_still_computes(data_dir):
    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", lambda h, b: [
        *b, ["4400000001", 1, "SUP-S01", synth.CARTON, synth.PLANT, "", 0.4, "EUR", "2025-07-01", "2025-08-01", "2025-08-01", "", "closed", "", "DAP", ""]])
    out = compute(data_dir)
    carton = out["cases"][CARTON_ID]
    assert carton["risk"] == "conditional" and carton["working"] is not None
    assert any(d["kind"] == "data_missing" and "purchase_orders_2025H2-2026.csv:" in d["detail"] for d in out["diagnostics"])


def test_a_blank_quantity_on_an_open_po_line_makes_its_material_unavailable(data_dir):
    rewrite_csv(data_dir / "acme/erp/purchase_orders_2025H2-2026.csv", lambda h, b: [
        *b, ["4400000002", 1, "SUP-S01", synth.CARTON, synth.PLANT, "", 0.4, "EUR", "2026-11-01", "2026-12-12", "2026-12-12", "", "open", "", "DAP", ""]])
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["risk"] == "unavailable" and "data missing" in carton["unavailableReason"]


def test_a_blank_stock_quantity_on_an_older_snapshot_is_a_diagnostic_only(data_dir):
    rewrite_csv(data_dir / "acme/erp/stock_snapshot.csv", lambda h, b: [*b, ["2026-12-04", synth.PLANT, synth.CARTON, "BATCH-OLD", "", "PC", 0, 0, ""]])
    out = compute(data_dir)
    assert out["cases"][CARTON_ID]["risk"] == "conditional"
    assert any(d["kind"] == "data_missing" and "stock_snapshot.csv:" in d["detail"] for d in out["diagnostics"])


def test_a_blank_quantity_on_an_old_receipt_for_a_closed_line_is_a_diagnostic_only(data_dir):
    rewrite_csv(data_dir / "acme/erp/goods_receipts.csv", lambda h, b: [
        *b, ["GR-OLD", "2026-10-01", "4400000001", "1", "SUP-S01", synth.CARTON, synth.PLANT, 0, "", "DN", "Insp", ""]])
    out = compute(data_dir)
    assert out["cases"][CARTON_ID]["risk"] == "conditional"
    assert any(d["kind"] == "data_missing" and "goods_receipts.csv:" in d["detail"] for d in out["diagnostics"])


def test_a_blank_quantity_on_a_receipt_after_the_stock_cut_makes_its_material_unavailable(data_dir):
    rewrite_csv(data_dir / "acme/erp/goods_receipts.csv", lambda h, b: [
        *b, ["GR-NEW", "2026-12-12", "", "", "SUP-S01", synth.CARTON, synth.PLANT, 0, "", "DN", "Insp", ""]])
    carton = compute(data_dir)["cases"][CARTON_ID]
    assert carton["risk"] == "unavailable" and "data missing" in carton["unavailableReason"]


# ---------------------------------------------------------------- an unlinked receipt holds only a split that overlaps it (round 3)


SPLIT_6_8 = [{"date": "2026-12-18", "time": "05:30", "quantity": 6000}, {"date": "2026-12-21", "time": None, "quantity": 8000}]


def test_an_unlinked_receipt_that_fits_the_balance_leaves_an_accepted_split_credited(data_dir):
    """The receipt leaves 14,000 open; the accepted 6,000 + 8,000 fits it, so the split stays credited."""
    add_receipt(data_dir, "GR-OLD", "2026-11-20", synth.PO_CARTON, "1", 6000)
    decision = installment_decision(CARTON_ALLOC, SPLIT_6_8)
    carton = compute(data_dir, [decision])["cases"][CARTON_ID]
    alloc = carton["allocations"][0]
    assert alloc["status"] == "credited" and alloc["unconfirmedUnits"] == 0
    assert days_by_date(carton["working"])["2026-12-18"]["inbound"] == 6000
