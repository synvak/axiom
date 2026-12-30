#!/usr/bin/env bash
# Validate a pull-request title against Conventional Commits.
# Usage: PR_TITLE="fix(scope): summary" check-pr-title.sh
set -euo pipefail

title="${PR_TITLE:-}"
if ! printf '%s\n' "${title}" | LC_ALL=C grep -Eq '^(feat|fix|docs|test|refactor|chore|ci|build|perf|revert)(\([a-z0-9._/-]+\))?!?: .*[^[:space:]]'; then
  echo "error: PR title must follow Conventional Commits, e.g. 'fix(scope): summary'" >&2
  exit 1
fi
