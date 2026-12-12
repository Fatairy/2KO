# 2KO: Lio hackathon ("Keep the Line Running")

- **Plan:** [`HACKATHON_PLAN.md`](HACKATHON_PLAN.md). Section 11 has the parallel streams.
- **Live status of every task:** [`TASKS.md`](TASKS.md). Read it before you start, so you don't redo someone else's task.
- **Acme customer knowledge:** `Karim/clients/` (start with `INSIGHTS.md`) and `brain/`.
- **Research:** `Karim/research/` (source highlighting, OpenAI vision test).

## Keep TASKS.md current. It is how people and agents see each other.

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

- Raw Acme data stays local: `Karim/data/` and `Karim/.env` (portal token, OpenAI key) are git-ignored. Never commit them, and never print the key.
- Acme data is for this hackathon only. Don't send it anywhere except OpenAI, and only the fields needed.
- Every agent action ends in an approval card: an agent prepares, a person approves (plan sections 4 and 8).
- Use the shapes in `contracts/core/` (stream 0). Don't invent your own claim format.
- Never send email to Acme staff or suppliers without a person's explicit yes.
