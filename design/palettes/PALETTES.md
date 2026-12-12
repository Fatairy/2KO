# Palettes: colour and visual language for changes, conflicts and decisions

Open [`index.html`](index.html) to compare the options side by side on the same real components: the PO `4500318980/1` conflict card (SAP `2027-01-25` vs OC `2027-02-01`, `+7 d`), before→after rows, the queue, approve / edit / reject, and the highlight on the real OC page. The page has a colour-blind simulator (protan, deutan, tritan, grey), light/dark, and computes the WCAG contrast of every text/state pair from the tokens below.

To see the page image, render the pages first (they are Acme data and stay git-ignored), then serve `design/`:

```bash
python -I design/prototype/render_pages.py Karim/data/raw/acme-data design/prototype/local-pages
```

```bash
python3 -m http.server 8766 --directory design
```

Open http://localhost:8766/palettes/. Without the image a placeholder page is drawn.

This file owns **colour, type and state styling** only. Layout and flows belong to the UX session (`design-ux`); the component names follow [`../DESIGN.md`](../DESIGN.md).

## 1. What we learned from professional tools

| Tool | What it does for state | What we take |
|---|---|---|
| **IBM Carbon** | Cool greys, one blue; status = red error, orange serious, yellow warning, green success, blue info. Status is always icon + colour + text ([status indicator pattern](https://carbondesignsystem.com/patterns/status-indicator-pattern)). | Never colour alone: every state gets its own shape and word. |
| **SAP Fiori Horizon** | Brand blue `#0064D9`; semantic negative `#AA0808`, critical `#E76500`, positive `#256F3A`, light semantic tints behind them ([Morning Horizon colours](https://www.sap.com/design-system/fiori-design-web/v1-142/foundations/visual/colors/morning-horizon)). Information blue is reserved for links. | Acme's buyers know these meanings from SAP. Option D reuses them. Text on tints, not saturated fills. |
| **Palantir Blueprint** | Grey frame; intents blue primary, green success, orange warning, red danger; intents do not change between light and dark ([Blueprint colours](https://app.unpkg.com/@blueprintjs/core@6.22.0/files/src/docs/colors.mdx)). | Dense dark ops look (option B). Keep semantic tokens stable across modes; only neutrals flip. |
| **GitHub / Primer** | Diff = red removed, green added. The protan/deutan themes swap red/green for orange/blue ([changelog](https://github.blog/changelog/2022-04-19-protanopia-deuteranopia-colorblind-themes-beta/), [Primer's colour system](https://github.blog/engineering/user-experience/unlocking-inclusive-design-how-primers-color-system-is-making-github-com-more-inclusive/)). Users still report states that look the same. | Our diff is **not** red/green: old value struck through and grey, new value tinted and underlined. Red stays free for disagreement, green for decided. |
| **Linear, Stripe** | Neutral grey UI, one saturated brand colour, colour mostly in small pills and the primary button. | One accent that means “yours to act on”. Quiet everywhere else. |
| **Bloomberg terminal** | Black ground, amber as the attention colour. | Amber accent in option B. |

**Accessibility rules we apply** (WCAG 2.2): text 4.5:1 (AA), large text and UI parts (borders of inputs and buttons, the highlight outline) 3:1. All 120 pairs on the page (15 per palette and mode) pass. Hairline `--border` is decorative and exempt; anything a person must see as a control uses `--border-strong`.

## 2. The state grammar (same in every palette)

| State | Meaning | Colour token | Shape (works without colour) |
|---|---|---|---|
| **≠ Disagree** | Two sources say different things | `--conflict`, `--conflict-bg` | `≠` icon, solid border; the delta stamp between claims is **filled** |
| **Δ Changed** | A value moved: before → after | `--changed`, `--changed-bg`, `--before`, `--after` | old value ~~struck through~~ in grey, arrow, new value tinted with an underline bar, delta chip (`+7 d`, `×0.1`) |
| **◷ Stale / unverified** | Old, no timestamp, or quote not located | `--stale`, `--stale-bg`, `--stale-border`, `--stale-hatch` | the only **dashed** state: dashed border, dashed queue rail, hatching; desaturated |
| **● To decide** | A person must press the button | `--decide` (= accent in A, B, D) | filled dot; same colour as the primary button |
| **✓ Decided** | A person decided, or the quote is located | `--decided`, `--decided-bg` | check; the queue row turns quiet (secondary text) |
| **▭ Highlight** | The spot on the original page | `--hl-fill`, `--hl-stroke`, `--hl-tag-*` | box drawn on the page with `mix-blend-mode: multiply` so the print stays readable, plus a tag `2027-02-01 · PDF text` |

Rules:
1. Colour is for state. Neutrals carry everything else (titles, IDs, chrome).
2. The **only saturated fill** in a card is the primary button and the disagreement delta. Pills are text on a light tint.
3. Decided gets calmer, not greener. A finished queue is mostly grey.
4. The page highlight uses a marker fill (yellow in A and C, amber in B, blue in D) so it is not confused with blue or red stamps on scans.
5. Semantic tokens are named for meaning (`--conflict`), never for hue (`--red`), so a palette swap is one attribute.

## 3. The options

### A · Slate & Cobalt (recommended)
Cool slate greys, white surfaces, one cobalt accent `#2952CC`; crimson for disagreement, amber for changed, teal for decided, yellow marker on the page. Geist + Geist Mono.
- **Why:** looks like the professional tools people trust (Linear, Stripe, Carbon), so it reads as a real product, not a hackathon theme. Neutral grey lets the scans and PDFs carry the warmth. Cobalt means one thing: yours to decide, press here.
- **Watch:** for deuteranopes crimson and teal both turn brownish-grey; the shapes (`≠` filled stamp vs `✓` quiet pill) carry it. Checked in the simulator.

### B · Graphite Ops
Dark console, amber `#F2A93B` accent, pink-magenta disagreement, sky-blue changed, teal decided. Inter + JetBrains Mono.
- **Why:** strongest “control room” feel; low glare for Felix's two-hour sessions; amber vs blue vs pink is the most robust set for colour-blind users of the four.
- **Watch:** dark UIs look heavy on a projector in daylight, and white scans glare inside a dark page. Has a light variant.

### C · Mono + Signal
Black, white and grey; colour only where something is wrong (vermilion), changed (highlighter yellow), or waiting on you (electric blue). Decided has no colour at all. Black primary buttons. Source Sans 3 + Source Code Pro.
- **Why:** the strongest “what changed?” signal: on a grey page the yellow marker and vermilion jump out. Changed and the page highlight share one yellow: “look here”.
- **Watch:** can feel austere and unbranded; the yellow needs dark text (it does).

### D · Horizon-familiar
Close to SAP Fiori Horizon: blue `#0064D9`, negative `#AA0808`, critical (darkened to `#A34B00` for text contrast), positive `#256F3A`. Noto Sans + Noto Sans Mono as a free stand-in for SAP's “72”.
- **Why:** no learning for people who live in SAP; reads as a trustworthy SAP extension for Nils and IT.
- **Watch:** classic red / orange / green leans on hue; looks like “another SAP screen”, not something new, which weakens the demo.

## 4. Recommendation

**A · Slate & Cobalt**, with its dark mode for long sessions. It is the most professional of the four without looking like SAP, keeps the documents as the hero, and gives “to decide” one unmistakable colour (the same as the button). If the jury or Karim wants more punch on *changes*, borrow C's highlighter treatment for `--changed-bg` (`#FFE55C` with `--changed: #5E4A00`); both pass AA and the rest of A stays as is.

## 5. Tokens

Use one attribute on the app root: `<html data-palette="A">`, and `data-mode="dark"` for dark (B is dark by default; `data-mode="light"` gives its light variant). Every component uses only these names.

Mapping to the components in [`../DESIGN.md`](../DESIGN.md):

| Component part | Tokens |
|---|---|
| App ground / panels / inset areas | `--bg` / `--surface` / `--sunken` |
| Rules, card borders / control borders | `--border` / `--border-strong` |
| Headline, values / secondary / file names, meta | `--text` / `--text-2` / `--text-3` |
| Primary button (`Take the OC date`) | `--accent`, `--accent-hover`, `--on-accent`; focus ring `--focus` |
| Selected queue row | `--accent-bg` |
| `Delta` stamp between claims | `--conflict` fill, `--on-conflict` text |
| Status pills | `--{conflict,changed,stale,decide,decided}` text, `-bg` fill, `-border` border (stale: dashed) |
| Before → after | `--before` on `--sunken` (struck through) → `--after` on `--changed-bg` with a 2 px `--changed` underline |
| Queue severity rail | the state colour; stale uses a dashed `--stale-border` rail |
| `EvidenceViewer` highlight | `--hl-fill` (blend `--hl-blend`), 2 px `--hl-stroke`, tag `--hl-tag-bg` / `--hl-tag-text` |
| IDs, dates, quantities, quotes | `--font-mono` with `font-feature-settings: "tnum" 1, "zero" 1` |

Fonts (all OFL, on Google Fonts): load only the pair you pick.

#### A · Slate & Cobalt · light

```css
[data-palette="A"] {
  --font-sans: "Geist", "Inter", system-ui, sans-serif;
  --font-mono: "Geist Mono", "JetBrains Mono", ui-monospace, monospace;
  --bg: #F6F7F9;
  --surface: #FFFFFF;
  --sunken: #EEF0F3;
  --border: #E1E4E9;
  --border-strong: #8A94A4;
  --text: #101828;
  --text-2: #475467;
  --text-3: #626D7F;
  --accent: #2952CC;
  --accent-hover: #1F41A8;
  --on-accent: #FFFFFF;
  --accent-bg: #EEF2FD;
  --focus: #2952CC;
  --conflict: #B42345;
  --on-conflict: #FFFFFF;
  --conflict-bg: #FDEDF0;
  --conflict-border: #EFB3C1;
  --changed: #995200;
  --changed-bg: #FFF3D6;
  --changed-border: #EBC27A;
  --before: #626D7F;
  --after: #101828;
  --stale: #56637A;
  --stale-bg: #F2F4F7;
  --stale-border: #8D97A8;
  --stale-hatch: #D5DAE1;
  --decide: #2952CC;
  --decide-bg: #EEF2FD;
  --decide-border: #A9BBEF;
  --decided: #0D6E62;
  --decided-bg: #E5F4F0;
  --decided-border: #9ACFC4;
  --hl-fill: rgba(255,208,0,.40);
  --hl-stroke: #2952CC;
  --hl-tag-bg: #2952CC;
  --hl-tag-text: #FFFFFF;
  --hl-blend: multiply;
  --radius: 8px;
  --shadow: 0 1px 2px rgba(16,24,40,.06);
}
```

#### A · Slate & Cobalt · dark

```css
[data-palette="A"][data-mode="dark"] {
  --font-sans: "Geist", "Inter", system-ui, sans-serif;
  --font-mono: "Geist Mono", "JetBrains Mono", ui-monospace, monospace;
  --bg: #0E1117;
  --surface: #161B23;
  --sunken: #11151C;
  --border: #262D38;
  --border-strong: #647089;
  --text: #E9EDF3;
  --text-2: #AAB3C2;
  --text-3: #8A94A5;
  --accent: #6F93FF;
  --accent-hover: #8CA9FF;
  --on-accent: #0B1020;
  --accent-bg: #1A2340;
  --focus: #8CA9FF;
  --conflict: #FF7A93;
  --on-conflict: #1C0A10;
  --conflict-bg: #2C1820;
  --conflict-border: #6E2D3E;
  --changed: #F2B24C;
  --changed-bg: #2B2214;
  --changed-border: #6B5124;
  --before: #8A94A5;
  --after: #F4F6FA;
  --stale: #98A2B3;
  --stale-bg: #1A1F27;
  --stale-border: #5A6475;
  --stale-hatch: #2A313C;
  --decide: #8CA9FF;
  --decide-bg: #1A2340;
  --decide-border: #3B4E8C;
  --decided: #4FC7AE;
  --decided-bg: #11261F;
  --decided-border: #245E50;
  --hl-fill: rgba(255,208,0,.40);
  --hl-stroke: #2952CC;
  --hl-tag-bg: #6F93FF;
  --hl-tag-text: #0B1020;
  --hl-blend: multiply;
  --radius: 8px;
  --shadow: none;
}
```

#### B · Graphite Ops · dark

```css
[data-palette="B"] {
  --font-sans: "Inter", system-ui, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, monospace;
  --bg: #0B0F14;
  --surface: #141920;
  --sunken: #0F1419;
  --border: #252D38;
  --border-strong: #5F6A7B;
  --text: #E8EDF4;
  --text-2: #A8B2C1;
  --text-3: #868FA0;
  --accent: #F2A93B;
  --accent-hover: #FFBC57;
  --on-accent: #1A1204;
  --accent-bg: #2A2316;
  --focus: #FFBC57;
  --conflict: #FF6F9A;
  --on-conflict: #1C0710;
  --conflict-bg: #2E1720;
  --conflict-border: #6B2A40;
  --changed: #63B3FF;
  --changed-bg: #12243A;
  --changed-border: #2B5480;
  --before: #868FA0;
  --after: #F2F5FA;
  --stale: #939DAD;
  --stale-bg: #1A2029;
  --stale-border: #56606F;
  --stale-hatch: #2A323D;
  --decide: #F2A93B;
  --decide-bg: #2A2316;
  --decide-border: #6E5226;
  --decided: #4CC9A0;
  --decided-bg: #10281F;
  --decided-border: #245C48;
  --hl-fill: rgba(242,169,59,.38);
  --hl-stroke: #B06D00;
  --hl-tag-bg: #F2A93B;
  --hl-tag-text: #1A1204;
  --hl-blend: multiply;
  --radius: 6px;
  --shadow: none;
}
```

#### B · Graphite Ops · light

```css
[data-palette="B"][data-mode="light"] {
  --font-sans: "Inter", system-ui, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, monospace;
  --bg: #F4F5F7;
  --surface: #FFFFFF;
  --sunken: #ECEEF1;
  --border: #DDE1E6;
  --border-strong: #878F9B;
  --text: #11161D;
  --text-2: #4A5462;
  --text-3: #646E7C;
  --accent: #9A5C00;
  --accent-hover: #7E4A00;
  --on-accent: #FFFFFF;
  --accent-bg: #FFF4E0;
  --focus: #9A5C00;
  --conflict: #B8235A;
  --on-conflict: #FFFFFF;
  --conflict-bg: #FCECF2;
  --conflict-border: #EDB2C8;
  --changed: #1F63B8;
  --changed-bg: #EAF2FC;
  --changed-border: #A7C6EC;
  --before: #5A6472;
  --after: #11161D;
  --stale: #59636F;
  --stale-bg: #F1F3F5;
  --stale-border: #949CA8;
  --stale-hatch: #D6DAE0;
  --decide: #9A5C00;
  --decide-bg: #FFF4E0;
  --decide-border: #E8C58A;
  --decided: #11745A;
  --decided-bg: #E5F4EE;
  --decided-border: #9CD1BD;
  --hl-fill: rgba(242,169,59,.38);
  --hl-stroke: #9A5C00;
  --hl-tag-bg: #9A5C00;
  --hl-tag-text: #FFFFFF;
  --hl-blend: multiply;
  --radius: 6px;
  --shadow: 0 1px 2px rgba(0,0,0,.05);
}
```

#### C · Mono + Signal · light

```css
[data-palette="C"] {
  --font-sans: "Source Sans 3", system-ui, sans-serif;
  --font-mono: "Source Code Pro", ui-monospace, monospace;
  --bg: #FFFFFF;
  --surface: #FFFFFF;
  --sunken: #F4F4F4;
  --border: #E4E4E4;
  --border-strong: #8C8C8C;
  --text: #0A0A0A;
  --text-2: #4A4A4A;
  --text-3: #6B6B6B;
  --accent: #0A0A0A;
  --accent-hover: #333333;
  --on-accent: #FFFFFF;
  --accent-bg: #F2F2F2;
  --focus: #1848E8;
  --conflict: #C1360B;
  --on-conflict: #FFFFFF;
  --conflict-bg: #FDEEE8;
  --conflict-border: #EFB49E;
  --changed: #5E4A00;
  --changed-bg: #FFE55C;
  --changed-border: #D9B800;
  --before: #6B6B6B;
  --after: #0A0A0A;
  --stale: #5A5A5A;
  --stale-bg: #F4F4F4;
  --stale-border: #9A9A9A;
  --stale-hatch: #DADADA;
  --decide: #1848E8;
  --decide-bg: #EDF1FE;
  --decide-border: #A9BAF6;
  --decided: #4A4A4A;
  --decided-bg: #F4F4F4;
  --decided-border: #CFCFCF;
  --hl-fill: rgba(255,229,92,.70);
  --hl-stroke: #0A0A0A;
  --hl-tag-bg: #0A0A0A;
  --hl-tag-text: #FFE55C;
  --hl-blend: multiply;
  --radius: 4px;
  --shadow: none;
}
```

#### C · Mono + Signal · dark

```css
[data-palette="C"][data-mode="dark"] {
  --font-sans: "Source Sans 3", system-ui, sans-serif;
  --font-mono: "Source Code Pro", ui-monospace, monospace;
  --bg: #0A0A0A;
  --surface: #141414;
  --sunken: #1C1C1C;
  --border: #2A2A2A;
  --border-strong: #666666;
  --text: #F2F2F2;
  --text-2: #B5B5B5;
  --text-3: #909090;
  --accent: #F2F2F2;
  --accent-hover: #FFFFFF;
  --on-accent: #0A0A0A;
  --accent-bg: #222222;
  --focus: #7C9BFF;
  --conflict: #FF7A4D;
  --on-conflict: #140600;
  --conflict-bg: #2A1710;
  --conflict-border: #6A3220;
  --changed: #FFE55C;
  --changed-bg: #2A2508;
  --changed-border: #6B5D10;
  --before: #909090;
  --after: #FFFFFF;
  --stale: #A0A0A0;
  --stale-bg: #1A1A1A;
  --stale-border: #5A5A5A;
  --stale-hatch: #2C2C2C;
  --decide: #7C9BFF;
  --decide-bg: #151C33;
  --decide-border: #34478A;
  --decided: #B5B5B5;
  --decided-bg: #1C1C1C;
  --decided-border: #3A3A3A;
  --hl-fill: rgba(255,229,92,.70);
  --hl-stroke: #0A0A0A;
  --hl-tag-bg: #FFE55C;
  --hl-tag-text: #0A0A0A;
  --hl-blend: multiply;
  --radius: 4px;
  --shadow: none;
}
```

#### D · Horizon-familiar · light

```css
[data-palette="D"] {
  --font-sans: "Noto Sans", system-ui, sans-serif;
  --font-mono: "Noto Sans Mono", ui-monospace, monospace;
  --bg: #F5F6F7;
  --surface: #FFFFFF;
  --sunken: #EFF1F2;
  --border: #D9DDE1;
  --border-strong: #8296A8;
  --text: #1D2D3E;
  --text-2: #475E75;
  --text-3: #556B81;
  --accent: #0064D9;
  --accent-hover: #0054B6;
  --on-accent: #FFFFFF;
  --accent-bg: #EBF5FE;
  --focus: #0032A5;
  --conflict: #AA0808;
  --on-conflict: #FFFFFF;
  --conflict-bg: #FFEAF4;
  --conflict-border: #F2A7C3;
  --changed: #A34B00;
  --changed-bg: #FFF8D6;
  --changed-border: #E9C46A;
  --before: #556B81;
  --after: #1D2D3E;
  --stale: #556B81;
  --stale-bg: #F2F4F6;
  --stale-border: #8396A8;
  --stale-hatch: #D6DCE2;
  --decide: #0064D9;
  --decide-bg: #EBF5FE;
  --decide-border: #9CC7F5;
  --decided: #256F3A;
  --decided-bg: #F5FAE5;
  --decided-border: #B5D69B;
  --hl-fill: rgba(0,100,217,.18);
  --hl-stroke: #0064D9;
  --hl-tag-bg: #0064D9;
  --hl-tag-text: #FFFFFF;
  --hl-blend: multiply;
  --radius: 8px;
  --shadow: 0 0 0 1px rgba(85,107,130,.06), 0 2px 4px rgba(85,107,130,.10);
}
```

#### D · Horizon-familiar · dark

```css
[data-palette="D"][data-mode="dark"] {
  --font-sans: "Noto Sans", system-ui, sans-serif;
  --font-mono: "Noto Sans Mono", ui-monospace, monospace;
  --bg: #12171C;
  --surface: #1D232A;
  --sunken: #161B21;
  --border: #2E3842;
  --border-strong: #61707F;
  --text: #EAECEE;
  --text-2: #A9B4BE;
  --text-3: #8D9AA7;
  --accent: #4DB1FF;
  --accent-hover: #7AC4FF;
  --on-accent: #0A1726;
  --accent-bg: #14283E;
  --focus: #7AC4FF;
  --conflict: #FF6E8A;
  --on-conflict: #1C0710;
  --conflict-bg: #33171E;
  --conflict-border: #702C3A;
  --changed: #FFC933;
  --changed-bg: #2D2610;
  --changed-border: #6E5A18;
  --before: #8D9AA7;
  --after: #FFFFFF;
  --stale: #A9B4BE;
  --stale-bg: #1B2128;
  --stale-border: #5B6977;
  --stale-hatch: #2E3842;
  --decide: #4DB1FF;
  --decide-bg: #14283E;
  --decide-border: #2B5A85;
  --decided: #6FCF5B;
  --decided-bg: #16271A;
  --decided-border: #2E5A2C;
  --hl-fill: rgba(0,100,217,.18);
  --hl-stroke: #0064D9;
  --hl-tag-bg: #4DB1FF;
  --hl-tag-text: #0A1726;
  --hl-blend: multiply;
  --radius: 8px;
  --shadow: none;
}
```

