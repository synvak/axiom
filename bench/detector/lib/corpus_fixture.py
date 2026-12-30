#!/usr/bin/env python3
"""Materialize a deterministic tests/docs corpus for the 0.2.6 corpus method.

The benchmark domain is the adapter wrapper object ``{"args": ..., "stdin": ...}``.
Pinned repositories keep their real examples as raw testdata/test-corpus files
(JSON, Gron, CSS, HTML, ...), so this helper wraps each real example from the
frozen adapter seed in that schema, preserving its repository-relative origin
under ``tests/`` (or ``docs/`` when an exact documented value exists). Values
that do not match a pinned repository file are synthetic adapter samples and are
not materialized. The resulting tree is deterministic and is passed to AXIOM
with ``--corpus`` by ``lib.evaluate --methods ...,axiom_corpus``.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .common import load_json, sha256_json, sha256_tree
from .setup_env import DEFAULT_WORKSPACE, PRODUCT_DIR

MAX_CORPUS_SOURCE_BYTES = 1_048_576


def _classify(rel: str) -> str | None:
    lower = rel.lower()
    base = lower.rsplit("/", 1)[-1]
    if (
        "_test." in base
        or ".test." in base
        or base.startswith("test_")
        or "_spec." in base
        or ".spec." in base
    ):
        return "test"
    segs = lower.split("/")
    if any(s in {"test", "tests", "testdata", "spec", "specs", "__tests__"} for s in segs):
        return "test"
    if any(s in {"doc", "docs", "documentation"} for s in segs):
        return "doc"
    if base.endswith((".md", ".mkd", ".markdown", ".rst", ".txt", ".adoc")):
        return "doc"
    if base.startswith(("readme", "changelog", "contributing")):
        return "doc"
    return None


def _repo_text_index(repo_dir: Path) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for path in sorted(repo_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(repo_dir).as_posix()
        if ".git/" in rel or "/.git/" in rel:
            continue
        if path.stat().st_size > MAX_CORPUS_SOURCE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        index.setdefault(text, []).append(rel)
    return index


def materialize_repo(workspace: Path, repo_id: str, out_root: Path) -> dict:
    seed = load_json(workspace / "seed" / f"{repo_id}.json")
    repo_dir = workspace / "repos" / repo_id
    if not repo_dir.is_dir():
        raise RuntimeError(f"missing pinned repository: {repo_dir}")
    index = _repo_text_index(repo_dir)
    repo_out = out_root / repo_id
    if repo_out.exists():
        shutil.rmtree(repo_out)
    repo_out.mkdir(parents=True)

    written: list[dict] = []
    skipped_synthetic = 0
    for seq, ex in enumerate(seed.get("examples", [])):
        stdin = ex.get("stdin", "")
        args = ex.get("args", "")
        matches = index.get(stdin, [])
        classified = [(rel, _classify(rel)) for rel in matches]
        classified = [(rel, kind) for rel, kind in classified if kind in ("test", "doc")]
        if not classified:
            skipped_synthetic += 1
            continue
        for rel, kind in sorted(set(classified)):
            bucket = "tests" if kind == "test" else "docs"
            # Keep paths short enough for the extractor limit (<=200 bytes) while
            # preserving the real repository-relative provenance.
            rel_clean = rel.replace("/", "__")
            target_rel = Path(bucket) / repo_id / f"{seq:03d}_{rel_clean}.json"
            target = repo_out / target_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps({"args": args, "stdin": stdin}, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            written.append({"bucket": bucket, "source": rel, "args": args, "path": target_rel.as_posix()})
    return {
        "repo": repo_id,
        "root": str(repo_out),
        "sha256": sha256_tree([repo_out]),
        "files": len(written),
        "skipped_synthetic_examples": skipped_synthetic,
        "origins": written,
    }


def materialize(workspace: Path, out_root: Path) -> dict:
    w = workspace.expanduser().resolve()
    out = out_root.expanduser().resolve()
    if out == PRODUCT_DIR or PRODUCT_DIR in out.parents:
        raise ValueError(f"corpus output must be outside the product repository: {out}")
    out.mkdir(parents=True, exist_ok=True)
    # Only <out>/<repo>/ trees are passed to AXIOM; keep the summary next to
    # them, outside the extracted corpus roots.
    summary_path = out / "summary.json"
    if summary_path.exists():
        summary_path.unlink()
    repos = []
    for seed_path in sorted((w / "seed").glob("*.json")):
        repos.append(materialize_repo(w, seed_path.stem, out))
    summary = {
        "format": "axiom-bench-corpus-fixture/1",
        "workspace": str(w),
        "root": str(out),
        "repos": repos,
        "sha256": sha256_json([{"repo": r["repo"], "sha256": r["sha256"], "files": r["files"]} for r in repos]),
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--out", default="", help="corpus output directory (default <workspace>/corpus)")
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    out = Path(args.out).expanduser().resolve() if args.out else (workspace / "corpus")
    summary = materialize(workspace, out)
    summary_path = out.parent / "corpus_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for repo in summary["repos"]:
        print(f"{repo['repo']}: files={repo['files']} skipped_synthetic={repo['skipped_synthetic_examples']} sha256={repo['sha256']}")
    print(f"corpus sha256={summary['sha256']} root={summary['root']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
