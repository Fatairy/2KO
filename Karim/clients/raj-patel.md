# Raj Patel, Logistics Planner

| | |
|---|---|
| Email | raj.patel.acme@suppliers.juliansibbing.de |
| Site | Hamburg, reports to Maren Vogt; deputy plant manager for dock slots (PP-07 §3) |
| Ask about | Shipments, deliveries, the plan |
| Owns | Weekly plan (W51), the shipment tracker `open_shipments_tracker_v37_FINAL_final2.xlsx`, line risk (per Felix) |
| Status | First email sent 11 Dec 22:58, answered. |

## What we know without asking

- Felix: "Raj owns the planning view and actual line risk"; Raj "would have the proper history, since he hears it from receiving and the plant first".
- Tracker has 17 rows; SAP has 28 open shipments. The tracker misses all 11 booked shipments and all air and road shipments.
- SHP-2026-04234 (ProRotor rotors, PO 4500318944): tracker says in transit; SAP says discharged at CTA Hamburg on 10 Dec, waiting for pick-up.
- W51 plan says "ok" for every part, even those below safety stock: rotor 004, housing 005, carton 009 (4.2 days of cover). It flags magnets MAG-005 as CHECK, which are never bought separately.
- Karton Nowak's carton lines are down 12 Dec 14:00 to 14 Dec 06:00 (Polish notice of 30 Nov).

## What he told us

- **Time sink: chasing ETAs across three carrier portals and copying them into his tracker (now v38)**, about 1.5 h most days, plus urgent calls before shift start. "Today I am the interface."
- **Worst hand-over: carrier update → Raj → buyer types it into SAP**, while the plant assumes someone already did.
- Felix calls him when it is already too late.
- **SHP-2026-04234: the carrier is right, the tracker is stale.** Checking means the carrier portal or ringing the carrier (Nordhav) for ATA/POD: about 20 minutes if they pick up.
- Does not read foreign-language supplier notices; that is the buyer's job. But a missed Polish shutdown notice becomes his problem when no cartons arrive.
- **May do alone:** pull carrier status, flag a real part risk, prepare a truck or air-freight booking. **He wants the final button.**
- **Never:** a new portal, or a long daily email. Asks for WhatsApp (and jokes that IT says no).


## Verbatim (11 Dec, 22:58 reply)

> "The time sink is chasing ETAs across three carrier portals and copying them into v38 of my tracker. About an hour and a half most days"

> "Today I am the interface. The interface needs coffee."

> "The carrier knows first, then I know, then a buyer has to type it into SAP, while the plant assumes somebody else has done it."

> "Felix calls me when it's already too late"

> "On SHP-2026-04234, the carrier is right. The tracker is me on a Tuesday."

> "It can prepare a truck or air-freight booking too, but I want the final button."

> "And please no new portal or daily novel by email. Could this not be WhatsApp?"

## Open questions

After the first round:
- Answered all five. The near-stop history (asked indirectly by Felix) is still open.
- Next: how far ahead he must know about a shortage (L3); cost of one line-stop hour and when it last happened (L1); which channel works if not WhatsApp (L2); which carriers/portals (Nordhav = LSP-01?).

From before the first round:

- When a part last nearly stopped a line, and how he found out.
- When tracker and SAP disagree, which he believes and how he checks.
- What one daily alert would have to say for him to act.
- Later: who he tells when a delivery slips; how much of his week goes into the tracker; whether he saw the Karton Nowak notice; how a delivery-note quantity is checked on the dock (HV labels: scan 8,000, SAP 80,000).

## Email log

### 1. Sent 2026-12-11 22:53 from 2koteamlio@gmail.com (Karim's yes)

**Subject:** Line risk and hand-overs in Hamburg: Felix said you're the one to ask

> Hi Raj,
>
> I'm Karim from 2KO, the team building procurement software with Acme. We're working on two things for Acme: seeing a part shortage coming before it stops the line, and chasing suppliers so confirmations and shipments don't slip. Felix told us you own the planning view and the real line risk.
>
> 1. Which part of your week takes the most time or causes the most stress?
>
> 2. Which hand-over with another person or team causes you the most friction? For example keeping the tracker in line with SAP, or hearing late that a delivery has slipped. If it's a different step, that's exactly what we'd like to hear.
>
> 3. Think of the last time two sources disagreed, like this one: your tracker still shows SHP-2026-04234 in transit, while SAP says it was discharged in Hamburg on 10 Dec. How did you find out which was right, and roughly how long did it take?
>
> 4. Suppliers write in Korean, Chinese and Polish. How do you handle documents you can't read, and has something been missed? (Karton Nowak's notice of this weekend's plant shutdown, for example, is in Polish only.)
>
> 5. What should a tool be allowed to do alone, and what would you want to check first?
>
> Short answers are fine.
>
> Thanks,
> Karim, Team 2KO

#### Reply 2026-12-11 22:58 (word for word)

> Hi Karim,
>
> The time sink is chasing ETAs across three carrier portals and copying them into v38 of my tracker. About an hour and a half most days, plus calls when somebody suddenly needs an answer before shift start. Today I am the interface. The interface needs coffee.
>
> The worst hand-over is the carrier update to SAP. The carrier knows first, then I know, then a buyer has to type it into SAP, while the plant assumes somebody else has done it. Felix calls me when it’s already too late, but he brings biscuits.
>
> On SHP-2026-04234, the carrier is right. The tracker is me on a Tuesday. I would check the carrier portal, probably ring Nordhav for ATA or POD, and it can easily take 20 minutes if they pick up.
>
> I don’t really process foreign-language supplier notices. Supplier documents sit in each supplier folder and Felix or the relevant buyer should chase and interpret them. A Polish shutdown notice can become my problem very quickly once no cartons turn up, naturally in Hamburg rain.
>
> A tool can pull carrier status and flag a real part risk. It can prepare a truck or air-freight booking too, but I want the final button. And please no new portal or daily novel by email. Could this not be WhatsApp? Says IT.
>
> Raj
> (yard, gate 3)

### 2. Sent 2026-12-12 11:11 from 2koteamlio@gmail.com (Karim's yes): round two, completeness test set

**Subject:** Which facts do you need from a delivery note? (5 min, today)

> Hi Raj,
>
> Short one, as promised. We now read the delivery notes and shipping papers from receiving in Hamburg, and want to check we catch what you need for the booked -> received timeline. Partial answers are fine; today would help most.
>
> 1. When you look at a delivery note or shipment paper, which facts do you look for or act on? A list of 5-10 is perfect. (For example: note date, the RECEIVED stamp date, carrier, package count, weight, who signed.)
> 2. Optional: pick one recent note and tell us where each fact sits (printed header, line, stamp, handwriting) and its value.
> 3. What is often wrong, hidden or easy to miss on them?
>
> Thanks,
> Karim, Team 2KO

#### Reply 2026-12-12 11:15 (word for word)

> Hi Karim,
>
> For my timeline I need the supplier, delivery note number and date, carrier, vehicle or container reference, arrival and receiving date, part numbers, quantity per line, package count, and who signed it. The useful moment is the receiving stamp or handwriting at the bottom, because a printed note date tells me very little about when the truck actually reached us.
>
> The supplier and note number are usually in the header, parts and quantities in the line table, carrier and container reference can be in the header or scribbled near it, and the receiving stamp is wherever Receiving found space. Very scientific. Package counts are easy to miss when they sit in tiny print next to the packing reference, and partial deliveries can look complete if nobody marks the short quantity clearly.
>
> The receiving images are in acme/receiving/PLT-HAM. If you can turn those papers into one clean received event linked to the shipment, v38 can finally retire with dignity. Could this not be WhatsApp? Says IT, apparently no.
>
> Raj
> (yard, gate 3)
