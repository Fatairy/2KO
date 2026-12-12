# Keel promo v4: timeline

Draft, 12 Dec 2026. This cut mixes four sources:

- the old promo (`~/Downloads/promo/keel-promo-draft.mp4`, called **old** below), for the animations;
- our new screen clips (`demo/out/`);
- the hook, which is coming;
- a new voice-over made with the OpenAI TTS API.

All lines are re-voiced with the same voice, so the voice sounds the same from start to end.

Text status: ✅ we have it (old promo, `~/Downloads/promo/vo/lines.txt`) · ✏️ draft below, needs your OK · ⬜ missing.

| # | Time | Picture | From | Length | Voice-over | Text |
|---|---|---|---|---|---|---|
| 0 | 0:00 | Hook: fake addiction-ad "confession", 4 cartoon corners, PRN drops and opens into PROCUREMENT | `design/hook/out/hook-verse-stickers.mp4` (pitch session, branch demo/video) | 17.5 s | It's embarrassing. It's exhausting. It's lonely. It's making you antisocial. … Procurement. You're not alone. There's help. | ✅ voiced (verse) |
| 1 | 0:17.5 | "Detective work": shift island, cards fan into the hero card | old 0:00–0:06 | 6 s | Every morning starts the same way: detective work. *(drop "in manufacturing procurement": the hook just said it)* | ✏️ |
| 2 | 0:16 | Stats: **02 HRS** tile, SAP / inbox / PDF cards | old 0:06–0:14 | 8 s | Buyers spend two hours cross-checking SAP, their inbox, and PDF order confirmations. | ✅ |
| 3 | 0:24 | Stats: **90 MIN**, carrier cards, tracker v38 | old 0:14–0:21 | 7 s | Logistics planners spend ninety minutes copying carrier ETAs into spreadsheet version thirty-eight. | ✅ |
| 4 | 0:31 | Six Excel wall → quote card | old 0:21–0:32 | 11 s | Monday's shortage meeting is ninety minutes of six Excel files. As one Head of Procurement told us: I pay negotiators to be secretaries. | ✅ |
| 5 | 0:42 | Friday crisis card, −5,600 (optional: cut if the hook says the same) | old 0:32–0:44 | 12 s | Because nobody owns the hand-over … shortages show up on Friday morning, when it's already too late. | ✅ |
| 6 | 0:54 | **Keel** hero card, iris into the app | old 0:44–0:51 | 7 s | Meet Keel: the proof-backed operations workspace that keeps every part above zero. | ✅ |
| **Pillar 1** | | | | | | |
| 7 | 1:01 | Pumps: every part green, Pump Housing amber on Wed 23 | `p1b.mp4` 0–9 s | 9 s | Everything in one place: SAP, trackers, confirmations and mail, on one line per part. All green, except one: pump housings, Wednesday the twenty-third. | ✏️ |
| 8 | 1:10 | Parts timeline: hover the `?`, open Pump Housing, the problem card with the source row | `pillar1.mp4` 1–19 s | 15 s | Nothing hidden. Ten days out, Keel shows why: the week hangs on one shipment, at port with no dock date. And it shows where that comes from: the exact SAP row. | ✏️ |
| 9 | 1:25 | Ask Dongguan → the drafted mail, cursor on Approve & send (spinner cut) | `p1b.mp4` last ~8 s | 8 s | One click, and Keel drafts the mail to the supplier. Nothing leaves until you press Approve and send. | ✏️ |
| **Pillar 2** | | | | | | |
| 10 | 1:33 | Mail icon on the timeline → conflict: SAP vs supplier OC, each source, the PDF box, "Sent · waiting for a reply" | `p2.mp4` 0–22 s | 20 s | Sources disagree? Keel doesn't pick one in secret. It shows both claims side by side, each with its source: the SAP row, the box in the supplier's PDF. Not sure? Ask the supplier, and the mail icon tracks the reply. | ✏️ |
| 11 | 1:53 | Delivery note: SAP 80,000 vs the scan with 80,000 crossed out, 8,000 written in | `p2.mp4` 25–41 s | 14 s | Even mistakes on paper: SAP booked eighty thousand, the delivery note says eight. You decide, and Keel records who, when and why. | ✏️ |
| **Pillar 3** | | | | | | |
| 12 | 2:07 | Stock, shipment, PDF, stock rows: every click opens its source | `p3.mp4` | 22 s | Hundreds of documents, and every number is traceable: click it, and you see the row, the line or the box it came from. No claim without proof. Nothing hidden. | ✏️ (first half like old line 9) |
| **Close** | | | | | | |
| 13 | 2:29 | *(optional)* Approve → reply → before/after forecast → decision. Shows the loop closing; ours stops before send. Old demo data (cartons) | old 1:53–2:16 | 23 s | Nothing leaves until the buyer clicks Approve and send … saves who decided, when, and why. | ✅ |
| 14 | — | *(optional)* Shipments, Contacts, History, dark mode | old 2:17–2:35 | 18 s | Across Shipments … low-glare Dark Mode. | ✅ |
| 15 | 2:29 / 3:10 | End card: Keel lockup, team line | old 2:36–2:45 | 9 s | Every number backed by proof. Every move approved by you. Keel: keep every part above zero. | ✅ |

**The message** (Karim, 12 Dec): everything is traceable, conflicts are handled in the open, nothing is hidden, everything is in one place. Every new line carries one of these four.

**Length:** about **2:48** without the optional rows (the hook is 17.5 s, not 10), 3:30 with both.

## Open

- The hook (row 0) is done. To add: sound effects (a whoosh on the PRN fall, a pop per card, a thud on each landing).
- The new lines (rows 7–12): OK them or change them. They are written to fit the clip lengths, at about 2.6 words per second.
- Row 5: keep it or cut it, depending on the hook.
- Row 13: keep it or cut it. It shows the reply coming back, but with the old carton data.
- The voice: the hook uses **verse** (gpt-4o-mini-tts) and the old promo uses **ash**. Either re-voice everything with verse, or keep the hook as a separate ad-parody voice and use one voice for the rest.
- The cut:
  - trim the clips to the lengths above;
  - add a slow zoom on the screen clips so they match the old footage, which is cropped closer.

## Changes, 12 Dec (evening)

- After the hook, the verse voice says "I'll leave you with my colleague." The rest is narrated in **ash**, the old promo's voice. The hook is cut at 16.9 s, so PROCUREMENT is still on screen for the hand-over.
- Pillar 3 is cut after its first two sources (stock row, shipment row). The PO/OC case was already in pillar 2, and the end felt like too much traceability.
- Added back the old promo's "What to do next" loop (old 1:37–2:17, lines 10–12): the drafted chase, Approve & send, the reply read automatically, before/after forecast, the final approval.
- No background music; soft effects after the hook. Length 3:34.
- Added back the old features montage (old 2:17–2:36: Shipments, Contacts with live Gmail threads, History, dark mode) before the end card. The ash narrator runs at 1.12× so the tail moves faster. Length 3:35.
- Lines the old promo already had now use its own recordings (`~/Downloads/promo/vo/t2–t6, t10–t14.wav`) at their original pace; no speed-up. New lines (the hand-over, line 1, the pillar lines) are new TTS. Every line is evened out to the same loudness. Length 3:40.
- New ash lines get the old script's pause trimming (`trim_silence`), so their pace matches the old recordings: about 10–15% shorter each. Length 3:32.
