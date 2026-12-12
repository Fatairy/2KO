"""Turn one experiment run's predictions into a contracts/core bundle (Evidence + Claim) and validate it.

    python -I to_claims.py out/<tag>.jsonl [--out out/<tag>.claims.json]
    python -I ../../contracts/core/validate.py out/<tag>.claims.json

The model said WHAT (value + quote); this locates WHERE with the same locator as run.py and writes
`verification: verified` when found, `unverified` when not, `superseded` for a crossed-out printed number.
This is the shape the stream-1 extractor will produce in backend/core/extraction/.
"""
import argparse, hashlib, json, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run as R

def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("jsonl"); ap.add_argument("--out"); ap.add_argument("--prompt", default="v2")
    a = ap.parse_args()
    tag = pathlib.Path(a.jsonl).stem; kind = tag.split("_")[0]; model = tag.split("_")[1]; variant = tag.split("_")[2]
    ev, claims, now = {}, [], time.strftime("%Y-%m-%dT%H:%M:%S+01:00")
    for line in open(a.jsonl):
        r = json.loads(line)
        if "error" in r:
            continue
        path = str(R.DATA / r["file"]); h = sha(path); pred = R.clean_codes(kind, r["pred"])
        lines_by_id = {l["id"]: l for l in R.layout_lines(path)} if variant == "ids" else {}
        src_type = "pdf_text" if kind == "oc" else ("scan_image" if kind == "scan" else "pdf_image")
        method = "pdf-text-layer" if kind == "oc" else "apple-vision-ocr"
        todo = []  # (subject, field, f, valueType, unit, milestone, anchor, verification, meaning)
        if kind == "oc":
            src = f"oc:{pred['oc_number']['value']}"
            for l in pred["lines"]:
                ok = l["item"].isdigit()  # item 000N0 -> po_line N; without it the line can't be joined to SAP
                subj = {"type": "po_line", "id": f"{pred['po_number']['value']}/{int(l['item']) // 10 if ok else '?'}"}
                note = None if ok else "item number not read; a person links this line to its PO line"
                todo += [(subj, "quantity", l["quantity"], "number", "pcs", None, l["item"] if ok else None, "unverified" if not ok else None, note),
                         (subj, "unit_price", l["unit_price"], "number", l["currency"], None, l["item"] if ok else None, "unverified" if not ok else None, note),
                         (subj, "date", l["confirmed_date"], "date", None, "confirmed", l["item"] if ok else None, "unverified" if not ok else None, note)]
        elif kind == "scan":
            dn = pred["delivery_note"]["value"]; src = f"dn:{dn}"
            for l in pred["lines"]:
                subj = {"type": "delivery_note", "id": f"{dn}:{l['material']}"}
                corr = l["correction"]
                todo.append((subj, "received_qty", l["accepted_quantity"], "number", "pcs", None, None, None,
                             None if corr == "none" else corr.replace("_", " ")))
                if corr in ("handwritten_correction", "crossed_out") and l["printed_quantity"]["value"] != l["accepted_quantity"]["value"]:
                    todo.append((subj, "printed_qty", l["printed_quantity"], "number", "pcs", None, None, "superseded",
                                 f"printed number crossed out; {l['accepted_quantity']['value']:g} counts"))
        else:
            cno = pred["contract_no"]["value"]; src = f"contract:{cno}"
            subj = {"type": "contract", "id": f"{r['file'].split('/')[1].split('_')[0]}:{pathlib.Path(r['file']).name}"}
            for f, vt in (("contract_no", "string"), ("start_date", "date"), ("end_date", "date"), ("incoterm", "string"),
                          ("payment_terms", "string"), ("currency", "string")):
                todo.append((subj, {"start_date": "valid_from", "end_date": "valid_until"}.get(f, f), pred[f], vt, None, None, None, None, None))
            for p in pred["prices"]:
                todo.append((subj, f"unit_price[{p['material']}]", p["price"], "number", pred["currency"]["value"], None, p["material"], None, None))
        per = (r["usd"] or 0) / max(1, len(todo))
        for subj, field, f, vt, unit, ms, anchor, verif, meaning in todo:
            box, how = R.locate_pred(path, f, variant, lines_by_id, anchor)
            qt = f.get("quote") or lines_by_id.get(f.get("line"), {}).get("text")
            if box and not R.consistent(f["value"], qt):  # value not readable from its own quote: a person checks
                box, how, meaning = None, False, (meaning or "") + " value does not match its quote; check by hand"
            ev_ids = []
            if box:
                eid = f"ev:{h[:12]}:p{box[0]}:{box[1][0]:.4f},{box[1][1]:.4f}"
                ev.setdefault(eid, dict(id=eid, sourceType=src_type, file=r["file"], fileHash=f"sha256:{h}",
                    locator=dict(kind="page_box", page=box[0], bbox=[round(min(1, max(0, x)), 4) for x in box[1]], method=method),
                    excerpt=str(f.get("quote") or lines_by_id.get(f.get("line"), {}).get("text", "")), observedAt=None, capturedAt=now, origin="source"))
                ev_ids.append(eid)
            claims.append(dict(id=f"clm:{subj['type']}:{subj['id']}:{field}:{src}", subject=subj, field=field, value=f["value"],
                valueType=vt, unit=unit, milestone=ms,
                quote=f.get("quote") or (lines_by_id.get(f.get("line"), {}).get("text") if f.get("line") else None),
                evidenceIds=ev_ids, extractedBy=dict(method="llm", model=model, promptVersion=f"stream1-{kind}-{variant}-{a.prompt}", costUsd=round(per, 7)),
                verification=verif or ("verified" if box else "unverified"), meaning=meaning or (None if how != "value" else "quote not found verbatim; located by value")))
    out = pathlib.Path(a.out or pathlib.Path(a.jsonl).with_suffix(".claims.json"))
    out.write_text(json.dumps(dict(evidence=list(ev.values()), claims=claims), indent=1, ensure_ascii=False))
    v = {k: sum(c["verification"] == k for c in claims) for k in ("verified", "unverified", "superseded")}
    print(f"{out}: {len(claims)} claims, {len(ev)} evidence, {v}")

if __name__ == "__main__":
    main()
