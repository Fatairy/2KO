"""Quote -> page + box, for the extractor's claims. The model says WHAT, this says WHERE.

Interim locator for stream 1, until stream 2's tracing index (`backend/core/tracing/`) lands. It keeps the
same contract, so stream 2 can replace it one for one:

    locate(path, quote, value=None, anchor=None) -> Hit | None
    Hit = {page (1-based), bbox ([x0,y0,x1,y1], fractions of the page, origin top-left), text (the excerpt
           as read), method ("pdf-text-layer" | "apple-vision-ocr"), ocr_conf, how ("quote" | "value")}

What it does (measured in experiments/extraction/RESULTS.md: 100% of boxes on OCs, scans and contracts):
- Text PDFs: PyMuPDF text layer. Search inside the row of `anchor` (OC item 00020, a material code),
  because the same value appears on several rows.
- Scans and image-only PDFs: Apple Vision OCR (macOS, `ocrmac`), run once and cached by image hash +
  languages. The document's own script goes first (DN -> Korean, SN -> Chinese, WZ -> Polish, then English):
  with one mixed list, Vision fuses a CJK label with the number ("14500318891").
- Numbers match as numbers: "8,000" = "8 000" = "8.000" but never 80,000; "6.0900" = 6.09. Separators only
  join 3-digit groups, so "1: 4500318934" stays two numbers.
- A long quote ("Contract no. PC-0019-2018") is narrowed to the value inside it.
- If the quote isn't in the source verbatim, the value is searched instead (how = "value").
"""
import hashlib, json, os, pathlib, re, unicodedata
from functools import lru_cache

import pymupdf

CACHE = pathlib.Path(os.environ.get("TWOKO_CACHE", pathlib.Path.home() / ".2ko/cache")) / "ocr"
SCRIPT = {"DN-": ["ko-KR", "en-US"], "SN-": ["zh-Hans", "en-US"], "WZ-": ["pl-PL", "en-US"]}
NUM = re.compile(r"(?<!\d)\d{1,3}(?:[\s.,':]\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?")


# ---------- numbers ----------
def readings(token):
    """Every number a printed token can mean: '148.000' -> {148000, 148.0}; '6.0900' -> {60900, 6.09}."""
    t = token.replace(" ", "")
    out = {float(re.sub(r"\D", "", t))}
    m = re.match(r"^(.*\d)[.,](\d+)$", t)
    if m:
        out.add(float(re.sub(r"\D", "", m[1]) + "." + m[2]))
    return out


DATEISH = re.compile(r"\s*\d{1,4}[./-]\d{1,2}[./-]\d{1,4}\s*")


def is_numeric(s):
    """A number to match as a number; dates like 08.12.2026 or 2026/11/02 are matched as text."""
    return bool(re.fullmatch(r"\s*\d[\d\s.,':]*\s*", str(s))) and not DATEISH.fullmatch(str(s))


def number_spans(text, target):
    """Spans of `text` whose number equals `target` (a float, or a printed number like '8 000')."""
    if isinstance(target, str):
        digits = re.sub(r"\D", "", target)
        return [m.span() for m in NUM.finditer(text) if re.sub(r"\D", "", m.group()) == digits]
    return [m.span() for m in NUM.finditer(text) if any(abs(r - float(target)) < 1e-9 for r in readings(m.group()))]


def text_spans(text, needle):
    """Case- and space-insensitive substring search."""
    pat = r"\s*".join(map(re.escape, re.sub(r"\s+", "", unicodedata.normalize("NFKC", needle))))
    return [m.span() for m in re.finditer(pat, unicodedata.normalize("NFKC", text), re.I)] if pat else []


def spans(text, needle):
    if isinstance(needle, (int, float)):
        return number_spans(text, needle)
    return number_spans(text, needle) if is_numeric(needle) else text_spans(text, needle)


# ---------- sources ----------
def is_text_pdf(path):
    return path.lower().endswith(".pdf") and _text_chars(path) > 50


@lru_cache(maxsize=512)
def _text_chars(path):
    return sum(len(p.get_text().strip()) for p in pymupdf.open(path))


def page_images(path):
    """The image itself, or the pages of an image-only PDF rendered at 150 dpi (cached)."""
    if not path.lower().endswith(".pdf"):
        return [path]
    CACHE.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(open(path, "rb").read()).hexdigest()[:16]
    out = []
    for pno, page in enumerate(pymupdf.open(path)):
        f = CACHE / f"{h}_p{pno + 1}.png"
        if not f.exists():
            page.get_pixmap(dpi=150).save(str(f))
        out.append(str(f))
    return out


def languages(path):
    name = os.path.basename(path)
    return next((v for k, v in SCRIPT.items() if f"_{k}" in name or name.startswith(k)), ["en-US"])


@lru_cache(maxsize=1024)
def ocr_lines(img_path, langs=None):
    """[(text, conf, bbox_norm)] from Apple Vision, cached on disk by image hash + languages."""
    langs = tuple(langs or languages(img_path))
    CACHE.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(open(img_path, "rb").read()).hexdigest()
    f = CACHE / f"{h}_{'-'.join(langs)}.json"
    if f.exists():
        return [tuple(x[:2]) + (tuple(x[2]),) for x in json.loads(f.read_text())]
    from ocrmac import ocrmac  # macOS only
    res = []
    for text, conf, (x, y, w, h_) in ocrmac.OCR(img_path, language_preference=list(langs)).recognize():
        res.append((text, float(conf), (x, 1 - y - h_, x + w, 1 - y)))  # Vision: origin bottom-left
    f.write_text(json.dumps(res, ensure_ascii=False))
    return res


def layout_lines(path):
    """[{page, text, bbox}] for any document: PDF text-layer lines, or OCR lines."""
    out = []
    if is_text_pdf(path):
        for pno, page in enumerate(pymupdf.open(path)):
            W, H = page.rect.width, page.rect.height
            for b in page.get_text("dict")["blocks"]:
                for ln in b.get("lines", []):
                    t = "".join(s["text"] for s in ln["spans"]).strip()
                    if t:
                        x0, y0, x1, y1 = ln["bbox"]
                        out.append(dict(page=pno + 1, text=t, bbox=[x0 / W, y0 / H, x1 / W, y1 / H], conf=None))
    else:
        for pno, img in enumerate(page_images(path)):
            for t, c, b in ocr_lines(img, tuple(languages(path))):
                out.append(dict(page=pno + 1, text=t, bbox=list(b), conf=c))
    return out


# ---------- search ----------
def _sub_box(line, a, b):
    """Box of characters a..b inside a line (proportional to character position)."""
    x0, y0, x1, y1 = line["bbox"]; n = max(1, len(line["text"]))
    if b - a >= n - 4:
        return [x0, y0, x1, y1]
    return [x0 + (x1 - x0) * a / n, y0, x0 + (x1 - x0) * b / n, y1]


def _anchor_band(lines, anchor, page):
    rows = [l["bbox"] for l in lines if l["page"] == page and text_spans(l["text"], anchor)]
    if not rows:
        return None
    y0, y1 = rows[0][1], rows[0][3]; h = y1 - y0
    return (y0 - 1.5 * h, y1 + 1.5 * h)  # tolerate slightly rotated scans


def _find_pdf(path, needle, anchor):
    hits = []
    for pno, page in enumerate(pymupdf.open(path)):
        W, H = page.rect.width, page.rect.height
        clips = [None]
        if anchor:
            clips = [pymupdf.Rect(0, r.y0 - 2, W, r.y1 + 2) for r in page.search_for(str(anchor))]
        for clip in clips:
            found = []
            if not isinstance(needle, (int, float)):
                found = [(r, str(needle)) for r in (page.search_for(str(needle), clip=clip) if clip else page.search_for(str(needle)))]
            if not found and (isinstance(needle, (int, float)) or is_numeric(needle)):
                for w in page.get_text("words", clip=clip) if clip else page.get_text("words"):
                    if number_spans(w[4], needle):
                        found.append((pymupdf.Rect(w[:4]), w[4]))
            for r, t in found:
                hits.append(dict(page=pno + 1, bbox=[r.x0 / W, r.y0 / H, r.x1 / W, r.y1 / H], text=t,
                                 method="pdf-text-layer", ocr_conf=None))
    return hits


def _find_ocr(path, needle, anchor):
    lines = layout_lines(path)
    hits = []
    for l in lines:
        band = _anchor_band(lines, anchor, l["page"]) if anchor else None
        if anchor and not band:
            continue
        for a, b in spans(l["text"], needle):
            box = _sub_box(l, a, b)
            if band and not (box[1] < band[1] and box[3] > band[0]):
                continue
            hits.append(dict(page=l["page"], bbox=box, text=l["text"][a:b], method="apple-vision-ocr",
                             ocr_conf=l["conf"], _line=l))
    return hits


def _find_fuzzy(path, needle):
    """OCR only: the line closest to `needle` (handwriting, 'YimazD.' for 'Yilmaz D.'). Ratio >= 0.75."""
    import difflib
    n = re.sub(r"\W", "", str(needle)).lower()
    if len(n) < 4:
        return []
    best, hit = 0.0, None
    for l in layout_lines(path):
        t = re.sub(r"\W", "", l["text"]).lower()
        for cand in {t, t[-len(n) - 2:], t[:len(n) + 2]}:
            r = difflib.SequenceMatcher(None, n, cand).ratio()
            if r > best:
                best, hit = r, l
    if best < 0.75:
        return []
    return [dict(page=hit["page"], bbox=hit["bbox"], text=hit["text"], method="apple-vision-ocr", ocr_conf=hit["conf"], _line=hit)]


def find(path, needle, anchor=None):
    fn = _find_pdf if is_text_pdf(path) else _find_ocr
    return (fn(path, needle, anchor) if anchor else []) or fn(path, needle, None)


def _narrow(path, hit, value):
    """The quote was found; return the box of the value inside it (falls back to the quote's box)."""
    if value in (None, ""):
        return hit
    if hit["method"] == "pdf-text-layer":
        page = pymupdf.open(path)[hit["page"] - 1]; W, H = page.rect.width, page.rect.height
        r = pymupdf.Rect(hit["bbox"][0] * W, hit["bbox"][1] * H, hit["bbox"][2] * W, hit["bbox"][3] * H) + (-1, -1, 1, 1)
        for w in page.get_text("words", clip=r):
            if spans(w[4], value):
                return dict(hit, bbox=[w[0] / W, w[1] / H, w[2] / W, w[3] / H], text=w[4])
        return hit
    line = hit["_line"]
    for a, b in spans(line["text"], value):
        box = _sub_box(line, a, b)
        if box[0] >= hit["bbox"][0] - 0.01 and box[2] <= hit["bbox"][2] + 0.01:
            return dict(hit, bbox=box, text=line["text"][a:b])
    return hit


def locate(path, quote, value=None, anchor=None):
    """Find where `quote` (else `value`) is printed. Returns a Hit or None (-> the claim stays unverified)."""
    hits, how = [], "quote"
    if quote and not re.search(r"\w", str(quote)):  # "—", "-", "/": matches anywhere, proves nothing
        quote = None
    if value is not None and not re.search(r"\w", str(value)):
        value = None
    if quote:
        hits = find(path, quote, anchor)
        if not hits and len(re.findall(r"\d{6,}", quote)) > 1:  # "4500318923, 4500318928"
            hits = find(path, re.findall(r"\d{6,}", quote)[0], anchor)
    if not hits and value not in (None, ""):
        hits, how = find(path, value, anchor), "value"
    if not hits and quote and len(quote) > 40 and not is_text_pdf(path):  # a clause that wraps over OCR lines
        words = re.findall(r"\S+", quote)
        for n in (8, 6, 4):
            hits, how = find(path, " ".join(words[:n]), None), "quote-start"
            if hits:
                break
    if not hits and not is_text_pdf(path):  # handwriting and OCR slips: closest line, a person confirms
        hits, how = _find_fuzzy(path, quote or value), "fuzzy"
    if not hits:
        return None
    hit = _narrow(path, hits[0], value) if how == "quote" else hits[0]  # how: quote | value | quote-start | fuzzy
    hit = {k: v for k, v in hit.items() if not k.startswith("_")}
    hit["bbox"] = [round(min(1.0, max(0.0, v)), 4) for v in hit["bbox"]]
    hit["how"] = how
    return hit
