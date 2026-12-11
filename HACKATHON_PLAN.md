# Shortage Radar and Supplier Chaser

## The 24-hour deliverable

A Hamburg planner opens a case, sees the first production day at risk and the shipment it depends on, reviews a supplier follow-up, and sends it from the team's registered Gmail address. The app reads the supplier's reply, previews its impact, and applies the change after planner approval. The planner can trace each resulting date and quantity back to source evidence and a human decision.

**Demo scope.** One plant, the supplied W51 plan, and one complete carton case. The same importer and forecast work across the available component and supplier records. Also show one pre-existing shipment status conflict. Run locally from a single application and database for the demo. Support subsequent portal refreshes using the same import path.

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

**Conflict companion.** ProRotor shipment `SHP-2026-04234` appears as `in transit` in the tracker and `arrived_port` in the shipment export. Show both records, their source times where available, and the planner's decision or an open request for verification. A separate housing example, shipment `SHP-2026-04246`, shows an 18 December port ETA and a 20 December PO promise. Keep both milestones and leave plant arrival unverified until there is evidence for it.

## 2. Architecture and ownership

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

| Person | Owns | Handoff and independent test |
|---|---|---|
| **A · Data and Radar** | `backend/radar/`. Source import, evidence records, normalization and deduplication, stock forecast, shipment provenance, conflict detection, and the case read API. | Publishes a real-data case fixture and an `apply_reviewed_update` interface. Runs deterministic tests from the local data without an API token or OpenAI key. |
| **B · Chaser and review** | `backend/chaser/`. Contact lookup, OpenAI drafting and reply extraction, read-only Gmail adapter and paste fallback, manual-send logging, review audit events. Owns the initial Gmail API test and portal sender registration with the team. | Develops against A's sample case. Tests with stubbed AI and mail input, then one real OpenAI request and one Gmail read if OAuth succeeds. Applies reviewed changes through A's interface. |
| **C · Frontend and demo** | `frontend/`. Queue, timeline, evidence panel, forecast comparison, draft and reply interactions, and pitch recording. Owns example API responses in `contracts/`. | Builds against fixtures from H+2. Switches to the same API paths during integration. Owns the final UI rehearsal. |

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
