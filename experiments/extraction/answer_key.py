"""Build the answer key for stream 1 deterministically (no AI).

    python -I answer_key.py            # writes answer_key.json next to this file

1. OC lines: every OC PDF is parsed with the PyMuPDF text layer (rows: item, material, qty,
   price, currency, confirmed date) and joined to SAP purchase_orders_2025H2-2026.csv by
   PO number + po_line (item 00020 = line 2; joining on material gives a false 14). Lines whose OC date is later than SAP promised_date are Felix's list.
2. Scans: every GR line from goods_receipts.csv by delivery-note number, with hand-checked overrides.
3. Image-only contracts (Dongguan, Karton Nowak): values read by eye from Apple Vision OCR text.
Only values, file names and row anchors are written; the key is reference data for scoring.
"""
import csv, glob, json, os, re, pathlib
import pymupdf

DATA = pathlib.Path(os.environ.get("ACME_DATA", "/Users/kiko/Desktop/2KO/Karim/data/raw/acme-data"))
HERE = pathlib.Path(__file__).parent
ROW = re.compile(r"^(000\d0)\n([A-Z]{2,}-[A-Z0-9-]+)\n(.*?)\n([\d,]+)\n([\d.]+)\n([A-Z]{3})\n(\d{4}-\d{2}-\d{2})$", re.S | re.M)

def oc_rows(path):
    doc = pymupdf.open(path)
    text = "\n".join(p.get_text() for p in doc)
    head = re.search(r"(OA\d+)", text); po = re.search(r"Your order (\d{10})", text)
    rows = []
    for m in ROW.finditer(text):
        rows.append(dict(item=m[1], material=m[2], qty=int(m[4].replace(",", "")), unit_price=float(m[5]),
                         currency=m[6], confirmed_date=m[7], qty_text=m[4], price_text=m[5]))
    return dict(file=str(path.relative_to(DATA)), oc=head[1] if head else None, po=po[1] if po else None, rows=rows)

def main():
    sap, by_po = {}, {}
    for r in csv.DictReader(open(DATA / "acme/erp/purchase_orders_2025H2-2026.csv")):
        sap[(r["po_number"], int(r["po_line"]))] = r
        by_po.setdefault(r["po_number"], []).append(r)
    ocs, later, unparsed = [], [], []
    for f in sorted(DATA.glob("suppliers/*/order_confirmations/*.pdf")):
        oc = oc_rows(f)
        if not oc["rows"]:
            unparsed.append(oc["file"]); continue
        ocs.append(oc)
        for row in oc["rows"]:
            s = sap.get((oc["po"], int(row["item"]) // 10))  # OC item 00020 = SAP po_line 2 (a PO can repeat a material)
            row["sap_material"] = s["material_id"] if s else None
            row["sap_promised_date"] = s["promised_date"] if s else None
            if s and s["promised_date"] and row["confirmed_date"] > s["promised_date"]:
                later.append(dict(file=oc["file"], supplier=oc["file"].split("/")[1], po=oc["po"], po_line=s["po_line"],
                                  item=row["item"], material=row["material"], qty=row["qty"],
                                  oc_date=row["confirmed_date"], sap_promised_date=s["promised_date"], status=s["status"]))
    # Scans: one row per GR line (goods_receipts.csv keyed by delivery note). SAP qty_received is the
    # reference except where a person checked the scan by eye (overrides below: SAP itself is wrong there).
    overrides = {("WZ-261208-286", "CMP-ECP-011"): (8000, "handwritten 8 000 replaces printed 80,000 (crossed out); SAP GR says 80,000")}
    hand_checked = {"WZ-261208-286": "8,000 handwritten vs crossed-out 80,000", "SN-261102-355": "24,000 under the stamp",
                    "DN-261103-109": "3,762"}
    grs = list(csv.DictReader(open(DATA / "acme/erp/goods_receipts.csv")))
    scans = []
    for f in sorted(DATA.glob("acme/receiving/PLT-HAM/*")):
        if f.suffix.lower() not in (".jpg", ".png"):
            continue
        dn = f.stem.split("_", 1)[1]
        lines = []
        for g in grs:
            if g["delivery_note"] == dn:
                q, note = overrides.get((dn, g["material_id"]), (int(g["qty_received"]), g["remark"]))
                lines.append(dict(po=g["po_number"], po_line=g["po_line"], material=g["material_id"], qty=q,
                                  sap_qty_received=int(g["qty_received"]), note=note))
        scans.append(dict(file=str(f.relative_to(DATA)), delivery_note=dn, po=",".join(sorted({l["po"] for l in lines})) or None,
                          hand_checked=hand_checked.get(dn), lines=lines))
    contracts = [
        dict(file="suppliers/SUP-0019_Dongguan_Precision_Housings/contracts/SUP-0019_Supply_Agreement_2018.pdf",
             contract_no="PC-0019-2018", start_date="2018-03-01", end_date="2027-02-28", incoterm="FOB Yantian",
             payment_terms="NET30", currency="CNY",
             prices={"CMP-ECP-003": 6.09, "CMP-ECP-005": 21.01, "CMP-ECP-006": 3.33, "CMP-ECP-007": 83.31}),
        dict(file="suppliers/SUP-0028_Karton_Nowak/contracts/SUP-0028_Supply_Agreement_2021.pdf",
             contract_no="PC-0028-2021", start_date="2021-01-01", end_date="2027-12-31", incoterm="DAP Hamburg",
             payment_terms="NET30", currency="EUR",
             prices={"CMP-ECP-008": 0.03, "CMP-ECP-009": 0.42, "CMP-ECP-010": 0.06, "CMP-ECP-011": 0.22}),
    ]
    out = dict(oc_lines_total=sum(len(o["rows"]) for o in ocs), ocs_parsed=len(ocs), ocs_unparsed=unparsed,
               later_than_sap=later, scans=scans, contracts=contracts, ocs=ocs)
    json.dump(out, open(HERE / "answer_key.json", "w"), indent=1, ensure_ascii=False)
    by = {}
    for l in later: by[l["supplier"]] = by.get(l["supplier"], 0) + 1
    print(f"OCs parsed {len(ocs)}, unparsed {len(unparsed)}, lines {out['oc_lines_total']}; later than SAP: {len(later)} {by}")

if __name__ == "__main__":
    main()
