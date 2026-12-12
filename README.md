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

Requires Python 3.13 and Node 20+. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build      # writes frontend/dist, served by the backend
cp .env.example .env                 # then fill in values locally; never commit .env
```

Replay with the authorized local snapshot (no credentials needed). The backend prints a random write token at startup; paste it into the app when it asks:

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

## Test

```bash
.venv/bin/python -m pytest -q                      # 123 tests; 7 use the local snapshot when present
.venv/bin/python tests/replay_walkthrough.py       # scripted real-snapshot walkthrough (needs ./acme-data)
OPENAI_PRICE_INPUT_PER_MTOK_USD=0.10 OPENAI_PRICE_OUTPUT_PER_MTOK_USD=0.50 \
  .venv/bin/python tests/live_smoke.py --confirm-spend   # three synthetic model calls, under US$10
```

Rebuild the contract fixtures after changing response shapes: `.venv/bin/python tests/build_contracts.py`.
