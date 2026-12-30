#!/usr/bin/env bash
# Regression tests for the CI/release helper scripts using stub gh/git/curl
# binaries. Runs in CI right after checkout, before any network or Blood setup.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

fake="${work}/repo"
mkdir -p "${fake}/.github/scripts" "${fake}/cli" "${fake}/dist" "${work}/bin"
cp "${repo_root}"/.github/scripts/*.sh "${fake}/.github/scripts/"
cp "${repo_root}/.github/scripts/check-dependabot-paths.py" "${fake}/.github/scripts/"
cp "${repo_root}/package.blood" "${repo_root}/CHANGELOG.md" "${fake}/"
cp "${repo_root}/cli/args.blood" "${fake}/cli/"
cd "${fake}"

expected_version="$(sed -nE 's/^[[:space:]]*version: "([^"]+)"[[:space:]]*$/\1/p' package.blood)"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}
pass() {
  echo "ok - $*"
}
check_ok() {
  local name="$1"
  shift
  if ! "$@" >"${work}/stdout" 2>"${work}/stderr"; then
    cat "${work}/stdout" "${work}/stderr" >&2
    fail "${name}: expected success"
  fi
  pass "${name}"
}
check_fail() {
  local name="$1"
  shift
  if "$@" >"${work}/stdout" 2>"${work}/stderr"; then
    cat "${work}/stdout" "${work}/stderr" >&2
    fail "${name}: expected failure"
  fi
  pass "${name}"
}

cat > "${work}/bin/git" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
printf 'git %s\n' "$*" >> "${STUB_LOG}"
case "${1:-}" in
  fetch)
    exit 0
    ;;
  merge-base)
    if [ "${STUB_ANCESTOR:-1}" = "1" ]; then exit 0; else exit 1; fi
    ;;
  ls-remote)
    case "${STUB_TAG_MODE:-annotated}" in
      annotated)
        printf '%s\trefs/tags/%s\n' "${STUB_TAG_OBJECT:-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb}" "${STUB_TAG}"
        printf '%s\trefs/tags/%s^{}\n' "${STUB_RESOLVED:-${GITHUB_SHA}}" "${STUB_TAG}"
        ;;
      light)
        printf '%s\trefs/tags/%s\n' "${STUB_RESOLVED:-${GITHUB_SHA}}" "${STUB_TAG}"
        ;;
      moved)
        printf '%s\trefs/tags/%s\n' "cccccccccccccccccccccccccccccccccccccccc" "${STUB_TAG}"
        printf '%s\trefs/tags/%s^{}\n' "${STUB_MOVED:-dddddddddddddddddddddddddddddddddddddddd}" "${STUB_TAG}"
        ;;
      missing)
        ;;
      *)
        echo "unknown STUB_TAG_MODE" >&2
        exit 98
        ;;
    esac
    ;;
  *)
    echo "unexpected git invocation: $*" >&2
    exit 99
    ;;
esac
STUB

cat > "${work}/bin/gh" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
printf 'gh %s\n' "$*" >> "${STUB_LOG}"
method="GET"
url=""
declare -A fields=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    -X)
      method="$2"
      shift 2
      ;;
    -f|-F)
      fields["${2%%=*}"]="${2#*=}"
      shift 2
      ;;
    -H)
      shift 2
      ;;
    --input)
      shift 2
      ;;
    --paginate)
      shift
      ;;
    *)
      url="$1"
      shift
      ;;
  esac
done

if [[ "${url}" == *"/releases/tags/"* ]]; then
  echo "gh: HTTP 404: Not Found (draft releases are not returned by tag endpoint)" >&2
  exit 1
fi
if [ "${method}" = "GET" ] && [[ "${url}" == "repos/${STUB_REPO}/releases?per_page=100" ]]; then
  cat "${STUB_STATE_DIR}/releases.json"
  exit 0
fi
if [ "${method}" = "POST" ] && [[ "${url}" == "repos/${STUB_REPO}/releases" ]]; then
  tag="${fields[tag_name]:-}"
  pre="${fields[prerelease]:-false}"
  printf '%s\n' "${tag}" > "${STUB_STATE_DIR}/tag"
  printf '%s\n' "${pre}" > "${STUB_STATE_DIR}/prerelease"
  printf '%s\n' "${fields[target_commitish]:-}" > "${STUB_STATE_DIR}/target"
  printf '%s\n' "${fields[draft]:-}" > "${STUB_STATE_DIR}/created_draft"
  touch "${STUB_STATE_DIR}/created"
  if [ "${STUB_UPLOAD_URL_OVERRIDE+x}" = "x" ]; then
    upload_url="${STUB_UPLOAD_URL_OVERRIDE}"
  else
    upload_url="https://uploads.github.com/repos/${STUB_REPO}/releases/${STUB_RELEASE_ID}/assets{?name,label}"
  fi
  printf '{"id":%s,"tag_name":"%s","draft":true,"prerelease":%s,"assets":[],"upload_url":"%s"}\n' \
    "${STUB_RELEASE_ID}" "${tag}" "${pre}" "${upload_url}"
  exit 0
fi
if [[ "${url}" == "repos/${STUB_REPO}/releases/${STUB_RELEASE_ID}" ]]; then
  if [ "${method}" = "PATCH" ]; then
    if [ "${fields[draft]:-}" = "false" ]; then touch "${STUB_STATE_DIR}/published"; fi
    printf '{}\n'
    exit 0
  fi
  if [ "${method}" = "GET" ]; then
    tag="$(cat "${STUB_STATE_DIR}/tag")"
    pre="$(cat "${STUB_STATE_DIR}/prerelease")"
    draft="true"
    [ -f "${STUB_STATE_DIR}/published" ] && draft="false"
    assets_json="[]"
    if [ -s "${STUB_STATE_DIR}/assets.txt" ]; then
      assets_json="$(jq -R -s 'split("\n") | map(select(length > 0) | split(" ") | {name: .[0], size: (.[1] | tonumber), state: .[2]})' "${STUB_STATE_DIR}/assets.txt")"
    fi
    if [ "${STUB_EXTRA_ASSET:-}" = "1" ]; then
      assets_json="$(jq '. + [{"name":"extra.txt","size":1,"state":"uploaded"}]' <<<"${assets_json}")"
    fi
    printf '{"id":%s,"tag_name":"%s","draft":%s,"prerelease":%s,"assets":%s}\n' \
      "${STUB_RELEASE_ID}" "${tag}" "${draft}" "${pre}" "${assets_json}"
    exit 0
  fi
fi
echo "unexpected gh invocation: method=${method} url=${url}" >&2
exit 99
STUB

cat > "${work}/bin/curl" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
printf 'curl %s\n' "$*" >> "${STUB_LOG}"
method=""
url=""
data=""
auth=""
accept=""
content_type=""
api_version=""
content_length=""
retry=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -X)
      method="$2"
      shift 2
      ;;
    --data-binary)
      data="$2"
      shift 2
      ;;
    --retry)
      retry="$2"
      shift 2
      ;;
    --retry-delay|--connect-timeout|--max-time)
      shift 2
      ;;
    -H)
      case "$2" in
        "Authorization: Bearer "*) auth="${2#Authorization: Bearer }" ;;
        "Accept: "*) accept="${2#Accept: }" ;;
        "Content-Type: "*) content_type="${2#Content-Type: }" ;;
        "X-GitHub-Api-Version: "*) api_version="${2#X-GitHub-Api-Version: }" ;;
        "Content-Length: "*) content_length="${2#Content-Length: }" ;;
      esac
      shift 2
      ;;
    -fsS|--retry-connrefused)
      shift
      ;;
    *)
      url="$1"
      shift
      ;;
  esac
done
[ "${method}" = "POST" ] || { echo "unexpected curl method: ${method}" >&2; exit 98; }
[ "${auth}" = "${GH_TOKEN}" ] || { echo "missing/incorrect Authorization header" >&2; exit 97; }
[ "${accept}" = "application/vnd.github+json" ] || { echo "missing Accept header" >&2; exit 96; }
[ "${api_version}" = "2022-11-28" ] || { echo "missing X-GitHub-Api-Version header" >&2; exit 95; }
[ "${retry}" = "3" ] || { echo "missing --retry 3" >&2; exit 94; }
case "${url}" in
  "https://uploads.github.com/repos/${STUB_REPO}/releases/${STUB_RELEASE_ID}/assets?name="*)
    name="${url##*name=}"
    ;;
  *)
    echo "unexpected curl url: ${url}" >&2
    exit 93
    ;;
esac
case "${data}" in
  @*)
    path="${data#@}"
    ;;
  *)
    echo "missing --data-binary @file" >&2
    exit 92
    ;;
esac
[ -f "${path}" ] || { echo "missing upload file ${path}" >&2; exit 91; }
actual_size="$(stat -c%s "${path}")"
[ "${content_length}" = "${actual_size}" ] || { echo "Content-Length ${content_length} != ${actual_size}" >&2; exit 90; }
case "${content_type}" in
  application/gzip|text/plain) ;;
  *)
    echo "unexpected Content-Type: ${content_type}" >&2
    exit 89
    ;;
esac
if [ "${STUB_FAIL_UPLOAD:-}" = "${name}" ]; then
  echo "simulated upload failure for ${name}" >&2
  exit 22
fi
state="${STUB_FORCE_ASSET_STATE:-uploaded}"
stored_size="${actual_size}"
if [ "${STUB_WRONG_SIZE_NAME:-}" = "${name}" ]; then
  stored_size="$((actual_size - 1))"
fi
printf '%s %s %s\n' "${name}" "${stored_size}" "${state}" >> "${STUB_STATE_DIR}/assets.txt"
printf '{"id":%s,"name":"%s"}\n' "$((100 + $(wc -l < "${STUB_STATE_DIR}/assets.txt")))" "${name}"
STUB
chmod +x "${work}/bin/git" "${work}/bin/gh" "${work}/bin/curl"

export PATH="${work}/bin:${PATH}"
export STUB_STATE_DIR="${work}/state"
export STUB_LOG="${work}/calls.log"
export STUB_REPO="synvak/axiom"
export STUB_RELEASE_ID="123"
export GITHUB_REPOSITORY="synvak/axiom"
export GITHUB_SHA="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
export GH_TOKEN="test-token"

reset_stub() {
  rm -rf "${STUB_STATE_DIR}"
  mkdir -p "${STUB_STATE_DIR}"
  printf '[]\n' > "${STUB_STATE_DIR}/releases.json"
  : > "${STUB_LOG}"
  export TAG="v${expected_version}"
  export STUB_ANCESTOR="1"
  export STUB_TAG_MODE="annotated"
  export STUB_RESOLVED="${GITHUB_SHA}"
  unset STUB_FAIL_UPLOAD STUB_MOVED STUB_TAG_OBJECT STUB_FORCE_ASSET_STATE STUB_WRONG_SIZE_NAME STUB_EXTRA_ASSET STUB_UPLOAD_URL_OVERRIDE || true
}

make_dist() {
  rm -rf dist
  mkdir -p dist
  printf 'archive-%s\n' "${TAG}" > "dist/axiom-${TAG}-linux-x86_64.tar.gz"
  printf 'sums-%s\n' "${TAG}" > dist/SHA256SUMS.txt
}

expected_prerelease_flag() {
  if [[ "${TAG}" == *-* || "${TAG}" == v0.* ]]; then
    echo "true"
  else
    echo "false"
  fi
}

validate_script() {
  GITHUB_REF_NAME="${TAG}" STUB_TAG="${TAG}" bash .github/scripts/validate-release-tag.sh
}
publish_script() {
  GITHUB_REF_NAME="${TAG}" STUB_TAG="${TAG}" bash .github/scripts/publish-release.sh
}
preflight_script() {
  GITHUB_REF_NAME="${TAG}" STUB_TAG="${TAG}" bash .github/scripts/publish-release.sh --preflight
}
preflight_extra_args_script() {
  GITHUB_REF_NAME="${TAG}" STUB_TAG="${TAG}" bash .github/scripts/publish-release.sh --preflight extra
}

# --- check-version-metadata.sh ---
out="$(bash .github/scripts/check-version-metadata.sh)"
[ "${out}" = "${expected_version}" ] || fail "version metadata output '${out}' != '${expected_version}'"
pass "version metadata accepts valid metadata (${expected_version})"

cp CHANGELOG.md "${work}/CHANGELOG.orig"
python3 - "${expected_version}" <<'PY'
import pathlib
import sys

version = sys.argv[1]
path = pathlib.Path("CHANGELOG.md")
text = path.read_text(encoding="utf-8")
old = f"## [{version}]"
new = f"## [{version.replace('.', 'X')}]"
if old not in text:
    raise SystemExit("missing changelog marker")
path.write_text(text.replace(old, new, 1), encoding="utf-8")
PY
check_fail "version metadata rejects non-literal changelog match" bash .github/scripts/check-version-metadata.sh
cp "${work}/CHANGELOG.orig" CHANGELOG.md

cp package.blood "${work}/package.orig"
sed -i -E "s/version: \"${expected_version}\"/version: \"0.2\"/" package.blood
check_fail "version metadata rejects non-X.Y.Z package version" bash .github/scripts/check-version-metadata.sh
cp "${work}/package.orig" package.blood

cp cli/args.blood "${work}/args.orig"
sed -i -E 's/AXIOM_VERSION: str = "[^"]+"/AXIOM_VERSION: str = "9.9.9"/' cli/args.blood
check_fail "version metadata rejects package/CLI mismatch" bash .github/scripts/check-version-metadata.sh
cp "${work}/args.orig" cli/args.blood

# --- validate-release-tag.sh ---
reset_stub
check_ok "validate accepts strict SemVer tag on main" validate_script
grep -q "release tag validated: ${TAG} (core ${expected_version})" "${work}/stdout" || fail "missing validation output"

reset_stub
TAG="v${expected_version}-rc.1"
check_ok "validate accepts prerelease tag" validate_script

reset_stub
TAG="v${expected_version}-rc.0"
check_ok "validate accepts numeric prerelease identifier zero" validate_script

reset_stub
TAG="v${expected_version}-01a"
check_ok "validate accepts alphanumeric prerelease identifier with leading zeros" validate_script

reset_stub
TAG="v${expected_version}-rc..1"
check_fail "validate rejects empty prerelease identifier" validate_script

reset_stub
TAG="v${expected_version}-01"
check_fail "validate rejects numeric prerelease identifier with leading zero" validate_script

reset_stub
TAG="v${expected_version}-rc.01"
check_fail "validate rejects dotted numeric prerelease identifier with leading zero" validate_script

reset_stub
TAG="v999.999.999"
check_fail "validate rejects tag/package version mismatch" validate_script

reset_stub
export STUB_ANCESTOR="0"
check_fail "validate rejects commit not reachable from main" validate_script

reset_stub
printf '[]\n[{"id":9,"tag_name":"%s","draft":false}]\n' "${TAG}" > "${STUB_STATE_DIR}/releases.json"
check_fail "validate rejects existing published release across pages" validate_script

# --- publish-release.sh --preflight ---
reset_stub
rm -rf dist
check_ok "preflight succeeds before build without local assets" preflight_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "preflight must not create a draft"
grep -q "publish preflight ok: ${TAG}" "${work}/stdout" || fail "missing preflight confirmation"

reset_stub
printf '[{"id":9,"tag_name":"%s","draft":true}]\n' "${TAG}" > "${STUB_STATE_DIR}/releases.json"
check_fail "preflight refuses existing draft" preflight_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "preflight created a draft"

reset_stub
export STUB_TAG_MODE="moved"
check_fail "preflight refuses tag whose remote commit moved" preflight_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "preflight created a draft after moved tag"

reset_stub
check_fail "publish rejects extra arguments after --preflight" preflight_extra_args_script
[ ! -s "${STUB_LOG}" ] || fail "argument validation must run before any git/gh call"

# --- publish-release.sh full flow ---
reset_stub
make_dist
archive="axiom-${TAG}-linux-x86_64.tar.gz"
check_ok "publish creates draft, uploads with curl by release id and publishes" publish_script
[ -f "${STUB_STATE_DIR}/created" ] || fail "publish did not create draft"
[ -f "${STUB_STATE_DIR}/published" ] || fail "publish did not publish release"
[ "$(cat "${STUB_STATE_DIR}/prerelease")" = "$(expected_prerelease_flag)" ] || fail "unexpected prerelease flag for ${TAG}"
[ "$(cat "${STUB_STATE_DIR}/target")" = "${GITHUB_SHA}" ] || fail "target_commitish must be GITHUB_SHA"
[ "$(wc -l < "${STUB_STATE_DIR}/assets.txt")" -eq 2 ] || fail "expected two uploaded assets"
grep -qF "uploads.github.com/repos/synvak/axiom/releases/123/assets?name=${archive}" "${STUB_LOG}" || fail "archive upload not addressed by release id"
grep -qF "uploads.github.com/repos/synvak/axiom/releases/123/assets?name=SHA256SUMS.txt" "${STUB_LOG}" || fail "checksum upload not addressed by release id"
grep -qF -- "--data-binary @dist/${archive}" "${STUB_LOG}" || fail "archive upload not sent with --data-binary"
grep -qF -- "--data-binary @dist/SHA256SUMS.txt" "${STUB_LOG}" || fail "checksum upload not sent with --data-binary"
grep -qF "Authorization: Bearer test-token" "${STUB_LOG}" || fail "upload missing Authorization header"
grep -qF "Content-Length: $(stat -c%s "dist/${archive}")" "${STUB_LOG}" || fail "upload missing explicit Content-Length"
grep -qF -- "--retry 3" "${STUB_LOG}" || fail "upload missing retries"
grep -qF -- "--connect-timeout 30" "${STUB_LOG}" || fail "upload missing connect timeout"
grep -qF -- "--max-time 300" "${STUB_LOG}" || fail "upload missing max time"
grep -q "gh api -X PATCH repos/synvak/axiom/releases/123 -F draft=false" "${STUB_LOG}" || fail "publish did not PATCH the created release id"
if grep -q "releases/tags/" "${STUB_LOG}"; then
  fail "publish must not use the published-only releases/tags endpoint"
fi

reset_stub
TAG="v1.2.3"
export STUB_TAG_MODE="light"
make_dist
check_ok "publish supports lightweight tags and stable prerelease flag" publish_script
[ "$(cat "${STUB_STATE_DIR}/prerelease")" = "false" ] || fail "v1.2.3 tag must not be prerelease"
[ -f "${STUB_STATE_DIR}/published" ] || fail "lightweight tag was not published"

reset_stub
TAG="v1.2.3-rc.1"
make_dist
check_ok "publish marks X>0 prerelease tag as prerelease" publish_script
[ "$(cat "${STUB_STATE_DIR}/prerelease")" = "true" ] || fail "v1.2.3-rc.1 tag must be prerelease"
[ -f "${STUB_STATE_DIR}/published" ] || fail "v1.2.3-rc.1 tag was not published"

reset_stub
make_dist
export STUB_UPLOAD_URL_OVERRIDE="https://evil.example/releases/123/assets{?name,label}"
check_fail "publish refuses unexpected upload_url" publish_script
[ -f "${STUB_STATE_DIR}/created" ] || fail "upload_url check must happen after draft creation"
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published with unexpected upload_url"
if grep -q "curl " "${STUB_LOG}"; then
  fail "publish uploaded assets to unexpected upload_url"
fi
if grep -q " -X PATCH " "${STUB_LOG}"; then
  fail "publish PATCHed draft after unexpected upload_url"
fi

reset_stub
make_dist
export STUB_UPLOAD_URL_OVERRIDE=""
check_fail "publish refuses empty upload_url" publish_script
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published with empty upload_url"
if grep -q "curl " "${STUB_LOG}"; then
  fail "publish uploaded assets with empty upload_url"
fi

reset_stub
make_dist
printf '[]\n[{"id":9,"tag_name":"%s","draft":true}]\n' "${TAG}" > "${STUB_STATE_DIR}/releases.json"
check_fail "publish refuses existing draft (including second page)" publish_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "publish created duplicate draft"
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published duplicate"

reset_stub
make_dist
export STUB_TAG_MODE="moved"
check_fail "publish refuses tag whose remote commit moved" publish_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "publish created draft after tag moved"

reset_stub
make_dist
archive="axiom-${TAG}-linux-x86_64.tar.gz"
export STUB_FORCE_ASSET_STATE="starter"
check_fail "publish refuses draft asset not in uploaded state" publish_script
[ -f "${STUB_STATE_DIR}/created" ] || fail "asset-state failure occurred before draft creation"
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published asset in starter state"
if grep -q " -X PATCH " "${STUB_LOG}"; then
  fail "publish PATCHed draft with asset in starter state"
fi

reset_stub
make_dist
archive="axiom-${TAG}-linux-x86_64.tar.gz"
export STUB_WRONG_SIZE_NAME="${archive}"
check_fail "publish refuses draft asset with wrong size" publish_script
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published asset with wrong size"
if grep -q " -X PATCH " "${STUB_LOG}"; then
  fail "publish PATCHed draft with wrong asset size"
fi

reset_stub
make_dist
export STUB_EXTRA_ASSET="1"
check_fail "publish refuses draft with unexpected extra asset" publish_script
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "publish published draft with extra asset"
if grep -q " -X PATCH " "${STUB_LOG}"; then
  fail "publish PATCHed draft with extra asset"
fi

reset_stub
make_dist
export STUB_FAIL_UPLOAD="axiom-${TAG}-linux-x86_64.tar.gz"
check_fail "publish fails when an asset upload fails" publish_script
[ -f "${STUB_STATE_DIR}/created" ] || fail "upload failure occurred before draft creation"
[ ! -f "${STUB_STATE_DIR}/published" ] || fail "failed upload must leave the draft unpublished"
if grep -q " -X PATCH " "${STUB_LOG}"; then
  fail "failed upload must not publish the draft"
fi

reset_stub
rm -rf dist
check_fail "publish refuses missing local assets" publish_script
[ ! -f "${STUB_STATE_DIR}/created" ] || fail "publish created draft without local assets"

check_ok "PR title accepts conventional commit with scope" env PR_TITLE="fix(bench): close review finding" bash .github/scripts/check-pr-title.sh
check_ok "PR title accepts conventional commit without scope" env PR_TITLE="docs: update roadmap" bash .github/scripts/check-pr-title.sh
check_ok "PR title accepts breaking-change marker" env PR_TITLE="feat(api)!: rename command" bash .github/scripts/check-pr-title.sh
check_fail "PR title rejects whitespace-only summary" env PR_TITLE="fix:   " bash .github/scripts/check-pr-title.sh
check_fail "PR title rejects missing type" env PR_TITLE="update docs" bash .github/scripts/check-pr-title.sh
check_fail "PR title rejects missing summary" env PR_TITLE="fix:" bash .github/scripts/check-pr-title.sh
check_fail "PR title rejects uppercase type" env PR_TITLE="Fix: uppercase" bash .github/scripts/check-pr-title.sh
check_fail "PR title rejects missing space after colon" env PR_TITLE="fix:no-space" bash .github/scripts/check-pr-title.sh
if ! grep -Eq 'types:.*edited' "${repo_root}/.github/workflows/ci.yml"; then
  fail "ci.yml pull_request trigger must include edited so PR title edits are validated"
fi
pass "ci.yml re-validates PR titles on edited events"

dep="${work}/dependabot"
mkdir -p "${dep}/.github" "${dep}/bench/detector/tools/gomutate"
cat > "${dep}/.github/dependabot.yml" <<'YAML'
version: 2
updates:
  - package-ecosystem: "github-actions"
    directory: "/"
  - package-ecosystem: "gomod"
    directory: "/bench/detector/tools/gomutate"
YAML
touch "${dep}/bench/detector/tools/gomutate/go.mod"
check_ok "dependabot paths exist with manifests" python3 .github/scripts/check-dependabot-paths.py "${dep}"
rm "${dep}/bench/detector/tools/gomutate/go.mod"
check_fail "dependabot paths reject missing manifest" python3 .github/scripts/check-dependabot-paths.py "${dep}"
rm -rf "${dep}/bench"
check_fail "dependabot paths reject missing directory" python3 .github/scripts/check-dependabot-paths.py "${dep}"
check_ok "repository dependabot directories exist" python3 "${repo_root}/.github/scripts/check-dependabot-paths.py" "${repo_root}"

echo "all CI/release script regression tests passed"
