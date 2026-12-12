#!/bin/sh
# Query Langfuse (traces, observations, scores...) for debugging, with the keys from the repo .env.
# Never prints the keys. Wraps the official CLI (npm @langfuse/cli).
#   scripts/langfuse.sh help                                   # list resources
#   scripts/langfuse.sh observations list --limit 20 --json    # newest model calls
#   scripts/langfuse.sh traces get <traceId> --json            # one trace in full
#   scripts/langfuse.sh observations list --help               # filters (name, level, from/to time...)
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ -f "$ROOT/.env" ]; then
  for k in LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY LANGFUSE_BASE_URL LANGFUSE_HOST; do
    eval "cur=\${$k:-}"
    if [ -z "$cur" ]; then
      v="$(grep -E "^$k=" "$ROOT/.env" | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//')"
      [ -n "$v" ] && export "$k=$v"
    fi
  done
fi
[ -z "${LANGFUSE_BASE_URL:-}" ] && [ -n "${LANGFUSE_HOST:-}" ] && export LANGFUSE_BASE_URL="$LANGFUSE_HOST"
[ -z "${LANGFUSE_BASE_URL:-}" ] && export LANGFUSE_BASE_URL="https://cloud.langfuse.com"
if [ -z "${LANGFUSE_PUBLIC_KEY:-}" ] || [ -z "${LANGFUSE_SECRET_KEY:-}" ]; then
  echo "Langfuse keys missing: set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY in $ROOT/.env" >&2; exit 1
fi
exec npx -y @langfuse/cli api "$@"
