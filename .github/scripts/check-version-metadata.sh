#!/usr/bin/env bash
# Shared version metadata check used by CI and the release workflow.
# Prints the validated core version (X.Y.Z) on stdout.
set -euo pipefail

pkg_version="$(sed -nE 's/^[[:space:]]*version: "([^"]+)"[[:space:]]*$/\1/p' package.blood)"
cli_version="$(sed -nE 's/^pub const AXIOM_VERSION: str = "([^"]+)"$/\1/p' cli/args.blood)"
semver_core_re='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'

if [ -z "${pkg_version}" ] || [ "$(printf '%s\n' "${pkg_version}" | wc -l)" -ne 1 ]; then
  echo "error: package.blood must declare exactly one version" >&2
  exit 1
fi
if [ -z "${cli_version}" ] || [ "$(printf '%s\n' "${cli_version}" | wc -l)" -ne 1 ]; then
  echo "error: cli/args.blood must declare exactly one AXIOM_VERSION" >&2
  exit 1
fi
if [[ ! "${pkg_version}" =~ ${semver_core_re} ]]; then
  echo "error: package version '${pkg_version}' is not X.Y.Z" >&2
  exit 1
fi
if [ "${pkg_version}" != "${cli_version}" ]; then
  echo "error: package version '${pkg_version}' != AXIOM_VERSION '${cli_version}'" >&2
  exit 1
fi

python3 - "${pkg_version}" <<'PY'
import sys
from pathlib import Path

version = sys.argv[1]
lines = Path("CHANGELOG.md").read_text(encoding="utf-8").splitlines()
marker = f"## [{version}]"
if not any(line == marker or line.startswith(marker + " ") for line in lines):
    raise SystemExit(f"error: CHANGELOG.md has no '{marker}' section")
PY

echo "${pkg_version}"
