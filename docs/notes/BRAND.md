# Keel — Brand Guide

**Tagline:** *Keep every part above zero.*  
**Positioning:** Proof-backed supply-chain operations platform that keeps manufacturing lines running — every number is a claim linked to its original source, and every action waits for a human approval gate.

---

## 1. Name & Naming Architecture

- **Name:** **Keel** — In maritime engineering, a keel stabilizes a vessel below the waterline so the hull stays upright and on course. In plant procurement and logistics, Keel holds inventory steady above the zero line before a late shipment stops the line.
- **Product Hierarchy:**
  - **Keel** — the startup and workspace platform.
  - **Shortage Radar** — the core deterministic forecasting and week-board module inside Keel (used when referring specifically to the shortage detection engine).
  - **Supplier Chaser** — the approval-gated supplier email drafting, sending, and reply extraction workflow inside Keel.

---

## 2. Brand Pillars

1. **Proof-first** — Never show a conclusion without the disagreeing claims and the exact highlighted spot in the original source.
2. **Human-gated** — Agents prepare drafts, reconciliations, and forecast previews; a person presses the button, with who, when, and why recorded.
3. **Calm precision** — Built for buyers and planners working two-hour morning sessions. Day and quantity come first; decoration stays out of the way.

---

## 3. Logo System ("The Waterline K")

Built on a `32×32` coordinate grid, the mark forms an architectural **K** symmetrically bisected at `y = 16` by a horizontal **zero-line / waterline bar** (`#3689ef` on light, `#5cb4ff` on Harbour Navy):
- **Above zero:** Closing stock and covered production days.
- **The waterline bar:** The `0` threshold — the line between covered supply and a plant stop.
- **Below zero:** Unmet demand caught early before Friday breaks.

### Assets

| Asset | File | Use |
|---|---|---|
| Primary Mark (Light ground) | [keel-mark-dark.svg](design/brand/assets/keel-mark-dark.svg) | Light panels, Harbour Mist `#e6f3ff`, print, slides |
| Primary Mark (Navy ground) | [keel-mark-light.svg](design/brand/assets/keel-mark-light.svg) | Floating Harbour Navy `#0c2542` bar, dark mode headers |
| Monochrome Mark | [keel-mark-mono.svg](design/brand/assets/keel-mark-mono.svg) | Single-ink stamps, `currentColor` inline badges |
| App Icon / Favicon | [keel-icon.svg](design/brand/assets/keel-icon.svg) | Browser favicon (`frontend/public/favicon.svg`), app launcher tile |
| Horizontal Lockup (Light ground) | [keel-lockup-dark.svg](design/brand/assets/keel-lockup-dark.svg) | Light headers, documentation, pitch slides |
| Horizontal Lockup (Navy ground) | [keel-lockup-light.svg](design/brand/assets/keel-lockup-light.svg) | Dark `#0c2542` navigation bars, video end cards |

### Clearspace & Minimum Size

- **Clearspace:** Maintain at least `0.25×` the mark width (`8px` on a `32px` grid) of unobstructed space on all four sides.
- **Minimum sizes:** Icon/favicon `16×16px`; standalone mark `22×22px`; horizontal lockup `96px` wide.
- **Do not:** Rotate the mark, stretch the proportions, remove the `1.75px` channel gaps around the waterline bar, or place the `#0c2542` dark mark directly on dark surfaces.

---

## 4. Colour Palette (Harbour Blue)

Keel inherits and standardizes the existing Harbour Blue system from [styles.css](frontend/src/styles.css) and [harbour.css](frontend/src/harbour.css).

### Core Brand & Surfaces

| Token | Hex | Role |
|---|---|---|
| Harbour Navy | `#0c2542` | Floating navigation bar, primary brand dark ground |
| Action Blue | `#2563eb` | Primary buttons and human-action gates ("a person acts here") |
| Waterline Blue (Light) | `#3689ef` | Waterline bar on light grounds, harbour mist accents |
| Waterline Blue (Dark) | `#5cb4ff` | Waterline bar on `#0c2542` navy and dark surfaces |
| Harbour Mist | `#e6f3ff` | Welcome panorama and sky accent surface |
| Canvas Ground | `#f6f7f9` | Application background (`--bg`) |
| Panel Surface | `#ffffff` | Primary work cards and tables (`--panel`) |
| Primary Ink | `#111827` | Headings, body copy, and primary quantities (`--ink`) |

### Semantic Status (Strict Meaning)

Colour always pairs with explicit words (`Short 5,600`, `Unconfirmed`, `Covered`).

| Meaning | Hex | Usage |
|---|---|---|
| Shortage Red | `#dc2626` | Unmet demand below zero and destructive actions only |
| Unconfirmed Amber | `#b45309` | Disputed claims, unconfirmed ETAs, evidence highlight borders |
| Covered Green | `#15803d` | Verified stock coverage and confirmed deliveries |

---

## 5. Typography & Numerals

- **UI Sans:** `Source Sans 3` / system sans stack (`-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif`) — clean, high-density legibility across tables and forms.
- **Display / Hero:** `Barlow Condensed` (available in `frontend/package.json`) or tight-tracked bold sans (`-0.03em` to `-0.04em`) for welcome banners and pitch titles.
- **Monospace:** `ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` for PO numbers (`4500318981`), material codes (`CMP-ECP-009`), and shipment IDs (`SHP-2026-04234`).
- **Tabular Figures:** Always enable `font-variant-numeric: tabular-nums` on quantities, dates, and stock projections so columns align vertically.

---

## 6. Voice & Copy

Lead with the **part, day, and quantity**, followed by the condition or source.

- **Do:** *"Short 5,600 cartons on Friday 18 Dec if PO 4500318981 slips."*
- **Don't:** *"AI Supply Chain Optimization Alert: Potential Risk Detected!"*
- **Do:** *"Approve & send to Karton Nowak (revises W51 forecast only after review)."*
- **Don't:** *"Autonomous agent dispatched supplier outreach."*

---

## 7. Motion Continuity (`/onetake` Promo Video)

The **Waterline K** is built for direct motion continuity in the hackathon promo video:
- The `#3689ef` / `#5cb4ff` horizontal bar in the mark is the exact **zero-line** of Keel's five-day stock chart (`StockGraph`).
- In motion, the zero-line bends downward into Friday's `-5,600` shortage, splits to reveal disagreeing source claims, snaps into an evidence highlight, and closes back into the Keel mark on `#0c2542` Harbour Navy.
