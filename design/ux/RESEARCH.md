# Research: showing supply against demand over time, and acting on exceptions

What real tools do, what goes wrong, and what that means for Felix, Raj, Clara and Maren. Feeds the four directions in [`directions.html`](directions.html), the Gantt timeline in [`index.html`](index.html), and the recommendation in [`OPTIONS.md`](OPTIONS.md).

**Method.** About 18 web searches and page reads on 12 Dec 2026, plus our own files: `Karim/clients/INSIGHTS.md`, `HACKATHON_PLAN.md`, `contracts/core/` and the W51 snapshot. Most vendor screens sit behind a login, so much of this comes from help pages, reviews and vendor pages. **Not verified** marks anything no public source showed.

## 1. What our users told us (the yardstick)

| Who | Pain, in their words | Time it costs | What the screen must do |
|---|---|---|---|
| **Felix**, senior buyer | "The time sink is finding out what was actually confirmed." | 2 h every morning, ~30 min per changed OC | Put SAP and the OC side by side, show the date with its meaning (promised ≠ confirmed ≠ port ETA), and make the decision one click. Keyboard. |
| **Raj**, logistics planner | "The carrier knows first, then I know, then a buyer has to type it into SAP…" · "please no new portal or daily novel by email" · "I want the final button." | 1.5 h/day across 3 carrier portals, ~20 min per shipment | Show each shipment's milestones with a source and an "as of" time. Make stale and missing dates loud. Prepare the pick-up booking; he presses the button. |
| **Clara**, quality | "I am still requesting that by email after the goods receipt has entered free stock." · "A person signs any release or concession." | audit in 95 days | Treat a failed lot as supply that isn't really there, and show the day it hurts. The block is a request with the evidence attached. |
| **Maren**, head of procurement | "monday shortage mtg is 90 mins of six excel files" · "i want exceptions w/ options and a recommendation." | 90 min/week | One ranked list: which part, which day, by how much, what we propose, and who decides. |
| **Nils**, IT | "I would review anything that changes SAP … or overwrites a date." | 5–10 export requests/week | No silent writes. Each decision keeps who, when, why and which source. |

What the data adds: the carton case (W51, opening 31,000, 7,320/day, **Fri 18 Dec short 5,600** if `SHP-2026-04287` slips), a tracker that misses 11 of 28 shipments (`SHP-2026-04287` has no row), a stale tracker status (`SHP-2026-04234`), a port ETA mistaken for a dock date (`SHP-2026-04246`), an OC a week later than SAP (PO `4500318980`), a crossed-out 80,000 booked into SAP as 80,000, and a failed lot still unrestricted (`GR 5000413585`).

## 2. Tools and patterns

### SAP S/4HANA Fiori: Monitor / Manage Material Coverage (best documented)
- **Coverage strip per part**: a stock availability chart for the next 21 days, filtered by a saved **shortage definition** and "time till shortage". Red = short, orange = below safety stock.
- **Solution cards → preview → apply**: pick a shortage, the app proposes fixes (date and quantity editable), previews the effect as a table or chart (fixed lines turn green), then applies. If there is no fix, it says so.
- **Accept shortage, revoke later**: an explicit, reversible decision.
- *Avoid:* colour as the only signal; a wrong shortage definition silently hides MRP elements; users report Fiori days-of-supply disagreeing with MD07. Always show the active definition, horizon and calculation.
- How "Manage Purchase Order Items" / the MRP cockpit show OC vs ERP date: **not verified**.
- Sources: [help.sap.com Monitor Material Coverage](https://help.sap.com/fiori_bs2013/helpdata/en/58/fca552d161224fe10000000a445394/content.htm) · [Manage Material Coverage](https://help.sap.com/fiori_bs2013/helpdata/en/d5/e491523e65c04ae10000000a44176d/content.htm) · [solutions](https://help.sap.com/fiori_bs2013/helpdata/en/2c/089153b4699456e10000000a423f68/content.htm) · [MD07 vs Monitor Material Coverage](https://community.sap.com/t5/enterprise-resource-planning-blogs-by-members/comparing-md07-md04-vs-monitor-material-coverage-app-1-2/bc-p/13558900/highlight/true)

### SAP IBP
- Projected stock planned to stay at or above safety stock; **alerts are key figures with visible thresholds**; heat maps by location × product family.
- *Steal:* "why is this red?" answered by the rule and the number. A part × week heat map for the Monday meeting.
- *Avoid:* projected stock using a different safety stock than planners expect (SAP KBA 3586007). Label where the safety stock comes from.
- Sources: [IBP alerts](https://www.sap.com/uk/products/scm/integrated-business-planning-machine-learning-alerts.html) · [IBP inventory planning results](https://learning.sap.com/courses/mastering-sap-ibp-for-inventory-planning-and-optimization/planning-results-1)

### Kinaxis RapidResponse / Maestro
- Confirmed only by reviews: user-built exceptions and alerts; **what-if scenarios created in seconds and compared with the base plan**. The projected available balance worksheet layout: **not verified**.
- *Steal:* a scenario is a sandbox compared with the baseline, never a change to it.
- *Avoid:* reviewers cite heavy training and slow, dense worksheets. Don't hand Maren a planner's worksheet.
- Sources: [Capterra reviews](https://www.capterra.com/p/36429/RapidResponse/reviews/) · [Gartner Peer Insights](https://www.gartner.com/reviews/market/supply-chain-planning-solutions/vendor/kinaxis/product/kinaxis-maestro-platform/likes-dislikes)

### o9 control tower
- Vendor claims: several **resolution options** per exception (expedite, reallocate, reprioritise), the chosen one executed, past choices learned from. How options are scored: **not verified**.
- *Steal:* problem → 2–3 options with impact → recommended one marked → approve. Exactly Maren's ask.
- *Avoid:* a "recommended" badge with no reason. Say why (days recovered, cost).
- Source: [o9 control tower](https://o9solutions.com/solutions/supply-chain-planning/supply-chain-control-tower)

### Anaplan grids
- Conditional formatting, grids filtered to rows that match a condition.
- *Steal:* **filter to exceptions by default**, everything else one toggle away; the parts × days grid is Excel-native for people leaving six spreadsheets.
- *Avoid:* community complaints about grids that don't resize and don't wrap text. Sticky first column, resizable.
- Sources: [Anaplan UX datasheet](https://anaplan.com/content/dam/anaplan/assets/documents/datasheet/the-anaplan-user-interface-datasheet.pdf) · [community: resizing grids](https://community.anaplan.com/discussion/98380/ux-resizing-of-grids-and-cards)

### Shipment timelines: Flexport, project44, FourKites
- **Flexport:** vertical milestone timeline, booking → delivery; **estimates turn into actuals**; predicted delivery date in the header; the API keeps estimated and actual events apart.
- **project44:** predicted ETA per milestone; carrier exception codes **normalised into one vocabulary**.
- **FourKites:** the ETA is a **window** that narrows with each update.
- *Steal:* planned (hollow) → estimate (half) → actual (filled), each with its source; one vocabulary across carriers; ETA as a window.
- *Avoid:* an ETA with no "as of" time. We could not verify that either tool shows one, so we add it. Don't confuse port ETA with dock arrival.
- Sources: [Flexport shipment details](https://www.flexport.com/videos/shipment-details/) · [Flexport milestones API](https://apidocs.flexport.com/v3/tag/Milestones) · [project44 ETAs](https://www.project44.com/platform/tracking-etas) · [FourKites dynamic ETAs](https://ajot.com/news/fourkites-introduces-industry-first-dynamic-etas-for-ltl-freight)

### Review queues: Linear triage, GitHub pull-request review
- **Linear:** a triage inbox; one key per action (accept, decline, duplicate, **snooze**).
- **GitHub:** Approve / Request changes / Comment; comments stay pending until submitted; **an author cannot approve their own PR**.
- *Steal:* J/K between items, single keys for approve / edit / reject, snooze until a date ("waiting on Karton Nowak until 14:00"), merge two claims about one PO line. "The preparer can't approve its own proposal" is our agent-prepares, person-approves rule.
- *Avoid:* GitHub's "request changes" doesn't block anything by default. Our reject must block the action.
- Sources: [Linear triage](https://linear.app/docs/triage) · [GitHub reviews](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/reviewing-proposed-changes-in-a-pull-request)

### Gantt / swimlanes and stock-projection charts
- Dock-scheduling Gantts (Oracle OTM, IBM, Infor): one lane per dock, default window today + 7 days, a "now" line, drag to a slot, "find next available".
- Stock projection: a **step line** of projected stock, a **safety-stock line or band**, a **marker on the first short day** with the units short, inbound receipts as markers on the shared time axis. That combination is our synthesis, not one vendor's screen.
- Sources: [Oracle OTM workbench Gantt](https://docs.oracle.com/en/cloud/saas/transportation/26a/otmol/user_configuration/using_an_enhanced_workbench_gantt_chart.htm) · [IBM dock schedule](https://www.ibm.com/docs/SS6PEW_10.0.0/reference/r_OutboundDockScheduleDetails.html)

### Showing uncertain and conflicting dates (research)
- Gschwandtner et al. (IEEE TVCG 2015): **bounded encodings** (earliest–latest range bars) work best; "earliest start / latest end" wording confuses. Potter et al. (IEEE VIS 2025, n = 81): **transparency beats dashing** for uncertainty. A TU Wien thesis: uncertainty icons alone aren't intuitive.
- *Steal:* a disputed date = **two markers joined by a bracket labelled "+7 d"**, each saying who says it ("SAP promised", "OC confirmed"). Stale = a faded or dotted marker **plus "as of" in words**. Never pick one date silently.
- Sources: [Gschwandtner et al.](https://www.cvast.tuwien.ac.at/sites/default/files/bibcite/435/PubDat_242383.pdf) · [Potter et al., VIS 2025](https://ieeevis.org/year/2025/program/paper_135b9aea-b3cc-4bf7-880f-117393bf1f70.html)

### Known failure modes
- **Alert fatigue:** early control towers flagged every minor delay and buried the real ones. Alert only past a meaningful threshold (a short day, a below-safety day that is new).
- **Green on top, red underneath:** a summary that looks fine while details are not. Roll up by the **worst day** and count disputed or stale dates next to any "covered".
- **Colour-only status** (SAP, IBM legends). Pair every colour with a shape or a word.
- Sources: [Tive on alert fatigue](https://www.tive.com/blog/managing-the-data-deluge-avoiding-alert-fatigue-in-logistics) · [SCMR: the exception queue](https://www.scmr.com/article/the-exception-queue-is-where-supply-chain-ai-earns-its-roi/management)

## 3. Patterns we took, and where they are in the prototype

| Pattern | From | Where in `directions.html` | Serves |
|---|---|---|---|
| Coverage strip per part (black = short, grey = below safety) | SAP Fiori, IBP heat map | A (cells), C (strip per part), D (under each mini-timeline) | Maren, Raj |
| Worst-credible vs expected scenario, never changing data | Kinaxis scenarios | Switch in A and C; the projections in B | Maren, Felix |
| What-if: move a delivery, watch the short day move | Kinaxis, SAP preview | B, buttons under the chart | Raj, Maren |
| Before/after preview inside the decision | SAP solution cards | "Effect on …" box in every card (all directions) | everyone |
| Two markers + bracket for a disputed date, labelled with the delta | uncertainty research | C (`+7 d` on PO 4500318980), B pins, D mini-timeline | Felix |
| Milestone meaning on the marker (port ≠ promise ≠ dock) | Flexport, project44 | C lanes, card claims ("FOB promise, not the dock") | Raj |
| Stale = dotted marker + "no timestamp" in words | Flexport gap, research | tracker claims, C marker for `SHP-2026-04234` | Raj |
| Exception inbox sorted by decide-by, J/K, A/E/R | Linear, GitHub | D | Felix, Maren |
| Agent prepares, person approves; reject needs a reason | GitHub review rules | every card; reject without a new reason is refused | Nils, all |
| One accent colour = "needs your decision"; shapes carry state | colour-only anti-pattern | legend; blue dot, blue ring, blue button | all |
| Supply that isn't really there (failed lot, crossed-out 80,000) | our data | stock events in C; "worst credible" removes them | Clara |

## 4. Anti-patterns we avoided on purpose

- A dashboard of KPIs. The only number in the header is how many things need a person.
- Picking one date silently. Every disputed date shows both sources until a person decides.
- Red/amber/green as the only signal. Everything here is readable in greyscale.
- Alerting on everything below safety stock. Below safety is grey, not an item; an item exists only when a person has something to decide.
- A new portal for Raj. The inbox and the lanes are meant to sit behind a short alert ("one thing for you: book the rotor pick-up"), not to become his morning.

## 5. Not covered yet (worth adding after the hackathon)

- **Options with a recommendation** (o9): today each card has one proposed action plus edit / reject. Maren asked for options, e.g. for the cartons: chase (recommended), book express before 09:00, or accept a Friday short.
- **Snooze until** (Linear) for "waiting on the supplier's reply".
- **Accept shortage** as an explicit, revocable decision (SAP).
- **ETA windows** instead of points (FourKites).
- A named shortage definition and horizon shown on screen (SAP), so "short" means the same to everyone.
