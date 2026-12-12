# What we learned by asking Acme's team

Source for the pitch video ("the problem: what hurts at Acme, and what we learned by asking their team"). Every point names who said it; each full reply is filed word for word at the bottom of that person's note. ✅ = the data confirms it, — = not checkable in the data.

**Status, 11 Dec 23:00:** all five answered, so the first round is complete. Felix answered twice (19:39 and 22:58), Maren at 22:55, Nils at 22:57, Raj and Clara at 22:58.

## The story in one paragraph

Everyone at Acme loses hours **carrying a fact from where it first appears to where it's needed**: a carrier status into Raj's tracker, a date from a phone call into SAP, a failed inspection into a stock block, an expiring certificate into someone's diary. Nobody owns these hand-overs, so they happen late, by hand, or not at all. All five drew the same limit: **a tool may read, compare, flag and prepare, but a person presses the button.**

## Pains, ranked

| # | Pain | Who | Their words | Time it costs | Data |
|---|---|---|---|---|---|
| P1 | **New dates and statuses don't reach SAP or the next person.** Carrier → Raj → buyer types it in; phone call → scribbled note → SAP later → Raj later. The plant assumes someone already did it. | Raj, Felix | Raj: "The carrier knows first, then I know, then a buyer has to type it into SAP, while the plant assumes somebody else has done it." Felix: "Phone calls live in nobody's notes, including mine." | — | ✅ SHP-2026-04234: the tracker is stale (Raj: "the carrier is right"). PO 4500318980: SAP is stale (Felix: "probably me") |
| P2 | **Finding out what was actually confirmed, or where something actually is.** Every case is checked by hand. | Felix, Raj | Felix: "The time sink is finding out what was actually confirmed." / "Finding the PDF, checking the PO and working out whether the date affects Hamburg can eat half an hour very easily." | Felix: 2 h every morning, ~30 min per case. Raj: ~20 min per shipment | ✅ 3 OC lines confirm a later date than SAP (4500318980/1 Hwaseong (open), 4500318726/1 Boise and 4500318822/1 Karton Nowak (both delivered); `contracts/core/fixtures/oc-later-than-sap.json`); the tracker misses 11 of 28 shipments |
| P3 | **Chasing status instead of doing the real work.** | Raj, Maren | Raj: "chasing ETAs across three carrier portals and copying them into v38 of my tracker. About an hour and a half most days". Maren: "my buyers chase suppliers all morning. i pay negotiators to be secretaries, apparently." | Raj: 1.5 h/day. Buyers: "all morning" | ✅ the data has tracker v37; Raj is already on v38 |
| P4 | **The weekly shortage picture is put together by hand.** | Maren | "monday shortage mtg is 90 mins of six excel files" | 90 min/week | ✅ the W51 plan says "ok" for parts below safety stock |
| P5 | **A failed lot is blocked only after it is already in free stock.** The block is requested by email after goods receipt. | Clara | "I am still requesting that by email after the goods receipt has entered free stock." | — | ✅ Pune GR 5000413585 failed inspection and is still unrestricted |
| P6 | **Nothing warns before a release or certificate expires.** Status lives in a spreadsheet, folders and email. | Clara | "Nothing tells me before a document expires, which is how preventable surprises become agenda items." | Audit in 95 days | ✅ Pune's conditional release expired around 30 Oct; 3 POs on hold |
| P7 | **Nobody owns master-data cleanup, and IT drowns in export requests.** Buyers build their own Excel; the 2021 field ticket never landed. | Nils, Felix | Nils: "Procurement owns the values, I see the consequences in every extract, and nobody owns the cleanup." Felix: "otherwise you wait for IT" | Nils: 5–10 requests/week | ✅ two PO export layouts; stale supplier price master |
| P8 | **Foreign-language documents get read "just enough".** | Felix, Raj | Felix: "use enough translation to find dates and quantities". Raj: a Polish notice "can become my problem very quickly once no cartons turn up" | — | ✅ the Karton Nowak shutdown notice is in Polish only |

## What they'd want

| Want | Who | Their words |
|---|---|---|
| Exceptions with options and a recommendation, not raw data | Maren | "i want exceptions w/ options and a recommendation." |
| A mismatch flagged before it causes trouble | Felix | "A tool that flags the mismatch before it becomes a Friday drama would get my attention." |
| Read documents, compare with the PO, flag a changed date or quantity, prepare a chase mail, send reminders | Felix | "Let software read documents, compare them with the PO, flag a changed date or quantity, and prepare a chase mail. It can remind people all day long." |
| A translated alert **with the original attached** | Felix | "A translated alert with the original attached would be useful" |
| Pull carrier status, flag a real part risk, prepare the truck or air-freight booking | Raj | "A tool can pull carrier status and flag a real part risk. It can prepare a truck or air-freight booking too" |
| Short alerts where he already is (WhatsApp, half joking) | Raj | "Could this not be WhatsApp? Says IT." |
| Collect evidence, flag expiry dates, compare drawing revisions, prepare the decision | Clara | "A tool may collect evidence, flag expiry dates, compare a supplier confirmation's drawing revision with the released revision, and prepare the decision." |
| Read the existing exports, flag evidence of shortages or bad master data, keep an audit log | Nils | "A tool may read the existing exports, flag evidence for a likely shortage or bad master data, and keep an audit log." |

## What they'd never accept

| Never | Who | Their words |
|---|---|---|
| Supplier messages or spend without a human check | Maren | "no tool sends supplier messages or commits spend without a human check." |
| Mail in his name without his approval (at first) | Felix | "I want to approve anything sent in my name at first." |
| A transport booking without him | Raj | "I want the final button." |
| A new portal, or a long daily email | Raj | "please no new portal or daily novel by email" |
| A tool signing a release or concession | Clara | "A person signs any release or concession." |
| SAP changes, supplier mail or overwritten dates without his review | Nils | "I would review anything that changes SAP, sends supplier communication in Acme's name, or overwrites a date." |
| No DPA, no EU hosting, no SSO, or Acme data used for training | Nils | "Every vendor this year had an agent, none of them had a DPA." |

## Product implications (ours)

1. **Agents prepare, people press the button.** All five drew this line. The core interaction is an approval card: the claim, the evidence (original document, highlighted), the proposed action, and approve / edit / reject.
2. **Every alert carries its source.** Felix wants the original attached, Clara wants evidence, Nils wants an audit log. Three people asked for traceability without being prompted.
3. **The hand-over is the product.** Carrier → SAP (Raj), phone date → SAP → Raj (Felix), failed inspection → stock block (Clara). The agent carries the fact to the next person and asks them to confirm it.
4. **Meet them where they already work.** No new portal and no long email (Raj). A short exception with options and a recommendation (Maren).
5. **Read SAP, don't write to it (yet).** Nils reviews every write. For the pilot: read the exports, propose the SAP change, and a person keys it in or approves it. CDHDR/CDPOS is the audit trail on Acme's side.
6. **Enterprise checklist for the business case:** SSO, EU hosting, a DPA, no training on customer data (Nils). Worth saying in the pitch, because by his account every other vendor this year missed it.
7. **Trust ramp:** Felix said "at first". Approve each mail now, approve rules later.
8. **Dates have meanings.** "production completion rather than collection" (Felix): the extractor has to keep what a date means, not just the date.

## Decided with Karim (11 Dec, side chat): one core, tailored last step

The full story with dates and sources is in [HISTORY.md](HISTORY.md).

**Core, shared by everyone:** claims from every source (SAP, PDFs, scans, tracker, emails), each with its source highlighted and linked to an order, shipment, batch or supplier. Conflicts are first-class, a person decides, and the history is kept.

| Person | Tailored view | Answers their pain |
|---|---|---|
| Felix | **Conflicts:** two sources side by side, pick one (~30 min becomes a click) | P1, P2 |
| Raj | **Shipment timeline:** booked → … → received, each step with date and source; orange when stale or overdue, red when sources disagree. Built from `open_shipments.csv` plus stored syncs, not live carrier portals | P1, P3 |
| Maren | **Monday page:** parts that may run out, why (with sources), and buttons to email the supplier, ask for approval, or assign | P4, plus "exceptions w/ options and a recommendation" |
| Nils | **Order states with history:** one state per order, with who changed what and why; people serve themselves, so fewer exports | P7 |
| Clara | **Rule check / audit matching:** rules extracted from documents vs claims in the data; anything unmatched stays open until closed, and closed items become audit evidence. Three real checks: Dongguan rev C vs released rev B (reframed 12 Dec: ECN-2026-118 makes rev C released from 14 Dec, so the check is each supplier's written confirmation of rev C; see HISTORY step 7); expired Pune release and the ending Hwaseong and Dongguan contracts; the failed Pune lot still unrestricted with no concession | P5, P6 |

**Limits to state honestly:** there is no audit file in the data (the audit is known only from Clara's reply), and her release spreadsheet isn't in the data either. The timeline doesn't use the real carrier portals.

**Scope for the hackathon (ends 12 Dec 23:59):** conflicts and the shipment timeline, for real; the rule check with 3 rules the agent extracts from the PDFs, not hardcoded. **Later:** full audit module, carrier connections, supplier recommendation.

**Pitch line:** Everyone at Acme loses hours collecting and checking scattered information before they can do their real work. One platform: sources lined up, conflicts marked, a person decides. The core is shared and the last step is tailored to each role, so the next manufacturer gets the same core with its own views.

## Numbers for the video (as they said them)

- Felix: 2 hours of detective work every morning; ~30 minutes to check one changed confirmation.
- Raj: 1.5 hours most days chasing ETAs across three carrier portals; ~20 minutes to check one shipment.
- Maren: a 90-minute Monday shortage meeting over six Excel files; buyers chasing suppliers all morning.
- Nils: 5–10 "quick" export requests a week.
- Clara: audit in 95 days.

## Who does what (for the product's routing)

| Decision or job | Who | Source |
|---|---|---|
| Line risk, planning view, carrier ETAs, transport booking (final button) | Raj | Felix, Raj |
| What physically arrived (scan vs SAP) | Raj and receiving | Nils |
| Phoning a late electronics supplier; approving mail sent in his name | Felix | Felix |
| Karton Nowak and ProRotor | Paul Winter (does not answer project teams) | Felix, org chart |
| Spend, exceptions, policy for messaging suppliers | Maren | Felix, Maren, PP-07 §6 |
| Expedite air freight up to EUR 200k a month | Category Lead; above that the CPO | PP-07 §4 |
| Blocking a failed lot; release and concession records | Clara requests the block; Daniel Okafor signs concessions together with the Category Lead | Clara |
| Castings Category Lead signature | **vacant**: "The second signature does not exist." | Clara, contacts.csv |
| SAP changes, master-data corrections (written ticket from the procurement owner) | Nils | Nils |
| Dock slot in Hamburg | Katrin Jansen, deputy Raj | PP-07 §3 |
