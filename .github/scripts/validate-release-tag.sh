#!/usr/bin/env bash
# Validates a release tag before the quality gate runs.
# Note: with contents: read, the releases API can hide drafts, so this step
# checks published releases; publish-release.sh performs the authoritative
# immutability check (including drafts) before installing or building anything.
# Required env: GITHUB_REF_NAME, GITHUB_SHA, GITHUB_REPOSITORY, GH_TOKEN.
set -euo pipefail

tag="${GITHUB_REF_NAME:?GITHUB_REF_NAME is required}"
sha="${GITHUB_SHA:?GITHUB_SHA is required}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"

semver_tag_re='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)(\.(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?$'
if [[ ! "${tag}" =~ ${semver_tag_re} ]]; then
  echo "error: tag '${tag}' must be vMAJOR.MINOR.PATCH or vMAJOR.MINOR.PATCH-PRERELEASE (strict SemVer 2.0.0)" >&2
  exit 1
fi

core="${tag#v}"
core="${core%%-*}"
pkg_version="$(bash .github/scripts/check-version-metadata.sh)"
if [ "${core}" != "${pkg_version}" ]; then
  echo "error: tag core version '${core}' does not match package version '${pkg_version}'" >&2
  exit 1
fi

git fetch --no-tags --force origin +refs/heads/main:refs/remotes/origin/main
if ! git merge-base --is-ancestor "${sha}" refs/remotes/origin/main; then
  echo "error: tag commit ${sha} is not reachable from main" >&2
  exit 1
fi

# Best-effort check with the read-scoped token (drafts may be hidden here; the
# authoritative check including drafts runs in publish before Blood setup).
existing_count="$(gh api --paginate "repos/${repo}/releases?per_page=100" | jq -s --arg tag "${tag}" '[.[][] | select(.tag_name == $tag)] | length')"
if [ "${existing_count}" != "0" ]; then
  echo "error: a release for '${tag}' already exists (or is visible to this token); releases are immutable" >&2
  exit 1
fi

echo "release tag validated: ${tag} (core ${core})"
