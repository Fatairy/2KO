# Keel · keep every part above zero

**Lio Challenge "Keep the Line Running"** (CSEE x OpenAI Hackathon 2026). Team 2KO: Omar Elfatairy, Karim Lotfy, Karim Elsharawy.

Acme builds pumps in Hamburg. Every morning a planner pieces together SAP exports, supplier PDFs, a shipment tracker and email to answer one question: *will the line run this week?* Keel answers it in one screen:

- **A timeline of the week.** For each part it shows which deliveries cover each day, and marks every day as covered, at risk or short.
- **Every number opens its source:** the SAP row, the page of the supplier PDF, or the sentence in an email, with the cited part marked.
- **When sources disagree**, for example SAP and the supplier's order confirmation, the conflict sits on the timeline. A person picks the value that holds, or asks the supplier.
- **Asking the supplier:** GPT drafts the mail. A person approves it, and it goes out from the team Gmail. The reply is read back, turned into a proposed update, and applied only when a person accepts it.

Nothing is sent, and no plan changes, without a person pressing **Approve** or **Accept**.

## Run it

It takes about 15 minutes the first time, on macOS or Linux.

### 1. Get the keys

| Key | Where to get it | Needed for |
|---|---|---|
| `ACME_API_KEY` | The team token from the hackathon's Acme portal | Downloading the Acme data and refreshing it |
| `OPENAI_API_KEY` | [platform.openai.com](https://platform.openai.com/api-keys) → API keys | Drafting supplier mails, reading replies, extracting PDFs and scans |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | [Google Cloud Console](https://console.cloud.google.com/apis/credentials) → enable the **Gmail API** → OAuth client of type **Desktop app**. Add the team Gmail address as a test user. | Sending mail and reading replies |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | [cloud.langfuse.com](https://cloud.langfuse.com) → project settings → API keys (optional) | Tracing every OpenAI call |

Only the portal token is needed to see the data. Without the others the app still runs, but cannot draft or send mail. To look around with no data and no keys, see [Without keys](#without-keys).

### 2. Put them in `.env`

```bash
cp .env.example .env
```

Open `.env` and fill in the keys from step 1. Then set these:

```bash
APP_MODE=live
APP_DB_PATH=.local/live.sqlite
APP_ORIGIN=http://127.0.0.1:8000,http://127.0.0.1:5173
ACME_DATA_DIR=./.local/portal-cache   # the portal download lands here in step 6
GMAIL_ACCOUNT_ID=<the team Gmail address>
OPENAI_REAL_FIELDS_PERMITTED=yes   # allows the needed Acme fields to go to OpenAI
OPENAI_PRICE_INPUT_PER_MTOK_USD=<the model's input price per million tokens>
OPENAI_PRICE_OUTPUT_PER_MTOK_USD=<the model's output price per million tokens>
```

Without the two prices, the app refuses paid OpenAI calls and uses labelled templates instead. The prices let it keep a spending ledger with a US$10 cap.

`.env` is git-ignored. Never commit it, and never put keys in frontend code; the backend is the only place that reads them.

### 3. Install

You need Python 3.13 or newer, Node 20 or newer, and [`uv`](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
uv venv .venv
```

```bash
uv pip install --python .venv/bin/python -r requirements.txt
```

```bash
npm --prefix frontend ci
```

```bash
npm --prefix frontend run build
```

### 4. Start the Gmail server and sign in

The backend reaches Gmail through a small local server (`workspace-mcp`, on port 8765) that holds the Google sign-in. Start it in its own terminal and leave it running:

```bash
.venv/bin/python -m backend.mail serve
```

In a second terminal, check the sign-in. This only reads the mailbox; it never sends:

```bash
.venv/bin/python -m backend.mail check
```

The first time, it prints a Google link. Open it, sign in with the team Gmail address, allow send and read, then run `check` again until it prints `Gmail MCP OK`. The sign-in is kept in `~/.google_workspace_mcp/credentials`, outside the repo.

### 5. Start the app

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** (use `127.0.0.1`, not `localhost`).

### 6. Get the Acme data

On the **Parts** page, open **Refresh data** and click **Refresh from portal** once. The backend:

1. downloads every file into `.local/portal-cache` and checks each one against the portal's sha256;
2. builds the forecast from it;
3. loads the documents, the row behind every number, the claims, and the conflicts between sources.

After that it refreshes from the portal every hour by itself. It keeps a new snapshot only when something changed, and a failed refresh keeps the old data. It also reads supplier replies from Gmail every minute.

**The facts inside the PDFs and scans** (order confirmations, delivery notes) come from an OpenAI extraction that runs separately. It reads every PDF and scan, marks each value's place on the page, and costs about US$0.25. It needs macOS, because it uses the built-in text recognition for scans:

```bash
.venv/bin/python -I backend/core/extraction/cli.py --all
```

It writes `.local/derived/claims_extraction.json`. Click **Refresh from portal** again to load it.

**For development with hot reload**, run the backend as above, then:

```bash
npm --prefix frontend run dev
```

Open http://127.0.0.1:5173. If port 8000 is taken (Docker often uses it), start the backend on `--port 8010` and the frontend with `API_PORT=8010 npm --prefix frontend run dev`.

### Without keys

**No data and no keys:** fixture mode serves a small synthetic example from `contracts/`, read-only:

```bash
APP_MODE=fixture .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Real data, no OpenAI and no Gmail:** replay mode needs the Acme files (from step 6, or the organizers' download unpacked into `./acme-data`). It simulates the sends and the supplier replies, clearly labelled as simulated, and makes no external calls. Start it, then click **Reload local files** on the Parts page once:

```bash
APP_MODE=replay APP_DB_PATH=.local/replay.sqlite ACME_DATA_DIR=./acme-data .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

| `APP_MODE` | Writes | External calls |
|---|---|---|
| `fixture` | none (serves `contracts/`) | none |
| `replay` | simulated sends and replies, labelled | none |
| `live` | real Gmail sends after approval | Acme portal, OpenAI, Gmail |

A database is tied to the mode it was made in. To switch modes, use another `APP_DB_PATH`.

## The demo in five clicks

1. **Parts:** the week as a timeline. Each day block is green (covered by certain supply), amber `?` (covered only by an unconfirmed delivery) or red (short). Open a part to see each delivery traced step by step: dispatch, port, dock.
2. **A `?` pin** opens the problem with its sources side by side. Click any source to see the original row, PDF page or email, with the cited part marked.
3. **Sources disagree** (for example SAP 25 Jan vs the supplier's confirmation 1 Feb): choose **Use SAP value** or **Use supplier value** right there, or **Ask the supplier**.
4. **Ask the supplier:** read the drafted mail, then **Approve & send** (`Shift+A`), **Edit** (`E`) or **Reject** (`R`); the keys work while the panel is open. In live mode this is a real email.
5. **The reply** shows up on its own within a minute, as an update to **Accept** or **Reject**. Accepting closes the conflict, and the pin's history shows the whole story: conflict, mail, reply, accepted, resolved.

To run the demo again from a clean state, run `scripts/demo_reset.sh` and reload the page. It backs up the database first, reopens every conflict and empties the supplier loop.

## When something goes wrong

| You see | Do this |
|---|---|
| A send fails with "cannot reach the Gmail MCP server" | Check that `backend.mail serve` is running, and that nothing else holds port 8765 (`lsof -nP -iTCP:8765 -sTCP:LISTEN`) |
| "not signed in to the MCP server" | Open the link that `backend.mail check` prints, then run `check` again |
| `FileNotFoundError: uvx` | `brew install uv` |
| The portal refresh says **unauthorized** | Fix `ACME_API_KEY` in `.env` and restart the backend |
| "no database yet" or no sources | Click **Refresh from portal** (step 6) |
| "pinned to another mode" | Use a new `APP_DB_PATH`, or the mode the database was made with |

## Test

```bash
.venv/bin/python -m pytest -q
```

About 300 tests on synthetic fixtures. `tests/test_real_snapshot.py` runs only when `./acme-data` exists; its checks are pinned to the first portal download and marked as expected failures on newer data.

## Where things are

| Path | What |
|---|---|
| [backend/](backend/) | FastAPI service and SQLite: the importer, the shortage forecast (`pumps.py`, `radar.py`), the claims and conflicts, the supplier loop, and the Gmail and portal adapters |
| [backend/core/extraction/](backend/core/extraction/) | OpenAI extraction of PDFs and scans into claims, each with its page box |
| [frontend/](frontend/) | React and TypeScript. The timeline is in `src/timeline/`, the source viewer in `src/evidence/` |
| [contracts/](contracts/) | The shared shapes (claims, evidence, conflicts) and their fixtures |
| [tests/](tests/) | The pytest suite, a synthetic Acme snapshot, a replay walkthrough and a live smoke test |
| [HACKATHON_PLAN.md](HACKATHON_PLAN.md) | The plan: scope, interfaces and acceptance gates |
| [SCRIPT.md](SCRIPT.md) | The 5-minute demo video script |
| [docs/](docs/) | Design and brand notes (`docs/notes/`) and earlier build logs (`docs/archive/`) |
| [brain/](brain/README.md), `Karim/clients/` | Customer discovery: interviews with Acme's planners |

Acme's data is for this hackathon only. `acme-data/`, `Karim/data/`, `.local/` and `.env` are git-ignored.
