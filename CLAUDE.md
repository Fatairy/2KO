# Working in 2KO

[HACKATHON_PLAN.md](HACKATHON_PLAN.md) is the source of truth for scope, interfaces, and acceptance gates. Sections 8 to 11 keep the round-one shared core and the parallel streams that `TASKS.md` still tracks. Start with `git status --short`. Open the relevant plan section and the files for your task. Use `rg -n` to find the section and read its line range. Load the research only when it answers the task at hand.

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

## Status board

- **Plan behind the board:** [HACKATHON_PLAN.md](HACKATHON_PLAN.md), section 11.
- **Live status of every task:** [`TASKS.md`](TASKS.md). Read it before you start, so you don't redo someone else's task.
- **Acme customer knowledge:** `Karim/clients/` (start with `INSIGHTS.md`) and `brain/`.
- **Research:** `Karim/research/` (source highlighting, OpenAI vision test).

Keep TASKS.md current. It is how people and agents see each other.

When you **start**, **finish** or get **blocked** on a task:
1. Edit its row in `TASKS.md`: set Status (✅ built · 🔧 in dev · ⬜ not started · ⛔ blocked), Who (your session's short name or the person), Branch, and a short Note (blocker, PR, file, result).
2. Add a row if you take on a task that isn't listed. Never delete someone else's row.
3. Do steps 1–2 in the **status checkout**, not on your branch, so status always lands on `main`:
   ```bash
   scripts/status.sh open                      # pulls main, prints the TASKS.md path to edit (../2KO-status/TASKS.md)
   scripts/status.sh push "status: <stream> <task> -> <status>"   # commits only TASKS.md to main and pushes
   ```
   It works from any branch or worktree. Keep code on your own branch; only status goes to `main`. If the push still fails, resolve it in `../2KO-status` and never force-push.

## Rules

- **Data snapshots: never delete.** Before any portal pull, copy every local file the pull will replace into `Karim/data/snapshots/<YYYY-MM-DD>/` (same relative paths), plus the old `Karim/data/files.json`. Never delete or overwrite an existing snapshot. If that date's folder already exists, use `<YYYY-MM-DD>-2`, and so on. Verify each download's sha256 against the portal listing. Plan section 12 has the details.
- Raw Acme data stays local: `Karim/data/` and `Karim/.env` (portal token, OpenAI key) are git-ignored. Never commit them, and never print the key.
- Acme data is for this hackathon only. Don't send it anywhere except OpenAI, and only the fields needed.
- Every agent action ends in an approval card: an agent prepares, a person approves (plan sections 4 and 8).
- Use the shapes in `contracts/core/` (stream 0). Don't invent your own claim format.
- Never send email to Acme staff or suppliers without a person's explicit yes.

## Tracing and debugging LLM calls (Langfuse)

Every OpenAI call is traced to Langfuse when `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` are set in the repo `.env`. With no keys it's a no-op, so tests and replay are unchanged.
- `backend/core/observability.py`: the extractor uses the Langfuse OpenAI wrapper, and `backend/chaser.py` wraps its raw `/v1/responses` call as a `chaser-<purpose>` generation. Each carries model, input, output, tokens, cost and errors.
- **Debug with traces before guessing:** `scripts/langfuse.sh observations list --limit 20 --json` (newest calls, with ERROR levels and inputs/outputs), `scripts/langfuse.sh traces get <id> --json`, `scripts/langfuse.sh <resource> --help`. The script reads the keys from `.env` and never prints them.
- Skill: `.claude/skills/langfuse` (official). Read its `references/instrumentation.md` before adding new instrumentation. Name generations by feature, and never put keys or whole files into trace input.
- Traces contain prompt text, which can include Acme data. Langfuse Cloud is a third party; **the team agreed on 12 Dec 2026 to trace real Acme data there** for the hackathon. Still never trace keys, tokens or whole files.
