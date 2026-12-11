# How we worked with our first customer

For the pitch slides: how we went from a first email to Acme's real pains and requirements, and from there to one shared core with the last step tailored to each person. Every step has a date and a source. The quotes are filed word for word in each person's note in this folder.

## The flow at a glance

```
Read brief + data  →  First contact (Felix)  →  Interview structure  →  Five interviews  →  Shared requirement  →  One core, tailored last step
   11 Dec, 18:11         11 Dec, 19:35            11 Dec, evening        11 Dec, 22:53–22:58     all five agree            11 Dec, side chat
```

## 1. Read the brief and the data first

**When:** 11 Dec, from the 18:11 portal sync. **Sources:** the challenge brief, `Karim/DATA_ANALYSIS.md`, our own check of all 297 order-confirmation PDFs.

The brief warns that Acme's people "answer what you ask" and "do not volunteer", and are "pleased when you have clearly read the data". So no question went out without a real case from their own data behind it:

| Person | Case we cited | Where it comes from |
|---|---|---|
| Felix | PO 4500318980: Hwaseong confirms 1 Feb, SAP still says 25 Jan | OC PDF vs `purchase_orders_2025H2-2026.csv` (our parse found 14 such lines) |
| Raj | SHP-2026-04234: the tracker says in transit, SAP says discharged in Hamburg on 10 Dec | `open_shipments_tracker_v37…xlsx` vs `open_shipments.csv` |
| Nils | GR 5000413588: SAP has 80,000 HV labels, the scan says 8,000 by hand | `goods_receipts.csv` vs a delivery-note scan |
| Clara | GR 5000413585: the Pune lot failed inspection (9 of 125 leaking) but is still unrestricted | inspection report PDF vs `stock_snapshot.csv` |
| Maren | Exceptions and air freight needing her approval; the vacant Castings lead | `approval_policy_PP-07.pdf`, `contacts.csv`, org chart |

## 2. First contact: a broad question found a pain we didn't expect

**When:** 11 Dec, sent 19:35, answered 19:39. **To:** Felix Brunner, Senior Buyer. **Source:** [felix-brunner.md](felix-brunner.md).

We asked how he spots shortages. He answered that his biggest pain lies one step earlier: knowing what the supplier actually confirmed.

> "The time sink is finding out what was actually confirmed. PDFs arrive by mail, I file them and type dates into SAP, most of them, and when the confirmation differs from the order then nobody read it."

> "A tool that flags the mismatch before it becomes a Friday drama would get my attention."

**What we learned:** ask broadly first. The pain we would have guessed (shortages) sits behind the one they live with every day (unread confirmations).

## 3. Designed the interview structure with Karim

**When:** 11 Dec, evening. **Source:** [QUESTIONS.md](QUESTIONS.md).

Each first-round email follows the same structure, with at most five questions:

0. **Framing line:** "We're working on two things for Acme: seeing a part shortage coming before it stops the line, and chasing suppliers so confirmations and shipments don't slip."
1. **Broad pain:** "Which part of your week takes the most time or causes the most stress?" (Felix skipped this one: he had already answered it.)
2. **Hand-over friction:** two examples tailored to the person, plus an open end: "If it's a different step, that's exactly what we'd like to hear."
3. **Last disagreement:** the last time two sources disagreed (a real case from their data), how they found out which was right, and how long it took. This tests traceability.
4. **One angle per person:** languages (Felix, Raj), hours as money (Maren), change history (Nils), proving where a number comes from (Clara).
5. **Limit, phrased positively:** "What should a tool be allowed to do alone, and what would you want to check first?"

Questions for later rounds (cost of a line stop, alert channel, radar horizon, success KPI, "have you tried a tool before?") are kept in [QUESTIONS.md](QUESTIONS.md).

## 4. All five answered, with the time each one loses

**When:** sent 11 Dec 22:53–22:54 from the team address. Answers: Maren 22:55, Nils 22:57, Felix, Raj and Clara 22:58. **Sources:** the person notes.

| Person | Role | Time lost, in their words | Quote |
|---|---|---|---|
| Felix | Senior Buyer | 2 h every morning cross-checking; ~30 min per changed confirmation | "Phone calls live in nobody's notes, including mine." |
| Raj | Logistics Planner | 1.5 h a day on 3 carrier portals; ~20 min per shipment check | "The carrier knows first, then I know, then a buyer has to type it into SAP, while the plant assumes somebody else has done it." |
| Maren | Head of Procurement | 90-min Monday shortage meeting over six Excel files; buyers chase suppliers all morning | "i pay negotiators to be secretaries, apparently." |
| Nils | IT & Systems Lead | 5–10 "quick" export requests a week | "Procurement owns the values, I see the consequences in every extract, and nobody owns the cleanup." |
| Clara | Quality & Compliance | An audit in 95 days (around 16 Mar 2027); nothing warns her before a document expires | "Nothing tells me before a document expires, which is how preventable surprises become agenda items." |

## 5. One shared requirement

All five drew the same line, without seeing each other's answers:

**A tool reads, compares, flags and prepares. A person approves supplier mails, spend, SAP changes and releases.**

| Person | Their limit |
|---|---|
| Maren | "no tool sends supplier messages or commits spend without a human check." |
| Felix | "I want to approve anything sent in my name at first." |
| Raj | "I want the final button." |
| Nils | "I would review anything that changes SAP, sends supplier communication in Acme's name, or overwrites a date." |
| Clara | "A person signs any release or concession." |

Three of them also asked, unprompted, to see where an answer comes from: Felix ("a translated alert with the original attached"), Clara ("collect evidence"), Nils ("keep an audit log").

## 6. Synthesis: one core, and only the last step is tailored

**When:** 11 Dec, Karim's side chat. **Sources:** the five replies plus the data.

**The core, the same for everyone:** claims extracted from every source (SAP, PDFs, scans, tracker, emails). Each claim has its source highlighted and is linked to an order, shipment, batch or supplier. Conflicts are first-class, a person decides, and the history is kept.

**The last step, tailored to each role:**

| Person | View | What it does for them | Why (their words) |
|---|---|---|---|
| Felix | **Conflicts** | Two sources side by side; pick one. ~30 min becomes a click. | "Finding the PDF, checking the PO and working out whether the date affects Hamburg can eat half an hour very easily." |
| Raj | **Shipment timeline** (expert view) | booked → departed → stopover → arrived → unloaded → picked up → dock → received, each with date and source. Orange when overdue or stale, red when sources disagree (SHP-2026-04234: tracker in transit, SAP discharged 10 Dec). Built from `open_shipments.csv` plus each stored sync. Not the real carrier portals; carrier connections come later. | "On SHP-2026-04234, the carrier is right. The tracker is me on a Tuesday." |
| Maren | **Monday page** | Which parts may run out, why (with sources), and action buttons: email the supplier, ask for approval, assign. Gathering facts becomes deciding. | "i want exceptions w/ options and a recommendation." |
| Nils | **Order states with history** | One clear state per order (ordered, confirmed, differs, shipped, arrived, short, blocked), with who changed what and why. People serve themselves, so fewer export requests. | "Changes to purchasing objects can be traced in CDHDR and CDPOS … The reason is often less useful" |
| Clara | **Rule check / audit matching** | Rules extracted from documents become expected claims; data supplies actual claims; anything without a match shows as open, with buttons (assign, request a document, approve an exception). Closed items become audit evidence. | "A tool may collect evidence, flag expiry dates, compare a supplier confirmation's drawing revision with the released revision, and prepare the decision." |

Clara's view runs three checks on real data, each matching her own words:
1. **Drawing revision:** Dongguan moulds impeller CMP-ECP-003 to rev C; the released revision in master data is rev B (ProRotor still moulds to rev B).
2. **Expiry:** Pune's 90-day conditional release (from 1 Aug) has expired and 3 POs are on hold; the Hwaseong agreement ends 31 Dec 2026 and the Dongguan agreement on 28 Feb 2027.
3. **Failed lot:** Pune GR 5000413585 failed inspection, is still unrestricted, and has no concession.

**Honest limits:** there is no audit file in the data; the audit is known only from Clara's reply. Her release and concession spreadsheet is not in the data either.

## Scope

- **For the hackathon (ends Sat 12 Dec 23:59):** conflicts and the shipment timeline, both running on real data; the rule check with 3 rules that the agent extracts from the PDFs, not hardcoded.
- **Later:** the full audit module, carrier connections, supplier recommendation.

## Pitch line

> Everyone at Acme loses hours collecting and checking scattered information before they can do their real work. One platform: sources lined up, conflicts marked, a person decides. The core is shared and the last step is tailored to each role, so the next manufacturer gets the same core with its own views.
