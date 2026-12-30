#!/usr/bin/env python3
"""Unseal truth AFTER results are frozen, validate E044 comparability, and build tables."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from pathlib import Path
from typing import Any

from .common import (
    count_lines,
    ensure_sealed_outside_workspace,
    load_json,
    sha256_file,
    write_json,
    write_text,
)
from .methods import comparison_key
from .setup_env import DEFAULT_SEALED, DEFAULT_WORKSPACE, PRODUCT_DIR

DETECTOR_DIR = Path(__file__).resolve().parent.parent


def classify(truth: str, row: dict | None) -> str:
    if row is None:
        return "sin_veredicto"
    det = row.get("detected")
    if det is None:
        return "sin_veredicto"
    if truth == "breaking":
        return "acierto" if det is True else "fallo"
    return "falsa_alarma" if det is True else "acierto"


def validate_comparison(
    change: dict,
    rows: dict[str, dict],
    manifest: dict,
) -> dict:
    """E044 guard: every method on a change must have been evaluated with identical inputs.

    Inputs = change binaries, shared seed corpus, and budget (the comparison key).
    """
    repo_entry = manifest["repos"][change["repo"]]
    expected = comparison_key(change, repo_entry, manifest["budget"])
    keys = {m: r.get("comparison_key") for m, r in rows.items()}
    if not rows:
        return {"valid": False, "reason": "no_methods", "keys": keys}
    if any(k != expected for k in keys.values()):
        return {"valid": False, "reason": "inputs_mismatch", "keys": keys, "expected": expected}
    if len(set(keys.values())) > 1:
        return {"valid": False, "reason": "inputs_mismatch", "keys": keys, "expected": expected}
    return {"valid": True, "reason": "same_inputs", "keys": keys, "expected": expected}


def adapter_lines(method: str, repo_id: str) -> int:
    if method == "naive_script":
        files = ["lib/naive_diff.py"]
    elif method == "behave":
        files = ["lib/behave_runner.py"]
    else:
        files = ["lib/wrapper.py", "lib/methods.py", "lib/adapters/base.py", f"lib/adapters/{repo_id}.py"]
    return sum(count_lines(DETECTOR_DIR / f) for f in files if (DETECTOR_DIR / f).is_file())


def build_report(
    manifest: dict,
    results_obj: dict,
    truth_obj: dict,
    workspace: Path,
    hashes: dict,
) -> dict:
    methods = results_obj["methods"]
    rows_by_change: dict[str, dict[str, dict]] = {}
    for r in results_obj["results"]:
        by_method = rows_by_change.setdefault(r["change_id"], {})
        if r["method"] in by_method:
            raise RuntimeError(f"duplicate result row for {r['change_id']} {r['method']}")
        by_method[r["method"]] = r
    truth_by_id = {t["id"]: t for t in truth_obj["changes"]}

    per_change: list[dict] = []
    annulled: list[dict] = []
    for change in manifest["changes"]:
        cid = change["id"]
        t = truth_by_id.get(cid)
        if t is None:
            raise RuntimeError(f"truth missing for {cid}")
        if t.get("diff_sha256") != change.get("diff_sha256") or t.get("binary_sha256") != change.get("changed_sha256"):
            raise RuntimeError(f"truth/manifest hash mismatch for {cid}")
        rows = rows_by_change.get(cid, {})
        cmp_info = validate_comparison(change, rows, manifest)
        valid = cmp_info["valid"]
        if not valid:
            annulled.append({"change_id": cid, "reason": cmp_info["reason"]})
        method_cells: dict[str, Any] = {}
        for m in methods:
            row = rows.get(m)
            cls = classify(t["truth"], row)
            method_cells[m] = {
                "class": cls if valid else "anulada",
                "detected": None if row is None else row.get("detected"),
                "status": None if row is None else row.get("status"),
                "seconds": None if row is None else row.get("seconds"),
                "cases_run": None if row is None else row.get("cases_run"),
            }
        criterion = (
            f"{t['mutation']['kind']} @ {t['mutation']['file']}:{t['mutation']['line']}"
            if t["truth"] == "breaking" and "mutation" in t
            else t.get("operator", "neutral")
        )
        per_change.append({
            "id": cid,
            "repo": change["repo"],
            "truth": t["truth"],
            "criterion": criterion,
            "comparison_valid": valid,
            "comparison_reason": cmp_info["reason"],
            "methods": method_cells,
        })

    # aggregate metrics over valid changes only
    valid_changes = [c for c in per_change if c["comparison_valid"]]
    metrics: dict[str, Any] = {}
    for m in methods:
        by_repo: dict[str, Any] = {}
        for repo in sorted(manifest["repos"]):
            subset = [c for c in valid_changes if c["repo"] == repo]
            br = [c for c in subset if c["truth"] == "breaking"]
            nu = [c for c in subset if c["truth"] == "neutral"]
            cls = [c["methods"][m]["class"] for c in subset]
            times = [c["methods"][m]["seconds"] for c in subset if c["methods"][m]["seconds"] is not None]
            by_repo[repo] = {
                "breaking": len(br),
                "breaking_detected": sum(1 for c in br if c["methods"][m]["class"] == "acierto"),
                "neutral": len(nu),
                "false_alarms": sum(1 for c in nu if c["methods"][m]["class"] == "falsa_alarma"),
                "no_verdict": sum(1 for x in cls if x == "sin_veredicto"),
                "adapter_lines": adapter_lines(m, repo),
            }
        subset = valid_changes
        br = [c for c in subset if c["truth"] == "breaking"]
        nu = [c for c in subset if c["truth"] == "neutral"]
        times = [c["methods"][m]["seconds"] for c in subset if c["methods"][m]["seconds"] is not None]
        det = sum(1 for c in br if c["methods"][m]["class"] == "acierto")
        fa = sum(1 for c in nu if c["methods"][m]["class"] == "falsa_alarma")
        nv = sum(1 for c in subset if c["methods"][m]["class"] == "sin_veredicto")
        metrics[m] = {
            "changes_compared": len(subset),
            "breaking": len(br),
            "breaking_detected": det,
            "breaking_missed": sum(1 for c in br if c["methods"][m]["class"] == "fallo"),
            "detection_rate_pct": round(100.0 * det / len(br), 2) if br else 0.0,
            "neutral": len(nu),
            "false_alarms": fa,
            "no_verdict": nv,
            "seconds_total": round(sum(times), 4),
            "seconds_mean": round(statistics.mean(times), 4) if times else None,
            "seconds_median": round(statistics.median(times), 4) if times else None,
            "seconds_max": round(max(times), 4) if times else None,
            "by_repo": by_repo,
        }

    generation_stats = {}
    for rid in sorted(manifest["repos"]):
        dpath = workspace / "generation" / f"discards_{rid}.json"
        if dpath.is_file():
            d = load_json(dpath)
            generation_stats[rid] = d.get("stats", {})
    e043_examples = []
    for rid in sorted(manifest["repos"]):
        if len(e043_examples) >= 5:
            break
        dpath = workspace / "generation" / f"discards_{rid}.json"
        if dpath.is_file():
            for item in load_json(dpath).get("discards", []):
                if item.get("status") == "test_red":
                    e043_examples.append({"repo": rid, **item})
                    if len(e043_examples) >= 5:
                        break
    manifest_config = manifest.get("config_sha256")
    truth_config = truth_obj.get("config_sha256")
    if manifest_config and truth_config and manifest_config != truth_config:
        raise RuntimeError("manifest/truth config_sha256 mismatch")
    report = {
        "format": "axiom-detector-bench-report/1",
        "bench_version": manifest["bench_version"],
        "hashes": hashes,
        "seeds": {
            "generation": truth_obj.get("generation_seed", manifest.get("generation_seed")),
            "oracle": truth_obj.get("oracle_seed", manifest.get("oracle_seed")),
            "evaluation": manifest["budget"].get("seed"),
        },
        "config_sha256": manifest_config or truth_config,
        "repos": manifest["repos"],
        "axiom": manifest.get("axiom"),
        "behave": manifest.get("behave"),
        "budget": manifest["budget"],
        "methods": methods,
        "generation": generation_stats,
        "e043": {
            "rule": "change that turns a repo test red -> discarded and counted",
            "test_red_discarded_total": sum(int(s.get("test_red", 0)) for s in generation_stats.values()),
            "compile_error_discarded_total": sum(int(s.get("compile_error", 0)) for s in generation_stats.values()),
            "unproven_discarded_total": sum(int(s.get("unproven_discard", 0)) for s in generation_stats.values()),
            "examples": e043_examples,
        },
        "e044": {
            "rule": "two methods compared with different inputs -> comparison annulled",
            "changes_checked": len(per_change),
            "annulled_count": len(annulled),
            "annulled": annulled,
        },
        "metrics": metrics,
        "changes": per_change,
    }
    return report


def markdown_report(report: dict) -> str:
    lines: list[str] = []
    lines.append(f"# AXIOM detector measurement bench {report['bench_version']}")
    lines.append("")
    lines.append(f"- truth sha256: `{report['hashes']['truth_sha256']}`")
    lines.append(f"- results sha256: `{report['hashes']['results_sha256']}`")
    lines.append(f"- manifest sha256: `{report['hashes']['manifest_sha256']}`")
    lines.append(f"- config sha256: `{report.get('config_sha256')}`")
    lines.append(f"- seeds: `{json.dumps(report.get('seeds', {}), sort_keys=True)}`")
    lines.append(f"- budget: `{json.dumps(report['budget'], sort_keys=True)}`")
    lines.append("")
    lines.append("## Summary by method")
    lines.append("")
    lines.append("| Method | Breaking detected | Rate | False alarms | No verdict | Time total (s) | Mean (s) | Adapter lines (gron/minify) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    labels = [
        ("axiom_current", "AXIOM current"),
        ("axiom_ideas", "AXIOM ideas closed-list"),
        ("naive_script", "Naive comparison script"),
        ("behave", "behave (free tool)"),
    ]
    label_by_key = dict(labels)
    method_order = report.get("methods") or [k for k, _ in labels if k in report["metrics"]]
    for key in method_order:
        if key not in report["metrics"]:
            continue
        m = report["metrics"][key]
        la = m["by_repo"].get("gron", {}).get("adapter_lines")
        lb = m["by_repo"].get("minify", {}).get("adapter_lines")
        lines.append(
            "| {label} | {bd}/{br} | {rate:.1f}% | {fa}/{nu} | {nv} | {tot:.1f} | {mean:.2f} | {la}/{lb} |".format(
                label=label_by_key.get(key, key),
                bd=m["breaking_detected"], br=m["breaking"], rate=m["detection_rate_pct"],
                fa=m["false_alarms"], nu=m["neutral"], nv=m["no_verdict"],
                tot=m["seconds_total"], mean=m["seconds_mean"] or 0.0,
                la="n/a" if la is None else la, lb="n/a" if lb is None else lb,
            )
        )
    lines.append("")
    lines.append("## E043 / E044")
    lines.append("")
    lines.append(
        f"- E043: red-test candidates discarded and counted = **{report['e043']['test_red_discarded_total']}** "
        f"(compile-error discards = {report['e043']['compile_error_discarded_total']}, "
        f"unproven-no-oracle-diff discards = {report['e043']['unproven_discarded_total']})."
    )
    lines.append(
        f"- E044: changes checked = {report['e044']['changes_checked']}; annulled comparisons = "
        f"**{report['e044']['annulled_count']}**."
    )
    lines.append("")
    lines.append("## Per-change table")
    lines.append("")
    lines.append("| Change | Repo | Truth | Criterion | " + " | ".join(label_by_key.get(k, k) for k in method_order) + " |")
    lines.append("|---|---|---|---|" + "---|" * len(method_order))
    for c in report["changes"]:
        cells = []
        for m in method_order:
            cell = c["methods"][m]
            sec = f" ({cell['seconds']:.2f}s)" if isinstance(cell.get("seconds"), (int, float)) else ""
            cells.append(f"{cell['class']}{sec}")
        lines.append(
            f"| {c['id']} | {c['repo']} | {c['truth']} | {c['criterion']} | " + " | ".join(cells) + " |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--sealed-dir", default=os.environ.get("AXIOM_BENCH_SEALED", str(DEFAULT_SEALED)))
    ap.add_argument("--results", default=None)
    ap.add_argument("--truth", default=None)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--out-md", default=None)
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    sealed = Path(args.sealed_dir).expanduser().resolve()
    ensure_sealed_outside_workspace(workspace, sealed, PRODUCT_DIR)

    manifest_path = workspace / "manifest.json"
    manifest = load_json(manifest_path)
    results_path = Path(args.results).expanduser().resolve() if args.results else workspace / "results.json"
    results_sha_file = workspace / "results.sha256"
    truth_path = Path(args.truth).expanduser().resolve() if args.truth else sealed / "truth.json"
    # Sealing checks: results hash frozen, truth hash pinned outside workspace
    if not results_sha_file.is_file():
        raise RuntimeError("results.sha256 missing: run evaluate first")
    frozen_line = results_sha_file.read_text(encoding="utf-8").split()
    actual_results_sha = sha256_file(results_path)
    if not frozen_line or frozen_line[0] != actual_results_sha:
        raise RuntimeError("results hash does not match frozen results.sha256")
    results_obj = load_json(results_path)
    if results_obj.get("manifest_sha256") != sha256_file(manifest_path):
        raise RuntimeError("results were produced for a different manifest")
    truth_sha = sha256_file(truth_path)
    pinned_line = (workspace / "TRUTH_SHA256.txt").read_text(encoding="utf-8").split()
    if not pinned_line or pinned_line[0] != truth_sha:
        raise RuntimeError("truth sha256 does not match pinned TRUTH_SHA256.txt")
    if manifest.get("truth_sha256") != truth_sha:
        raise RuntimeError("truth sha256 does not match manifest truth_sha256")
    # refuse truth file inside workspace or product repository (must stay sealed outside evaluator reach)
    if truth_path == workspace or workspace in truth_path.parents:
        raise RuntimeError("truth file must be outside evaluator workspace")
    if truth_path == PRODUCT_DIR or PRODUCT_DIR in truth_path.parents:
        raise RuntimeError("truth file must be outside the product repository")
    truth_obj = load_json(truth_path)

    report = build_report(manifest, results_obj, truth_obj, workspace, {
        "truth_sha256": truth_sha,
        "results_sha256": actual_results_sha,
        "manifest_sha256": sha256_file(manifest_path),
        "manifest_truth_sha256": manifest["truth_sha256"],
    })
    out_json = Path(args.out_json).expanduser() if args.out_json else workspace / "report.json"
    out_md = Path(args.out_md).expanduser() if args.out_md else workspace / "report.md"
    write_json(out_json, report)
    write_text(out_md, markdown_report(report))
    for m in report.get("methods", []):
        mm = report["metrics"][m]
        print(f"{m}: breaking={mm['breaking_detected']}/{mm['breaking']} ({mm['detection_rate_pct']}%) false_alarms={mm['false_alarms']}/{mm['neutral']} no_verdict={mm['no_verdict']} seconds={mm['seconds_total']}")
    print(f"annulled={report['e044']['annulled_count']} report_json={out_json} report_md={out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
