#!/usr/bin/env bash
# Publishes an immutable GitHub release: re-validates provenance, creates a
# draft through the API, uploads and verifies assets by numeric release id,
# then publishes that same id. Existing releases/drafts are never overwritten.
# Usage: publish-release.sh [--preflight]
#   --preflight  only run provenance and immutability checks (no build/assets).
# Required env: GITHUB_REF_NAME, GITHUB_SHA, GITHUB_REPOSITORY, GH_TOKEN.
set -euo pipefail

preflight_only="false"
if [ "$#" -eq 0 ]; then
  preflight_only="false"
elif [ "$#" -eq 1 ] && [ "$1" = "--preflight" ]; then
  preflight_only="true"
else
  echo "usage: $0 [--preflight]" >&2
  exit 2
fi

tag="${GITHUB_REF_NAME:?GITHUB_REF_NAME is required}"
sha="${GITHUB_SHA:?GITHUB_SHA is required}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
token="${GH_TOKEN:?GH_TOKEN is required}"
core="${tag#v}"
core="${core%%-*}"
archive="axiom-${tag}-linux-x86_64.tar.gz"

# Re-validate provenance at publish time (TOCTOU window while quality runs).
git fetch --no-tags --force origin +refs/heads/main:refs/remotes/origin/main
if ! git merge-base --is-ancestor "${sha}" refs/remotes/origin/main; then
  echo "error: tag commit ${sha} is no longer reachable from main" >&2
  exit 1
fi
remote_refs="$(git ls-remote origin "refs/tags/${tag}" "refs/tags/${tag}^{}")"
resolved="$(awk -v peeled="refs/tags/${tag}^{}" '$2 == peeled {print $1}' <<<"${remote_refs}")"
if [ -z "${resolved}" ]; then
  resolved="$(awk -v ref="refs/tags/${tag}" '$2 == ref {print $1}' <<<"${remote_refs}")"
fi
if [ "${resolved}" != "${sha}" ]; then
  echo "error: remote tag '${tag}' resolves to '${resolved}', expected ${sha}" >&2
  exit 1
fi

# Authoritative immutability check including drafts (contents: write token).
existing_count="$(gh api --paginate "repos/${repo}/releases?per_page=100" | jq -s --arg tag "${tag}" '[.[][] | select(.tag_name == $tag)] | length')"
if [ "${existing_count}" != "0" ]; then
  echo "error: release or draft for '${tag}' already exists; refusing to replace assets" >&2
  exit 1
fi

if [ "${preflight_only}" = "true" ]; then
  echo "publish preflight ok: ${tag}"
  exit 0
fi

expect_prerelease="false"
if [[ "${tag}" == *-* || "${core}" == 0.* ]]; then
  expect_prerelease="true"
fi

test -f "dist/${archive}"
test -f "dist/SHA256SUMS.txt"
archive_size="$(stat -c%s "dist/${archive}")"
sums_size="$(stat -c%s dist/SHA256SUMS.txt)"

release_json="$(gh api -X POST "repos/${repo}/releases" \
  -f tag_name="${tag}" \
  -f name="AXIOM ${tag}" \
  -f target_commitish="${sha}" \
  -F draft=true \
  -F prerelease="${expect_prerelease}" \
  -F generate_release_notes=true)"
release_id="$(jq -r '.id // empty' <<<"${release_json}")"
if ! [[ "${release_id}" =~ ^[0-9]+$ ]]; then
  echo "error: could not resolve draft release id: ${release_json}" >&2
  exit 1
fi
upload_url="$(jq -r '.upload_url // empty' <<<"${release_json}")"
upload_base="${upload_url%%\{*}"
if [ "${upload_base}" != "https://uploads.github.com/repos/${repo}/releases/${release_id}/assets" ]; then
  echo "error: unexpected upload_url '${upload_url}' for release ${release_id}" >&2
  exit 1
fi

upload_asset() {
  local name="$1" path="$2" mime="$3" size="$4"
  curl -fsS --retry 3 --retry-delay 2 --retry-connrefused \
    --connect-timeout 30 --max-time 300 \
    -X POST \
    -H "Authorization: Bearer ${token}" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    -H "Content-Type: ${mime}" \
    -H "Content-Length: ${size}" \
    --data-binary "@${path}" \
    "${upload_base}?name=${name}" >/dev/null
}

upload_asset "${archive}" "dist/${archive}" "application/gzip" "${archive_size}"
upload_asset "SHA256SUMS.txt" "dist/SHA256SUMS.txt" "text/plain" "${sums_size}"

draft_json="$(gh api "repos/${repo}/releases/${release_id}")"
test "$(jq -r '.draft' <<<"${draft_json}")" = "true"
test "$(jq -r '.id' <<<"${draft_json}")" = "${release_id}"
if [ "$(jq -r '.assets | length' <<<"${draft_json}")" -ne 2 ]; then
  echo "error: expected exactly 2 draft assets, got: $(jq -c '.assets' <<<"${draft_json}")" >&2
  exit 1
fi
grep -qxF "${archive}" <<<"$(jq -r '.assets[].name' <<<"${draft_json}")"
grep -qxF "SHA256SUMS.txt" <<<"$(jq -r '.assets[].name' <<<"${draft_json}")"

check_asset_ready() {
  local name="$1" expected_size="$2" state actual_size
  state="$(jq -r --arg name "${name}" '.assets[]? | select(.name == $name) | .state // empty' <<<"${draft_json}")"
  actual_size="$(jq -r --arg name "${name}" '.assets[]? | select(.name == $name) | .size // empty' <<<"${draft_json}")"
  if [ "${state}" != "uploaded" ] || [ "${actual_size}" != "${expected_size}" ]; then
    echo "error: asset '${name}' not ready: state='${state}' size='${actual_size}' expected_size='${expected_size}'" >&2
    exit 1
  fi
}
check_asset_ready "${archive}" "${archive_size}"
check_asset_ready "SHA256SUMS.txt" "${sums_size}"

gh api -X PATCH "repos/${repo}/releases/${release_id}" -F draft=false >/dev/null
published_json="$(gh api "repos/${repo}/releases/${release_id}")"
echo "${published_json}" | jq '{tag:.tag_name,draft:.draft,prerelease:.prerelease,assets:[.assets[].name]}'
test "$(jq -r '.draft' <<<"${published_json}")" = "false"
test "$(jq -r '.tag_name' <<<"${published_json}")" = "${tag}"
test "$(jq -r '.prerelease' <<<"${published_json}")" = "${expect_prerelease}"
test "$(jq -r '.assets | length' <<<"${published_json}")" -eq 2
