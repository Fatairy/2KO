# Shortage Radar · Harbour Blue

Procurement and logistics staff use this workspace to spot shortages, compare evidence and approve one decision at a time. Keep the part, day and quantity more prominent than decoration.

## Visual language

- Use `glass.css` for the frosted surfaces and `currents.svg` for the background. Keep navigation on dark glass, evidence overlays denser than the workspace, and status colours solid. Avoid a backdrop filter on ancestors of fixed overlays. Respect reduced transparency and forced colours.
- Use the navy navigation (`#0c2542`) and pale harbour sky (`#e6f3ff`) across roles. The large Hamburg panorama belongs on Home. Use the compact `PageHead` illustrations on queue and record pages. On the part and action screens, give that space to the active case instead.
- Derive work surfaces from `--panel`, `--mist` and `--sunken` in `frontend/src/harbour.css`. Retain the light and dark semantic colours in `frontend/src/styles.css`. Blue identifies actions and selection, amber indicates uncertainty, red marks shortages or destructive actions, and green indicates confirmation. Always pair colour with text.
- Use the system sans stack and tabular figures. Keep body text at 14px, secondary text at 13px, section titles at 16px and page titles at 24–32px. Use 14–16px corners on panels, 9px on controls, and subtle shadows.

## Interaction

Keep five production days visible together. In Parts, plot daily closing stock above zero and unmet demand below it. Use a solid line for the selected scenario and a dashed comparison on the same scale. Selecting a day reveals its arithmetic and sources. Keep all six workflow controls on one row, shortening the labels as the available space shrinks. Keep evidence links separate from status selection. Use labels and stacked values for narrow email, reply and history records, keeping sorting and row actions accessible.

Use a floating navy navigation bar aligned with the content, up to 1592px wide. At 860px and below, move the same links to a fixed bottom dock and reserve space for it below the page. Keep Sources and History in More and Settings on the profile. In live mode, place the page directly below navigation. Label demo and read-only modes explicitly.

Check the full navigation at 320, 390, 900 and 1440px, including populated replay queues, the source viewer, dark mode and keyboard focus. The original vector artwork lives in `frontend/src/harbour.svg` and `frontend/src/PageHead.tsx`.

## What to do next

The horizontal controls are for browsing. The filled circle shows the open step; checkmarks reflect recorded work. Follow [Carbon’s interactive progress guidance](https://carbondesignsystem.com/components/progress-indicator/usage/) for navigation and [USWDS step guidance](https://designsystem.digital.gov/components/step-indicator/) for headings and separate next actions.

| Stage | What the planner needs to check |
| --- | --- |
| Draft email | Show the order, quantity, dock date, source and risk of waiting before drafting. |
| Approve email | Put the exact recipient, version and editable message together. Preserve edits across steps. Approval applies only to saved text. |
| Supplier reply | Show which email is being answered. Distinguish live collection, manual entry and synthetic scenarios. |
| Review reply | Show the original text beside the interpreted delivery, separating estimates from confirmed dock commitments. |
| Preview forecast | Compare the proposed and current quantities on one scale. Show the first shortage or final day, then allow inspection by date. |
| Decision | Show the exact deliveries and the stock impact alongside the reason. Provide a path back to the preview and a receipt with the forecast version. |

The last two stages apply GOV.UK’s [check answers](https://design-system.service.gov.uk/patterns/check-answers/) and [confirmation page](https://design-system.service.gov.uk/patterns/confirmation-pages/) guidance to the approval contract in §4 of `HACKATHON_PLAN.md`.
