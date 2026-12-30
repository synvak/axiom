#!/usr/bin/env python3
"""Generate automatic test-green changes and seal their truth outside the evaluator workspace."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import random
import shutil
import sys
from pathlib import Path

from .common import (
    ensure_sealed_outside_workspace,
    load_json,
    sha256_file,
    sha256_text,
    write_json,
    write_text,
)
from .mutations import (
    build_neutral_changes,
    deterministic_order,
    evaluate_candidate_in_worker,
    load_candidates,
    prepare_workers,
    record_candidate_outcome,
)
from .oracle import stable_probes as filter_stable
from .setup_env import (
    DEFAULT_SEALED,
    DEFAULT_WORKSPACE,
    PRODUCT_DIR,
    adapter_for,
    load_config,
)


def clean_generated(workspace: Path, sealed: Path) -> None:
    bins = workspace / "bins"
    if bins.exists():
        for rid_dir in bins.glob("*/changes"):
            shutil.rmtree(rid_dir, ignore_errors=True)
        for rid_dir in bins.glob("*/pending"):
            shutil.rmtree(rid_dir, ignore_errors=True)
    for d in ("changes", "seed", "generation", "eval", "behave_specs"):
        shutil.rmtree(workspace / d, ignore_errors=True)
    for f in ("manifest.json", "TRUTH_SHA256.txt", "results.json", "results.sha256", "report.json", "report.md"):
        p = workspace / f
        if p.exists():
            p.unlink()
    for d in ("oracle",):
        shutil.rmtree(sealed / d, ignore_errors=True)
    for f in ("truth.json",):
        p = sealed / f
        if p.exists():
            p.unlink()


def generate_repo(
    rid: str,
    cfg: dict,
    workspace: Path,
    sealed: Path,
    setup_info: dict,
    gomutate: str,
) -> tuple[list[dict], list[dict], str, dict]:
    gen_cfg = cfg["generation"]
    oracle_cfg = cfg["oracle"]
    repo_dir = workspace / "repos" / rid
    adapter = adapter_for(rid, str(repo_dir))
    original_bin = workspace / setup_info["repos"][rid]["binary"]
    if not original_bin.is_file():
        raise RuntimeError(f"missing original binary: {original_bin}")

    seed = adapter.extract_seed(str(original_bin))
    seed_path = workspace / "seed" / f"{rid}.json"
    write_json(seed_path, seed)
    seed_sha = sha256_file(seed_path)

    all_probes = adapter.oracle_probes(seed, str(original_bin))
    stable = filter_stable(
        all_probes,
        str(original_bin),
        stability_runs=int(oracle_cfg["stability_runs"]),
        timeout=float(oracle_cfg["timeout_s"]),
    )
    if not stable:
        raise RuntimeError(f"no stable oracle probes for {rid}")
    random.Random(int(oracle_cfg["seed"])).shuffle(stable)
    write_json(sealed / "oracle" / f"{rid}_probes.json", {
        "format": "axiom-detector-bench-oracle/1",
        "repo": rid,
        "seed": oracle_cfg["seed"],
        "all_probes": len(all_probes),
        "stable_probes": len(stable),
        "probes": stable,
    })
    print(f"[{rid}] seed examples={len(seed['examples'])} args={len(seed['args_variants'])} stdin={len(seed['stdin_samples'])}; oracle probes={len(all_probes)} stable={len(stable)}")

    candidates = [c for c in load_candidates(gomutate, str(repo_dir)) if adapter.candidate_allowed(c)]
    ordered = deterministic_order(candidates, f"{gen_cfg['seed']}:{rid}")
    nworkers = int(gen_cfg["workers"])
    workers = prepare_workers(str(repo_dir), workspace / "generation" / f"workers-{rid}", nworkers)

    target = int(gen_cfg["breaking_per_repo"])
    max_per_file = int(gen_cfg["max_per_file"])
    max_tested = int(gen_cfg["max_candidates_tested"])
    test_timeout = float(gen_cfg.get("test_timeout_s", 30.0))
    file_counts: dict[str, int] = {}
    accepted_breaking: list[dict] = []
    discards: list[dict] = []
    stats = {
        "candidates_total": len(candidates),
        "candidates_considered": 0,
        "skipped_file_cap": 0,
        "tested": 0,
        "green": 0,
        "test_red": 0,
        "compile_error": 0,
        "timeout": 0,
        "other_error": 0,
        "unproven_discard": 0,
        "duplicate_discard": 0,
        "dropped_quota": 0,
        "breaking_accepted": 0,
    }
    accepted_diff_hashes: set[str] = set()
    idx = 0
    with cf.ThreadPoolExecutor(max_workers=nworkers) as pool:
        while len(accepted_breaking) < target and stats["tested"] < max_tested:
            batch: list[dict] = []
            while len(batch) < nworkers and idx < len(ordered):
                c = ordered[idx]
                idx += 1
                stats["candidates_considered"] += 1
                if file_counts.get(c["file"], 0) >= max_per_file:
                    stats["skipped_file_cap"] += 1
                    continue
                batch.append(c)
            if not batch:
                break
            futures = []
            for slot, c in enumerate(batch):
                pending = workspace / "bins" / rid / "pending" / f"c{c['index']:05d}" / adapter.binary_name
                fut = pool.submit(
                    evaluate_candidate_in_worker,
                    workers[slot],
                    adapter,
                    c,
                    pending,
                    original_bin=str(original_bin),
                    stable_probes=stable,
                    oracle_timeout=float(oracle_cfg["timeout_s"]),
                    test_timeout=test_timeout,
                )
                futures.append((c, fut))
            for c, fut in futures:
                r = fut.result()
                stats["tested"] += 1
                if stats["tested"] % 50 == 0 or stats["tested"] == max_tested:
                    print(
                        f"[{rid}] tested={stats['tested']} accepted={stats['breaking_accepted']}/{target} "
                        f"green={stats['green']} test_red={stats['test_red']} compile_error={stats['compile_error']} "
                        f"timeout={stats['timeout']} unproven={stats['unproven_discard']}",
                        flush=True,
                    )
                if record_candidate_outcome(stats, discards, r):
                    continue
                stats["green"] += 1
                pending_dir = Path(r["binary"]).parent
                diff_sha = sha256_text(r["diff"])
                if r.get("witness") is not None and len(accepted_breaking) < target and file_counts.get(c["file"], 0) < max_per_file:
                    if diff_sha in accepted_diff_hashes:
                        stats["duplicate_discard"] += 1
                        discards.append({
                            "candidate_index": c["index"],
                            "file": c["file"],
                            "line": c["line"],
                            "kind": c["kind"],
                            "status": "duplicate_diff",
                        })
                        shutil.rmtree(pending_dir, ignore_errors=True)
                        continue
                    accepted_diff_hashes.add(diff_sha)
                    file_counts[c["file"]] = file_counts.get(c["file"], 0) + 1
                    accepted_breaking.append({
                        "source": "automatic-mutation",
                        "file": c["file"],
                        "line": c["line"],
                        "kind": c["kind"],
                        "old": c["old"],
                        "new": c["new"],
                        "diff": r["diff"],
                        "binary": r["binary"],
                        "binary_sha256": r["binary_sha256"],
                        "witness": r["witness"],
                        "candidate_index": c["index"],
                    })
                    stats["breaking_accepted"] += 1
                elif r.get("witness") is None:
                    stats["unproven_discard"] += 1
                    discards.append({
                        "candidate_index": c["index"],
                        "file": c["file"],
                        "line": c["line"],
                        "kind": c["kind"],
                        "status": "unproven_no_oracle_diff",
                    })
                    shutil.rmtree(pending_dir, ignore_errors=True)
                else:
                    stats["dropped_quota"] += 1
                    shutil.rmtree(pending_dir, ignore_errors=True)
    if len(accepted_breaking) < target:
        raise RuntimeError(f"{rid}: only {len(accepted_breaking)}/{target} breaking changes (stats={stats})")

    neutral_count = int(gen_cfg["neutral_per_repo"])
    accepted_neutral, neutral_discards = build_neutral_changes(
        adapter,
        str(repo_dir),
        str(original_bin),
        stable,
        workers[0],
        workspace / "bins" / rid / "pending",
        neutral_count,
        test_timeout=test_timeout,
        oracle_timeout=float(oracle_cfg["timeout_s"]),
    )
    discards.extend(neutral_discards)
    stats["neutral_accepted"] = len(accepted_neutral)
    stats["neutral_discarded"] = len(neutral_discards)
    if len(accepted_neutral) != neutral_count:
        raise RuntimeError(f"{rid}: only {len(accepted_neutral)}/{neutral_count} neutral changes")

    shutil.rmtree(workspace / "generation" / f"workers-{rid}", ignore_errors=True)
    write_json(workspace / "generation" / f"discards_{rid}.json", {
        "format": "axiom-detector-bench-discards/1",
        "repo": rid,
        "stats": stats,
        "discards": discards,
    })
    print(f"[{rid}] stats={json.dumps(stats, sort_keys=True)}")

    all_changes = accepted_breaking + accepted_neutral

    def order_key(item: dict) -> str:
        # Only content-derived inputs: stable across machines/toolchains/paths.
        return sha256_text(f"{gen_cfg['seed']}:{rid}:order:{sha256_text(item['diff'])}")

    all_changes.sort(key=order_key)
    manifest_changes: list[dict] = []
    truth_changes: list[dict] = []
    for i, item in enumerate(all_changes, 1):
        cid = f"{rid}-{i:02d}"
        final_bin = workspace / "bins" / rid / "changes" / cid / adapter.binary_name
        final_bin.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(item["binary"], final_bin)
        diff_file = workspace / "changes" / cid / f"{rid}.diff"
        write_text(diff_file, item["diff"])
        diff_sha = sha256_file(diff_file)
        bin_sha = sha256_file(final_bin)
        manifest_changes.append({
            "id": cid,
            "repo": rid,
            "original_bin": setup_info["repos"][rid]["binary"],
            "changed_bin": str(final_bin.relative_to(workspace)),
            "original_sha256": setup_info["repos"][rid]["sha256"],
            "changed_sha256": bin_sha,
            "diff_file": str(diff_file.relative_to(workspace)),
            "diff_sha256": diff_sha,
        })
        if item["source"] == "automatic-mutation":
            truth_changes.append({
                "id": cid,
                "repo": rid,
                "truth": "breaking",
                "source": "automatic-mutation",
                "diff_sha256": diff_sha,
                "binary_sha256": bin_sha,
                "mutation": {
                    "file": item["file"],
                    "line": item["line"],
                    "kind": item["kind"],
                    "old": item["old"],
                    "new": item["new"],
                },
                "witness": item["witness"],
            })
        else:
            truth_changes.append({
                "id": cid,
                "repo": rid,
                "truth": "neutral",
                "source": "safe-automatic-edit",
                "diff_sha256": diff_sha,
                "binary_sha256": bin_sha,
                "operator": item["operator"],
                "file": item["file"],
                "added": item["new"],
                "witness": None,
            })
    shutil.rmtree(workspace / "bins" / rid / "pending", ignore_errors=True)
    return manifest_changes, truth_changes, seed_sha, stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--sealed-dir", default=os.environ.get("AXIOM_BENCH_SEALED", str(DEFAULT_SEALED)))
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    sealed = Path(args.sealed_dir).expanduser().resolve()
    ensure_sealed_outside_workspace(workspace, sealed, PRODUCT_DIR)
    cfg = load_config()
    config_sha = sha256_file(Path(__file__).resolve().parent.parent / "config.json")
    setup_info = load_json(workspace / "setup.json")

    clean_generated(workspace, sealed)
    for d in ("seed", "changes", "generation", "eval"):
        (workspace / d).mkdir(parents=True, exist_ok=True)
    sealed.mkdir(parents=True, exist_ok=True)
    gomutate = str((workspace / setup_info["gomutate"]).resolve())
    if not Path(gomutate).is_file():
        raise RuntimeError("setup must be run before generate (missing gomutate)")

    manifest_changes: list[dict] = []
    truth_changes: list[dict] = []
    seed_hashes: dict[str, str] = {}
    generation_summary: dict = {"format": "axiom-detector-bench-generation-summary/1", "repos": {}}
    for entry in cfg["repos"]:
        rid = entry["id"]
        changes, truth, seed_sha, stats = generate_repo(rid, cfg, workspace, sealed, setup_info, gomutate)
        manifest_changes.extend(changes)
        truth_changes.extend(truth)
        seed_hashes[rid] = seed_sha
        generation_summary["repos"][rid] = stats

    manifest_changes.sort(key=lambda c: c["id"])
    truth_changes.sort(key=lambda c: c["id"])
    truth_obj = {
        "format": "axiom-detector-bench-truth/1",
        "bench_version": cfg["bench_version"],
        "generation_seed": cfg["generation"]["seed"],
        "oracle_seed": cfg["oracle"]["seed"],
        "config_sha256": config_sha,
        "changes": truth_changes,
    }
    truth_path = sealed / "truth.json"
    write_json(truth_path, truth_obj)
    truth_sha = sha256_file(truth_path)

    manifest = {
        "format": "axiom-detector-bench-manifest/1",
        "bench_version": cfg["bench_version"],
        "config_sha256": config_sha,
        "generation_seed": cfg["generation"]["seed"],
        "oracle_seed": cfg["oracle"]["seed"],
        "budget": cfg["budget"],
        "axiom": setup_info["axiom"],
        "behave": setup_info["behave"],
        "repos": {
            entry["id"]: {
                "url": entry["url"],
                "commit": entry["commit"],
                "binary_name": entry["binary_name"],
                "license": entry["license"],
                "seed_file": f"seed/{entry['id']}.json",
                "seed_sha256": seed_hashes[entry["id"]],
                "original_bin": setup_info["repos"][entry["id"]]["binary"],
                "original_sha256": setup_info["repos"][entry["id"]]["sha256"],
            }
            for entry in cfg["repos"]
        },
        "changes": manifest_changes,
        "truth_sha256": truth_sha,
    }
    manifest_path = workspace / "manifest.json"
    write_json(manifest_path, manifest)
    manifest_sha = sha256_file(manifest_path)
    write_text(workspace / "TRUTH_SHA256.txt", f"{truth_sha}  truth.json\n")
    generation_summary.update({
        "changes_total": len(manifest_changes),
        "config_sha256": config_sha,
        "truth_sha256": truth_sha,
        "manifest_sha256": manifest_sha,
    })
    write_json(workspace / "generation" / "summary.json", generation_summary)
    print(f"generated {len(manifest_changes)} changes; truth sha256={truth_sha}; manifest sha256={manifest_sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
