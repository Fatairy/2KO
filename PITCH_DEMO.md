# Pitch and demo video: Keel

Draft, 12 Dec 2026. We pick the tone and the final wording later.

This file has four parts:

1. The pitch script, as bullets.
2. The demo setup: where every scene starts, on real data.
3. The clicks, step by step.
4. A short brief for an agent that records the video.

The data comes from the live DB (`.local/fixture.sqlite`) after `scripts/demo_reset.sh`.

---

## 1. Pitch script

**Hook (10 s)**
- A pump line stops because one part is missing.
- Nobody saw it coming. The facts were spread across SAP, a tracker, PDFs and emails, and they disagreed.
- Keel puts them on one timeline, shows where they disagree, and proves every number.

**Pillar 1: See shortages early (timeline at a glance)**
- One screen: every part, every day, and the line covered or not.
- Centralized: SAP, supplier confirmations, the tracker and the mail all land in one row.
- Early: Pump Housing is fine today but runs thin on **Wed 23 Dec**, ten days out.
- Act there: Keel drafts the supplier mail. One click sends it, and the ✉ icon shows it went.

**Pillar 2: Handle conflicts**
- Sources disagree: SAP says 25 Jan and the supplier's confirmation says 1 Feb. Keel shows both.
- Not sure? Ask the supplier. Keel writes the mail and reads the reply. You accept it, and the conflict closes.
- Mistakes in documents: a delivery note says 8,000 but SAP booked 80,000 (×10). You choose the correct one.

**Pillar 3: Hundreds of documents, every claim traceable**
- Every number opens its source: the SAP row, the PDF page with a box, the scan, the sentence in the email.
- No claim without proof, and no hallucinated numbers.
- Wrong source? Correct it in place. Every decision is logged with who made it and why.

**Close (10 s)**
- From "we found out on the day" to "we fixed it ten days early, with proof".

---

## 2. Demo setup: what is on screen and where

**Before every take**
1. Run `scripts/demo_reset.sh` and reload the page. All conflicts are open again and no mail has been sent.
2. Start the Gmail server, the backend and the frontend (`DEMO.md` steps 5–7).
3. Set the browser to 1920×1080 and the page zoom to 110 %. Use light mode, and close every other tab.
4. Open `http://127.0.0.1:5173/#/parts` and click **Show all 11 parts**.

**The scenes**

| Pillar | What we show | Where it is (real data) |
|---|---|---|
| 1 Timeline | All 11 parts, ✓ every day until Tue 22 | Parts page, full timeline |
| 1 Shortage coming | **Pump Housing** (shared by ECP-12 and ECP-48): 51k in stock, 6.4k/day, `?` on **Wed 23 and Thu 24**. It depends on SHP-04243 (35k) | Pump Housing row, Wed 23 cell |
| 1 Same risk from the pump side | "ECP-48: certain to Tue 22 Dec; Wed 23 Dec needs SHP-04243" | Home → Pumps for sure |
| 2 Sources disagree | **PO 4500318980/1**, MCB-48 board: SAP 25 Jan 2027 vs supplier OC 1 Feb 2027 (+7 d). The line is still open, so asking is useful | Board MCB-48 row → issue pin, or Home → Sources that disagree |
| 2 Shipment disagrees | **SHP-2026-04249**: ERP ETA 26 Dec vs tracker 24 Dec (−2 d) | MCB-48 supply → `?` pin |
| 2 Mistake in a document | **WZ-261208-286**, HV Warning Label Set: SAP goods receipt 80,000 vs delivery note 8,000, with the printed 80,000 crossed out (×10) | HV Warning Label Set row → pin, or Home |
| 3 Traceability | Any number: In stock 69k → SAP row; OC date → PDF page with a box; the delivery note → the scan with a box; the reply → the sentence marked | Every chip and number |
| 3 Full history | The resolved ✓ → sources disagree → mail sent → reply → accepted → resolved | After the scene 2 loop |

**What the pitch says but the app does not do yet** (decide before recording)

- **No big red shortage in the real data.** Every part is covered to Tue 22, and the worst case is the amber `?` on Wed 23. Two ways to get one:
  - (a) Tell it as "Keel sees the risk ten days early", using the amber.
  - (b) Make a demo copy of the database where SHP-04243 slips by a week. Pump Housing then goes red on Wed 23. It is a small script on a copy, and the real database stays as it is.
- **No "increase quota" mail.** The supplier mail asks to confirm a date. A "please send more / earlier" mail is a new draft type.
- **No automatic send.** Our rule: every mail waits for a person's **Approve**. Say "drafted automatically, sent with one click". For the video, Approve & send counts as the "automatic" step.
- **Editing a mistake** today means choosing the correct source (Use SAP value / Use supplier value). There is no free-text edit.

---

## 3. Clicks, step by step

Target length: **2:30**. Each step has one action and one line of voice-over.

**Scene 0: Hook (0:00–0:10)**
1. Show the Parts page, not moving yet. *VO: the hook.*

**Scene 1: Timeline (0:10–0:45)**
2. Click **Show all 11 parts**. *"Every part, every day."*
3. Move the mouse along the ✓ row of Board MCB-48. *"Green is covered."*
4. Hover the **`?` on Wed 23** in the Pump Housing row and wait 2 s. *"Ten days out, Pump Housing runs thin."*
5. Click the **Pump Housing** row. The Supply line opens: In stock 51k, SHP-04243 35k. *"It all hangs on one shipment."*
6. (If built) Click the issue pin, then **Approve & send**. The ✉ sent icon appears. *"Keel drafted the mail. One click."*

**Scene 2: Conflicts (0:45–1:40)**
7. Click the issue pin on **Board MCB-48** and open **PO 4500318980/1**. *"SAP and the supplier disagree by a week."*
8. Click the SAP date, then the OC date. The source opens each time (SAP row, PDF with a box). *"Here is each claim."*
9. Click **Ask the supplier**. The draft appears. *"Not sure? Ask."*
10. Press **A** (Approve & send). ⚠ This sends a **real email**, so only on Karim's yes during the take.
11. Cut. When the reply has come in (the page checks every 20 s), show the update card and click **Accept**. *"The reply comes back as an update. You accept it."*
12. The pin turns to ✓ **Resolved**. Click it and the full history shows. *"Closed, with the whole trail."*
13. Open the **HV Warning Label Set** pin → **WZ-261208-286**. The scan shows 80,000 crossed out and 8,000 written in. *"A ×10 mistake on paper."*
14. Click **Use SAP value**. *"You choose. Keel remembers why."*

**Scene 3: Traceability (1:40–2:20)**
15. Click **In stock 69k**. The SAP stock row opens, highlighted. *"Every number has a source."*
16. Click a shipment chip, for example **SHP-04237 60k**. The tracker row opens. 
17. In the resolved history, click **Reply**. The email opens with the sentence marked. *"Even the email."*
18. Open **Details → History**. The decisions show with who made them and the reason. *"No claim without proof."*

**Close (2:20–2:30)**
19. Zoom out to the full timeline, now with one more ✓. *VO: the close line.* Show the logo.

**Fallback if the reply doesn't come in time:** stop the take after step 10. Restore the saved full run with `cp .local/fixture.demo-run-1.sqlite .local/fixture.sqlite`, reload, and record steps 11–12.

---

## 4. Brief for the recording agent

We found no skill for demo videos in our catalog. In the plugin directory, the relevant ones are **video-shotcraft** (Remotion product videos), **Video Cleanup** (audio clean-up, lower third, end card) and **VideoDB** (cut, subtitles). Each needs installing. The brief below works without any of them: Playwright records the clicks, and ffmpeg trims the result.

Give an agent this:

> **Goal:** record a 2:30 product demo of Keel, scene by scene, from `PITCH_DEMO.md` sections 2 and 3.
>
> **Rules**
> - Run `scripts/demo_reset.sh` before each take. Never delete `.local/*.sqlite` backups.
> - Never press Approve & send yourself. Stop before step 10 and ask Karim. It sends a real email.
> - Use only the local app at `http://127.0.0.1:5173`.
>
> **How**
> 1. Write a Playwright script (`scripts/record_demo.ts`). Use a 1920×1080 viewport, `deviceScaleFactor: 2` and `recordVideo` on. Record one scene per file.
> 2. Before each click, show the cursor and highlight the target. Inject a small CSS dot cursor and a ring on the clicked element.
> 3. Move the mouse slowly (`steps: 25`). Wait 1.5 s after each click and 2.5 s on a hover.
> 4. Find elements by visible text or `data-key`, never by coordinates.
> 5. After each scene, take a screenshot and check that the expected text is on screen (for example "Resolved"). If not, re-record that scene only.
> 6. Join the scenes with ffmpeg. Cut the waits longer than 3 s. Add a title card at the start and an end card.
> 7. Write the voice-over lines from section 3 into `.srt` captions, timed to each scene.
>
> **Deliver:** `demo/keel-demo.mp4`, the scene files, the `.srt`, and a list of the scenes that needed a retake.

**Tips that make demo videos work**
- Problem first, then one main flow. No feature tour.
- One idea per scene, one sentence of voice-over per click.
- Zoom in on the click (the pin, the box on the PDF). Viewers can't read a full 1080p page.
- Cut every wait: loading, the email round-trip.
- End on the outcome: covered, resolved, proven.
