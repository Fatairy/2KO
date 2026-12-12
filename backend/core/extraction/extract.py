"""Stream 1 extractor: Acme documents -> contracts/core Claims with an exact quote and located Evidence.

The configuration is the winner of experiments/extraction/RESULTS.md:
  gpt-5.6-luna, reasoning effort none, Structured Outputs {value, quote}; OCs as PyMuPDF text, scans and
  image-only PDFs as page images (detail high), prompt v2; boxes from the local locator; a quote-value check.

    from backend.core.extraction import extract
    evidence, claims = extract.extract_file("suppliers/SUP-0010_.../order_confirmations/OA26312573_4500318980.pdf")

Each file is read by the model once: the answer is cached by file sha256 + model + prompt version, so
re-runs cost nothing. Every OpenAI call goes through backend/core/costlog.py.
"""
import base64, hashlib, json, os, pathlib, re, sys, time

import pymupdf

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
try:  # as a package: python -m backend.core.extraction
    from .. import costlog
    from .. import observability as tracing
    from . import locator
except ImportError:  # as loose files
    sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
    import costlog  # noqa: E402
    import observability as tracing  # noqa: E402
    import locator  # noqa: E402

MODEL = os.environ.get("TWOKO_EXTRACT_MODEL", "gpt-5.6-luna")
EFFORT = os.environ.get("TWOKO_EXTRACT_EFFORT", "none")
PROMPT_VERSION = "s1-v2"  # bump when PROMPTS or SCHEMAS change: it invalidates the cache
CACHE = pathlib.Path(os.environ.get("TWOKO_CACHE", pathlib.Path.home() / ".2ko/cache")) / "extraction"


def data_dir():
    for p in (os.environ.get("ACME_DATA_DIR"), REPO / "Karim/data/raw/acme-data"):
        if p and pathlib.Path(p).is_dir():
            return pathlib.Path(p)
    raise SystemExit("set ACME_DATA_DIR to the acme-data folder")


def default_out():
    """Default bundle path. Git-ignored under the repo root, since it holds Acme values; pass --out to choose another."""
    return REPO / ".local/derived/claims_extraction.json"


def api_key():
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    for env in (REPO / ".env", REPO / "Karim/.env"):
        if env.exists():
            for line in env.read_text().splitlines():
                m = re.match(r"\s*OPEN_?AI_API_KEY\s*=\s*['\"]?([^'\"\s]+)", line)
                if m:
                    return m.group(1)
    raise SystemExit("no OpenAI key: set OPENAI_API_KEY or OPEN_AI_API_KEY in Karim/.env")


# ---------- which documents ----------
def kind_of(rel):
    rel = str(rel)
    if "/order_confirmations/" in rel and rel.endswith(".pdf"):
        return "oc"
    if "/receiving/" in rel and rel.lower().endswith((".jpg", ".jpeg", ".png")):
        return "scan"
    if "/contracts/" in rel and rel.endswith(".pdf"):
        return "contract"
    return None


def all_documents(root=None):
    root = root or data_dir()
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and kind_of(p.relative_to(root)))


# ---------- prompts and schemas ----------
NUMBERS = (" Numbers: '.', ',' or a space can be a thousands separator (148.000 pcs = 148000; 41,500 = 41500; 8 000 = 8000)."
           " The quantity is the quantity column (Qty / Ilość / 数量 / 수량), never the package count (Opak. / 件数 / 포장)."
           " Copy codes exactly; do not reformat them.")
QUOTE = " For every value also return `quote`: the exact text as printed on the page, character for character."
PROMPTS = {
    "oc": "Extract this supplier order confirmation. One entry per line item. `item` is the item number only (e.g. 00010). Dates as YYYY-MM-DD.",
    "scan": ("This is a scanned delivery note received at a plant. For each material line give the quantity as printed "
             "and the quantity that counts (accepted_quantity): if a printed number is crossed out and a handwritten "
             "number is written next to it, the handwritten one counts. Read numbers under stamps carefully. "
             "material = the material / part code as printed."),
    "contract": ("Extract these supply-agreement terms: contract number, start and end date (YYYY-MM-DD), Incoterm with "
                 "place (e.g. 'FOB Yantian'), payment terms (e.g. 'NET30'), currency code, and every Annex A part price "
                 "(material = the part code only)."),
}


def _ev(vtype):
    return {"type": "object", "additionalProperties": False, "required": ["value", "quote"],
            "properties": {"value": {"type": vtype}, "quote": {"type": "string", "description": "exact text as printed"}}}


def _obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


S = {"type": "string"}
SCHEMAS = {
    "oc": _obj({"oc_number": _ev("string"), "po_number": _ev("string"), "lines": {"type": "array", "items": _obj({
        "item": S, "material": S, "quantity": _ev("number"), "unit_price": _ev("number"), "currency": S,
        "confirmed_date": _ev("string")})}}),
    "scan": _obj({"delivery_note": _ev("string"), "po_number": _ev("string"), "lines": {"type": "array", "items": _obj({
        "material": S, "printed_quantity": _ev("number"), "accepted_quantity": _ev("number"),
        "correction": {"type": "string", "enum": ["none", "handwritten_correction", "crossed_out", "obscured_by_stamp", "other"]}})}}),
    "contract": _obj({"contract_no": _ev("string"), "start_date": _ev("string"), "end_date": _ev("string"),
                      "incoterm": _ev("string"), "payment_terms": _ev("string"), "currency": _ev("string"),
                      "prices": {"type": "array", "items": _obj({"material": S, "price": _ev("number")})}}),
}


def model_input(kind, path):
    content = [{"type": "input_text", "text": PROMPTS[kind] + NUMBERS + QUOTE}]
    if locator.is_text_pdf(path):
        text = "\n\n".join(p.get_text() for p in pymupdf.open(path))
        content.append({"type": "input_text", "text": "PAGE TEXT:\n" + text})
    else:
        for img in locator.page_images(path):
            mime = "image/png" if img.lower().endswith(".png") else "image/jpeg"
            content.append({"type": "input_image", "detail": "high",
                            "image_url": f"data:{mime};base64," + base64.b64encode(open(img, "rb").read()).decode()})
    return content


# ---------- the model call (cached) ----------
_client = None


def require_paid_permission():
    """Real fields leave the machine only with the organizer's permission: the same rule as the app."""
    if os.environ.get("OPENAI_REAL_FIELDS_PERMITTED") != "yes":
        raise SystemExit("OPENAI_REAL_FIELDS_PERMITTED=yes is required before any paid extraction call")


def read_document(kind, path, rel):
    """-> (prediction dict, cost record). Cached by file hash + model + prompt version."""
    global _client
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{h[:24]}_{MODEL}_{PROMPT_VERSION}.json"
    if f.exists():
        c = json.loads(f.read_text())
        return c["pred"], dict(c["cost"], cached=True)
    require_paid_permission()
    if _client is None:
        _client = tracing.openai_class()(api_key=api_key())
    kw = dict(model=MODEL, input=[{"role": "user", "content": model_input(kind, path)}],
              text={"format": {"type": "json_schema", "name": kind, "schema": SCHEMAS[kind], "strict": True}})
    if EFFORT and not MODEL.startswith("gpt-4"):
        kw["reasoning"] = {"effort": EFFORT}
    r = costlog.tracked(_client.responses.create, file=rel, task=f"extract-{kind}", **kw)
    pred = json.loads(r.output_text)
    cost = {k: r._cost[k] for k in ("usd", "tokens_in", "tokens_out", "seconds")}
    f.write_text(json.dumps(dict(file=rel, model=MODEL, prompt=PROMPT_VERSION, pred=pred, cost=cost), ensure_ascii=False))
    return pred, dict(cost, cached=False)


# ---------- checks ----------
def clean_codes(pred):
    """Models sometimes write '00010 – Impeller' or 'CMP-ECP-005 — Pump Housing' in a code field: keep the code."""
    for l in pred.get("lines", []) + pred.get("prices", []):
        if "item" in l:
            m = re.search(r"\d{5}", l["item"]); l["item"] = m.group() if m else l["item"].strip()
        if "material" in l:
            m = re.search(r"[A-Z]{2,}-[A-Z0-9]+-[A-Z0-9]+", l["material"]); l["material"] = m.group() if m else l["material"].strip()
    return pred


def consistent(value, quote):
    """Can the value be read from its own quote? Caught every wrong value in the experiments (e.g. 6.9 for '6.0900')."""
    if value in (None, "") or not quote:
        return False
    if isinstance(value, (int, float)):
        return bool(locator.number_spans(quote, float(value)))
    v, q = re.sub(r"\W", "", str(value)).lower(), re.sub(r"\W", "", str(quote)).lower()
    return v in q or (bool(re.sub(r"\D", "", v)) and re.sub(r"\D", "", v) in re.sub(r"\D", "", q))


# ---------- claims ----------
def _num(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v


class _Builder:
    def __init__(self, rel, path, kind, cost, n_values):
        self.rel, self.path, self.kind = rel, path, kind
        self.hash = hashlib.sha256(open(path, "rb").read()).hexdigest()
        self.source_type = "pdf_text" if locator.is_text_pdf(path) else ("scan_image" if kind == "scan" else "pdf_image")
        self.per_claim = round((cost.get("usd") or 0) / max(1, n_values), 7)
        self.evidence, self.claims = {}, []
        self.now = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    def add(self, claim_id, subject, field, ev, value_type, unit=None, milestone=None, anchor=None,
            verification=None, meaning=None):
        value = _num(ev.get("value"))
        quote = ev.get("quote") or None
        notes = [meaning] if meaning else []
        hit = locator.locate(self.path, quote, value, anchor) if value not in (None, "") else None
        ok = consistent(value, quote)
        ev_ids = []
        if hit:
            eid = f"ev:{self.hash[:12]}:p{hit['page']}:{hit['bbox'][0]:.4f},{hit['bbox'][1]:.4f}"
            loc = dict(kind="page_box", page=hit["page"], bbox=hit["bbox"], method=hit["method"])
            if hit.get("ocr_conf") is not None:
                loc["ocrConf"] = round(hit["ocr_conf"], 3)
            self.evidence.setdefault(eid, dict(id=eid, sourceType=self.source_type, file=self.rel,
                fileHash=f"sha256:{self.hash}", locator=loc, excerpt=hit["text"], observedAt=None,
                capturedAt=self.now, origin="source"))
            ev_ids.append(eid)
            if hit["how"] == "value":
                notes.append("quote not found verbatim; located by value")
        else:
            notes.append("not found in the source; a person checks it")
        if not ok:
            notes.append(f"value {value!r} can't be read from its quote {quote!r}; a person checks it")
        if verification is None:
            verification = "verified" if hit and ok else "unverified"
        self.claims.append(dict(id=claim_id, subject=subject, field=field, value=value, valueType=value_type, unit=unit,
            milestone=milestone, quote=quote, evidenceIds=ev_ids,
            extractedBy=dict(method="llm", model=MODEL, promptVersion=PROMPT_VERSION, costUsd=self.per_claim),
            verification=verification, meaning="; ".join(notes) or None))


def claims_for(kind, rel, path, pred, cost):
    pred = clean_codes(json.loads(json.dumps(pred)))
    if kind == "oc":
        po, oc = str(pred["po_number"]["value"]).strip(), str(pred["oc_number"]["value"]).strip()
        b = _Builder(rel, path, kind, cost, 3 * len(pred["lines"]))
        for l in pred["lines"]:
            known = l["item"].isdigit()
            subj = {"type": "po_line", "id": f"{po}/{int(l['item']) // 10}" if known else f"{po}/?"}
            base = f"clm:po_line:{subj['id']}"
            ctx = f"OC {oc} item {l['item']} {l['material']}"
            v, m = (None, ctx) if known else ("unverified", ctx + "; item number not read, so the PO line is unknown")
            a = l["item"] if known else None
            b.add(f"{base}:quantity:oc", subj, "quantity", l["quantity"], "number", "pcs", anchor=a, verification=v, meaning=m)
            b.add(f"{base}:unit_price:oc", subj, "unit_price", l["unit_price"], "number", l["currency"], anchor=a, verification=v, meaning=m)
            b.add(f"{base}:date:oc", subj, "date", l["confirmed_date"], "date", None, "confirmed", anchor=a, verification=v,
                  meaning=m + "; supplier OC 'Confirmed' column")
    elif kind == "scan":
        dn = str(pred["delivery_note"]["value"]).strip() or pathlib.Path(rel).stem.split("_", 1)[-1]
        subj = {"type": "delivery_note", "id": dn}
        b = _Builder(rel, path, kind, cost, 1 + 2 * len(pred["lines"]))
        po = pred["po_number"]
        if re.search(r"\d{6,}", str(po.get("value") or "")):  # notes without a PO come back as "—": no claim
            b.add(f"clm:delivery_note:{dn}:po_number", subj, "po_number", po, "string", meaning="PO reference printed on the note")
        multi = len(pred["lines"]) > 1
        for l in pred["lines"]:
            tag = f":{l['material']}" if multi else ""
            acc, pr, corr = l["accepted_quantity"], l["printed_quantity"], l["correction"]
            changed = corr in ("handwritten_correction", "crossed_out", "other") and _num(pr.get("value")) != _num(acc.get("value"))
            ctx = f"material {l['material']}" + (f"; PO {po.get('value')}" if re.search(r"\d{6,}", str(po.get("value") or "")) else "; no PO on the note")
            if changed:
                b.add(f"clm:delivery_note:{dn}:quantity{tag}:handwritten" if corr == "handwritten_correction" else f"clm:delivery_note:{dn}:quantity{tag}:corrected",
                      subj, "quantity", acc, "number", "pcs",
                      meaning=f"{corr.replace('_', ' ')}; printed {_num(pr.get('value'))} crossed out; {ctx}")
                b.add(f"clm:delivery_note:{dn}:quantity{tag}:printed", subj, "quantity", pr, "number", "pcs", verification="superseded",
                      meaning=f"printed value, crossed out on the note; {ctx}")
            else:
                note = "partly under a stamp; " if corr == "obscured_by_stamp" else ""
                b.add(f"clm:delivery_note:{dn}:quantity{tag}", subj, "quantity", acc, "number", "pcs", meaning=note + ctx)
    else:
        sup = pathlib.Path(rel).parts[1].split("_")[0] if len(pathlib.Path(rel).parts) > 1 else "?"
        subj = {"type": "contract", "id": f"{sup}:{pathlib.Path(rel).name}"}
        base = f"clm:contract:{subj['id']}"
        b = _Builder(rel, path, kind, cost, 6 + len(pred["prices"]))
        for f, field, vt in (("contract_no", "contract_no", "string"), ("start_date", "valid_from", "date"),
                             ("end_date", "valid_until", "date"), ("incoterm", "incoterm", "string"),
                             ("payment_terms", "payment_terms", "string"), ("currency", "currency", "string")):
            b.add(f"{base}:{field}", subj, field, pred[f], vt)
        cur = pred["currency"].get("value") or None
        for p in pred["prices"]:
            b.add(f"{base}:unit_price[{p['material']}]", subj, f"unit_price[{p['material']}]", p["price"], "number", cur,
                  anchor=p["material"] if p["material"].startswith(("CMP-", "PR-", "DG-")) else None,
                  meaning=f"Annex A price of {p['material']}")
    return list(b.evidence.values()), b.claims


def extract_file(rel, root=None):
    """One document -> (evidence, claims, cost record)."""
    root = root or data_dir()
    kind = kind_of(rel)
    if not kind:
        raise ValueError(f"not an OC, scan or contract: {rel}")
    path = str(root / rel)
    pred, cost = read_document(kind, path, str(rel))
    ev, cl = claims_for(kind, str(rel), path, pred, cost)
    return ev, cl, cost
