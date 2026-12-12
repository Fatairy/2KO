# 2KO demo: implementation and test record

Branch: `demo/shortage-radar-20261212` (local; not pushed). `main` is unchanged at `c49491b`.

| Commit | What |
|---|---|
| `d69c6df` | Plan revision, implementation brief, repo guide and ignore rules |
| `4ce1881` | FastAPI backend, Shortage Radar engine, service, adapters, synthetic snapshot, contract fixtures, offline tests |
| `1761722` | Model-backed Reply Reader extraction, portal verification, live smoke test |
| `77d0fcd` | Snapshot evidence labelled as local; real-snapshot walkthrough; README |
| `0ac851f` | React queue, case, chase and review UI; server refuses a second open draft per allocation |

Commits made after this file was first drafted are listed in the final report, not here.

## 1. Status at a glance

| Area | Status | Evidence |
|---|---|---|
| Deterministic Shortage Radar on the authorized W51 snapshot | Working | `tests/replay_walkthrough.py`, `tests/test_real_snapshot.py` |
| Carton case: booked 14,400, delayed 5,600, split 400, slip 5,600 | Working | walkthrough steps 1 and 3 and 6 |
| ProRotor status discrepancy: queued, claim selected, supply unchanged | Working | walkthrough step 4; browser run |
| Draft, approve-send (replay simulated), reject, edit with revisions | Working | `tests/test_api.py`; browser run |
| Replay supplier reply, preview, accept, reject, audit events | Working | `tests/test_api.py`; walkthrough; browser run |
| Restart keeps decisions, audit history and forecast | Working | `test_state_survives_a_restart`; walkthrough step 5; browser reload after restart |
| React UI (queue, case, chase, review, conflicts) | Working in replay; builds | `npm --prefix frontend run build`; browser run |
| Paste a supplier reply (UI, live mode) | Working in live mode without Gmail; needs-review path verified in the browser | Section 8 |
| Portal refresh (live, authenticated listing and staged refresh) | Working against the live portal | Section 5 |
| OpenAI: Supplier Chaser draft and Reply Reader extraction | Working, live smoke passed | `tests/live_smoke.py`; Section 6 |
| Gmail: live send, reconcile, Sent lookup, reply reading | **Pending.** No OAuth grant configured | Section 7 |
| Manual correction form in the UI | **Not built.** Its only verifiable path needs a confirmed Gmail send, which is a pending gate | Section 9 |
| Check Gmail replies in the UI | **Not built**; needs the Gmail gate | Section 9 |
| Organizer criterion: real-data agent step | **Pending.** Organizer has not confirmed which real fields may leave the machine | Section 6 |

## 2. Commands run and results

All commands ran from the repository root on macOS (Python 3.13.2, Node 20.18.0, npm 10.8.2).

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q` | **70 passed** in about 1.2 s |
| `.venv/bin/python -m pytest -q tests/test_radar.py` | 24 passed |
| `.venv/bin/python -m pytest -q tests/test_api.py` | 24 passed |
| `.venv/bin/python -m pytest -q tests/test_adapters.py` | 15 passed |
| `.venv/bin/python -m pytest -q tests/test_real_snapshot.py` | 7 passed (uses ./acme-data; skipped when absent) |
| `.venv/bin/python tests/replay_walkthrough.py` | All checks passed on the real snapshot (Section 3) |
| `npm --prefix frontend ci` (after `rm -rf frontend/node_modules`) | Installed; 0 vulnerabilities |
| `npm --prefix frontend run typecheck` | Passed (`tsc --noEmit`) |
| `npm --prefix frontend run build` | Passed; `frontend/dist` built (about 190 kB JS, 58.8 kB gzip) |
| `npm --prefix frontend audit` | 0 vulnerabilities |
| `OPENAI_PRICE_INPUT_PER_MTOK_USD=0.10 OPENAI_PRICE_OUTPUT_PER_MTOK_USD=0.50 .venv/bin/python tests/live_smoke.py --confirm-spend` | **3 PASS** (Section 6) |
| Live portal listing and staged refresh into `.local/portal-live.sqlite` | Passed (Section 5) |
| Browser run in Chrome against `127.0.0.1:8000` in replay mode | Completed; restart verified; GIF exported (Section 8) |

Test counts by area: radar 24, API and workflow 24, adapters 15, real-snapshot 7.

Test files: `tests/test_radar.py`, `tests/test_api.py`, `tests/test_adapters.py`, `tests/test_real_snapshot.py`, `tests/conftest.py`, `tests/synthetic_acme.py`, `tests/build_contracts.py`, `tests/replay_walkthrough.py`, `tests/live_smoke.py`.

## 3. Observed forecast numbers (authorized local snapshot)

Source: `./acme-data`, plant PLT-HAM, planning period 14 to 18 December 2026, stock cut 11 December 23:59, forecast as-of 11 December 23:59. Figures are cartons (CMP-ECP-009).

| Scenario | Monday 14 | Tuesday 15 | Wednesday 16 | Thursday 17 | Friday 18 |
|---|---|---|---|---|---|
| Booked, working projection (opening / closing) | 51,000 / 43,680 | 43,680 / 36,360 | 36,360 / 29,040 | 29,040 / 21,720 | 21,720 / **14,400** (unmet 0) |
| Delay scenario, no booked supply (opening / closing) | 31,000 / 23,680 | 23,680 / 16,360 | 16,360 / 9,040 | 9,040 / 1,720 | 1,720 / 0 (**unmet 5,600**) |
| After approved slip to 21 December (20,000) | 31,000 / 23,680 | … | … | … | 1,720 / 0 (**unmet 5,600**) |
| After reviewed split (6,000 Friday before 06:00, 14,000 on 21 December) | 31,000 / 23,680 | … | … | 9,040 / 1,720 | 7,720 / **400** (unmet 0) |

Other cases from the same snapshot: 10 components are `clear`, with no shortage in the horizon. The queue order is shortage, conditional, unavailable, then clear.

Diagnostics kept visible: the Parts sheet lists 29,280 magnet units per day, while the BOM with the supplier-fitted exclusion gives zero standalone magnet demand (as the plan requires); three goods receipts carry no PO number and reduce no PO balance.

## 4. Acceptance checks from plan section 6

Status key: **Covered** means a named test or a walkthrough step. **Partial** means part of the check is covered. **Pending** means it needs a live gate. **Not built** means no code exists yet.

| Plan check | Status | Where |
|---|---|---|
| 1. Carton arithmetic and cutoff: Monday row (51,000 / 20,000 / 7,320 / 43,680), Friday 14,400 | Covered | `test_booked_carton_arithmetic_on_time` |
| 1. 5,600 and 5,599 before Friday 06:00 give zero and one unmet | Covered | `test_friday_cutoff_boundary_5600_and_5599` |
| 1. Date-only Friday gets no Friday credit | Covered | `test_date_only_friday_delivery_gets_no_friday_credit` |
| 1. Two active days missing 7,320 each give deficit 14,640 | Covered | `test_two_active_days_each_missing_demand_give_14640` |
| 1. Same snapshot gives the same forecast | Covered | `test_same_snapshot_gives_the_same_forecast` |
| 1. Booking past its ETA is excluded with a reason | Covered | `test_overdue_booking_is_excluded_with_reason` |
| 1. Wednesday before 06:00, Thursday shipment-only update with Sunday stock, zero-stock receipt example | Not covered | No test |
| 2. One 20,000 allocation; reviewed 6,000 + 14,000 gives Friday 400; 6,000-only leaves 14,000 unconfirmed | Covered | `test_reviewed_split_…`, `test_six_thousand_only_…` |
| 2. Identical duplicate stock lot counts once; conflicting quantities make the stock basis unavailable | Covered | `test_identical_duplicate_stock_lot_counts_once`, `test_conflicting_duplicate_stock_lot_is_unavailable` |
| 2. Missing stock row gives `unavailable` with null shortage metrics | Covered | `test_missing_current_stock_row_is_unavailable` |
| 2. Blank BOM validity is unknown and makes the case unavailable | Covered (plan §3 rule; not in the §6 list) | `test_blank_bom_validity_is_unknown_and_unavailable` |
| 2. Two eligible shipments on one PO line are both withheld (balance 20,000) | Covered | `test_two_eligible_shipments_on_one_po_line_are_both_withheld` |
| 2. A shipment naming a closed PO cannot transfer its quantity | Covered | `test_a_shipment_naming_a_closed_po_cannot_credit_supply` |
| 2. Receipt-to-installment link and post-cut receipt crediting | Not built | The link branch and receipt crediting are not implemented |
| 3. ProRotor status conflict queued with both claims; selecting a status changes no supply | Covered | `test_status_conflict_is_attached_…`, `test_selecting_a_status_claim_…`; walkthrough step 4 |
| 3. Housing port ETA with PO promise yields no dock credit | Partial | Port-only rule covered (`test_port_arrival_gives_no_dock_credit`); housing scenario not in the synthetic data |
| 3. Earlier tracker observation time turns the conflict into history; both timestamps stay traceable | Covered (rule read from an optional tracker observation column; the supplied file has none) | `test_earlier_tracker_observation_turns_the_conflict_into_history` |
| 4. Preview 6,000 and submit 5,600 with that preview returns 409 | Covered | `test_accepting_different_rows_than_previewed_returns_409` |
| 4. Identical retry returns the saved event; no second event | Covered | `test_split_preview_then_accept_moves_friday_to_400_once` |
| 4. Stale case revision refuses review | Covered | `test_a_stale_case_revision_refuses_review` |
| 4. Changed quantity without a correction fails preview | Covered | `test_preview_rejects_a_quantity_that_differs_without_a_correction` |
| 4. Paste reply stays `needs_review` without a model; model output must pass the quote check | Covered (API and extraction gate); fabricated-quote path tested only through the gate code | `test_paste_intake_needs_review_and_is_idempotent` |
| 4. A reply can attach only to a confirmed (sent) send | Covered | `test_a_reply_can_attach_only_to_a_confirmed_send` |
| 4. Reject and status selection write an event with the same projection revision | Covered | `test_rejecting_a_proposal_leaves_the_projection_revision_alone` |
| 5. Unsent edit keeps the chase prefix; approval sends once; edit after reservation gives 409 | Covered | `test_draft_carries_the_chase_prefix_and_revisions`, `test_approval_sends_once…` |
| 5. Reject is terminal; no dispatch | Covered | `test_rejected_draft_is_terminal_and_never_sends` |
| 5. Changed allocation blocks approval | Covered (live mode) | `test_a_changed_allocation_blocks_approval_until_a_fresh_draft` |
| 5. Live send without Gmail records `failed` before any provider call | Covered | `test_live_send_without_gmail_is_recorded_failed_before_dispatch` |
| 5. One provider attempt per approved draft; connection loss becomes unknown, not retried | Covered at adapter level | `test_gmail_connection_loss_after_dispatch_is_unknown_not_retried` |
| 5. Reconcile, Sent lookup, mailbox-mismatch 409, delivery_unknown on restart | Partial (adapter lookup and refusal code); not exercised end to end | Section 7 |
| 5. Replay makes no provider call | Covered | `test_replay_and_unpermitted_real_fields_never_reach_the_network` |
| 6. Reimport unchanged content gives no new events; missing source keeps the prior snapshot | Covered | `test_reimport_of_unchanged_content_is_unchanged`, `test_a_missing_required_source_keeps_the_prior_snapshot` |
| 6. Replay pinned to its first source digest; a live database cannot open in replay | Covered | `test_replay_is_pinned_to_the_first_source_digest`, `test_a_live_database_cannot_be_opened_in_replay_mode` |
| 6. Two simulated sends each get their own proposal | Covered by fingerprint design; not separately tested | `replay_reply` fingerprint includes the send ID |
| Adapters, portal: checksum mismatch retry, unavailable portal keeps local reload | Partial: client rejects checksum mismatch and redirects (tested); the fresh-listing retry in `fetch_snapshot` is not separately tested | `test_portal_checks_checksums_and_refuses_redirects` |
| Adapters, Gmail send and read: one send after approval, matched reply, dedupe, reader cannot send | Pending live gate | Section 7 |

## 5. Live portal check (authorized snapshot, run on 12 December)

One authenticated listing of `/api/v1/files` returned 408 entries with fields `bytes`, `path`, `sha256` and `url`. Every `url` points to the configured portal host. The importer now reads `bytes` and checks the host.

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

Earlier in the same session, a first extraction attempt returned dates as prose and no verbatim quote. The app's gate correctly kept that output `needs_review`. The prompt and the input were then tightened and the smoke test passed.

Spend ledger (`.local/spend-ledger.sqlite`, shared and persistent): **7 paid attempts**, **settled US$0.000756**, reserved US$0 after settlement. Ceiling US$10; attempt limit 24. The seven rows are the three smoke checks from the first run (one of which failed its check), one debug call, and the three checks from the passing run.

Organizer gate: `OPENAI_REAL_FIELDS_PERMITTED` is unset. No real Acme field, supplier name or real reply has been sent to OpenAI. The live drafts in replay use the labelled case template. The real-data agent step is pending the organizer's decision.

## 7. Gmail: pending gates

No Gmail OAuth grant is configured (`GMAIL_TOKEN_FILE`, `GMAIL_ACCOUNT_ID` unset). In live mode the send path records `failed` before any provider call, and this is tested. Reply reading is not configured; the API returns `409 mailbox_unavailable` for `replies/sync`, and paste intake remains the fallback. Reconcile and the Sent lookup exist in `mail.py`; no test exercises them yet, and they have not run against Gmail. Live send, reconcile and reply reading remain pending until a registered mailbox grants `gmail.send` and `gmail.readonly`.

## 8. Browser run and demo walkthrough

Browser run (Chrome, replay mode, real snapshot, fresh database):
1. Reload local files: 11 cases, carton conditional, 5,600 unmet on Friday 18 December.
2. Open CMP-ECP-009. Working projection and delay scenario shown side by side.
3. Draft chase: C-001 on PO 4500318981 line 1; recipient from supplier profile; "Template from case data".
4. Approve and send: recorded as "Simulated delivery", "no email left the app".
5. Simulated reply (split scenario): ready, labelled replay fixture, verbatim quote.
6. Preview: Friday closing 14,400 to 400, unmet 0. Accept: projection revision 2, scheduled 14,000 beyond the window.
7. CMP-ECP-004: status conflict (tracker in transit, observation unknown; export arrived_port 11 December 15:00). Saved export status with reason; projection stays at 1.
8. Backend restarted on the same database; reloaded UI shows carton Clear at revision 2 with Friday 400, and the saved ProRotor choice with actor and reason.

GIF of the run: `2ko-carton-and-prorotor-replay.gif` (44 frames, 1512 by 799), saved to the browser's Downloads folder.

Walkthrough for the evaluator:
```bash
APP_MODE=replay APP_DB_PATH=.local/replay.sqlite ACME_DATA_DIR=./acme-data \
  .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
The server prints a random write token to stderr; paste it when the app asks. Then press **Reload local files** and open `PLT-HAM:CMP-ECP-009:2026-W51`.

Environment variable names (values are never written to the repo): `APP_MODE`, `APP_DB_PATH`, `APP_ORIGIN`, `APP_OPERATOR_NAME`, `APP_OPERATOR_TOKEN`, `ACME_DATA_DIR`, `ACME_PLAN_FILE`, `ACME_PLANT_ID`, `ACME_PLAN_START`, `ACME_PLAN_END`, `ACME_API_KEY`, `ACME_PORTAL_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_PRICE_INPUT_PER_MTOK_USD`, `OPENAI_PRICE_OUTPUT_PER_MTOK_USD`, `OPENAI_REAL_FIELDS_PERMITTED`, `GMAIL_ACCOUNT_ID`, `GMAIL_TOKEN_FILE`.

SQLite: the file is created on first start at `APP_DB_PATH` and pinned to its mode and planning settings. Reopening the same file with the same settings restores all state. Opening it in another mode is refused before any write.

## 9. Known gaps and follow-ups

- **Not built in the UI:** the manual correction form for pending replies (the server supports it; the UI disables preview with an explanation). It cannot be verified without a confirmed Gmail send, so it waits on that gate. Check Gmail replies waits on the same gate. Graphical timeline markers are not built; the daily table carries the same information. The keyboard-only pass was not tested.
- **Built since the first draft:** the paste-reply form (live mode only; a reply attaches only to a confirmed send, and the UI offers only confirmed sends).
- **Origin matching is exact.** `http://127.0.0.1:5173` and `:8000` work; `localhost` origins are refused with 403, by design.
- **Milestone rows** show the shipment's source status, and allocation milestones have unknown observation times. The plan expects the observation time where the source provides one.
- **Approving a draft after a reviewed split returns 409 `allocation_changed`.** This is correct: the draft was made against the earlier allocation. A fresh draft is needed.
- **Not built:** the receipt-to-installment link branch and post-cut receipt crediting; the housing ETA scenario in the synthetic data.
- **Test gaps:** the Wednesday and Thursday cutoff scenarios and the zero-stock receipt example are not tested. The Wednesday case needs timed stock snapshots, which the data model does not hold (stock is date-only), and receipt crediting is not built.
- **Live gates pending:** Gmail send, reconcile, reading; the organizer's real-field decision and the real-data agent step.
- **Out of scope for the 24-hour MVP:** PDF and OCR, role views, automatic portal sync, SAP write-back.

## 10. Data handling

No authorized Acme content is committed. `acme-data/`, `.local/` (databases, portal cache, ledger), `.env`, `.venv/` and mail captures are git-ignored. Contract fixtures (`contracts/`) come from the synthetic snapshot in `tests/synthetic_acme.py`. The replay fixture replies in `contracts/replay-reply.json` are synthetic and labelled as such.
