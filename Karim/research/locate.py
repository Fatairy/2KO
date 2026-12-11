"""Locate a claim value in a source document and return where to highlight it.

    python -I locate.py <file> <value> [--anchor <text on the same row>]

Output: JSON list of {file, page, bbox, bbox_norm, text, method}
  bbox      - PDF points (text PDF) or pixels (image), [x0, y0, x1, y1], origin top-left
  bbox_norm - same box as 0..1 fractions of the page/image: draw it as an absolutely
              positioned <div> over PDF.js canvas or <img> at any zoom.

Text PDF  -> PyMuPDF text layer (exact, ms, any language with a text layer).
Image / image-only PDF -> Apple Vision OCR via ocrmac (macOS only), line boxes.
Numbers match loosely: "8,000" == "8 000" == "8.000" == "8000".
"""
import json, re, sys, unicodedata
import fitz  # PyMuPDF

def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"[\s.,'’:·•]", "", s)

def from_text_pdf(doc, path, value, anchor):
    out = []
    for pno, page in enumerate(doc):
        clips = [None]
        if anchor:  # restrict to the horizontal band of the anchor's row
            clips = [fitz.Rect(0, r.y0 - 2, page.rect.width, r.y1 + 2) for r in page.search_for(anchor)]
        for clip in clips:
            hits = page.search_for(value, clip=clip) if clip else page.search_for(value)
            for r in hits:
                out.append(dict(file=path, page=pno + 1, bbox=[round(v, 1) for v in r],
                                bbox_norm=[round(r.x0 / page.rect.width, 4), round(r.y0 / page.rect.height, 4),
                                           round(r.x1 / page.rect.width, 4), round(r.y1 / page.rect.height, 4)],
                                text=value, method="pdf-text-layer"))
    return out

def ocr_lines(img_path):
    from PIL import Image
    from ocrmac import ocrmac
    W, H = Image.open(img_path).size
    langs = ["pl-PL", "de-DE", "en-US", "zh-Hans", "ko-KR"]
    for tries in (langs, ["en-US"]):
        try:
            res = ocrmac.OCR(img_path, language_preference=tries).recognize()
            break
        except Exception:
            continue
    for text, conf, (x, y, w, h) in res:  # Vision: normalised, origin bottom-left
        yield text, conf, (x, 1 - y - h, x + w, 1 - y), (W, H)

def from_image(img_path, path, page, value, anchor):
    lines = list(ocr_lines(img_path))
    band = None
    if anchor:
        a = [b for t, c, b, s in lines if norm(anchor) in norm(t)]
        band = (a[0][1], a[0][3]) if a else None
    out = []
    numeric = norm(value).isdigit()
    for text, conf, b, (W, H) in lines:
        if numeric:  # whole-number match: "8,000" must not hit "80,000"
            m = next((m for m in re.finditer(r"\d(?:[\d\s.,':]*\d)?", text)
                      if re.sub(r"\D", "", m.group()) == norm(value)), None)
        else:
            m = re.search(r"\s*".join(map(re.escape, value.replace(" ", ""))), text, re.I)
        if not m:
            continue
        if len(text) > len(m.group()) + 4:  # narrow a long line to the matched part (proportional estimate)
            x0, x1 = b[0], b[2]
            b = (x0 + (x1 - x0) * m.start() / len(text), b[1], x0 + (x1 - x0) * m.end() / len(text), b[3])
        # tolerate rotated scans: anchor band +/- one line height
        if band and not (b[1] < band[1] + (band[1] - band[0]) * 1.5 and b[3] > band[0] - (band[1] - band[0]) * 1.5):
            continue
        out.append(dict(file=path, page=page, bbox=[round(b[0] * W), round(b[1] * H), round(b[2] * W), round(b[3] * H)],
                        bbox_norm=[round(v, 4) for v in b], text=text, ocr_conf=conf, method="apple-vision-ocr"))
    return out

def locate(path, value, anchor=None):
    if path.lower().endswith(".pdf"):
        doc = fitz.open(path)
        if sum(len(p.get_text().strip()) for p in doc) > 50:
            return from_text_pdf(doc, path, value, anchor)
        out = []  # image-only PDF: render each page, OCR it
        import tempfile, os
        for pno, page in enumerate(doc):
            tmp = os.path.join(tempfile.gettempdir(), f"_locate_p{pno}.png")
            page.get_pixmap(dpi=150).save(tmp)
            out += from_image(tmp, path, pno + 1, value, anchor)
        return out
    return from_image(path, path, 1, value, anchor)

if __name__ == "__main__":
    args = sys.argv[1:]
    anchor = None
    if "--anchor" in args:
        i = args.index("--anchor"); anchor = args[i + 1]; del args[i:i + 2]
    print(json.dumps(locate(args[0], args[1], anchor), ensure_ascii=False, indent=1))
