# 2KO: Lio hackathon ("Keep the Line Running")

- **Plan:** [`HACKATHON_PLAN.md`](HACKATHON_PLAN.md). Section 11 has the parallel streams.
- **Live status of every task:** [`TASKS.md`](TASKS.md). Read it before you start, so you don't redo someone else's task.
- **Acme customer knowledge:** `Karim/clients/` (start with `INSIGHTS.md`) and `brain/`.
- **Research:** `Karim/research/` (source highlighting, OpenAI vision test).

## Keep TASKS.md current. It is how people and agents see each other.

When you **start**, **finish** or get **blocked** on a task:
1. Edit its row in `TASKS.md`: set Status (✅ built · 🔧 in dev · ⬜ not started · ⛔ blocked), Who (your session's short name or the person), Branch, and a short Note (blocker, PR, file, result).
2. Add a row if you take on a task that isn't listed. Never delete someone else's row.
3. Push the status to `main` right away, as its own commit that touches only `TASKS.md`:
   ```bash
   git fetch origin && git stash && git checkout main && git pull --rebase origin main
   git stash pop   # or re-apply your TASKS.md edit on main
   git add TASKS.md && git commit -m "status: <stream> <task> -> <status>" && git push origin main
   ```
   If you work in a worktree on your own branch, make the status commit on `main` from the main checkout or with `git worktree`. Keep code on your branch, and keep only status on `main`.
   If the push is rejected, pull with rebase and push again. Never force-push.

## Rules

- Raw Acme data stays local: `Karim/data/` and `Karim/.env` (portal token, OpenAI key) are git-ignored. Never commit them, and never print the key.
- Acme data is for this hackathon only. Don't send it anywhere except OpenAI, and only the fields needed.
- Every agent action ends in an approval card: an agent prepares, a person approves (plan sections 4 and 8).
- Use the shapes in `contracts/core/` (stream 0). Don't invent your own claim format.
- Never send email to Acme staff or suppliers without a person's explicit yes.
