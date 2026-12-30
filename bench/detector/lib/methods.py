"""The four benchmark methods, all evaluated on the same change, corpus and budget."""
from __future__ import annotations

import shlex
import shutil
import stat
import sys
from pathlib import Path
from typing import Any

from .adapters.base import (
    build_fields_schema,
    build_free_fields_schema,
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
    sha256_tree,
    write_json,
    write_text,
)

DETECT_STATUSES = {"needs_decision", "violation"}


def detected_from_status(status: str) -> bool | None:
    """Official verdict: True=difference, False=no difference, None=no complete verdict."""
    if status in DETECT_STATUSES:
        return True
    if status == "observed_ok":
        return False
    return None


def differences_observed(counts: dict | None) -> int:
    """Number of confirmed difference observations recorded in campaign counts."""
    if not isinstance(counts, dict):
        return 0
    total = 0
    for key in ("needs_decision", "violation"):
        val = counts.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val > 0:
            total += val
    return total


def confirmed_from_observation(detected: bool | None, counts: dict | None) -> bool | None:
    """A confirmed difference remains visible even when a partial campaign has no final verdict."""
    if detected is True:
        return True
    if differences_observed(counts) > 0:
        return True
    return detected


def subject_timeout(manifest: dict) -> float:
    """Effective per-call subject timeout shared by all methods.

    AXIOM's frozen 0.2.1 runner enforces a 2 s per-attempt timeout, so wrappers
    and external baselines use the same 1.75 s margin to report their own
    timeout result deterministically instead of racing AXIOM's kill.
    """
    return max(0.1, float(manifest["budget"]["per_call_timeout_s"]) - 0.25)


def comparison_key(change: dict, repo_entry: dict, budget: dict) -> str:
    return sha256_json({
        "change_id": change["id"],
        "repo": change["repo"],
        "original_sha256": change["original_sha256"],
        "changed_sha256": change["changed_sha256"],
        "diff_sha256": change.get("diff_sha256"),
        "seed_corpus_sha256": repo_entry["seed_sha256"],
        "budget": budget,
    })


def _resolve_in_workspace(workspace: Path, rel: str) -> Path:
    p = (workspace / rel).resolve()
    w = workspace.resolve()
    if p != w and w not in p.parents:
        raise ValueError(f"path escapes workspace: {rel}")
    return p


def verified_comparison_key(workspace: Path, manifest: dict, change: dict, seed: int | None = None) -> str:
    """Recompute the E044 comparison key from the files actually on disk.

    Each method calls this immediately before using its inputs, so a swapped
    binary, diff or seed file is detected instead of trusting manifest labels.
    An explicit seed overrides only the evaluation seed used by multi-seed audits.
    """
    repo_entry = manifest["repos"][change["repo"]]
    actual = {
        "original_sha256": sha256_file(_resolve_in_workspace(workspace, change["original_bin"])),
        "changed_sha256": sha256_file(_resolve_in_workspace(workspace, change["changed_bin"])),
        "diff_sha256": sha256_file(_resolve_in_workspace(workspace, change["diff_file"])),
    }
    actual_seed = sha256_file(_resolve_in_workspace(workspace, repo_entry["seed_file"]))
    expected = {
        "original_sha256": change["original_sha256"],
        "changed_sha256": change["changed_sha256"],
        "diff_sha256": change["diff_sha256"],
    }
    if actual != expected:
        raise RuntimeError(f"input hash mismatch for {change['id']}: {actual} != {expected}")
    if actual_seed != repo_entry["seed_sha256"]:
        raise RuntimeError(f"seed hash mismatch for {change['repo']}")
    actual_change = {**change, **actual}
    actual_repo = {**repo_entry, "seed_sha256": actual_seed}
    budget = manifest["budget"]
    if seed is not None:
        budget = {**budget, "seed": seed}
    return comparison_key(actual_change, actual_repo, budget)


def behave_spec_dir(workspace: Path, repo_id: str, binary_name: str) -> Path:
    return workspace / "behave_specs" / repo_id / "record" / f"behave-{binary_name}"


def capture_help(binary: str) -> str:
    rc, out, err, _ = run_capture([binary, "--help"], timeout=5, env=offline_env(), cwd="/tmp")
    return (out + err).decode("utf-8", "replace")


def prepare_change_inputs(workspace: Path, change: dict, ev_dir: Path) -> dict[str, str]:
    """Materialize inert help texts for the change variant and return hashes only.

    The benchmark's change inputs are the pinned unified diff plus the captured
    --help text of the original and changed binaries. The help texts are read
    by AXIOM as inert files; result metadata records only their hashes.
    """
    diff_path = (workspace / change["diff_file"]).resolve()
    help_old = capture_help(str((workspace / change["original_bin"]).resolve()))
    help_new = capture_help(str((workspace / change["changed_bin"]).resolve()))
    help_old_path = ev_dir / "help_old.txt"
    help_new_path = ev_dir / "help_new.txt"
    write_text(help_old_path, help_old)
    write_text(help_new_path, help_new)
    return {
        "diff_path": str(diff_path),
        "diff_sha256": sha256_file(diff_path),
        "help_old_path": str(help_old_path),
        "help_new_path": str(help_new_path),
        "help_old_sha256": sha256_file(help_old_path),
        "help_new_sha256": sha256_file(help_new_path),
    }


def make_launcher(path: Path, wrapper_bin: Path, binary: Path, timeout_s: float) -> None:
    text = (
        "#!/bin/sh\n"
        f"exec {shlex.quote(str(wrapper_bin))} "
        f"--timeout {shlex.quote(str(timeout_s))} {shlex.quote(str(binary))}\n"
    )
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
    seed_value: int | None = None,
    corpus_root: Path | None = None,
    corpus_rounds: int = 2,
    corpus_cases: int = 64,
) -> dict:
    budget = manifest["budget"]
    effective_seed = budget["seed"] if seed_value is None else seed_value
    comp_key = verified_comparison_key(workspace, manifest, change, seed=effective_seed)
    axiom_bin = str((workspace / manifest["axiom"]["binary"]).resolve())
    wrapper_bin = (workspace / "bin" / "subjectwrap").resolve()
    if not wrapper_bin.is_file():
        raise RuntimeError(f"missing Go subject wrapper: {wrapper_bin}")
    ev_dir = eval_root / variant / change["id"] / f"seed_{effective_seed}"
    if ev_dir.exists():
        shutil.rmtree(ev_dir)
    (ev_dir / "sandbox").mkdir(parents=True)
    orig_bin = workspace / change["original_bin"]
    changed_bin = workspace / change["changed_bin"]
    wrapper_timeout = subject_timeout(manifest)
    launcher_o = ev_dir / "wrap_original"
    launcher_c = ev_dir / "wrap_changed"
    make_launcher(launcher_o, wrapper_bin, orig_bin.resolve(), wrapper_timeout)
    make_launcher(launcher_c, wrapper_bin, changed_bin.resolve(), wrapper_timeout)
    catalog = {
        "subjects": [
            {"id": "original", "path": str(launcher_o.resolve())},
            {"id": "changed", "path": str(launcher_c.resolve())},
        ]
    }
    catalog_path = ev_dir / "catalog.json"
    write_json(catalog_path, catalog)

    meta: dict[str, Any] = {"variant": variant}
    corpus_dir: Path | None = None
    change_inputs: dict[str, str] | None = None
    if variant in ("current", "corpus", "change", "corpus_free"):
        if variant in ("change", "corpus_free"):
            schema = build_free_fields_schema(seed["args_variants"])
            meta.update({"schema_kind": "documented-fields-free", "args_enum": len(seed["args_variants"])})
        else:
            schema = build_fields_schema(seed["args_variants"], seed["stdin_samples"])
            meta.update({
                "schema_kind": "documented-fields",
                "args_enum": len(seed["args_variants"]),
                "stdin_enum": len(seed["stdin_samples"]),
            })
        if variant in ("corpus", "change", "corpus_free"):
            if corpus_root is None:
                raise ValueError("corpus/change variant requires a corpus root")
            corpus_dir = (Path(corpus_root) / change["repo"]).resolve()
            if not corpus_dir.is_dir():
                raise RuntimeError(f"missing materialized corpus directory: {corpus_dir}")
            meta.update({
                "corpus_path": str(corpus_dir),
                "corpus_sha256": sha256_tree([corpus_dir]),
                "corpus_rounds": corpus_rounds,
                "corpus_cases_requested": corpus_cases,
            })
        if variant == "change":
            change_inputs = prepare_change_inputs(workspace, change, ev_dir)
            meta.update({
                "change_diff_sha256": change_inputs["diff_sha256"],
                "change_help_old_sha256": change_inputs["help_old_sha256"],
                "change_help_new_sha256": change_inputs["help_new_sha256"],
            })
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
    inputs_plan: dict[str, Any] = {"schema_sha256": meta["schema_sha256"], "seed": effective_seed}
    if corpus_dir is not None:
        inputs_plan.update({
            "corpus_sha256": meta["corpus_sha256"],
            "corpus_rounds": corpus_rounds,
            "corpus_cases": corpus_cases,
        })
    if change_inputs is not None:
        inputs_plan.update({
            "change_diff_sha256": change_inputs["diff_sha256"],
            "change_help_old_sha256": change_inputs["help_old_sha256"],
            "change_help_new_sha256": change_inputs["help_new_sha256"],
        })
    meta["inputs_sha256"] = sha256_json(inputs_plan)

    env = offline_env({
        "AXIOM_BENCH_SANDBOX": str((ev_dir / "sandbox").resolve()),
        "AXIOM_BENCH_TIMEOUT": str(wrapper_timeout),
    })
    cmd = [
        axiom_bin, "compare",
        "--old", "original", "--new", "changed",
        "--scope", "bench", "--domain", "bench-domain-1",
        "--schema", str(schema_path),
        "--catalog", str(catalog_path),
        "--cases", str(budget["max_cases"]),
        "--seed", str(effective_seed),
        "--max-invocations", str(budget["axiom_max_invocations"]),
        "--deadline-ms", str(budget["axiom_deadline_ms"]),
        "--format", "json",
    ]
    if corpus_dir is not None:
        cmd.extend([
            "--corpus", str(corpus_dir),
            "--corpus-rounds", str(corpus_rounds),
            "--corpus-cases", str(corpus_cases),
        ])
    if change_inputs is not None:
        cmd.extend([
            "--change-diff", change_inputs["diff_path"],
            "--change-help-old", change_inputs["help_old_path"],
            "--change-help-new", change_inputs["help_new_path"],
        ])
    rc, out, err, elapsed = run_capture(
        cmd, cwd=workspace, timeout=budget["axiom_deadline_ms"] / 1000.0 + 30.0, env=env,
    )
    result: dict[str, Any] = {
        "method": f"axiom_{variant}",
        "change_id": change["id"],
        "seed": effective_seed,
        "comparison_key": comp_key,
        "seconds": round(elapsed, 4),
        "exit": rc,
        "detected": None,
        "confirmed": None,
        "status": "error",
        **meta,
    }
    try:
        report = __import__("json").loads(out.decode("utf-8"))
        status = report.get("status", "unknown")
        counts = report.get("counts")
        detected = detected_from_status(status)
        result.update({
            "status": status,
            "verdict_status": status,
            "counts": counts,
            "attempts": report.get("attempts"),
            "detected": detected,
            "confirmed": confirmed_from_observation(detected, counts),
            "differences_observed": differences_observed(counts),
            "report_exit": report.get("exit"),
        })
    except Exception as exc:
        result["stderr_tail"] = (err.decode("utf-8", "replace"))[-400:]
        result["parse_error"] = str(exc)
        result["detected"] = None
    return result


def run_naive(*, change: dict, manifest: dict, workspace: Path) -> dict:
    budget = manifest["budget"]
    comp_key = verified_comparison_key(workspace, manifest, change)
    script = Path(__file__).with_name("naive_diff.py").resolve()
    seed_path = workspace / manifest["repos"][change["repo"]]["seed_file"]
    executed_examples = load_json(seed_path).get("examples", [])[: budget["max_cases"]]
    inputs_sha = sha256_json(executed_examples)
    cmd = [
        sys.executable, str(script),
        "--original", str((workspace / change["original_bin"]).resolve()),
        "--changed", str((workspace / change["changed_bin"]).resolve()),
        "--seed-file", str(seed_path.resolve()),
        "--max-cases", str(budget["max_cases"]),
        "--timeout", str(subject_timeout(manifest)),
    ]
    rc, out, err, elapsed = run_capture(cmd, cwd=workspace, timeout=300, env=offline_env())
    result: dict[str, Any] = {
        "method": "naive_script",
        "change_id": change["id"],
        "seed": budget["seed"],
        "comparison_key": comp_key,
        "inputs_sha256": inputs_sha,
        "exit": rc,
        "seconds": round(elapsed, 4),
        "detected": None,
        "confirmed": None,
        "status": "error",
    }
    try:
        data = __import__("json").loads(out.decode("utf-8"))
        detected = bool(data.get("detected"))
        result.update({
            "status": "diff" if detected else "same",
            "verdict_status": "diff" if detected else "same",
            "detected": detected,
            "confirmed": detected,
            "differences_observed": 1 if detected else 0,
            "cases_run": data.get("cases_run"),
            "diff_count": data.get("diff_count"),
        })
    except Exception as exc:
        result["stderr_tail"] = err.decode("utf-8", "replace")[-400:]
        result["parse_error"] = str(exc)
    return result


def run_behave(*, change: dict, manifest: dict, workspace: Path, eval_root: Path) -> dict:
    budget = manifest["budget"]
    comp_key = verified_comparison_key(workspace, manifest, change)
    behave_bin = str((workspace / manifest["behave"]["binary"]).resolve())
    repo = manifest["repos"][change["repo"]]
    spec_dir = behave_spec_dir(workspace, change["repo"], repo["binary_name"])
    runner = Path(__file__).with_name("behave_runner.py").resolve()
    run_dir = eval_root / "behave" / change["id"]
    behave_timeout = budget["axiom_deadline_ms"] / 1000.0
    cmd = [
        sys.executable, str(runner),
        "--behave-bin", behave_bin,
        "--spec-dir", str(spec_dir.resolve()),
        "--changed-bin", str((workspace / change["changed_bin"]).resolve()),
        "--binary-name", repo["binary_name"],
        "--run-dir", str(run_dir.resolve()),
        "--timeout", str(behave_timeout),
    ]
    rc, out, err, elapsed = run_capture(cmd, cwd=workspace, timeout=behave_timeout + 60.0, env=offline_env())
    result: dict[str, Any] = {
        "method": "behave",
        "change_id": change["id"],
        "seed": budget["seed"],
        "comparison_key": comp_key,
        "inputs_sha256": sha256_tree([spec_dir.resolve()]) if spec_dir.exists() else None,
        "seed_corpus_used": False,
        "exit": rc,
        "seconds": round(elapsed, 4),
        "detected": None,
        "confirmed": None,
        "status": "error",
    }
    try:
        data = __import__("json").loads(out.decode("utf-8"))
        detected = data.get("detected")
        result.update({
            "status": data.get("status", "error"),
            "verdict_status": data.get("status", "error"),
            "detected": detected,
            "confirmed": detected,
            "differences_observed": 1 if detected is True else 0,
            "pass": data.get("pass"),
            "fail": data.get("fail"),
            "skip": data.get("skip"),
            "error": data.get("error"),
        })
    except Exception as exc:
        result["stderr_tail"] = err.decode("utf-8", "replace")[-400:]
        result["parse_error"] = str(exc)
    return result
