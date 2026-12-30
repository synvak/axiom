#!/usr/bin/env python3
"""Verify every Dependabot update points at an existing directory and manifest.

The repository keeps its Dependabot config intentionally small, so this script
parses only the fields it needs without requiring an external YAML dependency.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MANIFESTS = {
    "gomod": ("go.mod",),
    "npm": ("package.json",),
    "pip": ("requirements.txt", "pyproject.toml"),
    "cargo": ("Cargo.toml",),
    "docker": ("Dockerfile",),
}


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else ".").resolve()
    cfg = root / ".github" / "dependabot.yml"
    if not cfg.is_file():
        print(f"error: missing {cfg.relative_to(root)}", file=sys.stderr)
        return 1
    text = cfg.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^\s*-\s+package-ecosystem:", text)[1:]
    if not blocks:
        print("error: .github/dependabot.yml has no package-ecosystem entries", file=sys.stderr)
        return 1
    errors: list[str] = []
    for raw in blocks:
        lines = raw.splitlines()
        ecosystem = lines[0].strip().strip('"').strip("'")
        dir_match = re.search(r'(?m)^\s*directory:\s*"?([^"\n]+)"?', raw)
        if not dir_match:
            errors.append(f"{ecosystem}: missing directory field")
            continue
        directory = dir_match.group(1).strip().strip("/")
        base = root / directory if directory else root
        if not base.is_dir():
            errors.append(f"{ecosystem}: directory does not exist: /{directory}")
            continue
        for manifest in MANIFESTS.get(ecosystem, ()):
            if (base / manifest).is_file():
                break
        else:
            expected = MANIFESTS.get(ecosystem)
            if expected:
                errors.append(
                    f"{ecosystem}: directory /{directory} has none of {', '.join(expected)}"
                )
    if errors:
        for err in errors:
            print(f"error: {err}", file=sys.stderr)
        return 1
    print(f"ok: {len(blocks)} dependabot update(s) point to existing paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
