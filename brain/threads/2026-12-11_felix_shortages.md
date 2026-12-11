# Quick questions about how you spot part shortages

| | |
|---|---|
| With | Felix Brunner, Senior Buyer (Electronics), Munich |
| Started | 2026-12-11 19:35 |
| Sent by | Team 2KO from 2koteamlio@gmail.com |
| Tests | How shortages are found today; which sources are trusted; who acts on a late shipment |
| Status | answered 19:39 |

## 1. Sent — 2026-12-11 19:35

> Hi Felix,
>
> We're a small team building software for Acme's procurement, and we'd like to understand your daily work before we build anything.
>
> How do you find out today that a part is running short? Which file or system do you look at first?
> When did a part last come close to stopping a line in Hamburg, and how did you find out?
> How far do you trust the SAP stock figures and the "Due by Friday" numbers in the weekly plan?
> When a shipment is late, what do you do, and who do you have to contact or get approval from?
> Which part of this takes the most time in a normal week?
>
> Short answers are fine.
>
> Thanks, Team 2KO

## 2. Reply — 2026-12-11 19:39

> Hi Team 2KO,
>
> I start in SAP, then the inbox, then usually the weekly plan from logistics, and play detective for the first two hours. On paper, yes. In real life … SAP stock is useful, though I trust it more after goods receipt than while something is still on a truck, and Raj owns the planning view and actual line risk.
>
> I can't recall the last near-stop without looking it up. Raj in Hamburg would have the proper history, since he hears it from receiving and the plant first. When a board shipment is late, I call Seo-yeon or Megan, chase a confirmed date, and pull Raj in if transport or arrival is involved. Any spend or exception approval is Maren's territory.
>
> The time sink is finding out what was actually confirmed. PDFs arrive by mail, I file them and type dates into SAP, most of them, and when the confirmation differs from the order then nobody read it. A tool that flags the mismatch before it becomes a Friday drama would get my attention. IT has had my "confirmed by supplier" field ticket since 2021, so I made Excel macros because otherwise you wait for IT.
>
> Felix

## What we took from it (ours)

- **Morning routine is manual detective work** — "SAP, then the inbox, then the weekly plan … play detective for the first two hours". About 2 h a day of cross-checking three sources by hand.
- **Trust in SAP depends on the stage** — "trust it more after goods receipt than while something is still on a truck". In-transit supply is where he is blind.
- **He does not own line risk** — "Raj owns the planning view and actual line risk". Shortage Radar's main user may be Raj, not Felix.
- **No near-stop history at hand** — "can't recall the last near-stop". Raj has it. Nobody in procurement tracks it.
- **Late shipment = phone call** — he calls Seo-yeon (Hwaseong) or Megan (Boise), chases a confirmed date, pulls Raj in for transport. Chasing is by phone, not email: our email chaser must fit around that.
- **Approvals go to Maren** — any spend or exception.
- **Biggest pain: order confirmations** — PDFs by mail, filed and typed into SAP by hand ("most of them"), mismatches with the order go unread. **He asked for this directly:** "A tool that flags the mismatch before it becomes a Friday drama would get my attention."
- **No "confirmed by supplier" field in SAP** — IT ticket open since 2021; he built Excel macros. Shadow IT exists; Nils (IT) is a stakeholder for anything that writes to SAP.
- **Data check:** matches `Karim/DATA_ANALYSIS.md` — 297 OC PDFs, 5 with prices above the PO, Boise OCs say EXW while SAP says DDP, no confirmed-date field in the ERP exports.

## Follow-up

- Felix: ask for one real recent mismatch and what it cost; where his Excel macros live and what they do; which confirmations he skips ("most of them").
- Raj: near-stop history, how he sees line risk today, how he hears about late arrivals.
- Maren: what an exception approval looks like and what she would pay for.
- Nils: why the 2021 ticket is stuck; what we may read from / write into SAP.
