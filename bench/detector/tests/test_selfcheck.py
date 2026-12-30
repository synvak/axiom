"""Self-checks for the AXIOM detector measurement bench (outside Blood).

Run from `producto/`:

    PYTHONPATH=bench/detector python3 -m unittest discover -s bench/detector/tests -v
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from lib.adapters.base import RepoAdapter, build_free_fields_schema, build_ideas_probes, extract_change_words
from lib.common import (
    count_lines,
    ensure_sealed_outside_workspace,
    run_capture,
    sha256_file,
    sha256_tree,
)
from lib.corpus_fixture import materialize
from lib.evaluate import ALL_METHODS
from lib.join import adapter_lines, build_report, markdown_report, validate_comparison
from lib.methods import (
    behave_spec_dir,
    comparison_key,
    detected_from_status,
    differences_observed,
    prepare_change_inputs,
    subject_timeout,
)
from lib.mutations import (
    classify_test_output,
    evaluate_candidate_in_worker,
    load_candidates,
    record_candidate_outcome,
)
from lib.oracle import find_witness, outcome, stable_probes
from lib.setup_env import DETECTOR_DIR, build_subjectwrap


def process_is_alive(pid: int, proc_root: Path = Path("/proc")) -> bool:
    """Return False for absent or zombie/dead processes.

    In sandboxes where PID 1 does not reap orphans, a SIGKILLed child remains as a
    zombie under /proc/<pid>; existence alone is not proof of a surviving process.
    """
    try:
        stat = (proc_root / str(pid) / "stat").read_text(encoding="utf-8")
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return False
    rparen = stat.rfind(")")
    if rparen < 0:
        return False
    fields = stat[rparen + 1 :].strip().split()
    return bool(fields) and fields[0] not in {"Z", "X", "x"}


FIXTURE_GO = """package main

func Add(a, b int) int { return a + b }

func One() int { return 1 }

func Untested() int { return 100 }

func main() {}
"""

FIXTURE_TEST = """package main

import "testing"

func TestAdd(t *testing.T) {
	if Add(2, 3) != 5 {
		t.Fatal("bad sum")
	}
}
"""


class FixtureAdapter(RepoAdapter):
    id = "fixture"
    binary_name = "fixturebin"
    build_cmd = ["go", "build", "-o", "{out}", "."]
    test_cmd = ["go", "test", "./..."]


def _build_gomutate(out: Path) -> Path:
    src = DETECTOR_DIR / "tools" / "gomutate"
    subprocess.run(
        ["go", "build", "-o", str(out), "."],
        cwd=str(src),
        check=True,
        capture_output=True,
        env={**os.environ, "GOPROXY": "off", "GOSUMDB": "off", "GOFLAGS": ""},
    )
    return out


def _make_go_fixture(root: Path) -> Path:
    root.mkdir(parents=True)
    (root / "go.mod").write_text("module example.com/benchfixture\n\ngo 1.21\n", encoding="utf-8")
    (root / "calc.go").write_text(FIXTURE_GO, encoding="utf-8")
    (root / "calc_test.go").write_text(FIXTURE_TEST, encoding="utf-8")
    return root


class E043TestRedDiscardTest(unittest.TestCase):
    def test_red_test_candidate_is_discarded_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = _make_go_fixture(base / "repo")
            gomutate = _build_gomutate(base / "gomutate")
            candidates = load_candidates(str(gomutate), str(repo))
            red = next(c for c in candidates if c["kind"] == "binop:+->-" and c["old"] == "+")
            green = next(c for c in candidates if c["kind"] == "int" and c["old"] == "100")

            worker = base / "worker"
            worker.mkdir()
            for name in ("go.mod", "calc.go", "calc_test.go"):
                (worker / name).write_bytes((repo / name).read_bytes())
            original = (worker / "calc.go").read_bytes()
            adapter = FixtureAdapter(str(worker))

            red_result = evaluate_candidate_in_worker(
                worker, adapter, red, base / "bins" / "red" / "fixturebin", test_timeout=20.0
            )
            self.assertFalse(red_result["green"])
            self.assertEqual(red_result["status"], "test_red")
            self.assertEqual((worker / "calc.go").read_bytes(), original)

            stats = {"test_red": 0, "compile_error": 0, "timeout": 0, "other_error": 0}
            discards: list[dict] = []
            self.assertTrue(record_candidate_outcome(stats, discards, red_result))
            self.assertEqual(stats["test_red"], 1)
            self.assertEqual(discards[-1]["status"], "test_red")
            self.assertEqual(discards[-1]["candidate_index"], red["index"])

            green_result = evaluate_candidate_in_worker(
                worker, adapter, green, base / "bins" / "green" / "fixturebin", test_timeout=20.0
            )
            self.assertTrue(green_result["green"])
            self.assertTrue((base / "bins" / "green" / "fixturebin").is_file())
            self.assertFalse(record_candidate_outcome(stats, discards, green_result))
            self.assertEqual(stats["test_red"], 1)
            self.assertFalse((base / "bins" / "red" / "fixturebin").exists())

    def test_gomutate_emits_unique_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            repo = _make_go_fixture(base / "repo")
            gomutate = _build_gomutate(base / "gomutate")
            candidates = load_candidates(str(gomutate), str(repo))
            keys = [(c["file"], c["start"], c["end"], c["new"]) for c in candidates]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertTrue(any(c["kind"] == "int" and c["old"] == "1" and c["new"] == "0" for c in candidates))
            binop = next(c for c in candidates if c["kind"] == "binop:+->-")
            self.assertEqual(binop["line"], 3)

    def test_compile_error_and_timeout_are_not_test_red(self) -> None:
        setup_failed = (
            "FAIL\texample.com/x [setup failed]\n"
            "# example.com/x\n./identifier.go:7:2: no required module provides package fmtx\n"
        )
        self.assertEqual(classify_test_output(1, setup_failed), "compile_error")
        self.assertEqual(classify_test_output(2, "# example.com/x\n./x.go:1:1: syntax error"), "compile_error")
        self.assertEqual(classify_test_output(1, "--- FAIL: TestAdd (0.00s)\n"), "test_red")
        self.assertEqual(classify_test_output(124, "[bench timeout]\n"), "timeout")
        self.assertEqual(classify_test_output(0, "ok\texample.com/x\t0.01s\n"), "green")


class E044ComparisonKeyTest(unittest.TestCase):
    def _manifest(self) -> dict:
        return {
            "bench_version": "0.2.2",
            "config_sha256": "frozen-config-hash",
            "generation_seed": 424242,
            "oracle_seed": 7,
            "budget": {"max_cases": 10, "seed": 42},
            "axiom": {"version": "0.2.1", "sha256": "a"},
            "behave": {"version": "0.1.8", "sha256": "b"},
            "repos": {"gron": {"seed_sha256": "seed-hash"}},
            "changes": [
                {
                    "id": "gron-01",
                    "repo": "gron",
                    "original_sha256": "orig-hash",
                    "changed_sha256": "changed-hash",
                    "diff_sha256": "diff-hash",
                }
            ],
        }

    def _truth(self) -> dict:
        return {
            "generation_seed": 424242,
            "oracle_seed": 7,
            "config_sha256": "frozen-config-hash",
            "changes": [
                {
                    "id": "gron-01",
                    "repo": "gron",
                    "truth": "breaking",
                    "diff_sha256": "diff-hash",
                    "binary_sha256": "changed-hash",
                    "mutation": {"kind": "binop:+->-", "file": "main.go", "line": 12},
                }
            ],
        }

    def test_methods_with_different_inputs_are_annulled(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        expected = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        rows = [
            {
                "method": "axiom_current",
                "change_id": "gron-01",
                "comparison_key": expected,
                "detected": True,
                "status": "needs_decision",
                "seconds": 1.0,
            },
            {
                "method": "naive_script",
                "change_id": "gron-01",
                "comparison_key": "some-other-inputs",
                "detected": False,
                "status": "same",
                "seconds": 0.5,
            },
        ]
        rows_by_method = {r["method"]: r for r in rows}
        info = validate_comparison(change, rows_by_method, manifest)
        self.assertFalse(info["valid"])
        self.assertEqual(info["reason"], "inputs_mismatch")

        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td)
            (workspace / "generation").mkdir()
            (workspace / "generation" / "discards_gron.json").write_text(
                json.dumps(
                    {
                        "stats": {"test_red": 2, "compile_error": 1, "unproven_discard": 3},
                        "discards": [{"status": "test_red", "candidate_index": 4, "file": "main.go", "line": 2, "kind": "binop"}],
                    }
                ),
                encoding="utf-8",
            )
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current", "naive_script"], "results": rows},
                self._truth(),
                workspace,
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        self.assertEqual(report["e044"]["annulled_count"], 1)
        self.assertEqual(report["seeds"], {"generation": 424242, "oracle": 7, "evaluation": 42})
        self.assertEqual(report["config_sha256"], "frozen-config-hash")
        cell = report["changes"][0]
        self.assertFalse(cell["comparison_valid"])
        self.assertEqual(cell["methods"]["axiom_current"]["class"], "anulada")
        self.assertEqual(cell["methods"]["naive_script"]["class"], "anulada")
        self.assertEqual(report["metrics"]["axiom_current"]["changes_compared"], 0)
        self.assertEqual(report["metrics"]["axiom_current"]["breaking_detected"], 0)
        self.assertEqual(report["e043"]["test_red_discarded_total"], 2)
        self.assertEqual(report["e043"]["examples"][0]["repo"], "gron")
        md = markdown_report(report)
        self.assertIn("annulled comparisons = **1**", md)

    def test_matching_inputs_are_scored(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        expected = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        rows = [
            {"method": "axiom_current", "change_id": "gron-01", "comparison_key": expected, "detected": True, "status": "needs_decision", "seconds": 1.0},
            {"method": "naive_script", "change_id": "gron-01", "comparison_key": expected, "detected": False, "status": "same", "seconds": 0.5},
        ]
        rows_by_method = {r["method"]: r for r in rows}
        info = validate_comparison(change, rows_by_method, manifest)
        self.assertTrue(info["valid"])
        self.assertEqual(info["reason"], "same_inputs")
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current", "naive_script"], "results": rows},
                self._truth(),
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        self.assertEqual(report["e044"]["annulled_count"], 0)
        self.assertEqual(report["changes"][0]["methods"]["axiom_current"]["class"], "acierto")
        self.assertEqual(report["changes"][0]["methods"]["naive_script"]["class"], "fallo")
        self.assertEqual(report["metrics"]["axiom_current"]["breaking_detected"], 1)

    def test_missing_method_is_no_verdict_not_annulled(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        expected = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        row = {"method": "axiom_current", "change_id": "gron-01", "comparison_key": expected, "detected": True, "status": "needs_decision", "seconds": 1.0}
        info = validate_comparison(change, {"axiom_current": row}, manifest)
        self.assertTrue(info["valid"])
        rows = [row, {"method": "naive_script", "change_id": "gron-01", "comparison_key": expected, "detected": None, "status": "error", "seconds": 0.0}]
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current", "naive_script"], "results": rows},
                self._truth(),
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        self.assertEqual(report["metrics"]["naive_script"]["no_verdict"], 1)

    def test_partial_campaign_difference_is_visible_without_official_verdict(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        expected = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        rows = [
            {
                "method": "axiom_current",
                "change_id": "gron-01",
                "seed": 42,
                "comparison_key": expected,
                "detected": None,
                "confirmed": True,
                "status": "inconclusive",
                "counts": {"needs_decision": 2, "violation": 0, "planned": 100, "skipped": 74},
                "seconds": 1.0,
            },
            {
                "method": "naive_script",
                "change_id": "gron-01",
                "seed": 42,
                "comparison_key": expected,
                "detected": False,
                "confirmed": False,
                "status": "same",
                "seconds": 0.5,
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current", "naive_script"], "results": rows},
                self._truth(),
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        cell = report["changes"][0]["methods"]["axiom_current"]
        self.assertEqual(cell["class"], "acierto")
        self.assertEqual(cell["verdict_class"], "sin_veredicto")
        mm = report["metrics"]["axiom_current"]
        self.assertEqual(mm["breaking_detected"], 1)
        self.assertEqual(mm["verdict_breaking_detected"], 0)
        self.assertEqual(mm["no_verdict"], 0)
        self.assertEqual(mm["verdict_no_verdict"], 1)
        md = markdown_report(report)
        self.assertIn("(parcial)", md)
        self.assertIn("Summary by repo", md)

    def _two_change_fixture(self) -> tuple[dict, dict]:
        manifest = self._manifest()
        manifest["changes"].append({
            "id": "gron-02",
            "repo": "gron",
            "original_sha256": "orig-hash-2",
            "changed_sha256": "changed-hash-2",
            "diff_sha256": "diff-hash-2",
        })
        truth = self._truth()
        truth["changes"].append({
            "id": "gron-02",
            "repo": "gron",
            "truth": "breaking",
            "diff_sha256": "diff-hash-2",
            "binary_sha256": "changed-hash-2",
            "mutation": {"kind": "int", "file": "main.go", "line": 20},
        })
        return manifest, truth

    def test_multiseed_missing_change_rows_stay_in_denominator(self) -> None:
        manifest, truth = self._two_change_fixture()
        change1, change2 = manifest["changes"]
        key1_42 = comparison_key(change1, manifest["repos"]["gron"], manifest["budget"])
        key2_42 = comparison_key(change2, manifest["repos"]["gron"], manifest["budget"])
        key1_43 = comparison_key(change1, manifest["repos"]["gron"], {**manifest["budget"], "seed": 43})
        rows = [
            {"method": "axiom_current", "change_id": "gron-01", "seed": 42, "comparison_key": key1_42, "detected": True, "confirmed": True, "status": "needs_decision", "seconds": 1.0},
            {"method": "axiom_current", "change_id": "gron-02", "seed": 42, "comparison_key": key2_42, "detected": False, "confirmed": False, "status": "observed_ok", "seconds": 1.0},
            {"method": "axiom_current", "change_id": "gron-01", "seed": 43, "comparison_key": key1_43, "detected": True, "confirmed": True, "status": "needs_decision", "seconds": 1.0},
        ]
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {
                    "format": "axiom-detector-bench-results/1",
                    "methods": ["axiom_current"],
                    "evaluation_seeds": [42, 43],
                    "results": rows,
                },
                truth,
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        vm = report["multiseed"]["by_method"]["axiom_current"]
        self.assertEqual(vm["seeds_used"], 2)
        by_seed = {r["seed"]: r for r in vm["by_seed"]}
        self.assertEqual(by_seed[43]["breaking"], 2)
        self.assertEqual(by_seed[43]["breaking_detected"], 1)
        self.assertEqual(by_seed[43]["detection_rate_pct"], 50.0)
        self.assertEqual(vm["detection_rate_mean_pct"], 50.0)
        self.assertEqual(report["e044"]["annulled_count"], 0)

    def test_multiseed_annulments_count_against_comparisons_checked(self) -> None:
        manifest, truth = self._two_change_fixture()
        rows = [
            {
                "method": "axiom_current",
                "change_id": change["id"],
                "seed": seed,
                "comparison_key": "bad-inputs",
                "detected": True,
                "confirmed": True,
                "status": "needs_decision",
                "seconds": 1.0,
            }
            for seed in (42, 43)
            for change in manifest["changes"]
        ]
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {
                    "format": "axiom-detector-bench-results/1",
                    "methods": ["axiom_current"],
                    "evaluation_seeds": [42, 43],
                    "results": rows,
                },
                truth,
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        self.assertEqual(report["e044"]["changes_checked"], 2)
        self.assertEqual(report["e044"]["comparisons_checked"], 4)
        self.assertEqual(report["e044"]["annulled_count"], 4)
        self.assertIn("change/seed comparisons checked = 4", markdown_report(report))

    def test_neutral_confirmed_without_official_verdict_is_false_alarm(self) -> None:
        manifest = self._manifest()
        truth = self._truth()
        truth["changes"][0]["truth"] = "neutral"
        truth["changes"][0].pop("mutation", None)
        change = manifest["changes"][0]
        key = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        row = {
            "method": "axiom_current",
            "change_id": "gron-01",
            "seed": 42,
            "comparison_key": key,
            "detected": None,
            "confirmed": True,
            "status": "inconclusive",
            "counts": {"needs_decision": 1, "violation": 0, "planned": 100, "skipped": 74},
            "seconds": 1.0,
        }
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current"], "results": [row]},
                truth,
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        cell = report["changes"][0]["methods"]["axiom_current"]
        self.assertEqual(cell["class"], "falsa_alarma")
        self.assertEqual(cell["verdict_class"], "sin_veredicto")
        mm = report["metrics"]["axiom_current"]
        self.assertEqual(mm["false_alarms"], 1)
        self.assertEqual(mm["neutral_with_verdict"], 0)
        self.assertEqual(mm["no_verdict"], 0)
        self.assertEqual(mm["verdict_no_verdict"], 1)

    def test_multiseed_audit_reports_per_seed_range(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        key42 = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        key43 = comparison_key(change, manifest["repos"]["gron"], {**manifest["budget"], "seed": 43})
        rows = [
            {"method": "axiom_current", "change_id": "gron-01", "seed": 42, "comparison_key": key42, "detected": True, "confirmed": True, "status": "needs_decision", "seconds": 1.0},
            {"method": "axiom_current", "change_id": "gron-01", "seed": 43, "comparison_key": key43, "detected": False, "confirmed": False, "status": "observed_ok", "seconds": 1.0},
        ]
        with tempfile.TemporaryDirectory() as td:
            report = build_report(
                manifest,
                {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current"], "results": rows},
                self._truth(),
                Path(td),
                {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
            )
        self.assertEqual(report["evaluation_seeds"], [42, 43])
        self.assertEqual(report["metrics"]["axiom_current"]["breaking_detected"], 1)
        vm = report["multiseed"]["by_method"]["axiom_current"]
        self.assertEqual(vm["seeds_used"], 2)
        self.assertEqual(vm["detection_rate_mean_pct"], 50.0)
        self.assertEqual(vm["detection_rate_min_pct"], 0.0)
        self.assertEqual(vm["detection_rate_max_pct"], 100.0)
        md = markdown_report(report)
        self.assertIn("Multi-seed audit", md)

    def test_duplicate_result_rows_are_rejected(self) -> None:
        manifest = self._manifest()
        change = manifest["changes"][0]
        expected = comparison_key(change, manifest["repos"]["gron"], manifest["budget"])
        row = {
            "method": "axiom_current",
            "change_id": "gron-01",
            "comparison_key": expected,
            "detected": True,
            "status": "needs_decision",
            "seconds": 1.0,
        }
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(RuntimeError, r"duplicate result row"):
                build_report(
                    manifest,
                    {"format": "axiom-detector-bench-results/1", "methods": ["axiom_current"], "results": [row, dict(row)]},
                    self._truth(),
                    Path(td),
                    {"truth_sha256": "t", "results_sha256": "r", "manifest_sha256": "m", "manifest_truth_sha256": "t"},
                )

class CorpusFixtureTest(unittest.TestCase):
    def test_materialized_corpus_is_deterministic_and_skips_synthetic(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td) / "work"
            (workspace / "seed").mkdir(parents=True)
            repo = workspace / "repos" / "demo"
            (repo / "testdata").mkdir(parents=True)
            real_input = '{"a":1}'
            (repo / "testdata" / "case.json").write_text(real_input, encoding="utf-8")
            (workspace / "seed" / "demo.json").write_text(
                json.dumps(
                    {
                        "examples": [
                            {"args": "", "stdin": real_input},
                            {"args": "--x", "stdin": '{"synthetic":true}'},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            out = workspace / "corpus"
            first = materialize(workspace, out)
            second = materialize(workspace, out)
            self.assertEqual(first["sha256"], second["sha256"])
            repo_summary = first["repos"][0]
            self.assertEqual(repo_summary["files"], 1)
            self.assertEqual(repo_summary["skipped_synthetic_examples"], 1)
            self.assertEqual(repo_summary["origins"][0]["source"], "testdata/case.json")
            self.assertEqual(repo_summary["origins"][0]["bucket"], "tests")
            files = sorted((out / "demo" / "tests").rglob("*.json"))
            self.assertEqual(len(files), 1)
            wrapper = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertEqual(wrapper, {"args": "", "stdin": real_input})

    def test_materialized_corpus_cannot_write_into_product_repo(self) -> None:
        from lib.setup_env import PRODUCT_DIR

        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td)
            (workspace / "seed").mkdir()
            with self.assertRaises(ValueError):
                materialize(workspace, PRODUCT_DIR / "target" / "bad-corpus")


class ChangeInputsFixtureTest(unittest.TestCase):
    def test_prepare_change_inputs_writes_only_hashed_help_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            workspace = Path(td) / "work"
            ev_dir = workspace / "eval" / "change" / "demo-01"
            ev_dir.mkdir(parents=True)
            for name, text in (("original", "Usage: old --help"), ("changed", "Usage: new --help")):
                binary = workspace / "bins" / name / "demo"
                binary.parent.mkdir(parents=True)
                binary.write_text(f"#!/bin/sh\necho '{text}'\n", encoding="utf-8")
                binary.chmod(0o755)
            diff = workspace / "changes" / "demo-01.diff"
            diff.parent.mkdir(parents=True)
            diff.write_text("--- a\n+++ b\n-old\n+new\n", encoding="utf-8")
            change = {
                "id": "demo-01",
                "original_bin": "bins/original/demo",
                "changed_bin": "bins/changed/demo",
                "diff_file": "changes/demo-01.diff",
                "diff_sha256": sha256_file(diff),
            }
            first = prepare_change_inputs(workspace, change, ev_dir)
            second = prepare_change_inputs(workspace, change, ev_dir)
            self.assertEqual(first, second)
            self.assertEqual(first["diff_sha256"], sha256_file(diff))
            self.assertEqual(first["help_old_sha256"], sha256_file(ev_dir / "help_old.txt"))
            self.assertEqual(first["help_new_sha256"], sha256_file(ev_dir / "help_new.txt"))
            self.assertEqual((ev_dir / "help_old.txt").read_text(encoding="utf-8"), "Usage: old --help\n")
            self.assertEqual((ev_dir / "help_new.txt").read_text(encoding="utf-8"), "Usage: new --help\n")
            self.assertNotIn("usage", json.dumps(first, sort_keys=True).lower())

    def test_axiom_change_method_is_registered(self) -> None:
        self.assertIn("axiom_change", ALL_METHODS)
        self.assertIn("axiom_corpus", ALL_METHODS)
        self.assertIn("axiom_corpus_free", ALL_METHODS)

    def test_free_fields_schema_opens_stdin_and_keeps_recorded_args(self) -> None:
        schema = build_free_fields_schema(["--a", "--b"])
        props = schema["properties"]
        self.assertEqual(props["args"], {"type": "string", "enum": ["--a", "--b"]})
        self.assertEqual(props["stdin"], {"type": "string", "minLength": 0, "maxLength": 8192})
        self.assertEqual(schema["required"], ["args", "stdin"])
        self.assertFalse(schema["additionalProperties"])


class BenchContractTest(unittest.TestCase):
    def test_axiom_corpus_free_adapter_lines_include_corpus_fixture(self) -> None:
        fixture_lines = count_lines(DETECTOR_DIR / "lib" / "corpus_fixture.py")
        self.assertEqual(
            adapter_lines("axiom_corpus_free", "gron"),
            adapter_lines("axiom_current", "gron") + fixture_lines,
        )
        self.assertEqual(
            adapter_lines("axiom_corpus_free", "minify"),
            adapter_lines("axiom_current", "minify") + fixture_lines,
        )

    def test_axiom_change_adapter_lines_include_corpus_fixture(self) -> None:
        fixture_lines = count_lines(DETECTOR_DIR / "lib" / "corpus_fixture.py")
        self.assertEqual(
            adapter_lines("axiom_change", "gron"),
            adapter_lines("axiom_current", "gron") + fixture_lines,
        )
        self.assertEqual(
            adapter_lines("axiom_change", "minify"),
            adapter_lines("axiom_current", "minify") + fixture_lines,
        )

    def test_axiom_corpus_adapter_lines_include_corpus_fixture(self) -> None:
        fixture_lines = count_lines(DETECTOR_DIR / "lib" / "corpus_fixture.py")
        self.assertEqual(
            adapter_lines("axiom_corpus", "gron"),
            adapter_lines("axiom_current", "gron") + fixture_lines,
        )
        self.assertEqual(
            adapter_lines("axiom_corpus", "minify"),
            adapter_lines("axiom_current", "minify") + fixture_lines,
        )

    def test_detected_from_status_keeps_no_verdict_none(self) -> None:
        self.assertTrue(detected_from_status("needs_decision"))
        self.assertTrue(detected_from_status("violation"))
        self.assertFalse(detected_from_status("observed_ok"))
        self.assertIsNone(detected_from_status("inconclusive"))
        self.assertIsNone(detected_from_status("error"))

    def test_comparison_key_covers_diff_and_budget(self) -> None:
        change = {
            "id": "gron-01",
            "repo": "gron",
            "original_sha256": "orig",
            "changed_sha256": "changed",
            "diff_sha256": "diff-a",
        }
        repo = {"seed_sha256": "seed"}
        budget = {"max_cases": 10, "seed": 42}
        base = comparison_key(change, repo, budget)
        self.assertNotEqual(base, comparison_key({**change, "diff_sha256": "diff-b"}, repo, budget))
        self.assertNotEqual(base, comparison_key(change, repo, {**budget, "seed": 43}))

    def test_behave_spec_dir_includes_record_directory(self) -> None:
        self.assertEqual(
            behave_spec_dir(Path("/work"), "minify", "minify"),
            Path("/work/behave_specs/minify/record/behave-minify"),
        )

    def test_subject_timeout_is_shared_margin(self) -> None:
        self.assertEqual(subject_timeout({"budget": {"per_call_timeout_s": 2}}), 1.75)

    def test_differences_observed_rejects_booleans(self) -> None:
        self.assertEqual(differences_observed({"needs_decision": True, "violation": False}), 0)
        self.assertEqual(differences_observed({"needs_decision": 2, "violation": 1}), 3)
        self.assertEqual(differences_observed(None), 0)

    def test_wrapper_reports_hashes_and_rejects_bad_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wrapper = build_subjectwrap(Path(td))
            env = {"AXIOM_BENCH_SANDBOX": td}
            rc, out, err, _ = run_capture(
                [str(wrapper), "--timeout", "1", "/bin/cat"],
                stdin='{"args":"","stdin":"hola"}',
                timeout=5,
                env=env,
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out.decode("utf-8"))
            self.assertEqual(data["stdout"], "hola")
            self.assertEqual(data["exit"], 0)
            self.assertFalse(data["truncated"])
            self.assertEqual(len(data["stdout_sha256"]), 64)
            rc_bad, out_bad, _err_bad, _ = run_capture(
                [str(wrapper), "--timeout", "1", "/bin/cat"],
                stdin="not-json",
                timeout=5,
                env=env,
            )
            self.assertNotEqual(rc_bad, 0)
            self.assertEqual(out_bad, b"")
            cwds = []
            for _ in range(2):
                rc_pwd, out_pwd, _err, _ = run_capture(
                    [str(wrapper), "--timeout", "1", "/bin/pwd"],
                    stdin='{"args":"","stdin":""}',
                    timeout=5,
                    env=env,
                )
                self.assertEqual(rc_pwd, 0)
                cwds.append(json.loads(out_pwd.decode("utf-8"))["stdout"].strip())
            self.assertNotEqual(cwds[0], cwds[1])
            self.assertEqual(list(Path(td).glob("axiom-call-*")), [])

    def test_wrapper_payload_truncation_and_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wrapper = build_subjectwrap(Path(td))
            env = {"AXIOM_BENCH_SANDBOX": td}
            payload = json.dumps({"args": "-c 'printf %s hi'", "stdin": ""})
            rc, out, err, _ = run_capture(
                [str(wrapper), "--timeout", "1", "/bin/sh"],
                stdin=json.dumps({"payload": payload}),
                timeout=5,
                env=env,
            )
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out.decode("utf-8"))["stdout"], "hi")

            big = json.dumps({"args": "-c 'yes | head -c 200001'", "stdin": ""})
            rc, out, err, _ = run_capture(
                [str(wrapper), "--timeout", "5", "/bin/sh"],
                stdin=big,
                timeout=10,
                env=env,
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out.decode("utf-8"))
            self.assertTrue(data["truncated"])
            self.assertEqual(len(data["stdout"]), 200000)
            expected = b"y\n" * 100000 + b"y"
            self.assertEqual(len(expected), 200001)
            self.assertEqual(data["stdout_sha256"], hashlib.sha256(expected).hexdigest())

            bad_inputs = [
                '{"args":null,"stdin":""}',
                '{"args":"","stdin":null}',
                json.dumps({"args": "'unterminated", "stdin": ""}),
            ]
            for raw in bad_inputs:
                rc_bad, out_bad, _err_bad, _ = run_capture(
                    [str(wrapper), "--timeout", "1", "/bin/cat"],
                    stdin=raw,
                    timeout=5,
                    env=env,
                )
                self.assertEqual(rc_bad, 2, raw)
                self.assertEqual(out_bad, b"")

            for argv in (
                [str(wrapper), "--timeout", "NaN", "/bin/cat"],
                [str(wrapper), "--timeout", "Inf", "/bin/cat"],
                [str(wrapper), "--timeout", "-1", "/bin/cat"],
                [str(wrapper), "--timeout"],
            ):
                rc_bad, out_bad, _err_bad, _ = run_capture(
                    argv,
                    stdin='{"args":"","stdin":""}',
                    timeout=5,
                    env=env,
                )
                self.assertEqual(rc_bad, 2, argv)
                self.assertEqual(out_bad, b"")

    def test_wrapper_timeout_and_spawn_error_emit_no_comparable_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wrapper = build_subjectwrap(Path(td))
            env = {"AXIOM_BENCH_SANDBOX": td}
            pidfile = Path(td) / "child.pid"
            script = f"sleep 30 & echo $! > {pidfile}; wait"
            rc, out, err, _ = run_capture(
                [str(wrapper), "--timeout", "0.25", "/bin/sh"],
                stdin=json.dumps({"args": f"-c '{script}'", "stdin": ""}),
                timeout=5,
                env=env,
            )
            self.assertEqual(rc, 124)
            self.assertEqual(out, b"", "timeout must not emit a value JSON")
            self.assertIn(b"timeout", err.lower())
            self.assertEqual(list(Path(td).glob("axiom-call-*")), [])
            self.assertTrue(pidfile.is_file())
            pid = int(pidfile.read_text(encoding="utf-8").strip())
            time.sleep(0.2)
            alive = process_is_alive(pid)
            if alive:
                try:
                    os.kill(pid, 9)
                except ProcessLookupError:
                    alive = False
            self.assertFalse(alive, "timed-out wrapper child process survived the group kill")
            rc_missing, out_missing, err_missing, _ = run_capture(
                [str(wrapper), "--timeout", "1", "/nonexistent/axiom-missing-binary"],
                stdin='{"args":"","stdin":""}',
                timeout=5,
                env=env,
            )
            self.assertEqual(rc_missing, 127)
            self.assertEqual(out_missing, b"")
            self.assertTrue(err_missing)
            self.assertEqual(list(Path(td).glob("axiom-call-*")), [])

    def test_sha256_tree_framing_distinguishes_null_content(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            one = root / "one"
            two = root / "two"
            one.mkdir()
            two.mkdir()
            (one / "a").write_bytes(b"\x00b\x00")
            (two / "a").write_bytes(b"")
            (two / "b").write_bytes(b"")
            self.assertNotEqual(sha256_tree([one]), sha256_tree([two]))

    def test_sealed_guard_rejects_workspace_inside_product_repo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "producto"
            workspace = repo / "workspace"
            sealed = root / "sealed"
            workspace.mkdir(parents=True)
            with self.assertRaises(ValueError):
                ensure_sealed_outside_workspace(workspace, sealed, repo)
            with self.assertRaises(ValueError):
                ensure_sealed_outside_workspace(sealed, sealed, repo)


class IdeasProbeTest(unittest.TestCase):
    def test_closed_list_order_and_determinism(self) -> None:
        seed = {
            "examples": [
                {"args": "--json", "stdin": '{"a":1}'},
                {"args": "", "stdin": "plain text\n"},
                {"args": "--ungron", "stdin": 'json.a = 1;\n'},
            ],
            "args_variants": ["", "--json", "--stream"],
        }
        words = extract_change_words(
            "--- a/x\n+++ b/x\n@@\n-oldhelp\n+newhelp \"lit\" 7\n",
            "common oldhelp",
            "common newhelp",
        )
        self.assertLess(words.index("lit"), words.index("7"))
        self.assertLess(words.index("7"), words.index("newhelp"))
        self.assertLess(words.index("newhelp"), words.index("oldhelp"))
        first = build_ideas_probes(seed, words, max_cases=12)
        second = build_ideas_probes(seed, words, max_cases=12)
        self.assertEqual(first, second)
        self.assertLessEqual(len(first), 12)
        origins = [p["origin"] for p in first]
        change_word_positions = [i for i, o in enumerate(origins) if o.startswith("change-word-")]
        other_positions = [i for i, o in enumerate(origins) if not o.startswith("change-word-")]
        if change_word_positions and other_positions:
            self.assertLess(max(change_word_positions), min(other_positions))
        # closed list schema carries complete inputs as enum strings
        from lib.adapters.base import build_payload_schema

        schema = build_payload_schema(first)
        enum = schema["properties"]["payload"]["enum"]
        self.assertEqual(len(enum), len(first))
        self.assertIn('{"args":', enum[0])


class OracleAndCaptureTest(unittest.TestCase):
    def test_run_capture_timeout_kills_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pidfile = Path(td) / "child.pid"
            script = f"sleep 30 & echo $! > {pidfile}; wait"
            rc, out, err, elapsed = run_capture(["sh", "-c", script], timeout=0.3)
            self.assertEqual(rc, 124)
            self.assertIn(b"[bench timeout]", err)
            self.assertLess(elapsed, 5.0)
            self.assertTrue(pidfile.is_file())
            pid = int(pidfile.read_text(encoding="utf-8").strip())
            time.sleep(0.2)
            alive = process_is_alive(pid)
            if alive:
                try:
                    os.kill(pid, 9)
                except ProcessLookupError:
                    alive = False
            self.assertFalse(alive, "timed-out child process survived the group kill")

    def test_process_is_alive_treats_zombie_as_dead(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proc = Path(td)
            (proc / "101").mkdir()
            (proc / "101" / "stat").write_text(
                "101 (sleep 30) Z 1 101 101 0 -1 0\n", encoding="utf-8"
            )
            self.assertFalse(process_is_alive(101, proc))
            (proc / "102").mkdir()
            (proc / "102" / "stat").write_text(
                "102 (weird ) name) R 1 102 102 0 -1 0\n", encoding="utf-8"
            )
            self.assertTrue(process_is_alive(102, proc))
            self.assertFalse(process_is_alive(999, proc))

    def test_run_capture_stdin_and_stdout_are_separate(self) -> None:
        rc, out, err, _ = run_capture(["sh", "-c", "cat; printf e >&2; exit 3"], stdin=b"hello")
        self.assertEqual(rc, 3)
        self.assertEqual(out, b"hello")
        self.assertEqual(err, b"e")

    def test_oracle_witness_and_stability(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            original = root / "original.sh"
            changed = root / "changed.sh"
            unstable = root / "unstable.sh"
            original.write_text("#!/bin/sh\ncat >/dev/null\necho original\n", encoding="utf-8")
            changed.write_text("#!/bin/sh\ncat >/dev/null\necho changed\n", encoding="utf-8")
            unstable.write_text("#!/bin/sh\ndate +%s%N\n", encoding="utf-8")
            for p in (original, changed, unstable):
                p.chmod(0o755)
            probes = [{"name": "p1", "args": [], "stdin": "input"}]
            self.assertIsNone(find_witness(str(original), str(original), probes))
            witness = find_witness(str(original), str(changed), probes)
            self.assertIsNotNone(witness)
            self.assertEqual(witness["probe"], "p1")
            self.assertEqual(witness["original"]["exit"], 0)
            self.assertNotEqual(witness["original"]["stdout_sha256"], witness["changed"]["stdout_sha256"])
            self.assertEqual(len(stable_probes(probes, str(original), 3, 2.0)), 1)
            self.assertEqual(len(stable_probes(probes, str(unstable), 3, 2.0)), 0)

    def test_oracle_outcome_uses_minimal_subject_environment(self) -> None:
        key = "AXIOM_ORACLE_ENV_LEAK"
        previous = os.environ.get(key)
        os.environ[key] = "leaked"
        try:
            with tempfile.TemporaryDirectory() as td:
                probe = Path(td) / "envprobe.sh"
                probe.write_text(
                    f"#!/bin/sh\nprintf '%s' \"${{{key}-unset}}\"\n",
                    encoding="utf-8",
                )
                probe.chmod(0o755)
                rc, out, _err = outcome(str(probe), [], "")
        finally:
            if previous is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = previous
        self.assertEqual(rc, 0)
        self.assertEqual(out, b"unset")

    def test_sealed_dir_must_be_outside_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "workspace"
            ws.mkdir()
            with self.assertRaises(ValueError):
                ensure_sealed_outside_workspace(ws, ws / "sealed")
            with self.assertRaises(ValueError):
                ensure_sealed_outside_workspace(ws, ws)
            ok = Path(td) / "sealed"
            ensure_sealed_outside_workspace(ws, ok)
            ensure_sealed_outside_workspace(ws, Path(td) / "sibling" / "sealed")


class HashHelperTest(unittest.TestCase):
    def test_sha256_file_matches_known_vector(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x"
            p.write_bytes(b"abc")
            self.assertEqual(
                sha256_file(p),
                "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            )


if __name__ == "__main__":
    unittest.main()
