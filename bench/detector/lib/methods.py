"""The four benchmark methods, all evaluated on the same change, corpus and budget."""
from __future__ import annotations

import shutil
import stat
from pathlib import Path
from typing import Any

from .adapters.base import (
    build_fields_schema,
    build_ideas_probes,
    build_payload_schema,
    extract_change_words,
)
from .common import (
    load_json,
    offline_env,
    run_capture,
    sha256_file,
    sha256_json,
    sha256_text,
    write_json,
    write_text,
)

DETECT_STATUSES = {"needs_decision", "violation"}


def comparison_key(change: dict, repo_entry: dict, budget: dict) -> str:
    return sha256_json({
        "change_id": change["id"],
        "repo": change["repo"],
        "original_sha256": change["original_sha256"],
        "changed_sha256": change["changed_sha256"],
        "seed_corpus_sha256": repo_entry["seed_sha256"],
        "budget": budget,
    })


def capture_help(binary: str) -> str:
    rc, out, err, _ = run_capture([binary, "--help"], timeout=5, env=offline_env(), cwd="/tmp")
    return (out + err).decode("utf-8", "replace")


def make_launcher(path: Path, wrapper_py: Path, binary: Path) -> None:
    import sys
    text = f"#!/bin/sh\nexec {sys.executable} {wrapper_py} {binary}\n"
    write_text(path, text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run_axiom_variant(
    variant: str,
    *,
    change: dict,
    manifest: dict,
    workspace: Path,
    seed: dict,
    adapter: Any,
    eval_root: Path,
    comp_key: str,
) -> dict:
    budget = manifest["budget"]
    axiom_bin = str((workspace / manifest["axiom"]["binary"]).resolve())
    wrapper_py = Path(__file__).with_name("wrapper.py").resolve()
    ev_dir = eval_root / variant / change["id"]
    if ev_dir.exists():
        shutil.rmtree(ev_dir)
    (ev_dir / "sandbox").mkdir(parents=True)
    orig_bin = workspace / change["original_bin"]
    changed_bin = workspace / change["changed_bin"]
    launcher_o = ev_dir / "wrap_original"
    launcher_c = ev_dir / "wrap_changed"
    make_launcher(launcher_o, wrapper_py, orig_bin.resolve())
    make_launcher(launcher_c, wrapper_py, changed_bin.resolve())
    catalog = {
        "subjects": [
            {"id": "original", "path": str(launcher_o.resolve())},
            {"id": "changed", "path": str(launcher_c.resolve())},
        ]
    }
    catalog_path = ev_dir / "catalog.json"
    write_json(catalog_path, catalog)

    meta: dict[str, Any] = {"variant": variant}
    if variant == "current":
        schema = build_fields_schema(seed["args_variants"], seed["stdin_samples"])
        meta.update({"schema_kind": "documented-fields", "args_enum": len(seed["args_variants"]), "stdin_enum": len(seed["stdin_samples"])})
    elif variant == "ideas":
        diff_text = (workspace / change["diff_file"]).read_text(encoding="utf-8", errors="replace")
        help_o = capture_help(str(orig_bin))
        help_c = capture_help(str(changed_bin))
        words = extract_change_words(diff_text, help_o, help_c)
        probes = build_ideas_probes(seed, words, max_cases=budget["max_cases"])
        schema = build_payload_schema(probes)
        write_json(ev_dir / "ideas_probes.json", {"change_words": words, "probes": probes})
        meta.update({"schema_kind": "closed-list-ideas", "change_words": len(words), "probes": len(probes)})
    else:
        raise ValueError(variant)
    schema_path = ev_dir / "schema.json"
    write_json(schema_path, schema)
    meta["schema_sha256"] = sha256_file(schema_path)

    # Leave a margin below AXIOM's per-call timeout so a hanging subject is
    # reported as a stable wrapper result instead of racing the runner's kill.
    wrapper_timeout = max(0.1, float(budget["per_call_timeout_s"]) - 0.25)
    env = offline_env({
        "AXIOM_BENCH_SANDBOX": str((ev_dir / "sandbox").resolve()),
        "AXIOM_BENCH_TIMEOUT": str(wrapper_timeout),
    })
    cmd = [
        axiom_bin, "compare",
        "--old", "original", "--new", "changed",
        "--schema", str(schema_path),
        "--catalog", str(catalog_path),
        "--cases", str(budget["max_cases"]),
        "--seed", str(budget["seed"]),
        "--max-invocations", str(budget["axiom_max_invocations"]),
        "--deadline-ms", str(budget["axiom_deadline_ms"]),
        "--format", "json",
    ]
    rc, out, err, elapsed = run_capture(
        cmd, cwd=workspace, timeout=budget["axiom_deadline_ms"] / 1000.0 + 30.0, env=env,
    )
    result: dict[str, Any] = {
        "method": f"axiom_{variant}",
        "change_id": change["id"],
        "comparison_key": comp_key,
        "seconds": round(elapsed, 4),
        "exit": rc,
        "detected": None,
        "status": "error",
        **meta,
    }
    try:
        report = __import__("json").loads(out.decode("utf-8"))
        result.update({
            "status": report.get("status", "unknown"),
            "counts": report.get("counts"),
            "attempts": report.get("attempts"),
            "detected": report.get("status") in DETECT_STATUSES,
            "report_exit": report.get("exit"),
        })
        if result["detected"] is None:
            result["detected"] = rc in (1, 2)
    except Exception as exc:
        result["stderr_tail"] = (err.decode("utf-8", "replace"))[-400:]
        result["parse_error"] = str(exc)
        result["detected"] = None
    return result


def run_naive(*, change: dict, manifest: dict, workspace: Path, comp_key: str) -> dict:
    budget = manifest["budget"]
    script = Path(__file__).with_name("naive_diff.py").resolve()
    seed_path = workspace / manifest["repos"][change["repo"]]["seed_file"]
    cmd = [
        "python3", str(script),
        "--original", str((workspace / change["original_bin"]).resolve()),
        "--changed", str((workspace / change["changed_bin"]).resolve()),
        "--seed-file", str(seed_path.resolve()),
        "--max-cases", str(budget["max_cases"]),
        "--timeout", str(budget["per_call_timeout_s"]),
    ]
    rc, out, err, elapsed = run_capture(cmd, cwd=workspace, timeout=300, env=offline_env())
    result: dict[str, Any] = {
        "method": "naive_script",
        "change_id": change["id"],
        "comparison_key": comp_key,
        "exit": rc,
        "seconds": round(elapsed, 4),
        "detected": None,
        "status": "error",
    }
    try:
        data = __import__("json").loads(out.decode("utf-8"))
        result.update({
            "status": "diff" if data.get("detected") else "same",
            "detected": bool(data.get("detected")),
            "cases_run": data.get("cases_run"),
            "diff_count": data.get("diff_count"),
        })
    except Exception as exc:
        result["stderr_tail"] = err.decode("utf-8", "replace")[-400:]
        result["parse_error"] = str(exc)
    return result


def run_behave(*, change: dict, manifest: dict, workspace: Path, comp_key: str, eval_root: Path) -> dict:
    budget = manifest["budget"]
    behave_bin = str((workspace / manifest["behave"]["binary"]).resolve())
    repo = manifest["repos"][change["repo"]]
    spec_dir = workspace / "behave_specs" / change["repo"] / f"behave-{repo['binary_name']}"
    runner = Path(__file__).with_name("behave_runner.py").resolve()
    run_dir = eval_root / "behave" / change["id"]
    cmd = [
        "python3", str(runner),
        "--behave-bin", behave_bin,
        "--spec-dir", str(spec_dir.resolve()),
        "--changed-bin", str((workspace / change["changed_bin"]).resolve()),
        "--binary-name", repo["binary_name"],
        "--run-dir", str(run_dir.resolve()),
        "--timeout", "120",
    ]
    rc, out, err, elapsed = run_capture(cmd, cwd=workspace, timeout=180, env=offline_env())
    result: dict[str, Any] = {
        "method": "behave",
        "change_id": change["id"],
        "comparison_key": comp_key,
        "exit": rc,
        "seconds": round(elapsed, 4),
        "detected": None,
        "status": "error",
    }
    try:
        data = __import__("json").loads(out.decode("utf-8"))
        result.update({
            "status": data.get("status", "error"),
            "detected": data.get("detected"),
            "pass": data.get("pass"),
            "fail": data.get("fail"),
            "skip": data.get("skip"),
            "error": data.get("error"),
        })
    except Exception as exc:
        result["stderr_tail"] = err.decode("utf-8", "replace")[-400:]
        result["parse_error"] = str(exc)
    return result
