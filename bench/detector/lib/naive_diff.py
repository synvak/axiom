#!/usr/bin/env python3
"""Naive differential comparison script: run ORIGINAL and CHANGED on the same fixed examples."""
import argparse
import hashlib
import json
import shlex
import sys
import tempfile
import time

from common import run_capture, subject_env


def run(binary, args, stdin, timeout):
    with tempfile.TemporaryDirectory(prefix="axiom-naive-") as workdir:
        rc, out, err, _ = run_capture(
            [binary, *args], stdin=stdin, timeout=timeout, cwd=workdir, env=subject_env()
        )
    return rc, out, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True)
    ap.add_argument("--changed", required=True)
    ap.add_argument("--seed-file", required=True)
    ap.add_argument("--max-cases", type=int, default=100)
    ap.add_argument("--timeout", type=float, default=2.0)
    a = ap.parse_args()
    t0 = time.monotonic()
    with open(a.seed_file, encoding="utf-8") as fh:
        seed = json.load(fh)
    examples = seed.get("examples", [])[: a.max_cases]
    diffs = []
    cases = 0
    for i, ex in enumerate(examples):
        try:
            args = shlex.split(ex["args"]) if ex["args"] else []
        except ValueError:
            args = ex["args"].split() if ex["args"] else []
        stdin = ex["stdin"]
        o = run(a.original, args, stdin, a.timeout)
        c = run(a.changed, args, stdin, a.timeout)
        cases += 1
        if o != c:
            diffs.append({
                "case": i,
                "orig_exit": o[0],
                "changed_exit": c[0],
                "orig_stdout_sha256": hashlib.sha256(o[1]).hexdigest(),
                "changed_stdout_sha256": hashlib.sha256(c[1]).hexdigest(),
            })
    out = {
        "method": "naive_script",
        "cases_run": cases,
        "diff_count": len(diffs),
        "detected": bool(diffs),
        "first_diff": diffs[0] if diffs else None,
        "seconds": round(time.monotonic() - t0, 4),
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
