"""Stream 1 experiment harness: extract claims with OpenAI, locate their source, score against answer_key.json.

    python -I run.py --set oc|scan|contract --model gpt-5.4-nano --variant quote|ids|pdf|ocrtext \
        [--detail high|low|original] [--effort none|low] [--limit N] [--tag name]

Variants (how the source is given and how the box is found):
  quote    model reads the text (OC: PyMuPDF text; scan/contract: page image) and returns value + verbatim
           quote; the local locator (Karim/research/locate.py: PyMuPDF / Apple Vision) finds the box.  BASELINE
  ids      model gets numbered layout lines (PyMuPDF lines / Apple Vision OCR lines), plus the image for
           scans; it returns value + line id; the box is that line, narrowed to the value.
  pdf      OC only: the PDF itself as input_file (OpenAI sends text + page image); quote -> locator.
  ocrtext  scan/contract: OCR text only, no image (cheapest); quote -> locator.
Writes out/<tag>.jsonl (one record per document) and prints a summary. Every call goes through costlog.
"""
import argparse, base64, concurrent.futures as cf, hashlib, json, os, pathlib, re, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[1] / "Karim/research"))
import costlog, keyutil, locate as L
import pymupdf

DATA = pathlib.Path(os.environ.get("ACME_DATA", "/Users/kiko/Desktop/2KO/Karim/data/raw/acme-data"))
KEY = json.load(open(HERE / "answer_key.json"))
CACHE = HERE / "cache"; CACHE.mkdir(exist_ok=True)

# ---------- cached OCR (Apple Vision via locate.py), so locating and ids share one OCR pass ----------
_raw_ocr = L.ocr_lines
# OCR language order. "fixed" = locate.py's one list (pl, de, en, zh, ko): Apple Vision then garbles CJK labels
# ("발주번호: 4500318891" -> "14500318891"). "script" = the document's own script first, by delivery-note prefix.
OCR_LANG = os.environ.get("OCR_LANG", "script")
SCRIPT = {"DN-": ["ko-KR", "en-US"], "SN-": ["zh-Hans", "en-US"], "WZ-": ["pl-PL", "en-US"]}

def _ocr_script(img_path):
    from PIL import Image
    from ocrmac import ocrmac
    name = os.path.basename(img_path)
    langs = next((v for k, v in SCRIPT.items() if f"_{k}" in name), ["en-US"])
    W, H = Image.open(img_path).size
    for text, conf, (x, y, w, h) in ocrmac.OCR(img_path, language_preference=langs).recognize():
        yield text, conf, (x, 1 - y - h, x + w, 1 - y), (W, H)

def ocr_cached(img_path):
    h = hashlib.sha1(open(img_path, "rb").read()).hexdigest()
    use_script = OCR_LANG == "script" and any(f"_{k}" in os.path.basename(img_path) for k in SCRIPT)
    f = CACHE / f"ocr_{h}{'_script' if use_script else ''}.json"
    if not f.exists():
        src = _ocr_script(img_path) if use_script else _raw_ocr(img_path)
        f.write_text(json.dumps([[t, c, list(b), list(s)] for t, c, b, s in src], ensure_ascii=False))
    for t, c, b, s in json.loads(f.read_text()):
        yield t, c, tuple(b), tuple(s)
L.ocr_lines = ocr_cached

# Locator fix (measured): locate.py joins any digits separated by space/.,': so "1: 4500318934" (a garbled
# CJK label + PO) became the number 14500318934 and the PO was never found. v2 only joins 3-digit groups.
NUM_V1 = r"\d(?:[\d\s.,':]*\d)?"
NUM_V2 = r"(?<![\d])\d{1,3}(?:[\s.,':]\d{3})+(?:[.,]\d+)?(?![\d])|\d+(?:[.,]\d+)?"
LOCATOR = os.environ.get("LOCATOR", "v2")
CLEAN = os.environ.get("CLEAN_CODES", "1") == "1"
_orig_finditer = L.re.finditer
class _ReProxy:
    def __getattr__(self, k):
        return getattr(re, k)
    @staticmethod
    def finditer(pattern, string, *a, **k):
        if pattern == NUM_V1 and LOCATOR == "v2":
            pattern = NUM_V2
        return re.finditer(pattern, string, *a, **k)
L.re = _ReProxy()

def page_images(path):
    """Images of every page: the file itself, or image-only PDF pages rendered at 150 dpi (as locate.py does)."""
    if not path.lower().endswith(".pdf"):
        return [path]
    out = []
    for pno, page in enumerate(pymupdf.open(path)):
        tmp = os.path.join(tempfile.gettempdir(), f"_locate_p{pno}.png")  # same name locate.py uses
        f = CACHE / f"{pathlib.Path(path).stem}_p{pno + 1}.png"
        if not f.exists():
            page.get_pixmap(dpi=150).save(str(f))
        out.append(str(f))
    return out

import functools
@functools.lru_cache(maxsize=256)
def layout_lines(path):
    """[{id, page, text, bbox_norm}] from the PDF text layer, else from OCR."""
    lines = []
    doc = pymupdf.open(path) if path.lower().endswith(".pdf") else None
    if doc is not None and sum(len(p.get_text().strip()) for p in doc) > 50:
        for pno, page in enumerate(doc):
            W, H = page.rect.width, page.rect.height
            for b in page.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    t = "".join(s["text"] for s in ln["spans"]).strip()
                    if t:
                        x0, y0, x1, y1 = ln["bbox"]
                        lines.append(dict(page=pno + 1, text=t, bbox_norm=[x0 / W, y0 / H, x1 / W, y1 / H]))
    else:
        for pno, img in enumerate(page_images(path)):
            for t, c, b, s in L.ocr_lines(img):
                lines.append(dict(page=pno + 1, text=t, bbox_norm=list(b)))
    for i, l in enumerate(lines):
        l["id"] = f"L{i + 1}"
    return lines

# ---------- scoring helpers ----------
def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy; u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0

def norm(v):
    if isinstance(v, (int, float)):
        return round(float(v), 4)
    s = re.sub(r"\s+", "", str(v or "")).lower()
    try:
        return round(float(s.replace(",", "")), 4)
    except ValueError:
        return s

def same(a, b, contains=False):
    if contains and isinstance(norm(a), str) and isinstance(norm(b), str):
        return norm(b) in norm(a)  # "FOB Yantian (Incoterms 2010)" counts for "FOB Yantian"
    return norm(a) == norm(b)

def number_readings(txt):
    """Every number a printed token can mean: '148.000' -> {148000, 148}; '6.0900' -> {6.09, 60900}; '8 000' -> {8000}."""
    out = set()
    for tok in re.findall(r"\d(?:[\d\s.,':]*\d)?", str(txt)):
        d = re.sub(r"\D", "", tok)
        out.add(float(d))
        m = re.match(r"^(.*\d)[.,](\d+)$", tok.replace(" ", ""))
        if m:
            out.add(float(re.sub(r"\D", "", m[1]) + "." + m[2]))
    return out

def consistent(value, quote):
    """Can the value be read from its own quote? Catches 'quote 6.0900 CNY, value 6.9' with no answer key."""
    if value in (None, "") or not quote:
        return False
    if isinstance(value, (int, float)):
        return any(abs(r - float(value)) < 1e-6 for r in number_readings(quote))
    v, q = re.sub(r"\W", "", str(value)).lower(), re.sub(r"\W", "", str(quote)).lower()
    return v in q or (bool(re.sub(r"\D", "", v)) and re.sub(r"\D", "", v) in re.sub(r"\D", "", q))

def same_set(pred, truth):  # several POs on one delivery note
    return set(re.findall(r"\d{10}", str(pred))) == set(re.findall(r"\d{10}", str(truth)))

def narrow(line, value):
    """Box of `value` inside an OCR/layout line (whole-number match for numbers), else the whole line."""
    txt, b = line["text"], line["bbox_norm"]
    digits = re.sub(r"\D", "", str(value))
    m = None
    if digits and re.fullmatch(r"[\d\s.,':]+", str(value).strip()):
        m = next((m for m in re.finditer(NUM_V2 if LOCATOR == "v2" else NUM_V1, txt) if re.sub(r"\D", "", m.group()) == digits), None)
    elif value:
        i = txt.lower().find(str(value).lower())
        m = type("M", (), {"start": lambda s, i=i: i, "end": lambda s, i=i: i + len(str(value))})() if i >= 0 else None
    if not m or len(txt) <= len(txt[m.start():m.end()]) + 4:
        return b, bool(m)
    x0, x1 = b[0], b[2]
    return [x0 + (x1 - x0) * m.start() / len(txt), b[1], x0 + (x1 - x0) * m.end() / len(txt), b[3]], True

def ref_boxes(path, printed, anchor=None):
    return [(h["page"], h["bbox_norm"]) for h in L.locate(path, printed, anchor)]

def score_box(pred, refs):
    """pred = (page, bbox) or None; refs = [(page, bbox)] for the true value. Best IoU on the same page."""
    if not pred or not refs:
        return None if not refs else 0.0
    return max((iou(pred[1], b) for p, b in refs if p == pred[0]), default=0.0)

# ---------- schemas ----------
def ev(vtype, variant):
    ref = ({"line": {"type": "string", "description": "id of the numbered line the value is printed on, e.g. L12"}}
           if variant == "ids" else
           {"quote": {"type": "string", "description": "the exact characters printed on the page for this value, copied verbatim (no reformatting)"}})
    return {"type": "object", "additionalProperties": False, "required": ["value", *ref], "properties": {"value": {"type": vtype}, **ref}}

def obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}

def schema(kind, v):
    S = {"type": "string"}
    if kind == "oc":
        return obj({"oc_number": ev("string", v), "po_number": ev("string", v), "lines": {"type": "array", "items": obj({
            "item": S, "material": S, "quantity": ev("number", v), "unit_price": ev("number", v), "currency": S,
            "confirmed_date": ev("string", v)})}})
    if kind == "scan":
        return obj({"delivery_note": ev("string", v), "po_number": ev("string", v), "lines": {"type": "array", "items": obj({
            "material": S, "printed_quantity": ev("number", v), "accepted_quantity": ev("number", v),
            "correction": {"type": "string", "enum": ["none", "handwritten_correction", "crossed_out", "obscured_by_stamp", "other"]}})}})
    return obj({"contract_no": ev("string", v), "start_date": ev("string", v), "end_date": ev("string", v),
                "incoterm": ev("string", v), "payment_terms": ev("string", v), "currency": ev("string", v),
                "prices": {"type": "array", "items": obj({"material": S, "price": ev("number", v)})}})

PROMPTS = {
    "oc": "Extract this supplier order confirmation. One entry per line item. Dates as YYYY-MM-DD.",
    "scan": ("This is a scanned delivery note received at a plant. For each material line give the quantity as printed "
             "and the quantity that counts (accepted_quantity): if a printed number is crossed out and a handwritten "
             "number is written next to it, the handwritten one counts. Read numbers under stamps carefully. "
             "material = the material / part code as printed."),
    "contract": ("Extract these supply-agreement terms: contract number, start and end date (YYYY-MM-DD), Incoterm with "
                 "place (e.g. 'FOB Yantian'), payment terms (e.g. 'NET30'), currency code, and every Annex A part price."),
}
VARIANT_NOTE = {
    "quote": " For every value also return `quote`: the exact text as printed on the page, character for character.",
    "pdf": " For every value also return `quote`: the exact text as printed on the page, character for character.",
    "ocrtext": " The text comes from OCR and may contain errors. For every value also return `quote`: the exact OCR text it came from.",
    "ids": " The page text is given as numbered lines [Lnn]. For every value return `line`: the id of the line it is printed on (the line you actually read the value from).",
}

PROMPT_V2 = (" Numbers: '.', ',' or a space can be a thousands separator (148.000 = 41,500 = 8 000 style; 148.000 pcs = 148000)."
             " The quantity is the quantity column (Qty / Ilość / 数量 / 수량), never the package count (Opak. / 件数 / 포장)."
             " Copy codes exactly; do not reformat them.")

def build_input(kind, path, variant, detail, prompt="v1"):
    content = [{"type": "input_text", "text": PROMPTS[kind] + (PROMPT_V2 if prompt == "v2" else "") + VARIANT_NOTE[variant]}]
    is_img_doc = kind in ("scan", "contract")
    if variant == "pdf":
        content.append({"type": "input_file", "filename": os.path.basename(path),
                        "file_data": "data:application/pdf;base64," + base64.b64encode(open(path, "rb").read()).decode()})
        return content
    if variant in ("ids", "ocrtext") or not is_img_doc:
        lines = layout_lines(path)
        if variant == "ids":
            text = "\n".join(f"[{l['id']}] (p{l['page']}) {l['text']}" for l in lines)
        elif is_img_doc:
            text = "\n".join(l["text"] for l in lines)
        else:
            text = "\n\n".join(p.get_text() for p in pymupdf.open(path))
        content.append({"type": "input_text", "text": "PAGE TEXT:\n" + text})
    if is_img_doc and variant in ("quote", "ids"):
        for img in page_images(path):
            mime = "image/png" if img.lower().endswith(".png") else "image/jpeg"
            content.append({"type": "input_image", "detail": detail,
                            "image_url": f"data:{mime};base64," + base64.b64encode(open(img, "rb").read()).decode()})
    return content

# ---------- locate a predicted value ----------
def locate_pred(path, field, variant, lines_by_id, anchor=None, value_text=None):
    """-> ((page, bbox) or None, found_in_source: bool)"""
    if variant == "ids":
        ln = lines_by_id.get(str(field.get("line", "")).strip("[] "))
        if not ln:
            return None, False
        b, ok = narrow(ln, value_text if value_text is not None else field.get("value"))
        return (ln["page"], b), ("line" if ok else False)
    q = str(field.get("quote") or "").strip()
    if not q:
        return None, False
    hits = L.locate(path, q, anchor) or (L.locate(path, q) if anchor else [])
    if not hits and len(re.findall(r"\d{6,}", q)) > 1:  # "4500318923, 4500318928": locate the first number
        q1 = re.findall(r"\d{6,}", q)[0]; hits = L.locate(path, q1, anchor)
    how = "quote"
    if not hits and a_fallback[0] and field.get("value") not in (None, ""):
        # quote not in the OCR text (e.g. a garbled CJK label): fall back to the value itself
        v = value_text if value_text is not None else field["value"]
        v = f"{v:g}" if isinstance(v, float) else str(v)
        hits = L.locate(path, v, anchor) or (L.locate(path, v) if anchor else [])
        how = "value"
    if not hits:
        return None, False
    h = hits[0]
    if how == "quote":  # the quote may be a whole sentence: narrow its box to the value inside it
        v = value_text if value_text is not None else field.get("value")
        v = f"{v:g}" if isinstance(v, float) else str(v)
        if path.lower().endswith(".pdf") and h["method"] == "pdf-text-layer":
            page = pymupdf.open(path)[h["page"] - 1]; W, H = page.rect.width, page.rect.height
            r = pymupdf.Rect(h["bbox"]); sub = page.search_for(v, clip=r + (-1, -1, 1, 1))
            if sub:
                s0 = sub[0]; return (h["page"], [s0.x0 / W, s0.y0 / H, s0.x1 / W, s0.y1 / H]), how
        else:
            full = next((l for l in layout_lines(path) if l["page"] == h["page"] and l["text"] == h["text"]), None)
            nb, ok = narrow(full, v) if full else (None, False)
            if ok:
                return (h["page"], nb), how
    return (h["page"], h["bbox_norm"]), how

a_fallback = [True]

# ---------- per-document run + score ----------
def run_doc(kind, doc, a):
    path = str(DATA / doc["file"])
    client = keyutil.client()
    kw = dict(model=a.model, input=[{"role": "user", "content": build_input(kind, path, a.variant, a.detail, a.prompt)}],
              text={"format": {"type": "json_schema", "name": kind, "schema": schema(kind, a.variant), "strict": True}})
    if a.effort and not a.model.startswith("gpt-4"):
        kw["reasoning"] = {"effort": a.effort}
    t = time.time()
    try:
        r = costlog.tracked(client.responses.create, file=doc["file"], task=f"exp-{kind}-{a.tag}", **kw)
        pred = json.loads(r.output_text)
    except Exception as e:
        return dict(file=doc["file"], error=repr(e)[:300], fields=[])
    rec = dict(file=doc["file"], seconds=round(time.time() - t, 2), usd=r._cost["usd"], tokens_in=r._cost["tokens_in"],
               tokens_out=r._cost["tokens_out"], pages=len(pymupdf.open(path)) if path.endswith(".pdf") else 1, pred=pred)
    try:
        rec["fields"] = score_doc(kind, doc, pred, a.variant)
    except Exception as e:  # keep the paid prediction; rescore later with --rescore
        rec.update(fields=[], score_error=repr(e)[:300])
    return rec

def clean_codes(kind, pred):
    """Deterministic post-processing: models sometimes write '00010 – Impeller' or 'CMP-ECP-005 — Pump Housing'
    in a free-text code field. Keep only the code. (Values are never touched.)"""
    for l in pred.get("lines", []) + pred.get("prices", []):
        if "item" in l:
            m = re.search(r"\d{5}", l["item"]); l["item"] = m.group() if m else l["item"]
        if "material" in l:
            m = re.search(r"[A-Z]{2,}-[A-Z0-9]+-[A-Z0-9]+", l["material"]); l["material"] = m.group() if m else l["material"]
    return pred

def score_doc(kind, doc, pred, variant):
    path = str(DATA / doc["file"])
    if CLEAN:
        pred = clean_codes(kind, json.loads(json.dumps(pred)))
    class a: pass
    a.variant = variant
    lines_by_id = {l["id"]: l for l in layout_lines(path)} if a.variant == "ids" else {}
    fields = []  # each: name, truth, pred, correct, found, iou

    def add(name, truth, f, printed, anchor=None, value_text=None, cmp=same):
        refs = ref_boxes(path, printed, anchor) if printed is not None else []
        box, found = locate_pred(path, f, a.variant, lines_by_id, anchor, value_text) if f else (None, False)
        qtext = (f.get("quote") if "quote" in f else lines_by_id.get(str(f.get("line", "")).strip("[] "), {}).get("text")) if f else None
        fields.append(dict(name=name, truth=truth, pred=f.get("value") if f else None, correct=bool(f) and cmp(f.get("value"), truth),
                           ref=f.get("quote", f.get("line")) if f else None, found=found, iou=score_box(box, refs),
                           consistent=bool(f) and consistent(f.get("value"), qtext)))

    if kind == "oc":
        o = next(o for o in KEY["ocs"] if o["file"] == doc["file"])
        add("po_number", o["po"], pred["po_number"], o["po"]); add("oc_number", o["oc"], pred["oc_number"], o["oc"])
        for row in o["rows"]:
            p = next((l for l in pred["lines"] if l["item"].strip().lstrip("0") == row["item"].lstrip("0")), None)
            for name, truth, printed in (("quantity", row["qty"], row["qty_text"]), ("unit_price", row["unit_price"], row["price_text"]),
                                         ("confirmed_date", row["confirmed_date"], row["confirmed_date"])):
                add(name, truth, p and p[name], printed, anchor=row["item"],
                    value_text=printed if name != "quantity" else (p and p[name].get("value")))
            fields.append(dict(name="material", truth=row["material"], pred=p and p["material"], correct=bool(p) and same(p["material"], row["material"])))
        # Felix check: does the extracted date make this line later than SAP?
        for row in o["rows"]:
            p = next((l for l in pred["lines"] if l["item"].strip().lstrip("0") == row["item"].lstrip("0")), None)
            truth_late = row["confirmed_date"] > (row["sap_promised_date"] or "9999")
            pred_late = bool(p) and str(p["confirmed_date"]["value"]) > (row["sap_promised_date"] or "9999")
            fields.append(dict(name="later_than_sap_flag", truth=truth_late, pred=pred_late, correct=truth_late == pred_late))
    elif kind == "scan":
        add("delivery_note", doc["delivery_note"], pred["delivery_note"], doc["delivery_note"])
        if doc["po"]:  # 3 GRs were booked without a PO (the caps case): nothing to score
            add("po_number", doc["po"], pred["po_number"], doc["po"].split(",")[0], cmp=same_set)
        plines = list(pred["lines"])
        for i, gl in enumerate(doc["lines"]):
            p = next((l for l in plines if same(l["material"], gl["material"])), None)
            if p is None and len(doc["lines"]) == len(plines):
                p = plines[i]
            if p is None:  # supplier part numbers: match by accepted quantity, else the only line left
                p = next((l for l in plines if same(l["accepted_quantity"]["value"], gl["qty"])), None)
            if p is None and len(doc["lines"]) == 1 and plines:
                p = plines[0]
            if p in plines:
                plines.remove(p)
            add("accepted_quantity", gl["qty"], p and p["accepted_quantity"], str(gl["qty"]), value_text=p and p["accepted_quantity"].get("value"))
            if doc.get("hand_checked"):
                fields[-1]["hand_checked"] = True
    else:
        c = doc
        for name in ("contract_no", "start_date", "end_date", "incoterm", "payment_terms", "currency"):
            add(name, c[name], pred[name], c[name], value_text=c[name], cmp=lambda x, y: same(x, y, contains=True))
        for mat, price in c["prices"].items():
            p = next((x for x in pred["prices"] if mat in x["material"]), None)
            add(f"price {mat}", price, p and p["price"], f"{price:.4f}", anchor=mat, value_text=f"{price:.4f}")
    return fields

OC_SAMPLE = [  # 3 real later-date lines + 11 PO files that repeat a material on several lines (the trap that gave a false 14)
    "OA26312573_4500318980", "OA25451443_4500318726", "OA26467474_4500318822",
    "OA25979097_4500318706", "OA25993441_4500318675", "OA26803027_4500318848", "OA25348332_4500318679",
    "OA25659731_4500318707", "OA26160533_4500318824", "OA26189166_4500318909", "OA26348237_4500318929",
    "OA26736302_4500318783", "OA25368758_4500318696", "OA26423746_4500318894",
]

def docs_for(kind, limit):
    if kind == "oc" and limit == -1:  # --limit -1: every OC (297 files, 523 lines)
        return KEY["ocs"]
    if kind == "oc":
        ocs = [o for o in KEY["ocs"] if any(s in o["file"] for s in OC_SAMPLE)]
        extra = [o for o in KEY["ocs"] if ("ProRotor" in o["file"] or "Pune" in o["file"]) and o not in ocs]
        docs = ocs + extra[:3] + [o for o in extra if "Pune" in o["file"]][:2]  # + ZH (ProRotor) and Pune
    elif kind == "scan":
        docs = KEY["scans"]
    else:
        docs = KEY["contracts"]
    return docs[:limit] if limit > 0 else docs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["oc", "scan", "contract"])
    ap.add_argument("--model", default="gpt-5.4-nano")
    ap.add_argument("--variant", default="quote", choices=["quote", "ids", "pdf", "ocrtext"])
    ap.add_argument("--detail", default="high")
    ap.add_argument("--effort", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--prompt", default="v1", choices=["v1", "v2"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--rescore", action="store_true", help="re-score stored predictions of --tag, no API calls")
    a = ap.parse_args()
    a.tag = a.tag or f"{a.set}_{a.model}_{a.variant}_{a.detail}" + (f"_{a.effort}" if a.effort else "") + (f"_{a.prompt}" if a.prompt != "v1" else "")
    docs = docs_for(a.set, a.limit)
    if a.rescore:
        res = [json.loads(l) for l in open(HERE / "out" / f"{a.tag}.jsonl")]
        by = {d["file"]: d for d in docs}
        for r in res:
            if "pred" in r and r["file"] in by:
                r.pop("score_error", None); r.pop("error", None)
                r["fields"] = score_doc(a.set, by[r["file"]], r["pred"], a.variant)
        with open(HERE / "out" / f"{a.tag}.jsonl", "w") as fh:
            for r in res:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(summarize(a.tag, res)); return
    # warm the OCR cache single-threaded (Apple Vision is not thread-safe enough to trust)
    for d in docs:
        p = str(DATA / d["file"])
        if a.set != "oc":
            for img in page_images(p):
                list(L.ocr_lines(img))
    with cf.ThreadPoolExecutor(a.workers) as ex:
        def safe(d):
            try:
                return run_doc(a.set, d, a)
            except Exception as e:  # a scoring bug must not throw away paid calls of the other docs
                return dict(file=d["file"], error="scoring: " + repr(e)[:300], fields=[])
        res = list(ex.map(safe, docs))
    (HERE / "out").mkdir(exist_ok=True)
    with open(HERE / "out" / f"{a.tag}.jsonl", "w") as fh:
        for r in res:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(summarize(a.tag, res))

def summarize(tag, res):
    F = [f for r in res for f in r["fields"]]
    vals = [f for f in F if f["name"] != "later_than_sap_flag"]
    loc = [f for f in vals if "found" in f]
    ious = [f["iou"] for f in loc if f.get("iou") is not None]
    flags = [f for f in F if f["name"] == "later_than_sap_flag"]
    ok = [r for r in res if "error" not in r]
    pages = sum(r["pages"] for r in ok) or 1
    s = dict(tag=tag, docs=len(res), errors=len(res) - len(ok), fields=len(vals),
             value_acc=round(sum(f["correct"] for f in vals) / max(1, len(vals)), 4),
             quote_found=round(sum(f["found"] in ("quote", "line") for f in loc) / max(1, len(loc)), 4),
             located=round(sum(bool(f["found"]) for f in loc) / max(1, len(loc)), 4),
             iou_mean=round(sum(ious) / max(1, len(ious)), 3),
             box_hit=round(sum(i >= 0.5 for i in ious) / max(1, len(ious)), 4),
             correct_and_boxed=round(sum(f["correct"] and (f.get("iou") or 0) >= 0.5 for f in loc) / max(1, len(loc)), 4),
             usd_total=round(sum(r["usd"] or 0 for r in ok), 5), usd_per_page=round(sum(r["usd"] or 0 for r in ok) / pages, 6),
             sec_per_doc=round(sum(r["seconds"] for r in ok) / max(1, len(ok)), 2),
             tok_in_per_doc=round(sum(r["tokens_in"] for r in ok) / max(1, len(ok))))
    if flags:
        s["late_flags"] = f"{sum(f['pred'] and f['truth'] for f in flags)}/{sum(f['truth'] for f in flags)} found, {sum(f['pred'] and not f['truth'] for f in flags)} false"
    cons = [f for f in loc if "consistent" in f]
    if cons:
        bad = [f for f in cons if not f["correct"]]
        s["wrong_caught_by_check"] = f"{sum(not f['consistent'] for f in bad)}/{len(bad)}"
        s["right_but_flagged"] = sum(f["correct"] and not f["consistent"] for f in cons)
        s["auto_accept_acc"] = round(sum(f["correct"] for f in cons if f["consistent"] and f["found"]) /
                                     max(1, sum(1 for f in cons if f["consistent"] and f["found"])), 4)
    hc = [f for f in vals if f.get("hand_checked")]
    if hc:
        s["hand_checked"] = f"{sum(f['correct'] for f in hc)}/{len(hc)}"
    return json.dumps(s)

if __name__ == "__main__":
    main()
