# Clara Weiss, Quality & Compliance Manager

| | |
|---|---|
| Email | clara.weiss.acme@suppliers.juliansibbing.de |
| Site | Munich |
| Ask about | Quality, compliance, supplier documents |
| Status | First email sent 11 Dec 22:58, answered. |

## What we know without asking

- **Pune HV housing lot:** GR 5000413585 (8 Dec, PO 4500318940, 1,400 pcs CMP-ECP-007). Inspection report: 9 of 125 leak at the cooling jacket (AQL 1.0, reject at 4). "Booked to stock as 'unrestricted' by receiving because the supplier is listed as active. Blocking requested from Supplier Quality." Stock snapshot 11 Dec still shows the batch unrestricted.
- **Pune release:** conditional release of 2026-08-01, 90 days under PP-07 §5, so expired around 30 Oct. Extension needs the Castings Category Lead (vacant) and the Supplier Quality Lead (Daniel Okafor). 3 POs (4500318977, …986, …996) sit in `awaiting_approval`. Pune's own OCs say "approved for serial supply".
- **Impeller drawing revisions:** master data says CMP-ECP-003 rev B; Dongguan moulds to rev C ("received from Acme Engineering on 2026-08-07"); ProRotor still to rev B.
- **Unordered parts:** Dongguan shipped "transport caps" DG-CAP-040 three times, 78,000 pcs, no PO, booked to consumables.

## What she told us

- **Time sink: chasing the status of releases, concessions and certificates** across her spreadsheet, folders and email. **Nothing warns her before a document expires.**
- **Worst hand-over: failed lot → receiving.** A failed lot must be blocked before use, but she still requests the block by email after the receipt is already in free stock.
- **Pune lot (GR 5000413585): "unacceptable".** Must not be used without a concession. Daniel (Supplier Quality) would sign for a lot that passed a 100 % pressure test; **the second signature (Castings Category Lead) does not exist.**
- **Audit evidence:** supplier folder → her release/concession spreadsheet → SAP receipt trail → email folders for the approval. Finding which version was attached is the slow part.
- **May do alone:** collect evidence, flag expiry dates, **compare a supplier confirmation's drawing revision with the released revision**, prepare the decision.
- **Never alone:** a person signs any release or concession.
- **Audit in 95 days** (from 11 Dec, so around 16 Mar 2027).


## Verbatim (11 Dec, 22:58 reply)

> "the worst part is chasing the status of releases, concessions and certificates across my spreadsheet, folders and email. Nothing tells me before a document expires"

> "I am still requesting that by email after the goods receipt has entered free stock."

> "Yes, the Pune lot situation is unacceptable."

> "The second signature does not exist."

> "It takes as long as it takes to establish which version somebody attached three months ago."

> "A tool may collect evidence, flag expiry dates, compare a supplier confirmation's drawing revision with the released revision, and prepare the decision. A person signs any release or concession."

> "95 days until the audit. Not that I'm counting."

## Open questions

After the first round:
- She raised drawing revisions herself: ask about rev B (ProRotor) vs rev C (Dongguan) impellers for CMP-ECP-003.
- Next: which documents expire and where the dates live (her spreadsheet?); what the audit in 95 days checks; whether the Dongguan transport caps DG-CAP-040 matter to quality.

From before the first round:

- Who blocks a lot that fails inspection, and why the Pune lot is still unrestricted.
- How supplier claims ("approved for serial supply") are checked against Acme's own releases.
- What a tool may do alone, and what she wants to check first (asked in draft 1).
- Later: rev B vs rev C impellers, are both acceptable; what the transport caps are; which supplier documents (certificates, PPAP, contracts) she has to keep current.

## Email log

### 1. Sent 2026-12-11 22:54 from 2koteamlio@gmail.com (Karim's yes)

**Subject:** Where quality and supply meet: the failed Pune housing lot

> Dear Ms. Weiss,
>
> I'm Karim from 2KO, the team building procurement software with Acme. We're working on two things for Acme: seeing a part shortage coming before it stops the line, and chasing suppliers so confirmations and shipments don't slip. A part that fails inspection is a shortage too, so we'd like your view.
>
> 1. Which part of your week takes the most time or causes the most stress?
>
> 2. Which hand-over with another person or team causes you the most friction? For example getting a failed lot blocked after inspection, or checking what a supplier claims about its release against Acme's own records. If it's a different step, that's exactly what we'd like to hear.
>
> 3. Think of the last time two sources disagreed, like this one: the Pune HV housing lot of 8 Dec (GR 5000413585) failed incoming inspection, 9 of 125 leaking, yet SAP still shows it as unrestricted stock. How did you find out which was right, and roughly how long did it take?
>
> 4. When you have to prove where a number comes from, say for an audit or a claim against a supplier, where do you go?
>
> 5. What should a tool be allowed to do alone, and what would you want to check first?
>
> Short answers are fine.
>
> Kind regards,
> Karim, Team 2KO

#### Reply 2026-12-11 22:58 (word for word)

> Dear Karim,
>
> For the record, the worst part is chasing the status of releases, concessions and certificates across my spreadsheet, folders and email. Nothing tells me before a document expires, which is how preventable surprises become agenda items.
>
> The failed-lot handover to receiving causes the most friction. A failed lot must be blocked before anyone can consume it, and I am still requesting that by email after the goods receipt has entered free stock. That would be item 48 on my list of things that went wrong because nobody asked quality.
>
> Yes, the Pune lot situation is unacceptable. It must not be used without a concession, and Daniel would sign for a lot that passed a 100 % pressure test. The second signature does not exist.
>
> For audit evidence, I go to the relevant supplier folder, my release and concession spreadsheet, SAP for the receipt trail, and then email folders for the approval. It takes as long as it takes to establish which version somebody attached three months ago.
>
> A tool may collect evidence, flag expiry dates, compare a supplier confirmation’s drawing revision with the released revision, and prepare the decision. A person signs any release or concession. 95 days until the audit. Not that I’m counting.
>
> Kind regards,
> Clara

### 2. Sent 2026-12-12 11:11 from 2koteamlio@gmail.com (Karim's yes): round two, completeness test set

**Subject:** Which facts do you need from quality documents? (5 min, today)

> Hi Clara,
>
> Thanks for last night. We now read inspection reports, confirmations and contracts automatically, and want to test that we catch the facts you need as evidence. Partial answers are fine; today would help most.
>
> 1. Across these documents, which facts do you look for or act on? A list of 5-10 is perfect. (For example: the result and defect count in an inspection report such as GR 5000413585, the drawing revision a supplier confirms, PPAP level and the 90-day PCN clause in a contract, release and expiry dates.)
> 2. Optional: pick one recent document and tell us where each fact sits (header, table, footnote, stamp, signature) and its value.
> 3. What is often wrong, hidden or easy to miss?
>
> Thanks,
> Karim, Team 2KO

#### Reply 2026-12-12 11:14 (word for word)

> Hello Karim,
>
> For the record, I look for the part number and drawing revision, lot and purchase order reference, inspection result and defect details, PPAP level and release status, concession number and conditions, certificate scope and expiry date, the applicable change notice, and the named signatures with their dates. A conditional release also needs its start and end date, since it runs for 90 days. On confirmations, the supplier’s explicit written confirmation of the released revision matters more than an attractive PDF header.
>
> The easy misses are qualification words in footnotes, expiry dates on a separate certificate page, unsigned stamps, and a revision in a drawing attachment that differs from the one in the confirmation. Please show the original sentence or image area beside any extracted fact. A summary drops exactly the sentence an auditor asks about.
>
> ECN-2026-118 and 119 in the context documents are useful test cases. The effective date and use-up rule are in the notice text, and Purchasing needs written supplier confirmations. That is the step that got lost in August. For the record.
>
> 94 days until the audit. Not that I’m counting.
>
> Kind regards
> Clara
