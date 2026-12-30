#!/usr/bin/env python3
"""Prepare an isolated benchmark workspace (network used only once here)."""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DETECTOR_DIR = HERE.parent
BENCH_DIR = DETECTOR_DIR.parent
PRODUCT_DIR = BENCH_DIR.parent
DEFAULT_WORKSPACE = Path.home() / "Documentos/Projects/axiom-bench-work/0.2.2"
DEFAULT_SEALED = Path.home() / "Documentos/Projects/axiom-bench-sealed/0.2.2"


def adapter_for(repo_id: str, repo_dir: str):
    if repo_id == "gron":
        from .adapters.gron import GronAdapter
        return GronAdapter(repo_dir)
    if repo_id == "minify":
        from .adapters.minify import MinifyAdapter
        return MinifyAdapter(repo_dir)
    raise ValueError(repo_id)


def load_config() -> dict:
    from .common import load_json
    return load_json(DETECTOR_DIR / "config.json")


def _run(cmd: list[str], cwd: Path | None = None, env: dict | None = None, timeout: float = 600) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env, capture_output=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(cmd)}\n{p.stdout.decode('utf-8','replace')[-400:]}\n{p.stderr.decode('utf-8','replace')[-800:]}")
    return p


def ensure_repo(entry: dict, repos_root: Path, allow_network: bool) -> Path:
    dest = repos_root / entry["id"]
    if dest.is_dir():
        head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True)
        clean = subprocess.run(
            ["git", "-C", str(dest), "status", "--porcelain"],
            capture_output=True, text=True,
        )
        if head.returncode == 0 and head.stdout.strip() == entry["commit"]:
            if clean.returncode != 0 or clean.stdout.strip():
                raise RuntimeError(f"pinned repo {entry['id']} has modifications or untracked files; refusing to use it")
            return dest
        shutil.rmtree(dest)
    if not allow_network:
        raise RuntimeError(f"repo {entry['id']} not present at pinned commit and network disabled")
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run(["git", "clone", "--quiet", entry["url"], str(dest)])
    _run(["git", "-C", str(dest), "checkout", "--quiet", entry["commit"]])
    head = _run(["git", "-C", str(dest), "rev-parse", "HEAD"]).stdout.decode().strip()
    if head != entry["commit"]:
        raise RuntimeError(f"pin mismatch for {entry['id']}: {head} != {entry['commit']}")
    return dest


def download_behave(cfg: dict, workspace: Path, allow_network: bool) -> Path:
    behave_cfg = cfg["behave"]
    tools_dir = workspace / "tools" / "behave"
    binary = tools_dir / "behave"
    from .common import sha256_file
    expected_binary = behave_cfg.get("binary_sha256")
    if binary.is_file():
        if expected_binary and sha256_file(binary) != expected_binary:
            raise RuntimeError(f"cached behave binary sha256 mismatch: {binary}")
        return binary
    cache = workspace / "cache" / "behave_0.1.8_linux_amd64.tar.gz"
    if not cache.is_file():
        if not allow_network:
            raise RuntimeError("behave asset missing and network disabled")
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp_cache = cache.with_name(cache.name + ".tmp")
        try:
            with urllib.request.urlopen(behave_cfg["asset_url"], timeout=60) as resp, open(tmp_cache, "wb") as dst:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    dst.write(chunk)
            os.replace(tmp_cache, cache)
        finally:
            if tmp_cache.exists():
                tmp_cache.unlink()
    got = sha256_file(cache)
    if got != behave_cfg["asset_sha256"]:
        raise RuntimeError(f"behave sha256 mismatch: {got}")
    tools_dir.mkdir(parents=True, exist_ok=True)
    tmp_bin = binary.with_name(binary.name + ".tmp")
    try:
        with tarfile.open(cache, "r:gz") as tf:
            # only extract the expected single binary safely
            member = tf.getmember("behave")
            if not member.isfile():
                raise RuntimeError("behave archive member is not a regular file")
            with tf.extractfile(member) as src, open(tmp_bin, "wb") as dst:  # type: ignore[union-attr]
                shutil.copyfileobj(src, dst)
        tmp_bin.chmod(tmp_bin.stat().st_mode | stat.S_IXUSR)
        if expected_binary and sha256_file(tmp_bin) != expected_binary:
            raise RuntimeError("extracted behave binary sha256 mismatch")
        os.replace(tmp_bin, binary)
    finally:
        if tmp_bin.exists():
            tmp_bin.unlink()
    return binary


def build_gomutate(workspace: Path) -> Path:
    src = DETECTOR_DIR / "tools" / "gomutate"
    out = workspace / "bin" / "gomutate"
    out.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"GOPROXY": "off", "GOSUMDB": "off", "GOFLAGS": ""})
    _run(["go", "build", "-o", str(out), "."], cwd=src, env=env)
    return out


def build_subjectwrap(workspace: Path) -> Path:
    """Build the Go subject wrapper once per workspace (offline)."""
    src = DETECTOR_DIR / "tools" / "gomutate"
    out = workspace / "bin" / "subjectwrap"
    out.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"GOPROXY": "off", "GOSUMDB": "off", "GOFLAGS": ""})
    tmp = out.with_name(out.name + ".tmp")
    try:
        _run(["go", "build", "-o", str(tmp), "./cmd/subjectwrap"], cwd=src, env=env)
        os.replace(tmp, out)
    finally:
        if tmp.exists():
            tmp.unlink()
    return out


def build_axiom(workspace: Path, cfg: dict) -> Path:
    out = workspace / "bins" / "axiom-0.2.1" / "axiom"
    out.parent.mkdir(parents=True, exist_ok=True)
    from .common import sha256_file
    expected = cfg["axiom"].get("binary_sha256")
    if out.is_file() and expected and sha256_file(out) == expected:
        return out
    blood = shutil.which("blood") or str(Path.home() / ".blood/bin/blood")
    env = dict(os.environ)
    env["PATH"] = f"{Path.home() / '.blood/bin'}:{env.get('PATH', '')}"
    tmp = out.with_name(out.name + ".tmp")
    try:
        _run([blood, "build", "-o", str(tmp)], cwd=PRODUCT_DIR, env=env, timeout=600)
        got = sha256_file(tmp)
        if expected and got != expected:
            raise RuntimeError(f"built axiom binary sha256 mismatch: {got} != {expected}")
        os.replace(tmp, out)
    finally:
        if tmp.exists():
            tmp.unlink()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=os.environ.get("AXIOM_BENCH_WORKDIR", str(DEFAULT_WORKSPACE)))
    ap.add_argument("--sealed-dir", default=os.environ.get("AXIOM_BENCH_SEALED", str(DEFAULT_SEALED)))
    ap.add_argument("--offline", action="store_true", help="do not use network (requires cached clones/assets)")
    args = ap.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve()
    sealed = Path(args.sealed_dir).expanduser().resolve()
    from .common import ensure_sealed_outside_workspace, offline_env, sha256_file, write_json
    ensure_sealed_outside_workspace(workspace, sealed, PRODUCT_DIR)

    cfg = load_config()
    workspace.mkdir(parents=True, exist_ok=True)
    sealed.mkdir(parents=True, exist_ok=True)
    (workspace / "generation").mkdir(exist_ok=True)
    (workspace / "seed").mkdir(exist_ok=True)
    (workspace / "changes").mkdir(exist_ok=True)
    (workspace / "eval").mkdir(exist_ok=True)

    gomutate = build_gomutate(workspace)
    subjectwrap = build_subjectwrap(workspace)
    behave_bin = download_behave(cfg, workspace, not args.offline)

    go_version = _run(["go", "version"]).stdout.decode("utf-8", "replace").strip()
    setup_info: dict = {
        "format": "axiom-detector-bench-setup/1",
        "bench_version": cfg["bench_version"],
        "workspace": str(workspace),
        "sealed_dir": str(sealed),
        "toolchain": {
            "go": go_version,
            "python": sys.version.split()[0],
        },
        "gomutate": str(gomutate.relative_to(workspace)),
        "subjectwrap": str(subjectwrap.relative_to(workspace)),
        "behave": {
            "version": cfg["behave"]["version"],
            "binary": str(behave_bin.relative_to(workspace)),
            "sha256": sha256_file(behave_bin),
        },
        "repos": {},
        "axiom": {},
    }
    repos_root = workspace / "repos"
    bins_root = workspace / "bins"
    for entry in cfg["repos"]:
        rid = entry["id"]
        repo_dir = ensure_repo(entry, repos_root, not args.offline)
        if not args.offline:
            # fetch Go modules once; later builds/tests run with GOPROXY=off
            _run(["go", "mod", "download"], cwd=repo_dir, timeout=600)
        adapter = adapter_for(rid, str(repo_dir))
        original = bins_root / rid / "original" / adapter.binary_name
        original.parent.mkdir(parents=True, exist_ok=True)
        adapter.build(str(repo_dir), str(original), env=offline_env())
        if not original.is_file():
            raise RuntimeError(f"original binary missing: {original}")
        setup_info["repos"][rid] = {
            "url": entry["url"],
            "commit": entry["commit"],
            "binary": str(original.relative_to(workspace)),
            "sha256": sha256_file(original),
            "license": entry["license"],
        }

    axiom_bin = build_axiom(workspace, cfg)
    p = subprocess.run([str(axiom_bin), "--version"], capture_output=True, text=True)
    version_line = p.stdout.strip().splitlines()[0] if p.stdout.strip() else ""
    if cfg["axiom"]["version"] not in version_line:
        raise RuntimeError(f"unexpected axiom version: {version_line}")
    head = subprocess.run(["git", "-C", str(PRODUCT_DIR), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    tracked_dirty = subprocess.run(
        ["git", "-C", str(PRODUCT_DIR), "status", "--porcelain", "--untracked-files=no"],
        capture_output=True, text=True,
    ).stdout.strip()
    setup_info["axiom"] = {
        "version": cfg["axiom"]["version"],
        "code_commit": cfg["axiom"]["code_commit"],
        "source_head": head,
        "source_tracked_dirty": bool(tracked_dirty),
        "binary": str(axiom_bin.relative_to(workspace)),
        "sha256": sha256_file(axiom_bin),
        "version_line": version_line,
    }
    write_json(workspace / "setup.json", setup_info)
    print(f"setup ok: workspace={workspace}")
    print(f"axiom 0.2.1 sha256={setup_info['axiom']['sha256']}")
    for rid, info in setup_info["repos"].items():
        print(f"{rid} commit={info['commit'][:12]} sha256={info['sha256']}")
    print(f"behave {cfg['behave']['version']} sha256={setup_info['behave']['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
