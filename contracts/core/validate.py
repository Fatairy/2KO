"""Validate fixtures (or any bundle) against schema.json and check references.
    python -I contracts/core/validate.py [files...]   (default: fixtures/*.json)"""
import json, pathlib, sys
from jsonschema import Draft202012Validator
HERE = pathlib.Path(__file__).resolve().parent
v = Draft202012Validator(json.loads((HERE / "schema.json").read_text()))
files = [pathlib.Path(a) for a in sys.argv[1:]] or sorted((HERE / "fixtures").glob("*.json"))
bad = 0
ids = set()
bundles = [(f, json.loads(f.read_text())) for f in files]
for _, b in bundles:
    for k in ("evidence", "claims", "conflicts"):
        ids |= {x["id"] for x in b.get(k, [])}
for f, b in bundles:
    errs = list(v.iter_errors(b))
    for e in errs:
        print(f"{f.name}: {'/'.join(map(str, e.path))}: {e.message}")
    refs = [r for c in b.get("claims", []) for r in c["evidenceIds"]]
    refs += [r for c in b.get("conflicts", []) for r in c["claimIds"] + c["evidenceIds"]]
    refs += [r for d in b.get("decisions", []) for r in [d["targetId"], d["selectedClaimId"], *d["evidenceIds"]] if r]
    dangling = [r for r in refs if r not in ids]
    for r in dangling:
        print(f"{f.name}: dangling reference {r}")
    bad += len(errs) + len(dangling)
    print(f"{f.name}: {'OK' if not errs and not dangling else 'FAIL'}")
sys.exit(1 if bad else 0)
