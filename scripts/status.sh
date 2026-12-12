#!/bin/sh
# Shared status board helper. Keeps a checkout tracking `main` at ../2KO-status
# (beside the repo), so any branch or worktree can update TASKS.md on main.
#   scripts/status.sh open            -> prints the path of TASKS.md to edit
#   scripts/status.sh push "message"  -> commits that TASKS.md to main and pushes
set -e
COMMON="$(cd "$(git rev-parse --git-common-dir)" && pwd)"
STATUS_DIR="$(dirname "$(dirname "$COMMON")")/2KO-status"
[ "$(basename "$COMMON")" = ".git" ] && STATUS_DIR="$(dirname "$COMMON")/../2KO-status"
STATUS_DIR="$(cd "$(dirname "$STATUS_DIR")" && pwd)/2KO-status"
git fetch -q origin main
if [ ! -d "$STATUS_DIR" ]; then
  if git show-ref --verify --quiet refs/heads/status-board; then
    git worktree add -q "$STATUS_DIR" status-board
  else
    git worktree add -q -b status-board "$STATUS_DIR" origin/main
  fi
fi
cd "$STATUS_DIR"
case "$(git branch --show-current)" in
  main|status-board) ;;
  *) echo "Unexpected branch in $STATUS_DIR" >&2; exit 1 ;;
esac
case "$1" in
  open)
    git pull -q --rebase origin main
    echo "$STATUS_DIR/TASKS.md" ;;
  push)
    [ -n "$2" ] || { echo "usage: scripts/status.sh push \"status: <stream> <task> -> <status>\""; exit 1; }
    git add TASKS.md
    git diff --cached --quiet && { echo "TASKS.md unchanged"; exit 0; }
    git commit -q -m "$2" -- TASKS.md
    for i in 1 2 3; do
      git pull -q --rebase origin main &&
        git diff --quiet origin/main HEAD -- . ':(exclude)TASKS.md' &&
        git push -q origin HEAD:main && { echo "status pushed to main"; exit 0; }
      sleep 2
    done
    echo "push failed: resolve in $STATUS_DIR (never force-push)"; exit 1 ;;
  *) echo "usage: scripts/status.sh open | push \"message\""; exit 1 ;;
esac
