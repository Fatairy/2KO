# Frontend redesign plan: Shortage Radar

## Why

The current UI works, but a planner has to read it like a database dump. The case page is one long column of tables. The answer to "which day goes short, by how much, and what do I do next" is spread over eight sections. The chase, reply and review steps sit in separate places. After every action the page jumps to the top. Thirty source entries form a wall at the bottom. Labels use engineering words: allocation, installment, projection revision, conflict version.

The redesign keeps every feature and every API call. It changes what people see first, how the workflow is guided, and the words used.

## Who and what for

- **Audience:** a production or procurement planner at the Hamburg pump plant (Acme). They check the coming week, chase suppliers and own the decision to change the forecast.
- **Primary job:** see which part runs short on which day, act on it (chase the supplier, review the reply, update the forecast), and trust each number by opening its source.
- **Showcase for the demo:** the carton case (short on Friday 18 December unless the 20,000 booked cartons arrive), the four-step workflow ending in Friday's closing stock of 400, and the ProRotor case where two sources disagree about a shipment status.

## Design direction

The subject is a plant floor and a harbour: shifts, a weekly line board, dock arrivals, port versus plant dock. The visual identity borrows from **industrial signage and the shift board**, not from SaaS dashboards. It should be calm and legible, with one bold element.

**The one bold element: the week board.** Five day columns, Monday to Friday, read like the whiteboard by a production line. Each column shows the day's closing stock as a filled level, with demand, arrivals and any shortfall written in words and numbers. A short day turns to the shortage colour, and its unmet quantity is written large in the column. Dock arrivals sit on the column where they count ("+20,000 docked before the 06:00 shift"). The same board is reused everywhere a forecast appears: on the case page, in the before-and-after review, and in history. Everything else stays quiet.

**Colour tokens** (define as CSS custom properties, with a dark-mode set under `prefers-color-scheme: dark`):
- `--paper` #F3F6F5: page background, a cool grey-green (not cream)
- `--ink` #1D2A31: text, deep slate
- `--steel` #5A6A72: secondary text and rules
- `--harbour` #1E5E8A: primary actions and links
- `--signal` #D99A00: at risk or conditional (amber signage)
- `--short` #B93A2E: a short day and unmet units
- `--covered` #2E7A4E: covered or clear
- dark mode: an ink-blue background around #14202A, never pure or tinted near-black

**Type:** two families, bundled with `@fontsource` (no CDN; the demo runs locally). Pin exact versions.
- **Barlow Condensed** (semi-bold and bold): headlines, day names and the big numbers on the week board. It is condensed and reads like plant signage.
- **Source Sans 3**: body, tables and forms. It has a plain zero and tabular figures. (Atkinson Hyperlegible was tried first and dropped in review, because its slashed zero made quantities and PO numbers read like code.)
- Use tabular numerals (`font-variant-numeric: tabular-nums`) for every quantity. Use sentence case everywhere. No all-caps labels, no tracked-out eyebrows, no monospace data labels, no middle-dot meta strings, no arrows appended to buttons.

**Layout and alignment:** left-aligned, one main column up to about 72rem. On wide screens the step panel and the week board can sit side by side. Use structure only where it carries meaning. The four workflow steps really are a sequence, so they are numbered. Nothing else is.

**Motion:** one moment only. When a forecast changes (an accepted review), the week board levels move to their new heights. Respect `prefers-reduced-motion`. No entrance animations and no hover effects on every card.

## Information architecture

### Home: "This week at Hamburg"

```
Shortage Radar        Hamburg plant · week 51, 14–18 Dec        [Demo mode: emails are simulated]
-------------------------------------------------------------------------------------------
Forecast from Fri 11 Dec, 23:59 · refreshed 01:47              [Reload plant data]

1 part needs attention this week
┌───────────────────────────────────────────────────────────────────────────────┐
│ Shipping cartons                                         At risk               │
│ Short 5,600 on Friday 18 Dec if the 20,000 booked for Sat 12 Dec are late.     │
│ [mini week board: M T W T F, Friday red in the late case]     [Open]           │
└───────────────────────────────────────────────────────────────────────────────┘
Two sources disagree about 1 shipment (Rotor assembly)                  [Open]

▸ 10 parts are covered all week            (collapsed; expands to a compact table:
                                             part, Friday closing stock, next dock arrival)
```

- Order: short, then at risk, then data missing, then covered (the API already sorts this way).
- Each attention row has one sentence that names the part (from the component description where known), the day, the quantity and the condition.
- The list of PO lines moves off the home page into the case page.
- If there is no data yet, the empty state is an invitation: "No plant data yet. Reload plant data to see this week's risks", with the button.

### Case page

```
← All parts
Shipping cartons (CMP-ECP-009) · Hamburg plant · week 51          At risk · Demo mode
Short 5,600 on Friday 18 Dec if the booked delivery is late.
Forecast version 1 · data from Fri 11 Dec 23:59

[ With booked deliveries | If unconfirmed deliveries are late ]     ← segmented toggle
┌ Mon 14 ─┬ Tue 15 ─┬ Wed 16 ─┬ Thu 17 ─┬ Fri 18 ─┐
│ +20,000 │         │         │         │         │   ← dock arrivals, with source link
│ ▓▓▓▓▓▓  │ ▓▓▓▓▓   │ ▓▓▓▓    │ ▓▓▓     │ ▓▓      │   ← closing level (stock after demand)
│ 43,680  │ 36,360  │ 29,040  │ 21,720  │ 14,400  │   ← closing stock, big
│ uses 7,320 per day · opening …                  │   ← small print, one line
└─────────┴─────────┴─────────┴─────────┴─────────┘
Book stock from 11 Dec (release not confirmed) · Sources

Next step  (numbered stepper, the current step expanded, done steps collapsed to one line)
 1 Ask the supplier           → draft the chase for PO 4500318981 line 1 (20,000 cartons, booked Sat 12 Dec)
 2 Approve and send           → the exact email, recipient, subject, with Approve and send / Reject
 3 Supplier reply             → demo reply picker in replay; paste form and Gmail check in live
 4 Update the forecast        → before/after week boards, reason, Accept / Reject; manual correction for pending replies

Two sources disagree (only when there is a conflict): side-by-side source cards, choose one, reason, Save

Details (collapsed by default, each its own disclosure):
 ▸ Deliveries on order      (allocation table in plain words, with excluded reasons)
 ▸ Dates from each source   (milestones)
 ▸ Sources                  (evidence; each number above links here and opens the matching entry)
 ▸ History                  (audit events: who, when, why, forecast version before → after)
```

- **The stepper follows the real state** of the case. No draft means step 1. A draft that is not yet sent means step 2. A sent or simulated send with no reply means step 3. A reply that is ready or needs review means step 4. An accepted reply means the steps are done, showing a summary such as "Forecast updated: Friday closes at 400", with "Chase again" available. Rejected drafts or replies return to the step before. Multiple sends or replies stay accessible inside their step, showing the newest first.
- **Before and after:** the review step shows two week boards, now and after this reply, with the changed days marked in words ("Fri: 14,400 → 400").
- **Sources:** every number with an evidence id can open a small source panel (locator and excerpt) without leaving the page. The full list stays under Details.
- **Status conflict:** "Two sources disagree about shipment SHP-2026-04234". It shows the logistics tracker ("in transit", observation time unknown) beside the ERP shipment export ("arrived at port", 11 Dec 15:00). The planner picks one, gives a reason and saves. After saving: "You chose the ERP export. This does not change the forecast." with who and when.

## Interaction rules

- **No jump to the top after an action.** Update the page in place, keep the scroll position, and move keyboard focus to the next step's primary control, or to the result heading. Announce the outcome in a polite live region. A banner near the step is fine; scrolling the page to it is not.
- One primary button per step. A disabled control says why next to it ("Preview first", "Add a reason").
- Errors say what happened and what to do, in the interface's voice ("The case changed while you were reviewing. Reload and preview again.").
- Keep the operator-token prompt, the replay and demo labels, and all approval gates exactly as they behave today.
- **Keyboard:** a scroll container gets `tabIndex=0` only when it actually overflows. From the top of the case page, the current step's primary action should be reachable within about 15 Tab presses. Focus is always visible, and a skip link goes to the main content.
- **Narrow screens (390px):** no page-level horizontal scroll. The week board stays five columns with condensed numbers, or scrolls inside its own container. Steps stack.
- **Reduced motion:** level transitions only, and none under `prefers-reduced-motion: reduce`.

## Words (plain-language glossary)

| Today | New |
|---|---|
| Case | Part (with the risk sentence) |
| Working projection | With booked deliveries |
| Delay scenario | If unconfirmed deliveries are late |
| Allocation | Delivery on order (PO line and shipment) |
| Installment | Delivery |
| Projection revision | Forecast version |
| Proposal | Supplier reply |
| Conflict / select_status | Sources disagree / Choose the right status |
| Evidence | Source |
| Replay | Demo mode: emails and replies are simulated |
| Draft chase | Ask the supplier |
| Approve & send | Approve and send (keep this exact gate) |

Keep identifiers visible where planners use them: PO numbers, shipment IDs, part IDs.

## Constraints

- Frontend only: `frontend/src`, `frontend/index.html`, `frontend/package.json` and `frontend/package-lock.json`. No backend, contract or test changes. If something needs a backend change, write it down instead.
- Same API calls and request bodies (`frontend/src/api.ts`). The response shapes come from `backend/service.py`.
- Keep `npm --prefix frontend ci`, `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` green. Pin exact versions for any new package; only `@fontsource` packages are expected.
- Replay labels stay visible on every simulated send and reply. Approval gates are unchanged.

## Acceptance checklist (used for review)

1. Home: the at-risk part comes first with a one-sentence story and a mini week board. Covered parts are collapsed. Data freshness and Reload plant data are visible, and the empty state invites a reload.
2. Case header: a plain-language headline with the day and quantity, the risk in words, and the forecast version and data time.
3. Week board: both scenarios via a toggle. The short day is obvious without colour (the word "short" and the unmet number). Dock arrivals are shown on the day they count. Numbers match the API (carton case: 14,400 Friday with booked deliveries; 5,600 short if late; 400 after the accepted split).
4. Stepper: it reflects the real state through all four steps in replay. Each action updates in place without a jump to the top, and focus moves to the next step.
5. Review step: before and after boards with the changed days in words. Accept and Reject need a reason. The manual correction form is available for a pending reply.
6. Conflict: side-by-side sources, choose with a reason, and the saved choice is shown after reload with who and when.
7. Live-only controls: the paste form and Check Gmail replies show in live mode. In replay they are replaced by the demo reply picker, with its label.
8. Sources: numbers open their source. The full list sits under Details, collapsed by default.
9. Keyboard: skip link, visible focus, and the active step's primary action within about 15 Tab presses from the top of the case page.
10. 390px width: no page-level horizontal scroll. Dark mode is readable. Reduced motion is respected.
11. `npm ci`, typecheck and build pass. No backend files changed. `pytest` is untouched.
