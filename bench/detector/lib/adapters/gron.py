"""Repo adapter for tomnomnom/gron (pinned commit, stdin/stdout CLI)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .base import RepoAdapter, MAX_INPUT_BYTES

RESERVED_WORDS = (
    "break case catch class const continue debugger default delete do else export "
    "extends false finally for function if import in instanceof new null return "
    "super switch this throw true try typeof var void while with yield"
).split()

SYNTHETIC_SAMPLES = [
    json.dumps({k: 1 for k in RESERVED_WORDS}, ensure_ascii=False),
    json.dumps({k: "<x>&\"" for k in RESERVED_WORDS}, ensure_ascii=False),
    json.dumps({"a b": 1, "1x": 2, "": 3, "a-b": 4, "a.b": 5, "a[0]": 6, "é": 7, "$x": 8, "_y": 9, "x9": 10}, ensure_ascii=False),
    '{"a":1,"b":[true,null,false,-3,1.5,1e3],"c":{"d":"x\\ny\\t\\u0000\\"z"}}',
    '[1,[2,[3,[4]]]]',
    '{"weird key": [ {"break": null} ]}',
    '{"emoji":"😀","surrogate":"\\ud83d\\ude00","slash":"a/b~c"}',
    '{"num":0,"neg":-0,"big":9007199254740991}',
    "{}",
    "[]",
    "null",
    "true",
    '""',
    "bad json",
    "{\"unterminated\": 1",
    'json = {};\njson.a = 1;\njson.a = 2;\n',
    'json = [1, 2, 3];\njson[0] = 9;\n',
    'json.a.b[0] = true;\njson.a.b[1] = null;\n',
    'bad statement line\n',
    'json.a = "x\\ny";\n',
    '{"a":1}\n{"b":2}\n',
    '{"stream": [1,2]}\n[3,4]\n',
]


class GronAdapter(RepoAdapter):
    id = "gron"
    binary_name = "gron"
    url = "https://github.com/tomnomnom/gron"
    commit = "88a6234ea2d0c487090988182ad9a7cdf6def924"
    license = "MIT"
    build_cmd = ["go", "build", "-trimpath", "-buildvcs=false", "-o", "{out}", "."]
    test_cmd = ["go", "test", "./..."]
    excluded_flags = {"--no-sort"}

    def _testdata_samples(self) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        td = Path(self.repo_dir) / "testdata"
        jsons: list[tuple[str, str]] = []
        grons: list[tuple[str, str]] = []
        if not td.is_dir():
            return jsons, grons
        for p in sorted(td.iterdir()):
            if not p.is_file() or p.stat().st_size > 12000:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if len(text.encode("utf-8")) > MAX_INPUT_BYTES:
                continue
            if p.suffix == ".json":
                jsons.append((p.name, text))
            elif p.suffix == ".gron":
                grons.append((p.name, text))
        return jsons, grons

    def extract_seed(self, original_bin: str) -> dict:
        help_text = ""
        try:
            import subprocess
            p = subprocess.run([original_bin, "--help"], capture_output=True, timeout=5)
            help_text = (p.stdout + p.stderr).decode("utf-8", "replace")
        except Exception:
            pass
        flags: list[str] = []
        for m in re.finditer(r"--[a-z][a-z0-9-]*", help_text):
            f = m.group(0)
            if f not in self.excluded_flags and f not in flags:
                flags.append(f)
        args_variants = [""] + [f for f in flags]
        for extra in ("--help",):
            if extra not in args_variants:
                args_variants.append(extra)

        jsons, grons = self._testdata_samples()
        stdin_samples: list[str] = []
        examples: list[dict] = []
        for _, text in jsons[:10]:
            stdin_samples.append(text)
            for a in ("", "--json", "--stream", "--json --stream", "--colorize"):
                examples.append({"args": a, "stdin": text})
        for _, text in grons[:8]:
            stdin_samples.append(text)
            for a in ("--ungron", "--values"):
                examples.append({"args": a, "stdin": text})
        # de-duplicate pools
        stdin_samples = list(dict.fromkeys(stdin_samples))
        # cap examples at the shared budget
        return {
            "repo": self.id,
            "help": help_text,
            "args_variants": args_variants,
            "stdin_samples": stdin_samples,
            "examples": examples[:100],
        }

    def oracle_probes(self, seed: dict, original_bin: str) -> list[dict]:
        jsons, grons = self._testdata_samples()
        samples: list[tuple[str, str]] = []
        for i, s in enumerate(SYNTHETIC_SAMPLES):
            samples.append((f"syn{i}", s))
        for name, text in jsons:
            samples.append((f"json:{name}", text))
        for name, text in grons:
            samples.append((f"gron:{name}", text))
        # README examples are also fair game for an independent truth oracle
        readme = Path(self.repo_dir) / "README.mkd"
        if readme.is_file():
            txt = readme.read_text(encoding="utf-8", errors="replace")
            for i, m in enumerate(re.finditer(r'\{"[^\n]{1,240}\}', txt)):
                samples.append((f"readme{i}", m.group(0)))
                if i >= 4:
                    break

        base_args = [
            [], ["--ungron"], ["--values"], ["--json"], ["--stream"],
            ["--colorize"], ["--monochrome"],
            ["--ungron", "--json"], ["--ungron", "--values"],
            ["--stream", "--json"], ["--stream", "--ungron"],
            ["--json", "--colorize"], ["--stream", "--values"],
            ["--vals"], ["--help"], ["--version"],
        ]
        probes: list[dict] = []
        syn = samples[:len(SYNTHETIC_SAMPLES)]
        # high-signal synthetic samples across all flag families
        for args in base_args:
            for sname, text in syn:
                probes.append({"name": f"{sname}|{' '.join(args)}", "args": list(args), "stdin": text})
        # testdata JSON samples with the main read modes
        json_samples = [(n, t) for n, t in samples if n.startswith("json:")][:8]
        for n, text in json_samples:
            for args in ([], ["--json"], ["--stream"], ["--colorize"], ["--monochrome"], ["--json", "--stream"]):
                probes.append({"name": f"{n}|{' '.join(args)}", "args": list(args), "stdin": text})
        # gron input samples with reverse modes
        gron_samples = [(n, t) for n, t in samples if n.startswith("gron:")][:8]
        for n, text in gron_samples:
            for args in (["--ungron"], ["--values"], ["--ungron", "--json"]):
                probes.append({"name": f"{n}|{' '.join(args)}", "args": list(args), "stdin": text})
        for n, text in samples:
            if n.startswith("readme"):
                for args in ([], ["--ungron"]):
                    probes.append({"name": f"{n}|{' '.join(args)}", "args": list(args), "stdin": text})
        # de-duplicate by (args, stdin)
        seen: set[tuple[tuple[str, ...], str]] = set()
        out: list[dict] = []
        for p in probes:
            key = (tuple(p["args"]), p["stdin"])
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out
