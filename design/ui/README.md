# UI directions on the v8 timeline

Five complete looks (colour, type, shape and motion) on the **agreed v8 UX** (`design/ux/index.html`). The layout and flows are unchanged. Only the visual layer differs, so you can judge the look on the real screen with real W51 data.

```bash
python3 -m http.server 8766 --directory design
```

Open http://localhost:8766/ui/index.html. A panel at the bottom left switches between directions 1–5 (the `[` and `]` keys do too). It also sets the motion level (Full / Subtle / Off) and has **▶ Replay** to rerun the entrance. Add `#t=3` to the URL to open a given direction.

**Try this:** open a "Needs a decision" chip and approve it. Whatever changed on the timeline (day blocks, supply blocks, bells, chips) lights up in that direction's change style. This is the "what changed?" signal we were asked for.

## The five directions

| # | Name | Colours | Type | Shape | Motion |
|---|---|---|---|---|---|
| 1 | **Cobalt Calm** | slate greys; cobalt `#2952CC` = needs you; teal covered; amber hatched unconfirmed; crimson short | Geist + Geist Mono | 4 / 8 / 12 px, hairline shadow | calm: days wipe in left→right, ribbons fade in; change = cobalt ring |
| 2 | **Night Shift** | dark `#0B0F14`; cyan `#38D0F0` = needs you; mint covered; amber unconfirmed; pink-red short | Inter + JetBrains Mono | 3 / 5 / 8 px, no shadow | fast scan: day blocks light up column by column, now-line glows, open `?` pulse; change = cyan glow |
| 3 | **Mono Signal** | black / white; covered days are **grey**, so only risk has colour; highlighter yellow unconfirmed; vermilion short; black = needs you | Source Sans 3 + Source Code Pro | 2 / 3 / 4 px, flat | none on entry; change = yellow marker swipe over what changed |
| 4 | **Horizon** | SAP Fiori Horizon: blue `#0064D9`, positive green, critical orange, negative red | Noto Sans + Noto Sans Mono | 6 / 10 / 16 px, soft shadow | standard: rows fade up one after another; change = blue pulse |
| 5 | **Harbour** | navy header `#0B1F3A`; violet `#5B3FD9` = needs you; teal covered; saffron unconfirmed; coral short | Manrope + JetBrains Mono | 6 / 10 / 14 px, layered shadow | lively: days pop in, ribbons pour down, bells wiggle, springy decision panel, blocks lift on hover; change = pop |

All five share the decision-panel motion: the panel slides in (springy in 5), its parts arrive top to bottom, and the highlight on the original document pulses once. The toast slides up. Every animation is off when the OS asks for reduced motion, and the panel's Motion: Off switch turns them off too.

### My pick

1. **Cobalt Calm** for the demo. It looks professional, calm motion doesn't distract from the story, and the cobalt ring after an approval is easy to see on a projector.
2. **Mono Signal** if the jury should *feel* "only problems have colour". Covered days in grey make the amber and red days stand out most of all five.
3. Harbour is the most "product-like" and fun. Keep its springy panel and pop in mind if we want more energy. Night Shift is for long sessions, not a daylight demo.

## How it is built

| File | What |
|---|---|
| [`index.html`](index.html) | **Generated.** The v8 page with tokens, the 5 themes and the motion. Self-contained; fonts come from Google Fonts (falls back to system fonts offline) |
| [`src/themes.css`](src/themes.css) | The tokens of each direction (`html[data-theme="1..5"]`), shape, keyframes, entrance, change flash, motion levels, the switcher panel |
| [`src/themes.js`](src/themes.js) | Switcher, entrance stagger, and the change flash: it wraps `render()`, compares the timeline before and after, and marks what changed |
| [`build.py`](build.py) | Copies `../ux/index.html`, turns its hard-coded colours into tokens, adds `src/` |

After the UX page changes, rebuild:

```bash
python3 design/ui/build.py
```

Token names extend v8's own (`--ok`, `--es`, `--ds`, `--st`, `--ms`, `--accent`…) with `--panel-2`, `--fill`, `--weekend`, `--grid`, `--on-ink`, `--amb-*`, `--hl-*`, `--chg`, font, radius (`--r-s/m/l`) and motion (`--dur`, `--ease`, `--stagger`, `--enter-*`, `--chg-anim`) tokens. Stream 4 can copy one `html[data-theme]` block from `src/themes.css` as its `:root`. The state colours for cards outside the timeline are in [`../palettes/PALETTES.md`](../palettes/PALETTES.md).
