# Shortage timeline: current UX design

**Current design: v8, agreed with Karim on 12 Dec 2026.** Open [`index.html`](index.html) (frozen copy: [`versions/v8-slim-panel.html`](versions/v8-slim-panel.html)). The visual style (colours, type, spacing) is not final yet; it comes later with the palette from `design/palettes/`.

```bash
python3 -m http.server 8771 --bind 127.0.0.1 --directory design   # from the repo root
# open http://127.0.0.1:8771/ux/index.html
```

## How it works

- **Required bar per part** (always visible): one block per production day; the colour is the verdict. Grey done, green covered by something certain, amber hatched covered only if an unconfirmed delivery comes, red short.
- **Supply bar** (▸ on a part): stock and each delivery on the day it arrives. Left icon = what it is (stock, truck, ship, plane, failed lot); right icon = the action (`?` open question, envelope waiting for a reply, ✓ decided). Ribbons pour each into the days it fills; certain supply fills first.
- **What to look at** (right column): a bell when the part has a problem; hover names the first problem and lists the decisions by decide-by.
- **Shipments & issues** (on demand): each delivery's steps on one line, for whoever handles shipments.
- **Decision panel** (click a `?`, a supply block or a "Needs a decision" chip): who and by when, one headline, the sources side by side with the highlighted original, one effect line, the action with approve / edit / reject; summary, reason and history under Details.

## Files

| File | What |
|---|---|
| [`index.html`](index.html) | The current design (self-contained, real W51 data) |
| [`OPTIONS.md`](OPTIONS.md) | The design in detail, and the four earlier directions compared |
| [`RESEARCH.md`](RESEARCH.md) | What real tools do and what goes wrong; sources |
| [`versions/`](versions/README.md) | Every earlier page (v1–v8); a copy goes there before each change |
| [`directions.html`](directions.html) | The four first directions A–D |

Page images come from `design/prototype/local-pages/` (git-ignored; render them with `design/prototype/render_pages.py`).
