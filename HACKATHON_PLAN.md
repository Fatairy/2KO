# Shortage Radar and Supplier Chaser

## The 24-hour deliverable

A Hamburg planner opens a case, sees the first production day at risk and the shipment it depends on, reviews a supplier follow-up, and sends it from the team's registered Gmail address. The app reads the supplier's reply, previews its impact, and applies the change after planner approval. The planner can trace each resulting date and quantity back to source evidence and a human decision.

**MVP.** Run the supplied W51 snapshot locally for one plant. Demonstrate one complete carton case and one source status discrepancy. The engine discovers cases from imported records. It uses the carton and ProRotor IDs below as test expectations. Keep the replay in a separate database populated from the same real snapshot, with a clearly labeled synthetic reply and Gmail actions disabled. Data refresh is on demand.

**Refined after round one with Acme (11 Dec, all five answered).** Nothing above is dropped. Shortage Radar, Supplier Chaser and the carton case stay the main demo story. On top of them we add a **shared core** and **one view tailored to each person**. Sections 8 and 9 cover both. The source material is in `Karim/clients/`: read `INSIGHTS.md` first, and use `HISTORY.md` for the pitch slides.

**Confirmed email workflow.** The app drafts the message. A teammate reviews it and sends it manually in Gmail. Copying an approved draft and manually recording a send are distinct events. For replies, target read-only Gmail import followed by an explicit planner approval. If Gmail authorization is blocked, paste the actual reply into the same review flow.

**Start together.** A sets up the local importer and checks portal access. B registers the Gmail sender, identifies an organizer-permitted agent step on minimal real case or reply facts, smoke-tests OpenAI with synthetic data, and sends an interview question to Acme. C commits synthetic API response fixtures and starts the two screens. By H+2 each person can run a credential-free smoke test from a clean checkout. Use the authorized snapshot for the H+7 forecast check. The [milestone table](#6-milestones-and-acceptance-gates) sets the handoff and fallback times.

## 1. The demo case and its acceptance numbers

| Input | Value from the local snapshot |
|---|---|
| Case | `PLT-HAM` / `CMP-ECP-009` shipping cartons / W51, 14–18 December 2026 |
| Opening book stock | 31,000 cartons |
| Daily demand | 7,320 cartons, one per pump across the three products |
| Inbound | PO `4500318981/1`, 20,000 cartons from Karton Nowak, shipment `SHP-2026-04287`, reference `PO 7K21M`, booked for plant arrival on 12 December |
| Closing stock if booked delivery arrives in time | 14,400 on Friday |
| If 20,000 arrive after the week | 1,720 left at Friday opening. Friday 18 December is the first short day, with 5,600 units of unmet demand by close. |

The initial case is conditional on a booked delivery. An approved on-time reply can confirm the commitment and leave the Friday balance at 14,400. An approved slip to 21 December shows a Friday shortage of 5,600 versus zero unmet demand in the original booked projection. A supplier commitment still represents expected supply until the plant posts a usable receipt. The replay uses the 21 December reply. The W51 workbook, SAP PO, and carrier export describe the same 20,000 units.

A draft for the test case could use the subject **[Chase C-123] Dock ETA confirmation for PO 4500318981**. The app supplies the actual chase reference. The message asks “Hi Agnieszka, can you confirm how many of the 20,000 cartons on PO 4500318981, line 1, are allocated or dispatched on shipment PO 7K21M, and the expected date and time at the Hamburg plant dock? If the full quantity will arrive after the start of Friday's production on 18 December, what partial quantity could reach the plant sooner?” Generate the actual draft from the imported allocation.

**Evidence companion.** ProRotor shipment `SHP-2026-04234` appears as `in transit` in the tracker and `arrived_port` in the shipment export. The tracker row lacks its own observation timestamp, so show both records and queue the status discrepancy for verification. A separate housing shipment, `SHP-2026-04246`, shows an 18 December port ETA and a 20 December PO promise. Display both dates with their milestone labels. Neither supplies a dock ETA. Raj confirmed by email that "the carrier is right", so the tracker is stale. This shipment feeds both Felix's conflicts view and Raj's timeline (section 8). A second confirmed conflict is PO `4500318980`: Felix says the order confirmation is the current promise and SAP is stale.

**Data note.** A parse of every OC PDF finds **3 lines** that confirm a later date than SAP `promised_date`: 4500318980/1 (Hwaseong, open), 4500318726/1 (Boise, delivered) and 4500318822/1 (Karton Nowak, delivered). This matches `Karim/DATA_ANALYSIS.md`. An earlier count of 14 came from a matching bug (it matched on material instead of PO line), so ignore it. The answer key is `contracts/core/fixtures/oc-later-than-sap.json`.

## 2. Architecture and ownership

The product has two layers: a **shared core** that every feature uses, and the **features** on top of it. The core comes first, because nothing above it can be shown without it.

```mermaid
flowchart TB
    subgraph CORE[Shared core]
        I[Import + evidence records] --> T[Document tracing: index, OCR, locate quote]
        T --> CL[Claims linked to order / shipment / batch / supplier]
        CL --> CF[Conflicts + decisions + history]
        CF --> AC[Approval card + EvidenceViewer]
    end
    CORE --> F1[Shortage Radar + Supplier Chaser]
    CORE --> F2[Felix: conflicts]
    CORE --> F3[Raj: shipment timeline]
    CORE --> F4[Clara: rule check]
```

The demo flow inside Shortage Radar and Supplier Chaser:
```mermaid
flowchart LR
    S[Portal snapshot and updates] --> A[Import and preserve evidence]
    A --> R[Deterministic Shortage Radar]
    R --> V[Queue and case timeline]
    V --> D[OpenAI drafts supplier chase]
    D --> H[Human reviews and sends in Gmail]
    H --> P[Read-only Gmail or pasted reply]
    P --> X[OpenAI extracts candidate update]
    X --> Q[Impact preview and planner review]
    Q --> R
```

The team chose one FastAPI backend, SQLite, and a React/TypeScript frontend. Vite proxies `/api` during development. FastAPI serves the production build on `127.0.0.1:8000` for the demo. Run one backend process. Forecasting and the audit history remain available during an OpenAI or Gmail outage.

| Decision | Alternative considered and trade-off |
|---|---|
| Single local app and SQLite | A hosted API and database would make remote demos easier. This team needs one recording laptop and atomic review writes. Local setup saves deployment time and keeps source files and mailbox captures on the machine. The agent sends only organizer-permitted excerpts to OpenAI. |
| Deterministic forecast with OpenAI for language | A model-generated forecast would reduce rule-writing initially. Deterministic arithmetic makes every quantity reproducible and leaves the timeline available when model requests fail. |
| Human sending with read-only reply import | Gmail sending would reduce a click but requires write permissions and retry safeguards for duplicate sends. Manual sending matches the team's agreed workflow. Pasting remains available if OAuth setup takes too long. |

**Core (shared, built first).** Each piece has one owner and a fixture, so the features can start against it before it's finished.

| Core piece | What it is | Owner | Ready when |
|---|---|---|---|
| **Import + evidence records** | Portal import, file hash, path/row/sheet, timestamps (section 3) | A | The case fixture is published |
| **Document tracing** | PDF word index, OCR of scans, locating a quote → page + box (section 10) | A, backend: `backend/core/tracing/` | `GET /evidence/{claim_id}` answers the 3 proven examples |
| **Claims extraction with quote** | OpenAI reads OCs, contracts, scans and replies → value + exact quote; unverified when the quote isn't found | B | the 3 later-date OC lines come out as claims with quotes |
| **Claims, conflicts, decisions, history** | Claims linked to order/shipment/batch/supplier; two disagreeing claims → a conflict; a person's decision and the before/after are kept | A | `SHP-2026-04234` and PO `4500318980` show up as conflicts |
| **Approval card + EvidenceViewer** | One card (claim, highlighted evidence, proposed action, approve/edit/reject) and one viewer (page + overlay, or a table row) | C | The card renders the fixture with a highlight |

**Features (on the core).** Shortage Radar + Supplier Chaser (A, B, C as below), and the views for Felix and Raj (C on A's conflict and timeline APIs) and for Clara (B extracts the rules, C shows them), as in section 8.

A carries the most core work, including **document tracing** (decided by Karim, 11 Dec). Tracing stands alone, so A can start it immediately from `Karim/research/locate.py`, alongside the import.

| Person | Owns | Handoff and independent test |
|---|---|---|
| **A · Data and Radar** | Import, normalization, evidence, forecast, conflicts, SQLite transaction boundary and case reads. Core: document tracing and the claim/conflict store. | Wires the synthetic API smoke test and publishes the review-command interface. Checks the real forecast using the authorized snapshot outside the repo. |
| **B · Chaser and review** | Draft and reply workflows, OpenAI, Gmail read-only adapter, paste fallback, review mutations, and Acme interview. Core: claims extraction that returns a value plus its exact quote, and the extraction of Clara's rules. | Develops against synthetic case fixtures. Tests with stubbed AI and mail input, then does a live smoke test. Calls A's transaction-aware function and gives C the verified interview insight or its pending status. |
| **C · Frontend and demo** | Core: the approval card and `EvidenceViewer`. Then queue, timeline, the Felix/Raj/Clara views, evidence panel, approval UI, API fixtures and pitch recording. | Builds against fixture responses at H+2 and switches to the same API paths during integration. Owns the recording rehearsal. |

**File ownership for the initial build.** Create the files below. Each owner maintains their files after the H+2 skeleton merge. C wires Vite and React. A wires both routers once in `backend/main.py`. B supplies the Chaser router and schema at that handoff. No runtime code exists in the planning workspace yet.

| Owner | Create in the implementation repo |
|---|---|
| A | `.gitignore`, `.env.example`, `requirements.txt`, `README.md`, `backend/main.py`, `backend/db.py`, `backend/schema.sql`, `backend/import_acme.py`, `backend/radar.py`, `tests/test_radar.py` |
| B | `backend/chaser.py`, `backend/mail.py`, `tests/test_chaser.py` |
| C | `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/styles.css`, `contracts/case-carton.json`, `contracts/case-carton-reload.json`, `contracts/case-conflict.json`, `contracts/replay-reply.json` |

**Local setup.** In the implementation repo, run `python -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -r requirements.txt`, and `npm --prefix frontend ci`. Use ignored paths under `.local/` for the SQLite files. Run `python -m pytest -q` and `npm --prefix frontend run build` after each merge.

**H+2 synthetic smoke test.** Run `APP_MODE=fixture APP_DB_PATH=.local/fixture.sqlite python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`. `GET /api/cases` and `GET /api/cases/{id}` serve the checked-in synthetic case fixtures. Check that the React queue opens the case and shows the conditional risk and evidence. This mode uses zero credentials and needs no `ACME_DATA_DIR`.

**H+7 authorized-snapshot test.** Point `ACME_DATA_DIR` at the portal download or authorized local copy, start the same command with `APP_MODE=live APP_DB_PATH=.local/live.sqlite`, and send `POST /api/data/refresh` with `{"source":"local"}`. Confirm the carton forecast and stored draft, approval, and send history. Keep real inputs and captures out of tracked files.

**Replay seed.** Start with `APP_MODE=replay APP_DB_PATH=.local/replay.sqlite` and the same authorized `ACME_DATA_DIR`. Import with `POST /api/data/refresh` using `{"source":"local"}`, then call `POST /api/cases/{id}/replay-reply` for the carton case to load `contracts/replay-reply.json`. The backend binds the synthetic reply to the selected carton allocation and assigns `replay_fixture` provenance. Record the mode and normalized workbook path, plant and inclusive planning dates when creating a database. On reopen, verify those settings before any schema change, seed or other write. Use a new database for a different configuration. The first successful replay import pins the source digest. An identical reimport returns the existing snapshot, and a changed digest returns `409` with the original replay intact. An identical fixture seed returns the existing proposal for the same case, allocation and fixture digest. Replay allows only the fixture reply route. Portal refresh, Gmail reads, actual reply intake and send logging are available only in the live mode.

## 3. Backend and Shortage Radar

### Import Acme data

1. In portal Settings, a teammate obtains the team token and checks the signed-in OpenAPI spec for the exact authentication header and listing schema. `GET /api/v1/openapi.json` is the documented spec route. Verify one authenticated file listing and one download.
2. Bootstrap from the local `acme-data` directory or `GET /api/v1/archive.zip`. For the optional portal adapter, capture one `GET /api/v1/files` listing per attempt and verify every required staged file, including cached files, against that listing's checksum. Download changed files with `GET /api/v1/files/{path}`. An archive used for portal activation must also match the listing. Reject a mixed or mismatched set before activation and allow one retry with a fresh listing. If the team has no verified portal read by H+2, make local reload the demo path and show portal refresh as unavailable. On later failure, keep the last successful snapshot, display the reason, and offer local reload.
3. Use the manifest below relative to `ACME_DATA_DIR`. Make the planning workbook path (`ACME_PLAN_FILE`), plant (`ACME_PLANT_ID`), and inclusive workweek dates (`ACME_PLAN_START`, `ACME_PLAN_END`) run inputs. Default to the W51 path below, `PLT-HAM`, and 14–18 December 2026. Read CSV IDs as strings. Match workbook headers by name and ignore presentation rows above the headers. Use the `Parts` and `Inbound` tabs for evidence and cross-checks. The same importer and forecast process new orders and updates in the supported format.
4. Stage one complete set of required inputs per refresh. Verify required paths, columns and sheets, then activate under the same SQLite write protocol as planner review (`BEGIN IMMEDIATE`). Re-read the active snapshot, relevant case revisions and accepted decisions inside that transaction. Overlay accepted decisions when the referenced normalized source claim is unchanged, even if a different row in the same file changed. Open a dispute for genuinely changed contradictory evidence and apply the existing eligibility rules. Keep the previous snapshot on failure. Persist the refresh outcome with the last successful import time. Keep source path, row or sheet/row, file hash, source timestamp when available, and import timestamp. A byte-identical import under the pinned database settings reuses the active snapshot. Recompute case revisions only when relevant evidence or effective inputs change.

| Source under `ACME_DATA_DIR` | Required fields for the demo |
|---|---|
| `acme/erp/purchase_orders_2025H2-2026.csv` | `po_number`, `po_line`, `supplier_id`, `material_id`, `plant`, `quantity`, `requested_date`, `promised_date`, `status` |
| `acme/erp/goods_receipts.csv` | `gr_number`, `gr_date`, `po_number`, `po_line`, `material_id`, `plant`, `qty_received` |
| `acme/erp/stock_snapshot.csv` | `snapshot_date`, `site`, `material_id`, `batch`, `quantity` |
| `acme/erp/open_shipments.csv` | `shipment_id`, `reference`, `supplier_id`, `po_numbers`, `material_ids`, `mode`, `destination`, `dest_site`, `eta`, `status`, `updated_at` |
| `acme/master/products.csv` and `acme/master/bom.csv` | Product `product_id`, `assembly_line`, `plants`. BOM `parent_id`, `child_id`, `qty_per`, `valid_from`, `valid_to`. |
| `ACME_PLAN_FILE`, default `acme/context/weekly_plan_2026-W51.xlsx` | `Plan` → `Product`, `Pumps per day`. `Parts` → `Part`, `Use per day` in component units, `ERP stock`, `Due by Friday`. `Inbound` → `Supplier`, `Part`, `Quantity`, `Reference`, `ETA`, `Status`. |
| `acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx` | `Tracker` → `Shipment`, `Container/AWB`, `POs`, `ETA`, `Status`. Leave observation time unknown when absent. |
| `suppliers/*/profile.csv` and `suppliers/*/components.csv` | Profile `supplier_id`, `name`, `contact_name`, `contact_email`. Component `component_id`, `note` for supplier-fitted exceptions. |

### Normalize before forecasting

1. **Demand and units.** For each production day, join `Plan.Product` to BOM rows where `valid_from ≤ production_date ≤ valid_to`. Multiply `Pumps per day × qty_per`, sum across products by `(plant, material)`, and keep line IDs for impact display. Cross-check against `Parts.Use per day` and `ERP stock` without adding those totals again. Exclude supplier-fitted BOM entries only where the source identifies the parent assembly, as with `CMP-MAG-005`. Flag unresolved component scope for review.
2. **Source clock and stock cut.** For the configured plant, select the latest available stock snapshot in the input set. Persist its cutoff and a source-derived forecast `asOf` on each revision. Use the latest comparable business timestamp from the selected stock, receipt, and shipment observations for that plant. Use local end-of-day for date-only stock and receipt observations. Keep the import time as separate metadata and base eligibility on source time. Sum unique `(site, material_id, batch)` rows for the selected stock date. On a Wednesday stock refresh, keep the already elapsed days labeled as prior projections and recompute from the first scheduled 06:00 cutoff at or after the new stock cutoff. A stock cutoff after the last production cutoff yields no remaining forecast days.
3. **Receipt reconciliation.** Deduplicate by receipt, PO line and material. Valid receipts reduce the open PO balance even when already included in opening stock. A supported inclusion match requires exact equality of normalized `batch` and `gr_number` plus the same plant and material. Treat receipts dated before the stock cut as reflected in stock. With a date-only stock cut, flag a same-day receipt without an inclusion match and give no additional stock credit. Count an eligible post-cut receipt once, then remove that event when the refreshed stock cut includes it. Label stock as book stock and show release as unknown when qualification evidence is absent. Show that assumption for the carton quantities. Apply holds or releases only where evidence explicitly identifies the affected quantity.
4. **Order allocation.** Only source `status=open` rows with a positive unreceived balance can contribute future supply. Split `po_numbers` and `material_ids` on `|`, trim tokens, and remove blanks and duplicates. Join shipment `reference` to the workbook inbound reference. Require the candidate line's PO and material in the resulting shipment references and match the line's supplier, material and plant to the shipment and inbound row. If several lines still qualify or the dock milestone is unknown, retain the evidence without crediting supply. Only a dock allocation with source status `booked` or `in_transit`, or a later reviewed eligible commitment, can enter expected supply. Cap aggregate future allocations per PO line after valid receipts at import and approval. Preserve supported allocations within the budget. Withhold competing quantities when a unique allocation cannot be established. PO `4500318981/1`, shipment `SHP-2026-04287`, and `PO 7K21M` yield one 20,000-unit allocation. The later 70,000-carton PO belongs to a separate line outside W51 demand.
5. **Dates and conflicts.** Store `requested`, `promised`, `port_eta`, `dock_eta` and `received` as distinct milestones. A shipment whose destination equals the plant ID has a plant ETA. A sea shipment whose destination is the port code has a port ETA, even when `dest_site` names the plant. Compare values for the same shipment or PO allocation and the same milestone. Chronologically consistent status progression is history. Incompatible claims with missing timestamps stay open. A timed booking becomes overdue when the forecast `asOf` passes the ETA. A date-only booking becomes overdue when the source date advances past its ETA date. Withhold an overdue, unreceived quantity from working supply until there is newer plant-dock evidence or an eligible receipt. Show the earlier booking and why it was excluded. Flag late to promise only for comparable milestones, or for an open order past its promise with no matching receipt.
6. **Daily forecast.** Use Europe/Berlin weekdays in the configured workweek, with 06:00 as the daily planning cutoff. A usable arrival at or before 06:00 counts that day. A later or date-only dock arrival counts at the next production cutoff. Roll eligible post-stock-cut arrivals before the first active cutoff into it once. Each day's `opening` includes `inbound`. Start from the chosen stock or previous day's closing, then add eligible arrivals once. `inbound` explains that included contribution. Compute `closing = max(opening - demand, 0)` and `unmet = max(demand - opening, 0)`. Keep unmet demand on its original production day. The first day with unmet units is the shortage date, and `deficitUnits` is the sum of unmet quantities over the active horizon.
7. **Missing values and case discovery.** A missing current stock row, absent or invalid required stock quantity, or absent or invalid required demand/BOM input makes the affected material's forecast `unavailable`. Keep the case and evidence with a reason and `null` shortage metrics. A recorded zero is valid. A blank BOM validity date is unknown. A plant/material shipment status conflict also reaches the queue independently of supply credit and shortage risk. Attach it using the configured plant and explicitly attributable normalized material IDs, including an attributable shipment whose PO association is insufficient. Leave unattributable conflicts in import diagnostics.
8. **Working projection and comparison.** Start with a booked projection for eligible dock bookings and a delay scenario withholding unresolved supply through the configured horizon. Use the delay scenario to identify conditional cases. Acceptance of a supplier proposal replaces the addressed allocation with one or two reviewed `(dock_date, dock_time?, quantity)` rows. A 6,000 Friday + 14,000 Monday split replaces the original 20,000 booking. Show residual open balance as unconfirmed and outside accepted supply unless separately supported. Preserve the previous projection in history. If a new source contradicts a reviewed claim, keep the earlier decision visible as disputed and show the effect of excluding its quantity. Apply the overdue and shared PO-line budget rules before crediting disputed quantities. In the MVP, a source quantity conflict remains visible and withheld until a corrected source refresh. Planner conflict selection applies to status only.

### Minimal persisted records

| Record | Needed fields |
|---|---|
| Source evidence | `id`, source type, source path or message reference, row/sheet or quote, timestamp where known, captured time, immutable version/hash |
| Inbound claim | `id`, PO line, shipment ID, material, milestone, date/time, quantity, evidence IDs, verification status |
| Case and projection revision | Stable case ID, material, plant, planning period, source as-of time, stock cutoff, covered source versions, daily points, first shortage date, deficit, assumptions and impacted products |
| Draft, recorded send and reply | Case ID, supplier, recipient/sender, exact text, actor, draft revision, immutable send ID and chase reference, event timestamps, reply fingerprint or message ID, provenance, parsed candidate |
| Preview, review and event | Immutable preview and target IDs, case revision, normalized approval inputs, actor, decision, reason, before/after projection revisions, evidence IDs, timestamp |

**Keys and constraints.** Publish these with the H+2 API contract. Persist `caseId` as `site:material:week`, `poLineId` as `po_number/po_line`, and `allocationId` as `poLineId@shipmentId`. Trim outer whitespace from IDs. Use decimal digits without leading zeros for numeric PO line IDs. Keep all identifiers as strings. Use integer quantities and revisions, ISO dates and timestamps, JSON arrays for lists, and explicit `null` for unknown values. Require case scope on drafts, sends, replies, evidence, previews, decisions and conflicts. The original source row identifies an observation and its file hash identifies its version. Enforce unique `(caseId, fingerprint)` on replies and unique Gmail message IDs when present. An approved draft has at most one recorded send. A decision is unique on `(caseId, targetType, targetId)`. A projection revision is unique on `(caseId, revision)`. The schema should enforce those keys and the matching foreign keys before the first shared integration.

| Accepted operation | Case revision | Projection revision | Draft revision |
|---|---|---|---|
| Import changes a case's effective forecast or its evidence basis | Increment | Increment | Keep |
| Import changes review state only, new reply is persisted, rejection, or status-only conflict selection | Increment | Keep | Keep |
| Allocation acceptance, including confirmation with the same arithmetic | Increment | Increment | Keep |
| Create or edit a draft | Keep | Keep | Create at `1` or increment on edit |
| Approve draft, mark sent, preview, or retry a saved operation | Keep | Keep | Keep |

**Atomic review.** B opens the shared `BEGIN IMMEDIATE` transaction using A's database helper and calls `apply_review_decision(conn, command)` in `backend/radar.py`. Use the typed proposal-acceptance, proposal-rejection, or status-conflict command in the API contract below. Return the committed or previously saved event and current case projection. Verify that the target, selected claim, send, and evidence belong to the case and addressed allocation. Status conflict commands can select only a status claim, with no allocation or preview fields that could affect supply. A quantity conflict requires a corrected source refresh. Use the same allocation and remaining-budget validation for proposal preview and approval.

For allocation acceptance, store an immutable preview and return a `previewId` binding the case, proposal and target allocation, expected case revision, selected send when present, normalized dates and quantities, selected evidence, and any verified manual correction. Acceptance supplies that preview reference, the case revision and the displayed allocation rows for comparison, then commits the server-stored inputs. Check for an identical saved decision first, scoped to the case and immutable target, and return the saved decision and current case without a second event even if the case revision advanced. A different decision for the same target, a stale revision, or a mismatched preview returns `409`. Give an unreviewed target a new preview against the current revision. A reopened conflict gets a new version ID and retains earlier decisions.

Commit the decision, effective allocation, projection revision, and audit event together for allocation acceptance. Rejection or status-only conflict selection updates review state, advances the case revision, and records the decision and event without adding a projection revision. An on-time acceptance with identical arithmetic still records the newly confirmed basis as a projection revision. Reload reads pending state and earlier revisions from SQLite.

## 4. Agent and human workflow

**Shortage Radar** runs on import or an accepted update. Its calculations are deterministic. It hands the Chaser a bounded packet containing the shortage date, deficit, relevant PO line and shipment, current claims, evidence IDs, and supplier ID.

**Supplier Chaser draft** uses a server-side OpenAI Responses request to produce a structured subject, body and requested facts. Resolve the recipient from the supplier on the selected allocation's PO line and validate the case and allocation. Assign an immutable chase reference at creation. The server prefixes it to the approved and copied subject and retains it through edits. If generation fails or only local processing is permitted, create an editable template and label it. Approve and copy the exact stored revision. If clipboard access fails, show the approved subject and body for manual copy. **Mark sent** stores one immutable `sendId` per approved draft, with the case, allocation, PO line, supplier, chase reference, exact approved subject and body, actor and send time. An optional Gmail link serves as evidence. Store a Gmail thread ID only when independently available. If a teammate changed the text in Gmail, reapprove that revision with the chase prefix before recording it. A recorded send makes that draft terminal. An identical retry returns the saved send. A mismatched retry or edit after send returns `409`. Each later send takes a new draft and reference.

**Gmail reply import.** Person B enables Gmail API in a Google Cloud project, creates a desktop OAuth client for the local demo, and has the account owner authorize `gmail.readonly`. For an external app in testing add the team mailbox as a test user. This scope grants read access to the authorized mailbox, so a dedicated hackathon Gmail mailbox is preferable. Keep tokens local. At H+4, proceed with paste import if a filtered list and retrieval of one test message still do not work. [Gmail Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python) · [Google OAuth test-user setup](https://developers.google.com/workspace/guides/configure-oauth-consent)

Start with **Check Gmail replies** for a selected `sendId` belonging to the case. Starting at that send time, match the supplier and transmitted chase reference. A stored, independently verified Gmail thread ID can also identify the send. Check that the reply concerns the target allocation. An earlier send or sibling shipment requires review and carries no automatic supply update. Put ambiguous replies in manual review. Return at most 20 matches through `users.messages.list` and `users.messages.get`. Store message ID, thread ID, sender and receive time as `gmail_metadata`. Paste import records the actual sender and receive time as `user_attested` and links the selected send. Keep missing or mismatched association pending, and preserve the original sender. Deduplicate before extraction by Gmail message ID and by the case-scoped fingerprint of normalized sender, minute-level reply time and new body text. Preserve an existing association and request review if the same reply is submitted under a different send. Keep the original matched message locally. Strip quoted history and cap the permitted excerpt at 4,000 characters. Send attachment-only replies to manual review. [Gmail list and retrieve messages](https://developers.google.com/workspace/gmail/api/guides/list-messages)

**Supplier reply extraction** returns `poLineId`, `shipmentId`, `milestone`, `commitment`, `allocations` and `quote` via a second Responses request with strict Structured Outputs. Use `dock_eta`, `port_eta`, `dispatch` or `unknown` for milestone, and `confirmed`, `estimated` or `unknown` for commitment. An extracted allocation has `date`, `time` and `quantity`, with `null` for missing values. A ready proposal requires an identified allocation and send, sender with recorded provenance, source quote, dock date, positive quantity and explicit commitment. The isolated replay uses server-assigned fixture provenance in place of a recorded send. Missing facts, estimates, additional splits, and model errors enter `needs_review`. [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)

**Manual reply correction.** A planner can complete a pending proposal in the preview form without an OpenAI request. Select the original recorded send and target allocation, attest the sender and reason for the association, select preserved reply evidence, and quote the confirmation for the dock date and quantity. Attest that the quote supports the entered dock allocation and commitment. The server checks the exact quote against the preserved reply or verified evidence and validates the association, date, quantity and PO balance. A sibling allocation, ambiguous sender or unsupported commitment stays pending. Keep the original sender and raw reply alongside the attestation and reasoning. Bind the validated correction to the same immutable preview used by normal approval. After approval and reload, show the attestation, selected quote, and effective allocation.

**Reply review.** Show the extracted candidate and a before/after preview as soon as the facts support one. A planner can accept, edit, or reject it. Editing any approval-bound inputs requires a new preview. Only a reviewed acceptance changes the working forecast. An accepted edit keeps the original response and the planner's reason. Treat reply content as evidence. The application owns the approval, projection, and audit records.

**Every action is an approval card.** All five people at Acme confirmed the plan's approval rule: a tool reads, compares, flags and prepares, and a person approves. That covers supplier mail (Felix: "at first"), spend (Maren), SAP changes (Nils reviews every one), bookings (Raj: "I want the final button") and releases (Clara). Each card therefore shows the same four things: the claim, the highlighted evidence, the proposed action, and **approve / edit / reject**. The chase draft, the reply review, a conflict decision and a rule finding all use this one card. Felix's trust ramp is "approve each mail now, approve rules later".

Use the team's API key only on the backend, with `OPENAI_API_KEY` and `OPENAI_MODEL` in local environment configuration. Test the configured model with a small synthetic schema at kickoff. B confirms with the organizers which real fields or redacted excerpts can be sent to OpenAI and records the permitted set for the team. Until confirmed, use the case-derived template and manual review for real records. Allow only the minimum permitted fields. Source files, credentials, and mailbox captures stay local. Use `store: false` for stateless requests and expose zero action tools. Set a 10-second timeout per request and at most one retry for a transient failure. Use the template or manual review after that. Process drafts and replies on demand. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data)

## 5. Integration contract and frontend

At H+2, commit synthetic carton, carton reload, conflict and replay-reply fixtures in `contracts/`. Keep real assertion inputs, evidence and excerpts in authorized local storage. Use the baseline carton and conflict fixtures in the credential-free API and the reload fixture for the post-review UI check. Use the keys, types and revision transitions from the persistence contract. Include every listed field. Use empty arrays for known empty lists and `null` for nullable unknowns. Derive the ISO week from the configured start date. The isolated replay uses the corresponding real case ID in its own database. Create draft, send, proposal, preview and event IDs once and persist them. Derive evidence IDs from the source locator and its content version. API errors use `{code,message}`. Return `409` for stale decisions or preview mismatches and `422` for malformed requests. An ambiguous but valid reply import returns a saved `needs_review` proposal.

| Interface | Owner | Expected output or behavior |
|---|---|---|
| `GET /api/cases` | A | `{snapshotId,asOf,mode:fixture\|live\|replay,cases: CaseSummary[]}` |
| `GET /api/cases/{id}` | A | `CaseDetail`, including evidence and audit history inline so a reload restores pending state. |
| `POST /api/data/refresh` | A | `{source:local\|portal}` → `{snapshotId,changedCaseIds,lastRefresh: RefreshState}`. Persist and return the outcome. On failure retain the previous snapshot. Only one import runs at a time. |
| `POST /api/cases/{id}/drafts` | B | `{allocationId}` → `Draft`. The allocation selects the PO line and its supplier. On generation failure return a case-derived draft. |
| `PATCH /api/drafts/{id}` | B | `{expectedRevision,subject,body}` → `Draft` with incremented revision, retained chase prefix, and state `draft`. A sent draft returns `409`. |
| `POST /api/drafts/{id}/approve` | B | `{expectedRevision,actor}` → approved `Draft`. Copy is a frontend action with a separate success/failure indicator. |
| `POST /api/drafts/{id}/mark-sent` | B | `{expectedRevision,actor,sentAt,messageLink}` → `{draft: Draft,send: RecordedSend}`. Requires matching approval and live mode. `messageLink` can be `null`. Retrying the same send entry returns its immutable record. |
| `POST /api/cases/{id}/replies/sync` | B | `{sendId}` → `{proposals: Proposal[]}` from matching Gmail replies. Requires a recorded send belonging to the case and live mode. |
| `POST /api/cases/{id}/replies` | B | `{sendId,sender,receivedAt,body,messageId}` → `Proposal`. Live mode only. A `null` `sendId` permits evidence intake as pending review. The operator attests the actual sender and reply time. `messageId` can be `null`. The server assigns paste provenance. |
| `POST /api/cases/{id}/replay-reply` | B | `{}` → synthetic `Proposal` from the checked-in fixture. The replay engine owns its provenance and can load it only in replay mode. |
| `POST /api/cases/{id}/reviews/preview` | B calls A | `{expectedRevision,proposalId,allocations,evidenceIds,manualCorrection}` → `{previewId,forecast}`. `manualCorrection` is `null` or the typed correction below. Uses the same current evidence, quantity and date checks as acceptance. |
| `POST /api/cases/{id}/reviews` | B calls A | `ReviewCommand` → `{event: AuditEvent,case: CaseDetail}`. The case comes from the route. An allocation approval must reference a matching preview. |

**Review commands.** All variants require `{expectedRevision,actor,reason}` and a case ID from the route. Use these exact request variants.

| Variant | Additional required fields |
|---|---|
| Proposal acceptance | `targetType=proposal`, `decision=accept`, `targetId` as proposal ID, `previewId`, and `allocations` exactly as previewed. Use this same variant for reviewed edits. |
| Proposal rejection | `targetType=proposal`, `decision=reject`, and `targetId` as proposal ID. |
| Status conflict selection | `targetType=conflict`, `decision=select_status`, `targetId` as conflict version ID, and `selectedClaimId` within that conflict. |

An allocation in preview or approval has `{date,time,quantity}`, with `time` nullable and a positive integer `quantity`. `ManualCorrection` requires `{allocationId,sendId,sender,senderAttested,sourceEvidenceId,sourceQuote,milestone,commitment,associationReason}`. `senderAttested` must be `true`, `milestone` must be `dock_eta`, and `commitment` must be `confirmed` with matching evidence. Preview normalizes and stores those verified facts and the request's allocation rows together. Persisted replies retain raw evidence and provenance even when corrected. The internal review command extends the API variant with the route's `caseId`.

**Case fixtures.** `CaseSummary` has `{id,materialId,plant,revision,risk,riskScenario,unavailableReason,firstShortDay,deficitUnits,affectedLines,nextDockEta,reviewState}`. For `conditional`, the comparison owns the shortage date, horizon deficit and scenario label. For `shortage` and `clear`, use the working projection. `firstShortDay` is `null` when no active day has unmet units. For `unavailable`, set `riskScenario`, `firstShortDay` and `deficitUnits` to `null` and give the `unavailableReason`. Otherwise `unavailableReason` is `null`. `nextDockEta` is nullable. Sort shortage, conditional, unavailable, then clear, with date and ID as tie-breakers. Display attributable open status conflicts even for clear and unavailable cases. `CaseDetail` extends the summary with `{asOf,stockCutoff,working,priorWorking,comparison,milestones,allocations,conflicts,evidence,events,drafts,recordedSends,proposals,lastRefresh}`. Working, prior and comparison forecasts can be `null` when unavailable. `lastRefresh` is `null` before any attempt. The conditional fixture shows a comparison shortage with a healthy working balance. The reload fixture shows the prior forecast, recorded send and pending proposal.

**Forecast evidence.** Each forecast carries `{revision,label,asOf,firstShortDay,deficitUnits,stockBasis,stockEvidenceIds,days}`. Each day carries `{date,opening,inbound,demand,closing,unmet,phase,demandEvidenceIds,countedAllocationIds,receiptEvidenceIds}`, where `phase` is `prior_projection` or `active`. `stockBasis` identifies the recorded stock assumption. `demandEvidenceIds` resolve to plan and BOM evidence. `receiptEvidenceIds` resolve to credited post-cut receipts. An allocation summary has `{id,poLineId,shipmentId,dockEta,quantity,unconfirmedUnits,status,reason,evidenceIds}`, with status `credited`, `unconfirmed`, `excluded`, or `disputed`. `countedAllocationIds` link to the allocations actually credited to that day. Case reads and refresh responses expose `RefreshState {source,result,attemptedAt,lastSuccessfulAt,errorCode}`. The last successful time and error code can be `null`.

**Evidence fixtures.** Milestones carry `{id,poLineId,shipmentId,type,status,date,time,quantity,evidenceIds}`. Conflict `claimIds` resolve to those milestone records. Each conflict has `{id,claimIds,kind,status,selectedClaimId,reason,evidenceIds}`. `selectedClaimId` is `null` until a status decision selects a claim. Evidence carries `{id,locator,excerpt,observedAt,origin}`. `AuditEvent` carries `{id,type,actor,at,reason,targetId,beforeProjectionRevision,afterProjectionRevision,evidenceIds}`. A status-only event keeps the same projection revision on both sides.

**Chase fixtures.** A `Draft` has `{id,caseId,allocationId,poLineId,recipient,subject,body,chaseReference,revision,state,origin,evidenceIds}` with state `draft`, `approved`, or `sent_reported`. A `RecordedSend` has `{id,caseId,allocationId,poLineId,draftId,draftRevision,recipient,subject,body,chaseReference,sentAt,actor,messageLink,threadId}`. `messageLink` and `threadId` are nullable. A `Proposal` has `{id,baseRevision,sendId,allocationId,poLineId,shipmentId,milestone,commitment,source,sender,receivedAt,state,allocations,quote,evidenceIds,previewId,preview,manualCorrection,reason}`. Set `source` to `gmail_metadata`, `user_attested`, or `replay_fixture`. Preserve the original origin and expose stored user attestation separately when a correction was previewed and accepted. Proposal states are `ready`, `needs_review`, `accepted`, and `rejected`. `sendId`, `allocationId`, `poLineId`, `shipmentId`, `quote`, `previewId` and `preview` may be `null` on a pending reply. A replay proposal can have a `null` `sendId`. Set `manualCorrection` to `null` when absent. A missing preview has `null` for both preview fields. Use these records in `frontend/src/api.ts`.

**Queue.** Show part, affected line, deficit, next plant arrival and unresolved review. For a conditional case, show the comparison's short day and deficit with the scenario explicitly labeled. Show the forecast as-of date and refresh state.

**Case timeline.** Show daily stock and the first unmet day for the booked and delayed scenarios. Use labeled markers for port, dock, receipt and uncertain arrival. Show dates beyond the horizon next to the chart. From a day or marker, open the relevant stock, plan/BOM, or inbound evidence with its source row or message quote. Show missing inputs, excluded and disputed quantities, the last reviewed claim and the persisted refresh outcome after reload.

**Chase and review panel.** Show draft, **Approve & copy**, **Mark sent**, and a recorded-send selector for **Check Gmail replies** and **Paste supplier reply**. Show reply provenance, before/after preview, and a reason when review is pending. An edit gets a fresh preview before approval. Provide accept, edit and reject actions with an audit history immediately below. Label replay clearly and show fixture replies separately from actual supplier evidence.

## 6. Milestones and acceptance gates

| Hours | A · Radar | B · Chaser | C · Frontend | Pass condition |
|---|---|---|---|---|
| **H+0–2** | Check one authenticated portal listing and download or choose local reload. Commit the skeleton and enable synthetic API reads. | Register Gmail, start read-only OAuth, identify an organizer-permitted agent step on minimal real data, and smoke-test with synthetic data. Ask an Acme planner how they decide when cartons are available for the first shift. | Commit synthetic case and reply fixtures. Run the Vite shell. | A clean checkout passes the credential-free fixture smoke test. Record the permitted real-data step or its pending status and track the interview. |
| **H+2–7** | Import the authorized snapshot locally and compute both carton forecasts. | At H+4 prove filtered Gmail read or finish the paste path. Deliver persistent draft, approval, and send-record routes. Target H+7 for the first manually sent and logged carton chase. Use the API if React is still on fixtures. | Render cases, timeline, evidence drawer and review panel from fixtures. | The authorized snapshot produces **14,400 closing stock vs 5,600 unmet on Friday**. Reload retrieves the approved draft and send record. The queue opens a complete fixture case. |
| **H+7–12** | Connect review to projection recalculation and expose prior revisions. | Wire review routes, paste import, and direct Gmail import if authorized. | Switch the UI to the backend. | The real-data carton case runs end to end with an actual imported reply or a labeled reply fixture in the isolated replay database. Preview, approve, reload, and confirm exactly one new forecast revision and visible evidence. |
| **H+12–17** | Run the baseline tests and the checks for adopted adapters. | Import a real reply when available. Follow up once on the Acme interview if pending. At H+15, choose live evidence or labeled replay for the approval walkthrough and verify the separate evidence of the permitted agent step on real data. | Rehearse the timeline and error states. Capture the authorized real-data agent step separately from any replay. | The baseline and applicable adapter checks pass. The organizer criterion stays pending if the authorized real-data agent step is unavailable. |
| **H+17–20** | Freeze forecast behavior and verify data survives restart. | Verify send and review history and give C the Acme interview insight or pending status. | Polish the two screens, settle the product name and brand, and rehearse the pitch with the verified lesson or transparent pending status. | A second teammate follows `README.md` and reproduces the chosen case. Feature freeze by H+20. |
| **H+20–24** | Confirm final snapshot and expected numbers. | Check the recording labels the reply source and documents the real-data agent step or its open criterion. | Record and submit the pitch with a retake buffer. | Video shows the initial risk, authorized real-data agent evidence when available, human approval, updated forecast and why a buyer would pay. |

### Baseline acceptance tests

1. **Carton arithmetic and cutoff.** Assert Monday's row with the Saturday booking. `opening=51000`, `inbound=20000`, `demand=7320`, `closing=43680`, `unmet=0`. Friday closes at 14,400. With arrival on 21 December, Monday starts with 31,000 and Friday opens with 1,720 and has 5,600 unmet by close. Test 5,600 and 5,599 before Friday 06:00, with zero and one unmet unit respectively. A date-only Friday delivery gets no Friday credit. An approved on-time reply adds commitment evidence while preserving 14,400. Two active days each missing 7,320 produce `deficitUnits=14640`. Import the same snapshot at two wall-clock times and expect the same forecast. A Wednesday snapshot before 06:00 starts Wednesday and a date-only Wednesday snapshot starts Thursday. Advance the source date past an unreceived booking and expect exclusion with a visible reason.
2. **Allocation and receipts.** The PO, shipment and workbook yield one 20,000-unit allocation. A reviewed 6,000 Friday-before-shift + 14,000 Monday split replaces it, so Friday closes at 400. A 6,000-only reply leaves 14,000 unconfirmed. Verify an actual 6,000 receipt first outside and then included in the stock cut. Count it exactly once under the supported matching rule and cap remaining supply at 14,000. An unmatched same-day receipt stays flagged. Two competing 12,000 allocations cannot credit 24,000 against 20,000 open. The quantity conflict stays withheld until the corrected refresh. A stale shipment naming closed PO A cannot transfer its quantity to open PO B. A missing required stock row yields `unavailable` and null shortage metrics.
3. **Milestones, conflicts and traceability.** The housing port ETA plus its PO promise yields no dock ETA or available quantity. Surface both ProRotor claims even when its PO cannot receive credit. Its status decision adds zero units and retains the reviewer, reason, and selected claim. A later dated status progression is history. After reload, open the sources for carton opening stock, daily demand and credited allocation, and inspect the saved ProRotor decision and refresh result.
4. **Human review and concurrency.** With OpenAI disabled, paste an authorized reply or a synthetic equivalent for the test, persist `needs_review`, and reload it through case detail. Submit the manual correction, preview from that response, then approve and reload. The preserved quote, user attestation and effective allocation remain visible. Preview 6,000 and submit 5,600 with that preview ID to get `409` with no write. The first matching acceptance writes one projection revision and event. A retry returns the saved result after the case revision advances. A refresh before acceptance invalidates its preview. Stage the opposite order, then approve a slip before activating the unchanged booking. The slip survives activation. Reject foreign claims and evidence. Rejection and status-only selection write an audit event with the same projection revision.
5. **Draft and paste states.** Editing an unsent draft invalidates its approval and preserves the chase prefix. Copying leaves the send pending. Recording a send freezes the approved text, target allocation and identifiers. An identical retry returns the original send and a later draft edit returns `409`. A pasted sender or sibling-allocation mismatch stays pending. Repeating a pasted reply creates one proposal. Simulate an OpenAI timeout and verify the existing template or manual review fallback after the bounded retry.
6. **Local recovery and replay.** Reimport unchanged content and expect no new case events. A missing required source preserves the previous snapshot. Valid changed input updates its case. Starting with changed workweek settings against the same database is rejected. Replay shows the separate mode, prohibits actual replies, and pins source content. Changed replay inputs are rejected, and an identical fixture seed returns the same proposal. Opening a live database in replay mode fails before a write.

**Checks for adopted adapters.** For portal refresh, simulate a required file changing between listing and download. Verify checksum failure, one fresh listing retry, and preservation of the prior snapshot if verification still fails. For Gmail, send two approved chases without thread links and confirm a late reply to the first is assigned to its transmitted reference. Run duplicate-import checks through the adopted adapter. If either adapter misses its existing gate, rehearse local refresh or paste through the baseline instead.

## 7. Pitch and scope cut

Use the carton case as the story. C opens with the verified lesson from the Acme interview or states that feedback is pending. Show the organizer-permitted agent operation on minimal real case or reply facts as its own evidence. The forecast and approval walkthrough can use the labeled replay when the live reply is delayed. The buyer can see which day goes short, who must act, the supplier evidence, and the planning assumption a person accepted. The initial customer is a plant or procurement team managing suppliers through Excel, ERP exports and email. Pitch a per-plant subscription and measure time to get a usable supplier commitment and the share of at-risk cases with an auditable decision. Submit through the organizer-designated path and show authorized evidence with redaction where required. Keep unrestricted footage and raw evidence in the team's local workspace.

If the team falls behind, run the baseline on local import, paste, evidence-backed proposal review, the ProRotor status decision and replay. Keep the organizer-approved real-data agent evidence as a separate recording criterion. Adapters adopted at their existing gates have their own integration checks. Quantity conflicts stay visible and withheld until corrected source refresh. Additional import formats, automatic background sync, PDF extraction and additional views can wait.

> **Open question for Omar and Karim (merge note, 11 Dec):** the line above defers PDF extraction and additional views. After round one with Acme, Karim's branch made document tracing a core piece and put the Felix, Raj and Clara views in scope for 12 Dec (sections 2, 8 and 10). Decide which holds before H+2.

**Organizer references.** In the team distribution, open `Lio Challenge Keep the Line Running - CSEE 2026.pdf` for the four read endpoints, sender registration, and the video criteria. The live documentation page requires the team's login. [Challenge brief](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/Lio Challenge Keep the Line Running - CSEE 2026.pdf>) · [Portal API authentication](https://start-hack-portal-cxh3crbdaef2f8gt.westeurope-01.azurewebsites.net/app/api-docs#description/authentication)

**Demo data references.** [W51 plan](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/acme-data/acme/context/weekly_plan_2026-W51.xlsx>) · [Carton PO](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/acme-data/acme/erp/purchase_orders_2025H2-2026.csv:558>) · [Carton stock](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/acme-data/acme/erp/stock_snapshot.csv:22>) · [Carton shipment](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/acme-data/acme/erp/open_shipments.csv:22>) · [Logistics tracker](</Users/omarelfatairy/Desktop/My Computer/D/Lio Hackathon/acme-data/acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx>)

Paths relative to any teammate's `ACME_DATA_DIR` are `acme/context/weekly_plan_2026-W51.xlsx`, `acme/erp/purchase_orders_2025H2-2026.csv`, `acme/erp/stock_snapshot.csv`, `acme/erp/open_shipments.csv`, and `acme/logistics/open_shipments_tracker_v37_FINAL_final2.xlsx`.

## 8. Shared core and tailored views (added after round one)

Each person at Acme loses time carrying a fact from where it first appears to where it's needed:
- **Raj:** carrier status → his tracker → a buyer types it into SAP.
- **Felix:** a date from a phone call → a scribbled note → SAP later → Raj later.
- **Clara:** a failed lot is blocked by email only after it is already in free stock, and nothing warns her before a certificate or release expires.
- **Nils:** nobody owns master-data cleanup.

Their own numbers:
- Felix spends 2 h every morning cross-checking, plus ~30 min per changed confirmation.
- Raj spends 1.5 h/day across 3 carrier portals, plus ~20 min per shipment check.
- Maren has a 90-minute Monday shortage meeting over six Excel files ("i pay negotiators to be secretaries").
- Nils gets 5–10 export requests a week.
- Clara has an audit in 95 days (~16 Mar 2027).

**Core, shared by every view.** Claims come from every source: SAP exports, PDFs, scans, the tracker and emails. Each claim has its source highlighted; section 10 explains how. Each is linked to an order, shipment, batch or supplier. Conflicts are first-class records. A person decides each one, and the history is kept. This extends the evidence and claim records in section 3 rather than replacing them. Felix, Clara and Nils each asked, unprompted, to see the source behind an alert.

**Tailored views, in scope for the hackathon (ends 12 Dec 23:59):**

| Person | View | What it shows |
|---|---|---|
| Felix, Senior Buyer | **Conflicts** | Two sources side by side; he picks one. Starts with `SHP-2026-04234`, PO `4500318980` and the 3 later-date OC lines. |
| Raj, Logistics Planner | **Shipment timeline** | Booked → departed → stopover → arrived → unloaded → picked up → dock → received, each with a date and a source. Orange when stale or overdue, red when sources disagree. Built from `open_shipments.csv` plus each stored portal sync, not from the carrier portals. No new portal and no long daily email for him. |
| Clara, Quality & Compliance | **Rule check** | 3 rules that the agent **extracts from the PDFs**, not hardcoded: (1) Dongguan confirms drawing rev C, but rev B is released; (2) Pune's 90-day release has expired, and the Hwaseong (31 Dec 2026) and Dongguan (28 Feb 2027) contracts are ending; (3) the failed Pune lot GR `5000413585` is still unrestricted with no concession. Unmatched findings stay open until a person closes them. |

**Later, not this weekend:**
- Maren's Monday page: parts at risk with options, a recommendation and buttons, which is "exceptions w/ options and a recommendation".
- Nils's order states with history.
- A full audit module.
- Carrier connections.
- Supplier recommendation.

## 9. Business case and honest limits

**Pitch line.** Everyone at Acme loses hours collecting and checking scattered information before they can do their real work. One platform lines up the sources and marks the conflicts, and a person decides. The core is shared and the last step is tailored to each role, so the next manufacturer gets the same core with its own views.

**Go-live checklist from Nils.** Before going live he requires SSO, EU hosting, a DPA, and no training on Acme data. Say this in the pitch. By his account no vendor this year had a DPA.

**Limits to state honestly:**
- There is no audit file in the data; we know about the audit only from Clara's reply.
- Clara's release spreadsheet isn't in the data either.
- The shipment timeline uses stored syncs, not live carrier portals.

**Open for round two** (questions in `Karim/clients/QUESTIONS.md`, asked through the client-liaison session):
- What one hour of line stop costs, and when it last happened (Raj).
- How far ahead they need to know about a shortage.
- "Have you tried a tool for this before?"

## 10. Document tracing: from a claim to the highlighted spot (its own work item)

Each card and view above needs "show me where it says that". Trace a claim to its spot in the source file the same way everywhere, so this piece is built once, on its own, and used by every view. The research and the test results are in `Karim/research/source_highlighting.md`, and the working locator is `Karim/research/locate.py`.

**Input and output.** Input: a claim's value and its **exact quote**, plus the file it came from. Output: `{file, page, bbox_norm, text, method}`, where `bbox_norm` = `[x0, y0, x1, y1]` as fractions of the page with the origin at the top left. Spreadsheet and SAP claims return `file + sheet + row (+ cell)` instead of a box.

**Steps:**
1. **Index text PDFs at import.** 297 OCs, 4 contracts, the Polish notice, the context docs and the inspection report. PyMuPDF stores every word with its box, at about 5 ms per file, and handles KO, ZH, PL and EN.
2. **OCR the scans once at import.** 60 delivery-note scans plus the 2 image-only contracts (Dongguan, Karton Nowak). Apple Vision OCR (`ocrmac`) stores each line as `{file, page, text, bbox_norm}`. That takes about 45 s for everything, and the results are cached by file hash. It read the handwritten "8 000" and the "24,000" under the stamp. The fallback off macOS is Tesseract, whose numbers must always be checked.
3. **Have the extractor return the quote.** The OpenAI extraction (section 4) returns the value and the exact quote it read, never coordinates. The model decides *what* the claim is, for example that the printed 80,000 is crossed out and the handwritten 8,000 counts.
4. **Locate the quote in the index.** Search inside the row of an anchor (item number, material, PO line), because the same value can appear on several rows. Numbers match as whole numbers ("8,000" = "8 000" = "8.000", but never 80,000). If nothing is found, the claim is **unverified**: this is the plan's "verify the quote exists" check.
5. **Render it.** Show the image or a PDF.js page with an absolutely positioned overlay, and table rows for CSV/XLSX. A single `EvidenceViewer` component serves the approval card and all three views.
6. **Run the vision check (optional, once there is a key).** `Karim/research/openai_vision_test.py` runs `gpt-4.1-mini` on 3 scans (about $0.005). Reading every document costs well under $1, cached per file.

**Handoff.** Expose an API of `GET /evidence/{claim_id}` → file URL + page + boxes. Start from a fixture of the three proven examples: the OC price in row 00020, the handwritten 8,000 on the WZ scan, and 24,000 under the stamp. Others can then build the UI before the full index exists.

**Owner:** this is a **core** piece (see the core table in section 2). A builds the index and the locate API; C builds the `EvidenceViewer`.
**Limits:** OCR finds both 80,000 and 8,000 but doesn't know which one is crossed out; the model or a person decides that. Only 5 scans and 2 contracts have been checked by eye. Azure or Google Document AI would be better, but they mean uploading Acme files, so not for the hackathon.

## 11. Parallel work streams (12 Dec)

The live status of every task is in [`TASKS.md`](TASKS.md). People and agents update it as they work (rules in [`CLAUDE.md`](CLAUDE.md)).

**Step 0 comes first: the contract.** Every stream passes claims around, so the shapes are fixed once before anyone builds. That means one `Claim` record (value, exact quote, source file, page + box or row, linked order/shipment/batch/supplier, extracted-by), plus `Conflict` and `Decision`. The fixtures are cases we already know: the 3 located examples, `SHP-2026-04234`, PO `4500318980`, and the 3 later-date OC lines. These live in `contracts/core/`.

**Then four streams run in parallel.** They touch different folders and meet only at the contract.

| # | Stream | Does | Output | Core owner (section 2) |
|---|---|---|---|---|
| 1 | **Extraction + experiments** | OpenAI reads OCs, contracts and scans → claims with an exact quote. The experiments choose the tools, model and configuration, scored against the known answers, and track the cost per document | Claims from documents, plus an accuracy and cost table | B |
| 2 | **Tracing index** | PyMuPDF + Apple OCR over all documents once, then a "locate quote → page + box" API | `GET /evidence/{claim_id}` | A |
| 3 | **Conflicts + timeline engine** | SAP, tracker and shipment exports → claims; conflict detection; Raj's shipment timeline. Deterministic, no AI | Conflicts + timeline API | A |
| 4 | **Dashboard** | Approval card, `EvidenceViewer`, the views for Felix, Raj and Clara, built against the fixtures first | The frontend | C |

**Later:** stream 5, **Clara's rule check**, which reuses streams 1 and 2.

**Already running:**
- **Radar + Chaser**, the carton case from sections 1–7.
- **Client liaison**, Acme round two.

**Working rules:**
- Each stream works in its own git worktree and branch.
- Status updates go straight to `main`: commit `TASKS.md` only, then pull and push.

## 12. Data versioning and "since last sync" (decided by Karim, 12 Dec)

The 12 Dec portal sync changed 24 files. It closed the carton case (PO `4500318981` delivered, GR `5000413592`) and added new supplier notices. Data updates are part of the product, not just plumbing.

**1. Keep every snapshot.** Before each portal pull, copy the versions about to be replaced into `Karim/data/snapshots/<date>/`, together with the old `files.json`. Never delete or overwrite a snapshot. The first is `snapshots/2026-12-11/`. Snapshots stay local, because `Karim/data/` is git-ignored.

**2. Versioning in the system.** This extends section 3's import, where each import is a snapshot with file hashes and forecasts get numbered revisions.
- Store each sync's files by hash, plus a **sync record**: time, portal listing, and files added, changed or removed.
- **Diff two syncs at row level** for CSV/XLSX, keyed by PO line, shipment, goods receipt, stock batch or component. Ignore noise such as GPS position-only updates.
- **New documents go through the extractor** (stream 1), so they arrive as new claims.

**3. Show it: a "Since last sync" feed.** One event per meaningful change, with what it affects and a link to its source. Events that need action become approval cards (sections 4 and 8). Examples from the 11 → 12 Dec diff:

| Event | Affects | Source |
|---|---|---|
| Carton PO 4500318981 delivered: 20,000 received | Carton risk closes | GR 5000413592, scan `20261212_WZ-261211-918.jpg`, OC OA26614214 |
| SHP-2026-04249 ETA 24 → 26 Dec, `delayed` | Its PO line's dock date | `open_shipments.csv` |
| SHP-2026-04234 `arrived_port` → `in_delivery` (truck slot 07:30) | Felix's conflict; Raj's timeline | `open_shipments.csv` vs tracker v37 |
| Impeller CMP-ECP-003 drawing rev B → C (ECN-2026-118, effective 14 Dec) | Clara's rule 1 no longer applies | ECN PDF, `components.csv` |
| ProRotor lead time 63 → 77 days for orders from 1 Jan | Rotor planning parameter | Lead-time notice 2026-12-12 |
| Dongguan +6% from 1 Jan, incl. confirmed POs, reply by 18 Dec | New PO 4500319000 raised at the old price | Price-adjustment notice 2026-12-11, PO CSV |

**4. Demo.** Replay the 11 Dec snapshot, then 12 Dec, and show the system reacting. This also keeps the carton story, which is now resolved on the live data.

**Owner:** this is A's (Omar's) import area. Check ownership with Omar before anyone builds it.
