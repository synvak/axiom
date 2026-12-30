#!/usr/bin/env python3
"""Naive differential comparison script: run ORIGINAL and CHANGED on the same fixed examples."""
import argparse
import hashlib
import json
import subprocess
import sys
import time


def run(binary, args, stdin, timeout):
    try:
        p = subprocess.run([binary, *args], input=stdin.encode(), capture_output=True, timeout=timeout, cwd="/tmp")
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, b"", b"[timeout]"
    except OSError as exc:
        return 127, b"", str(exc).encode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True)
    ap.add_argument("--changed", required=True)
    ap.add_argument("--seed-file", required=True)
    ap.add_argument("--max-cases", type=int, default=100)
    ap.add_argument("--timeout", type=float, default=2.0)
    a = ap.parse_args()
    t0 = time.monotonic()
    seed = json.load(open(a.seed_file, encoding="utf-8"))
    examples = seed.get("examples", [])[: a.max_cases]
    diffs = []
    cases = 0
    for i, ex in enumerate(examples):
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
