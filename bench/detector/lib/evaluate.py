#!/usr/bin/env python3
"""Run the four methods over the manifest WITHOUT reading sealed truth; freeze results."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from .common import (
    load_json,
    offline_env,
    run_capture,
    sha256_file,
    write_json,
    write_text,
)
from .methods import (
    comparison_key,
    run_axiom_variant,
    run_behave,
    run_naive,
)
from .setup_env import (
    DEFAULT_SEALED,
    DEFAULT_WORKSPACE,
    PRODUCT_DIR,
    adapter_for,
    load_config,
)

METHOD_ORDER = ["axiom_current", "axiom_ideas", "naive_script", "behave"]


def resolve_in_workspace(workspace: Path, rel: str) -> Path:
    p = (workspace / rel).resolve()
    w = workspace.resolve()
    if p != w and w not in p.parents:
        raise ValueError(f"path escapes workspace: {rel}")
    return p


def prepare_behave_specs(workspace: Path, manifest: dict) -> None:
    behave_bin = resolve_in_workspace(workspace, manifest["behave"]["binary"])
    max_cases = str(manifest["budget"]["max_cases"])
    for rid, repo in manifest["repos"].items():
        root = workspace / "behave_specs" / rid
        record = root / "record"
        if root.exists():
            shutil.rmtree(root)
        record.mkdir(parents=True)
        name = repo["binary_name"]
        orig_src = resolve_in_workspace(workspace, repo["original_bin"])
        target = record / name
        shutil.copy2(orig_src, target)
        target.chmod(target.stat().st_mode | stat.S_IXUSR)
        rc, out, err, _ = run_capture(
            [str(behave_bin), "probe", f"./{name}", "--max", max_cases],
            cwd=record,
            timeout=300,
            env=offline_env(),
        )
        spec_dir = record / f"behave-{name}"
        if rc != 0 or not spec_dir.is_dir():
            raise RuntimeError(
                f"behave probe failed for {rid}: rc={rc} out={out[-300:]!r} err={err[-300:]!r}"
            )


def evaluate_task(task: tuple[dict, str], *, workspace: Path, manifest: dict, seeds: dict, eval_root: Path) -> dict:
    change, method = task
    repo_entry = manifest["repos"][change["repo"]]
    comp_key = comparison_key(change, repo_entry, manifest["budget"])
    try:
        if method in ("axiom_current", "axiom_ideas"):
            variant = "current" if method == "axiom_current" else "ideas"
            repo_dir = workspace / "repos" / change["repo"]
            adapter = adapter_for(change["repo"], str(repo_dir))
            res = run_axiom_variant(
                variant,
                change=change,
                manifest=manifest,
                workspace=workspace,
                seed=seeds[change["repo"]],
                adapter=adapter,
                eval_root=eval_root,
                comp_key=comp_key,
            )
        elif method == "naive_script":
            res = run_naive(change=change, manifest=manifest, workspace=workspace, comp_key=comp_key)
        elif method == "behave":
            res = run_behave(change=change, manifest=manifest, workspace=workspace, comp_key=comp_key, eval_root=eval_root)
        else:
            raise ValueError(method)
    except Exception as exc:
        res = {
            "method": method,
            "change_id": change["id"],
            "comparison_key": comp_key,
            "detected": None,
            "status": "error",
            "error_text": f"{type(exc).__name__}: {exc}",
        }
    res.setdefault("method", method)
    res.setdefault("change_id", change["id"])
    res.setdefault("comparison_key", comp_key)
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--methods", default=",".join(METHOD_ORDER))
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    manifest_path = workspace / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("missing manifest.json; run generate first")
    manifest = load_json(manifest_path)
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in METHOD_ORDER:
            raise ValueError(f"unknown method: {m}")

    eval_root = workspace / "eval"
    if eval_root.exists():
        shutil.rmtree(eval_root)
    eval_root.mkdir(parents=True)

    seeds = {}
    for rid, repo in manifest["repos"].items():
        seed_path = resolve_in_workspace(workspace, repo["seed_file"])
        seeds[rid] = load_json(seed_path)

    if "behave" in methods:
        prepare_behave_specs(workspace, manifest)

    # validate all change paths before starting
    for change in manifest["changes"]:
        for key in ("original_bin", "changed_bin", "diff_file"):
            p = resolve_in_workspace(workspace, change[key])
            if not p.is_file():
                raise RuntimeError(f"missing change file: {change['id']} {key}={change[key]}")
        if sha256_file(resolve_in_workspace(workspace, change["changed_bin"])) != change["changed_sha256"]:
            raise RuntimeError(f"changed binary hash mismatch: {change['id']}")
    for rid, repo in manifest["repos"].items():
        if sha256_file(resolve_in_workspace(workspace, repo["seed_file"])) != repo["seed_sha256"]:
            raise RuntimeError(f"seed hash mismatch: {rid}")

    tasks = [(change, method) for change in manifest["changes"] for method in methods]
    results: list[dict] = []
    with cf.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(evaluate_task, t, workspace=workspace, manifest=manifest, seeds=seeds, eval_root=eval_root) for t in tasks]
        for fut in futs:
            results.append(fut.result())
    method_pos = {m: i for i, m in enumerate(METHOD_ORDER)}
    results.sort(key=lambda r: (r["change_id"], method_pos.get(r["method"], 99)))

    frozen = {
        "format": "axiom-detector-bench-results/1",
        "bench_version": manifest["bench_version"],
        "manifest_sha256": sha256_file(manifest_path),
        "methods": methods,
        "results": results,
    }
    results_path = workspace / "results.json"
    write_json(results_path, frozen)
    results_sha = sha256_file(results_path)
    write_text(workspace / "results.sha256", f"{results_sha}  results.json\n")
    print(f"frozen {len(results)} results; results sha256={results_sha}")
    for m in methods:
        rows = [r for r in results if r["method"] == m]
        det = sum(1 for r in rows if r.get("detected") is True)
        err = sum(1 for r in rows if r.get("detected") is None)
        secs = sum(float(r.get("seconds", 0) or 0) for r in rows)
        print(f"  {m}: detected={det}/{len(rows)} no_verdict={err} total_seconds={secs:.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
