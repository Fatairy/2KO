"""Shared OpenAI cost log for the whole 2KO project.

Every OpenAI call in the project should go through `tracked(...)` or call `log_usage(...)`
(import: `from backend.core import costlog`, or put backend/core on sys.path)
after the call. Each call appends one JSON line with model, tokens in / cached / out /
reasoning, dollars, the file it was about, and the running total against the budget.

    from costlog import tracked
    r = tracked(client.responses.create, file="OA26312573_4500318980.pdf", task="oc-extract",
                model="gpt-4.1-mini", input=[...])

    python -I costlog.py                 # summary: total vs budget, by model / task / file
    python -I costlog.py --tail 20       # last 20 calls

Config (env):
  TWOKO_COST_LOG     log path (default ~/.2ko/openai_costs.jsonl, one log shared by every worktree)
  TWOKO_BUDGET_USD   budget (default 50)
  TWOKO_HARD_STOP    on by default: refuse calls once the logged total reaches the budget; set "0" to allow

Prices live in ONE place: openai_prices.json next to this file. Verify them against
https://openai.com/api/pricing before trusting the dollars; unknown models log cost=null.
"""
import json, os, pathlib, sys, time, threading

HERE = pathlib.Path(__file__).resolve().parent
PRICES_FILE = HERE / "openai_prices.json"
LOG = pathlib.Path(os.environ.get("TWOKO_COST_LOG", pathlib.Path.home() / ".2ko/openai_costs.jsonl"))
BUDGET = float(os.environ.get("TWOKO_BUDGET_USD", "50"))
_lock = threading.Lock()


def prices():
    return json.loads(PRICES_FILE.read_text())


def price_for(model):
    table = prices()["models"]
    if model in table:
        return table[model]
    # dated snapshots like gpt-4.1-mini-2025-04-14 -> gpt-4.1-mini
    best = max((m for m in table if model.startswith(m)), key=len, default=None)
    return table.get(best)


def usage_numbers(usage):
    """Works for Responses API (input_tokens/output_tokens) and Chat Completions (prompt_/completion_)."""
    g = (lambda o, k: getattr(o, k, None) if not isinstance(o, dict) else o.get(k))
    tin = g(usage, "input_tokens") or g(usage, "prompt_tokens") or 0
    tout = g(usage, "output_tokens") or g(usage, "completion_tokens") or 0
    det_in = g(usage, "input_tokens_details") or g(usage, "prompt_tokens_details")
    det_out = g(usage, "output_tokens_details") or g(usage, "completion_tokens_details")
    cached = (g(det_in, "cached_tokens") if det_in else 0) or 0
    reasoning = (g(det_out, "reasoning_tokens") if det_out else 0) or 0
    return int(tin), int(cached), int(tout), int(reasoning)


def cost_usd(model, tin, cached, tout, batch=False):
    p = price_for(model)
    if not p:
        return None
    c = ((tin - cached) * p["input"] + cached * p.get("cached_input", p["input"]) + tout * p["output"]) / 1e6
    return c * (prices().get("batch_discount", 0.5) if batch else 1)


def total_spent():
    if not LOG.exists():
        return 0.0
    return sum((json.loads(l).get("usd") or 0) for l in LOG.read_text().splitlines() if l.strip())


def log_usage(model, usage, file=None, task=None, seconds=None, batch=False, extra=None):
    tin, cached, tout, reasoning = usage_numbers(usage)
    usd = cost_usd(model, tin, cached, tout, batch)
    with _lock:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        running = total_spent() + (usd or 0)
        rec = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), model=model, task=task, file=file,
                   tokens_in=tin, tokens_cached=cached, tokens_out=tout, tokens_reasoning=reasoning,
                   usd=round(usd, 6) if usd is not None else None, seconds=seconds,
                   running_usd=round(running, 4), budget_usd=BUDGET, **(extra or {}))
        with LOG.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if running > 0.8 * BUDGET:
        print(f"[costlog] WARNING: ${running:.2f} of ${BUDGET:.0f} budget used", file=sys.stderr)
    return rec


def tracked(create, *, file=None, task=None, batch=False, extra=None, **kwargs):
    """Call an OpenAI create function (responses.create / chat.completions.create) and log it."""
    if os.environ.get("TWOKO_HARD_STOP", "1") != "0" and total_spent() >= BUDGET:
        raise RuntimeError(f"OpenAI budget ${BUDGET} reached; see {LOG}")
    t = time.time()
    r = create(**kwargs)
    rec = log_usage(getattr(r, "model", None) or kwargs.get("model"), r.usage, file=file, task=task,
                    seconds=round(time.time() - t, 2), batch=batch, extra=extra)
    r._cost = rec  # handy for callers that want the dollars of this call
    return r


def summary(tail=0):
    rows = [json.loads(l) for l in LOG.read_text().splitlines() if l.strip()] if LOG.exists() else []
    if tail:
        for r in rows[-tail:]:
            print(f"{r['ts']} {r['model']:<22} {r.get('task') or '':<18} in={r['tokens_in']:>6} out={r['tokens_out']:>5} "
                  f"${(r['usd'] or 0):.5f}  {r.get('file') or ''}")
        return
    tot = sum(r["usd"] or 0 for r in rows)
    print(f"{len(rows)} calls, ${tot:.4f} of ${BUDGET:.2f} budget ({100*tot/BUDGET:.1f}%)  log: {LOG}")
    print(f"prices verified: {prices().get('verified')}  ({prices().get('source')})")
    for key in ("model", "task"):
        agg = {}
        for r in rows:
            a = agg.setdefault(r.get(key) or "-", [0, 0, 0, 0.0]); a[0] += 1; a[1] += r["tokens_in"]; a[2] += r["tokens_out"]; a[3] += r["usd"] or 0
        print(f"\nby {key}:")
        for k, (n, i, o, u) in sorted(agg.items(), key=lambda kv: -kv[1][3]):
            print(f"  {k:<28} {n:>5} calls  in={i:>9,} out={o:>8,}  ${u:.4f}")
    unknown = sorted({r["model"] for r in rows if r["usd"] is None})
    if unknown:
        print(f"\nno price for: {unknown} -> add them to {PRICES_FILE.name}")


if __name__ == "__main__":
    summary(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == "--tail" else 0)
