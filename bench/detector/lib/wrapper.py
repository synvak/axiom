#!/usr/bin/env python3
"""AXIOM subject wrapper for the detector bench.

Usage: wrapper.py [--timeout SECONDS] <subject-binary>
Reads one strict JSON object from stdin. Accepted shapes:
  {"args": "<shell-like CLI args>", "stdin": "<text>"}
  {"payload": "<JSON string of {args, stdin}>"}
Writes one JSON object {"exit": int, "stdout": str, "stderr": str, ...} to stdout.
"""
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile

MAX_OUTPUT_BYTES = 200_000
SUBJECT_ENV = {"NO_COLOR": "1", "LC_ALL": "C.UTF-8", "TZ": "UTC"}


def payload(data: bytes) -> tuple[str, str, bool]:
    truncated = len(data) > MAX_OUTPUT_BYTES
    shown = data[:MAX_OUTPUT_BYTES]
    return shown.decode("utf-8", "replace"), hashlib.sha256(data).hexdigest(), truncated


def main() -> int:
    argv = sys.argv[1:]
    timeout_s = float(os.environ.get("AXIOM_BENCH_TIMEOUT", "2"))
    if len(argv) >= 2 and argv[0] == "--timeout":
        try:
            timeout_s = float(argv[1])
        except ValueError:
            print("wrapper: invalid timeout", file=sys.stderr)
            return 2
        argv = argv[2:]
    if not argv:
        print("wrapper: missing subject binary", file=sys.stderr)
        return 2
    binary = argv[0]
    try:
        obj = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("input must be a JSON object")
        if "payload" in obj:
            obj = json.loads(obj["payload"])
        if not isinstance(obj, dict):
            raise ValueError("payload must decode to a JSON object")
        raw_args = obj.get("args", "")
        raw_stdin = obj.get("stdin", "")
        if not isinstance(raw_args, str) or not isinstance(raw_stdin, str):
            raise ValueError("args/stdin must be strings")
        args = shlex.split(raw_args)
        stdin = raw_stdin.encode("utf-8")
    except Exception as exc:
        # Protocol errors must never look like a comparable subject result.
        print(f"wrapper: bad input: {exc}", file=sys.stderr)
        return 2
    sandbox_root = os.environ.get("AXIOM_BENCH_SANDBOX") or os.getcwd()
    try:
        with tempfile.TemporaryDirectory(prefix="axiom-call-", dir=sandbox_root) as call_dir:
            proc = subprocess.Popen(
                [binary, *args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=call_dir,
                env=SUBJECT_ENV,
                start_new_session=True,
            )
            try:
                out_b, err_b = proc.communicate(input=stdin, timeout=timeout_s)
                exit_code = proc.returncode
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                try:
                    proc.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                out_b, err_b = b"", b""
                exit_code = 124
        out_s, out_h, out_t = payload(out_b)
        err_s, err_h, err_t = payload(err_b)
        out = {
            "exit": exit_code,
            "stdout": out_s,
            "stderr": err_s,
            "stdout_sha256": out_h,
            "stderr_sha256": err_h,
            "truncated": out_t or err_t,
        }
    except OSError as exc:
        err_s, err_h, _ = payload(str(exc).encode("utf-8", "replace"))
        out = {
            "exit": 127,
            "stdout": "",
            "stderr": err_s,
            "stdout_sha256": hashlib.sha256(b"").hexdigest(),
            "stderr_sha256": err_h,
            "truncated": False,
        }
    sys.stdout.write(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
