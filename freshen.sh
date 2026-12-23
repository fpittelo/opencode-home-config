#!/usr/bin/env bash
# One-command freshen for the OpenCode HOME configuration (Linux/WSL, #638).
# Fail-closed prechecks -> fast-forward pull of origin/main -> idempotent
# install.sh from the repo root. Takes no options. Never performs a recovery
# mutation and never reads or writes secrets or shell rc files.
set -euo pipefail

fail() {
  echo "FAIL freshen: $1" >&2
  exit 1
}

# Resolve the repository root from this script's own location (works from any
# working directory, e.g. `bash /path/to/freshen.sh`).
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$SCRIPT_DIR"

# Precheck 1: git must be available.
command -v git >/dev/null 2>&1 \
  || fail "git not found — install it first (e.g. sudo apt-get install -y git)."

# Precheck 2: must be on branch main (detached HEAD refused).
branch="$(git symbolic-ref --short -q HEAD || true)"
if [ -z "$branch" ]; then
  fail "detached HEAD — check out main first: git checkout main"
fi
if [ "$branch" != "main" ]; then
  fail "current branch is '$branch', not 'main' — switch first: git checkout main"
fi

# Precheck 3: working tree must be clean, including untracked files.
if [ -n "$(git status --porcelain)" ]; then
  fail "working tree is not clean (tracked or untracked changes) — commit or remove them manually, then re-run ./freshen.sh"
fi

# Precheck 4: no merge/rebase/cherry-pick in progress (worktree-safe paths).
for marker in MERGE_HEAD CHERRY_PICK_HEAD REBASE_HEAD rebase-merge rebase-apply; do
  marker_path="$(git rev-parse --git-path "$marker")"
  if [ -e "$marker_path" ]; then
    fail "$marker present — finish or abort the in-progress git operation manually, then re-run ./freshen.sh"
  fi
done

# Fast-forward only: on divergence or network failure, surface git's message
# and stop without any recovery mutation.
if ! git pull --ff-only origin main; then
  fail "git pull --ff-only origin main failed — resolve the divergence manually, then re-run ./freshen.sh"
fi

# Re-apply the idempotent installer from the repo root; propagate its exit code.
status=0
./install.sh || status=$?
exit "$status"
