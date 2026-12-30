#!/usr/bin/env python3
"""AXIOM subject wrapper for the detector bench.

Usage: wrapper.py <subject-binary>
Reads one strict JSON object from stdin. Accepted shapes:
  {"args": "<shell-like CLI args>", "stdin": "<text>"}
  {"payload": "<JSON string of {args, stdin}>"}
Writes one JSON object {"exit": int, "stdout": str, "stderr": str} to stdout.
"""
import json
import os
import shlex
import subprocess
import sys

MAX_OUTPUT_BYTES = 200_000
TIMEOUT_S = float(os.environ.get("AXIOM_BENCH_TIMEOUT", "2"))
SANDBOX = os.environ.get("AXIOM_BENCH_SANDBOX", "/tmp")


def decode(data: bytes) -> str:
    if len(data) > MAX_OUTPUT_BYTES:
        data = data[:MAX_OUTPUT_BYTES]
    return data.decode("utf-8", "replace")


def main() -> None:
    binary = sys.argv[1]
    try:
        obj = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if "payload" in obj:
            obj = json.loads(obj["payload"])
        args = shlex.split(obj.get("args", ""))
        stdin = obj.get("stdin", "").encode("utf-8")
    except Exception as exc:
        print(json.dumps({"exit": 127, "stdout": "", "stderr": f"bad wrapper input: {exc}"}))
        return
    try:
        proc = subprocess.run(
            [binary, *args],
            input=stdin,
            cwd=SANDBOX,
            capture_output=True,
            timeout=TIMEOUT_S,
        )
        out = {"exit": proc.returncode, "stdout": decode(proc.stdout), "stderr": decode(proc.stderr)}
    except subprocess.TimeoutExpired:
        out = {"exit": 124, "stdout": "", "stderr": "timeout"}
    except OSError as exc:
        out = {"exit": 127, "stdout": "", "stderr": str(exc)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
