# Shortage timeline: current UX design

**Current design: v8, agreed with Karim on 12 Dec 2026, plus the Pumps view (12 Dec).** Open [`index.html`](index.html) (frozen copy: [`versions/v8-slim-panel.html`](versions/v8-slim-panel.html)). The visual style (colours, type, spacing) is not final yet; it comes later with the palette from `design/palettes/`.

```bash
python3 -m http.server 8771 --bind 127.0.0.1 --directory design   # from the repo root
# open http://127.0.0.1:8771/ux/index.html
```

## How it works

- **Slim screen:** no legend, no "Needs a decision" strip, no footnotes. Decisions are reached from the `?` and the bell on each part. The dashed **demo only** box in the top bar (clock, snapshot, person switch) is for the prototype, not the product; Parts / Pumps is part of the product.

- **Required bar per part** (always visible): one block per production day; the colour is the verdict. Grey done, green covered by something certain, amber hatched covered only if an unconfirmed delivery comes, red short.
- **Supply bar** (▸ on a part): stock and each delivery on the day it arrives. Left icon = what it is (stock, truck, ship, plane, failed lot); right icon = the action (`?` open question, envelope waiting for a reply, ✓ decided). Ribbons pour each into the days it fills; certain supply fills first.
- **What to look at** (right column): a bell when the part has a problem; hover names the first problem and lists the decisions by decide-by.
- **Shipments & issues** (on demand): each delivery's steps on one line, for whoever handles shipments.
- **Pump widget** (on top of the parts timeline, same page): one pump at a time (switch ECP-12 · ECP-48 · ECP-HV). One number: pumps we can build for sure from Mon 14 to Wed 23, against the plan; the rest (plan per day, finished stock, can-build from stock alone) is behind the `i`. Below it a runway: each part is a bar that lasts until it stops being certain for this pump, and the parts feed up into the pump bar, which ends where its shortest part ends (Liebig's barrel). Only the part that stops the pump is coloured, with its feeder line highlighted and a dashed stop line; parts that last past the horizon are grey and the rest fold into "+N parts". Part details are on hover; the `?` opens the decision panel. Housing 005 is shared by ECP-12 and ECP-48: approving "ECP-48 first" makes ECP-48 certain on Wed 23 (33,600 → 38,400).
- **Decision panel** (click a `?`, a supply block or a "Needs a decision" chip): who and by when, one headline, the sources side by side with the highlighted original, one effect line, the action with approve / edit / reject; summary, reason and history under Details.

## Files

| File | What |
|---|---|
| [`index.html`](index.html) | The current design (self-contained, real W51 data) |
| [`OPTIONS.md`](OPTIONS.md) | The design in detail, and the four earlier directions compared |
| [`RESEARCH.md`](RESEARCH.md) | What real tools do and what goes wrong; sources |
| [`versions/`](versions/README.md) | Every earlier page (v1–v12); a copy goes there before each change |
| [`directions.html`](directions.html) | The four first directions A–D |

Page images come from `design/prototype/local-pages/` (git-ignored; render them with `design/prototype/render_pages.py`).
