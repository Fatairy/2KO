# 2KO demo implementation goal

## Copy only the command below

Paste the single line starting with `/goal` into Claude Code. The condition references the detailed brief on disk. Leave that brief in this file.

```text
/goal Read CLAUDE_GOAL_PROMPT.md, CLAUDE.md, and HACKATHON_PLAN.md from disk. Build the 2KO demo on a new local branch. Verify the full pytest suite, the frontend build, the carton and ProRotor browser replay, and SQLite persistence after restart. Commit the implementation and docs/IMPLEMENTATION_AND_TESTS.md with actual test results. Follow the brief's approval rules, labeled simulations, and US$10 OpenAI test cap. Stop when verified or at the earliest of 00:00 CET on 13 December 2026, 24 hours after start, or a verified earlier organizer cutoff. At the cutoff, record an INCOMPLETE handoff with the last runnable commit and resume commands.
```

## Starting Claude Code

Start Claude Code from the `2KO` repository. Auto mode can allow an unattended run, subject to your account permissions and usage limits. Keep the machine awake and the session open. [Claude Code goals](https://code.claude.com/docs/en/goal) · [Claude Code permission modes](https://code.claude.com/docs/en/permission-modes)

```bash
claude --model claude-haiku-5-5 --permission-mode auto
```

## Implementation brief for Claude

### Branch, scope and checkpoints

- From the current checkout, run `git status --short --branch` and inspect the revised plan. Create `demo/shortage-radar-20261212` from the current checkout so the working-tree plan, `CLAUDE.md` and ignore rules carry over. If that name belongs to another run, choose a new suffix. Keep `main` and the remote refs untouched. Stage named project files and make local commits. Keep `.env`, `acme-data/`, `.local/`, mail captures and `.DS_Store` out of commits.
- Treat `HACKATHON_PLAN.md` as the implementation contract. Read §2–6 by task using `CLAUDE.md`. Build the 24-hour MVP in the planned order, with the supplied `./acme-data`. Keep PDF/OCR, role-specific views, automatic portal sync, and SAP write-back in the later-pilot scope. Read research only for the specific question it answers.
- Build and verify one runnable slice at a time. Follow this order. **(1)** scaffold and synthetic case contracts, **(2)** local import, SQLite, deterministic forecast and portal adapter, **(3)** draft, approval, delivery, reply intake and forecast review, **(4)** React queue, case timeline and evidence, **(5)** regression, browser replay and handoff. Run focused checks before each checkpoint. Update `docs/IMPLEMENTATION_AND_TESTS.md` after each slice and commit working milestones. After context compaction, resume from that file and the latest commit.
- Use small, readable modules in the planned ownership map. Keep forecast math separate from transport, database writes transactional, and request/response types aligned with synthetic fixtures. Use existing code where it fits. Check cold start, failure, retry and reload behavior. Fix errors before widening scope. After two failed attempts on the same blocker, vary the approach or use the planned fallback and continue independent work. Reserve the last 30 minutes for verification and handoff. End test servers and background jobs before the final verdict.

### Application agents and the OpenAI test budget

- **Supplier Chaser** drafts the supplier message. **Reply Reader** extracts a proposed update from matched Gmail or pasted replies. Use backend-only `OPENAI_API_KEY` and set `OPENAI_MODEL=gpt-6-luna` for both. Start with one small synthetic Structured Outputs smoke test per role. If the model is unavailable to the team or fails the fixture schema or evidence checks, try `gpt-5.4-mini` as the single configured alternative and log which model passed. Karim’s `gpt-4.1-mini` example is for the deferred vision experiment. The Radar forecasts deterministically, and backend adapters own Gmail reads and sends. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) · [Karim’s vision notes](Karim/research/source_highlighting.md)
- Follow the plan’s Responses API contract with strict Structured Outputs, `store: false`, zero action tools, a 10-second timeout, and at most one explicit transient retry. Keep normal tests and replay network-free. Use synthetic text for unattended paid checks. Use real Acme fields with OpenAI only if organizer permission and the allowed fields are already documented. Run data parsing and real-snapshot assertions locally. Surface only redacted summaries in the transcript and report. Keep keys, prompts containing private data, and mailbox captures out of logs and Git.
- Keep all OpenAI API testing across the run **under the US$10 hard ceiling**, including retries and fallback-model calls. This budget is for the app’s OpenAI requests. Use one explicit live-smoke entry point and a shared local spend ledger that survives restarts. Allow at most 24 paid attempts total. Before dispatch, cap input at 8,192 tokens including schema and instructions and output at 1,024 tokens including reasoning, verify current rates for the actual model and service tier, and reserve an upper-bound cost. Keep the reservation for a timeout or unknown outcome. Disable hidden SDK retries. Stop paid checks and use stubs if pricing, token bounds or prior spend cannot be verified or the next call could cross the limit. Record attempts, token usage and total estimated or reserved cost in the test report. [OpenAI API pricing](https://developers.openai.com/api/docs/pricing)

### Human dependencies and UI

- Use the installed Anthropic `frontend-design` skill for the React screens. Make the Hamburg shortage timeline, next dock arrival, source conflicts and approval states easy to read. Verify keyboard interaction, narrow layouts, clear error messages, and the same actions after reload. Make the replay label visible on every screen that shows a simulated send or reply.
- Exercise **Approve & send** by a synthetic planner in isolated replay. Exercise reply review as a separate simulated human action. Keep real supplier sends for a logged-in human approving the exact message. A live test send requires an authorized team-owned mailbox, controlled recipient and actual human approval. Test Gmail, portal and model adapters with fakes when OAuth, a reviewer, a live reply, or portal access is missing. Never turn a fake reply into live evidence. Record the corresponding live gate as pending and keep the demo runnable.
- Follow the plan’s refresh API. Verify the added local snapshot first. For portal updates, stage and verify one complete manifest and recalculate affected cases only after atomic activation. Exercise no-change, changed export, repeated checksum failure and local fallback. Keep the last valid snapshot visible on failure.

### Proof of completion

- For each plan acceptance check, record its test name or command, result, and whether it used a fixture, local real data, a simulated integration or a live provider. Include exact setup, environment variable names without values, how to initialize and reopen SQLite, and the demo walkthrough. Track evidence for each implemented feature and the remaining organizer or human checks.
- Run the full `python -m pytest -q` and `npm --prefix frontend run build` on the final candidate. Run the fixture smoke and an actual browser replay against FastAPI and SQLite on localhost. Verify the carton case yields **14,400 Friday closing stock** on time, **5,600 Friday unmet** after the delayed approval, and **400 Friday closing stock** for the approved 6,000-before-shift split. Verify ProRotor’s status decision changes no credited supply. Restart the backend and check that audit history and the forecast survive.
- Check provider failure paths, stale or duplicate approvals, wrong mailbox, unknown Gmail delivery, reply deduplication, refresh/approval races and portal fallback using the plan’s assertions. Use `git diff --check`, inspect staged filenames for local data or secrets, and compare the `main` ref with its starting value. The final report must show what actually ran, any failing test, and the last usable commit. Keep each live readiness gate pending until its own live check runs.
