# Stream 1: extraction

Turns Acme's documents into `contracts/core` claims. Each claim has an exact quote and located evidence (page + box). The model says **what** the value is; a local locator says **where** it is printed. Why this setup: [`experiments/extraction/RESULTS.md`](../../../experiments/extraction/RESULTS.md).

```bash
python -I backend/core/extraction/cli.py --all              # 377 documents -> one bundle, then the checks
python -I backend/core/extraction/cli.py --all --cached-only  # rebuild the bundle from cache, no API calls
python -I backend/core/extraction/cli.py check              # re-run the acceptance checks on the last bundle
python -I backend/core/extraction/cli.py completeness       # recall of Acme's facts on the labelled set + page coverage audit
```

- **Output:** `.local/derived/claims_extraction.json` under the repo root (or `--out`) (`{evidence: [...], claims: [...]}`). It's git-ignored because it holds Acme values.
- **Needs:** Python 3.12, `pymupdf openai ocrmac pillow jsonschema` (Apple Vision OCR, so macOS).
- **Data:** read from `ACME_DATA_DIR`, default `Karim/data/raw/acme-data`.
- **Key:** `OPENAI_API_KEY`, or `OPEN_AI_API_KEY` in `Karim/.env`.

| File | What |
|---|---|
| [`extract.py`](extract.py) | Prompts, schemas, the model call (cached), the quote–value check, mapping to `Claim` |
| [`locator.py`](locator.py) | Quote → page + box. Interim until stream 2's tracing index; same contract, swap it one for one |
| [`check.py`](check.py) | Acceptance: schema, the located fixtures, Felix's 3 later-date OC lines, completeness ≥ 95% with nothing invented |
| [`completeness.py`](completeness.py) | Acme's fact lists per document type, recall on a hand-labelled set, coverage audit of printed numbers |
| [`cli.py`](cli.py), [`__main__.py`](__main__.py) | Command line |
| [`../costlog.py`](../costlog.py) | Every OpenAI call is logged with tokens and dollars against the budget |

## Last full run (12 Dec, prompt s1-v4)

Run: `--all`, 377 files, 143 s, **$0.22**. 5,110 claims and 4,250 evidence boxes: 5,062 verified, 1 superseded (the crossed-out 80,000), 47 unverified for a person to check.
- **Accuracy** on the experiment's answer key is unchanged: 1,569/1,569 OC values, 68/68 scan quantities, 16/16 image-only contract values.
- **Completeness** on 29 hand-labelled documents of every kind: 332/335 facts found (99.1%), 0 invented. Before the facts schema (s1-v2) it was 96/335 (29%). Details below.
- **`check.py`:** all OK.
- **Unverified is where the model is wrong**, and the checks catch it:
  - a PO read with an extra 0 (`45000318950`);
  - "Nordhay" for the carrier Nordhav;
  - the magnet "included in CMP-ECP-004" written as a price;
  - handwriting the OCR only matches approximately (box shown, a person confirms).

## Completeness

Acme's people listed the facts they need per document type (replies of 12 Dec in `Karim/clients/<person>.md`: Felix and Nils for OCs, Raj for delivery notes, Clara for quality documents, Maren for contracts). `completeness.py` tests three things:
1. **Each fact has a claim field.** Not covered:
   - the supplier number (not printed on OCs);
   - the unit (OCs have no unit column);
   - split deliveries (derived from the lines, not read);
   - conditional-release dates (no release document in the data).
2. **Recall on a labelled set.** I read 29 documents and labelled every needed fact: 7 OCs, 8 scans, 7 contracts, 3 notices, the ECN, the inspection report and 2 shipping papers, 335 facts in all. 8 "absent" labels mark facts a page doesn't state (an empty signature line, no stamp, no PO): claiming one counts as invented. The labels are in `experiments/extraction/completeness_labels.json`, git-ignored because they hold Acme values.
3. **Coverage audit.** It lists every printed number or code that no claim covers, grouped by line pattern. It needs no labels; run it after each import and a new template shows up. What's left uncovered is the item numbers and DN numbers (they are the claim's subject), plus addresses, phone numbers and descriptions.

| Labelled set | s1-v2 (fixed fields) | s1-v4 (fields + facts) |
|---|---|---|
| OC | 28/74 | 74/74 |
| Delivery-note scan | 17/89 | 86/89 (3 wrong values, flagged unverified) |
| Contract | 51/114 | 114/114 |
| Notice, quality, shipping | 0/58 | 58/58 |
| **All** | **96/335 (29%)** | **332/335 (99.1%), 0 invented** |

Checked over the whole bundle, not only the labelled set:
- **Boise footnote:** 56/56 OCs with "EXW … DDP is not agreed" have a `delivery_terms_note` claim, and none without it do.
- **Drawing revision:** 69/69 OCs that print one have the right `drawing_revision`.
- **RECEIVED stamp:** 23/23 stamps have a `received_date` claim, and all 23 dates are right. The stamp prints day.month.year; the model read one as US month/day, so a dotted date is now taken from the quote.

The labels were made by me, not by Acme. Each person was asked to confirm the facts on one document, and nobody has done that yet.

## Settings (the experiment's winner)

| | Value |
|---|---|
| Model | `gpt-5.6-luna`, `reasoning: {effort: "none"}` (`TWOKO_EXTRACT_MODEL`, `TWOKO_EXTRACT_EFFORT`) |
| Output | Structured Outputs, strict JSON schema; every value comes as `{value, quote}` |
| Input | OCs and text contracts: the PyMuPDF text. Scans and image-only contracts: the page image, `detail: "high"` |
| Prompt | `s1-v4`: number formats ("148.000" = 148000), "quantity column, not package count", and a `facts` list with a topic per document kind (`TOPICS` in extract.py, from Acme's fact lists). Bump `PROMPT_VERSION` after any prompt or schema change: it invalidates the cache |
| Cache | `~/.2ko/cache/extraction/<sha256>_<model>_<prompt>.json`; OCR in `~/.2ko/cache/ocr/` (`TWOKO_CACHE`) |
| Cost | ~$0.22 for every document once, then $0 |

## What comes out

| Document | Subject | Claims (`field`) |
|---|---|---|
| Order confirmation (`OA*.pdf`) | `po_line` `4500318980/1` (item 00010 = line 1) | `quantity`, `unit_price`, `date` (milestone `confirmed`), `material` as printed; header `order_date`, `incoterm`, `payment_terms` on every line; notes: `drawing_revision`, `delivery_terms_note`, `price_note`, `included_parts`, `shipment`, `quality_status`, `capacity_qualification` |
| Delivery-note scan | `delivery_note` `WZ-261208-286` | `po_number`, `quantity` (with `:<material>` when a note has several lines; a correction gives `:handwritten` + `:printed` superseded), `material`, `note_date`, `received_date` (milestone `received`, from Acme's stamp), `carrier`, `vehicle_ref`, `packages`, `gross_weight`, `unit`, `signed_by`, `remarks`, `supplier` |
| Contract | `contract` `SUP-0019:SUP-0019_Supply_Agreement_2018.pdf` | `contract_no`, `valid_from`, `valid_until`, `incoterm`, `payment_terms`, `currency`, `unit_price[<part>]`, `moq[<part>]`, `lead_time_days[<part>]`; clauses: `price_adjustment`, `delay_damages`, `liability`, `termination`, `renewal`, `volume_commitment`, `change_control`, `drawing_rule`, `holiday_shutdown`, `rush_orders`, `quality_requirement`, `sub_suppliers`, `part_number_xref`, `waiver`, … |
| Supplier notice | `supplier` `SUP-0019` | `notice_date`, `effective_from`, `respond_by`, `old_/new_unit_price[<part>]`, `old_/new_lead_time_days[<part>]`, `downtime_from/until[<line>]`, `capacity_during`, `applies_to_confirmed_orders`, `reason` |
| Quality document (ECN, inspection report) | `material` `CMP-ECP-003`, or `goods_receipt` `5000413585` | `doc_number`, `released_date`, `effective_date`, `drawing_revision_old/new`, `use_up_rule`, `supplier_confirmation`, `po_number`, `lot_size`, `sample_size`, `defective`, `inspection_result`, `decision`, `signed_by` |
| Packing list, shipping advice (filed with the OCs) | `shipment` `NHMU7718206` | `transport_id`, `po_number`, `quantity[<part>]`, `material`, `carrier`, `route`, `dispatch_date`, `dock_eta`, `packages`, `gross_weight`, `drawing_revision`, `balance` |

Clause and note claims carry a short value and the exact sentence as `quote`. Their check is that every number and date in the value appears in the quote and at least half its words do.

These follow the fixtures in `contracts/core/fixtures/`. The scan claims reproduce the fixture ids and boxes for the WZ 8,000 / 80,000 and the SN 24,000 exactly.

**`verification`:**
- `verified`: the quote (or value) was located in the source, and the value can be read from its quote.
- `superseded`: a printed number crossed out on the note.
- `unverified`: not found, the value doesn't match its quote, or the OC item number wasn't read. `meaning` says why; a person checks it.

The extractor never sets `disputed`; stream 3 does that when it opens a conflict.

**`extractedBy`:** `{method: "llm", model, promptVersion: "s1-v2", costUsd}`. The cost is the document's cost split evenly over its claims.

## For the other streams

- **Stream 2 (tracing):** `locator.locate(path, quote, value, anchor)` returns `{page, bbox, text, method, ocr_conf, how}`. If your index answers the same call, replace this file. Keep two fixes, measured in RESULTS.md:
  - OCR in the document's own script first.
  - Whole-number tokens.
- **Stream 3 (conflicts):** compare `clm:po_line:*:date:oc` (confirmed) with SAP's promised date. `check.py` does exactly that and finds the 3 answer-key lines. SAP's GR of 80,000 on WZ-261208-286 conflicts with the handwritten 8,000.
- **Stream 4 (dashboard):** each claim's `evidenceIds` point to page boxes. Render `bbox` as a percentage overlay on the page image or the PDF.js canvas.

## Limits

- **Not extracted:** the context docs other than the ECN (approval policy, org chart, memo, weekly plan) and the XLSX price lists. Those are tables and should become row claims deterministically.
- **The labelled set is small** (29 documents) and I labelled it myself. Treat 99% as "nothing systematic is missing" rather than a precise rate, and add a document to `completeness_labels.json` when a new template arrives.
- **The topic lists come from Acme's replies.** A fact type nobody named lands in `other_note` / `other_term` / `other`, or is missed. The coverage audit is the safety net.
- **Apple Vision OCR is macOS only.** Off a Mac, `locator.ocr_lines` needs another engine.
