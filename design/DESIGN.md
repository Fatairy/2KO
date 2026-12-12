# Design: the evidence desk

The look, the rules and the parts of the frontend (stream 4). The clickable prototype is [`prototype/index.html`](prototype/index.html): open it and click through it before you build a screen.

**Current UX design for shortage matching:** the timeline in [`ux/index.html`](ux/index.html) (v8, agreed 12 Dec; see [`ux/README.md`](ux/README.md)). The visual style is still open.

## What the screen has to say in five seconds

> Here are the few things that need **you**. For each one you see **what the sources say**, **where they say it** (highlighted in the original), and **what we propose**. You press the button. Nothing is sent or changed without you.

Every design choice below serves that sentence. If a part of the screen doesn't, it goes.

## 1. Look: an inspection desk, not a SaaS dashboard

Acme's people work with order confirmations, delivery notes, stamps and spreadsheets. The product should feel like a well-kept **inspection desk**: paper, ink, a marker pen, and one bright safety colour for "a person must act". Calm, dense, exact. No gradients, no glass, no purple, no illustrations, no rounded "AI" bubbles.

| | Choice | Why |
|---|---|---|
| Background | warm paper `#F3F0E8`, panels `#FBFAF6` | Documents are the hero. A warm ground makes scans and PDF pages look at home instead of glaring |
| Ink | `#1B1D1F` text, `#5E5A52` secondary, rules `#D9D4C7` | High contrast without pure black |
| **Signal** | safety orange `#D9480F` | One colour means "needs a person". Used for the decision count, the active highlight and the primary button. Nowhere else |
| Disagree | red `#B42318` | Two sources say different things |
| Stale / overdue / unverified | amber `#A15C07` | Old data, a missing date, a quote not yet found in its source |
| Verified / decided | green `#2D6A4F` | A person decided, or the quote was located |
| Links / IDs | ink blue `#274472` | |
| Type | **IBM Plex Sans Condensed** for labels and headlines, **IBM Plex Sans** for text, **IBM Plex Mono** for IDs, numbers, quotes, file names | Plex has an industrial, engineering heritage; the condensed cut reads like a shipping label; mono keeps PO numbers and quantities aligned and exact |
| Shape | 2 px radius, 1 px rules, no shadows except the floating highlight tag | Paper, not plastic |
| Signature | **the marker highlight**: an orange box drawn on the real page, with a small tag naming the value and how it was found ("8 000 · OCR 1.00") | This is the product's promise made visible. It appears on every claim |

## 2. UX rules

1. **Decisions first, data second.** The left column lists only what needs a person, newest risk first. The count in the header is the only "metric". Everything decided moves to *Done today*.
2. **One card, everywhere.** A conflict, a chase email, a rule finding and a timeline problem all use the same approval card: *headline → what the sources say → proposed action → approve / edit / reject → history*. Learn it once (plan section 4: "every action is an approval card").
3. **Say it in plain words, then show the numbers.** Headline: "Hwaseong confirmed this order a week later than SAP." Below it: `2027-01-25` vs `2027-02-01`, `+7 days`.
4. **Sources side by side, never hidden.** Each claim is a column with its value, its source (file, page or row), how it was read (PDF text, OCR, SAP row, tracker, model) and how fresh it is ("11 Dec 15:00" or "no timestamp"). Clicking a column shows that source on the right with the spot highlighted. The first claim is shown by default, so the evidence is visible without a click.
5. **Show the difference.** Between two claims sits a stamped delta: `+7 d`, `×10`, `status`. That is the thing the person is deciding about.
6. **Propose, don't decide.** Each card states what we would do and what it touches ("updates Raj's timeline; SAP change goes to Nils for review"). The primary button says exactly that action, e.g. **Take the OC date**, not "OK".
7. **A reason is part of the decision.** Approve fills a suggested reason the person can change; it is saved with the decision (Nils's audit log, Clara's audit evidence).
8. **Nothing leaves the building silently.** Any mail is *Approve & copy*; the person sends it from Gmail and then clicks *Mark sent*. The header always says "Nothing is sent without you".
9. **Honest states.** A quote not yet found in its source shows amber "not located yet" and its approve button is disabled. A file not present in this checkout says so instead of showing a broken image. A delivered order is marked *history* and ranked below live risk.
10. **Keyboard for Felix's two hours.** `J`/`K` next/previous, `1`/`2` show source of claim 1/2, `A` approve, `E` edit, `R` reject, `?` help. After a decision the next item opens.
11. **Tailored last step, shared core.** The role switch (Felix · Raj · Clara · All) only filters the queue and swaps the centre view; the card, the evidence viewer and the history are the same component for everyone.

## 3. Layout

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ 2KO  Evidence desk   Snapshot W51 · 12 Dec 09:00   [Felix|Raj|Clara|All]  ● 6 to decide │
├──────────────┬───────────────────────────────────┬────────────────────────────┤
│ QUEUE        │ APPROVAL CARD  (or Raj's timeline │ EVIDENCE VIEWER            │
│ to decide    │ above the card)                   │ real page / scan / row     │
│ ▌SHP-04234   │ headline in words                 │ with the marker highlight  │
│ ▌4500318980  │ ┌ claim A ┐ +7 d ┌ claim B ┐       │                            │
│  …           │ proposed action · impact          │ file · page · method · hash│
│ Done today   │ [Take the OC date] [Edit] [Reject]│ excerpt                    │
│              │ history                           │                            │
└──────────────┴───────────────────────────────────┴────────────────────────────┘
  320 px          flexible (min 520)                  42 % (min 420)
```

Below 1200 px the evidence viewer becomes a drawer that opens from the claim.

## 4. Components (build these in `frontend/`)

| Component | Contents | Contract fields (`contracts/core/types.ts`) |
|---|---|---|
| `QueueItem` | kind label, subject id, one-line delta, severity bar (red disagree, amber stale, orange action) | `Conflict.kind`, `subject`, `status` |
| `ApprovalCard` | eyebrow (kind · subject · for whom), headline, `ClaimColumns`, proposed action, impact, reason, buttons, `History` | `Conflict`, `Decision` |
| `ClaimColumn` | label (SAP promised / Supplier OC confirmed / Tracker / Scan), value big in mono, `SourceChip`, freshness, verification badge | `Claim.value`, `milestone`, `verification`, `extractedBy`, `Evidence.observedAt` |
| `SourceChip` | file name, `p.1` or `row 557`, method (`PDF text`, `OCR 1.00`, `SAP row`, `model`) | `Evidence.file`, `locator` |
| `EvidenceViewer` | `page_box` → page image + marker overlay from normalized bbox; `table_row` → header + highlighted row; `message_span` → message with highlighted span. Fit / zoom-to-highlight. File, hash, excerpt below | `Evidence.locator` (all three kinds) |
| `Delta` | stamped badge between claims: `+7 d`, `×10`, `≠` | computed |
| `Timeline` (Raj) | rail booked → departed → port → picked up → dock → received; each step has a date and source dots; red step = sources disagree, amber = overdue or missing | `Claim.milestone` |
| `RuleFinding` (Clara) | rule (quote from the document that sets it) vs fact (claim in the data) → finding | two claims + one conflict of kind `rule` |
| `ChaseDraft` | to, subject with chase reference, body; Approve & copy, Mark sent | plan section 4 `Draft` |
| `History` | one line per event: who, when, what, reason | `Decision[]` |

## 5. Views

| View | Queue shows | Centre | Primary actions |
|---|---|---|---|
| **Felix · Conflicts** | date and status conflicts on his POs, the 80,000 vs 8,000 receipt; delivered lines as *history* | `ApprovalCard` | Take the OC date · Keep SAP · Ask supplier |
| **Raj · Shipments** | shipments whose timeline is red or amber | `Timeline` of the selected shipment, then its card | Book pick-up · Update tracker · Approve chase |
| **Clara · Rule check** | open findings from 3 rules read out of the PDFs | `RuleFinding` card | Request block · Ask Engineering · Escalate · Close with note |
| **All** | everything, sorted by risk | as per item | |

Later (not this weekend): Maren's Monday page reuses the queue as "exceptions with options and a recommendation"; Nils's order history reuses `History`.

## 6. Words

- Use their words: *order confirmation*, *promised*, *confirmed*, *dock*, *pick-up*, *block*, *concession*. Not "entity", "record", "anomaly".
- Dates: `25 Jan 2027` in text, ISO `2027-01-25` in mono next to sources.
- Say who decided and why in history: "Felix · 11 Dec 22:58 · Took the OC date: OC is the current promise".
- Never "AI found". Say how: "read from the PDF text", "OCR, confidence 1.00", "model reading, quote located".

## 7. Data in the prototype

The prototype uses the real cases from `contracts/core/fixtures/` and the plan (SHP-2026-04234, PO 4500318980, the 3 later-date OC lines, the 8,000 label scan, the carton case SHP-2026-04287, Clara's three rules). Page images are rendered into `prototype/local-pages/` by [`prototype/render_pages.py`](prototype/render_pages.py), which is git-ignored because Acme data stays local. Without them the viewer shows "file not in this checkout".

Run it:

```bash
python -I design/prototype/render_pages.py Karim/data/raw/acme-data design/prototype/local-pages
python3 -m http.server 8765 --directory design/prototype
```

Then open http://localhost:8765.
