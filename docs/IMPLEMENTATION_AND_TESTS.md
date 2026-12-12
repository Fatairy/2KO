# 2KO demo: implementation and test record

Branch: `demo/shortage-radar-20261212` (local; not pushed). `main` is unchanged at `c49491b`.

| Commit | What |
|---|---|
| `d69c6df` | Plan revision, implementation brief, repo guide and ignore rules |
| `4ce1881` | FastAPI backend, Shortage Radar engine, service, adapters, synthetic snapshot, contract fixtures, offline tests |
| `1761722` | Model-backed Reply Reader extraction, portal verification, live smoke test |
| `77d0fcd` | Snapshot evidence labelled as local; real-snapshot walkthrough; README |
| `0ac851f` | React queue, case, chase and review UI; server refuses a second open draft per allocation |
| `627b1da` | First version of this report |
| `c6c9c1b` | Confirmed send required for reply intake; budget and closed-PO tests |
| `9b7207f` | Paste-reply form (live); an earlier tracker observation becomes history |
| `598185c` | Post-cut receipts credited once; unlinked holds; timed stock; links; refresh lock; workflow tests |

The commit that carries this version of the report is the last commit on the branch (`git log --oneline -1`).

## 1. Status at a glance

| Area | Status | Evidence |
|---|---|---|
| Deterministic Shortage Radar on the authorized W51 snapshot | Working | `tests/replay_walkthrough.py`, `tests/test_real_snapshot.py` |
| Carton case: booked 14,400, delayed 5,600, split 400, slip 5,600 | Working | walkthrough steps 1, 3 and 6 |
| ProRotor status discrepancy: queued, claim selected, supply unchanged | Working | walkthrough step 4; browser run A |
| Draft, approve-send (replay simulated), reject, edit with revisions | Working | `tests/test_api.py`; browser run A |
| Replay supplier reply, preview, accept, reject, audit events | Working | `tests/test_api.py`; walkthrough; browser run A |
| Manual correction of a pending reply (replay fixture, labelled) | Working in replay, through the UI and the API | `test_a_planner_correction_previews_and_accepts_a_pending_reply`; browser run B |
| Restart keeps decisions, audit history and forecast | Working | `test_state_survives_a_restart`; walkthrough step 5; browser reload after restart |
| Post-cut receipts, same-day flags, receipt-installment links, timed stock | Working on synthetic cases | section 4 |
| Paste a supplier reply (live mode) | Working without Gmail: a reply stays for review; attaching to a send needs a confirmed send | `test_paste_intake_…`, `test_a_reply_can_attach_only_to_a_confirmed_send`; browser run C |
| Portal refresh (live, authenticated listing, staged refresh, retry, outage) | Working against the live portal | section 5; `test_a_file_that_changes…`, `test_a_portal_outage…` |
| OpenAI: Supplier Chaser draft and Reply Reader extraction | Working; live smoke passed | `tests/live_smoke.py`; section 6 |
| Gmail: live send, reconcile, Sent lookup, reply reading | **Pending.** No OAuth grant is configured. The UI's **Check Gmail replies** reports that reading is not configured and fetches nothing | section 7 |
| Manual correction of a **live** reply | **Pending** the same Gmail gate: it needs a confirmed send | section 7 |
| Organizer criterion: real-data agent step | **Pending.** The organizer has not confirmed which real fields may go to OpenAI | section 6 |
| React UI (queue, case, chase, review, conflicts, correction, paste, Gmail check) | Builds; typecheck clean; browser-checked in replay and live | section 8 |
| Keyboard-only use | **Core workflow done by keyboard:** reload and token, case opening, draft, approval, simulated reply, preview, accept, and a status choice. **Not yet by keyboard:** draft edit and reject, paste, manual correction, Gmail check | section 8 |

## 2. Commands run and results

All commands ran from the repository root on macOS (Python 3.13.2, Node 20.18.0, npm 10.8.2).

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q` | **124 passed** in about 2.4 s |
| `… pytest -q tests/test_radar.py` | 35 passed |
| `… pytest -q tests/test_api.py` | 24 passed |
| `… pytest -q tests/test_adapters.py` | 15 passed |
| `… pytest -q tests/test_flows.py` | 14 passed |
| `… pytest -q tests/test_fixes.py` | 28 passed |
| `… pytest -q tests/test_real_snapshot.py` | 8 passed (reads ./acme-data; skipped when absent) |
| `npm --prefix frontend run typecheck` | Passed (exit 0) |
| `npm --prefix frontend run build` | Passed (exit 0); `frontend/dist` built |
| `npm --prefix frontend audit` (earlier clean install) | 0 vulnerabilities |
| `.venv/bin/python -W ignore tests/replay_walkthrough.py` | All checks passed on the real snapshot (section 3) |
| `OPENAI_PRICE_INPUT_PER_MTOK_USD=0.10 OPENAI_PRICE_OUTPUT_PER_MTOK_USD=0.50 .venv/bin/python tests/live_smoke.py --confirm-spend` | Three checks passed (section 6) |
| Live portal listing and staged refresh into `.local/portal-live.sqlite` | Passed (section 5) |
| Browser runs in Chrome against `127.0.0.1:8000` (replay and live) | Completed (section 8) |

Test count by file: radar 35, API and workflow 24, flows 14, fixes 28, adapters 15, real-snapshot 8. Total 124.

## 3. Observed forecast numbers (authorized local snapshot)

Source: `./acme-data`, plant PLT-HAM, planning period 14 to 18 December 2026, stock cut 11 December 23:59, forecast as-of 11 December 23:59. Figures are cartons (CMP-ECP-009).

| Scenario | Monday 14 | Tuesday 15 | Wednesday 16 | Thursday 17 | Friday 18 |
|---|---|---|---|---|---|
| Booked, working projection (opening / closing) | 51,000 / 43,680 | 43,680 / 36,360 | 36,360 / 29,040 | 29,040 / 21,720 | 21,720 / **14,400** (unmet 0) |
| Delay scenario, no booked supply (opening / closing) | 31,000 / 23,680 | 23,680 / 16,360 | 16,360 / 9,040 | 9,040 / 1,720 | 1,720 / 0 (**unmet 5,600**) |
| After approved slip to 21 December (20,000) | 31,000 / 23,680 | 23,680 / 16,360 | 16,360 / 9,040 | 9,040 / 1,720 | 1,720 / 0 (**unmet 5,600**) |
| After reviewed split (6,000 Friday before 06:00, 14,000 on 21 December) | 31,000 / 23,680 | 23,680 / 16,360 | 16,360 / 9,040 | 9,040 / 1,720 | 7,720 / **400** (unmet 0) |

Diagnostics on the real snapshot: the Parts sheet lists 29,280 magnet units per day, while the BOM with the supplier-fitted exclusion gives zero standalone magnet demand, as the plan requires. One goods receipt (5000413590, 11 December, PLT-HAM) is dated on the stock date; it is flagged and gets no extra credit, so no real number changes. Three goods receipts carry no PO number and reduce no PO balance.

## 4. Acceptance checks from plan section 6

Status key: **Covered** means a named test or a walkthrough step. **Partial** means part of the check is covered. **Pending** means it needs a live gate or a human decision. **Not built** means no code exists.

**Baseline 1: carton arithmetic and cutoff**

| Plan check | Status | Where |
|---|---|---|
| Monday row (51,000 / 20,000 / 7,320 / 43,680); Friday 14,400 | Covered | `test_booked_carton_arithmetic_on_time` |
| 5,600 and 5,599 before Friday 06:00 give zero and one unmet | Covered | `test_friday_cutoff_boundary_5600_and_5599` |
| Date-only Friday gets no Friday credit | Covered | `test_date_only_friday_delivery_gets_no_friday_credit` |
| Two active days missing 7,320 each give deficit 14,640 | Covered | `test_two_active_days_each_missing_demand_give_14640` |
| Same snapshot gives the same forecast | Covered | `test_same_snapshot_gives_the_same_forecast` |
| Booking past its ETA is excluded with a reason | Covered | `test_overdue_booking_is_excluded_with_reason` |
| Wednesday snapshot before 06:00 starts Wednesday; date-only Wednesday starts Thursday | Covered (timed snapshots read an optional `snapshot_time` column) | `test_timed_snapshot_before_the_cutoff…`, `test_date_only_snapshot_on_the_same_day…` |
| Zero-stock Monday receipt covers Monday's demand | Covered as a mechanism: a receipt timed before 06:00 counts its day; a date-only receipt counts at the next cutoff. The plan's exact 10-unit numbers are not replicated | `test_a_timed_receipt_counts_its_day_and_a_date_only_receipt_counts_the_next_cutoff` |
| Thursday shipment-only update with Sunday stock labels Monday as elapsed | Covered | `test_a_later_shipment_update_marks_earlier_days_as_elapsed` |

**Baseline 2: allocation and receipts**

| Plan check | Status | Where |
|---|---|---|
| One 20,000 allocation; reviewed 6,000 + 14,000 gives Friday 400; 6,000-only leaves 14,000 unconfirmed | Covered | `test_reviewed_split_…`, `test_six_thousand_only_…` |
| Two eligible shipments on one PO line are both withheld | Covered | `test_two_eligible_shipments_on_one_po_line_are_both_withheld` |
| A shipment naming a closed PO cannot transfer its quantity | Covered | `test_a_shipment_naming_a_closed_po_cannot_credit_supply` |
| Identical duplicate stock lot counts once; conflicting quantities make stock unavailable | Covered | `test_identical_duplicate_stock_lot_counts_once`, `test_conflicting_duplicate_stock_lot_is_unavailable` |
| Missing stock row gives `unavailable` with null shortage metrics | Covered | `test_missing_current_stock_row_is_unavailable` |
| Blank BOM validity makes the case unavailable | Covered (plan §3 rule) | `test_blank_bom_validity_is_unknown_and_unavailable` |
| A 6,000 receipt after the cut is credited once; in a refreshed cut it is not counted again | Covered | `test_unlinked_post_cut_receipt…`, `test_receipt_already_in_a_refreshed_stock_cut…` |
| Same-day receipt gets no credit and is flagged | Covered | `test_same_day_receipt_gets_no_credit_and_is_flagged` |
| Valid receipt-to-installment link lifts the hold; unlinked receipt holds its PO line | Covered (the link comes from an optional normalised fixture; the supplied data has no links) | `test_a_valid_receipt_installment_link_lifts_the_hold`, `test_unlinked_post_cut_receipt…` |
| Competing allocations cannot credit more than the open balance | Covered (eligible shipments on one line are both withheld) | as above |
| Quantity conflict on a receipt stays withheld until a corrected refresh | Covered in code; no test | `receipt_conflict` diagnostic in `radar.compute` |
| Two conflicting lots in reversed row order give the same result | Covered | `test_duplicate_stock_lots_give_the_same_result_in_either_row_order` |

**Baseline 3: milestones, conflicts and traceability**

| Plan check | Status | Where |
|---|---|---|
| ProRotor status conflict queued with both claims; choosing a status changes no supply | Covered | `test_status_conflict_is_attached_…`, `test_selecting_a_status_claim_…`; walkthrough step 4 |
| Earlier tracker observation time turns the conflict into history; both timestamps traceable | Covered (the supplied tracker has no observation column; the rule reads an optional one) | `test_earlier_tracker_observation_turns_the_conflict_into_history` |
| Housing port ETA with PO promise shows both dates and gives no dock credit | Covered on the synthetic ProRotor-style case | `test_housing_port_eta_with_a_po_promise_…`, `test_port_arrival_gives_no_dock_credit` |
| Status choice without an attributable PO line uses the same controls | Covered | `test_status_conflict_is_attached_…` (shipment-scoped key) |

**Baseline 4: human review and concurrency**

| Plan check | Status | Where |
|---|---|---|
| Preview 6,000 and submit 5,600 with that preview returns 409 | Covered | `test_accepting_different_rows_than_previewed_returns_409` |
| Identical retry returns the saved event; no second event | Covered | `test_split_preview_then_accept_moves_friday_to_400_once` |
| A stale case revision refuses review | Covered | `test_a_stale_case_revision_refuses_review` |
| Changed quantity without a correction fails preview | Covered | `test_preview_rejects_a_quantity_that_differs_without_a_correction` |
| Paste stays `needs_review` without a model; model output must pass the quote check | Covered | `test_paste_intake_…`, `test_a_fabricated_quote_stays_needs_review` |
| Production completion or collection is not a dock arrival | Covered | `test_a_production_completion_claim_stays_needs_review` |
| Verbatim confirmed dock update is ready | Covered | `test_a_verbatim_confirmed_dock_update_is_ready` |
| Manual correction: correction required, fabricated quote refused, attested correction previews and accepts | Covered (replay fixture, labelled) | `test_a_planner_correction_previews_and_accepts_a_pending_reply` |
| Reject and status selection write an event with the same projection revision | Covered | `test_rejecting_a_proposal_leaves_the_projection_revision_alone` |
| Reply attaches only to a confirmed send | Covered | `test_a_reply_can_attach_only_to_a_confirmed_send` |
| A refresh that changes the case revision invalidates a preview | Covered (through the stale-revision check) | `test_a_stale_case_revision_refuses_review` |

**Baseline 5: draft, sending and paste states**

| Plan check | Status | Where |
|---|---|---|
| Unsent edit keeps the chase prefix; approval sends once; edit after reservation gives 409 | Covered | `test_draft_carries_the_chase_prefix_and_revisions`, `test_approval_sends_once…` |
| One open draft per allocation | Covered | `test_only_one_open_draft_per_allocation` |
| Reject is terminal; no dispatch | Covered | `test_rejected_draft_is_terminal_and_never_sends` |
| Changed allocation blocks approval (live) | Covered | `test_a_changed_allocation_blocks_approval_until_a_fresh_draft` |
| Live send without Gmail is recorded `failed` before any provider call | Covered | `test_live_send_without_gmail_is_recorded_failed_before_dispatch` |
| One provider attempt; connection loss becomes unknown, not retried | Covered at adapter level | `test_gmail_connection_loss_after_dispatch_is_unknown_not_retried` |
| Abandoned `sending` becomes `delivery_unknown` on restart | Covered | `test_a_restart_converts_an_abandoned_send_to_delivery_unknown` |
| Reconcile confirms a unique Sent match; keeps unknown without one; refuses a mismatched mailbox | Covered with a fake Gmail adapter | `test_reconcile_confirms_…`, `test_reconcile_keeps_…`, `test_reconcile_refuses_…` |
| Live Gmail send from a real mailbox; reconcile against Gmail | **Pending**: needs the Gmail grant | section 7 |
| Replay makes no provider call | Covered | `test_replay_and_unpermitted_real_fields_never_reach_the_network` |
| OpenAI timeout keeps the reservation and falls back to the template | Covered | `test_a_timeout_keeps_the_reservation_and_falls_back` |

**Baseline 6: local recovery and replay**

| Plan check | Status | Where |
|---|---|---|
| Reimport of unchanged content gives no new case events | Covered | `test_reimport_of_unchanged_content_is_unchanged` |
| A missing required source keeps the prior snapshot | Covered | `test_a_missing_required_source_keeps_the_prior_snapshot` |
| A failed first import leaves an empty queue with the saved reason | Covered | `test_a_failed_first_import_leaves_an_empty_queue_with_the_reason` |
| Replay is pinned to its first source digest; a changed digest is refused | Covered | `test_replay_is_pinned_to_the_first_source_digest` |
| A live database cannot open in replay | Covered | `test_a_live_database_cannot_be_opened_in_replay_mode` |
| Two simulated sends each get their own proposal; a retry returns the original; an unknown send fails | Covered | `test_two_simulated_sends_each_get_their_own_proposal`, `test_a_seed_with_an_unknown_send_fails` |
| An overlapping refresh returns 409 | Covered | `test_an_overlapping_refresh_is_refused` |

**Adapters and portal**

| Plan check | Status | Where |
|---|---|---|
| Portal: a file that changes between listing and download is retried once with a fresh listing | Covered | `test_a_file_that_changes_between_listing_and_download_is_retried_once` |
| Portal: checksum and redirect checks | Covered | `test_portal_checks_checksums_and_refuses_redirects`, `test_portal_listing_rejects_unsafe_paths`, `test_portal_rejects_the_team_token…` |
| Portal outage keeps the prior snapshot; local reload still works | Covered | `test_a_portal_outage_keeps_the_prior_snapshot…` |
| Live portal: an authenticated listing and a staged refresh | Working against the live portal (section 5) | manual run, not a test |
| Gmail: one send after approval; a matched reply into the reader; the reader cannot send or commit | **Pending**: needs the Gmail grant | section 7 |

## 5. Live portal check (authorized snapshot, run on 12 December)

One authenticated listing of `/api/v1/files` returned 408 entries with fields `bytes`, `path`, `sha256` and `url`. Every `url` points to the configured portal host. The importer reads `bytes` and checks the host.

Comparison with the local snapshot: 393 of 408 files match byte-for-byte; 7 differ. Six of the differing files are required sources (purchase orders, stock snapshot, open shipments, products, components, and the W51 plan workbook).

A live refresh into a separate database (`.local/portal-live.sqlite`, git-ignored) returned `updated` with 11 cases changed. It did not overwrite `./acme-data`.

Finding for the team: the portal's W51 plan is a newer revision (its title reads "revision 1, status 2026-12-11 20:54"). On portal data the carton case shows Friday closing 13,127 on the booked projection and 6,873 unmet in the delay scenario. Recomputing with the portal inputs reproduces these exactly: carton stock 29,627 (local 31,000), FG-ECP-12 at 1,600 pumps per day (local 1,800), FG-ECP-HV at 900 pumps per day (local 720), and daily demand 7,300 (local 7,320). The acceptance numbers in the brief come from the local snapshot. Which revision is authoritative is an open question for the organizers.

## 6. OpenAI: pricing, calls and spend

Pricing verified on OpenAI's own pages before any paid call: `https://developers.openai.com/api/docs/pricing` gives gpt-6-luna standard, short context (up to 272K input tokens) at **$0.10 per million input tokens, $0.01 cached input, $0.50 per million output tokens**. The model page `https://developers.openai.com/docs/models/gpt-6-luna` confirms the model ID `gpt-6-luna` and the Responses API. Strict Structured Outputs was not stated on that page; the smoke test is what showed it works.

Live smoke (`tests/live_smoke.py --confirm-spend`, synthetic data only, no Acme field or real reply sent):

| Check | Result |
|---|---|
| Supplier Chaser draft returns a non-empty body under the strict schema | PASS |
| Reply Reader extraction of a confirmed split: `dock_eta`, `confirmed`, ISO dates 2026-12-18 and 2026-12-21, quantities 6,000 and 14,000, quote verbatim in the reply | PASS |
| Reply Reader on a production-completion or collection reply: not `dock_eta` | PASS |

Earlier in the same session, a first extraction attempt returned dates as prose and no verbatim quote. The app's gate correctly kept that output `needs_review`. The prompt and the input were then tightened, and the smoke test passed.

Spend ledger (`.local/spend-ledger.sqlite`, shared and persistent): **7 paid attempts**, **settled US$0.000756**, reserved US$0 after settlement. Ceiling US$10; attempt limit 24. The seven rows are the three smoke checks from the first run (one failed its check), one debug call, and the three checks from the passing run.

Organizer gate: `OPENAI_REAL_FIELDS_PERMITTED` is unset. No real Acme field, supplier name or real reply has been sent to OpenAI. Live drafts use the labelled case template. The real-data agent step is pending the organizer's decision.

## 7. Gmail and other provider gates: pending

> **Update (branch `supplier-loop`, 12 Dec):** the Gmail grant now exists for `2koteamlio@gmail.com` (`scripts/gmail_grant.py`, section 13). The supplier loop sends and reads live. The routes below (`/api/drafts/.../approve-send`, `/replies/sync`) still read the old state and are unchanged.

No Gmail OAuth grant is configured (`GMAIL_TOKEN_FILE` and `GMAIL_ACCOUNT_ID` unset). In live mode:

- The send path records `failed` before any provider call, and this is tested.
- Reconcile and the Sent lookup are tested with a fake Gmail adapter, not against Gmail.
- **Check Gmail replies** in the UI calls the real sync route. It reports that reading is not configured and fetches nothing.
- A live manual correction needs a confirmed (sent) send, so it waits on the same gate. The replay correction in section 8 uses a simulated send and a labelled fixture reply.

Live send, reconcile against Gmail, reply reading, and the live correction stay pending until a registered mailbox grants `gmail.send` and `gmail.readonly`.

## 8. Browser runs and walkthroughs

**Run A: carton and ProRotor, replay, real snapshot, fresh database (with GIF)**
1. Reload local files: 11 cases; carton conditional, 5,600 unmet on Friday 18 December.
2. Open CMP-ECP-009. Working projection and delay scenario side by side.
3. Draft chase: C-001 on PO 4500318981 line 1; recipient from the supplier profile; "Template from case data".
4. Approve and send: recorded as "Simulated delivery", "no email left the app".
5. Simulated reply (split): ready, labelled replay fixture, verbatim quote.
6. Preview: Friday closing 14,400 to 400, unmet 0. Accept: projection revision 2; 14,000 shown as scheduled beyond the window.
7. CMP-ECP-004: status conflict (tracker in transit, observation unknown; export arrived_port 11 December 15:00). Export status saved with reason; projection stays at 1.
8. Backend restarted on the same database. The reloaded UI shows carton Clear at revision 2 with Friday 400, and the saved ProRotor choice with actor and reason.

GIF: `2ko-carton-and-prorotor-replay.gif` (44 frames, 1512 by 799), saved to the browser's Downloads folder.

**Run B: manual correction of a pending reply, replay, fresh database (labelled substitute for a live correction)**
1. Reload local files with the replay token. Open CMP-ECP-009; draft C-001; approve (simulated send).
2. Choose the **Pending** replay scenario. The reply is "needs review", labelled as a replay fixture, and states an estimate only.
3. Manual correction: dock date 18 December, time 05:59, quantity 6,000, verbatim quote, association reason, sender attested. Preview: Friday 400. Accept with a reason: projection revision 2.

**Run C: paste a reply (live mode, no Gmail)**
1. Live server with a random operator token; reload local files (updated, 11 cases).
2. Paste a synthetic reply with the sender and time attested and no send attached. It is stored as needs-review; the forecast is unchanged (projection 1, Friday 14,400).
3. An unknown send identifier is refused by the API.

**Keyboard pass (replay), core workflow:** using only the keyboard, I reloaded local files and pasted and confirmed the operator token; opened CMP-ECP-009; created draft C-001; approved it (simulated delivery); simulated the split reply; previewed it (Friday 400); typed the reason and accepted (projection revision 2). Then, in CMP-ECP-004, I chose the export status with the arrow keys (the radio group is one tab stop) and saved it with a reason. Focus rings were visible throughout. Not yet operated by keyboard: draft edit and reject, the paste form, the manual correction form, the Gmail check. Two browser details: focus can drop to the page body after a refresh, and an injected Grammarly element sits at the end of the tab order.

Walkthrough for the evaluator (replay):
```bash
APP_MODE=replay APP_DB_PATH=.local/replay.sqlite ACME_DATA_DIR=./acme-data \
  .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
The server prints a random write token to stderr; paste it when the app asks. Then press **Reload local files** and open `PLT-HAM:CMP-ECP-009:2026-W51`.

Environment variable names (values are never written to the repo): `APP_MODE`, `APP_DB_PATH`, `APP_ORIGIN`, `APP_OPERATOR_NAME`, `APP_OPERATOR_TOKEN`, `ACME_DATA_DIR`, `ACME_PLAN_FILE`, `ACME_PLANT_ID`, `ACME_PLAN_START`, `ACME_PLAN_END`, `ACME_API_KEY`, `ACME_PORTAL_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_PRICE_INPUT_PER_MTOK_USD`, `OPENAI_PRICE_OUTPUT_PER_MTOK_USD`, `OPENAI_REAL_FIELDS_PERMITTED`, `GMAIL_ACCOUNT_ID`, `GMAIL_TOKEN_FILE`.

SQLite: the file is created on first start at `APP_DB_PATH` and pinned to its mode and planning settings. Reopening it with the same settings restores all state. Opening it in another mode is refused before any write.

## 9. Known gaps and follow-ups

**Pending on a provider or a human (labelled, not failing):**
- Gmail live send, reconcile against Gmail, reply reading, and the live manual correction (it needs a confirmed send).
- Organizer: whether real Acme fields may go to OpenAI; the real-data agent step.
- Which portal revision is authoritative (section 5).

**Not built or not verified:**
- Keyboard-only use is not yet complete for draft edit and reject, the paste form, the manual correction form and the Gmail check. The core workflow was run by keyboard (section 8).
- The receipt-installment link source is an optional normalised fixture; the supplied data has no links.
- Timed stock snapshots: the supplied stock file is date-only, so the timed cutoff applies only when a team supplies a time.
- Graphical timeline markers (the daily table carries the same information).
- The plan's exact zero-stock 10-unit numbers are not replicated. The timed-receipt rule covers the mechanism; the team should confirm whether a Monday receipt without a time counts Monday, which the end-of-day rule does not give.
- Origin matching is exact: `http://127.0.0.1:5173` and `:8000` work; `localhost` origins are refused with 403, by design.

**Behaviour the team should know:**
- Approving a draft made before a reviewed split returns 409 `allocation_changed`. This is correct: the draft was made against the earlier allocation. A fresh draft is needed.
- Milestone rows show the shipment's source status, and allocation milestones have unknown observation times.
- A booking whose ETA passes before the stock cut is excluded as overdue, even if the receipt is already in stock. The booking's quantity stays out until newer evidence sets a future ETA.

**Out of scope for the 24-hour MVP:** PDF and OCR, role views, automatic portal sync, SAP write-back.

## 10. Data handling

No authorized Acme content is committed. `acme-data/`, `.local/` (databases, portal cache, ledger), `.env`, `.venv/` and mail captures are git-ignored. Contract fixtures (`contracts/`) come from the synthetic snapshot in `tests/synthetic_acme.py`. The replay fixture replies in `contracts/replay-reply.json` are synthetic and labelled as such, including the pending scenario.

## 11. Fixes after code review

A code review of the branch against `main` found ten bugs. All ten are fixed, with regression tests in `tests/test_fixes.py` (one more is in `tests/test_real_snapshot.py`).

| # | Bug | Fix |
|---|---|---|
| 1 | A model-written draft opened a transaction inside another one (500) and would hold the write lock during the OpenAI call | The model call and its ledger writes run before the draft transaction |
| 2 | One SQLite connection was shared by concurrent request threads, so transactions could interleave | Each request opens its own connection; the refresh single-flight lock is shared across the app |
| 3 | An unexpected Gmail error left a send stuck in `sending` (500); a subject with a line break could break the message | Errors before the request are `failed`, after it `delivery_unknown`, with a final catch-all; subjects with CR or LF get 422; reconcile errors return 502 and keep `delivery_unknown` |
| 4 | Portal network errors and malformed listings returned 500 with no failed attempt recorded | They become `portal_unavailable` or `invalid_manifest`, and the attempt is recorded |
| 5 | A snapshot that loaded but could not be computed returned 500 | The failure is recorded as `invalid_source` and the prior snapshot stays active; stock and receipt times accept `HH:MM` or `HH:MM:SS` |
| 6 | A pasted reply from a different sender could become ready | The sender must match the confirmed send's recipient; a manual correction must name the recorded sender |
| 7 | Cases missing from the newest computation stayed in the queue and accepted writes | The queue shows only current cases; older cases read as `retired: true` and refuse writes with 409 |
| 8 | A receipt repeated on several rows reduced the PO balance more than once | Receipts count once per receipt and PO line; conflicting quantities withhold that line |
| 9 | A bad date or time in a preview returned 500 | Dates must be ISO dates and times `HH:MM`; bad values get 422 |
| 10 | `nextDockEta` could show an overdue or superseded booking | It is taken from credited or scheduled installments after the overdue and review rules |

After the fixes, the replay walkthrough still passes on the real snapshot, and the frontend typecheck and build pass. The contract fixtures were regenerated: they gain `retired: false`, and the reload fixture's `nextDockEta` becomes `2026-12-18T05:30:00`. Their timestamps and generated IDs changed as well.

## 12. Frontend redesign

The UI was redesigned for planners, following [FRONTEND_PLAN.md](FRONTEND_PLAN.md). Every feature, API call, approval gate and demo label is unchanged.

- **Home:** "This week at Hamburg" lists the parts that need attention first. Each has a one-sentence risk story and a small week chart. Covered parts are folded away.
- **Case page:** a plain-language headline and a "Next:" line with a button to the current step. The week board shows the stock left at the end of each day; a short day shows the word "Short", the amount and a hatched mark. A toggle switches between "With booked deliveries" and "If unconfirmed deliveries are late".
- **Four numbered steps** follow the real state of the case: ask the supplier, approve and send, supplier reply, update the forecast. Each action updates in place and moves keyboard focus to the next control. The review step frames the decision in one sentence ("Friday ends with 400 left, instead of 14,400 if the booking held or short 5,600 if it is late") above before-and-after boards.
- **Sources** open in a side panel from the numbers that cite them. Deliveries, dates, sources and history sit in collapsed sections.
- **Look and feel:** Barlow Condensed for display and Source Sans 3 for body text, both bundled through `@fontsource`. Light and dark themes; `?theme=light` or `?theme=dark` overrides the OS setting.
- **Backend:** case summaries and details gain `materialName`, the component description from master data, so the UI shows real part names. One test was added and the contract fixtures were regenerated.

The redesign went through three review rounds in the browser. Two flows broke and were fixed:
- After a reply was rejected, the demo reply picker disappeared, leaving the planner stuck.
- The slip reply's sentence contradicted itself.

Checks on the final build (replay mode, real local snapshot, Chrome at 1512×797):

| Check | Result |
|---|---|
| `npm --prefix frontend ci` from clean, `typecheck`, `build` | Pass, 0 vulnerabilities |
| `.venv/bin/python -m pytest -q` | 124 passed |
| Carton: booked, late, after the split | Friday 14,400 left; short 5,600; 400 left after Accept |
| Slip, then Reject, then Split | The slip sentence is correct. After the Reject, focus goes to the reply picker, which offers only split and pending. Accepting the split gives 400. |
| Chase again, then a pending reply | The manual correction form appears, pre-filled from the quote |
| ProRotor status conflict | Plain-language sources side by side; the saved choice shows who and when after a reload |
| Keyboard | "Go to this step" is the 4th Tab stop and "Ask the supplier" the 11th; focus is visible |
| Restart persistence | After a server restart on the same database, forecast version 2, the accepted reply and the waiting pending reply all remain |
| 390px width, light theme | No page-level horizontal scroll, checked in a 390px iframe because the browser window could not be resized; the light theme reads well |

Not checked in a browser:
- **Live-mode controls:** the paste form and Check Gmail replies show only in live mode, confirmed in code.
- **Reduced motion:** set in CSS, not exercised.


## 13. Supplier loop (branch `supplier-loop`, plan section 13)

Options → a person picks → approve & send → Reply Reader → claims with `message_span` evidence → typed update → a person accepts.

| Piece | Where | Status |
|---|---|---|
| Gmail grant: `gmail.send gmail.readonly openid email`, ID-token email must equal `--mailbox`, grant file `~/.config/2ko/gmail_grant.json` (0600), refresh 60 s before expiry | `scripts/gmail_grant.py`, `backend/gmail_grant.py`, `GmailAdapter._grant` | Live |
| Thread reader: `GmailAdapter.thread_messages`, `replies` (text/plain, CRLF → LF; spans index this text) | `backend/mail.py` | Live |
| Cases: open PO lines whose OC is later than SAP (`contracts/core/fixtures/oc-later-than-sap.json`), delayed PLT-HAM shipments | `backend/supplier_loop.py` | Live on 12 Dec data: PO 4500318980/1, SHP-2026-04249 |
| Options: 2–4, exactly one recommended, evidence ids limited to the case's evidence, email only on `email_supplier` | `generate_options`, `check_options` | Live (`gpt-5.6-luna`, effort none, Structured Outputs) |
| Draft → approve & send: one provider attempt per approved draft, stale revision refused, never retried | `choose`, `edit_draft`, `approve_send` | Live |
| Reply → claims: quote located verbatim (or whitespace-tolerant) in the reply's own text, not in our quoted mail; unlocated quote = `unverified`, never used for an update | `reply_claims`, `locate_quote` | Live |
| Typed updates: `update_po_line(confirmed_date, quantity)` checks order date, ordered and received quantity; `update_shipment(eta, status)` checks ETD and status order | `update_po_line`, `update_shipment` | Live |
| Accept: re-runs the update function, refuses if the state moved since the proposal, writes `loop_state` with the email evidence ids | `Loop.decide` | Live |
| Background Reply Reader: a daemon thread in live mode runs `Loop.tick()` every `LOOP_POLL_SECONDS` (60): reads new replies for every case with a sent email, even with no page open; `LOOP_BACKGROUND=0` turns it off; `POST /api/loop/tick` runs one pass | `Loop.tick`, `register` | Live (checked 12 Dec: no new mail, no reminder, Hwaseong already answered) |
| Reminders on silence: after `LOOP_REMINDER_HOURS` (24) with no reply to the last send, a reminder is **drafted** in the same Gmail thread (`threadId` + `In-Reply-To`), at most `LOOP_MAX_REMINDERS` (2) per case, one open draft at a time; it goes out only on a person's Approve & send | `reminder_due`, `draft_reminder` | Tested with stubs; not yet sent live |
| UI: `#/loop` list, `#/loop/<case>` with state + sources, option cards, draft editor, Approve & send (confirm shows the exact text), reply with highlighted spans, before/after card, history; checks Gmail every 60 s while a send waits | `frontend/src/LoopPage.tsx`, `loopApi.ts` | Built |

Why not `Service.review()`: it accepts proposals for W51 shortage cases and their allocations. PO 4500318980/1 is a January line outside any W51 case, so the loop keeps its own `loop_*` tables in the same database and reuses the spend ledger, the Gmail adapter and the operator guard. Merging the two accept paths is a follow-up for B and A.

### Commands

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q` | 135 passed, 8 skipped |
| `.venv/bin/python -m pytest -q tests/test_supplier_loop.py` | 20 passed (Gmail and OpenAI stubbed, synthetic CSVs; one checks the recorded live run) |
| `npm --prefix frontend run build` | Passed |
| `PORT=8010 scripts/run_loop_live.sh` | Live mode on 127.0.0.1:8010; token in `~/.config/2ko/operator_token` |

### Live run, 12 Dec

| Step | Result |
|---|---|
| Grant | `scripts/gmail_grant.py --mailbox 2koteamlio@gmail.com`; Karim signed in; scopes gmail.send, gmail.readonly, openid, email |
| Probe | Sent to 2koteamlio@gmail.com and read back: message and thread `1a269cd7c1bf6dec` |
| Options | PO 4500318980/1 (Hwaseong OC 2027-02-01 vs SAP 2027-01-25): 4 options, recommended "Ask supplier to reconcile the dates"; $0.000977 |
| Send | Karim approved the exact text in chat; sent 10:46:31 UTC to `sy.kim.hwaseong-electronics@suppliers.juliansibbing.de`, message/thread `1a269dc909ecc689`, status `sent` |
| Reply | Seo-yeon Kim, 10:50:31 UTC (4 min), message `1a269e036d26bb30`, Korean greeting + English body |
| Claims | confirmed_date 2027-02-01 and quantity 19000, both `verified`, evidence `ev:4fea8b517b29:m14-127` (`message_span`, chars 14–127: "Our order confirmation for PO 4500318980 item 00010 is 19,000 pcs ... on 1 February 2027."). The partial quantity for 25 Jan is "under review", so no claim was made for it; $0.000291 |
| Update | `update_po_line(po_line_id="4500318980/1", confirmed_date="2027-02-01", quantity=19000)`: confirmed date 2027-01-25 → 2027-02-01, warning "later than the requested date" |
| Contract | `/api/loop/cases/po_date:4500318980/1/bundle` passes `contracts/core/validate.py` |
| Cost | 3 model calls, $0.0021 in total (cost log `~/.2ko/openai_costs.jsonl`) |

