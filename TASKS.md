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
| Research: best OpenAI-based tools for extraction + source location | 🔧 | extraction-experiments | `claude/extraction-experiments-f10741` | |
| Price monitoring: cost per document / page / model, running total vs. budget | 🔧 | extraction-experiments | `claude/extraction-experiments-f10741` | |
| Experiment: models and configuration, scored on the answer key | 🔧 | extraction-experiments | `claude/extraction-experiments-f10741` | |
| Pick a winner; write the decision with its numbers | ⬜ | extraction-experiments | `claude/extraction-experiments-f10741` | after the experiments |
| Extractor: OCs → claims with quote | ⬜ | | | |
| Extractor: contracts + scans → claims with quote | ⬜ | | | |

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
| Approval card (claim, highlighted evidence, action, approve/edit/reject) | ⬜ | | | |
| `EvidenceViewer` (page + overlay, or a table row) | ⬜ | | | |
| Felix: conflicts side by side | ⬜ | | | |
| Raj: shipment timeline | ⬜ | | | |
| Clara: rule-check findings | ⬜ | | | |

## 5. Clara's rule check (later, needs 1 + 2)

| Task | Status | Who | Branch | Notes |
|---|---|---|---|---|
| Extract 3 rules from contracts / QA docs (not hardcoded) | ⬜ | | | |
| Check the rules against the data → findings as approval cards | ⬜ | | | |

## Running alongside

| Stream | Status | Who | Notes |
|---|---|---|---|
| Radar + Chaser, the carton case (plan sections 1–7) | ⬜ | Omar's plan | |
| Client liaison: Acme round two | 🔧 | client-liaison session | Questions in `Karim/clients/QUESTIONS.md` |
