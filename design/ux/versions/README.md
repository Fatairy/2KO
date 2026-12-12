# Versions of the shortage timeline

Every change to [`../index.html`](../index.html) first saves the current page here, so any earlier design can be opened and compared. Numbered in order; the newest page is always `../index.html`.

| Version | What it is | Commit |
|---|---|---|
| [v1](v1-four-directions.html) | Four directions A–D (grid, projection, swimlanes, inbox) | `ac37cb2` |
| [v2](v2-gantt-arrows.html) | Gantt timeline: a group per part, bars, flags, dashed dependency arrows, hatched "if it slips" | `f880243` |
| [v3](v3-question-marks.html) | Small `?` on unconfirmed dates with a hover card; no arrows, no scenario toggle; needed-by tick | `b25cdfa` |
| [v4](v4-flow-row.html) | Separate flow row under a part: supply blocks pour into day buckets | `f740642` |
| [v5](v5-flow-from-bars.html) | Flow inside the timeline: ribbons drop from each bar into the days at the bottom of the group | `ff5bcdc` |
| [v6](v6-steps-in-bar.html) | Shipment steps shown inside the bar's own row (no extra rows) | `3df0ffa` |
| [v7](v7-two-bars.html) | Two bars per part: Required (coloured per day) and Supply (stock and trucks, ribbons into the days); bell on the right; shipments & issues on demand | `5fba01a` |
| [v8](v8-slim-panel.html) | **Agreed UX design (12 Dec).** v7 with a slim decision panel: who and by when, one headline, the sources, one effect line, the action; the rest under Details | `b64a6a9` |
| [v9](v9-no-now-line.html) | v8 without the red "now" line; today is marked only by the red date in the header | `4b83a04` |
| [v10](v10-pumps.html) | v9 plus a **Pumps** view: pump cards, throughput per pump (the minimum across its parts) and a per-pump screen | `beceb33` |
| [v11](v11-slim.html) | v10 slimmed: no "Needs a decision" strip, no legend, no footnotes; the clock, snapshot and person switch are boxed as "demo only" | `7ab027f` |
| [v12](v12-pump-runway.html) | One pump per page as a runway: one number (pumps for sure), parts feed up into the pump bar, which ends where its shortest part ends | `bf60474` |
| current | The pump runway as a small widget on top of the parts timeline (one page, no Parts/Pumps switch) | — |

Open them through the local server: `http://127.0.0.1:8771/ux/versions/v3-question-marks.html`.
