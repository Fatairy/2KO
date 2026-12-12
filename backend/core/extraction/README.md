# Stream 1: extraction

Turns Acme's documents into `contracts/core` claims. Each claim has an exact quote and located evidence (page + box). The model says **what** the value is; a local locator says **where** it is printed. Why this setup: [`experiments/extraction/RESULTS.md`](../../../experiments/extraction/RESULTS.md).

```bash
python -I backend/core/extraction/cli.py --all              # 297 OCs + 60 scans + 6 contracts -> one bundle, then the checks
python -I backend/core/extraction/cli.py --all --cached-only  # rebuild the bundle from cache, no API calls
python -I backend/core/extraction/cli.py check              # re-run the acceptance checks on the last bundle
```

- **Output:** `.local/derived/claims_extraction.json` under the repo root (or `--out`) (`{evidence: [...], claims: [...]}`). It's git-ignored because it holds Acme values.
- **Needs:** Python 3.12, `pymupdf openai ocrmac pillow jsonschema` (Apple Vision OCR, so macOS).
- **Data:** read from `ACME_DATA_DIR`, default `Karim/data/raw/acme-data`.
- **Key:** `OPENAI_API_KEY`, or `OPEN_AI_API_KEY` in `Karim/.env`.

| File | What |
|---|---|
| [`extract.py`](extract.py) | Prompts, schemas, the model call (cached), the quote–value check, mapping to `Claim` |
| [`locator.py`](locator.py) | Quote → page + box. Interim until stream 2's tracing index; same contract, swap it one for one |
| [`check.py`](check.py) | Acceptance: schema, the 3 located fixtures, Felix's 3 later-date OC lines |
| [`cli.py`](cli.py), [`__main__.py`](__main__.py) | Command line |
| [`../costlog.py`](../costlog.py) | Every OpenAI call is logged with tokens and dollars against the budget |

## Last full run (12 Dec)

Run: `--all`, 363 files, 145 s, **$0.14**.
- **Output:** 1,747 claims and 1,746 evidence boxes: 1,744 verified, 1 superseded (the crossed-out 80,000), 2 unverified.
- **Accuracy** against the experiment's answer key: 1,569/1,569 OC values, 68/68 scan quantities, and 16/16 image-only contract values are right.
- **`check.py`:** all OK. The schema validates, the 4 located fixtures come back with IoU 1.00, and exactly the 3 later-date OC lines appear.
- **The 2 unverified claims are real catches:**
  - On DN-260906-645 the model read the PO as `45000318906` (an extra 0). That value isn't on the page, so it can't be located; the note says `4500318906`.
  - A ProRotor contract line says the magnet price is "included in CMP-ECP-004". The model wrote 0, and the quote check flagged it.
- **Rebuild:** `--cached-only` rebuilds the bundle in 4 s for $0.

## Settings (the experiment's winner)

| | Value |
|---|---|
| Model | `gpt-5.6-luna`, `reasoning: {effort: "none"}` (`TWOKO_EXTRACT_MODEL`, `TWOKO_EXTRACT_EFFORT`) |
| Output | Structured Outputs, strict JSON schema; every value comes as `{value, quote}` |
| Input | OCs and text contracts: the PyMuPDF text. Scans and image-only contracts: the page image, `detail: "high"` |
| Prompt | `s1-v2`: number formats ("148.000" = 148000) and "quantity column, not package count". Bump `PROMPT_VERSION` after any prompt or schema change: it invalidates the cache |
| Cache | `~/.2ko/cache/extraction/<sha256>_<model>_<prompt>.json`; OCR in `~/.2ko/cache/ocr/` (`TWOKO_CACHE`) |
| Cost | ~$0.19 for every document once, then $0 |

## What comes out

| Document | Subject | Claims (`id`) |
|---|---|---|
| Order confirmation | `po_line` `4500318980/1` (item 00010 = line 1) | `clm:po_line:<po>/<n>:quantity:oc`, `…:unit_price:oc`, `…:date:oc` (milestone `confirmed`) |
| Delivery-note scan | `delivery_note` `WZ-261208-286` | `clm:delivery_note:<dn>:po_number`; `…:quantity` (with `:<material>` when a note has several lines); a correction gives `…:quantity:handwritten` (verified) + `…:quantity:printed` (`superseded`) |
| Contract | `contract` `SUP-0019:SUP-0019_Supply_Agreement_2018.pdf` | `clm:contract:<id>:contract_no`, `valid_from`, `valid_until`, `incoterm`, `payment_terms`, `currency`, `unit_price[<material>]` |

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

- Not extracted yet:
  - The Polish shutdown notice, the context docs, the inspection report and the price-list XLSX files. Those are tables and should become row claims, deterministically.
  - Drawing revisions in OCs ("rev. B") for Clara's rule check.
- Apple Vision OCR is macOS only. Off a Mac, `locator.ocr_lines` needs another engine.
- Accuracy is measured in the experiments; this code is the same configuration. Spot-check after any prompt or model change with `experiments/extraction/x.sh`.
