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
PROMPT_VERSION = "s1-v4"  # bump when PROMPTS or SCHEMAS change: it invalidates the cache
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
KINDS = ("oc", "scan", "contract", "notice", "quality", "shipping")


def kind_of(rel):
    rel = str(rel); name = pathlib.Path(rel).name
    if "/order_confirmations/" in rel and rel.endswith(".pdf"):
        return "oc" if name.startswith("OA") else "shipping"  # packing lists and shipping advices are filed with the OCs
    if "/receiving/" in rel and rel.lower().endswith((".jpg", ".jpeg", ".png")):
        return "scan"
    if "/receiving/" in rel and rel.endswith(".pdf"):
        return "quality"  # incoming inspection reports
    if "/contracts/" in rel and rel.endswith(".pdf"):
        return "contract"
    if "/notices/" in rel and rel.endswith(".pdf"):
        return "notice"
    if "/context/engineering_change" in rel and rel.endswith(".pdf"):
        return "quality"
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
    "scan": ("This is a scanned delivery note received at a plant. For each material line give the quantity as printed "
             "and the quantity that counts (accepted_quantity): if a printed number is crossed out and a handwritten "
             "number is written next to it, the handwritten one counts. Read numbers under stamps carefully. "
             "material = the material / part code as printed."),
    "oc": ("Extract this supplier order confirmation. Header: PO number, order date, Incoterm with place (e.g. 'FOB Yantian'), "
           "payment terms (e.g. 'NET30'). One entry per line item. `item` is the item number only (e.g. 00010). Dates as YYYY-MM-DD."),
    "contract": ("Extract these supply-agreement terms: contract number, start and end date (YYYY-MM-DD), Incoterm with "
                 "place (e.g. 'FOB Yantian'), payment terms (e.g. 'NET30'), currency code, and every Annex A part row "
                 "(material = the part code only) with its price, MOQ and lead time in days (empty quote if not printed)."),
    "notice": "This is a notice from a supplier to Acme. Extract who sent it, its date, and every fact it states.",
    "quality": "This is a quality or engineering document (change notice, inspection report, certificate, release). Extract every fact.",
    "shipping": "This is a shipping document (packing list or shipping advice). Extract the transport reference, the PO and every fact.",
}

# Every fact Acme's people said they need, by document type (Karim/clients/<person>.md, 12 Dec, round two).
# Fixed schema fields cover the core numbers; everything else comes back as `facts` with one of these topics.
TOPICS = {
    "oc": {
        "drawing_revision": "drawing revision the parts are made to (value = the revision letter, e.g. 'B')",
        "delivery_terms_note": "small print on delivery terms that differ from the header, e.g. 'EXW ... DDP is not agreed', freight added to the invoice",
        "price_note": "a price condition or revised price in a note",
        "included_parts": "parts or materials included in another part's price (value = the included part code)",
        "shipment": "shipment details: carrier, air waybill, container, loading or delivery date (value = the reference or carrier name)",
        "quality_status": "supplier or part approval status, PPAP, certificates",
        "capacity_qualification": "any qualification of the confirmation: subject to capacity, partial delivery, estimate",
        "other_note": "any other note or footnote",
    },
    "scan": {
        "supplier": "supplier name",
        "note_date": "delivery note date (YYYY-MM-DD)",
        "received_date": "date in Acme's RECEIVED stamp or handwritten arrival date (YYYY-MM-DD); leave out if there is none",
        "carrier": "carrier / forwarder name (Przewoźnik / 承运 / 운송 / Carrier)",
        "vehicle_ref": "vehicle, truck plate or container reference",
        "packages": "total number of packages (Opak. / 件数 / 박스 / Packages)",
        "gross_weight": "gross weight in kg (number only)",
        "unit": "unit of measure of the quantity (PCS, ...)",
        "signed_by": "name signed or written as receiver; leave out if the field is empty",
        "remarks": "anything written under remarks (Uwagi / 备注 / 비고 / Remarks)",
    },
    "contract": {
        "price_adjustment": "how and when prices may change (value = the key term, e.g. '60 days' written notice', 'fixed for the calendar year')",
        "delay_damages": "late-delivery damages (value = rate and cap, e.g. '0.5 % per week, capped at 5 %')",
        "liability": "liability limits and insurance",
        "termination": "termination rights and notice periods",
        "renewal": "renewal or extension deadlines and what applies without renewal",
        "volume_commitment": "capacity reservation, forecast or volume commitments",
        "change_control": "process / site / sub-supplier change approval (PCN), PPAP level",
        "drawing_rule": "which drawing revision or artwork the supplier must make to",
        "holiday_shutdown": "plant shutdowns, e.g. Chinese New Year",
        "rush_orders": "rush or express orders",
        "quality_requirement": "conditional release, certification, serial-supply approval",
        "sub_suppliers": "named sub-suppliers of critical material",
        "part_number_xref": "supplier part number for an Acme part (refers_to = the Acme part, value = the supplier's part number)",
        "waiver": "anything Acme waives or settles by signing",
        "signed_date": "signature date of either party (YYYY-MM-DD)",
        "other_term": "any other commercial term a buyer would act on",
    },
    "notice": {
        "notice_date": "date of the notice (YYYY-MM-DD)",
        "effective_from": "date the change takes effect (YYYY-MM-DD)",
        "respond_by": "deadline for Acme's answer or orders (YYYY-MM-DD, add the time if printed)",
        "old_unit_price": "current price per part (refers_to = the part)", "new_unit_price": "new price per part (refers_to = the part)",
        "old_lead_time_days": "current lead time in days per part", "new_lead_time_days": "new lead time in days per part",
        "downtime_from": "start of a plant or line shutdown (refers_to = the machine or line)",
        "downtime_until": "end of a plant or line shutdown (refers_to = the machine or line)",
        "capacity_during": "capacity available during the shutdown",
        "applies_to_confirmed_orders": "whether the change applies to purchase orders already confirmed",
        "reason": "the reason given",
        "other": "any other fact a buyer would act on",
    },
    "quality": {
        "doc_number": "document number (ECN, report, certificate)",
        "part_number": "part number the document is about (value = the code; one entry per part)",
        "released_date": "release date (YYYY-MM-DD)", "effective_date": "effective date (YYYY-MM-DD)",
        "drawing_revision_old": "old drawing revision per part", "drawing_revision_new": "new drawing revision per part",
        "use_up_rule": "what happens to parts made to the old revision",
        "supplier_confirmation": "what suppliers must confirm, and how",
        "reason": "reason for the change or finding",
        "goods_receipt": "goods receipt number", "goods_receipt_date": "goods receipt date (YYYY-MM-DD)",
        "po_number": "purchase order number", "lot_size": "lot size", "sample_size": "sample size", "defective": "number of defective parts",
        "inspection_result": "the verdict in words and the standard it was judged against (e.g. 'does not meet AQL 1.0')",
        "decision": "every decision or condition stated, one entry each: blocking, booking to stock, concession and who must sign it, release",
        "expiry_date": "certificate or release expiry (YYYY-MM-DD)",
        "signed_by": "named signer, inspector or quality release",
        "other": "any other fact",
    },
    "shipping": {
        "carrier": "carrier or shipping line", "route": "route or ports (e.g. 'Yantian - Hamburg')",
        "dispatch_date": "departure / ETD / shipped date (YYYY-MM-DD)", "dock_eta": "expected delivery at the Acme plant (YYYY-MM-DD)",
        "quantity": "quantity shipped per part", "packages": "cartons, pallets or packages", "gross_weight": "gross weight in kg",
        "drawing_revision": "drawing revision per part", "balance": "quantity still open per part",
        "other": "any other fact",
    },
}
NUMERIC_TOPICS = {"packages", "gross_weight", "lot_size", "sample_size", "defective", "quantity", "balance",
                  "old_unit_price", "new_unit_price", "old_lead_time_days", "new_lead_time_days"}
FACTS_PROMPT = (" In `facts` list every other fact printed on the document that matches one of the topics below: one entry per "
                "fact, and one per part when it differs per part. value = the fact itself, short: a date as YYYY-MM-DD, a number "
                "without thousands separators, a code, or a short phrase copied from the text. refers_to = the part / material code "
                "(or machine) the fact is about, '' if it is about the whole document. Never invent a fact that is not printed: "
                "leave a topic out when the document doesn't state it (e.g. an empty signature line).\nTopics:\n")


def _ev(vtype):
    return {"type": "object", "additionalProperties": False, "required": ["value", "quote"],
            "properties": {"value": {"type": vtype}, "quote": {"type": "string", "description": "exact text as printed"}}}


def _obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


S = {"type": "string"}


def _facts(kind):
    return {"type": "array", "items": _obj({"topic": {"type": "string", "enum": list(TOPICS[kind])}, "refers_to": S,
                                             "value": S, "quote": {"type": "string", "description": "exact text as printed"}})}


SCHEMAS = {
    "oc": _obj({"oc_number": _ev("string"), "po_number": _ev("string"), "order_date": _ev("string"), "incoterm": _ev("string"),
                "payment_terms": _ev("string"), "lines": {"type": "array", "items": _obj({
        "item": S, "material": S, "quantity": _ev("number"), "unit_price": _ev("number"), "currency": S,
        "confirmed_date": _ev("string")})}, "facts": _facts("oc")}),
    "scan": _obj({"delivery_note": _ev("string"), "po_number": _ev("string"), "lines": {"type": "array", "items": _obj({
        "material": S, "printed_quantity": _ev("number"), "accepted_quantity": _ev("number"),
        "correction": {"type": "string", "enum": ["none", "handwritten_correction", "crossed_out", "obscured_by_stamp", "other"]}})},
        "facts": _facts("scan")}),
    "contract": _obj({"contract_no": _ev("string"), "start_date": _ev("string"), "end_date": _ev("string"),
                      "incoterm": _ev("string"), "payment_terms": _ev("string"), "currency": _ev("string"),
                      "prices": {"type": "array", "items": _obj({"material": S, "price": _ev("number"), "moq": _ev("string"),
                                                                 "lead_time_days": _ev("string")})},
                      "facts": _facts("contract")}),
    "notice": _obj({"supplier": _ev("string"), "facts": _facts("notice")}),
    "quality": _obj({"doc_type": {"type": "string", "enum": ["engineering_change", "inspection_report", "certificate", "release", "other"]},
                     "facts": _facts("quality")}),
    "shipping": _obj({"doc_type": {"type": "string", "enum": ["packing_list", "shipping_advice", "other"]},
                      "transport_id": _ev("string"), "po_number": _ev("string"),
                      "lines": {"type": "array", "items": _obj({"material": S, "quantity": _ev("number")})},
                      "facts": _facts("shipping")}),
}


def model_input(kind, path):
    topics = "\n".join(f"- {t}: {d}" for t, d in TOPICS[kind].items())
    content = [{"type": "input_text", "text": PROMPTS[kind] + NUMBERS + QUOTE + FACTS_PROMPT + topics}]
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


ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def date_forms(iso):
    """The ways a date can be printed: 2026-12-04 -> 04.12.2026, 12/04/2026, 2026/12/04, 4 December 2026, ..."""
    y, m, d = iso.split("-")
    forms = {f"{y}-{m}-{d}", f"{d}.{m}.{y}", f"{m}/{d}/{y}", f"{d}/{m}/{y}", f"{y}/{m}/{d}", f"{y}.{m}.{d}",
             f"{int(d)}{MONTHS[int(m) - 1]}{y}", f"{MONTHS[int(m) - 1]}{int(d)},{y}", f"{y}年{int(m)}月{int(d)}日"}
    return forms


def consistent(value, quote):
    """Can the value be read from its own quote? Caught every wrong value in the experiments (e.g. 6.9 for '6.0900')."""
    if value in (None, "") or not quote:
        return False
    if isinstance(value, (int, float)):
        return bool(locator.number_spans(quote, float(value)))
    if ISO.fullmatch(str(value)[:10]) and any(d in re.sub(r"\s", "", quote) for d in date_forms(str(value)[:10])):
        return True
    v, q = re.sub(r"\W", "", str(value)).lower(), re.sub(r"\W", "", str(quote)).lower()
    return v in q or (bool(re.sub(r"\D", "", v)) and re.sub(r"\D", "", v) in re.sub(r"\D", "", q))


WORD = re.compile(r"[^\W\d_]{3,}")


def consistent_phrase(value, quote):
    """For clause and note facts, where the value is a short summary of its quote: every number in the value
    must be printed in the quote, and at least half its words appear there (yes/no answers pass)."""
    if value in (None, "") or not quote:
        return False
    v, q = str(value), str(quote)
    if v.strip().lower() in ("yes", "no", "true", "false"):
        return True
    for d in ISO.findall(v):  # a date in the value must be printed in the quote, in any format
        if not consistent(d, q):
            return False
        v = v.replace(d, " ")
    qd = {r for m in locator.NUM.finditer(q) for r in locator.readings(m.group())}
    for m in locator.NUM.finditer(v):
        if not locator.readings(m.group()) & qd:
            return False
    words = [w.lower() for w in WORD.findall(v)]
    ql = q.lower()
    return not words or sum(w[:5] in ql for w in words) >= len(words) / 2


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
            verification=None, meaning=None, phrase=False):
        value = _num(ev.get("value"))
        quote = ev.get("quote") or None
        notes = [meaning] if meaning else []
        hit = locator.locate(self.path, quote, value, anchor) if value not in (None, "") else None
        ok = consistent_phrase(value, quote) if phrase else consistent(value, quote)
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
            if hit["how"] == "quote-start":
                notes.append("clause located by its first words")
            if hit["how"] == "fuzzy":
                notes.append(f"located approximately (OCR read {hit['text']!r}); a person checks it")
        else:
            notes.append("not found in the source; a person checks it")
        if not ok:
            notes.append(f"value {value!r} can't be read from its quote {quote!r}; a person checks it")
        if verification is None:
            verification = "verified" if hit and ok and hit["how"] != "fuzzy" else "unverified"
        self.claims.append(dict(id=claim_id, subject=subject, field=field, value=value, valueType=value_type, unit=unit,
            milestone=milestone, quote=quote, evidenceIds=ev_ids,
            extractedBy=dict(method="llm", model=MODEL, promptVersion=PROMPT_VERSION, costUsd=self.per_claim),
            verification=verification, meaning="; ".join(notes) or None))


def claims_for(kind, rel, path, pred, cost):
    pred = clean_codes(json.loads(json.dumps(pred)))
    if kind == "oc":
        po, oc = str(pred["po_number"]["value"]).strip(), str(pred["oc_number"]["value"]).strip()
        b = _Builder(rel, path, kind, cost, len(pred["lines"]) * (7 + len(pred.get("facts", []))))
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
            b.add(f"{base}:material:oc", subj, "material", {"value": l["material"], "quote": l["material"]}, "string",
                  anchor=a, verification=v, meaning=m + "; part number as the supplier prints it")
            # header terms hold for every line of the PO (SAP keeps them per PO, conflicts compare per line)
            for f, vt in (("order_date", "date"), ("incoterm", "string"), ("payment_terms", "string")):
                b.add(f"{base}:{f}:oc", subj, f, pred[f], vt, meaning=f"OC {oc} header")
            for x in pred.get("facts", []):
                if x["refers_to"] and x["refers_to"] not in l["material"] and any(x["refers_to"] in m2["material"] for m2 in pred["lines"]):
                    continue  # a note about another line's part
                _fact(b, f"{base}", subj, x, f"OC {oc} note", suffix=":oc")
    elif kind == "scan":
        dn = str(pred["delivery_note"]["value"]).strip() or pathlib.Path(rel).stem.split("_", 1)[-1]
        subj = {"type": "delivery_note", "id": dn}
        b = _Builder(rel, path, kind, cost, 1 + 3 * len(pred["lines"]) + len(pred.get("facts", [])))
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
            b.add(f"clm:delivery_note:{dn}:material{tag}", subj, "material", {"value": l["material"], "quote": l["material"]},
                  "string", meaning="part number as printed on the note")
        for x in pred.get("facts", []):
            ms = {"received_date": "received", "note_date": "dispatch"}
            _fact(b, f"clm:delivery_note:{dn}", subj, x, "delivery note", milestone=ms.get(x["topic"]),
                  meaning_extra={"note_date": "the supplier's note date: says little about arrival (Raj)",
                                 "received_date": "Acme's receiving stamp or handwritten arrival date"}.get(x["topic"]))
    elif kind == "notice":
        sup = pathlib.Path(rel).parts[1].split("_")[0] if len(pathlib.Path(rel).parts) > 1 else "?"
        subj = {"type": "supplier", "id": sup}
        b = _Builder(rel, path, kind, cost, len(pred["facts"]))
        for x in pred["facts"]:
            _fact(b, f"clm:supplier:{sup}", subj, x, f"notice {pathlib.Path(rel).stem}", suffix=f":{pathlib.Path(rel).stem}")
    elif kind == "quality":
        facts = pred["facts"]
        gr = next((x["value"] for x in facts if x["topic"] == "goods_receipt" and re.search(r"\d{6,}", x["value"])), None)
        b = _Builder(rel, path, kind, cost, len(facts))
        doc = next((x["value"] for x in facts if x["topic"] == "doc_number"), pathlib.Path(rel).stem)
        for x in facts:
            if gr:
                subj = {"type": "goods_receipt", "id": re.search(r"\d{6,}", gr).group()}
            else:
                subj = {"type": "material", "id": x["refers_to"] or "*"}
            _fact(b, f"clm:{subj['type']}:{subj['id']}", subj, x, f"{pred['doc_type'].replace('_', ' ')} {doc}",
                  suffix=f":{pathlib.Path(rel).stem}")
    elif kind == "shipping":
        tid = re.sub(r"\s", "", str(pred["transport_id"].get("value") or "")) or pathlib.Path(rel).stem
        subj = {"type": "shipment", "id": tid}
        base = f"clm:shipment:{tid}"
        b = _Builder(rel, path, kind, cost, 2 + 2 * len(pred["lines"]) + len(pred["facts"]))
        b.add(f"{base}:transport_id", subj, "transport_id", pred["transport_id"], "string",
              meaning=f"{pred['doc_type'].replace('_', ' ')}: container or air waybill")
        if re.search(r"\d{6,}", str(pred["po_number"].get("value") or "")):
            b.add(f"{base}:po_number", subj, "po_number", pred["po_number"], "string")
        for l in pred["lines"]:
            b.add(f"{base}:quantity[{l['material']}]", subj, f"quantity[{l['material']}]", l["quantity"], "number", "pcs",
                  meaning="shipped quantity")
            b.add(f"{base}:material[{l['material']}]", subj, "material", {"value": l["material"], "quote": l["material"]}, "string")
        for x in pred["facts"]:
            _fact(b, base, subj, x, pred["doc_type"].replace("_", " "),
                  milestone={"dispatch_date": "dispatch", "dock_eta": "dock_eta"}.get(x["topic"]))
    else:
        sup = pathlib.Path(rel).parts[1].split("_")[0] if len(pathlib.Path(rel).parts) > 1 else "?"
        subj = {"type": "contract", "id": f"{sup}:{pathlib.Path(rel).name}"}
        base = f"clm:contract:{subj['id']}"
        b = _Builder(rel, path, kind, cost, 6 + 3 * len(pred["prices"]) + len(pred.get("facts", [])))
        for f, field, vt in (("contract_no", "contract_no", "string"), ("start_date", "valid_from", "date"),
                             ("end_date", "valid_until", "date"), ("incoterm", "incoterm", "string"),
                             ("payment_terms", "payment_terms", "string"), ("currency", "currency", "string")):
            if str(pred[f].get("value") or "").strip() or pred[f].get("quote"):
                b.add(f"{base}:{field}", subj, field, pred[f], vt)
        cur = pred["currency"].get("value") or None
        for p in pred["prices"]:
            b.add(f"{base}:unit_price[{p['material']}]", subj, f"unit_price[{p['material']}]", p["price"], "number", cur,
                  anchor=p["material"] if p["material"].startswith(("CMP-", "PR-", "DG-")) else None,
                  meaning=f"Annex A price of {p['material']}")
            for f, unit in (("moq", "pcs"), ("lead_time_days", "days")):
                if p.get(f, {}).get("quote") and re.search(r"\d", str(p[f].get("value"))):
                    b.add(f"{base}:{f}[{p['material']}]", subj, f"{f}[{p['material']}]", _as_number(p[f]), "number", unit,
                          anchor=p["material"] if p["material"].startswith(("CMP-", "PR-", "DG-")) else None,
                          meaning=f"Annex A {f.replace('_', ' ')} of {p['material']}")
        for x in pred.get("facts", []):
            _fact(b, base, subj, x, "contract clause")
    return list(b.evidence.values()), b.claims


def _as_number(ev):
    """'5,000' / '70d' / '63 days' -> 5000 / 70 / 63 (the quote stays as printed)."""
    m = locator.NUM.search(str(ev.get("value") or ""))
    if not m:
        return dict(ev, value=None)
    rs = sorted(locator.readings(m.group()))
    v = rs[-1] if re.fullmatch(r"\d{1,3}([ .,]\d{3})+", m.group()) else float(m.group().replace(",", "."))
    return dict(ev, value=v)


def _fact(b, base, subj, x, where, suffix="", milestone=None, meaning_extra=None):
    """One `facts` entry -> one claim: field = topic, or topic[part] when it is about one part."""
    topic, ref = x["topic"], (x.get("refers_to") or "").strip()
    if not str(x.get("value") or "").strip() or not re.search(r"\w", str(x["value"])):
        return
    field = f"{topic}[{ref}]" if ref and subj.get("id") != ref and subj["type"] in ("contract", "supplier", "shipment", "goods_receipt") else topic
    ev = {"value": x["value"], "quote": x.get("quote")}
    vt = "string"
    if topic in NUMERIC_TOPICS:
        ev, vt = _as_number(ev), "number"
        if ev["value"] is None:
            ev, vt = {"value": x["value"], "quote": x.get("quote")}, "string"
    elif ISO.fullmatch(str(x["value"]).strip()[:10] or "") and len(str(x["value"]).strip()) <= 16:
        vt = "date" if len(str(x["value"]).strip()) == 10 else "string"
        dotted = re.findall(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{4})(?!\d)", str(x.get("quote") or ""))
        if vt == "date" and len(dotted) == 1 and not consistent(ev["value"], ev["quote"]):
            d, m, y = dotted[0]  # a dotted date is day.month.year (Acme's RECEIVED stamp, Polish notes): models read it as US
            ev = dict(ev, value=f"{y}-{int(m):02d}-{int(d):02d}")
            where += "; date taken from the quote as day.month.year"
    if subj["type"] == "material" and ref:
        subj = {"type": "material", "id": ref}
    meaning = f"{where}; {topic.replace('_', ' ')}" + (f" of {ref}" if ref else "") + (f"; {meaning_extra}" if meaning_extra else "")
    b.add(f"{base}:{field}{suffix}", subj, field, ev, vt, milestone=milestone, meaning=meaning, phrase=(vt == "string"))


def extract_file(rel, root=None):
    """One document -> (evidence, claims, cost record)."""
    root = root or data_dir()
    kind = kind_of(rel)
    if not kind:
        raise ValueError(f"not a document the extractor reads: {rel}")
    path = str(root / rel)
    pred, cost = read_document(kind, path, str(rel))
    ev, cl = claims_for(kind, str(rel), path, pred, cost)
    return ev, cl, cost
