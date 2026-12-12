# Source highlighting: click a claim, see it in the document

Question: how does the product take a claim ("8,000 pcs", a confirmed date, a price, a PO number) and show the exact spot in the source file with a highlight, for text PDFs and image scans, in all the languages we have?

**Answer:** two cheap, local methods cover every document we have. No model download, no upload, results in under a second.

1. **Text PDFs → PyMuPDF text layer.** Exact boxes, about 5 ms per file, works in Korean, Chinese, Polish and English.
2. **Scans and image-only PDFs → Apple Vision OCR** (built into macOS, Python package `ocrmac`). Line boxes in about 0.6 s per page. It read the handwritten "8 000" correctly and found "24,000" under a red stamp.

The AI model decides *what* the claim is (for example "printed 80,000 is crossed out, handwritten 8,000 is the real quantity"). The locator then finds *where* that text is. Never ask the model for coordinates.

![HV label scan: red = printed 80,000 (crossed out), green = handwritten 8,000, both found automatically](wz_highlight.png)

## 1. What documents we have

| Kind | Count | Where | Text layer? | Languages |
|---|---|---|---|---|
| Order confirmations | 297 PDF | `suppliers/*/order_confirmations/` | yes | KO+EN, ZH+EN, PL+EN, EN |
| Contracts | 6 PDF | `suppliers/*/contracts/` | 4 yes, **2 image-only** (Dongguan, Karton Nowak, 3 pages each) | EN |
| Notices | 1 PDF | `SUP-0028_Karton_Nowak/notices/` | yes | PL |
| Context docs | 2 PDF | `acme/context/` | yes | EN |
| Inspection report | 1 PDF | `acme/receiving/PLT-HAM/` | yes | EN |
| Delivery-note scans | 60 images (43 jpg, 17 png), 1654×2339 | `acme/receiving/PLT-HAM/` | no: images | DN = Hwaseong (KO) and Boise (EN), SN = ProRotor and Dongguan (ZH), WZ = Karton Nowak (PL). Slightly rotated, stamps, handwritten corrections and signatures |
| CSV / XLSX | 25 / 7 | `acme/erp`, `acme/logistics`, `suppliers/*` | n/a: cite as file + row (+ sheet) | |

## 2. Options tested on our files

| Option | Tested on | Result | Speed | Setup | Languages | Gives page + box? |
|---|---|---|---|---|---|---|
| **PyMuPDF `page.search_for`** (text PDFs) | Dongguan OC (price, "C 版图纸", "rev. C", date), Karton notice ("14:00"), Hwaseong OC ("주문 확인서") | **All exact.** The same value can appear on several rows (6.46 is on both lines), so search inside the row of an anchor such as item `00020` or the material number | ~5 ms per file | `pip install pymupdf` | Any language with a text layer | Yes, in PDF points |
| **Apple Vision OCR** (`ocrmac`) | WZ HV label scan, ProRotor SN scan with stamp, Hwaseong DN scan (KO), both image-only contracts | **Best.** Handwritten "8 000" ✔, "80:000" (the printed number, crossed out) ✔, "24,000" under the red stamp ✔, Korean ✔, Polish diacritics ✔ ("Poznań", "Zamówienie"), contracts clean | 0.6–0.7 s per page | `pip install ocrmac`, nothing else. **macOS only** | EN, DE, PL, ZH, KO, JA, … | Yes. Line boxes; the script narrows to the matched part |
| **RapidOCR** (PaddleOCR models, ONNX) | Same scans | Usable but worse. Under the stamp it read **"24,00"** (wrong number). Korean comes out as garbage with the default model. Drops spaces ("KartonNowakSp.zo.o."). Read the handwritten digits as "000 8" | 0.4 s per page | `pip install rapidocr_onnxruntime` | ZH/EN by default; others need extra models | Yes, 4-point boxes |
| **Tesseract 5** (`brew install tesseract tesseract-lang`, 163 languages) | WZ (pol+eng), SN (chi_sim+eng), DN (kor+eng) | **Worse than Apple Vision.** Handwritten "8 000" ✔ (split into the words "8" and "000"). Crossed-out "80.000" → garbage "BU888__". "24,000" under the stamp **missed entirely**. "3 762" ✔. Korean and Chinese titles misread. Material code on the WZ note missing | 0.3–0.4 s per page | brew, ~1 GB with languages | many | Yes, word boxes (TSV) |
| **OpenAI vision** (`gpt-4.1-mini`) | WZ, SN and DN scans, **run 12 Dec** | **Meaning: all correct.** WZ: printed 80,000 flagged crossed out ✔, handwritten 8,000 flagged handwritten ✔. SN: 24,000 ✔. DN: 3,762 ✔. PO and delivery-note numbers ✔. **Boxes: all wrong**, IoU 0.00 against the OCR box on all 4 values | ~2,580 tokens in, ≈ $0.0012 per page (3 pages ≈ $0.0035) | key only | all | **No**: use it for meaning, never for boxes |
| **Qwen2.5-VL-7B-Instruct 4-bit, local** via `mlx-vlm` (vLLM has no Apple GPU support) | WZ, SN | **Not usable for boxes.** WZ: it flagged "80.000" as crossed out ✔, but **missed the handwritten 8,000** ✘; its box covers the right area but is loose. SN: "24,000" read ✔, but the box is at (864,441), while the real one is at (1005,612): ✘ | **17–20 s per page** on this Mac, plus a ~5 GB download | `uv pip install mlx-vlm` + model | multi | boxes not reliable |
| Florence-2 | not tested | Skipped: Qwen 7B already lost to Apple Vision, and Florence-2 is a smaller model | — | torch + model | — | — |
| Azure Document Intelligence / Google Document AI | not tested | Very good (words + boxes + tables + handwriting), but it means **uploading Acme files to a third party**. Needs Karim's OK. Use it for production, not for the hackathon | 1–3 s | account + key | multi | yes |

## 3. Recommendation

**Demo: PyMuPDF for text PDFs + Apple Vision for images and image-only PDFs + OpenAI for meaning.**

- At import, run OCR **once** on every scan and image-only PDF (60 scans plus 6 contract pages is about 45 s in total). Store every line as `{file, page, text, bbox_norm}` in the database next to the text-PDF words. Then highlighting is just a database lookup.
- When the extractor (OpenAI) produces a claim, it must return the **exact quote** as well as the value. Locate that quote using the stored lines. If it cannot be found, mark the claim "unverified": the planned "verify the quote exists in the source" check from `HACKATHON_PLAN.md` comes for free.
- For CSV/XLSX/SAP claims, the reference is `file + row` (+ sheet + cell). Highlight the row in a table view, not on a page.

**Fallback (non-Mac server):** Tesseract with `tesseract-lang`. It's free, has word boxes and many languages, but it missed the number under the stamp and garbled the crossed-out one. Always check its numbers against what the AI model read. Azure Document Intelligence is the quality option once Karim agrees to the upload. Local AI vision models (Qwen2.5-VL-7B) are **not** a fallback: they're slow (~20 s per page) and gave wrong boxes in our test.

**Known limit:** OCR reads both "80:000" and "8 000" but does not know which one is crossed out. That judgment comes from the AI model, or from a person clicking the claim in the UI. This is exactly the D2 demo story.

### Cost per page (OpenAI, for the "meaning" step only)

These are **estimates** from OpenAI's published image-token rules and list prices as I know them. Verify them on the pricing page; the test script prints the real token counts. A scan is 1654×2339 px, sent at `detail: high`.

| Model | Image tokens (approx.) | + prompt / output | ≈ per page | All 60 scans |
|---|---|---|---|---|
| `gpt-4.1-nano` | ~2,400 | ~300 in / ~250 out | ~$0.0004 | ~$0.03 |
| `gpt-4.1-mini` (default in the test) | ~2,500 | ~300 in / ~250 out | **~$0.0015** | **~$0.10** |
| `gpt-5-mini` | ~1,500–2,500 + reasoning tokens | | ~$0.002–0.004 | ~$0.25 |
| `gpt-4o-mini` | ~37,000 (images are billed ×33) | | ~$0.006 | ~$0.35 |

Text PDFs need no vision call: send their text (~500 tokens, ≈ $0.0002 with 4.1-mini). So reading **all 297 OCs + 60 scans + 6 contract pages costs well under $1**. Most of the $50 stays free for email drafting and parsing. Run vision **once per file at import** and cache the result by file hash; never re-run it for the UI.

## 4. Rendering in the browser

Every result has `bbox_norm` = `[x0, y0, x1, y1]` as fractions (0..1) of the page, with the origin at the top left. The same box works at any zoom:

```html
<div class="page" style="position:relative">
  <img src="/files/receiving/PLT-HAM/20261209_WZ-261208-286.jpg" style="width:100%">  <!-- or the PDF.js canvas -->
  <div class="hl" style="position:absolute; left:61.18%; top:28.76%; width:11.11%; height:2.37%"></div>
</div>
```

For PDFs, render the page with PDF.js (`pdfjs-dist`) and put the same overlay on the canvas wrapper. Showing the right page is enough: `page` is 1-based.

## 5. Proof script

[`locate.py`](locate.py) (copy kept here; it also runs from the scratchpad):

```bash
python -I locate.py <file> <value> [--anchor <text on the same row>]
```

Needs `pymupdf pillow ocrmac`; Python 3.12 (`uv venv -p 3.12`), because torch-free wheels are missing for 3.14. Real output:

```text
OC price, row 00020 (text PDF):
{"file": ".../SUP-0019_.../OA26999440_4500318960.pdf", "page": 1, "bbox": [338.0,162.8,354.6,171.3],
 "bbox_norm": [0.5678,0.1933,0.5956,0.2034], "text": "6.46", "method": "pdf-text-layer"}

HV labels, handwritten 8,000 (scan):
{"file": ".../20261209_WZ-261208-286.jpg", "page": 1, "bbox": [1012,673,1196,728],
 "bbox_norm": [0.6118,0.2876,0.7229,0.3113], "text": "8 000", "ocr_conf": 1.0, "method": "apple-vision-ocr"}

Same scan, printed 80,000 (crossed out):  bbox [995,605,1104,643]  text "80:000"
ProRotor SN scan, 24,000 under the stamp:  bbox [1005,612,1104,646]  text "24,000"
Karton contract (image-only PDF), 2027-12-31: page 1 and page 2 found
```

Numbers match loosely ("8,000" = "8 000" = "8.000"), but as whole numbers, so 8,000 never matches 80,000.

## Scripts here

| File | What |
|---|---|
| [`locate.py`](locate.py) | The locator: text PDF → PyMuPDF; image or image-only PDF → Apple Vision |
| [`openai_vision_test.py`](openai_vision_test.py) | OpenAI test on 3 scans; reads `OPENAI_API_KEY` from the environment or `Karim/.env`, skips without it. Override the model with `OPENAI_VISION_MODEL` |
| [`qwen_ground.py`](qwen_ground.py) | Local Qwen2.5-VL grounding test (`mlx-vlm`) |

## Not done

- ~~OpenAI vision has not run yet~~ Ran 12 Dec: the meaning was right on all 3 scans and the boxes were wrong on all of them (see the table). This confirms the split: the model says *what*, and the locator says *where*.
- Only 5 images and 2 contracts were checked by eye, not all 60 scans.
- Florence-2 and Azure/Google were not run. Azure/Google would need Karim's OK to upload.
