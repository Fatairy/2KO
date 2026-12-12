# 2KO — Lio Challenge "Keep the Line Running" (CSEE x OpenAI Hackathon 2026)

Team: Omar Elfatairy, Karim Lotfy, Karim Elsharawy.

## Where things are

| Path | What |
|---|---|
| [HACKATHON_PLAN.md](HACKATHON_PLAN.md) | Build plan: Shortage Radar and Supplier Chaser |
| [docs/IMPLEMENTATION_AND_TESTS.md](docs/IMPLEMENTATION_AND_TESTS.md) | What the demo implements, the commands run, actual test results, and live versus simulated coverage |
| [backend/](backend/) | FastAPI service, deterministic Shortage Radar, Supplier Chaser, Gmail and portal adapters, SQLite schema |
| [frontend/](frontend/) | React and TypeScript queue, case timeline, chase and review panels |
| [contracts/](contracts/) | Synthetic fixtures generated from the service (`tests/build_contracts.py`) |
| [tests/](tests/) | pytest suite, synthetic Acme snapshot, live OpenAI smoke test, replay walkthrough |
| [brain/](brain/README.md) | **Customer discovery.** Start with [brain/README.md](brain/README.md). |
| `Karim/` | Karim's experiments: challenge PDFs and the data analysis (`Karim/DATA_ANALYSIS.md`). Raw data stays local and is not committed. |

Acme's data is for this hackathon only. Do not share it outside the team. `acme-data/`, `.local/`, `.env` and mail captures are git-ignored.

## Run the demo

**Step-by-step setup of the live demo (Gmail server, data, portal refresh, demo flow): [DEMO.md](DEMO.md).**

Requires Python 3.13 and Node 20+. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build      # writes frontend/dist, served by the backend
cp .env.example .env                 # then fill in values locally; never commit .env
```

Replay with the authorized local snapshot (no credentials needed):

```bash
APP_MODE=replay APP_DB_PATH=.local/replay.sqlite ACME_DATA_DIR=./acme-data \
  .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000, press **Reload local files**, and open `PLT-HAM:CMP-ECP-009:2026-W51`.

For development with hot reload, run the same backend and `npm --prefix frontend run dev` (Vite on http://127.0.0.1:5173, proxying `/api`).

Modes:

| `APP_MODE` | Writes | External calls |
|---|---|---|
| `fixture` | none (serves `contracts/`) | none |
| `replay` | simulated sends and replies, labelled as such | none |
| `live` | Gmail send and reply reading when configured; paste intake | Gmail, portal and OpenAI only when configured |

A database is pinned to its mode and planning settings on first use. Opening it in another mode is refused.

### Scheduled portal refresh

In live mode the server refreshes from the Acme portal by itself every hour (`backend/portal_watch.py`), exactly like the **Refresh from portal** button, which stays available for an immediate refresh. Set `PORTAL_REFRESH_MINUTES` to change the interval, or `0` to switch it off. Scheduled and manual refreshes share one lock, so they never overlap. Live mode refreshes from the portal only; demo and replay keep their local reload. `.venv/bin/python scripts/refresh_live.py` still requests one portal refresh from the command line; an external scheduler is no longer needed.

Visible live tabs check for new snapshots every 20 seconds and when reopened. A failed sync keeps the last working forecast. Supplier sends and reply decisions still require approval.

### Live Gmail (send and reply reading)

The backend reaches Gmail through the Google Workspace MCP server (`workspace-mcp==2.10.1`), which runs as a second local process on port 8765 and holds the OAuth grant. It requests only `gmail.send` and `gmail.readonly`, and listens on 127.0.0.1 only. It has no client authentication, so any local process can use it.

1. In `.env`, set `GMAIL_ACCOUNT_ID` (the registered Gmail address), `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` (a Desktop-app OAuth client). Register the same address under Settings in the Acme portal.
2. Start the MCP server: `.venv/bin/python -m backend.mail serve`. It launches the pinned server with `uvx`, so install `uv` first (for example `brew install uv`); without it the command fails with `FileNotFoundError: uvx`.
3. Sign in once: `.venv/bin/python -m backend.mail check`. It prints a Google sign-in link the first time and confirms the mailbox afterwards. Nothing is sent. The grant is stored in `~/.google_workspace_mcp/credentials`, outside the repo.
4. Start the backend with `APP_MODE=live`. **Approve & send** dispatches one email per approved draft, and **Check Gmail replies** files replies to a confirmed send as proposals for review.

Every MCP failure before the send tool runs (server down, sign-in needed) records the send as `failed`. Any failure after the request records `delivery_unknown`, because the MCP server reports errors as text without Gmail's status code; use **Reconcile** to look the message up in Sent.

## Test

```bash
.venv/bin/python -m pytest -q                      # 124 tests; 7 use the local snapshot when present
.venv/bin/python tests/replay_walkthrough.py       # scripted real-snapshot walkthrough (needs ./acme-data)
OPENAI_PRICE_INPUT_PER_MTOK_USD=0.10 OPENAI_PRICE_OUTPUT_PER_MTOK_USD=0.50 \
  .venv/bin/python tests/live_smoke.py --confirm-spend   # three synthetic model calls, under US$10
```

Rebuild the contract fixtures after changing response shapes: `.venv/bin/python tests/build_contracts.py`.
