#!/usr/bin/env python3
"""Comparable free tool adapter: run `behave diff <spec> --impl ./<name> --json` for one change."""
import argparse
import json
import os
import shutil
import sys

from common import run_capture, subject_env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--behave-bin", required=True)
    ap.add_argument("--spec-dir", required=True)
    ap.add_argument("--changed-bin", required=True)
    ap.add_argument("--binary-name", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--timeout", type=float, default=120.0)
    a = ap.parse_args()
    os.makedirs(a.run_dir, exist_ok=True)
    target = os.path.join(a.run_dir, a.binary_name)
    if os.path.lexists(target):
        os.unlink(target)
    try:
        os.link(a.changed_bin, target)
    except OSError:
        shutil.copy2(a.changed_bin, target)
    rc, out_b, err_b, elapsed = run_capture(
        [a.behave_bin, "diff", a.spec_dir, "--impl", f"./{a.binary_name}", "--json"],
        cwd=a.run_dir,
        timeout=a.timeout,
        env=subject_env(),
    )
    raw = out_b.decode("utf-8", "replace")
    try:
        data = json.loads(raw)
        fail = int(data.get("fail", 0))
        error = int(data.get("error", 0))
        passed = int(data.get("pass", 0))
        skip = int(data.get("skip", 0))
        if rc not in (0, 1) or (fail == 0 and error == 0 and passed == 0):
            status = "error"
            detected = None
        elif fail > 0:
            status = "diff"
            detected = True
        elif error > 0:
            status = "error"
            detected = None
        else:
            status = "same"
            detected = False
        out = {
            "method": "behave",
            "detected": detected,
            "status": status,
            "pass": passed,
            "fail": fail,
            "skip": skip,
            "error": error,
            "exit": rc,
            "seconds": round(elapsed, 4),
        }
    except Exception as exc:
        out = {
            "method": "behave",
            "detected": None,
            "status": "error",
            "error_text": f"bad behave json: {exc}; raw={raw[-300:]}; stderr={err_b.decode('utf-8', 'replace')[-300:]}",
            "exit": rc,
            "seconds": round(elapsed, 4),
        }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
