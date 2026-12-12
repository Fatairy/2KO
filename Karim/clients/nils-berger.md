# Nils Berger, IT & Systems Lead (Procurement)

| | |
|---|---|
| Email | nils.berger.acme@suppliers.juliansibbing.de |
| Site | Munich |
| Ask about | Data, files, systems. **Precise questions only.** |
| Status | First email sent 11 Dec 22:57, answered. |

## What we know without asking

- Felix's "confirmed by supplier" field ticket has been with IT since 2021 and was never built; Felix uses his own Excel macros (shadow IT).
- Two PO exports: the legacy SAP layout (`;`, decimal comma, US dates, German field names incl. custom `ZZCONF`, `ZZSTAT`) up to 2025-06, the new layout from 2025-07. Company profile: "the interface changed in mid-2025".
- The legacy export has a `ZZCONF` field (promised date). The new export has `promised_date`. Neither holds a date confirmed by the supplier's OC.
- Receiving books the printed delivery-note quantity: GR 5000413588 (HV labels) is 80,000 in SAP, the scan says 8,000 handwritten.

## What he told us

- **Time sink: 5–10 "quick" export requests a week.** A changed export means testing plus the monthly transport. (Exports come from ME2N, an ALV list.)
- **Worst hand-over: master-data ownership.** Procurement owns the values, IT sees the consequences, nobody owns the cleanup. Confirms Felix's Excel next to SAP.
- **GR 5000413588:** SAP holds what was posted (101 goods receipt in MKPF/MSEG). The scan is a plant document; Raj and receiving decide what physically arrived. He did not know this incident.
- **Change history exists:** CDHDR/CDPOS show who changed purchasing fields, but rarely why. Master-data corrections need a written request from the procurement owner ("Ticket, please").
- **May do alone:** read the existing exports, flag evidence for a likely shortage or bad master data, keep an audit log.
- **He reviews:** anything that changes SAP, sends supplier mail in Acme's name, or overwrites a date.
- **Production gate:** SSO, EU hosting, a DPA, and no training on Acme data. "Every vendor this year had an agent, none of them had a DPA." 


## Verbatim (11 Dec, 22:57 reply)

> "Five to ten "quick" ones a week, then I spend time explaining that ME2N is an ALV list, not a database"

> "Procurement owns the values, I see the consequences in every extract, and nobody owns the cleanup."

> "Changes to purchasing objects can be traced in CDHDR and CDPOS, including who changed relevant fields. The reason is often less useful"

> "A tool may read the existing exports, flag evidence for a likely shortage or bad master data, and keep an audit log."

> "I would review anything that changes SAP, sends supplier communication in Acme's name, or overwrites a date."

> "Every vendor this year had an agent, none of them had a DPA."

## Open questions

After the first round:
- Still open from the first drafts: is `promised_date` the OC date or the PO-creation date; which write-back route (file, interface, keyed in).
- Next: has a tool been tried before (L5, the 2021 ticket); who may change a rule in the tool (L6); could our tool deliver the "quick" exports he is asked for (product idea, ours).

From before the first round:

- Is `promised_date` the date the supplier confirmed, or the date the buyer entered at order time?
- May an outside tool write to SAP at all, and through what (file upload, API, a person keying it in)?
- Who may correct a posted goods receipt, and how?
- Later: why the 2021 ticket is stuck; how often the portal export runs; where the OC PDFs and scans are stored at Acme.

## Email log

### 1. Sent 2026-12-11 22:54 from 2koteamlio@gmail.com (Karim's yes)

**Subject:** Precise questions on SAP data and corrections

> Hello Mr. Berger,
>
> I'm Karim from 2KO, the team building procurement software with Acme. We're working on two things for Acme: seeing a part shortage coming before it stops the line, and chasing suppliers so confirmations and shipments don't slip.
>
> 1. Which part of your week takes the most time or causes the most stress?
>
> 2. Which hand-over with another person or team causes you the most friction? For example the two SAP purchase-order export formats since the interface change in mid-2025, or buyers keeping their own Excel files next to SAP. If it's a different step, that's exactly what we'd like to hear.
>
> 3. Think of the last time two sources disagreed, like this one: goods receipt 5000413588 is booked at 80,000 HV labels, while the delivery-note scan shows 8,000, written by hand. How did you find out which was right, and roughly how long did it take?
>
> 4. When something is corrected in SAP or in those files, where is the correction recorded, and can anyone see who changed it and why?
>
> 5. What should a tool be allowed to do alone, and what would you want to check first?
>
> Short answers are fine.
>
> Kind regards,
> Karim, Team 2KO

#### Reply 2026-12-11 22:57 (word for word)

> Hello Karim,
>
> The export requests are the recurring irritation. Five to ten “quick” ones a week, then I spend time explaining that ME2N is an ALV list, not a database, and a changed export means testing plus the monthly transport.
>
> The worst hand-over is master data ownership. Procurement owns the values, I see the consequences in every extract, and nobody owns the cleanup. Felix also has more Excel beside SAP than I have cats, and I have one cat, Sudo, who at least documents his changes by knocking things off my desk.
>
> On your example, SAP holds what was posted. The 101 goods receipt is in MKPF and MSEG, while a delivery-note scan is a plant document, so Raj and receiving would establish what physically arrived. I do not know that specific incident or how long it took.
>
> Changes to purchasing objects can be traced in CDHDR and CDPOS, including who changed relevant fields. The reason is often less useful, unless somebody put it in a ticket or a text field. For a master-data correction, I need the owner in procurement to request it in writing. Ticket, please.
>
> A tool may read the existing exports, flag evidence for a likely shortage or bad master data, and keep an audit log. I would review anything that changes SAP, sends supplier communication in Acme’s name, or overwrites a date. For production I would also ask about SSO, EU hosting, DPA, and whether Acme data trains anyone’s model. Every vendor this year had an agent, none of them had a DPA.
>
> Nils

### 2. Sent 2026-12-12 11:12 from 2koteamlio@gmail.com (Karim's yes): round two, completeness test set

**Subject:** Codes that don't map: which ones matter? (5 min, today)

> Hi Nils,
>
> A precise one, as you prefer. Supplier documents carry their own codes: ProRotor's confirmations list PR-IM-0312 where SAP has CMP-ECP-003, for example. We want to check we catch the identifiers you need.
>
> 1. Which codes and identifiers on supplier documents do you need to map or check (part numbers, PO and item, GR number, batch, supplier number, units)? A list of 5-10 is perfect.
> 2. Optional: pick one document and tell us where each code sits and its value.
> 3. Which mappings are most often wrong or missing in master data?
>
> Thanks,
> Karim, Team 2KO

#### Reply 2026-12-12 11:14 (word for word)

> Hi Karim,
>
> For confirmations, match supplier number, supplier part number, Acme material number, PO number, PO item, ordered quantity, unit, confirmed delivery date and revision where they show one. Batch and GR number come later at receiving, so they are useful for traceability but do not belong on most confirmations.
>
> The Acme PO and item are the practical anchors. Supplier part numbers need a maintained cross-reference somewhere outside standard ECC material master logic, otherwise you will build Felix another spreadsheet with a nicer logo. Sudo, my cat, has better tolerance for unmapped identifiers than I do.
>
> Missing or stale supplier-to-Acme material mappings are the usual problem, especially after engineering changes. The material master is procurement's responsibility. If you identify a bad mapping, show the evidence and give us a list. Ticket, please.
>
> Supplier documents are on the supplier folders you received. SAP PO material and item data comes from EKPO, confirmations would be EKES if we actually used confirmation control. We do not, so buyers type dates into EKET in ME22N.
>
> Nils
