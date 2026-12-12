"""Build a small synthetic Acme snapshot for credential-free tests and contract fixtures.

Identifiers and names are invented. The numbers mirror the W51 carton case so the acceptance
arithmetic can be checked without the authorized snapshot: 31,000 cartons in stock, a 20,000
carton booking on 12 December, 7,320 cartons a day, and a ProRotor-style status discrepancy.
"""

from __future__ import annotations

import csv
from pathlib import Path

import openpyxl

PLANT = "PLT-SYN"
PLAN_FILE = "acme/context/weekly_plan_2026-W51.xlsx"
TRACKER = "acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx"
CARTON = "CMP-SYN-009"
ROTOR = "CMP-SYN-004"
MAGNET = "CMP-SYN-MAG"
PO_CARTON = "9000000001"
PO_ROTOR = "9000000002"
PO_LATER = "9000000003"


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def build(root: Path, *, stock_carton: int = 31000, duplicate_stock: str | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    acme = root / "acme"
    _write_csv(acme / "erp/purchase_orders_2025H2-2026.csv",
        ["po_number", "po_line", "supplier_id", "material_id", "plant", "quantity", "unit_price", "currency",
         "order_date", "requested_date", "promised_date", "actual_delivery_date", "status", "buyer", "incoterm", "note"],
        [
            [PO_CARTON, 1, "SUP-S01", CARTON, PLANT, 20000, 0.42, "EUR", "2026-11-01", "2026-12-12", "2026-12-12", "", "open", "", "DAP", ""],
            [PO_ROTOR, 1, "SUP-S02", ROTOR, PLANT, 42000, 24.6, "CNY", "2026-10-01", "2026-12-08", "2026-12-12", "", "open", "", "FOB", ""],
            [PO_LATER, 1, "SUP-S01", CARTON, PLANT, 70000, 0.42, "EUR", "2026-11-20", "2026-12-21", "2026-12-21", "", "open", "", "DAP", ""],
        ])
    receipts = [["GR-1", "2026-11-30", PO_LATER, "1", "SUP-S01", CARTON, PLANT, 70000, 68687, "DN-1", "Insp", ""]]
    receipts.append(["GR-2", "2026-10-12", "", "", "SUP-S01", CARTON, PLANT, 0, 500, "DN-2", "Insp", "no PO"])
    _write_csv(acme / "erp/goods_receipts.csv",
        ["gr_number", "gr_date", "po_number", "po_line", "supplier_id", "material_id", "plant", "qty_ordered", "qty_received", "delivery_note", "inspector", "remark"],
        receipts)
    stock = [
        ["2026-12-11", PLANT, CARTON, "BATCH-C", stock_carton, "PC", 36600, 4.2, "2026-12-04"],
        ["2026-12-11", PLANT, ROTOR, "BATCH-R1", 26500, "PC", 73000, 9.0, "2026-12-04"],
        ["2026-12-11", PLANT, ROTOR, "BATCH-R2", 39500, "PC", 73000, 9.0, "2026-12-04"],
        ["2026-12-11", PLANT, MAGNET, "", 0, "PC", 0, 0, ""],
    ]
    if duplicate_stock == "same":  # a repeated copy with identical values counts once
        stock.append(["2026-12-11", PLANT, CARTON, "BATCH-C", stock_carton, "PC", 36600, 4.2, "2026-12-04"])
    elif duplicate_stock == "conflict":  # the same lot with a different quantity is unavailable
        stock.append(["2026-12-11", PLANT, CARTON, "BATCH-C", stock_carton + 5, "PC", 36600, 4.2, "2026-12-04"])
    _write_csv(acme / "erp/stock_snapshot.csv",
        ["snapshot_date", "site", "material_id", "batch", "quantity", "uom", "safety_stock", "days_of_cover", "last_count"],
        stock)
    _write_csv(acme / "erp/open_shipments.csv",
        ["shipment_id", "carrier_id", "mode", "reference", "supplier_id", "po_numbers", "material_ids", "route_id", "origin",
         "destination", "via", "dest_site", "etd", "eta", "status", "last_lat", "last_lon", "updated_at", "note"],
        [
            ["SHP-S-287", "LSP-S", "road", "PO S7K", "SUP-S01", PO_CARTON, CARTON, "RT-1", "PL", PLANT, "", PLANT,
             "2026-12-11", "2026-12-12", "booked", "", "", "2026-12-11T16:00:00+01:00", ""],
            ["SHP-S-234", "LSP-S", "sea", "NHSU-S1", "SUP-S02", PO_ROTOR, ROTOR, "RT-2", "CNYTN", "DEHAM", "SGSIN", PLANT,
             "2026-11-04", "2026-12-10", "arrived_port", "", "", "2026-12-11T15:00:00+01:00", ""],
            ["SHP-S-308", "LSP-S", "road", "PO S1896", "SUP-S01", PO_LATER, CARTON, "RT-1", "PL", PLANT, "", PLANT,
             "2026-12-15", "2026-12-20", "booked", "", "", "2026-12-11T03:00:00+01:00", ""],
        ])
    _write_csv(acme / "master/products.csv",
        ["product_id", "name", "product_line", "lifecycle", "sop_date", "plan_weekly_units", "plants", "assembly_line", "std_cost_eur"],
        [["FG-SYN-1", "Synthetic pump", "SYN", "series", "2020-01-01", 36000, PLANT, "L1", 20.0]])
    _write_csv(acme / "master/bom.csv", ["parent_id", "child_id", "qty_per", "valid_from", "valid_to"], [
        ["FG-SYN-1", CARTON, 1, "2024-01-01", "9999-12-31"],
        ["FG-SYN-1", ROTOR, 1, "2024-01-01", "9999-12-31"],
        ["FG-SYN-1", MAGNET, 4, "2024-01-01", "9999-12-31"],
    ])
    _write_csv(acme / "master/components.csv", ["component_id", "description", "category", "uom", "abc_class", "critical", "drawing_rev"], [
        [CARTON, "Shipping carton", "Packaging", "PC", "B", "N", "A"],
        [ROTOR, "Rotor assembly", "Motor", "PC", "A", "Y", "A"],
        [MAGNET, "Magnet segment (fitted by supplier)", "Magnets", "PC", "A", "Y", "A"],
    ])
    _write_csv(acme / "master/sites.csv", ["site_id", "name", "operator", "type", "country", "city", "lat", "lon"],
               [[PLANT, "Synthetic plant", "Acme", "plant", "DE", "Hamburg", 53.5, 10.0]])
    supplier_dir = acme.parent / "suppliers"
    _write_csv(supplier_dir / "SUP-S01_Carton/profile.csv",
        ["supplier_id", "name", "legal_name", "category", "country", "city", "lat", "lon", "currency", "payment_terms",
         "incoterm", "supplier_since", "status", "qualification_status", "contact_name", "contact_email", "phone", "preferred_language", "notes"],
        [["SUP-S01", "Synthetic Carton", "Synthetic Carton GmbH", "Packaging", "PL", "Poznan", 52, 17, "EUR", "NET30", "DAP",
          "2021-01-01", "active", "qualified", "Alex Example", "alex.example@suppliers.invalid", "", "en", ""]])
    _write_csv(supplier_dir / "SUP-S01_Carton/components.csv",
        ["component_id", "description", "category", "share", "unit_price", "currency", "lead_time_days", "moq", "primary", "note"],
        [[CARTON, "Shipping carton", "Packaging", 1.0, 0.42, "EUR", 21, 5000, "Y", ""]])
    _write_csv(supplier_dir / "SUP-S02_Rotor/profile.csv",
        ["supplier_id", "name", "legal_name", "category", "country", "city", "lat", "lon", "currency", "payment_terms",
         "incoterm", "supplier_since", "status", "qualification_status", "contact_name", "contact_email", "phone", "preferred_language", "notes"],
        [["SUP-S02", "Synthetic Rotor", "Synthetic Rotor Co", "Motor", "CN", "Guangzhou", 23, 113, "CNY", "NET30", "FOB",
          "2019-09-01", "active", "qualified", "Bo Example", "bo.example@suppliers.invalid", "", "en", ""]])
    _write_csv(supplier_dir / "SUP-S02_Rotor/components.csv",
        ["component_id", "description", "category", "share", "unit_price", "currency", "lead_time_days", "moq", "primary", "note"],
        [[ROTOR, "Rotor assembly", "Motor", 1.0, 24.6, "CNY", 63, 5000, "Y", ""],
         [MAGNET, "Magnet segment", "Magnets", 1.0, 0.0, "CNY", 63, 0, "Y",
          f"fitted by supplier into {ROTOR}; not ordered, received or stocked separately"]])

    plan = openpyxl.Workbook()
    ws = plan.active
    ws.title = "Plan"
    ws.append(["Weekly plan synthetic"])
    ws.append([])
    ws.append(["Product", "Name", "Line", "Pumps per week", "Pumps per day", "Shifts"])
    ws.append(["FG-SYN-1", "Synthetic pump", "L1", 36000, 7320, "2"])
    parts = plan.create_sheet("Parts")
    parts.append(["Parts for the week"])
    parts.append([])
    parts.append(["Part", "Description", "Per ECP-12", "Per ECP-48", "Per ECP-HV", "Use per day", "ERP stock", "Days of cover", "Due by Friday", "Status"])
    parts.append([CARTON, "Shipping carton", 1, 1, 1, 7320, stock_carton, 4.2, 20000, "ok"])
    parts.append([ROTOR, "Rotor assembly", 1, 1, 1, 7320, 66000, 9, 42000, "ok"])
    parts.append([MAGNET, "Magnet segment", 4, 4, 4, 29280, 0, 0, 0, "CHECK"])
    inbound = plan.create_sheet("Inbound")
    inbound.append(["Supplier", "Part", "Quantity", "Mode", "Reference", "ETD", "ETA", "Status", "Comment"])
    inbound.append(["Synthetic Carton", CARTON, 20000, "road", "PO S7K", "2026-12-11", "2026-12-12", "booked", None])
    inbound.append(["Synthetic Rotor", ROTOR, 42000, "sea", "NHSU-S1", "2026-11-04", "2026-12-10", "arrived port", None])
    plan_path = root / PLAN_FILE
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan.save(plan_path)

    tracker_path = root / TRACKER
    wb = openpyxl.Workbook()
    tws = wb.active
    tws.title = "Tracker"
    tws.append(["Shipment", "Carrier", "Mode", "Container/AWB", "Supplier", "POs", "From", "To", "ETD", "ETA", "Status", "Comment"])
    tws.append(["SHP-S-234", "LSP-S", "sea", "NHSU-S1", "Synthetic Rotor", PO_ROTOR, "CNYTN", "DEHAM", "2026-11-04", "2026-12-10", "in transit", "RP: call terminal"])
    tracker_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(tracker_path)
    return root


if __name__ == "__main__":
    import sys

    print(build(Path(sys.argv[1])))
