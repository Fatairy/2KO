"""Recompute every run's summary from out/*.jsonl (adds the quote-value check to older runs) and print
the markdown comparison table.   python -I report.py [--json]"""
import glob, json, pathlib, sys, warnings
warnings.filterwarnings("ignore")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as R

rows = []
for fn in sorted(glob.glob(str(HERE / "out/*.jsonl"))):
    if fn.endswith("summary.jsonl"):
        continue
    tag = pathlib.Path(fn).stem
    res = [json.loads(l) for l in open(fn)]
    for r in res:
        if "error" in r:
            continue
        lines = None
        for f in r["fields"]:
            if "found" in f and "consistent" not in f:
                ref = f.get("ref") or ""
                if tag.split("_")[2] == "ids":
                    lines = lines or {l["id"]: l for l in R.layout_lines(str(R.DATA / r["file"]))}
                    ref = lines.get(str(ref).strip("[] "), {}).get("text")
                f["consistent"] = R.consistent(f["pred"], ref)
    rows.append(json.loads(R.summarize(tag, res)))

if "--json" in sys.argv:
    print(json.dumps(rows, indent=1)); sys.exit()
order = {"oc": 0, "scan": 1, "contract": 2}
rows.sort(key=lambda r: (order[r["tag"].split("_")[0]], r["tag"]))
print("| Set | Model | Variant | Detail / prompt | Value acc. | Quote found verbatim | Box IoU≥0.5 | Correct + boxed | Wrong values caught by quote check | Acc. of auto-accepted | Hand-checked 3 | Late flags (3) | $/page | s/doc | tok in/doc |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    p = r["tag"].split("_"); d = "/".join(p[3:])
    print(f"| {p[0]} | {p[1]} | {p[2]} | {d} | {r['value_acc']:.1%} | {r['quote_found']:.0%} | {r['box_hit']:.0%} | {r['correct_and_boxed']:.1%} | "
          f"{r.get('wrong_caught_by_check', '')} | {r.get('auto_accept_acc', 0):.1%} | {r.get('hand_checked', '')} | {r.get('late_flags', '')} | "
          f"${r['usd_per_page']:.5f} | {r['sec_per_doc']} | {r['tok_in_per_doc']} |" + (f" errors {r['errors']}" if r["errors"] else ""))
