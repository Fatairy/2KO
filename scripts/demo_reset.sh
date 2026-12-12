#!/usr/bin/env bash
# Reset the demo database so every conflict is open again and the supplier loop has no history.
# Saves the current database first as .local/<db>.before-reset-<time>.sqlite. Restart the backend afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."
DB="${APP_DB_PATH:-.local/fixture.sqlite}"
cp "$DB" "${DB%.sqlite}.before-reset-$(date +%Y%m%d-%H%M%S).sqlite"
sqlite3 "$DB" <<'SQL'
BEGIN;
DELETE FROM decisions WHERE target_type = 'conflict';
UPDATE claim_conflicts SET status = 'open', selected_claim_id = NULL;
DELETE FROM loop_events; DELETE FROM loop_state; DELETE FROM loop_updates; DELETE FROM loop_replies;
DELETE FROM loop_sends; DELETE FROM loop_drafts; DELETE FROM loop_options;
COMMIT;
SQL
echo "Reset $DB: conflicts open, supplier loop empty."
