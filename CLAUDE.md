# Working in 2KO

[HACKATHON_PLAN.md](HACKATHON_PLAN.md) is the source of truth for scope, interfaces, and acceptance gates. Start with `git status --short`. Open the relevant plan section and the files for your task. Use `rg -n` to find the section and read its line range. Load the research only when it answers the task at hand.

| Task | Read in the plan | Work in |
|---|---|---|
| A · Import, portal refresh, forecast | [§3 Backend](HACKATHON_PLAN.md#3-backend-and-shortage-radar), the refresh route in [§5](HACKATHON_PLAN.md#5-integration-contract-and-frontend), relevant [§6 tests](HACKATHON_PLAN.md#6-milestones-and-acceptance-gates) | `backend/import_acme.py`, `backend/radar.py`, `backend/db.py`, `backend/schema.sql`, `backend/main.py`, `tests/test_radar.py` |
| B · Drafts, Gmail, reply review | [§4 Agent workflow](HACKATHON_PLAN.md#4-agent-and-human-workflow), applicable [§5 routes](HACKATHON_PLAN.md#5-integration-contract-and-frontend) | `backend/chaser.py`, `backend/mail.py`, `tests/test_chaser.py` |
| C · UI, fixtures, demo | [§5 UI and contract](HACKATHON_PLAN.md#5-integration-contract-and-frontend), [§6 gates](HACKATHON_PLAN.md#6-milestones-and-acceptance-gates), [§7 pitch](HACKATHON_PLAN.md#7-pitch-and-scope-cut) | `frontend/src/`, `contracts/` |
| Assumptions and discovery | [Data notes](Karim/DATA_ANALYSIS.md), [Acme interviews](Karim/clients/INSIGHTS.md), [pitch evidence](Karim/clients/HISTORY.md) | `Karim/clients/`, `Karim/challenge/`. Use `brain/` for earlier discovery and `Karim/research/` for deferred source-highlighting work. |

The backend, frontend, contracts, and test paths above are planned. Check which paths exist and start from the assigned milestone if a path is missing. See [§2](HACKATHON_PLAN.md#2-architecture-and-ownership) before changing a shared contract.

## Local data

Set `ACME_DATA_DIR=./acme-data` from the repo root. Use the manifest in §3 to find the exact filename and fields.

| Directory | Look here for |
|---|---|
| `acme-data/acme/erp/` | Current PO lines, goods receipts, stock, and shipments |
| `acme-data/acme/master/` | Products and BOM |
| `acme-data/acme/context/`, `acme-data/acme/logistics/` | W51 plan and shipment tracker |
| `acme-data/suppliers/SUP-*/` | `profile.csv` and `components.csv`; notices for targeted evidence |
| `acme-data/acme/receiving/` | Deferred scan and inspection examples |

Inspect headers and selected rows instead of loading whole exports. Keep raw data, credentials, mail captures, and runtime state local. Use synthetic fixtures for shared tests. Provider credentials belong on the backend, outside model prompts and frontend code.

## Work one gate at a time

1. Name the task, owner, and acceptance gate. Agree on shared request and response shapes before implementing either side.
2. Use the existing fixture or credential-free replay for the first check. Keep portal refresh on demand and supplier sends behind approval of the exact draft. Forecast changes from replies require their own approval.
3. Run the relevant check once the skeleton exists. A uses `python -m pytest -q tests/test_radar.py`. B uses `python -m pytest -q tests/test_chaser.py`. C uses `npm --prefix frontend run build`. Run the full suite and build after integration.
4. Hand off the changed files, the contract or fixture used, the check result, and any open dependency. Point to plan sections instead of repeating them.
