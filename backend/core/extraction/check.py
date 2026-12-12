"""Acceptance checks for an extraction bundle.

    python -I backend/core/extraction/cli.py check [Karim/data/derived/claims_extraction.json]

1. Schema: the bundle validates against contracts/core/schema.json, with no dangling evidence ids.
2. Fixtures: every claim in contracts/core/fixtures/located-examples.json whose file was extracted is
   reproduced: same subject, field and value, and an evidence box with IoU >= 0.5 against the fixture box.
3. Felix's answer key: comparing the extracted OC dates with SAP promised_date gives exactly the lines in
   contracts/core/fixtures/oc-later-than-sap.json (checked when every OC was extracted).
4. Completeness (completeness.py): on the hand-labelled set, at least 95% of the facts Acme's people need are
   claims with the right value, and nothing the page doesn't state is claimed. Skipped without the labels file.
"""
import csv, json, pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[3]
CORE = REPO / "contracts/core"


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy; u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def run(path):
    from . import extract as X
    b = json.loads(pathlib.Path(path).read_text())
    ev = {e["id"]: e for e in b["evidence"]}
    fails = 0

    # 1. schema
    try:
        from jsonschema import Draft202012Validator
        errs = list(Draft202012Validator(json.loads((CORE / "schema.json").read_text())).iter_errors(b))
        for e in errs[:10]:
            print(f"  schema: {'/'.join(map(str, e.path))}: {e.message}")
        dangling = [i for c in b["claims"] for i in c["evidenceIds"] if i not in ev]
        print(f"[{'OK' if not errs and not dangling else 'FAIL'}] schema: {len(errs)} errors, {len(dangling)} dangling evidence ids")
        fails += bool(errs or dangling)
    except ImportError:
        print("[SKIP] schema: pip install jsonschema")

    # 2. located fixtures
    fx = json.loads((CORE / "fixtures/located-examples.json").read_text())
    fev = {e["id"]: e for e in fx["evidence"]}
    files = {e["file"] for e in b["evidence"]}
    for c in fx["claims"]:
        boxes = [fev[i] for i in c["evidenceIds"] if fev[i]["locator"]["kind"] == "page_box"]
        if not boxes or boxes[0]["file"] not in files:
            continue
        mine = [m for m in b["claims"] if m["subject"] == c["subject"] and m["field"] == c["field"] and m["value"] == c["value"]]
        best = max((iou(ev[i]["locator"]["bbox"], boxes[0]["locator"]["bbox"]) for m in mine for i in m["evidenceIds"]), default=0)
        same_verif = any(m["verification"] == c["verification"] for m in mine)
        ok = mine and best >= 0.5 and same_verif
        print(f"[{'OK' if ok else 'FAIL'}] fixture {c['id']}: {'found' if mine else 'missing'}, box IoU {best:.2f}"
              f"{'' if same_verif or not mine else ', verification ' + mine[0]['verification'] + ' != ' + c['verification']}")
        fails += not ok

    # 3. later-than-SAP OC lines
    root = X.data_dir()
    n_ocs = sum(1 for _ in root.glob("suppliers/*/order_confirmations/*.pdf"))
    oc_files = {e["file"] for e in b["evidence"] if "/order_confirmations/" in e["file"]}
    if len(oc_files) == n_ocs:
        sap = {f"{r['po_number']}/{r['po_line']}": r for r in csv.DictReader(open(root / "acme/erp/purchase_orders_2025H2-2026.csv"))}
        later = sorted(c["subject"]["id"] for c in b["claims"] if c["field"] == "date" and c["milestone"] == "confirmed"
                       and c["subject"]["id"] in sap and str(c["value"]) > (sap[c["subject"]["id"]]["promised_date"] or "9999"))
        key = sorted({c["subject"]["id"] for c in json.loads((CORE / "fixtures/oc-later-than-sap.json").read_text())["claims"]})
        ok = later == key
        print(f"[{'OK' if ok else 'FAIL'}] OC dates later than SAP: {later} (answer key {key})")
        fails += not ok
    else:
        print(f"[SKIP] OC dates later than SAP: {len(oc_files)} of {n_ocs} OCs in the bundle")

    # 4. completeness on the labelled set
    from . import completeness
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        r = completeness.run(None, verbose=False)
    if r is None:
        print(f"[SKIP] completeness: no labels at {completeness.LABELS}")
    else:
        ok = r["found"] >= 0.95 * r["total"] and r["invented"] == 0
        print(f"[{'OK' if ok else 'FAIL'}] completeness: {r['found']}/{r['total']} labelled facts found ({r['found'] / r['total']:.1%}), "
              f"{r['wrong']} wrong, {r['missing']} missing, {r['invented']} invented (details: cli.py completeness)")
        fails += not ok
    return 1 if fails else 0


if __name__ == "__main__":
    from . import extract as X
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else X.data_dir().parents[1] / "derived/claims_extraction.json"))
