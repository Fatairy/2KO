#!/bin/sh
# Run the backend + built UI in live mode for the supplier loop (real Gmail, real OpenAI).
# The operator token is generated once into ~/.config/2ko/operator_token (0600); paste it when the UI asks.
set -e
cd "$(dirname "$0")/.."
TOKEN_FILE="$HOME/.config/2ko/operator_token"
if [ ! -f "$TOKEN_FILE" ]; then
  mkdir -p "$(dirname "$TOKEN_FILE")"
  (umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$TOKEN_FILE")
fi
export APP_MODE=live
export APP_OPERATOR_NAME="${APP_OPERATOR_NAME:-Karim Lotfy}"
export APP_OPERATOR_TOKEN="$(cat "$TOKEN_FILE")"
export ACME_DATA_DIR="${ACME_DATA_DIR:-/Users/kiko/Desktop/2KO/Karim/data/raw/acme-data}"
export APP_ORIGIN="${APP_ORIGIN:-http://127.0.0.1:${PORT:-8000}}"
export APP_DB_PATH="${APP_DB_PATH:-.local/live-loop.sqlite}"
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port "${PORT:-8000}"
