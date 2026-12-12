"""Extract claims from Acme documents into one contracts/core bundle (Evidence + Claim).

    python -I backend/core/extraction/cli.py --all                      # every OC, scan and contract (~$0.19 once, then cached)
    python -I backend/core/extraction/cli.py --only scan --limit 5
    python -I backend/core/extraction/cli.py suppliers/SUP-0010_.../OA26312573_4500318980.pdf
    python -I backend/core/extraction/cli.py --all --cached-only        # no API calls: only files already read

Writes .local/derived/claims_extraction.json under the repo root by default (git-ignored: it holds Acme values), then
checks it with backend/core/extraction/check.py.
"""
import argparse, concurrent.futures as cf, json, pathlib, sys, time

from . import extract as X
from . import locator
from .. import observability as tracing


def main():
    ap = argparse.ArgumentParser(prog="python -I backend/core/extraction/cli.py")
    ap.add_argument("files", nargs="*", help="paths relative to ACME_DATA_DIR")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", choices=["oc", "scan", "contract"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--cached-only", action="store_true", help="skip files the model hasn't read yet (no spend)")
    a = ap.parse_args()
    root = X.data_dir()
    files = a.files or (X.all_documents(root) if a.all or a.only else [])
    if not files:
        ap.error("give files, --all or --only")
    if a.only:
        files = [f for f in files if X.kind_of(f) == a.only]
    if a.limit:
        files = files[:a.limit]
    if a.cached_only:
        import hashlib
        def cached(f):
            h = hashlib.sha256(open(root / f, "rb").read()).hexdigest()
            return (X.CACHE / f"{h[:24]}_{X.MODEL}_{X.PROMPT_VERSION}.json").exists()
        files = [f for f in files if cached(f)]
    t0 = time.time()
    # OCR is not thread-safe enough to trust: warm its cache first, one file at a time
    for f in files:
        p = str(root / f)
        if not locator.is_text_pdf(p):
            locator.layout_lines(p)
    evidence, claims, spent, fresh, errors = {}, [], 0.0, 0, []

    def one(f):
        try:
            return f, X.extract_file(f, root), None
        except Exception as e:  # one bad file must not stop the import
            return f, None, repr(e)[:300]

    with cf.ThreadPoolExecutor(a.workers) as ex:
        for f, res, err in ex.map(one, files):
            if err:
                errors.append((f, err)); continue
            ev, cl, cost = res
            for e in ev:
                evidence.setdefault(e["id"], e)
            seen = {c["id"] for c in claims}
            for c in cl:
                base, n = c["id"], 2
                while c["id"] in seen:  # same subject + field twice in one bundle: keep both, never overwrite
                    c["id"] = f"{base}#{n}"; n += 1
                seen.add(c["id"]); claims.append(c)
            if not cost.get("cached"):
                spent += cost.get("usd") or 0; fresh += 1
    out = pathlib.Path(a.out) if a.out else X.default_out()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(evidence=list(evidence.values()), claims=claims), indent=1, ensure_ascii=False))
    v = {k: sum(c["verification"] == k for c in claims) for k in ("verified", "unverified", "superseded")}
    print(f"{len(files)} files ({fresh} read by {X.MODEL}, {len(files) - fresh - len(errors)} from cache), "
          f"{len(claims)} claims {v}, {len(evidence)} evidence, ${spent:.4f} this run, {time.time() - t0:.0f}s")
    print(f"total OpenAI spend ${X.costlog.total_spent():.2f} of ${X.costlog.BUDGET:.0f}   -> {out}")
    for f, e in errors:
        print(f"ERROR {f}: {e}", file=sys.stderr)
    from . import check
    tracing.flush()
    sys.exit(check.run(out) or (1 if errors else 0))


if __name__ == "__main__":
    main()
