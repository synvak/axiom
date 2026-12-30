"""Repo adapter for tdewolff/minify (pinned commit, stdin/stdout CLI)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .base import RepoAdapter, MAX_INPUT_BYTES

MAIN_TYPES = ["css", "html", "js", "json", "svg", "xml"]

TYPE_FLAGS: dict[str, list[list[str]]] = {
    "css": [["--css-precision", "2"], ["--css-version", "2"]],
    "html": [
        ["--html-keep-comments"],
        ["--html-keep-quotes"],
        ["--html-keep-whitespace"],
        ["--html-keep-end-tags"],
        ["--html-keep-default-attrvals"],
        ["--html-keep-document-tags"],
    ],
    "js": [["--js-keep-var-names"], ["--js-precision", "2"], ["--js-version", "2019"]],
    "json": [["--json-keep-numbers"], ["--json-precision", "2"]],
    "svg": [["--svg-keep-comments"], ["--svg-precision", "2"]],
    "xml": [["--xml-keep-whitespace"]],
}

SYNTHETIC_SAMPLES: dict[str, list[str]] = {
    "css": [
        "a { color: #ff0000; margin: 0px 0px 0px 0px; }",
        "/* c */ @media (min-width: 10px) { .x { background: rgb(255, 0, 0); font-weight: bold; } }",
        ".a>.b{color:blue;padding:1.50em 0.500em}",
    ],
    "html": [
        '<!doctype html><html><head><title> T </title></head><body><p class="a"> hi </p></body></html>',
        '<!-- c --><div data-x="1" disabled="disabled"> x &amp; y </div>',
        '<div style="color: #ffffff"> <span>a</span>   <span>b</span> </div>',
    ],
    "js": [
        "function add(a, b) { return a + b; }",
        'var x = 1.0; if (x == 1) { console.log("hi"); }',
        "const s = `a ${x}`; // comment\nlet y = 0x10;",
        "var obj = {a: true, b: false, c: null}; for (var i = 0; i < 10; i++) { obj.a = !obj.a; }",
    ],
    "json": [
        '{"a": 1.0, "b": [true, null, "x"]}',
        '{"key":"va\\u006ce"}',
        '{"n": 1.2300, "m": 1e3, "s": "a b"}',
    ],
    "svg": [
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><rect width="10" height="10" fill="#ff0000"/></svg>',
        '<svg><!-- c --><path d="M 0,0 L 10, 10 z" style="fill: blue;"/></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><g><polygon points="0,0 10,0 10,10"/></g></svg>',
    ],
    "xml": [
        '<root> <a x="1"> text </a> <!-- c --> </root>',
        '<?xml version="1.0"?><r><![CDATA[ x ]]></r>',
        '<r><a>1</a>   <b>2</b></r>',
    ],
}


class MinifyAdapter(RepoAdapter):
    id = "minify"
    binary_name = "minify"
    url = "https://github.com/tdewolff/minify"
    commit = "326bee204d6b2ace4549db15a75d7fd68247754f"
    license = "MIT"
    build_cmd = ["go", "build", "-trimpath", "-buildvcs=false", "-o", "{out}", "./cmd/minify"]
    test_cmd = ["go", "test", "./..."]
    excluded_flags: set[str] = set()
    # Bindings and standalone test programs are not part of ./cmd/minify, so a
    # mutation there can never change the measured binary; do not waste budget.
    excluded_candidate_prefixes = ("bindings/", "tests/")

    def _run_help(self, original_bin: str) -> tuple[str, str]:
        try:
            p = subprocess.run([original_bin, "--help"], capture_output=True, timeout=5)
            help_text = (p.stdout + p.stderr).decode("utf-8", "replace")
        except Exception:
            help_text = ""
        try:
            q = subprocess.run([original_bin, "--list"], capture_output=True, timeout=5)
            list_text = (q.stdout + q.stderr).decode("utf-8", "replace")
        except Exception:
            list_text = ""
        return help_text, list_text

    def _mimes(self, list_text: str) -> dict[str, str]:
        mimes: dict[str, str] = {}
        for line in list_text.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in MAIN_TYPES:
                mimes[parts[0]] = parts[1]
        return mimes

    def _type_samples(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        root = Path(self.repo_dir)
        for t in MAIN_TYPES:
            samples = list(SYNTHETIC_SAMPLES.get(t, []))
            corpus = root / "tests" / t / "corpus"
            if corpus.is_dir():
                files = sorted(p for p in corpus.iterdir() if p.is_file() and p.stat().st_size <= MAX_INPUT_BYTES)
                for p in files:
                    try:
                        text = p.read_text(encoding="utf-8")
                    except UnicodeDecodeError:
                        continue
                    if len(text.encode("utf-8")) <= MAX_INPUT_BYTES and text.strip():
                        samples.append(text)
            out[t] = list(dict.fromkeys(samples))[:8]
        return out

    @staticmethod
    def _args_for_type(t: str) -> list[str]:
        out = [f"--type {t}"]
        out += [f"--type {t} " + " ".join(opt) for opt in TYPE_FLAGS.get(t, [])]
        return out

    def extract_seed(self, original_bin: str) -> dict:
        help_text, list_text = self._run_help(original_bin)
        mimes = self._mimes(list_text)
        args_variants = ["", "--help", "--version", "--list"]
        for t in MAIN_TYPES:
            args_variants += self._args_for_type(t)
        args_variants = list(dict.fromkeys(args_variants))
        by_type = self._type_samples()
        stdin_samples: list[str] = []
        for t in MAIN_TYPES:
            for s in by_type[t]:
                stdin_samples.append(s)
        stdin_samples = list(dict.fromkeys(stdin_samples))
        per_type: dict[str, list[dict]] = {
            t: [
                {"args": a, "stdin": s}
                for s in by_type[t]
                for a in self._args_for_type(t)
            ]
            for t in MAIN_TYPES
        }
        # Round-robin across input types before the shared 100-example cap so
        # json/svg/xml are not crowded out by earlier types.
        examples: list[dict] = []
        longest = max((len(v) for v in per_type.values()), default=0)
        for i in range(longest):
            for t in MAIN_TYPES:
                if i < len(per_type[t]):
                    examples.append(per_type[t][i])
        return {
            "repo": self.id,
            "help": help_text,
            "mimes": mimes,
            "args_variants": args_variants,
            "stdin_samples": stdin_samples,
            "examples": examples[:100],
        }

    def oracle_probes(self, seed: dict, original_bin: str) -> list[dict]:
        _, list_text = self._run_help(original_bin)
        mimes = self._mimes(list_text)
        by_type = self._type_samples()
        probes: list[dict] = []
        for t in MAIN_TYPES:
            samples = by_type[t]
            base_args = [f"--type {t}"]
            if t in mimes:
                base_args.append(f"--type {mimes[t]}")
            # core type probes first
            for args_s in base_args:
                for i, s in enumerate(samples):
                    probes.append({"name": f"{t}:{i}|{args_s}", "args": args_s.split(), "stdin": s})
            for opt in TYPE_FLAGS.get(t, []):
                args_s = f"--type {t} " + " ".join(opt)
                for i, s in enumerate(samples):
                    probes.append({"name": f"{t}:{i}|{args_s}", "args": args_s.split(), "stdin": s})
        # CLI-level probes and a few empty / invalid inputs for error behavior
        for args in ([], ["--help"], ["--version"], ["--list"]):
            probes.append({"name": f"cli|{' '.join(args)}", "args": args, "stdin": ""})
        for t in MAIN_TYPES:
            for s in ("", "   \n", "<unclosed"):
                probes.append({"name": f"{t}:edge|--type {t}", "args": ["--type", t], "stdin": s})
        seen: set[tuple[tuple[str, ...], str]] = set()
        out: list[dict] = []
        for p in probes:
            key = (tuple(p["args"]), p["stdin"])
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out
