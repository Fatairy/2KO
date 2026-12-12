# Stream 0: the shared core contract

Every stream reads and writes these shapes. Don't invent your own claim format: extend this one, and say so in `TASKS.md`.

| File | What |
|---|---|
| [`schema.json`](schema.json) | JSON Schema (2020-12) for `Evidence`, `Claim`, `Conflict` and `Decision`. This is the source of truth. |
| [`types.ts`](types.ts) | The same shapes for the frontend. Keep it in sync with the schema. |
| [`build_fixtures.py`](build_fixtures.py) | Regenerates the fixtures from the local data (`ACME_DATA_DIR`). |
| [`validate.py`](validate.py) | Checks the fixtures, or any bundle, against the schema plus reference integrity. Use it in your tests. |
| `fixtures/located-examples.json` | The 3 located examples: OC price 6.46 (row 00020), handwritten 8,000 vs crossed-out 80,000, and 24,000 under the stamp. **Acceptance test for stream 2 (tracing).** |
| `fixtures/conflicts.json` | `SHP-2026-04234` (ERP `arrived_port` vs tracker `in transit`) and PO `4500318980/1` (SAP 2027-01-25 vs OC 2027-02-01), both open. **Acceptance test for stream 3; first screen data for stream 4.** |
| `fixtures/decisions.json` | Example decisions that mirror what Raj and Felix told us by email. Used for the history and UI states. |
| `fixtures/oc-later-than-sap.json` | **Answer key for stream 1:** the 3 OC lines that confirm a later date than SAP `promised_date` (4500318980/1, 4500318726/1, 4500318822/1), as open date conflicts with located evidence. Method: OC item 000N0 → po_line N, material must match, OC "Confirmed" vs SAP `promised_date`. (The earlier "14" was a matching bug.) |

## The model in one picture

```
source file ──► Evidence (file + hash + locator: page box | table row | email span, exact excerpt)
                   ▲
Claim (subject, field, value, milestone, quote, extractedBy, verification) ──► evidenceIds
   ×2 disagreeing on the same subject + field ──► Conflict (open → decided)
                                                     ▲
                                  Decision (a person, a reason, a time)
```

- **The model says WHAT, the locator says WHERE.** An extractor returns `value` + `quote` and never a box. Tracing (stream 2) turns the quote into `Evidence`. If the quote can't be found, the claim stays `unverified`.
- **`milestone` keeps what a date means:** `promised` (SAP), `confirmed` (supplier OC), `port_eta`, `dock_eta`, `received`, and so on. Conflicts compare the same subject and field. A date conflict between `promised` and `confirmed` is the Felix case.
- **`verification`:** `verified` means located; `superseded` means the source itself overrides the value (crossed out); `disputed` means the claim is in an open conflict.
- **IDs are deterministic strings:**
  - `ev:<12 hex of file hash>:<p1:x,y | r<row>@sheet>`
  - `clm:<subject type>:<subject id>:<field>:<source tag>`
  - `cnf:<subject type>:<subject id>:<field>`
  - `dec:<target>:<n>`
- **Boxes** are `[x0,y0,x1,y1]` as fractions of the page, origin top-left, page 1-based. Render them as percentage overlays (see `Karim/research/source_highlighting.md` §4).
- Names follow `HACKATHON_PLAN.md` sections 3 and 5 where they overlap (`Evidence.locator/excerpt/observedAt/origin`; `Conflict.claimIds/status/selectedClaimId/reason/evidenceIds`).

```bash
ACME_DATA_DIR=Karim/data/raw/acme-data python -I contracts/core/build_fixtures.py
python -I contracts/core/validate.py           # needs: pip install jsonschema
```

**Data note:** the fixtures contain a few short real excerpts (values and row cells), and the repo is private to the team. Raw files stay local.
