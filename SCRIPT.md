# Keel — Hackathon Promo Video Script

**Product:** Keel — *"Keep every part above zero."*  
**Runtime:** `5:00`  
**Team:** 2KO · CSEE × OpenAI Hackathon 2026

---

## The case we follow from start to finish

One real order line, live in the app, carries the whole video:

| | |
|---|---|
| **Order** | PO `4500318980/1` · 19,000 **MCB-48 motor control boards** (`CMP-ECP-001`) from **Hwaseong Electronics**, Busan |
| **Buyer** | **Felix Brunner**, Senior Buyer (also a role in the app) |
| **The problem** | SAP says the boards arrive **25 Jan 2027**. The supplier's own order confirmation (a PDF) says **1 Feb 2027**. |
| **Shipment** | `SHP-2026-04299`, by sea from Busan, *booked*: port ETA Hamburg 23 Jan, **no dock date** |
| **Stock** | 68,965 boards usable, used at 5,700 a day by two pump lines: **ECP-48** and **ECP-HV** |
| **Why this one** | Keel read all 297 order confirmations and found exactly **3** lines where the supplier's date is later than SAP's. This is one of them. |
| **Solved by** | Keel flags the disagreement → shows both sources → Felix asks the supplier → Keel drafts the email to **Seo-yeon Kim** → Felix approves and sends → Keel tracks the mailbox; the reply is read automatically → Felix accepts the update **25 Jan → 1 Feb** → the case keeps its own history |

The video is built as five on-screen chapters. Each chapter shows one core feature on this same order:

| Chapter | Feature |
|---|---|
| **FIND** | Stock against demand, and shipments traced from dispatch to port to dock |
| **PROVE** | Conflicting sources side by side, every number opening its highlighted source (traceability) |
| **ASK** | Keel drafts the supplier email; a person approves it |
| **TRACK** | The mailbox is watched every minute; the reply is matched and read |
| **SOLVE** | One proposed change, accepted by a person, with the case history as proof |

---

## Full Spoken Script (Read-Through)

Nineteen thousand motor control boards. SAP says they arrive on the twenty-fifth of January.

The supplier's own confirmation says the first of February. Nobody has noticed yet.

Felix is the buyer. To find out which date is true, he does what every buyer does: SAP in one tab, the shipment export in another, the supplier's PDF in a third, stock in spreadsheet version thirty-eight—and an email to Korea he'll chase for days.

Two hours later, he still can't answer the question that matters: will the line have its boards?

As one Head of Procurement told us: *"I pay negotiators to be secretaries."*

Multiply that by every order, every supplier, every morning—and a wrong date only surfaces when the line is waiting for parts.

Meet **Keel**: stock, shipments, documents and supplier email in one place. Every number traced to its source—and nothing changes until a person approves.

*[FIND]* Felix's morning now starts on one screen. On **Pumps**, Keel shows how long each pump line can run and which part limits it. These boards feed two lines, ECP-48 and ECP-HV—so a wrong date here is two lines' problem.

On **Parts**, every part gets one row. Stock is matched against demand, day by day: sixty-nine thousand boards, used at fifty-seven hundred a day. Green is certain. Amber means a day depends on a delivery nobody has confirmed. And every shipment feeding the part sits right on the line.

Felix's order rides on this one: SHP-2026-04299, by sea from Busan. Keel traces it step by step—dispatch, port, dock—each with its source. Port in Hamburg on the twenty-third. Dock date: nobody has given one. And a pin flags the order itself.

*[PROVE]* Open the pin, and Keel shows the disagreement plainly. SAP promises the twenty-fifth; the supplier's order confirmation says the first of February. Not a guess, not a score—two sources, side by side.

One click opens SAP's row, highlighted. Another opens the supplier's PDF with the date boxed on the page—make it larger and read it yourself. Every value shows whether it's verified or disputed, and what read it.

Behind that box, Keel read all two hundred and ninety-seven order confirmations—in Korean, Chinese, Polish and English—and found exactly three where the supplier's date is later than SAP's. Felix's order is one of them. Reading every document cost under twenty cents.

*[ASK]* Keel offers the choices right there: use SAP's date, use the supplier's, or ask the supplier. Felix decides to ask.

Keel writes the email to Seo-yeon Kim at Hwaseong: the order, the nineteen thousand pieces, both dates, and a clear request for a firm date. Felix can edit any word. Then the rule every person we interviewed insisted on: nothing leaves until a human presses **Approve and send**.

*[TRACK]* Then Keel keeps watch. The sent email appears under Emails. The team mailbox is checked every minute—and you can see exactly when it last looked. If the supplier stays silent, Keel drafts a reminder, and that waits for approval too.

Minutes later, Seo-yeon replies. Keel matches the reply to the order and reads it: the full nineteen thousand on the first of February; a partial delivery on the twenty-fifth is only under review. The exact sentence is highlighted in the email, and the whole thread sits under Contacts.

*[SOLVE]* Keel turns the reply into one proposed change—twenty-fifth of January to the first of February—and warns that it's later than requested. Felix checks it, and accepts.

The pin turns to a check mark. The conflict is closed, with the supplier's email as proof. And the case keeps its own history: who decided, when, and why.

Two hours of tab-hopping became a few minutes and three approvals. And Keel does this for every order and every shipment, refreshing from the portal every hour—every AI call logged and capped, every action ending at a person's approval.

Every number traced to its source. Every move approved by you. **Keel**—keep every part above zero.

---

## Scene-by-Scene Breakdown

### Act 1 — The hook: one order, two dates (0:00–1:03)

| Time | Beat | Visual on Screen | Narration |
|---|---|---|---|
| **0:00–0:06** | **Cold open: two dates** | Black. Bass hit. Two date stamps slam in from opposite sides: **`SAP · 25 JAN`** (left) and **`SUPPLIER · 1 FEB`** (right). A red **≠** snaps between them. Small type underneath: `PO 4500318980/1 · 19,000 MCB-48 boards`. | *"Nineteen thousand motor control boards. SAP says they arrive on the twenty-fifth of January."* |
| **0:06–0:12** | **The buried PDF** | Push in on the supplier's order confirmation PDF. A red scan line travels down the page and stops on the **Confirmed** date, `2027-02-01`, which glows. The rest of the page stays grey. | *"The supplier's own confirmation says the first of February. Nobody has noticed yet."* |
| **0:12–0:30** | **Felix's morning** | Over-the-shoulder on **Felix** (buyer, coffee, two monitors). Hard cuts, each window punching in:<br>• the SAP order row, `4500318980/1 · 25 Jan`;<br>• the shipment export, `SHP-2026-04299 · booked · port 23 Jan · dock ?`;<br>• the PDF;<br>• `Stock_W51_v38.xlsx`, `68,965 · 5,700/day`;<br>• an email draft to Busan, with a world clock showing **+8 h**. | *"Felix is the buyer. To find out which date is true, he does what every buyer does: SAP in one tab, the shipment export in another, the supplier's PDF in a third, stock in spreadsheet version thirty-eight—and an email to Korea he'll chase for days."* |
| **0:30–0:38** | **Tab explosion** | The windows multiply 1 → 4 → 9 → 14. The HUD ticks `14 TABS · 4 SYSTEMS · 1 SUPPLIER`; the clock races `06:00 → 08:10`; sticky notes pile up. Everything freezes on kinetic type: **"WILL THE LINE HAVE ITS BOARDS?"** | *"Two hours later, he still can't answer the question that matters: will the line have its boards?"* |
| **0:38–0:45** | **The quote** | The frozen windows desaturate. Word-by-word slam: *"I pay negotiators to be secretaries."* Caption: `Head of Procurement, Acme interview`. | *"As one Head of Procurement told us: I pay negotiators to be secretaries."* |
| **0:45–0:53** | **Scale it up** | The single order row duplicates into hundreds of rows scrolling past (orders, suppliers, shipments), each with a tiny **≠** flickering. They drain into an assembly-line icon that stops on a red `WAITING FOR PARTS`. | *"Multiply that by every order, every supplier, every morning—and a wrong date only surfaces when the line is waiting for parts."* |
| **0:53–1:03** | **Rewind into one platform: Keel reveal** | Rewind whoosh. The 14 windows fly back and magnet-snap into **one** screen, each into its place: stock bars, shipment steps, the two dates side by side, the email.<br>**Traceability beat:** a glowing thread runs from `1 FEB` to the boxed date in the PDF.<br>**Human beat:** a cursor hovers **Approve and send**; a `Waiting for you` tag pulses and nothing moves.<br>It settles into the **Keel** Waterline K mark + *"Keep every part above zero."*, then irises into the live app. | *"Meet Keel: stock, shipments, documents and supplier email in one place. Every number traced to its source—and nothing changes until a person approves."* |

### Act 2 — FIND: stock and shipments (1:03–2:00)

| Time | Beat | Visual on Screen (real app) | Narration |
|---|---|---|---|
| **1:03–1:20** | **Chapter card → Pumps** | Chapter card **`01 · FIND`**. **Pumps** page: each pump's runway bar with its limiting part. Highlight that **MCB-48** feeds both **ECP-48** and **ECP-HV**: a thin line runs from the part to both pump bars. | *"Felix's morning now starts on one screen. On Pumps, Keel shows how long each pump line can run and which part limits it. These boards feed two lines, ECP-48 and ECP-HV—so a wrong date here is two lines' problem."* |
| **1:20–1:42** | **Parts timeline** | **Parts** timeline, part **Motor Control Board MCB-48**. Slow pan along the row: green days (68,965 usable, 5,700/day), the supply line underneath with a firm air delivery docking Mon 14, then amber sea shipments at port with *no dock date* (`?`). | *"On Parts, every part gets one row. Stock is matched against demand, day by day: sixty-nine thousand boards, used at fifty-seven hundred a day. Green is certain. Amber means a day depends on a delivery nobody has confirmed. And every shipment feeding the part sits right on the line."* |
| **1:42–2:00** | **This order's shipment** | Expand **Shipments & issues**: `SHP-2026-04299 · 19,000 · booked`, traced as **dispatch → port DEHAM 23 Jan → dock ?**. Click a step: its source row opens in the pop-up. Push in on the **pin** on the row: *Supplier date · PO 4500318980/1*. | *"Felix's order rides on this one: SHP-2026-04299, by sea from Busan. Keel traces it step by step—dispatch, port, dock—each with its source. Port in Hamburg on the twenty-third. Dock date: nobody has given one. And a pin flags the order itself."* |

### Act 3 — PROVE: conflicts and traceability (2:00–2:52)

| Time | Beat | Visual on Screen (real app) | Narration |
|---|---|---|---|
| **2:00–2:18** | **Chapter card → the conflict** | Chapter card **`02 · PROVE`**. Click the pin. The pop-up opens: **PO 4500318980/1: supplier confirms 2027-02-01, SAP says 2027-01-25**. Two source cards sit side by side: **SAP promised date 2027-01-25** and **Supplier OC "Confirmed" column 2027-02-01**. | *"Open the pin, and Keel shows the disagreement plainly. SAP promises the twenty-fifth; the supplier's order confirmation says the first of February. Not a guess, not a score—two sources, side by side."* |
| **2:18–2:36** | **Traceability** | • Click the SAP card: the purchase-order sheet opens on **row 557**, highlighted.<br>• Click the OC card: the supplier's **PDF** opens with the date **boxed** on page 1.<br>• Press **Larger**: the page fills the screen.<br>• Close-up on a value: the **lock** (verified) and **warning** (disputed) icons, then **Details → Read by**.<br>Reuse the glowing thread from the reveal. | *"One click opens SAP's row, highlighted. Another opens the supplier's PDF with the date boxed on the page—make it larger and read it yourself. Every value shows whether it's verified or disputed, and what read it."* |
| **2:36–2:52** | **At scale** | Motion graphic over a blurred grid of PDFs in four scripts (한국어 · 中文 · Polski · English): counters roll **`297 order confirmations`**, **`1,569 values read · 99.9% right`**, **`3 later than SAP · 0 false alarms`**. One of the three lights up: `4500318980/1`. A last counter: **`< $0.20`**. | *"Behind that box, Keel read all two hundred and ninety-seven order confirmations—in Korean, Chinese, Polish and English—and found exactly three where the supplier's date is later than SAP's. Felix's order is one of them. Reading every document cost under twenty cents."* |

### Act 4 — ASK: the draft and the approval gate (2:52–3:28)

| Time | Beat | Visual on Screen (real app) | Narration |
|---|---|---|---|
| **2:52–3:06** | **Chapter card → the choice** | Chapter card **`03 · ASK`**. In the pop-up, the action block offers **Use SAP value**, **Use supplier value** and **Ask the supplier**, each with what it would change. Felix's cursor goes to **Ask the supplier**. | *"Keel offers the choices right there: use SAP's date, use the supplier's, or ask the supplier. Felix decides to ask."* |
| **3:06–3:28** | **Draft & approval gate** | The draft appears:<br>• **To:** `Seo-yeon Kim`, Hwaseong Electronics;<br>• **Subject:** `PO 4500318980/1 – delivery date and quantity confirmation`;<br>• **Body:** the order, 19,000 pcs, 25 Jan vs 1 Feb, a request for a firm date.<br>Felix presses **Edit** (`E`) and changes one word, then **Done**. Hold on **Approve & send · Edit · Reject** (`A · E · R`) with a blue ring and a beat of stillness. Then Felix presses **A**. | *"Keel writes the email to Seo-yeon Kim at Hwaseong: the order, the nineteen thousand pieces, both dates, and a clear request for a firm date. Felix can edit any word. Then the rule every person we interviewed insisted on: nothing leaves until a human presses Approve and send."* |

### Act 5 — TRACK: the mailbox and the reply (3:28–4:08)

| Time | Beat | Visual on Screen (real app) | Narration |
|---|---|---|---|
| **3:28–3:48** | **Chapter card → watching the mailbox** | Chapter card **`04 · TRACK`**. **Emails** page: the chase listed as **Sent**. Close-up on the line *"Gmail last checked … checks every minute"* with its green dot. Graphic insert: a calendar page flips `+24 h` and a **reminder** draft appears with its own **Approve & send** button. | *"Then Keel keeps watch. The sent email appears under Emails. The team mailbox is checked every minute—and you can see exactly when it last looked. If the supplier stays silent, Keel drafts a reminder, and that waits for approval too."* |
| **3:48–4:08** | **The reply** | Speed-ramped clock (real timestamps on screen). On **Replies**, the reply from **Seo-yeon Kim** drops in at the top. Open it: Keel's summary sits beside the original email, with the exact sentence **highlighted**: *"full quantity … 1 February; a partial delivery on 25 January is only under review"*. Quick cut: **Contacts → Seo-yeon Kim** shows the whole thread, newest first. | *"Minutes later, Seo-yeon replies. Keel matches the reply to the order and reads it: the full nineteen thousand on the first of February; a partial delivery on the twenty-fifth is only under review. The exact sentence is highlighted in the email, and the whole thread sits under Contacts."* |

### Act 6 — SOLVE: the decision and its proof (4:08–4:36)

| Time | Beat | Visual on Screen (real app) | Narration |
|---|---|---|---|
| **4:08–4:22** | **Chapter card → the proposed change** | Chapter card **`05 · SOLVE`**. Back in the pin's pop-up:<br>• **Proposed change:** **confirmed date ~~Mon 25 Jan~~ → Mon 1 Feb**;<br>• **Warning:** *"2027-02-01 is later than the requested date 2027-01-25"*.<br>Felix reads it, then presses **Accept update**. | *"Keel turns the reply into one proposed change—twenty-fifth of January to the first of February—and warns that it's later than requested. Felix checks it, and accepts."* |
| **4:22–4:36** | **Solved, with proof** | The pin turns to a ✓; the conflict reads *decided*. The pop-up now shows the case's own history, step by step: **sources disagree → email sent → reply → accepted → resolved**, each with who and when. Click the reply step: the email opens with the cited sentence highlighted. The glowing thread links the new date to that sentence. | *"The pin turns to a check mark. The conflict is closed, with the supplier's email as proof. And the case keeps its own history: who decided, when, and why."* |

### Act 7 — Payoff and end card (4:36–5:00)

| Time | Beat | Visual on Screen | Narration |
|---|---|---|---|
| **4:36–4:52** | **The payoff** | Split screen.<br>• **Left:** the frozen grey 14-tab chaos from 0:38, with `2 HRS`.<br>• **Right:** the clean pop-up with ✓, `3 APPROVALS · MINUTES`.<br>Then a fast sweep:<br>• the Parts header (**Last refresh**, **Refresh from portal**);<br>• **Shipments** (every shipment traced);<br>• a Langfuse trace list (`every AI call logged`) and a `US$10 cap` badge;<br>• the three approval buttons lined up: **Ask the supplier · Approve & send · Accept update**.<br>Optional: the moon button flips to Dark Mode. | *"Two hours of tab-hopping became a few minutes and three approvals. And Keel does this for every order and every shipment, refreshing from the portal every hour—every AI call logged and capped, every action ending at a person's approval."* |
| **4:52–5:00** | **End card** | Harbour Navy `#0c2542` canvas. The glowing thread draws the **Keel** Waterline K lockup and *"Keep every part above zero."*, with `TEAM 2KO · CSEE × OPENAI HACKATHON 2026`. | *"Every number traced to its source. Every move approved by you. Keel—keep every part above zero."* |

---

## Production Notes

**Story and structure**
- **One case, start to finish.** The two dates in the first frame (`25 JAN ≠ 1 FEB`) are the dates Felix settles at 4:08. Every scene points back to PO `4500318980/1`. Don't cut away to other cases; the 4:36 sweep is the only exception.
- **Hook in 3 seconds.** Open on the two dates, not a logo. Keep the Keel logo out until 0:53.
- **Chapter cards.** Hold each card (`01 · FIND` … `05 · SOLVE`) for about 1 second, same style every time. They tell judges exactly which feature they're seeing, and give the long video a rhythm.
- **The payoff mirrors the problem.** Every window from Felix's morning (SAP row, shipment export, PDF, stock sheet, email) reappears in Keel at the 0:53 snap and again in its chapter.

**Visual motifs**
- **The glowing thread = traceability.** It appears at:
  - the reveal (date → PDF);
  - PROVE (SAP row, PDF box);
  - TRACK (the email sentence);
  - SOLVE (new date → sentence);
  - the end card.
- **The waiting cursor = a person decides.** It hovers without clicking at 0:53. It clicks for real three times: **Ask the supplier**, **Approve & send** and **Accept update**. Hold a beat before each click.

**Recording the live flow**
- **Before each take**, run `scripts/demo_reset.sh` and restart the backend. Conflicts are open again and the supplier loop is empty (README, "The demo in five clicks").
- **Real emails.** *Approve & send* sends a real email from the team mailbox. On 12 Dec the reply came back in **3–4 minutes**. Speed-ramp the wait and keep the real timestamps on screen.
- **Use the live wording.** Take the reply text from the take you record. The narration paraphrases the 12 Dec reply; adjust a word if the new reply differs.
- **Reminder insert (3:28).** It is a graphic, because a real reminder needs 24 hours of silence. The feature is real: reminders are drafted after 24 h and sent only on approval.
- **Numbers depend on the data.** These come from the 12 Dec portal snapshot: 68,965 usable, 5,700/day, SHP-2026-04299 port ETA 23 Jan. Re-check them on recording day, because the portal now refreshes every hour.

**Facts on screen, and their sources**
- **297 order confirmations, 1,569 values, 99.9% right, 3 later-date lines found with 0 false alarms, all documents for about $0.19:** `experiments/extraction/RESULTS.md` and TASKS.md stream 1.
- **The answer key containing `4500318980/1`:** `contracts/core/fixtures/oc-later-than-sap.json`.
- **US$10 cap:** the spend ledger.
- **Every AI call logged:** Langfuse traces.

**Data and voice**
- **Data terms.** The Acme files are hackathon data marked *"do not commit or share outside the team"*. For a public cut, redraw Felix's "before" windows (SAP, export, PDF, spreadsheet) with the same values rather than screen-recording the raw files. The live app scenes are fine to record for the hackathon submission.
- **Voice-over.** About 650 spoken words, roughly 4:43 at 2.3 words a second. The chapter cards, the silent cold open and the three click beats fill the rest of the 5:00.
  - **Act 1:** calm and dry over fast picture.
  - **Acts 2–6:** steady and confident.
  - **The three clicks:** leave room in the music, with a soft "click" sound and half a second of silence each.
