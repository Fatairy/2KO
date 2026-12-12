# Tasks and status

The shared status board for people **and** agents. The plan behind it is [`HACKATHON_PLAN.md`](HACKATHON_PLAN.md), section 11.
**Update this file whenever a task changes state, and push it** (how: [`CLAUDE.md`](CLAUDE.md)).

**Status:** ✅ built · 🔧 in dev · ⬜ not started · ⛔ blocked (say why in Notes)

**Who:** a person (Omar, Karim L, Karim E) or an agent session (its short name).

## 0. Contract: `Claim` / `Conflict` / `Decision` + fixtures

Folder: `contracts/core/`. It comes first, because all four streams build against it.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| JSON schema for `Claim`, `Evidence`, `Conflict`, `Decision` | ✅ | Karim L (main session) | `main` | `contracts/core/schema.json` + `types.ts`; check with `validate.py` |
| Fixtures: 3 located examples (OC price, handwritten 8,000, 24,000 under stamp) | ✅ | Karim L (main session) | `main` | `fixtures/located-examples.json`: stream 2's acceptance test |
| Fixtures: conflicts `SHP-2026-04234` and PO `4500318980` | ✅ | Karim L (main session) | `main` | `fixtures/conflicts.json` + `decisions.json` |
| Fixtures: the 3 later-date OC lines (answer key for stream 1) | ✅ | Karim L (main session) | `main` | `fixtures/oc-later-than-sap.json`. The earlier "14" was a matching bug (material instead of PO line) |

## 1. Extraction + experiments

Folder: `experiments/extraction/`, then the code moves to `backend/core/extraction/`.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Research: best OpenAI-based tools for extraction + source location | ✅ | extraction-experiments | `main` (merged 12 Dec) | Table in experiments/extraction/RESULTS.md. Cloud parsers (LlamaExtract, Reducto, Landing AI, Azure/Google) upload to third parties: not used. OpenAI file_search citations have no page or offset. |
| Price monitoring: cost per document / page / model, running total vs. budget | ✅ | extraction-experiments | `main` (merged 12 Dec) | `experiments/extraction/costlog.py` → `tracked(client.responses.create, file=, task=, ...)`; shared log ~/.2ko/openai_costs.jsonl; prices in `openai_prices.json` (verified 12 Dec). Experiments spent $1.49. |
| Experiment: models and configuration, scored on the answer key | ✅ | extraction-experiments | `main` (merged 12 Dec) | 4 models × quote/ids/pdf/ocrtext × detail × prompt, on 19→297 OCs, 60 scans, 2 image-only contracts. Answer key: 3 later-date OC lines (3/3, 0 false). |
| Pick a winner; write the decision with its numbers | ✅ | extraction-experiments | `main` (merged 12 Dec) | **gpt-5.6-luna, effort none, value+quote → local locator v2 (script-first OCR) + quote–value check.** 99.9% on all 297 OCs, 100% on 60 scans and contracts, 100% boxes. All documents ≈ $0.19. Output validates as contracts/core Claims. |
| Extractor: OCs → claims with quote | ✅ | extraction-experiments | `main` (merged 12 Dec) | `backend/core/extraction/` (`python -I backend/core/extraction/cli.py --all`). 297 OCs → 1,569 po_line claims (quantity, unit_price, confirmed date), all values right; check finds exactly the 3 later-date lines. Bundle: `Karim/data/derived/claims_extraction.json` (local). |
| Extractor: contracts + scans → claims with quote | ✅ | extraction-experiments | `main` (merged 12 Dec) | 60 scans (68/68 quantities, WZ 8,000 verified + 80,000 superseded, same ids/boxes as the fixtures) + 6 contracts (validity, Incoterm, payment, Annex A prices). 2 unverified are real catches. Full run $0.14, then cached. Locator is interim for stream 2. |
| Completeness test: every fact Acme's people need (not only the asked fields) | ✅ | extraction-experiments | `claude/extraction-experiments-f10741` (7e4f465, not merged yet) | Fact lists from Felix/Nils/Raj/Clara/Maren. 29 hand-labelled docs: 29% → **99.1%** found, 0 invented; answer-key accuracy unchanged. New: OC header terms + footnotes (Boise EXW 56/56, drawing rev 69/69), scan dates/stamp/carrier/packages/signer, contract clauses/MOQ/lead time, notices, ECN, inspection report, packing lists. `cli.py completeness`; check.py gates on it. Full run $0.22 |

## 2. Tracing index

Folder: `backend/core/tracing/`. Starts from `Karim/research/locate.py`.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Index text PDFs (PyMuPDF words + boxes) | ⬜ | | | |
| OCR scans + image-only PDFs once (Apple Vision), cached by file hash | ⬜ | | | |
| Locate quote → page + box (anchor row, number matching) | ⬜ | | | |
| `GET /evidence/{claim_id}` answers the 3 fixtures | ⬜ | | | |

## 3. Conflicts + timeline engine

Folder: `backend/core/claims/`. Deterministic, no AI.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| SAP / tracker / shipment exports → claims (file + row) | ⬜ | | | |
| Conflict detection: same order or shipment, same milestone, different value | ⬜ | | | |
| `SHP-2026-04234` and PO `4500318980` come out as conflicts | ⬜ | | | |
| Raj's timeline: booked → … → received, each step with date + source; stale / disagree flags | ⬜ | | | |
| Decisions + history stored | ⬜ | | | |

## 4. Dashboard

Folder: `frontend/`.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Design: look, UX rules, components + clickable prototype | ✅ | Karim L (design session) | `experiment` | `design/DESIGN.md` + `design/prototype/index.html` (real W51 cases; render pages locally first). Build the screens below from it |
| Design: colour palette + visual language for change / conflict / stale / decide / decided | ✅ | design-palette | `claude/design-palette-395d6a` | 4 options in `design/palettes/index.html` (CVD sim, live WCAG); tokens + recommendation (A · Slate & Cobalt) in `design/palettes/PALETTES.md`. Not merged |
| Design: 5 UI directions (colour, type, shape, motion) on the v8 timeline | ✅ | design-palette | `claude/design-palette-395d6a` | `design/ui/index.html` (switch 1–5 bottom left; approve a card to see the change flash), built from `design/ux/` by `design/ui/build.py`; see `design/ui/README.md`. Pick pending. Not merged |
| Design: timeline UX for shortage matching | ✅ | design-ux | `claude/design-ux-57e310` | Current design v8 (agreed 12 Dec): `design/ux/index.html`, see `design/ux/README.md`. Required bar per part coloured per day, supply bar with ribbons, bell for what to look at, slim decision panel. Earlier versions in `design/ux/versions/`. Visual style still open. Not merged |
| Design: per-pump throughput screen | ✅ | design-ux | `claude/design-ux-57e310` | Pumps view in `design/ux/index.html` (toggle Parts/Pumps, commit beceb33): pump cards, throughput per pump = worst part per day, parts screen with BOM qty, usable stock, shared stock, deliveries, days on stock; housing 005 allocation decision (ECP-12 vs ECP-48, Wed 23). Not merged |
| Approval card (claim, highlighted evidence, action, approve/edit/reject) | ⬜ | | | |
| `EvidenceViewer` (page + overlay, or a table row) | ⬜ | | | |
| Felix: conflicts side by side | ⬜ | | | |
| Raj: shipment timeline | ✅ | shipments-ui | `ui/shipments-view` | Searchable shipment list, responsive milestones and side-by-side disputes using the case API. Build, browser fixture checks, and 145 tests passed. |
| Simplify Parts and open next actions in a pop-up | ✅ | parts-ui | `ui/parts-view` | Urgency groups, forecast-first layout and action dialog. Build, 145 tests, keyboard checks and synthetic supplier and shipment reviews passed. |
| Compact Parts sidebar | ✅ | parts-ui | `ui/parts-view` | Shorter groups and rows, clear refresh controls. Build, 145 tests, keyboard and mobile checks, and synthetic reload passed. |
| Trim repetitive copy in Parts | ✅ | parts-ui | `ui/parts-view` | Removed duplicate captions and workflow instructions; build, 145 tests and browser fixture checks passed. |
| Collapse forecast metadata in Parts | ✅ | parts-ui | `ui/parts-view` | Forecast details is collapsed by default. Build, 145 tests, and keyboard and evidence checks passed. |
| Searchable Parts dropdown | ✅ | parts-ui | `ui/parts-view` | Search by part name or ID above the forecast. Build, 145 tests, keyboard selection, and mobile checks passed. |
| Simplify Parts decisions | ✅ | parts-ui | `ui/parts-view` | Select source cards directly; confirmation still requires a reason. Verified simulated acceptance, manual correction, and rejection. |
| Dedicated next-action screen | ✅ | parts-ui | `ui/parts-view` | `#/actions/{caseId}` with six horizontal stages. Build, 145 tests, browser navigation, and mobile layout checks passed. |
| Harbour blue Home preview | ✅ | parts-ui | `ui/parts-view` | Home only, custom Hamburg illustration and daily quantities. Build and desktop/mobile role previews checked. |
| Harbour blue app rollout | ✅ | parts-ui | `ui/parts-view` | All screens, responsive records and illustrated headers. Build, 145 tests, 10 views at 4 widths and mobile conflict checks passed. |
| Parts stock graph | ✅ | parts-ui | `ui/parts-view` | Interactive area graph with scenario comparison and evidence. Build, source links and Friday 14,400 left vs 5,600 short checked at 320, 390 and 1440 px. |
| Sources readability | ✅ | parts-ui | `ui/parts-view` | Evidence list, match highlighting, filters, expandable locations and shared part links. Build and desktop/mobile browser checks passed. |
| Action workflow refinement | ✅ | parts-ui | `ui/parts-view` | Six steps, progress, preserved edits, evidence, impact graph and decision summary. Build, 145 tests, split/correction/rejection replays and conflict browser checks passed. |
| Responsive app fit | ✅ | parts-ui | `ui/parts-view` | Adaptive sidebar, compact six-step navigation and laptop layout. Build and 10 views at 13 sizes (320–2560px) passed. |
| Floating app navigation | ✅ | parts-ui | `ui/parts-view` | Sticky navy top navigation and mobile dock. Build, 10 views at 15 sizes, More, keyboard dismissal and scroll reset passed. |
| Harbour glass UI | ✅ | parts-ui | `ui/parts-view` | Frosted controls and panes, water backdrop, reduced transparency. Build, light/dark desktop and mobile checks passed. |
| Harbour update screens | ✅ | parts-ui | `ui/harbour-update` | 3f8664a Timeline, Pumps, Conflicts and supply. Build and six views at five widths passed, including drawer and pump decision at 320px. |
| V12 pump and part widgets | ✅ | parts-ui | `ui/harbour-update` | dae10d2 overview Home, Pumps runway and Parts timeline. Build, 36 API tests, 5 widths, source and workflow checks passed. |
| Merge V12 Harbour update | ✅ | parts-ui | `main` | Merged a1f550e; frontend build and clean suite (271 passed, 22 skipped). |
| Main workspace | ✅ | parts-ui | `main` | App checkout on main, status-board isolated via 0d93507. Build and live API verified. |
| Portal refresh unauthorized | ✅ | parts-ui | `main` | Updated local token accepted: 440 files listed. Live app restarted; forecast refresh remains on demand. |
| Scheduled live refresh | ✅ | parts-ui | `main` | Five-minute local automation active, verified portal check and browser update/review deferral. Build passed, 272 tests passed, 22 skipped. |
| Simplify app header | ✅ | parts-ui | `main` | a62259d removed plant/week and live status row. Build and live browser checks passed. |
| Dim glass background | ✅ | parts-ui | `ui/parts-view` | Muted slate backdrop, checked light desktop and dark mobile. Build passed. |
| Integrate Harbour UI | ✅ | parts-ui | `integrate/harbour-ui` | Merged 0579b9e. Build, replay UI and clean suite (266 passed, 22 skipped) verified. Four local snapshot Pumps failures reproduced on pre-merge main. |
| Clara: rule-check findings | ⬜ | | | |

## 5. Clara's rule check (later, needs 1 + 2)

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Extract 3 rules from contracts / QA docs (not hardcoded) | ⬜ | | | |
| Check the rules against the data → findings as approval cards | ⬜ | | | |

## 6. Data versioning + "since last sync" (plan section 12)

Owner: A's import area. **Check with Omar before building.**

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Keep every manual snapshot in `Karim/data/snapshots/<date>/` (never delete) | ✅ | Karim L (main session) | local | `2026-12-11/` holds the 24 files the 12 Dec sync replaced, plus the old `files.json` |
| Sync record: files by hash + added/changed/removed per sync | ⬜ | | | |
| Row-level diff of two syncs (CSV/XLSX, keyed; ignore GPS-only changes) | ⬜ | | | |
| New documents → extractor → new claims | ⬜ | | | Needs stream 1's extractor |
| "Since last sync" feed: events with what they affect and a source link; actions as approval cards | ⬜ | | | Examples in plan section 12 |
| Demo replay: 11 Dec snapshot → 12 Dec | ⬜ | | | Keeps the carton story, now resolved on live data |

## 7. Supplier loop: options → send → reply → update (plan section 13)

Owner: B's area (Chaser + Reply Reader). Agree with Omar and Karim E before merging.

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Gmail send grant script (send + readonly + openid email, refresh) | ✅ | supplier-loop | `supplier-loop` | Granted for 2koteamlio@gmail.com; probe sent and read back (msg 1a269cd7c1bf6dec) |
| AI suggests 2–4 options with a recommendation; a person picks | ✅ | supplier-loop | `supplier-loop` | `backend/supplier_loop.py` + `#/loop` page; live on PO 4500318980/1, $0.001 per run |
| Chosen option → draft → Approve & send (team-owned address first) | ✅ | supplier-loop | `supplier-loop` | Live: Karim approved; sent to Hwaseong 10:46 UTC (msg 1a269dc909ecc689) |
| Reply read → extracted claims with `message_span` evidence | ✅ | supplier-loop | `supplier-loop` | Live: reply in 4 min; 1 Feb / 19,000 pcs verified at chars 14–127; bundle passes validate.py |
| Typed update function → preview → accept → state + UI change | ✅ | supplier-loop | `supplier-loop` | Live proposal `update_po_line` 25 Jan → 1 Feb, left pending on purpose for the demo; accept tested |
| Reminders on silence; background Reply Reader | ✅ | supplier-loop | `supplier-loop` | Reader live every 60 s; reminders drafted after 24 h, sent only on approval (stub-tested) |

## 8. Finish the product (plan section 15): one app on Karim E's UI

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Port supplier loop onto MCP mail adapter | ✅ | supplier-loop (E) | `cp-e-loop-mcp` | slim card + mail icons + `GET /api/loop/mail-state` (fields sent to D); 215 tests, build OK; Hwaseong kept pending; not merged |
| `documents` + `claims` tables; load extractor claims into SQLite | ✅ | cp-a | claude/cp-a-claims-evidence-5ba8ee | 49706b4, not merged. 398 docs, 4,250 page_box + 1,643 table_row evidence, 16,810 claims; `python -m backend.claims load` |
| Evidence endpoint: page/scan box + email sentence | ✅ | cp-a | claude/cp-a-claims-evidence-5ba8ee | `backend/evidence.py`: evidence, file (409/403), rows, messages, claims; tests/test_claims.py green |
| Conflicts over claims (OC vs SAP, tracker vs ERP, scan vs GR, small print) | ✅ | cp-c-conflicts (C) | `claude/cp-c-conflicts-98abc3` @1c9733f | checkpoint C built, not merged: `backend/conflicts.py`, `/api/conflicts`, card on #/conflicts. 3 OC lines, 2 tracker vs ERP (04234 status, 04249 ETA), 1 scan vs GR (WZ ×10). Small print not built. `fixtures/conflicts.json` has stale 04234 value (11 Dec) |
| Pump throughput per day + shared-part allocation + usable stock | ✅ | cp-d-pumps (D) | `claude/cp-d-pumps-timeline-8fce31` | 1ee5c0f: `backend/pumps.py`, `/api/pumps`, `/api/supply`; tests/test_pumps.py green; no allocation write-back (preview only) |
| Timeline as the main screen (runway, part days, pins → ask supplier → send → reply → accept) | ✅ | cp-d-pumps (D) | `cp-d-timeline-main` | c7b00be on local preview/integration: `frontend/src/timeline/TimelinePage.tsx`, first under Work + Raj's home; accepted supplier ETA makes a delivery certain; pytest 270 passed, build ok, browser flow checked. Not merged |
| Rule check: rev C confirmation (ECN-118); Pune release + failed lot | ⬜ | | | |
| Replay 11 → 12 Dec + "since last sync" feed | ⬜ | | | |
| Frontend: Pumps page, timeline widgets in Shipments, evidence viewer, decision card, palette | ⬜ |  |  | Base: Karim E's UI; cp-d built Pumps page + SupplyBar (1ee5c0f, mounted on main's Shipments page: `ui/shipments-view` not merged, Karim E to re-mount) |
| Frontend: evidence viewer (pdf / image / sheet / message adapters) | ✅ | cp-b | claude/cp-b-evidence-viewer-c783bb | 5879f80; build green; 5 cases + hard states checked in browser (fixture + A's API); pass `claimId` to SourceLink for row cells |
| Merge branches, full tests + build, demo script, pitch video | ⬜ | | | |

## Running alongside

| Stream | Status | Who | Notes |
|---|---|---|---|
| Radar + Chaser, the carton case (plan sections 1–7) | ⬜ | Omar's plan | |
| Client liaison: Acme round two | 🔧 | client-liaison session | Questions in `Karim/clients/QUESTIONS.md` |
