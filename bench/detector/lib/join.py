#!/usr/bin/env python3
"""Unseal truth AFTER results are frozen, validate E044 comparability, and build tables."""
from __future__ import annotations

import argparse
import inspect
import json
import os
import statistics
import sys
from collections import defaultdict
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
from . import methods as methods_mod
from .methods import comparison_key
from .setup_env import DEFAULT_SEALED, DEFAULT_WORKSPACE, PRODUCT_DIR

DETECTOR_DIR = Path(__file__).resolve().parent.parent


def _confirmed_value(row: dict | None) -> bool | None:
    if row is None:
        return None
    if "confirmed" in row:
        return row.get("confirmed")
    return row.get("detected")


def classify(truth: str, row: dict | None) -> str:
    """Classification by confirmed difference (visible even in partial campaigns)."""
    if row is None:
        return "sin_veredicto"
    det = _confirmed_value(row)
    if det is None:
        return "sin_veredicto"
    if truth == "breaking":
        return "acierto" if det is True else "fallo"
    return "falsa_alarma" if det is True else "acierto"


def classify_official(truth: str, row: dict | None) -> str:
    """Classification by official verdict status only (partial campaigns stay inconclusive)."""
    if row is None:
        return "sin_veredicto"
    det = row.get("detected")
    if det is None:
        return "sin_veredicto"
    if truth == "breaking":
        return "acierto" if det is True else "fallo"
    return "falsa_alarma" if det is True else "acierto"


def validate_comparison_for_seed(
    change: dict,
    rows: dict[str, dict],
    manifest: dict,
    seed: Any,
) -> dict:
    """E044 guard for one seed: every method must carry the expected comparison key."""
    repo_entry = manifest["repos"][change["repo"]]
    budget = {**manifest["budget"], "seed": seed}
    expected = comparison_key(change, repo_entry, budget)
    keys = {m: r.get("comparison_key") for m, r in rows.items()}
    if not rows:
        return {"valid": False, "reason": "no_methods", "keys": keys}
    if len(set(keys.values())) > 1:
        return {"valid": False, "reason": "inputs_mismatch", "keys": keys, "expected": expected}
    if any(k != expected for k in keys.values()):
        return {"valid": False, "reason": "inputs_mismatch", "keys": keys, "expected": expected}
    return {"valid": True, "reason": "same_inputs", "keys": keys, "expected": expected}


def validate_comparison(
    change: dict,
    rows: dict[str, dict],
    manifest: dict,
) -> dict:
    """E044 guard on the official evaluation seed."""
    return validate_comparison_for_seed(change, rows, manifest, manifest["budget"].get("seed"))


def adapter_lines(method: str, repo_id: str) -> int:
    if method == "naive_script":
        files = ["lib/naive_diff.py"]
        return sum(count_lines(DETECTOR_DIR / f) for f in files if (DETECTOR_DIR / f).is_file())
    if method == "behave":
        files = ["lib/behave_runner.py"]
        return sum(count_lines(DETECTOR_DIR / f) for f in files if (DETECTOR_DIR / f).is_file())
    # AXIOM variants: count only their own method function plus shared adapter/helper code.
    wrapper_go = DETECTOR_DIR / "tools" / "gomutate" / "cmd" / "subjectwrap" / "main.go"
    files = ["lib/adapters/base.py", f"lib/adapters/{repo_id}.py"]
    total = sum(count_lines(DETECTOR_DIR / f) for f in files if (DETECTOR_DIR / f).is_file())
    if method in ("axiom_current", "axiom_ideas", "axiom_corpus", "axiom_change", "axiom_corpus_free"):
        total += len(inspect.getsourcelines(methods_mod.run_axiom_variant)[0])
        if wrapper_go.is_file():
            total += count_lines(wrapper_go)
        if method in ("axiom_corpus", "axiom_change", "axiom_corpus_free"):
            corpus_fixture = DETECTOR_DIR / "lib" / "corpus_fixture.py"
            if corpus_fixture.is_file():
                total += count_lines(corpus_fixture)
    return total


def build_report(
    manifest: dict,
    results_obj: dict,
    truth_obj: dict,
    workspace: Path,
    hashes: dict,
) -> dict:
    methods = results_obj["methods"]
    official_seed = manifest["budget"].get("seed")
    rows_by_change_seed: dict[str, dict[Any, dict[str, dict]]] = {}
    for r in results_obj["results"]:
        cid = r["change_id"]
        seed = r.get("seed", official_seed)
        by_seed = rows_by_change_seed.setdefault(cid, {})
        by_method = by_seed.setdefault(seed, {})
        if r["method"] in by_method:
            raise RuntimeError(f"duplicate result row for {cid} {r['method']} seed={seed}")
        by_method[r["method"]] = r
    truth_by_id = {t["id"]: t for t in truth_obj["changes"]}

    all_seeds: set[Any] = {official_seed}
    for by_seed in rows_by_change_seed.values():
        all_seeds.update(by_seed.keys())
    declared_seeds = results_obj.get("evaluation_seeds", [])
    if isinstance(declared_seeds, list):
        all_seeds.update(declared_seeds)
    seed_list = sorted(all_seeds, key=lambda s: (s is None, s))
    comparisons_checked = len(manifest["changes"]) * len(seed_list)

    per_change: list[dict] = []
    annulled: list[dict] = []
    seed_valid: dict[str, dict[Any, bool]] = defaultdict(dict)
    for change in manifest["changes"]:
        cid = change["id"]
        t = truth_by_id.get(cid)
        if t is None:
            raise RuntimeError(f"truth missing for {cid}")
        if t.get("diff_sha256") != change.get("diff_sha256") or t.get("binary_sha256") != change.get("changed_sha256"):
            raise RuntimeError(f"truth/manifest hash mismatch for {cid}")
        by_seed = rows_by_change_seed.get(cid, {})
        rows = by_seed.get(official_seed, {})
        cmp_info = validate_comparison(change, rows, manifest)
        valid = cmp_info["valid"]
        seed_valid[cid][official_seed] = valid
        if not valid:
            annulled.append({"change_id": cid, "reason": cmp_info["reason"], "seed": official_seed})
        for seed in seed_list:
            if seed == official_seed:
                continue
            srows = by_seed.get(seed, {})
            if not srows:
                # Missing rows are kept in the denominator as no-verdict, never
                # dropped (which would silently inflate multi-seed rates).
                seed_valid[cid][seed] = True
                continue
            sinfo = validate_comparison_for_seed(change, srows, manifest, seed)
            seed_valid[cid][seed] = sinfo["valid"]
            if not sinfo["valid"]:
                annulled.append({"change_id": cid, "reason": sinfo["reason"], "seed": seed})
        method_cells: dict[str, Any] = {}
        for m in methods:
            row = rows.get(m)
            cls = classify(t["truth"], row)
            verdict_cls = classify_official(t["truth"], row)
            method_cells[m] = {
                "class": cls if valid else "anulada",
                "verdict_class": verdict_cls if valid else "anulada",
                "detected": None if row is None else row.get("detected"),
                "confirmed": None if row is None else _confirmed_value(row),
                "status": None if row is None else row.get("status"),
                "seed": None if row is None else row.get("seed", official_seed),
                "seconds": None if row is None else row.get("seconds"),
                "cases_run": None if row is None else row.get("cases_run"),
                "inputs_sha256": None if row is None else row.get("inputs_sha256"),
                "corpus_sha256": None if row is None else row.get("corpus_sha256"),
                "corpus_rounds": None if row is None else row.get("corpus_rounds"),
                "corpus_cases_requested": None if row is None else row.get("corpus_cases_requested"),
                "change_diff_sha256": None if row is None else row.get("change_diff_sha256"),
                "change_help_old_sha256": None if row is None else row.get("change_help_old_sha256"),
                "change_help_new_sha256": None if row is None else row.get("change_help_new_sha256"),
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

    # aggregate metrics over valid changes only (official seed, plus per-repo breakdown)
    valid_changes = [c for c in per_change if c["comparison_valid"]]
    metrics: dict[str, Any] = {}
    for m in methods:
        by_repo: dict[str, Any] = {}
        for repo in sorted(manifest["repos"]):
            subset = [c for c in valid_changes if c["repo"] == repo]
            br = [c for c in subset if c["truth"] == "breaking"]
            nu = [c for c in subset if c["truth"] == "neutral"]
            cls = [c["methods"][m]["class"] for c in subset]
            vcls = [c["methods"][m]["verdict_class"] for c in subset]
            by_repo[repo] = {
                "breaking": len(br),
                "breaking_detected": sum(1 for c in br if c["methods"][m]["class"] == "acierto"),
                "verdict_breaking_detected": sum(1 for c in br if c["methods"][m]["verdict_class"] == "acierto"),
                "neutral": len(nu),
                "false_alarms": sum(1 for c in nu if c["methods"][m]["class"] == "falsa_alarma"),
                "neutral_with_verdict": sum(1 for c in nu if c["methods"][m]["detected"] is not None),
                "no_verdict": sum(1 for x in cls if x == "sin_veredicto"),
                "verdict_no_verdict": sum(1 for x in vcls if x == "sin_veredicto"),
                "adapter_lines": adapter_lines(m, repo),
            }
        subset = valid_changes
        br = [c for c in subset if c["truth"] == "breaking"]
        nu = [c for c in subset if c["truth"] == "neutral"]
        times = [c["methods"][m]["seconds"] for c in subset if c["methods"][m]["seconds"] is not None]
        det = sum(1 for c in br if c["methods"][m]["class"] == "acierto")
        verdict_det = sum(1 for c in br if c["methods"][m]["verdict_class"] == "acierto")
        fa = sum(1 for c in nu if c["methods"][m]["class"] == "falsa_alarma")
        nv = sum(1 for c in subset if c["methods"][m]["class"] == "sin_veredicto")
        vnv = sum(1 for c in subset if c["methods"][m]["verdict_class"] == "sin_veredicto")
        metrics[m] = {
            "changes_compared": len(subset),
            "breaking": len(br),
            "breaking_detected": det,
            "verdict_breaking_detected": verdict_det,
            "breaking_missed": sum(1 for c in br if c["methods"][m]["class"] == "fallo"),
            "detection_rate_pct": round(100.0 * det / len(br), 2) if br else 0.0,
            "verdict_detection_rate_pct": round(100.0 * verdict_det / len(br), 2) if br else 0.0,
            "neutral": len(nu),
            "false_alarms": fa,
            "neutral_with_verdict": sum(1 for c in nu if c["methods"][m]["detected"] is not None),
            "no_verdict": nv,
            "verdict_no_verdict": vnv,
            "seconds_total": round(sum(times), 4),
            "seconds_mean": round(statistics.mean(times), 4) if times else None,
            "seconds_median": round(statistics.median(times), 4) if times else None,
            "seconds_max": round(max(times), 4) if times else None,
            "by_repo": by_repo,
        }

    # multi-seed audit: recompute per-seed metrics over valid seed groups
    multiseed_by_method: dict[str, Any] = {}
    for m in methods:
        per_seed_rows: list[dict] = []
        for seed in seed_list:
            seed_breaking = 0
            seed_detected = 0
            seed_verdict_detected = 0
            seed_false_alarms = 0
            seed_neutral = 0
            seed_neutral_with_verdict = 0
            if not any(
                m in rows_by_change_seed.get(change["id"], {}).get(seed, {})
                for change in manifest["changes"]
            ):
                continue
            for change in manifest["changes"]:
                cid = change["id"]
                by_seed = rows_by_change_seed.get(cid, {})
                srows = by_seed.get(seed, {})
                if not seed_valid.get(cid, {}).get(seed, False):
                    if srows:
                        info = validate_comparison_for_seed(change, srows, manifest, seed)
                        if not info["valid"]:
                            continue
                    else:
                        continue
                t = truth_by_id.get(cid)
                if t is None:
                    continue
                row = srows.get(m)
                if t["truth"] == "breaking":
                    seed_breaking += 1
                    if row is not None and classify("breaking", row) == "acierto":
                        seed_detected += 1
                    if row is not None and classify_official("breaking", row) == "acierto":
                        seed_verdict_detected += 1
                else:
                    seed_neutral += 1
                    if row is not None and classify("neutral", row) == "falsa_alarma":
                        seed_false_alarms += 1
                    if row is not None and row.get("detected") is not None:
                        seed_neutral_with_verdict += 1
            per_seed_rows.append({
                "seed": seed,
                "breaking": seed_breaking,
                "breaking_detected": seed_detected,
                "detection_rate_pct": round(100.0 * seed_detected / seed_breaking, 2) if seed_breaking else 0.0,
                "verdict_breaking_detected": seed_verdict_detected,
                "verdict_detection_rate_pct": round(100.0 * seed_verdict_detected / seed_breaking, 2) if seed_breaking else 0.0,
                "neutral": seed_neutral,
                "false_alarms": seed_false_alarms,
                "neutral_with_verdict": seed_neutral_with_verdict,
            })
        rates = [r["detection_rate_pct"] for r in per_seed_rows if r["breaking"] > 0]
        verdict_rates = [r["verdict_detection_rate_pct"] for r in per_seed_rows if r["breaking"] > 0]
        multiseed_by_method[m] = {
            "seeds_used": len(per_seed_rows),
            "detection_rate_mean_pct": round(statistics.mean(rates), 2) if rates else None,
            "detection_rate_min_pct": round(min(rates), 2) if rates else None,
            "detection_rate_max_pct": round(max(rates), 2) if rates else None,
            "verdict_rate_mean_pct": round(statistics.mean(verdict_rates), 2) if verdict_rates else None,
            "by_seed": per_seed_rows,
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
            "evaluation": official_seed,
        },
        "evaluation_seeds": seed_list,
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
            "comparisons_checked": comparisons_checked,
            "annulled_count": len(annulled),
            "annulled": annulled,
        },
        "metrics": metrics,
        "multiseed": {"by_method": multiseed_by_method},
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
    lines.append(f"- evaluation seeds: `{json.dumps(report.get('evaluation_seeds', []), sort_keys=True)}`")
    lines.append(f"- budget: `{json.dumps(report['budget'], sort_keys=True)}`")
    lines.append("")
    lines.append("## Summary by method (official seed)")
    lines.append("")
    lines.append(
        "| Method | Breaking confirmed | Rate | Official verdict | False alarms | Neutrals with verdict | "
        "No verdict (confirmed) | Official no verdict | Time total (s) | Mean (s) | Adapter lines (gron/minify) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    labels = [
        ("axiom_current", "AXIOM current"),
        ("axiom_ideas", "AXIOM ideas closed-list"),
        ("axiom_corpus", "AXIOM corpus altered"),
        ("axiom_change", "AXIOM corpus + change words (free fields)"),
        ("axiom_corpus_free", "AXIOM corpus altered (free fields control)"),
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
            "| {label} | {bd}/{br} | {rate:.1f}% | {vd}/{br} | {fa}/{nu} | {nwv}/{nu} | {nv} | {vnv} | {tot:.1f} | {mean:.2f} | {la}/{lb} |".format(
                label=label_by_key.get(key, key),
                bd=m["breaking_detected"], br=m["breaking"], rate=m["detection_rate_pct"],
                vd=m.get("verdict_breaking_detected", m["breaking_detected"]),
                fa=m["false_alarms"], nu=m["neutral"],
                nwv=m.get("neutral_with_verdict", m["neutral"]), nv=m["no_verdict"],
                vnv=m.get("verdict_no_verdict", m["no_verdict"]),
                tot=m["seconds_total"], mean=m["seconds_mean"] or 0.0,
                la="n/a" if la is None else la, lb="n/a" if lb is None else lb,
            )
        )
    lines.append("")
    lines.append("## Summary by repo (official seed)")
    lines.append("")
    lines.append("| Method | Repo | Breaking confirmed | Rate | Official verdict | False alarms | Neutrals with verdict | No verdict (confirmed) | Official no verdict |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for key in method_order:
        if key not in report["metrics"]:
            continue
        for repo, rm in sorted(report["metrics"][key].get("by_repo", {}).items()):
            br = rm.get("breaking", 0)
            bd = rm.get("breaking_detected", 0)
            lines.append(
                f"| {label_by_key.get(key, key)} | {repo} | {bd}/{br} | "
                f"{(100.0 * bd / br if br else 0.0):.1f}% | {rm.get('verdict_breaking_detected', bd)}/{br} | "
                f"{rm.get('false_alarms', 0)}/{rm.get('neutral', 0)} | "
                f"{rm.get('neutral_with_verdict', 0)}/{rm.get('neutral', 0)} | "
                f"{rm.get('no_verdict', 0)} | {rm.get('verdict_no_verdict', rm.get('no_verdict', 0))} |"
            )
    lines.append("")
    ms = report.get("multiseed", {}).get("by_method", {})
    if any(v.get("seeds_used", 0) > 1 for v in ms.values()):
        lines.append("## Multi-seed audit")
        lines.append("")
        lines.append("| Method | Seeds | Confirmed mean | Min | Max | Official-verdict mean |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for key in method_order:
            vm = ms.get(key)
            if not vm:
                continue
            mean_rate = vm.get("detection_rate_mean_pct")
            min_rate = vm.get("detection_rate_min_pct")
            max_rate = vm.get("detection_rate_max_pct")
            vmean = vm.get("verdict_rate_mean_pct")
            fmt = lambda v: "n/a" if v is None else f"{v:.1f}%"
            lines.append(
                f"| {label_by_key.get(key, key)} | {vm.get('seeds_used', 0)} | "
                f"{fmt(mean_rate)} | {fmt(min_rate)} | {fmt(max_rate)} | {fmt(vmean)} |"
            )
        lines.append("")
    lines.append("## E043 / E044")
    lines.append("")
    lines.append(
        f"- E043: red-test candidates discarded and counted = **{report['e043']['test_red_discarded_total']}** "
        f"(compile-error discards = {report['e043']['compile_error_discarded_total']}, "
        f"unproven-no-oracle-diff discards = {report['e043']['unproven_discarded_total']})."
    )
    comparisons_checked = report["e044"].get("comparisons_checked", report["e044"]["changes_checked"])
    lines.append(
        f"- E044: changes checked = {report['e044']['changes_checked']}; "
        f"change/seed comparisons checked = {comparisons_checked}; annulled comparisons = "
        f"**{report['e044']['annulled_count']}**."
    )
    lines.append("")
    lines.append("## Per-change table (official seed)")
    lines.append("")
    lines.append("| Change | Repo | Truth | Criterion | " + " | ".join(label_by_key.get(k, k) for k in method_order) + " |")
    lines.append("|---|---|---|---|" + "---|" * len(method_order))
    for c in report["changes"]:
        cells = []
        for m in method_order:
            cell = c["methods"][m]
            sec = f" ({cell['seconds']:.2f}s)" if isinstance(cell.get("seconds"), (int, float)) else ""
            marker = " (parcial)" if cell.get("confirmed") is True and cell.get("detected") is None else ""
            cells.append(f"{cell['class']}{marker}{sec}")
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
        print(
            f"{m}: confirmed={mm['breaking_detected']}/{mm['breaking']} ({mm['detection_rate_pct']}%) "
            f"official={mm['verdict_breaking_detected']}/{mm['breaking']} "
            f"false_alarms={mm['false_alarms']}/{mm['neutral']} "
            f"neutral_with_verdict={mm['neutral_with_verdict']}/{mm['neutral']} "
            f"no_verdict={mm['no_verdict']} seconds={mm['seconds_total']}"
        )
    print(f"annulled={report['e044']['annulled_count']} report_json={out_json} report_md={out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
