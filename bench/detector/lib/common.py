"""Shared helpers for the AXIOM detector measurement bench (outside Blood)."""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Sequence


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: os.PathLike[str] | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def load_json(path: os.PathLike[str] | str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: os.PathLike[str] | str, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, p)


def write_text(path: os.PathLike[str] | str, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def offline_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.update({
        "GOPROXY": "off",
        "GOSUMDB": "off",
        "GOFLAGS": "",
        "NO_COLOR": "1",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
    })
    if extra:
        env.update(extra)
    return env


def subject_env() -> dict[str, str]:
    """Minimal deterministic environment shared by every benchmark subject invocation."""
    return {"NO_COLOR": "1", "LC_ALL": "C.UTF-8", "TZ": "UTC"}


def run_capture(
    cmd: Sequence[str],
    *,
    cwd: os.PathLike[str] | str | None = None,
    stdin: bytes | str | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, bytes, bytes, float]:
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(
            list(cmd),
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(input=data, timeout=timeout)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            # Kill the whole process group so timed-out Go tests/binaries do not linger.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            try:
                out, err = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
            rc = 124
            out = out or b""
            err = (err or b"") + b"\n[bench timeout]"
    except OSError as exc:
        rc = 127
        out = b""
        err = str(exc).encode("utf-8", "replace")
    return rc, out, err, time.monotonic() - t0


def join_args(args: Sequence[str]) -> str:
    return shlex.join(list(args))


def split_args(args: str) -> list[str]:
    return shlex.split(args)


def count_lines(path: os.PathLike[str] | str) -> int:
    with open(path, "r", encoding="utf-8") as fh:
        return sum(1 for _ in fh)


def sum_lines(paths: Sequence[os.PathLike[str] | str]) -> int:
    return sum(count_lines(p) for p in paths if Path(p).exists())


def ensure_sealed_outside_workspace(workspace: Path, sealed: Path, repo: Path | None = None) -> None:
    """Refuse a sealed truth directory inside the evaluator workspace or the product repo."""
    w = workspace.resolve()
    s = sealed.resolve()
    if s == w or w in s.parents or s in w.parents:
        raise ValueError(f"sealed directory must be outside workspace: {s}")
    if repo is not None:
        r = repo.resolve()
        if w == r or r in w.parents:
            raise ValueError(f"workspace must be outside the product repository: {w}")
        if s == r or r in s.parents:
            raise ValueError(f"sealed directory must be outside the product repository: {s}")


def sha256_tree(paths: Sequence[os.PathLike[str] | str]) -> str:
    """Deterministic digest of files/directories (sorted relative paths + contents)."""
    items: list[tuple[str, Path]] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file():
                    items.append((child.relative_to(p).as_posix(), child))
        elif p.is_file():
            items.append((p.name, p))
    items.sort(key=lambda pair: pair[0])
    h = hashlib.sha256()
    for rel, path in items:
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(str(path.stat().st_size).encode("ascii"))
        h.update(b"\0")
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()
