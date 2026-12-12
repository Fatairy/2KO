# Shortage Radar · Harbour Blue

Procurement and logistics staff use this workspace to spot shortages, compare evidence and approve one decision at a time. Keep the part, day and quantity more prominent than decoration.

## Visual language

- Use the navy navigation (`#0c2542`) and pale harbour sky (`#e6f3ff`) across roles. The large Hamburg panorama belongs on Home. Use the compact `PageHead` illustrations on queue and record pages. On the part and action screens, give that space to the active case instead.
- Derive work surfaces from `--panel`, `--mist` and `--sunken` in `frontend/src/harbour.css`. Retain the light and dark semantic colours in `frontend/src/styles.css`. Blue identifies actions and selection, amber indicates uncertainty, red marks shortages or destructive actions, and green indicates confirmation. Always pair colour with text.
- Use the system sans stack and tabular figures. Keep body text at 14px, secondary text at 13px, section titles at 16px and page titles at 24–32px. Use 14–16px corners on panels, 9px on controls, and subtle shadows.

## Interaction

Keep five production days visible together. In Parts, plot daily closing stock above zero and unmet demand below it. Use a solid line for the selected scenario and a dashed comparison on the same scale. Selecting a day reveals its arithmetic and sources. Let the six workflow stages scroll horizontally on small screens. Keep evidence links separate from status selection. Use labels and stacked values for narrow email, reply and history records, keeping sorting and row actions accessible.

Check the full navigation at 320, 390, 900 and 1440px, including populated replay queues, the source viewer, dark mode and keyboard focus. The original vector artwork lives in `frontend/src/harbour.svg` and `frontend/src/PageHead.tsx`.
