# Felix Brunner, Senior Buyer (Electronics)

| | |
|---|---|
| Email | felix.brunner.acme@suppliers.juliansibbing.de |
| Site | Munich, reports to Tobias Brandt (Category Lead Electronics) |
| Ask about | Suppliers, orders, stock, how things really run |
| Owns | Hwaseong (MCB, 70%) and Boise (MCB, 30%); buyer on most electronics POs |
| Status | 1 email answered (11 Dec). Follow-up sent 11 Dec 22:54, answered. |

## What he told us

### Reply of 11 Dec 22:58 (follow-up)

- **Worst hand-over: phone call → SAP → Raj.** He scribbles the new date, updates SAP later, messages Raj later. "Phone calls live in nobody's notes, including mine."
- **PO 4500318980:** the supplier confirmation is the current promise; SAP is stale because nobody (probably he) updated it. Checking one case (find PDF, check PO, work out the effect on Hamburg) takes **about half an hour**.
- **Rule of thumb: the newest information wins**, until a date turns out to mean production completion, not collection. (Date meaning matters.)
- Korean/Chinese: asks the supplier or translates just enough for dates and quantities. Polish is Paul Winter's supplier (Karton Nowak).
- **Wants: a translated alert with the original attached**, and to see the original before escalating.
- **May do alone:** read documents, compare with the PO, flag a changed date or quantity, prepare a chase mail, send reminders.
- **Approval:** anything sent in his name, at first. Suppliers would notice a change in tone.

### Reply of 11 Dec 19:39 (first email)

- Morning: SAP, then the inbox, then the weekly plan, and about two hours of cross-checking by hand.
- Trusts SAP stock after goods receipt, less while goods are in transit.
- Line risk and near-stop history belong to Raj, not procurement.
- Late board shipment: he phones Seo-yeon (Hwaseong) or Megan (Boise), chases a confirmed date, pulls Raj in for transport.
- Spend and exceptions: Maren approves.
- **Biggest time sink: finding out what the supplier actually confirmed.** OC PDFs come by mail; he files them and types dates into SAP, "most of them". Differences from the order go unread.
- Asked IT for a "confirmed by supplier" field in 2021; never built. He uses his own Excel macros.

## Verbatim

> "I start in SAP, then the inbox, then usually the weekly plan from logistics, and play detective for the first two hours."

> "SAP stock is useful, though I trust it more after goods receipt than while something is still on a truck, and Raj owns the planning view and actual line risk."

> "The time sink is finding out what was actually confirmed. PDFs arrive by mail, I file them and type dates into SAP, most of them, and when the confirmation differs from the order then nobody read it."

> "A tool that flags the mismatch before it becomes a Friday drama would get my attention."

> "IT has had my 'confirmed by supplier' field ticket since 2021, so I made Excel macros because otherwise you wait for IT."

### From the 11 Dec 22:58 reply

> "Phone calls live in nobody's notes, including mine."

> "SAP is still showing the old date because somebody, probably me, has not updated it yet."

> "Finding the PDF, checking the PO and working out whether the date affects Hamburg can eat half an hour very easily."

> "the newest piece of information wins, until it turns out the supplier meant production completion rather than collection."

> "A translated alert with the original attached would be useful"

> "Let software read documents, compare them with the PO, flag a changed date or quantity, and prepare a chase mail. It can remind people all day long. I want to approve anything sent in my name at first."

> "Seo-yeon would call me within a minute if a robot suddenly started writing like Felix."

## Data check (ours)

Confirms: 297 OC PDFs in four languages; 5 OCs confirm prices above the PO; 14 OC lines confirm a later date than the ERP promised date (2 to 14 days; 11 of them Felix's Boise and Hwaseong POs; our own parse, DATA_ANALYSIS.md says 3); Boise OCs say freight is added to the invoice while SAP says DDP; no confirmed-date field in the exports.

## Open questions

After the first round:
- "At first": what would make him let the agent send without approval later? (trust ramp)
- How should the agent sound to Seo-yeon and Megan (L7)?
- How far ahead he must know about a shortage (L3).
- Paul Winter (Karton Nowak, ProRotor) does not answer project teams; the Polish notice question goes nowhere at Acme.

From before the first round:

- One real recent mismatch: what was different, who noticed, what it cost.
- Which OCs get typed in and which get skipped, and why.
- Where a date from a phone call ends up.
- What a flagged mismatch should trigger: tell him, draft a supplier mail, or update SAP.
- What a tool may do alone, and what he wants to check first (asked in draft 2).

## Email log

### 1. Sent 2026-12-11 19:35, answered 19:39
Full thread: [brain/threads/2026-12-11_felix_shortages.md](../../brain/threads/2026-12-11_felix_shortages.md)

### 2. Sent 2026-12-11 22:54 from 2koteamlio@gmail.com (Karim's yes)

Reply in the existing thread. Skips the broad-pain question: Felix already answered it.

**Subject:** Re: Quick questions about how you spot part shortages

> Hi Felix,
>
> Thanks, that helped a lot. We're working on two things for Acme: seeing a part shortage coming before it stops the line, and chasing suppliers so confirmations and shipments don't slip. Your point about confirmations fits right in, so a few follow-ups:
>
> 1. Which hand-over with another person or team causes you the most friction? For example typing supplier confirmations into SAP, or chasing a new date by phone and then passing it on to Raj. If it's a different step, that's exactly what we'd like to hear.
>
> 2. Think of the last time two sources disagreed, like this one: Hwaseong's confirmation for PO 4500318980 says 1 Feb, while SAP still promises 25 Jan. How did you find out which was right, and roughly how long did it take?
>
> 3. Suppliers write in Korean, Chinese and Polish. How do you handle documents you can't read, and has something been missed? (Karton Nowak's notice of this weekend's plant shutdown, for example, is in Polish only.)
>
> 4. What should a tool be allowed to do alone, and what would you want to check first?
>
> Short answers are fine.
>
> Thanks,
> Karim, Team 2KO

Note for Karim: PO 4500318980 is Felix's own (Hwaseong MCB-48) and still open. Parsing all OC PDFs against `promised_date` gives 14 lines with a later confirmed date (Boise 7, Hwaseong 4, Dongguan 2, Karton Nowak 1).

#### Reply 2026-12-11 22:58 (word for word)

> Hi Karim,
>
> The awkward hand-over is the phone call to the SAP record and then to Raj. Seo-yeon gives me a new date, I scribble it down, later update SAP and message Raj, assuming I get pulled into three other things first. Phone calls live in nobody’s notes, including mine.
>
> On that Hwaseong example, I’d treat the supplier confirmation as the current promise and call Seo-yeon if it matters. SAP is still showing the old date because somebody, probably me, has not updated it yet. Finding the PDF, checking the PO and working out whether the date affects Hamburg can eat half an hour very easily. On paper, yes. In real life … the newest piece of information wins, until it turns out the supplier meant production completion rather than collection.
>
> For Korean or Chinese documents I usually ask the supplier contact or use enough translation to find dates and quantities. Polish is Paul’s world with Karton Nowak, so ask him about that shutdown notice. A translated alert with the original attached would be useful, though I would want to see what it actually says before escalating a plant shutdown.
>
> Let software read documents, compare them with the PO, flag a changed date or quantity, and prepare a chase mail. It can remind people all day long. I want to approve anything sent in my name at first. Seo-yeon would call me within a minute if a robot suddenly started writing like Felix.
>
> Felix
