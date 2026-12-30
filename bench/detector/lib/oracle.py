"""Independent differential truth oracle (generation side only, never called by evaluate)."""
from __future__ import annotations

import hashlib
import tempfile
from typing import Any

from .common import run_capture, subject_env


def outcome(binary: str, args: list[str], stdin: str, timeout: float = 2.0) -> tuple[int, bytes, bytes]:
    with tempfile.TemporaryDirectory(prefix="axiom-oracle-") as workdir:
        rc, out, err, _ = run_capture([binary, *args], stdin=stdin, timeout=timeout, env=subject_env(), cwd=workdir)
    return rc, out, err


def _triple(o: tuple[int, bytes, bytes]) -> dict[str, Any]:
    rc, out, err = o
    return {
        "exit": rc,
        "stdout_sha256": hashlib.sha256(out).hexdigest(),
        "stderr_sha256": hashlib.sha256(err).hexdigest(),
        "stdout_len": len(out),
        "stderr_len": len(err),
    }


def stable_probes(
    probes: list[dict],
    original_bin: str,
    stability_runs: int = 3,
    timeout: float = 2.0,
) -> list[dict]:
    """Keep only probes whose original output is identical across `stability_runs` runs."""
    stable: list[dict] = []
    for p in probes:
        outs = []
        timed_out = False
        for _ in range(stability_runs):
            o = outcome(original_bin, list(p["args"]), p["stdin"], timeout)
            if o[0] == 124:
                timed_out = True
                break
            outs.append(o)
        if timed_out or any(o != outs[0] for o in outs[1:]):
            continue
        stable.append(p)
    return stable


def find_witness(
    original_bin: str,
    changed_bin: str,
    probes: list[dict],
    *,
    timeout: float = 2.0,
    confirm_runs: int = 2,
) -> dict | None:
    """Return the first stable, repeatable behavioral difference between two binaries."""
    for p in probes:
        args = list(p["args"])
        stdin = p["stdin"]
        try:
            orig = outcome(original_bin, args, stdin, timeout)
            changed = outcome(changed_bin, args, stdin, timeout)
        except Exception:
            continue
        if orig == changed:
            continue
        # Confirm both sides are repeatable before trusting the witness.
        ok = True
        for _ in range(confirm_runs - 1):
            if outcome(original_bin, args, stdin, timeout) != orig:
                ok = False
                break
            if outcome(changed_bin, args, stdin, timeout) != changed:
                ok = False
                break
        if not ok:
            continue
        return {
            "probe": p.get("name", ""),
            "args": args,
            "stdin": stdin,
            "original": _triple(orig),
            "changed": _triple(changed),
        }
    return None
