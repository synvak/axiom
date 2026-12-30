"""Automatic change generation: source mutations, test-green filter, sealed truth."""
from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .common import (
    count_lines,
    load_json,
    offline_env,
    run_capture,
    sha256_file,
    sha256_text,
    write_json,
    write_text,
)
from .oracle import find_witness

TEST_RUN_TIMEOUT = 180.0
BUILD_TIMEOUT = 120.0


def load_candidates(gomutate_bin: str, repo_dir: str) -> list[dict]:
    rc, out, err, _ = run_capture([gomutate_bin, repo_dir], timeout=60)
    if rc != 0:
        raise RuntimeError(f"gomutate failed: {err.decode('utf-8', 'replace')[-400:]}")
    import json
    return json.loads(out.decode("utf-8"))


def deterministic_order(candidates: list[dict], seed: Any) -> list[dict]:
    return sorted(
        candidates,
        key=lambda c: sha256_text(f"{seed}:{c['index']}:{c['file']}:{c['kind']}:{c['start']}"),
    )


def classify_test_output(rc: int, out: str) -> str:
    if rc == 0:
        return "green"
    if rc == 124 or "[bench timeout]" in out:
        return "timeout"
    if re.search(r"(?m)^\s*--- FAIL", out) or "panic:" in out:
        return "test_red"
    if "[build failed]" in out or "[setup failed]" in out:
        return "compile_error"
    if re.search(r"\.go:\d+:\d+:", out) or "syntax error" in out or "build constraints" in out or "is not in std" in out:
        return "compile_error"
    if re.search(r"(?m)^FAIL\b", out):
        return "test_red"
    return "compile_error"


def apply_candidate(repo_copy: Path, cand: dict) -> tuple[Path, bytes]:
    target = repo_copy / cand["file"]
    original = target.read_bytes()
    patched = original[: cand["start"]] + cand["new"].encode("utf-8") + original[cand["end"]:]
    target.write_bytes(patched)
    return target, original


def revert_file(target: Path, original: bytes) -> None:
    target.write_bytes(original)


def make_unified_diff(rel_path: str, old_text: str, new_text: str) -> str:
    diff = difflib.unified_diff(
        old_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile=f"a/{rel_path}",
        tofile=f"b/{rel_path}",
        n=3,
    )
    return "".join(diff)


def run_repo_tests(repo_copy: Path, test_cmd: list[str], timeout: float = TEST_RUN_TIMEOUT) -> tuple[str, str]:
    rc, out, err, _ = run_capture(test_cmd, cwd=repo_copy, timeout=timeout, env=offline_env())
    text = (out + err).decode("utf-8", "replace")
    return classify_test_output(rc, text), text


def build_subject(adapter: Any, repo_copy: Path, out_path: str) -> None:
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    adapter.build(str(repo_copy), out_path, env=offline_env())


def prepare_workers(repo_dir: str, work_root: Path, count: int) -> list[Path]:
    work_root.mkdir(parents=True, exist_ok=True)
    workers: list[Path] = []
    for i in range(count):
        dest = work_root / f"w{i}"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(repo_dir, dest, ignore=shutil.ignore_patterns(".git", "_benchmarks"))
        workers.append(dest)
    return workers


def record_candidate_outcome(stats: dict, discards: list[dict], result: dict) -> bool:
    """Update generation counters for a non-green candidate; returns True if discarded."""
    if result.get("green"):
        return False
    c = result["candidate"]
    st = result["status"]
    key = st if st in ("test_red", "compile_error", "timeout") else "other_error"
    stats[key] = stats.get(key, 0) + 1
    discards.append({
        "candidate_index": c["index"],
        "file": c["file"],
        "line": c["line"],
        "kind": c["kind"],
        "status": st,
        "output_tail": result.get("output_tail", "")[-200:],
    })
    return True


def evaluate_candidate_in_worker(
    worker_copy: Path,
    adapter: Any,
    cand: dict,
    pending_bin: Path,
    *,
    original_bin: str | None = None,
    stable_probes: list[dict] | None = None,
    oracle_timeout: float = 2.0,
    test_timeout: float = TEST_RUN_TIMEOUT,
) -> dict:
    """Apply one mutation, run repo tests, and on green build + probe with the oracle."""
    target, original = apply_candidate(worker_copy, cand)
    try:
        status, output = run_repo_tests(worker_copy, adapter.test_cmd, timeout=test_timeout)
        result: dict[str, Any] = {
            "candidate": cand,
            "status": status,
            "output_tail": output[-400:],
            "green": status == "green",
        }
        if status == "green":
            old_text = original.decode("utf-8", "replace")
            new_bytes = target.read_bytes()
            new_text = new_bytes.decode("utf-8", "replace")
            result["diff"] = make_unified_diff(cand["file"], old_text, new_text)
            result["binary"] = str(pending_bin)
            try:
                build_subject(adapter, worker_copy, str(pending_bin))
            except Exception as exc:
                # Tests passed but the measured binary failed to build: discard honestly.
                result["green"] = False
                result["status"] = "build_error"
                result["output_tail"] = f"{type(exc).__name__}: {exc}"[-400:]
                return result
            result["binary_sha256"] = sha256_file(pending_bin)
            if original_bin is not None and stable_probes is not None:
                result["witness"] = find_witness(original_bin, str(pending_bin), stable_probes, timeout=oracle_timeout)
        return result
    finally:
        revert_file(target, original)


def probe_green_results(
    results: list[dict],
    original_bin: str,
    stable_probes: list[dict],
) -> None:
    """Attach oracle witness (or None) to each green candidate result."""
    for r in results:
        if not r.get("green"):
            continue
        witness = find_witness(original_bin, r["binary"], stable_probes)
        r["witness"] = witness


def neutral_file_list(adapter: Any, repo_dir: str) -> list[str]:
    if getattr(adapter, "neutral_files", None):
        return list(adapter.neutral_files)
    root = Path(repo_dir)
    preferred = []
    for rel in ("cmd/minify/main.go", "main.go"):
        if (root / rel).is_file():
            preferred.append(rel)
    return preferred[:1] or sorted(str(p.relative_to(root)) for p in root.rglob("*.go") if not p.name.endswith("_test.go"))[:1]


def neutral_template(repo_id: str, idx: int) -> tuple[str, str]:
    """Return (operator, added_text) for a semantics-preserving source edit."""
    if idx == 0:
        return "append-line-comment", f"\n// detector-bench neutral comment {repo_id}-{idx}: documentation only\n"
    if idx == 1:
        return "append-block-comment", f"\n/* detector-bench neutral block comment {repo_id}-{idx} */\n"
    if idx == 2:
        return "append-unused-const", f'\nconst _detectorBenchNeutralConst{idx} = "{repo_id}-neutral-{idx}"\n'
    if idx == 3:
        return "append-unused-var", f"\nvar _detectorBenchNeutralVar{idx} = 42\n"
    return "append-unused-func", f"\nfunc _detectorBenchNeutralFunc{idx}() int {{ return {idx} }}\n"


def build_neutral_changes(
    adapter: Any,
    repo_dir: str,
    original_bin: str,
    stable_probes: list[dict],
    worker_copy: Path,
    pending_bins_root: Path,
    count: int,
    test_timeout: float = TEST_RUN_TIMEOUT,
) -> tuple[list[dict], list[dict]]:
    """Create `count` semantics-preserving changes; returns (accepted, discards)."""
    accepted: list[dict] = []
    discards: list[dict] = []
    files = neutral_file_list(adapter, repo_dir)
    if not files:
        raise RuntimeError(f"no neutral file found for {adapter.id}")
    for idx in range(count):
        rel = files[idx % len(files)]
        operator, addition = neutral_template(adapter.id, idx)
        target = worker_copy / rel
        original = target.read_bytes()
        old_text = original.decode("utf-8", "replace")
        if not old_text.endswith("\n"):
            old_text += "\n"
        new_text = old_text + addition
        target.write_text(new_text, encoding="utf-8")
        try:
            status, output = run_repo_tests(worker_copy, adapter.test_cmd, timeout=test_timeout)
            if status != "green":
                discards.append({
                    "source": "neutral-template",
                    "operator": operator,
                    "file": rel,
                    "status": status,
                    "output_tail": output[-400:],
                })
                continue
            pending = pending_bins_root / f"neutral-{idx}" / adapter.binary_name
            build_subject(adapter, worker_copy, str(pending))
            witness = find_witness(original_bin, str(pending), stable_probes)
            if witness is not None:
                discards.append({
                    "source": "neutral-template",
                    "operator": operator,
                    "file": rel,
                    "status": "oracle_diff_unexpected",
                    "output_tail": "",
                })
                continue
            accepted.append({
                "source": "neutral-safe",
                "operator": operator,
                "file": rel,
                "old": "",
                "new": addition,
                "diff": make_unified_diff(rel, old_text, new_text),
                "binary": str(pending),
                "binary_sha256": sha256_file(pending),
                "witness": None,
            })
        finally:
            target.write_bytes(original)
    return accepted, discards


def adapter_line_count(adapter: Any, files: list[Path]) -> int:
    return sum(count_lines(p) for p in files if p.exists())
