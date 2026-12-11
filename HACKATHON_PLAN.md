# Shortage Radar and Supplier Chaser

## The 24-hour deliverable

A Hamburg planner opens a case, sees the first production day at risk and the shipment it depends on, reviews a supplier follow-up, and sends it from the team's registered Gmail address. The app reads the supplier's reply, previews its impact, and applies the change after planner approval. The planner can trace each resulting date and quantity back to source evidence and a human decision.

**Demo scope.** One plant, the supplied W51 plan, and one complete carton case. The same importer and forecast work across the available component and supplier records. Also show one pre-existing shipment status conflict. Run locally from a single application and database for the demo. Support subsequent portal refreshes using the same import path.

**Refined after round one with Acme (11 Dec, all five answered).** Nothing above is dropped. Shortage Radar, Supplier Chaser and the carton case stay the main demo story. On top of them we add a **shared core** and **one view tailored to each person**. Sections 5 and 6 cover both. The source material is in `Karim/clients/`: read `INSIGHTS.md` first, and use `HISTORY.md` for the pitch slides.

**Confirmed email workflow.** The app drafts the message. A teammate reviews it and sends it manually in Gmail. Copying an approved draft and manually recording a send are distinct events. For replies, target read-only Gmail import followed by an explicit planner approval. If Gmail authorization is blocked, paste the actual reply into the same review flow.

## 1. The demo case and its acceptance numbers

| Input | Value from the local snapshot |
|---|---|
| Case | `PLT-HAM` / `CMP-ECP-009` shipping cartons / W51, 14–18 December 2026 |
| Opening book stock | 31,000 cartons |
| Daily demand | 7,320 cartons, one per pump across the three products |
| Inbound | PO `4500318981/1`, 20,000 cartons from Karton Nowak, shipment `SHP-2026-04287`, reference `PO 7K21M`, booked for plant arrival on 12 December |
| Closing stock if booked delivery arrives in time | 14,400 on Friday |
| If 20,000 arrive after the week | 1,720 left at Friday opening. Friday 18 December is the first short day, with 5,600 units of unmet demand by close. |

The initial case is conditional on a booked delivery. Ask Karton whether the cartons are allocated, the quantity available, and the date and time they can reach the Hamburg dock. If a live reply confirms an on-time delivery, the demo should show the risk reducing. If it confirms a slip, show the later dock date and earlier stockout relative to the booked projection. For a predictable recording, retain an explicitly labeled replay case with a test reply that moves delivery to 21 December. The W51 workbook, SAP PO, and carrier export describe the same 20,000 units.

A good draft for the test case would use the subject **Dock ETA confirmation for PO 4500318981** and ask: “Hi Agnieszka, can you confirm how many of the 20,000 cartons on PO 4500318981, line 1, are allocated or dispatched on shipment PO 7K21M, and the expected date and time at the Hamburg plant dock? If the full quantity will arrive after the start of Friday's production on 18 December, what partial quantity could reach the plant sooner?” Generate the actual draft from the case as imported.

**Conflict companion, now a second main example.** ProRotor shipment `SHP-2026-04234` appears as `in transit` in the tracker and `arrived_port` in the shipment export. Show both records, their source times where available, and the planner's decision or an open request for verification. Raj confirmed by email that "the carrier is right", so the tracker is stale. This shipment feeds both Felix's conflicts view and Raj's timeline (section 5). A second confirmed conflict is PO `4500318980`: Felix says the order confirmation is the current promise and SAP is stale.

**Data note.** A parse of every OC PDF finds **14 lines** that confirm a later date than SAP (Boise 7, Hwaseong 4, Dongguan 2, Karton Nowak 1), not the 3 that `Karim/DATA_ANALYSIS.md` reports. A separate housing example, shipment `SHP-2026-04246`, shows an 18 December port ETA and a 20 December PO promise. Keep both milestones and leave plant arrival unverified until there is evidence for it.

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

The team chose one FastAPI backend, SQLite, and a React frontend. Use TypeScript for the API shapes, a Vite proxy in development, and serve the frontend build alongside the API for the demo. Keep the forecast and audit trail independent of OpenAI and Gmail availability.

**Core (shared, built first).** Each piece has one owner and a fixture, so the features can start against it before it's finished.

| Core piece | What it is | Owner | Ready when |
|---|---|---|---|
| **Import + evidence records** | Portal import, file hash, path/row/sheet, timestamps (section 3) | A | The case fixture is published |
| **Document tracing** | PDF word index, OCR of scans, locating a quote → page + box (section 7) | A, backend: `backend/core/tracing/` | `GET /evidence/{claim_id}` answers the 3 proven examples |
| **Claims extraction with quote** | OpenAI reads OCs, contracts, scans and replies → value + exact quote; unverified when the quote isn't found | B | Felix's 14 later-date OC lines come out as claims with quotes |
| **Claims, conflicts, decisions, history** | Claims linked to order/shipment/batch/supplier; two disagreeing claims → a conflict; a person's decision and the before/after are kept | A | `SHP-2026-04234` and PO `4500318980` show up as conflicts |
| **Approval card + EvidenceViewer** | One card (claim, highlighted evidence, proposed action, approve/edit/reject) and one viewer (page + overlay, or a table row) | C | The card renders the fixture with a highlight |

**Features (on the core).** Shortage Radar + Supplier Chaser (A, B, C as below), and the views for Felix and Raj (C on A's conflict and timeline APIs) and for Clara (B extracts the rules, C shows them), as in section 5.

A carries the most core work, including **document tracing** (decided by Karim, 11 Dec). Tracing stands alone, so A can start it immediately from `Karim/research/locate.py`, alongside the import.

| Person | Owns | Handoff and independent test |
|---|---|---|
| **A · Data and Radar** | `backend/radar/`. Source import, evidence records, normalization and deduplication, stock forecast, shipment provenance, conflict detection, and the case read API. Core: document tracing and the claim/conflict store. | Publishes a real-data case fixture and an `apply_reviewed_update` interface. Runs deterministic tests from the local data without an API token or OpenAI key. |
| **B · Chaser and review** | `backend/chaser/`. Contact lookup, OpenAI drafting and reply extraction, read-only Gmail adapter and paste fallback, manual-send logging, review audit events. Core: claims extraction that returns a value plus its exact quote, and the extraction of Clara's rules. Owns the initial Gmail API test and portal sender registration with the team. | Develops against A's sample case. Tests with stubbed AI and mail input, then one real OpenAI request and one Gmail read if OAuth succeeds. Applies reviewed changes through A's interface. |
| **C · Frontend and demo** | `frontend/`. Core: the approval card and `EvidenceViewer`. Then queue, timeline, the Felix/Raj/Clara views, forecast comparison, draft and reply interactions, and pitch recording. Owns example API responses in `contracts/`. | Builds against fixtures from H+2. Switches to the same API paths during integration. Owns the final UI rehearsal. |

At H+2, merge one skeleton with route prefixes, seeded fixtures, setup commands, and case/evidence/draft IDs. A and B own their own database tables and route modules. Agree the app entry point and error shape once. Use small merges at the milestone gates so everyone can run the integrated demo during the day.

## 3. Backend and Shortage Radar

### Import Acme data

1. In portal Settings, a teammate obtains the team token and checks the signed-in OpenAPI spec for the exact authentication header and listing schema. `GET /api/v1/openapi.json` is the documented spec route. Verify one authenticated file listing and one download.
2. Bootstrap from the local `acme-data` directory or `GET /api/v1/archive.zip`. For updates, compare file paths and checksums from `GET /api/v1/files` and download changed files with `GET /api/v1/files/{path}`. A manual **Refresh data** button is enough for the demo. Show the last successful import and any failure.
3. Use current POs, receipts, stock, open shipments, products, BOM, W51 `Plan`/`Parts`/`Inbound`, logistics tracker, and supplier profiles. Keep the legacy CSV parser and document extraction as stretch only if live files or the demo require them. Retain the applicable workbook rows and source files as evidence.
4. Import source observations with file hash, path and row, or workbook sheet and row. Retain the timestamp shown by the source and when the team observed it. Apply a valid import in a transaction. Preserve the last successful snapshot on a failed or incomplete refresh. Reimporting unchanged content must leave current case IDs, revisions and audit events unchanged.

### Normalize before forecasting

- Use `(plant_id, material_id)` for stock and demand, `(po_number, po_line)` for order lines, and `shipment_id` plus the container/reference for shipment matching. A shipment that lists multiple POs or materials stays unmatched at line level until its allocation is supported.
- Sum physical batch quantities once. Compute open supply from the order balance after known receipts. Use shipment and workbook rows to attach date and allocation evidence to that supply. A recorded receipt already reflected in opening stock is never added again.
- Classify dates as `requested`, `promised`, `port_eta`, `dock_eta`, or `received`. Flag late to promise when a comparable projected milestone slips past its promise, or the promise has passed with the order still open and no matching receipt. Show open receipts past due as requiring verification when the source is stale. Only a dock arrival with a credible usability date can add future supply to the forecast. A shipment can be late without causing a shortage.
- Use the snapshot date and Europe/Berlin calendar. For the demo, forecast the supplied W51 workdays. Derive demand from the product plan × BOM quantities. Model stock at the start of the first shift and demand across that production day. If only a date is known on the shortage day, keep arrival-before-shift as an explicit scenario or ask for an arrival time. Treat supplier-fitted components, such as the rotor magnets, according to their parent supply.
- For each production day, add eligible inbound at its usable time, subtract planned demand, record unmet demand when stock is insufficient, and carry physical stock forward floored at zero. Store shortage units separately from stock. Derive the first shortage date, impacted products/lines, and the next eligible inbound. Chart available stock and show unmet demand as a marker or separate series.
- Show a **booked projection** and **delay scenario** when supply is still uncertain. A date or status disagreement keeps both source claims. Human-reviewed updates create a new effective projection revision and keep the previous one. A supplier reply can change expected supply, while a confirmed goods receipt and release determine whether units are physically usable.

### Minimal persisted records

| Record | Needed fields |
|---|---|
| Source evidence | `id`, source type, source path or message reference, row/sheet or quote, timestamp where known, captured time, immutable version/hash |
| Inbound claim | `id`, PO line, shipment ID, material, milestone, date/time, quantity, evidence IDs, verification status |
| Case and projection revision | Stable case ID, material, plant, planning period, as-of time, covered source versions, daily points, first shortage date, deficit, assumptions and impacted products |
| Draft and reply | Case ID, supplier, recipient/sender, exact text, actor, draft revision, event timestamps, reply fingerprint or message ID, parsed candidate |
| Review and event | Target ID and revision, actor, decision, reason, before/after, evidence IDs, timestamp |

For traceability, retain source claims separately from what a forecast uses. If a new source contradicts a reviewed claim, reopen the issue for review and retain the prior decision. Each accepted change and its associated forecast revision and audit event are written together. Use revision checks so stale tabs or double clicks cannot silently apply an old change.

## 4. Agent and human workflow

**Shortage Radar** runs on import or an accepted update. Its calculations are deterministic. It hands the Chaser a bounded packet containing the shortage date, deficit, relevant PO line and shipment, current claims, evidence IDs, and supplier ID.

**Supplier Chaser draft** uses one server-side OpenAI Responses request to draft a short email and return a structured subject, body, and list of requested facts. The application resolves the recipient from the supplier profile. The prompt contains only the case facts required for that message. The operator can edit, preview, and copy. Record the exact approved revision. The separate **Mark sent** action records the teammate's report of sending through Gmail and the actual send time or message link if provided. A changed draft needs fresh review.

**Gmail reply import.** Person B enables Gmail API in a Google Cloud project, creates a desktop OAuth client for the local demo, and has the account owner authorize `gmail.readonly`. For an external app in testing add the team mailbox as a test user. This scope grants read access to the authorized mailbox, so a dedicated hackathon Gmail mailbox is preferable. Keep tokens local. At H+4, proceed with paste import if a filtered list and retrieval of one test message still do not work. [Gmail Python quickstart](https://developers.google.com/workspace/gmail/api/quickstart/python) · [Google OAuth test-user setup](https://developers.google.com/workspace/guides/configure-oauth-consent)

Add a short case reference to the proposed email subject. Start with **Check Gmail replies** on the case screen. The backend searches for recent messages from the expected supplier with the case reference via `users.messages.list`, then retrieves only matching messages with `users.messages.get`. Match the stored case reference or known Gmail thread ID alongside the expected sender. Record message ID, thread ID, sender and receive time. Deduplicate by Gmail message ID, and match sender/PO manually if the subject or sender changes. Feed the new reply text to the same parser as the paste path. Keep attachments and unrelated messages out of parsing. An optional short poll can call the same endpoint after the initial end-to-end pass. [Gmail list and retrieve messages](https://developers.google.com/workspace/gmail/api/guides/list-messages)

**Supplier reply extraction** uses a second Responses request to return `po_reference`, `shipment_reference`, `milestone`, `date`, `time`, `quantity`, `commitment_status`, and a supporting quote, with nullable fields where the evidence is missing. Use strict Structured Outputs and check refusals, incomplete outputs, API errors, and business validation. The app verifies the quote exists in the imported text and that the references, sender, and milestone fit the selected case. A vague date or a reply about a different PO stays pending. Provide manual entry with evidence and rationale when extraction fails. [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)

**Reply review.** Show the extracted candidate and a before/after preview immediately. A planner can accept, edit, or reject it. Only a reviewed acceptance changes the working forecast. An accepted edit keeps the original response and the planner's reason. Treat reply content as evidence. The application owns the approval, projection, and audit records.

**Every action is an approval card.** All five people at Acme confirmed the plan's approval rule: a tool reads, compares, flags and prepares, and a person approves. That covers supplier mail (Felix: "at first"), spend (Maren), SAP changes (Nils reviews every one), bookings (Raj: "I want the final button") and releases (Clara). Each card therefore shows the same four things: the claim, the highlighted evidence, the proposed action, and **approve / edit / reject**. The chase draft, the reply review, a conflict decision and a rule finding all use this one card. Felix's trust ramp is "approve each mail now, approve rules later".

## 5. Shared core and tailored views (added after round one)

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

**Core, shared by every view.** Claims come from every source: SAP exports, PDFs, scans, the tracker and emails. Each claim has its source highlighted; section 7 explains how. Each is linked to an order, shipment, batch or supplier. Conflicts are first-class records. A person decides each one, and the history is kept. This extends the evidence and claim records in section 3 rather than replacing them. Felix, Clara and Nils each asked, unprompted, to see the source behind an alert.

**Tailored views, in scope for the hackathon (ends 12 Dec 23:59):**

| Person | View | What it shows |
|---|---|---|
| Felix, Senior Buyer | **Conflicts** | Two sources side by side; he picks one. Starts with `SHP-2026-04234`, PO `4500318980` and the 14 later-date OC lines. |
| Raj, Logistics Planner | **Shipment timeline** | Booked → departed → stopover → arrived → unloaded → picked up → dock → received, each with a date and a source. Orange when stale or overdue, red when sources disagree. Built from `open_shipments.csv` plus each stored portal sync, not from the carrier portals. No new portal and no long daily email for him. |
| Clara, Quality & Compliance | **Rule check** | 3 rules that the agent **extracts from the PDFs**, not hardcoded: (1) Dongguan confirms drawing rev C, but rev B is released; (2) Pune's 90-day release has expired, and the Hwaseong (31 Dec 2026) and Dongguan (28 Feb 2027) contracts are ending; (3) the failed Pune lot GR `5000413585` is still unrestricted with no concession. Unmatched findings stay open until a person closes them. |

**Later, not this weekend:**
- Maren's Monday page: parts at risk with options, a recommendation and buttons, which is "exceptions w/ options and a recommendation".
- Nils's order states with history.
- A full audit module.
- Carrier connections.
- Supplier recommendation.

## 6. Business case and honest limits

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

## 7. Document tracing: from a claim to the highlighted spot (its own work item)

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
