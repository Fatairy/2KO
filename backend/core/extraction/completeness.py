"""Completeness test: do we extract every fact Acme's people need, not only the fields we asked for?

    python -I backend/core/extraction/cli.py completeness            # recall on the labelled set + page coverage audit

Three measures:
1. Spec: the facts Felix, Nils, Raj, Clara and Maren said they need, per document type (their replies of
   12 Dec, Karim/clients/<person>.md), and the claim field that carries each one. A fact with no field
   can never be found, so it's listed as a gap.
2. Recall on a hand-labelled set: every fact printed on 29 documents (OCs, scans, contracts, notices,
   quality documents, shipping papers), labelled by reading the page. A fact counts as found when a claim
   from that document has the field and the value. "absent" labels are facts the page does NOT state
   (an empty signature line, no RECEIVED stamp, no PO): a claim there is invented.
   Labels: experiments/extraction/completeness_labels.json (git-ignored: it holds Acme values).
3. Coverage audit, no labels needed: every number, date or code printed on a page that no claim's evidence
   box covers, grouped by line pattern. Run it on every import: a new supplier template shows up here first.
"""
import collections, json, os, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
LABELS = pathlib.Path(os.environ.get("TWOKO_COMPLETENESS_LABELS", REPO / "experiments/extraction/completeness_labels.json"))

# Acme's own lists (round two, 12 Dec), per document type: (who, fact, claim field or None = not printed / derived).
SPEC = {
    "oc": [("Felix, Nils", "PO number", "@subject"), ("Nils", "PO item", "@subject"), ("Felix, Nils", "Acme material number", "material"),
           ("Nils", "supplier part number", "material"), ("Nils", "supplier number", None), ("Felix, Nils", "quantity", "quantity"),
           ("Nils", "unit", None), ("Felix, Nils", "confirmed delivery date", "date"), ("Felix", "unit price and currency", "unit_price"),
           ("Felix", "Incoterm", "incoterm"), ("Felix", "payment terms", "payment_terms"), ("Felix", "split deliveries", None),
           ("Nils, Clara", "drawing revision", "drawing_revision"), ("Felix", "qualifications in the small print", "delivery_terms_note")],
    "scan": [("Raj", "supplier", "supplier"), ("Raj", "delivery note number", "@subject"), ("Raj", "delivery note date", "note_date"),
             ("Raj", "carrier", "carrier"), ("Raj", "vehicle or container reference", "vehicle_ref"), ("Raj", "arrival / receiving date", "received_date"),
             ("Raj", "part numbers", "material"), ("Raj", "quantity per line", "quantity"), ("Raj", "package count", "packages"),
             ("Raj", "who signed", "signed_by")],
    "quality": [("Clara", "part number and drawing revision", "drawing_revision_new"), ("Clara", "lot and PO reference", "po_number"),
                ("Clara", "inspection result and defects", "inspection_result"), ("Clara", "PPAP level and release status", "decision"),
                ("Clara", "conditional release start/end", None), ("Clara", "concession number and conditions", "decision"),
                ("Clara", "certificate scope and expiry", "expiry_date"), ("Clara", "the applicable change notice", "doc_number"),
                ("Clara", "named signatures with dates", "signed_by")],
    "contract": [("Maren", "price adjustment", "price_adjustment"), ("Maren", "lead time", "lead_time_days"), ("Maren", "liability", "liability"),
                 ("Maren", "delay damages", "delay_damages"), ("Maren", "termination", "termination"), ("Maren", "volume commitments", "volume_commitment"),
                 ("Maren", "change control", "change_control"), ("Maren", "expiry dates", "valid_until")],
}
NOT_ON_PAGE = {"supplier number": "not printed on OCs (only the supplier name)", "unit": "OCs print no unit column",
               "split deliveries": "derived: two lines of one material with different dates",
               "conditional release start/end": "no release document in the data yet"}


# ---------- matching ----------
def _norm(s):
    return re.sub(r"[^0-9a-z一-鿿가-힯]", "", str(s).lower())


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        from . import locator
        m = locator.NUM.search(str(v or ""))
        return max(locator.readings(m.group())) if m else None


def value_matches(label, claim):
    cv, q = claim.get("value"), claim.get("quote") or ""
    if isinstance(label, (int, float)):
        if isinstance(cv, (int, float)):
            return abs(float(cv) - label) < 1e-6
        from . import locator
        return any(abs(r - label) < 1e-6 for m in locator.NUM.finditer(str(cv or "")) for r in locator.readings(m.group()))
    label = str(label)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", label):
        return label in str(cv or "")
    if len(label) <= 2:  # a revision letter: the value itself, not somewhere in a long quote
        return bool(re.fullmatch(rf"(rev\.?\s*)?{re.escape(label)}", str(cv or "").strip(), re.I))
    return _norm(label) in _norm(cv) or _norm(label) in _norm(q)


def field_matches(label_field, claim):
    if label_field == "@subject":
        return True
    if label_field == "*":
        return True
    f = claim["field"].lower()
    lf = label_field.lower()
    return f == lf if "[" in lf else f.split("[")[0] == lf


def score(docs, claims_by_file):
    """-> rows [(kind, file, field, label, status, got)] with status found / wrong / missing / invented."""
    rows = []
    for d in docs:
        cl = claims_by_file.get(d["file"], [])
        for field, label in d["facts"]:
            if field == "@subject":
                hit = [c for c in cl if c["subject"]["id"] == str(label)]
                rows.append((d["kind"], d["file"], field, label, "found" if hit else "missing", sorted({c["subject"]["id"] for c in cl})[:3]))
                continue
            same_field = [c for c in cl if field_matches(field, c)]
            ok = [c for c in same_field if value_matches(label, c)]
            status = "found" if ok else ("wrong" if same_field and field != "*" else "missing")
            rows.append((d["kind"], d["file"], field, label, status, [c["value"] for c in same_field][:3]))
        for field in d.get("absent", []):
            bad = [c for c in cl if field_matches(field, c) and c["verification"] != "unverified"]
            rows.append((d["kind"], d["file"], field, None, "invented" if bad else "ok-absent", [c["value"] for c in bad][:3]))
    return rows


# ---------- coverage audit ----------
def coverage(bundle, root):
    """Printed numbers/codes per kind, and how many sit under a claim's evidence box."""
    from . import extract as X, locator as L
    byfile = collections.defaultdict(list)
    for e in bundle["evidence"]:
        byfile[e["file"]].append(e["locator"])
    tot, cov, unc = collections.Counter(), collections.Counter(), collections.defaultdict(collections.Counter)
    for f, locs in byfile.items():
        kind = X.kind_of(f)
        for l in L.layout_lines(str(root / f)):
            for m in L.NUM.finditer(l["text"]):
                if len(re.sub(r"\D", "", m.group())) < 2:
                    continue
                box = L._sub_box(l, *m.span())
                hit = any(x["page"] == l["page"] and not (box[2] < x["bbox"][0] or box[0] > x["bbox"][2] or box[3] < x["bbox"][1]
                                                          or box[1] > x["bbox"][3]) for x in locs)
                tot[kind] += 1; cov[kind] += hit
                if not hit:
                    unc[kind][re.sub(r"\d", "9", l["text"][:48])] += 1
    return tot, cov, unc


# ---------- report ----------
def run(bundle_path=None, verbose=True):
    from . import extract as X
    root = X.data_dir()
    if not LABELS.exists():
        print(f"[SKIP] completeness: no labels at {LABELS}")
        return None
    docs = json.loads(LABELS.read_text())["docs"]
    claims_by_file = {}
    for d in docs:
        if not (root / d["file"]).exists():
            print(f"  missing file {d['file']}"); continue
        _, cl, _ = X.extract_file(d["file"], root)
        claims_by_file[d["file"]] = cl
    rows = score(docs, claims_by_file)

    print("\n1. Acme's facts -> claim fields")
    for kind, facts in SPEC.items():
        gaps = [f"{fact} ({NOT_ON_PAGE.get(fact, 'no field')})" for _, fact, field in facts if field is None]
        print(f"  {kind:9} {len(facts) - len(gaps)}/{len(facts)} have a field" + (f"; no field: {', '.join(gaps)}" if gaps else ""))

    print("\n2. Recall on the labelled set (hand-labelled by reading each page)")
    by = collections.defaultdict(collections.Counter)
    for kind, f, field, label, status, got in rows:
        by[kind][status] += 1
    tot = collections.Counter()
    for kind, c in by.items():
        n = c["found"] + c["wrong"] + c["missing"]
        tot.update(c)
        print(f"  {kind:9} {c['found']}/{n} found ({c['found'] / max(1, n):.0%}), {c['wrong']} wrong value, {c['missing']} missing"
              + (f"; invented {c['invented']} of {c['invented'] + c['ok-absent']} facts the page doesn't state" if c["invented"] + c["ok-absent"] else ""))
    n = tot["found"] + tot["wrong"] + tot["missing"]
    print(f"  {'all':9} {tot['found']}/{n} found ({tot['found'] / max(1, n):.1%}), {tot['wrong']} wrong, {tot['missing']} missing, "
          f"{tot['invented']} invented")
    if verbose:
        for kind, f, field, label, status, got in rows:
            if status in ("wrong", "missing", "invented"):
                print(f"    {status:8} {pathlib.Path(f).name[:44]:44} {field:30} want {label!r:28} got {got}")

    if bundle_path and pathlib.Path(bundle_path).exists():
        print("\n3. Coverage audit: printed numbers and codes under a claim (whole bundle)")
        tot_, cov, unc = coverage(json.loads(pathlib.Path(bundle_path).read_text()), root)
        for kind in sorted(tot_):
            print(f"  {kind:9} {cov[kind]}/{tot_[kind]} ({cov[kind] / tot_[kind]:.0%})"
                  + ("   not covered, most often: " + "; ".join(f"{t.strip()} x{k}" for t, k in unc[kind].most_common(4)) if verbose else ""))
    return dict(found=tot["found"], total=n, wrong=tot["wrong"], missing=tot["missing"], invented=tot["invented"])


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
