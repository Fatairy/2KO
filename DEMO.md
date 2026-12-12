# Run the 2KO demo

How to set up and run the live demo on a Mac, from a fresh checkout of `main`. It takes about 15 minutes the first time.

The demo runs as three local processes:

| Process | Port | What it does |
|---|---|---|
| Gmail server (`workspace-mcp`) | 8765 | Sends approved mails and reads replies for the team mailbox |
| Backend (FastAPI + SQLite) | 8010 | Data, timeline, conflicts, supplier loop |
| Frontend (Vite) | 5173 | The app you click in |

Nothing is sent to a supplier or written anywhere without a person pressing **Approve**.

## 1. Install the tools once

You need Python 3.13 or newer (3.14 works), Node 20+ and `uv`:

```bash
brew install uv node
```

From the repository root:

```bash
uv venv .venv
```

```bash
uv pip install --python .venv/bin/python -r requirements.txt
```

```bash
npm --prefix frontend ci
```

## 2. Get the Acme data

The raw Acme files are not in git. Get the data folder from a teammate (or download it from the Acme portal) and put it at `Karim/data/raw/acme-data`. Then link it to the place the app reads from:

```bash
ln -s Karim/data/raw/acme-data acme-data
```

Check that it looks right: `ls acme-data` shows `acme/` and `suppliers/`.

The OpenAI extraction of the PDFs and scans is in `Karim/data/derived/claims_extraction.json`. Get that file too, so you don't have to pay for the extraction again.

## 3. Fill in `.env`

```bash
cp .env.example .env
```

Open `.env` and set these. Ask a teammate for the secret values. Never commit `.env` and never paste the keys into chat.

| Name | Value |
|---|---|
| `APP_MODE` | `live` |
| `APP_DB_PATH` | `.local/fixture.sqlite` |
| `APP_ORIGIN` | `http://127.0.0.1:8010,http://127.0.0.1:5173` |
| `ACME_DATA_DIR` | `./acme-data` |
| `ACME_API_KEY` | the team's portal token (for **Refresh data** from the portal) |
| `OPENAI_API_KEY` | the team's OpenAI key (drafting supplier mails, reading replies) |
| `GMAIL_ACCOUNT_ID` | `2koteamlio@gmail.com` |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | the team's Google OAuth client (Desktop app) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | optional: traces every OpenAI call |

## 4. Load the data into the database

This reads every Acme file and the extraction into SQLite: documents, the rows behind every number, and the claims. It makes no paid calls, and you can run it again safely.

```bash
mkdir -p .local
```

```bash
.venv/bin/python -m backend.claims load --db .local/fixture.sqlite --extraction Karim/data/derived/claims_extraction.json --data-dir ./acme-data
```

## 5. Start the Gmail server and sign in

First make sure nothing else is on port 8765. A stray file server there made a send fail on 12 Dec:

```bash
lsof -nP -iTCP:8765 -sTCP:LISTEN
```

If that prints anything that isn't `workspace-mcp`, stop it. Then start the Gmail server in its own terminal tab and leave it running:

```bash
.venv/bin/python -m backend.mail serve
```

Check the sign-in from another tab. This only reads the mailbox and never sends:

```bash
.venv/bin/python -m backend.mail check
```

- **The first time**, it prints a Google sign-in link. Open it, sign in as `2koteamlio@gmail.com`, and allow it to send and read mail. Then run `check` again. Each `check` makes a new link, so always use the latest one.
- **When it works**, it prints `Gmail MCP OK: 2koteamlio@gmail.com is signed in`.

The sign-in is stored in `~/.google_workspace_mcp/credentials`, outside the repo, so you only do this once per laptop.

## 6. Start the backend

In its own terminal tab:

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010
```

We use 8010 because Docker often holds 8000. The backend reads `.env` itself.

## 7. Start the frontend

In its own terminal tab:

```bash
cd frontend && API_PORT=8010 npx vite
```

Open **http://127.0.0.1:5173** (use `127.0.0.1`, not `localhost`). The top bar should show **Live mode**.

## 8. Get the latest data from the portal

In the app, open **Refresh data** (top right of the Parts page) and choose the portal. The backend:

- downloads the files into `.local/portal-cache`,
- checks each file's sha256 against the portal's list,
- saves a new snapshot only if something changed.

A failed refresh keeps the old data. If it says **unauthorized**, `ACME_API_KEY` in `.env` is wrong.

## 9. The demo flow

1. **Parts**: the timeline for the week. Each day shows if the line is covered (green), at risk (amber, `?`) or short (red). Click a part to see where its supply comes from and the shipments traced step by step (dispatch, port, dock).
2. **A `?` pin**: opens the problem drawer, with the sources side by side and the original row or page on the right.
3. **A conflict** (for example SAP and the tracker disagree on a date): press **Use … value** to decide it right there, or **Ask the supplier**.
4. **Ask the supplier**: the app drafts a mail. Read it, then **Approve & send** (key `A`), **Edit** (`E`) or **Reject** (`R`). Approving sends a **real email** from the team mailbox.
5. **The reply**: when the supplier answers, it comes back as an update to accept or reject. Nothing in the plan changes until a person accepts it.

## When something goes wrong

| You see | Do this |
|---|---|
| A send fails: "cannot reach the Gmail MCP server" | Step 5: check port 8765, start `backend.mail serve`, run `check` |
| "not signed in to the MCP server" | Open the link that `check` prints and sign in |
| `FileNotFoundError: uvx` | `brew install uv` |
| Refresh says **unauthorized** | Fix `ACME_API_KEY` in `.env` and restart the backend |
| "no database yet" | Run step 4 |
| The page is empty or shows fixture data | Make sure `APP_MODE=live` and the frontend uses `API_PORT=8010` |
| A database "pinned to another mode" | Use a new `APP_DB_PATH` or the mode it was made with |

## Rules for the demo

- Every agent action ends in an approval card. A person approves each mail, each conflict decision and each forecast change.
- Acme data is for this hackathon only. It goes only to OpenAI and Langfuse.
- Before a portal pull replaces files in `Karim/data/`, copy them to `Karim/data/snapshots/<date>/`. Never delete a snapshot.
