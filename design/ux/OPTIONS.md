# Shortage timeline: the chosen design, and the four directions before it

## Current design: Gantt timeline ([`index.html`](index.html))

Chosen with Karim on 12 Dec after the four directions below felt noisy. It borrows from project-dependency tools (ClickUp, Asana, Linear timelines):

- **One group per part**, time running left to right (7–24 Dec, plus a "Later" column for Jan/Feb).
- The part's header row carries its **coverage** (amber = below safety, red = short) and a **flag** on the day it runs out or drops below safety.
- **Each delivery is one bar** with an icon (truck, ship, plane) and a status colour (green confirmed, blue booked), drawn only as far as we actually know it.
- **A small `?` marks what we have but nobody has confirmed**, on the exact date it concerns ("booked for today, not dispatched", "port vs in transit", "no dock date", "1,400 failed inspection"). Hovering it shows the sources, what is at stake and the decide-by; clicking opens the decision. After a chase is approved the `?` turns into an envelope (waiting for the reply). Every `?` comes from a real conflict in the data, never from an invented what-if.
- **Needed-by tick** on each open delivery row: the day its part runs short or drops below safety. No arrows between rows, and no scenario toggle: stock counts only what nobody disputes, and days that are short only if a `?` goes wrong are hatched ("at risk"), not solid red.
- **Where each delivery goes (▸ on a part).** The part opens in place: an "In stock" bar joins the delivery bars, the days move to the bottom of the group as buckets of one day's demand, and ribbons drop from the end of each bar into the days it covers (stock first, then deliveries by date; ribbon width = quantity). Supply with a `?` pours nothing; hovering its `?` draws a red ribbon into the day it would rescue (cartons: SHP-04287 into Fri 18). Cartons open by default.
- **Raj's steps stay inside the bar's row.** The ▸ on a delivery turns its bar into a line of milestones (departed → port → pick-up → dock) with each date and source above or below the line, and a violet `?` where no source gives a date. No extra rows; everyone else sees the plain bar.
- **Versions.** Every earlier page is kept in [`versions/`](versions/README.md); a copy is saved there before each change.
- **Avatars say who decides**; the "Needs a decision" strip at the top lists them by decide-by. The person filter (Maren, Felix, Raj, Clara) shows only their rows.
- **Clicking a bar opens the same panel** from the right: sources side by side, the highlight in the original page, the effect on the projection, approve / edit / reject. Approving changes the bars, markers and stock cells.

The four earlier directions are kept in [`directions.html`](directions.html) for comparison; the analysis below is about them.

---

Open [`directions.html`](directions.html) and switch with the buttons A–D (or keys `1`–`4`). All four use the same real W51 data, the same projection, the same approval card and the same evidence viewer, so you compare the **layout**, not the data. A decision made in one direction shows in the others.

```bash
python3 -m http.server 8771 --directory design     # from the repo root
# open http://127.0.0.1:8771/ux/index.html (current) or /ux/directions.html (the four directions)
```

Page images (the OC, the Polish notice, the 80,000/8,000 scan, the inspection report) come from `design/prototype/local-pages/`, which is git-ignored: render them with `design/prototype/render_pages.py` (see `design/DESIGN.md`). Without them the viewer says "not in this checkout"; the table-row evidence still works.

**Colour.** Neutral grey plus one accent (blue) that means only "a person must decide here". Shapes carry state: ● confirmed, ◐ estimate, ○○ disputed, dotted ring = stale, ◇? = no date, ▲ = at risk. Short = black, below safety = grey. Every colour is a CSS variable, ready for the tokens from `design/palettes/PALETTES.md`.

## The cases in the page

| Case | What it shows |
|---|---|
| Cartons `SHP-2026-04287` / PO `4500318981` | Opening 31,000, 7,320/day. Booked for 12 Dec, not dispatched; Karton Nowak's line stops at 14:00 (Polish notice); not in Raj's tracker. **Worst credible: Fri 18 short 5,600.** Chase mail, decide by 09:00 today. |
| Rotors `SHP-2026-04234` | Carrier "at port" (11 Dec 15:00) vs tracker "in transit" (no timestamp). 42,000 at the terminal, no pick-up. Approving moves them into Tue 15. |
| HV housings `SHP-2026-04246` | Port ETA 18 Dec, PO promise 20 Dec (FOB), **no dock date**. Below safety from Mon 21 if it doesn't dock. |
| PO `4500318980` | SAP 25 Jan vs OC 1 Feb (+7 d); shipment SHP-04299 port ETA 23 Jan as a third, different milestone. Outside the two-week horizon. |
| `WZ-261208-286` | SAP 80,000 vs handwritten 8,000 on the scan; cover drops from 147 to 47 days. |
| `GR 5000413585` | 1,400 HV housings failed inspection, still unrestricted. Worst credible takes them out of stock. |

Worst credible = a disputed or unconfirmed delivery counts on its later date, a delivery with no dock date or at risk isn't counted, and stock a source disputes is taken out. Expected = everything as booked. W52 (21–23 Dec) assumes W51 rates because the W52 plan isn't in the data.

## The directions against what people need

✔ = strong, ◐ = workable, ✘ = weak.

| Need (who) | A · Coverage grid | B · Stock projection | C · Shipment swimlanes | D · Exception inbox |
|---|---|---|---|---|
| Which parts run short, which day, by how much (Maren) | ✔ all parts at once | ◐ one part at a time | ◐ thin strip per part | ◐ only parts with an open item |
| What I must decide, in order (Maren, Felix) | ◐ buttons per row | ◐ "Decide →" per inbound | ◐ blue markers | ✔ the whole screen is that |
| SAP vs OC date, with the meaning of each date (Felix) | ✘ squeezed into a "Later" cell | ◐ pins + bracket | ✔ bracket "+7 d", port ETA as a third marker | ✔ in the card; mini-timeline shows "» 25 Jan / 1 Feb" |
| Stale or missing milestone on a shipment (Raj) | ◐ chip "not counted" | ◐ "◇ not in horizon" | ✔ dotted ring, "pick-up?" marker, dashed run to "?" | ◐ in the card and the mini-timeline |
| How much slack before the line stops (Raj, Maren) | ◐ count the cells | ✔ the gap under the line | ✔ "needed by" line, slack in days | ◐ "short Fri 18" + mini-timeline |
| Failed lot / wrong quantity as missing supply (Clara, Raj) | ◐ the number changes | ◐ expected vs worst lines | ◐ stock-event lanes | ✔ a card like any other, with the inspection report |
| Evidence highlighted in the original (all) | via drawer | via drawer | via drawer | ✔ always on screen |
| Speed for Felix's morning (keyboard) | ✘ | ✘ | ✘ | ✔ J/K, 1–3, A/E/R |
| Effect of approving before you approve | in the card | ✔ what-if + card | in the card | in the card |
| Scales to 28 shipments and 12 parts | ◐ wide | ✔ list + one chart | ✘ many lanes | ✔ only what needs a person |
| Risk of alert fatigue | low | low | medium | low, if decide-by is right |

## Recommendation: build D, with B inside the card and C as the shipment view

1. **D, the exception inbox, is the home screen.** It is what Maren asked for in so many words, it turns Felix's two hours into a keyboard run, and it keeps the evidence on screen next to the button, which is the product's promise (plan sections 4 and 8). It is also the cheapest to build on the contract: one `Conflict` (or rule finding, or draft) per item, sorted by a computed decide-by.
2. **B's projection lives inside every card** (already the case in this prototype): a small "now vs after approval" line with the first short day. It answers "why should I care?" without leaving the item. Add B's what-if buttons in the card for shipment items once the engine exposes the projection.
3. **C's lane is Raj's shipment detail**, shown in the card for shipment items, and as his full view later. It is the only direction that makes "port ≠ promise ≠ dock" and "pick-up?" visible at a glance.
4. **A, the grid, is Maren's Monday page later** (plan section 8 already lists it as "later"). Cheap to add once the projection exists, because it reads the same numbers.

The two cons of D to fix while building:
- **It hides what's fine.** Keep the line "Fine without you: …" at the bottom and a link to the grid, so nobody has to trust the ranking blindly.
- **It needs a good decide-by.** Compute it from the evidence, not a guess: supplier cut-off (09:00 express, 14:00 line stop), first short day minus transport time, the shift start for a failed lot. Show why next to the date (the card already does: "Karton Nowak takes express orders until 09:00").

From the research, worth adding to D next: two or three **options with one recommended** (chase / book express / accept the Friday short), **snooze until** for "waiting on supplier", and **accept shortage** as an explicit, revocable decision.

## What is honest and what is mocked here

- Real: stock, demand, inbound quantities and dates, PO lines, evidence locators and page highlights (from the snapshot and `contracts/core/fixtures`).
- Computed in the page: the projections and first short days (simple daily rule: open + arrivals − demand; unmet demand is lost, not carried).
- Mocked: decide-by times are set by hand from the evidence; approvals only change the page's state (nothing is sent, copied mail aside); the rotor dock date after approval (Tue 15) assumes a Monday pick-up; W52 rates are assumed.
