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
    run_capture,
    sha256_file,
    subject_env,
    write_json,
    write_text,
)
from .methods import (
    behave_spec_dir,
    run_axiom_variant,
    run_behave,
    run_naive,
    subject_timeout,
    verified_comparison_key,
)
from .setup_env import (
    DEFAULT_SEALED,
    DEFAULT_WORKSPACE,
    PRODUCT_DIR,
    adapter_for,
    build_subjectwrap,
    load_config,
)

METHOD_ORDER = ["axiom_current", "axiom_ideas", "naive_script", "behave"]
EXTRA_METHODS = ["axiom_corpus", "axiom_change", "axiom_corpus_free"]
ALL_METHODS = METHOD_ORDER + EXTRA_METHODS


def resolve_in_workspace(workspace: Path, rel: str) -> Path:
    p = (workspace / rel).resolve()
    w = workspace.resolve()
    if p != w and w not in p.parents:
        raise ValueError(f"path escapes workspace: {rel}")
    return p


def verify_manifest_hashes(workspace: Path, manifest: dict) -> None:
    """Verify every pinned input/output hash against the files actually on disk."""
    for rid, repo in manifest["repos"].items():
        for rel_key, hash_key in (("seed_file", "seed_sha256"), ("original_bin", "original_sha256")):
            path = resolve_in_workspace(workspace, repo[rel_key])
            if not path.is_file():
                raise RuntimeError(f"missing {rid} {rel_key}: {repo[rel_key]}")
            if sha256_file(path) != repo[hash_key]:
                raise RuntimeError(f"{rid} {rel_key} hash mismatch")
    for tool in ("axiom", "behave"):
        info = manifest[tool]
        path = resolve_in_workspace(workspace, info["binary"])
        if not path.is_file():
            raise RuntimeError(f"missing {tool} binary: {info['binary']}")
        if info.get("sha256") and sha256_file(path) != info["sha256"]:
            raise RuntimeError(f"{tool} binary hash mismatch")
    for change in manifest["changes"]:
        for rel_key, hash_key in (
            ("original_bin", "original_sha256"),
            ("changed_bin", "changed_sha256"),
            ("diff_file", "diff_sha256"),
        ):
            path = resolve_in_workspace(workspace, change[rel_key])
            if not path.is_file():
                raise RuntimeError(f"missing change file: {change['id']} {rel_key}={change[rel_key]}")
            if sha256_file(path) != change[hash_key]:
                raise RuntimeError(f"change hash mismatch: {change['id']} {rel_key}")


def prepare_behave_specs(workspace: Path, manifest: dict) -> None:
    behave_bin = resolve_in_workspace(workspace, manifest["behave"]["binary"])
    max_cases = str(manifest["budget"]["max_cases"])
    timeout_ms = str(max(1, round(subject_timeout(manifest) * 1000)))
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
            [str(behave_bin), "probe", f"./{name}", "--max", max_cases, "--timeout", timeout_ms],
            cwd=record,
            timeout=300,
            env=subject_env(),
        )
        spec_dir = behave_spec_dir(workspace, rid, name)
        if rc != 0 or not spec_dir.is_dir():
            raise RuntimeError(
                f"behave probe failed for {rid}: rc={rc} out={out[-300:]!r} err={err[-300:]!r}"
            )


def evaluate_task(
    task: tuple[dict, str, int],
    *,
    workspace: Path,
    manifest: dict,
    seeds: dict,
    eval_root: Path,
    corpus_root: Path,
    corpus_rounds: int,
    corpus_cases: int,
) -> dict:
    change, method, seed = task
    try:
        comp_key = verified_comparison_key(workspace, manifest, change, seed=seed)
    except Exception as exc:
        return {
            "method": method,
            "change_id": change["id"],
            "seed": seed,
            "comparison_key": "inputs_unverified",
            "detected": None,
            "confirmed": None,
            "status": "error",
            "error_text": f"{type(exc).__name__}: {exc}",
        }
    try:
        if method in ("axiom_current", "axiom_ideas", "axiom_corpus", "axiom_change", "axiom_corpus_free"):
            variant = {
                "axiom_current": "current",
                "axiom_ideas": "ideas",
                "axiom_corpus": "corpus",
                "axiom_change": "change",
                "axiom_corpus_free": "corpus_free",
            }[method]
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
                seed_value=seed,
                corpus_root=corpus_root,
                corpus_rounds=corpus_rounds,
                corpus_cases=corpus_cases,
            )
        elif method == "naive_script":
            res = run_naive(change=change, manifest=manifest, workspace=workspace)
        elif method == "behave":
            res = run_behave(change=change, manifest=manifest, workspace=workspace, eval_root=eval_root)
        else:
            raise ValueError(method)
    except Exception as exc:
        res = {
            "method": method,
            "change_id": change["id"],
            "seed": seed,
            "comparison_key": comp_key,
            "detected": None,
            "confirmed": None,
            "status": "error",
            "error_text": f"{type(exc).__name__}: {exc}",
        }
    res.setdefault("method", method)
    res.setdefault("change_id", change["id"])
    res.setdefault("seed", seed)
    res.setdefault("comparison_key", comp_key)
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--methods", default=",".join(METHOD_ORDER))
    ap.add_argument("--seeds", default="", help="comma-separated AXIOM evaluation seeds; default=official manifest seed")
    ap.add_argument("--corpus-root", default="", help="root with <repo>/ materialized corpus trees for axiom_corpus (default <workspace>/corpus)")
    ap.add_argument("--corpus-rounds", type=int, default=2, help="AXIOM --corpus-rounds for axiom_corpus")
    ap.add_argument("--corpus-cases", type=int, default=64, help="AXIOM --corpus-cases for axiom_corpus")
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    if workspace == PRODUCT_DIR or PRODUCT_DIR in workspace.parents:
        raise ValueError(f"workspace must be outside the product repository: {workspace}")
    manifest_path = workspace / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("missing manifest.json; run generate first")
    manifest = load_json(manifest_path)
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in ALL_METHODS:
            raise ValueError(f"unknown method: {m}")
    corpus_root = Path(args.corpus_root).expanduser().resolve() if args.corpus_root else (workspace / "corpus")
    if any(m in methods for m in ("axiom_corpus", "axiom_change", "axiom_corpus_free")) and not corpus_root.is_dir():
        raise RuntimeError(f"missing corpus root for corpus/change methods: {corpus_root}")

    eval_root = workspace / "eval"
    if eval_root.exists():
        shutil.rmtree(eval_root)
    eval_root.mkdir(parents=True)

    verify_manifest_hashes(workspace, manifest)

    seeds = {}
    for rid, repo in manifest["repos"].items():
        seed_path = resolve_in_workspace(workspace, repo["seed_file"])
        seeds[rid] = load_json(seed_path)

    if "behave" in methods:
        prepare_behave_specs(workspace, manifest)

    official_seed = int(manifest["budget"]["seed"])
    if args.seeds.strip():
        eval_seeds = sorted(dict.fromkeys(int(x.strip()) for x in args.seeds.split(",") if x.strip()))
    else:
        cfg = load_config()
        eval_cfg = cfg.get("evaluation_seeds", [])
        eval_seeds = sorted(dict.fromkeys([official_seed, *[int(x) for x in eval_cfg]]))
    if official_seed not in eval_seeds:
        eval_seeds = sorted([official_seed, *eval_seeds])
    build_subjectwrap(workspace)

    tasks = []
    for change in manifest["changes"]:
        for method in methods:
            seeds_for_method = eval_seeds if method in ("axiom_current", "axiom_ideas", "axiom_corpus", "axiom_change", "axiom_corpus_free") else [official_seed]
            for seed in seeds_for_method:
                tasks.append((change, method, seed))
    results: list[dict] = []
    with cf.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [
            pool.submit(
                evaluate_task,
                t,
                workspace=workspace,
                manifest=manifest,
                seeds=seeds,
                eval_root=eval_root,
                corpus_root=corpus_root,
                corpus_rounds=args.corpus_rounds,
                corpus_cases=args.corpus_cases,
            )
            for t in tasks
        ]
        for fut in futs:
            results.append(fut.result())
    method_pos = {m: i for i, m in enumerate(ALL_METHODS)}
    results.sort(key=lambda r: (r["change_id"], method_pos.get(r["method"], 99), r.get("seed", official_seed)))

    frozen = {
        "format": "axiom-detector-bench-results/1",
        "bench_version": manifest["bench_version"],
        "manifest_sha256": sha256_file(manifest_path),
        "methods": methods,
        "evaluation_seeds": eval_seeds,
        "results": results,
    }
    results_path = workspace / "results.json"
    write_json(results_path, frozen)
    results_sha = sha256_file(results_path)
    write_text(workspace / "results.sha256", f"{results_sha}  results.json\n")
    print(f"frozen {len(results)} results; seeds={eval_seeds}; results sha256={results_sha}")
    for m in methods:
        rows = [r for r in results if r["method"] == m and r.get("seed", official_seed) == official_seed]
        det = sum(1 for r in rows if r.get("confirmed", r.get("detected")) is True)
        official = sum(1 for r in rows if r.get("detected") is True)
        err = sum(1 for r in rows if r.get("confirmed", r.get("detected")) is None)
        secs = sum(float(r.get("seconds", 0) or 0) for r in rows)
        print(f"  {m}: confirmed={det}/{len(rows)} official_detected={official} no_verdict={err} total_seconds={secs:.1f} (seed {official_seed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
