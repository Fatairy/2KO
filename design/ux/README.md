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
- **Pumps view** (toggle Parts / Pumps at the top right): one card per pump (ECP-12, ECP-48, ECP-HV) with the W51 rate, finished pumps in stock, how many it can build from stock alone and the part that limits it, and one line saying how far it runs for sure. Under the cards, one throughput bar per pump.
- **Pump screen** (click a pump): the throughput bar on top (a pump needs all its parts, so each day takes the worst part's colour: green certain, amber hatched if an unconfirmed delivery is needed, red short), then one row per part from the BOM, worst first: qty per pump, usable stock (failed lot taken out), which other pumps share that stock, ECN notes, a thin bar of the shared daily demand coloured the same way, each delivery on the day it can be used (`?` = no dock date, port ETA + 2 days assumed) and the days the part lasts on stock. The part's `?` / ✓ open the same decision panel. Magnet segments 005 are left out (they sit inside the rotor; the plan's CHECK is a false alarm).
- **Shared part, allocation decision**: housing 005 is used by ECP-12 and ECP-48; on Wed 23 stock covers 5,962 of the 6,400 both need unless SHP-04243 docks. Approving "ECP-48 first" turns ECP-48 green on Wed 23 and leaves ECP-12 amber.
- **Decision panel** (click a `?`, a supply block or a "Needs a decision" chip): who and by when, one headline, the sources side by side with the highlighted original, one effect line, the action with approve / edit / reject; summary, reason and history under Details.

## Files

| File | What |
|---|---|
| [`index.html`](index.html) | The current design (self-contained, real W51 data) |
| [`OPTIONS.md`](OPTIONS.md) | The design in detail, and the four earlier directions compared |
| [`RESEARCH.md`](RESEARCH.md) | What real tools do and what goes wrong; sources |
| [`versions/`](versions/README.md) | Every earlier page (v1–v10); a copy goes there before each change |
| [`directions.html`](directions.html) | The four first directions A–D |

Page images come from `design/prototype/local-pages/` (git-ignored; render them with `design/prototype/render_pages.py`).
