# What we think our product is

This is a **hypothesis**. Each line below is something a customer has to confirm before we build on it. When an answer changes it, edit this file and write why in the change log at the bottom.

## One sentence

> A supply–demand timeline for procurement where every number is a **claim with proof**: agents read orders, confirmations, scans, trackers and supplier replies, turn them into claims (who promised what, how many, by when), find the gaps and the conflicts, and chase suppliers. Click any claim and you see the exact source, highlighted. People correct mistakes and approve actions right there.

## The product (Karim's idea, 11 Dec)

- **Timeline view** like project management, for supply: stock, inbound supply, demand and the gap (projected available balance) per part and day.
- **Two features on it:** supply shortages (what is short and when) and the radar (what is coming that will make it short).
- **Full traceability:** every claim — "Supplier A → part B, 20,000 pcs, dock 12 Dec" — links to its source (PDF page, scan, SAP row, workbook cell, email) with the quote highlighted.
- **Sources are everything, not just files:** SAP exports (POs, receipts, stock, shipments), the logistics tracker and weekly plan, PDFs and scans, and supplier emails.
- **Conflicts are first-class:** when two sources disagree, both claims are shown side by side. The user picks which one is right, or takes the agent's suggestion (with its reason). The choice is kept.
- **Human correction:** extraction and booking errors (e.g. 8,000 on the scan vs 80,000 in SAP) are flagged by agents and fixed by users in place; the fix and its reason are kept.
- **One-click actions:** email supplier, verify X, accept/reject a reply. The system sends and receives email itself (Karim is building programmatic email, 11 Dec).
- **Future show feature — supplier recommendation:** recommends only, never acts. Based on past behaviour: on-time rate, reply speed, price vs contract, quality. Shown as a preview of where the product goes.

Real product: runs on **all parts and all real data**. The demo only focuses on a few cases to tell the story (Karim: "we have real product but we focus the demo on this one just to show").

## Why this shape

- **The team plan** ([HACKATHON_PLAN.md](../HACKATHON_PLAN.md)) builds Shortage Radar + Supplier Chaser: see the day the line runs short, draft the supplier email, read the reply, update the forecast after approval.
- **Felix's first answer** ([thread](threads/2026-12-11_felix_shortages.md)) puts the pain one step earlier: nobody reads the order confirmations, so wrong dates, prices and terms go unnoticed until "Friday drama". He asked for exactly that check.
- **The data** (`Karim/DATA_ANALYSIS.md`) agrees: 297 OCs in five languages, price and incoterm mismatches, no "confirmed date" in SAP, tracker and SAP disagree on shipments.

So the loop is: **supplier says something → agent checks it against order, contract and plan → agent tells the right person what changed and what it means → agent chases the supplier where needed → a person approves.**

## Assumptions to test

| # | We assume | Why it matters | Ask | Status |
|---|---|---|---|---|
| A1 | The first job is reading OCs and catching mismatches (date, qty, price, incoterm) | Decides what we demo first | Felix ✅ (asked for it), Maren | half confirmed |
| A2 | The daily user is the buyer; the planner gets alerts only when the line is at risk | Decides the screen | Raj, Felix | open — Felix says Raj owns line risk |
| A3 | Acme lets the agent write to suppliers after a person approves each mail | Decides how much the agent may do alone | Maren | open |
| A4 | Results must land in SAP (confirmed date) or the tool is "another Excel" | Decides integration | Nils, Felix | open |
| A5 | Shortage risk in production days is the number that gets attention | Decides the headline | Raj, Maren | open |
| A6 | Contract checks (price above agreed, wrong incoterm) are worth money Maren cares about | Business case | Maren | open |
| A7 | Procurement pays, not IT or the plant | Business case | Maren | open |

## Demo scope

Three stories, one of each kind:

| # | Kind | Case | What the demo shows |
|---|---|---|---|
| D1 | Upcoming shortage + chase | Cartons `CMP-ECP-009`, Karton Nowak | Polish shutdown notice (12 Dec 14:00 – 14 Dec 06:00); if the 20,000 on PO 4500318981 slip, first short day is Fri 18 Dec. Agent drafts the chase email. |
| D2 | Hidden mistake, human fix | HV labels | Handwritten delivery-note scan says 8,000, SAP booked 80,000. Click into the scan, see it, correct it. Best traceability showcase. |
| D3 | Sources disagree | ProRotor `SHP-2026-04234` | Tracker "in transit" vs SAP "arrived_port", side by side. |

Closing "it also catches…": ProRotor / Dongguan prices above contract; Boise EXW vs DDP (hidden freight).

Also shown by the product, not demo focus: Pune failed-AQL lot booked as unrestricted; Dongguan rev C vs ProRotor rev B impeller; Hwaseong LTA renewal due 15 Dec with 50% late; parts 004/005/009 below safety stock while the plan says ok.

## What we do not build (yet)

Dashboards on top of spreadsheets (challenge rule), sourcing new suppliers, negotiation.

## Change log

- 2026-12-11 — first version, from the team plan, Felix's reply and the data analysis.
- 2026-12-11 — product reframed as a traceable supply–demand timeline (Karim's idea); OC checking becomes one kind of claim conflict. Demo scope D1–D3 agreed (Karim, relayed via side chat).
