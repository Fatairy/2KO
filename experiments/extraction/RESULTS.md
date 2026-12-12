# Stream 1: how we turn Acme's documents into claims with a quote and a located source

**Decision.** Use `gpt-5.6-luna` with Structured Outputs and `reasoning: {effort: "none"}`. The model returns `value` and the **verbatim `quote`**, never a box. OCs go in as PyMuPDF text; scans and image-only contracts go in as the page image at `detail: "high"`, with prompt v2. The local locator then turns the quote into a box: the PyMuPDF text layer, or Apple Vision OCR with the document's own script first (locator v2). Last, a local check that the value can be read from its own quote.

| On our real files, with the winner | Value accuracy | Quote found verbatim | Box correct (IoU ≥ 0.5) | Cost (list price) |
|---|---|---|---|---|
| **All 297 OCs** (523 lines, KO/ZH/PL/EN) | **99.9%** (1,566/1,569 values; the other 3 are one line with no item number, see below) | 100% | 100% | $0.00044 per OC |
| **60 delivery-note scans** (68 lines, stamps, handwriting, crossed-out numbers) | **100%**, twice (default effort and `none`) | 100% | 100% | $0.0008 per scan |
| **2 image-only contracts** (6 pages, 20 terms) | **100%**, three runs | 100% | 100% | $0.002 per contract |
| The 3 hand-checked scans: 8,000 (not the crossed-out 80,000), 24,000 under the stamp, 3,762 | 3/3 | ✔ | ✔ (same evidence ids and boxes as `contracts/core/fixtures/located-examples.json`) | |
| Felix's later-date OC lines (answer key: **3**, not 14) | 3/3 found, 0 false | | | |

**Extracting every document we have costs about $0.19 at list price.** That's 297 OCs $0.13 + 60 scans $0.05 + 6 contract pages $0.004 + ~8 other text PDFs ~$0.01, or ~$0.10 through the Batch API. The whole experiment programme, 1,622 calls, cost **$1.49** of the $5 allowance.

## How it was scored

- **Answer key** ([`answer_key.py`](answer_key.py), git-ignored output, regenerated from local data):
  - OCs: all 523 lines parsed deterministically from the PyMuPDF text layer and joined to SAP on PO + `po_line` (item 000N0 = line N). This gives exactly **3** lines that confirm a later date than SAP's `promised_date` (4500318980/1, 4500318726/1, 4500318822/1). That matches `contracts/core/fixtures/oc-later-than-sap.json`. The earlier "14" joined on material, but POs repeat a material across lines. Eleven of those 14 POs are in the test sample on purpose, as traps.
  - Scans: every GR line in `goods_receipts.csv`, keyed by the delivery-note number in the file name (60 scans, 68 lines). One hand-checked override: SAP says 80,000 was received on WZ-261208-286, but the handwritten 8,000 counts.
  - Contracts: the Dongguan and Karton Nowak terms, read by eye from the OCR (contract no., start, end, Incoterm, payment, currency, 4 Annex A prices each).
- **Metrics** ([`run.py`](run.py)):
  - *Value accuracy:* the extracted value equals the key.
  - *Quote found verbatim:* the model's quote is found in the source, or the cited line id exists.
  - *Box IoU ≥ 0.5:* the located box against the box of the true value. The reference box comes from the same text layer or OCR, inside the item's row.
  - *Wrong values caught:* how many wrong values the quote check flags with no answer key.
  - Seconds and dollars per page come from the cost log.
- **OC sample:** 19 files. That's the 3 real later-date lines, 11 multi-line traps, plus ProRotor (ZH) and Pune. The winner was then run on all 297.

## Comparison (all runs)

`quote` = value + verbatim quote → local locator (our baseline from `Karim/research/source_highlighting.md`). `ids` = the model gets numbered layout/OCR lines and cites a line id. `pdf` = the PDF sent as `input_file` (OpenAI adds the page image). `ocrtext` = OCR text only, no image. v2 = prompt with number-format and column hints. Scan rows ending in "errors 3" are the first runs, where the 3 no-PO scans crashed the scorer; their paid predictions were lost. The rep2 and `none` runs cover all 60.

| Set | Model | Variant | Detail / prompt | Value acc. | Quote found verbatim | Box IoU≥0.5 | Correct + boxed | Wrong values caught by quote check | Acc. of auto-accepted | Hand-checked 3 | Late flags (3) | $/page | s/doc | tok in/doc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| oc | gpt-4.1-mini | quote | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00049 | 3.58 | 509 |
| oc | gpt-5.4-mini | quote | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00121 | 1.82 | 507 |
| oc | gpt-5.4-nano | ids | high | 98.4% | 99% | 98% | 98.0% | 1/3 | 98.7% |  | 3/3 found, 0 false | $0.00038 | 1.97 | 731 |
| oc | gpt-5.4-nano | pdf | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00034 | 2.58 | 538 |
| oc | gpt-5.4-nano | quote | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00034 | 2.08 | 507 |
| oc | gpt-5.4-nano | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00035 | 2.18 | 588 |
| oc | gpt-5.6-luna | pdf | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00047 | 4.03 | 543 |
| oc | gpt-5.6-luna | quote | high | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00044 | 3.13 | 507 |
| oc | gpt-5.6-luna | quote | high/none/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00034 | 2.36 | 588 |
| oc | gpt-5.6-luna | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  | 3/3 found, 0 false | $0.00043 | 2.89 | 588 |
| oc | **gpt-5.6-luna** | **quote** | **high/v2, all 297 OCs** | **99.9%** | 100% | 100% | 99.9% | 3/3 | 100.0% |  | 3/3 found, 0 false | $0.00044 | 3.04 | 572 |
| oc | gpt-5.6-luna | quote | high/v2, all 297, without code cleanup | 98.9% | 100% | 100% | 99.6% | 9/9 | 100.0% |  | 3/3 found, 0 false | $0.00044 | 3.04 | 572 |
| scan | gpt-4.1-mini | quote | high (prompt v1) | 79.3% | 100% | 98% | 79.3% | 0/37 | 79.3% | 3/3 |  | $0.00123 | 3.64 | 2731 |
| scan | gpt-4.1-mini | quote | high/v2 | 96.1% | 100% | 100% | 96.1% | 0/7 | 96.1% | 3/3 |  | $0.00126 | 3.58 | 2812 |
| scan | gpt-5.4-mini | ids | high/v2 | 93.3% | 90% | 98% | 89.4% | 0/12 | 99.4% | 3/3 |  | $0.00251 | 2.53 | 3741 |
| scan | gpt-5.4-mini | quote | high/v2 | 96.1% | 100% | 100% | 96.1% | 0/7 | 96.1% | 3/3 |  | $0.00247 | 1.96 | 3399 |
| scan | gpt-5.4-nano | ids | high/v2 | 82.7% | 87% | 90% | 79.9% | 8/31 | 92.3% | 2/3 |  | $0.00073 | 2.12 | 3741 |
| scan | gpt-5.4-nano | ocrtext | v2 (no image) | 82.7% | 63% | 83% | 81.0% | 15/31 | 92.5% | 2/3 |  | $0.00028 | 2.21 | 600 |
| scan | gpt-5.4-nano | quote | high (prompt v1) | 59.2% | 85% | 77% | 58.1% | 7/73 | 62.7% | 0/3 |  | $0.00070 | 2.32 | 3318 |
| scan | gpt-5.4-nano | quote | high/v2 | 72.6% | 86% | 83% | 72.6% | 10/49 | 78.3% | 2/3 |  | $0.00081 | 3.94 | 3399 |
| scan | gpt-5.4-nano | quote | low/v2 | 87.2% | 82% | 88% | 86.0% | 4/23 | 89.7% | 3/3 |  | $0.00089 | 2.63 | 3958 |
| scan | gpt-5.4-nano | quote | original/v2 | 85.5% | 84% | 89% | 84.4% | 7/26 | 89.9% | 2/3 |  | $0.00111 | 2.56 | 5043 |
| scan | gpt-5.6-luna | ids | high/v2 | 99.4% | 96% | 98% | 95.5% | 0/1 | 99.4% | 3/3 |  | $0.00074 | 3.33 | 3741 |
| scan | gpt-5.6-luna | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% | 3/3 |  | $0.00064 | 3.11 | 3399 |
| scan | gpt-5.6-luna | quote | high/v2, **old locator** (v1) | 100.0% | 96% | 100% | 93.8% | 0/0 | 100.0% | 3/3 |  | $0.00064 | 3.11 | 3399 |
| scan | gpt-5.6-luna | quote | high/v2 repeat (prompt cache hit) | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% | 3/3 |  | $0.00028 | 3.1 | 3399 |
| scan | **gpt-5.6-luna** | **quote** | **high/none/v2 (winner)** | **100.0%** | 100% | 100% | 100.0% | 0/0 | 100.0% | 3/3 |  | $0.00080 | 2.54 | 3399 |
| contract | gpt-4.1-mini | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00116 | 6.55 | 7680 |
| contract | gpt-5.4-mini | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00241 | 3.69 | 8246 |
| contract | gpt-5.4-nano | ids | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00072 | 4.55 | 9418 |
| contract | gpt-5.4-nano | ocrtext | v2 (no image) | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00025 | 3.37 | 1304 |
| contract | gpt-5.4-nano | quote | high/v2 | 95.0% | 100% | 100% | 95.0% | 1/1 | 100.0% |  |  | $0.00066 | 3.93 | 8246 |
| contract | gpt-5.6-luna | ids | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00074 | 6.33 | 9418 |
| contract | gpt-5.6-luna | ocrtext | v2 (no image) | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00023 | 3.9 | 1304 |
| contract | gpt-5.6-luna | quote | high/v2 | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00072 | 6.38 | 8246 |
| contract | **gpt-5.6-luna** | **quote** | **high/none/v2 (winner)** | 100.0% | 100% | 100% | 100.0% | 0/0 | 100.0% |  |  | $0.00064 | 4.32 | 8246 |

Regenerate with `python -I report.py`. Every run's predictions are in `out/<tag>.jsonl`, git-ignored because they contain Acme values.

## What we learned

1. **The OCs are easy; the scans pick the model.** Every model reads OC text perfectly, so price is the only difference there. On scans, `gpt-5.4-nano` drops to 59–87% (European "148.000" read as 148, package count 件数 taken as quantity, missed lines). `gpt-4.1-mini` and `gpt-5.4-mini` reach 96%. **`gpt-5.6-luna` is the only one at 100%**, and it's cheaper than both. `gpt-4.1-mini`, our earlier baseline, shuts down on 14 Jan 2027 anyway.
2. **Prompt v2 matters more than image detail.** Two sentences, on thousands separators and on "quantity column, not package count", lifted 4.1-mini from 79% to 96% on scans. On nano, `low` detail (87%) beat `high` (73%) and `original` (86%): it's not a resolution problem.
3. **Quote + local locator beats line-id citation.** Giving the model numbered OCR lines and asking for a line id costs about 10% more tokens. It was never more accurate, and it fails when the model cites a neighbouring line. The baseline idea holds: the model says WHAT, the locator says WHERE.
4. **The locator needed two fixes to reach 100% on scans** (details for stream 2 in the shared notes file `extraction-experiments.md`):
   - **OCR the document's own script first.** DN → `ko-KR`, SN → `zh-Hans`, WZ → `pl-PL`, each followed by `en-US`. With one mixed list, Apple Vision fused the Korean label with the PO ("발주번호: 4500318891" became `14500318891`).
   - **Whole-number tokens** that only join 3-digit groups.
   Without the fixes, luna's correct-and-boxed rate is 93.8%; with them it's 100%. A third fix: after locating a long quote, narrow the box to the value inside it. Without that, contract boxes hit only 45%.
5. **The quote–value check is a free safety net.** A value must be readable from its own quote. It caught nano writing 6.9 for the quote "6.0900 CNY". On the 297-OC run it flagged all 9 wrong values (3/3 after code cleanup), and it never flagged a correct one. Its blind spot is "148.000" → 148, because the quote really can be read that way; prompt v2 covers that case. Any claim that fails the check stays `unverified` and goes to a person.
6. **Code fields need deterministic cleanup.** Luna sometimes writes "CMP-ECP-005 — Pump Housing" or "00010 – Impeller" in code fields. A regex keeps only the code. Values are never touched. One OC line came back with the description in `item`. Its values were right, but it can't be joined to a PO line, so its 3 claims stay `unverified` with a note.
7. **`reasoning: none` is the right setting.** Luna reasons ~70–100 tokens per call by default. With `none` it is just as accurate on all three sets and ~20% faster, and it costs less per OC ($0.00034 vs $0.00044).
8. **OpenAI caches repeated prompts.** A re-run of the same scans was billed 31% of the list price (100% cached input). Re-processing is cheap, but cache by file hash anyway.
9. **Data findings for stream 3:**
   - 3 scans have no PO in SAP: GRs booked to "consumables", the caps case.
   - SAP's 80,000 received on WZ-261208-286 is wrong (handwritten 8,000).

## The recommended pipeline (what `backend/core/extraction/` should do)

```
file ──hash──► cached? ─yes─► claims
                 │no
   text PDF ─► PyMuPDF text ─┐                     ┌─► locate quote (PyMuPDF / Apple Vision, script-first OCR, v2 numbers)
   scan / image-only PDF ─► page image (detail high)┴► gpt-5.6-luna, effort none, Structured Outputs {value, quote}
                                                    └─► clean codes ─► quote–value check ─► Claim (contracts/core)
   verified = located + consistent · superseded = crossed-out printed number · unverified = not found / inconsistent → a person
```

- Call through `costlog.tracked(...)` so every call is logged.
- Run it once per file at import; cache by sha256.
- [`to_claims.py`](to_claims.py) already writes `contracts/core` bundles. All three winner bundles pass `contracts/core/validate.py`:
  - 297 OCs → 1,569 claims (1,566 verified)
  - 60 scans → 69 claims, including the `superseded` 80,000
  - 2 contracts → 20 claims
- The scan claims reproduce the stream-0 fixture's evidence ids for the WZ 8,000 and 80,000 boxes exactly.

## Cost monitoring

- [`backend/core/costlog.py`](../../backend/core/costlog.py) is the logger for the whole project:
  - Wrap any call: `costlog.tracked(client.responses.create, file=..., task=..., **kwargs)`.
  - Each call appends model, tokens in / cached / out / reasoning, dollars, seconds, file, and the running total against the budget. The budget is `TWOKO_BUDGET_USD`, default $50, with a warning at 80% and an optional hard stop via `TWOKO_HARD_STOP=1`.
  - The log is `~/.2ko/openai_costs.jsonl`, one per Mac and shared by every worktree.
  - `python -I costlog.py` prints the totals by model and task.
- Prices live in one place, [`backend/core/openai_prices.json`](../../backend/core/openai_prices.json). They were verified on 12 Dec 2026 at developers.openai.com/api/docs/pricing; re-check them there before trusting the dollars.

| Model (per 1M tokens) | Input | Cached | Output | Note |
|---|---|---|---|---|
| **gpt-5.6-luna** | $0.20 | $0.02 | $1.20 | winner |
| gpt-5.4-nano | $0.20 | $0.02 | $1.25 | |
| gpt-5.4-mini | $0.75 | $0.075 | $4.50 | |
| gpt-4.1-mini | $0.40 | $0.10 | $1.60 | shuts down 2027-01-14 |
| gpt-6-luna | $0.10 | $0.01 | $0.50 | cheaper, but **not available to our key** |

- **Image tokens.** A 1654×2339 scan at `high` is 2,500 patches × 1.2 ≈ 3,000 tokens on the 5.4/5.6 models. `original` costs ~5,000.
- **Batch API** is half price, for bulk re-imports.

## Research: tools for extraction + source location (12 Dec 2026)

| Tool | Gives | Scans / KO-ZH-PL | Data leaves to | Verdict |
|---|---|---|---|---|
| OpenAI Responses + Structured Outputs | values + any field we ask for (quote) | yes (vision) | OpenAI | **used** |
| OpenAI PDF `input_file` | text + page image to the model; no boxes | yes | OpenAI | tested: same accuracy as text for OCs, slower; no gain |
| OpenAI `file_search` citations | `file_citation` = file id + one output index: **no page, no offset, no quote** | | OpenAI | useless for grounding |
| OpenAI vision boxes | coordinates | | OpenAI | wrong (IoU 0.00, earlier test); OpenAI's own docs warn about it |
| Google LangExtract (+OpenAI) | char offsets of each extraction in the text you give it | text only (needs OCR first) | OpenAI | not tested: same as our quote→locator for text, nothing for images; its calls would bypass our cost log |
| Instructor (citation validator) | re-ask when the quote isn't in the source | | OpenAI | the pattern is in our pipeline (quote–value check + locate) |
| Docling (IBM, local) | layout + provenance boxes; OCR via ocrmac / EasyOCR | yes | nobody | not tested: on macOS its OCR is the same Apple Vision we use; worth a look for tables off-Mac |
| PyMuPDF4LLM / LiteParse / Marker / MinerU / Unstructured (local) | layout, word/line boxes | partly (Tesseract / Surya / Paddle) | nobody | not needed: PyMuPDF + Apple Vision already give exact boxes |
| LlamaExtract, Reducto, Landing AI ADE, Unstract LLMWhisperer, Azure DI, Google Document AI | values + page + boxes per field | yes | **third parties** | **not used**: Acme data may only go to OpenAI. Needs Karim's yes. Azure/Google are the production option off-Mac |

## Completeness (12 Dec, after the experiments)

The runs above score only the fields we asked for, and those are complete: 523/523 OC lines and 68/68 scan lines, with no invented lines. They don't show whether we extract every fact Acme's people need. We asked them (Felix, Nils, Raj, Clara, Maren; replies in `Karim/clients/`), labelled 29 documents of every kind by reading them (335 facts, plus 8 facts the page doesn't state), and measured.

| | Fixed fields only (s1-v2) | Fields + `facts` list by topic (s1-v4) |
|---|---|---|
| Labelled facts found | 96/335 (29%) | 332/335 (99.1%) |
| Invented (claimed but not on the page) | 0/8 | 0/8 |
| OC, scan, contract values on the answer key | 100% | 100% (no regression) |
| Cost for every document once | $0.14 | $0.22 |

The 3 misses are model misreads (a PO with an extra 0; "Nordhay" for Nordhav, twice). Each is flagged unverified for a person. Over the whole bundle:
- all 56 Boise EXW/DDP footnotes are claims;
- all 69 drawing revisions are claims;
- all 23 RECEIVED stamps are claims, with correct dates once a dotted date is read as day.month.year.

Method, the per-type table and the coverage audit: [`backend/core/extraction/README.md`](../../backend/core/extraction/README.md#completeness). Run `python -I backend/core/extraction/cli.py completeness`.

## Not tested, and limits

- **`gpt-6-luna`** (half luna's price) isn't available to our key. Re-run `matrix.sh` with it when it is.
- The **Batch API** and **Flex** weren't tried; their prices come from the pricing page.
- **Scans as `input_file`**, and OCs sent as images only (no text), weren't tried. The OC text already scores 100%.
- **Schema variants** were limited to quote vs line id, and prompt v1 vs v2. We didn't try one claim per call or a JSON `pattern` on code fields.
- **Image detail** was compared on nano only. Luna wasn't tried at `low`, which may be cheaper.
- **Other documents** have no answer key: the 4 text contracts, the Polish notice, the context docs and the inspection report. Their cost is in the estimate; their accuracy wasn't measured.
- **Answer-key limits:**
  - The scan key is SAP's GR quantity. Where SAP and the paper disagree, only WZ-261208-286 was checked by eye.
  - The contract key was read by eye from OCR.
  - Each set was run 1–3 times. Nano varies between runs; luna gave the same scores in all its runs.
- **Platform:** the locator uses Apple Vision (macOS only). Off a Mac we need Tesseract or a cloud OCR, which is weaker; see `Karim/research/source_highlighting.md`.
- **LangExtract and Docling** were judged from their docs only.

## Files

| File | What |
|---|---|
| [`backend/core/costlog.py`](../../backend/core/costlog.py), [`openai_prices.json`](../../backend/core/openai_prices.json) | Shared cost logger + the one price table |
| [`keyutil.py`](keyutil.py) | Reads the key from env or `Karim/.env` (never prints it) |
| [`answer_key.py`](answer_key.py) | Builds `answer_key.json` (git-ignored) from local data |
| [`run.py`](run.py), [`x.sh`](x.sh) | Harness: `x.sh --set oc|scan|contract --model … --variant quote|ids|pdf|ocrtext [--detail] [--effort] [--prompt v2] [--limit -1] [--rescore]` |
| [`matrix.sh`](matrix.sh), [`final.sh`](final.sh) | The exact runs behind the table |
| [`report.py`](report.py) | Rebuilds the comparison table |
| [`to_claims.py`](to_claims.py) | Predictions → `contracts/core` Evidence + Claim bundle |
