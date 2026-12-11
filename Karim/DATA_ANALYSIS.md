# Acme portal data: what it is and how good it is

The snapshot is the kickoff dataset, synced 11 Dec 2026 at 18:11: 400 files, 46.4 MB.
Downloaded with the team token into `Karim/data/` (gitignored). The token is in `Karim/.env`, also gitignored.
Lio's rule: use the data only for this hackathon and do not share it outside the team.

## 1. How to get it

| Endpoint | What it returns |
|---|---|
| `GET /api/v1/files` | Every file with its path, size, SHA-256 and URL. Use the hash to see what a sync changed. |
| `GET /api/v1/files/{path}` | One file |
| `GET /api/v1/archive.zip` | Everything at once |
| `GET /api/v1/openapi.json` | The spec, with no auth needed |

- **Auth:** `Authorization: Bearer <team token>`. There is no hard rate limit, but cache what you download.
- **Syncs:** every few hours a sync adds rows and changes existing ones, for example a status change or a shipment that moved. A changed file is replaced whole, with the same layout. New documents appear next to the old ones.

## 2. What is in it

```
acme/
  master/      sites, products, bom, components, ports, routes, logistics_providers   (clean CSV)
  erp/         purchase_orders_legacy_2024-2025H1.csv (old SAP layout), purchase_orders_2025H2-2026.csv,
               goods_receipts.csv, stock_snapshot.csv, open_shipments.csv
  logistics/   open_shipments_tracker_v37_FINAL_final2.xlsx   (hand-kept spreadsheet)
  context/     company_profile.md, contacts.csv, org_chart_procurement.pdf, approval_policy_PP-07.pdf,
               weekly_plan_2026-W51.xlsx
  receiving/PLT-HAM/  60 delivery-note scans (jpg/png, 28 Sep to 11 Dec 2026) + 1 inspection report PDF
suppliers/SUP-00xx_<Name>/
  profile.csv, components.csv, contracts/*.pdf, order_confirmations/*.pdf (297 files), notices/*.xlsx|pdf
```

| Supplier | Country | Parts | Contract | Docs language |
|---|---|---|---|---|
| SUP-0010 Hwaseong Electronics | KR | MCB-48 (001, 70%), MCB-12 (002, 70%) | LTA, **expires 2026-12-31** | Korean / English |
| SUP-0011 Boise Semi | US | 001, 002 (30% second source) | Sales Agreement, until 2028 | English |
| SUP-0018 Pune Diecast Works | IN | HV housing 007 (20%, second source) | Framework 2026, **conditional release** | English |
| SUP-0019 Dongguan Precision Housings | CN | impeller 003 (60%), housing 005, bracket 006, HV housing 007 (80%) | Agreement 2018, **expires 2027-02-28**, scanned | Chinese / English |
| SUP-0028 Karton Nowak | PL | label 008, carton 009, leaflet 010, HV label 011 | Agreement 2021, until 2027-12, scanned | Polish |
| SUP-0029 Guangzhou ProRotor | CN | impeller 003 (40%), rotor 004 (+ magnets MAG-005 inside) | Framework 2023, until 2027-08 | Chinese / English, **own part numbers** |

Products (BOM): ECP-12 (9,000/week), ECP-48 (24,000/week), ECP-HV (3,600/week, in series since 2026-06). All three are built at one plant in Hamburg, and any missing part stops the line.

## 3. Field-by-field

### `erp/purchase_orders_2025H2-2026.csv`: 582 lines, 330 POs, ordered 2025-07-01 to 2026-12-11
| Field | Meaning | Quality |
|---|---|---|
| po_number / po_line | SAP PO (45003xxxxx) and line | Complete. Lines of one PO often have different order dates (263 POs). Cancellations are separate lines `51/52`. |
| supplier_id, material_id, plant | Keys to master data | Complete and consistent (6 suppliers, 11 parts, 1 plant) |
| quantity | Ordered pcs | **Negative on the 6 cancellation lines** (`note=cancellation`) |
| unit_price, currency | Price in supplier currency (CNY/USD/EUR/INR) | Complete. Mixed currencies, with no EUR value. |
| order_date, requested_date, promised_date | Order, wanted, confirmed date | Complete, ISO |
| actual_delivery_date | Arrival | Blank on 79 rows (= open/cancelled/awaiting) |
| status | delivered 503 · open 70 · cancelled 6 · awaiting_approval 3 | Consistent with the dates |
| buyer | Felix Brunner / Paul Winter / Mei Lin | Full names |
| incoterm | FOB Yantian/Busan/Nhava Sheva, DAP/DDP Hamburg | **Boise says DDP but the contract says EXW** (see 5) |

### `erp/purchase_orders_legacy_2024-2025H1.csv`: 323 lines, 2024-08 to 2025-06. Old SAP export
- **Different everything:** `;` delimiter, CRLF line endings, German SAP column names, decimal comma (`3,3300`), US dates (`08/16/2024`), line numbers `00010`, and the supplier as a bare number (`19` = SUP-0019).
- **Column mapping:** EBELN=po_number, EBELP=line, LIFNR=supplier, MATNR=material, MENGE=qty, NETPR=price, BEDAT=order date, EINDT=requested, ZZCONF=promised, WEDAT=delivered, ZZSTAT (GL=delivered, LO=open, 8 rows), ERNAM=buyer short code (FBRUNN/PWINTE/MLIN).
- **What's missing:** no currency, no incoterm, no note.
- **Overlap:** no duplicate PO lines. PO 4500318616 has lines in both files.

### `erp/goods_receipts.csv`: 884 receipts, 2024-10 to 2026-12-11
- **Fields:** gr_number, gr_date, po_number, po_line, supplier_id, material_id, plant, qty_ordered, qty_received, delivery_note, inspector, remark.
- **PO links:** 881 of 884 link cleanly to a PO line, with matching supplier, material and qty.
- **No PO reference (3 rows):** Dongguan shipped **DG-CAP-040 "transport cap"**, a material not in the system, 78,000 pcs in total. They were booked to "consumables".
- **Short receipts:** 154 receipts are short of the ordered quantity, and 59 of them have no remark. 32 PO lines remain under-received.
- **Over-deliveries:** 16 PO lines were over-delivered.
- **Delivery-note prefixes:** DN- (KR/US/IN), SN- (CN), WZ- (PL). 109 delivery notes appear on more than one GR (split bookings).
- **Remark field:** free text in inconsistent wording ("partial delivery" / "short delivery" / "qty short" / "short delivery, supplier informed").

### `erp/stock_snapshot.csv`: 31 batch rows, as of 2026-12-11
- **Fields:** snapshot_date, site, material_id, batch (= GR number), quantity, uom, safety_stock, days_of_cover, last_count.
- **Book stock:** this is book stock, not counted (`last_count` up to 2 weeks old).
- **Below safety stock:** CMP-ECP-004 rotor (66,000 vs 73,000), CMP-ECP-005 housing (52,000 vs 66,000) and CMP-ECP-009 carton (31,000 vs 36,600, **4.2 days of cover**).
- **Includes known-bad receipts:**
  - The HV label batch 5000413588 is 80,000 pcs, but the scan shows **8,000** (see 5).
  - The HV housing batch 5000413585 (1,400 pcs) **failed incoming inspection** and is still "unrestricted".

### `erp/open_shipments.csv`: 28 shipments (system) vs `logistics/…tracker_v37_FINAL_final2.xlsx`: 17 rows (manual)
- **Fields:** shipment_id, carrier, mode, reference (container/AWB), supplier, po_numbers and material_ids (`|`-separated, many-to-many), route, origin/destination/via, etd, eta, status (booked/in_transit/arrived_port), last_lat/lon, updated_at, note.
- **Tracker gaps:** the tracker has none of the 11 booked shipments and none of the air or road shipments. It shows SHP-04234 as "in transit", but the system says arrived_port, discharged on 10 Dec and waiting for pick-up. It uses supplier names instead of IDs and `, ` instead of `|`.
- **GPS anomalies:** several sea shipments report positions over Poland/Ukraine (e.g. 51.6, 22.5), which is not on a Busan to Singapore to Hamburg sea route.
- **Expedites:** some POs ship as air freight (Hwaseong 12,000 MCB-48, Boise 9,000 MCB-48). These are expedites that need approval under PP-07 §4.

### `context/weekly_plan_2026-W51.xlsx`: Plan / Parts / Inbound / Notes
- **Parts sheet:** daily use per part, ERP stock, days of cover, "due by Friday" and status. It matches the stock snapshot exactly.
- **Status flag:** it says **"ok" for everything**, even parts below safety stock. It flags `CMP-MAG-005` as **CHECK** (0 stock, 29,280/day), which is a false alarm: the magnets come inside the rotor and are never ordered separately. The BOM still lists them ×4.

### Master data: clean, small
- **Contents:** sites, products, BOM (valid_from/to), components (ABC class, critical flag, `drawing_rev`), ports (UN/LOCODE + IATA), routes (transit days) and carriers.
- **Supplier files:** each supplier folder has its own `components.csv` with share, price, lead time and MOQ. **These prices are the original contract prices and are out of date** compared with current POs.

### Documents (PDF/scans)
- **Order confirmations:** 297 OCs, all with a text layer. I parsed all 523 lines, and every one matches an ERP PO line on material and qty.
  - 5 OCs confirm **higher prices** than the PO: Boise 11.26 vs 10.93, Dongguan 21.43 vs 21.01 and 6.33 vs 6.09, ProRotor 26.39 vs 25.62 twice.
  - 3 OCs confirm a **later date** than the ERP promised date (by 7 to 14 days), so the ERP date is stale.
  - 33 newer POs have no OC in the folders.
- **Contracts:** Dongguan and Karton Nowak contracts are **image-only scans** and need OCR or vision. The others have text.
- **Delivery-note scans:** 60 scans in the supplier's language, covering only 28 Sep to 11 Dec (97 GRs in that window). They carry handwritten corrections.
- **Price lists (xlsx):** each has a free-text "Reason" row below the table. ProRotor's uses supplier part numbers.

## 4. Data-quality summary

| Problem | Where |
|---|---|
| Two PO formats (delimiter, decimal comma, US dates, SAP names, numeric supplier IDs) | erp/ |
| Same facts kept twice and disagreeing (system vs tracker, ERP promised vs OC) | shipments, POs |
| Book stock ≠ physical (receiving books the printed qty, not the corrected one) | stock, GR, scans |
| Free-text remarks, inconsistent and often missing | GR.remark |
| Supplier part numbers (PR-IM-0312, PR-RA-2207) need the contract's cross-reference | ProRotor docs |
| Mixed currencies with no FX rate in the data | POs, contracts |
| Unknown material with no PO (DG-CAP-040) | GR, scans |
| BOM line that is not a purchased part (MAG-005) triggers a false alarm | bom, weekly plan |
| Scanned documents only (2 contracts, all delivery notes) | suppliers/, receiving/ |
| Multilingual documents (KO, ZH, PL, EN) | everywhere |
| Stale supplier master (components.csv prices) | suppliers/*/components.csv |

What works: master data and IDs are clean, every GR (except the caps) links to a PO, every OC links to a PO, there are no duplicate rows, and the ISO dates in the new files are consistent.

## 5. Real business problems hidden in the data
These are the stories the data is built around.

1. **Hwaseong LTA expires 31 Dec 2026, and renewal must be signed by 15 Dec** (§12). Without it, after 1 Jan the main MCB supplier (70%, A-class, critical) goes to list prices, NET30 and no capacity reservation. Hwaseong is also the latest supplier: **50% of deliveries are late**, by 3.4 days on average and up to 24. Late-delivery penalties are 2%/week, capped at 10% (§7), and claims expire after 12 months.
2. **Contract prices are not respected:**
   - ProRotor raised prices +4% on 2025-06-24, but its contract fixes prices for the calendar year (§5).
   - Dongguan raised prices twice (+3% on 2026-07-01, +3% on 2026-08-24). Its contract requires 90 days' notice and written agreement (§5.2).
   - Five OCs confirm prices above the PO.
3. **Boise "DDP" is a lie in the ERP:** 112 PO lines say DDP Hamburg. The contract says EXW Boise, and every OC says "DDP is not agreed; freight, insurance and duties prepaid by Seller and **added to the invoice**." That is hidden freight cost.
4. **Two impeller suppliers make different drawing revisions:**
   - Master data says CMP-ECP-003 is rev **B**.
   - Dongguan moulds to rev **C** "received from Acme Engineering on 2026-08-07".
   - ProRotor still moulds to rev **B**.
5. **Pune (HV housing second source) is a compliance and quality mess:**
   - Its conditional release dated 2026-08-01 expired after 90 days (PP-07 §5), so 3 new POs sit in `awaiting_approval`.
   - Extending it needs the Castings Category Lead, **and that position is vacant**.
   - Pune's own OCs claim "approved for serial supply".
   - The last lot **failed incoming inspection** (9/125 leak, AQL reject) but was booked as usable stock.
6. **Karton Nowak plant downtime this weekend:** a Polish-language notice (30 Nov) says the offset and corrugated lines are down from 12 Dec 14:00 to 14 Dec 06:00. Express offset orders are only accepted until **12 Dec 09:00**. Cartons are the part with the lowest cover (4.2 days).
7. **HV warning labels booked 80,000 but 8,000 delivered:** the scan shows the printed number crossed out and handwritten 8,000. The ERP took 80,000 ("over delivery accepted").
8. **Rare-earth exposure:** the rotor magnets come from one sub-supplier (Jiangxi RareMag), and ProRotor's force-majeure clause covers export restrictions on rare earths.
9. **Dongguan sends unordered "transport caps" (DG-CAP-040)**, 3 times, with no PO.
10. **Dongguan contract expires 2027-02-28.** It is the single source for housings and brackets (100%), so renewal planning is due now.

## 6. Ideas for the team
- **Contract Guard:** extract contract terms from PDFs and scans, then check every PO, OC and price list against them. This covers points 2, 3, 1 and 10, the most findings with clear euro value.
- **Data Detective:** reconcile scan vs GR vs stock vs tracker. This covers points 7, 5, 9 and the GPS/tracker gaps.
- **Shortage Radar:** use real cover (corrected stock, OC dates, shipment ETAs, supplier notices). This covers points 6 and 5 and the parts below safety stock.
- **Agent-to-agent email** works with all 6 suppliers and 5 Acme people. Register sender addresses under Settings first.
