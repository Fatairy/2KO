# Backend fix plan (review of `main`, 12 Dec)

Three reviews of `main` at `cdb0887`: a core code review against HACKATHON_PLAN.md §3–6 and §12–14, a review of the agent connections (Gmail MCP, OpenAI), and an end-to-end replay smoke test through the API.

**Where it stands.** After `pip install -r requirements.txt`, all 145 tests pass. The replay smoke test passed every check:
- carton Friday 14,400, short 5,600 if late, 400 after the split
- token, origin, reason and stale-version gates
- the ProRotor conflict
- restart persistence

The OpenAI key and model answer, from one probe at $0.00006. The Gmail MCP server has never been started or signed in on this machine, which is a setup step, not a code fault.

**What this plan does.** Part A lists the bugs to fix now, in order, each with a failing test first. Part B lists the missing features and open questions that need a team decision. They are not fixed here.

Reproductions: the reviewer's script (synthetic data, temp databases) gives R1–R9. Run it with `.venv/bin/python <scratchpad>/repro/repro.py` from the repo root.

## Status (12 Dec): Part A done, merged to `main`

Haiku 5.5 implemented A1–A15. An independent reviewer then checked three rounds: the reviews found an unlinked-receipt double count, data issues that were too broad, strict reply matching, and replay reply timing. All of those were fixed.

**Result:** 199 tests pass (145 before), including the real-snapshot checks. The 31 tests added in the first round all fail on the old `main`. The repro script no longer shows R1–R4, R6 or R7. The frontend typecheck and build pass, and no frontend file changed.

**Decisions taken:**
- **A3, unlinked partial receipt:** it withholds a reviewed split only when the split's remaining quantity is more than the open balance (HACKATHON_PLAN.md §3 item 4).
- **Same-day unlinked receipt:** it gives no stock credit and holds the split.
- **A11, repeated accept:** an identical retry stays idempotent.
- **A12, replay replies:** `receivedAt` is the time the reply was recorded.

**Known open issue (stopped mid-fix):**
- **The case:** an unlinked receipt dated *after* the accept, where the split still fits the remaining balance. The split stays credited. If the receipt was really installment 1, those units count twice: once in stock and once as an installment.
- **The planned fix:** pass each decision's `created_at` into `radar.compute`. Withhold the split when any unlinked receipt on the line is dated on or after the decision. A decision with no timestamp would be withheld, as the conservative default.
- **Impact:** none on the real snapshot, because the open carton line has no receipts. The replay demo is not affected either.

**Small gaps left:**
- A send that a restart leaves at `delivery_unknown` writes no audit event.
- The A4 accept-path test seeds its second proposal in SQL, because of B3.

## Part A: fix now

Work on branch `fix/backend-review-20261212`. For each item:
1. Write a failing test in the named test file.
2. Fix the code.
3. Run `.venv/bin/python -m pytest -q`. Keep it green after every item.

### High

**A1. A missing `mcp` package turns a refused send into "outcome unknown".**
- Where: `backend/mail.py:95`. `from mcp import …` sits outside the `try`. `ModuleNotFoundError` becomes `DispatchUnknown`.
- Result today:
  - The send is recorded as `delivery_unknown` and the draft is frozen.
  - Reconcile then fails with 502 every time.
  - Reply sync returns 502 `provider_error`.
  - `python -m backend.mail check` crashes.
- Fix: catch `ImportError` at the import and raise `McpUnavailable("the mcp package is not installed: run pip install -r requirements.txt")`. Then a send becomes `failed`, and a sync becomes 409 `mailbox_unavailable`.
- Tests:
  - In `tests/test_mail_mcp.py`, simulate the missing package with `monkeypatch.setitem(sys.modules, "mcp", None)` and check that send raises `McpUnavailable`, not `DispatchUnknown`.
  - Add `pytest.importorskip("mcp")` to `test_the_real_caller_reports_an_unreachable_server_as_unavailable`.

**A2. Approve & send works on a retired case or a vanished allocation (R6).**
- Where: `backend/service.py:686`. It reads the stored `detail_json` and never calls `_require_active`.
- Result today: the provider receives the email.
- Fix:
  - Before any provider call, check that the case is active and that the draft's allocation still exists in the current detail.
  - Refuse with 409 (`case_retired` or `allocation_missing`), with no send recorded and no provider call.
  - Draft creation for a vanished allocation returns 409 too, not 422 (`service.py:543`, plan line 172).
- Test: `tests/test_fixes.py`, using the fake provider. Assert zero sends.

**A3. Any receipt after a reviewed split drops the whole split (R1).**
- Where: `backend/radar.py:356-363`, `:432-436`.
- Example: the accepted split is 6,000 + 14,000, then a goods receipt of 6,000 is linked to installment 1.
  - The open balance falls to 14,000.
  - The reviewed total of 20,000 now exceeds the balance, so the allocation is excluded and the 14,000 vanishes.
- Fix:
  - A receipt linked to an installment retires (or reduces) that installment.
  - The cap compares the *remaining* reviewed installments with the open balance.
  - An unlinked partial receipt reduces the shared PO balance and withholds the affected installment quantities until evidence shows which one was fulfilled (HACKATHON_PLAN.md §3 item 4). An earlier draft of this plan said to cap them instead; §3 wins.
  - Never credit the same units twice. Gate 2 (plan line 252).
- Tests: `tests/test_radar.py`, three cases after an accepted split:
  - Linked receipt: installment 2, the 14,000, still counts once.
  - Unlinked receipt: the remaining installments are capped at the balance.
  - Stock refresh after the receipt: no double count.

### Medium

**A4. Reviews on two shipments of one PO line can credit twice the balance (R7).**
- Where: `radar.py:432-436`, `service.py:1030`. Each allocation is capped on its own.
- Fix:
  - Cap the sum of reviewed and credited quantities across all allocations of the same PO line at that line's open balance, earliest arrival first.
  - The excess allocation gets the reason "reviewed quantity exceeds the open PO balance".
  - Preview and accept use the same rule.
- Test: `tests/test_radar.py`, plus one accept-path test in `tests/test_api.py`.

**A5. A corrupt workbook or a short CSV row returns 500 and saves no failed attempt (R3).**
- Where: `service.py:451-455` catches only `SourceError`/`ValueError`. Also `import_acme.py:147`, `:339`.
- Fix:
  - The import raises `SourceError` with a clear code for an unreadable xlsx or a row with missing columns.
  - The refresh route records a `failed` attempt with `errorCode` and returns 200 with `result: failed`. The prior snapshot and cases stay as they were.
- Test: `tests/test_api.py`, one test each for the corrupt xlsx and the short row.

**A6. One blank quantity anywhere fails the whole refresh (R2).**
- Where: `import_acme.py:298`, `:317`, `:331`.
- Fix:
  - Filter rows to the configured plant before validating quantities.
  - A blank or invalid quantity on a relevant row marks only that material `unavailable` ("data missing", with a diagnostic naming file and row). Other materials still compute.
  - Rows for other plants are ignored.
- Test: `tests/test_radar.py`.

**A7. An unrelated PO row inserted at the top bumps the carton's revision (R4).**
- Where: the evidence IDs include the source row number (`radar.py:51` plus the `row` locators).
- Result today: the revision is bumped, which invalidates pending previews (plan line 152, gate 4).
- Fix:
  - Build evidence IDs and the case change signature from business keys (file plus PO/line/shipment/material/date keys), not from row position.
  - Keep the row number in the evidence *locator* for display only, and leave it out of the change signature.
- Rebuild contracts: run `.venv/bin/python tests/build_contracts.py` if contract IDs change.
- Test: `tests/test_radar.py` or `tests/test_api.py`. Insert an unrelated row at the top: no `changedCaseIds`, and the pending preview is still valid.
- Also check first: the reviewer reported that the plant-wide `asOf` in the change check (`service.py:350-356`) revises every case after a shipment update for one part. The repro (R5) did **not** reproduce it. Investigate briefly. Fix it only if you can write a failing test; otherwise leave it.

**A8. Reply extraction cannot tell which PO or shipment a reply is about.**
- Where: `chaser.py:115` schema; plan line 182.
- Fix:
  - Add `poLineId` and `shipmentId` (both nullable) to the Reply Reader's strict schema and prompt.
  - If the model returns a PO line or shipment that differs from the send's allocation, the proposal becomes `needs_review` with the reason "reply names a different PO line or shipment".
  - Replay fixtures are unchanged.
- Test: `tests/test_flows.py` or `tests/test_adapters.py`, with the fake model client. Make no real OpenAI calls in tests.

### Smaller fixes

**A9. Draft actions write no audit events.** Create, approve-send (with its outcome) and reject each append an event with actor, time, draft id and chase reference (plan line 201). Test in `tests/test_api.py`.

**A10. A proposal shows the wrong `previewId` after accept.** `service.py:1049` overwrites `preview_id` on every preview. On accept, store the preview id actually used (`service.py:1163`).

**A11. Error order when re-accepting with a stale preview.** Check the revision before checking for an existing decision (`service.py:1105` vs `:1115`), so the code is `stale_revision`. Both are 409. Update any test that expects the old code.

**A12. A replay reply is timestamped before its send.**
- Where: `service.py:776` sets `receivedAt = asOf`, which is earlier than `sentAt`.
- Fix: use the send's `sentAt` plus a fixed offset (for example, 4 minutes), so the reply follows the chase and stays deterministic.
- The fingerprint and dedupe behaviour must not change.

**A13. The draft template hard-codes "cartons" and "Hamburg".** In `chaser.py:30`, use the case's material description, falling back to the material id, and the plant name or id from the case.

**A14. The extraction tool breaks outside Karim's folder layout** (`backend/core/extraction/`).
- `__main__.py:65` and `check.py:76`: the default output path uses `root.parents[1]`. That gives an `IndexError` with `ACME_DATA_DIR=./acme-data` (after the paid run), or a write outside the repo. Default instead to `.local/derived/claims_extraction.json` under the repo root, which is ignored, and keep an explicit `--out` flag.
- `extract.py:41-50`:
  - also read the repo `.env` (`OPENAI_API_KEY`);
  - remove the hard-coded `/Users/kiko/...` fallback paths.
- Before any paid call:
  - refuse unless `OPENAI_REAL_FIELDS_PERMITTED=yes`, the same rule as the app;
  - make the `costlog` hard stop the default, with an env override.
- Make no real OpenAI calls in tests.

**A15. `requirements.txt` misses what the extractor imports.**
- Add `openai`, `pymupdf` and `jsonschema`, each pinned to the exact version now installed in `.venv` (`pip show`). If one is not installed, pick the newest release that is at least 2 weeks old.
- Document in `README.md` that `python -m backend.mail serve` needs `uv` (`uvx`).

### Done means
- Every item above has a test that failed before and passes after (except A15 and the README line).
- `.venv/bin/python -m pytest -q` is all green, and the repro script no longer shows R1, R2, R3, R4, R6 or R7.
- `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` still pass, because the API shapes are unchanged.
- No real email, no OpenAI call, no change to `acme-data/` or `.env`.

## Part B: needs a team decision (not fixed here)

| # | Gap | Why it waits | Who |
|---|---|---|---|
| B1 | §13 supplier loop (options, any-decision send, typed updates, `message_span`, reminders, background reader) is only on `supplier-loop` | It was built on the old direct-Gmail `mail.py`. `main` now uses the MCP server, and a trial merge conflicts in `mail.py` and `requirements.txt`. Someone has to pick one transport and port the loop. Plan §13's "token file and grant script" also contradicts §4's MCP transport. | Omar, Karim E (TASKS.md §7) |
| B2 | §12 data versioning: sync record, row diff, since-last-sync feed, the 11 → 12 Dec replay | Not built. Replay is pinned to one source digest (`service.py:468-472`), and `ACME_DATA_DIR` is read only at startup. | Omar (TASKS.md §6 says to check with Omar first) |
| B3 | Excluded allocations cannot be chased (`service.py:558`). On the real snapshot 55 of 56 are excluded, including ProRotor and overdue bookings. | Product rule: should a planner be able to chase an overdue or port-arrived booking? | Team |
| B4 | The status `in_delivery` in the 12 Dec data is missing from `ELIGIBLE_STATUSES`/`STATUS_RANK` (`radar.py:24-32`) | The 12 Dec files are not local, so its meaning is unverified | Whoever holds the 12 Dec data |
| B5 | Stock dated before the plan start is used up at the W51 daily rate (R8: 31,000 → 21,720) | It may be the intended elapsed-day rule (commit f4d0b89). Confirm. | Omar |
| B6 | One goods receipt document covering two PO lines counts as a quantity conflict (R9) | It is not in the real data. Is a per-line key enough? | Team |
| B7 | Pasted reply with `sendId: null` cannot be corrected; `sourceEvidenceId` ignored; day-level `demandEvidenceIds`/`receiptEvidenceIds` always empty; a new reply or conflict does not bump the case revision | Contract changes the frontend would see | Omar (C) |
| B8 | Later streams: receipt matching on batch = GR number, receipt-date disagreement, portal refresh reusing `./acme-data`, a late-to-promise flag, one OpenAI retry, stripping quoted history, all six §14 changes | Separate streams (1, 3, 5) | Per TASKS.md |
| B9 | Gmail live setup: start `python -m backend.mail serve`, sign in once with `python -m backend.mail check` | Needs a person to sign in to Google | Omar |
