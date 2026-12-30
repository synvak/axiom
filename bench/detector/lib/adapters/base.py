"""Generic helpers shared by repository adapters for the detector bench."""
from __future__ import annotations

import json
import re
import shlex
from typing import Any, Iterable

from ..common import join_args, run_capture, sha256_text

MAX_INPUT_BYTES = 8192
MAX_CASES = 100

TOKEN_RE = re.compile(
    r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\b\d+(?:\.\d+)?\b|[A-Za-z_][A-Za-z0-9_-]*'
)
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?(?![A-Za-z0-9_])")
STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')

GO_STOPWORDS = {
    "break", "default", "func", "interface", "select", "case", "defer", "go",
    "map", "struct", "chan", "else", "goto", "package", "switch", "const",
    "fallthrough", "if", "range", "type", "continue", "for", "import", "return",
    "var", "true", "false", "nil", "iota", "len", "cap", "make", "new", "append",
    "copy", "delete", "panic", "recover", "string", "int", "byte", "rune", "bool",
    "error", "err", "ok", "this", "self", "the", "and", "not", "with", "from",
    "into", "that", "have", "will", "when", "then", "than", "also", "only",
    "true", "false", "null", "none", "if", "else", "for", "while", "return",
}
# `break`/`case` etc. are also interesting user-visible literals in tests (e.g. JS words).
# Only filter language boilerplate that carries no new value as an input word.
GO_STOPWORDS -= {"break", "case", "default", "continue", "for", "if", "else", "return", "true", "false", "null", "type"}


def _clean_token(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        tok = tok[1:-1]
    return tok


def _classified_tokens(text: str) -> list[tuple[str, bool]]:
    """Return (cleaned_token, is_literal) for every interesting token."""
    out: list[tuple[str, bool]] = []
    for m in TOKEN_RE.finditer(text):
        raw = m.group(0)
        t = _clean_token(raw)
        if not t or len(t) > 60:
            continue
        if t in GO_STOPWORDS:
            continue
        if len(t) == 1 and not t.isdigit():
            continue
        is_literal = raw[:1] in "\"'" or bool(NUMBER_RE.fullmatch(t)) or not IDENT_RE.fullmatch(t)
        out.append((t, is_literal))
    return out


def _tokens_in(text: str) -> list[str]:
    return [t for t, _ in _classified_tokens(text)]


def extract_change_words(diff_text: str, help_original: str = "", help_changed: str = "") -> list[str]:
    """Extract literal/identifier/number tokens from the diff and help texts.

    Priority: literals from changed lines, identifiers from changed lines,
    tokens unique to the new help text, then tokens unique to the old help text.
    """
    plus_lines = [ln[1:] for ln in diff_text.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    minus_lines = [ln[1:] for ln in diff_text.splitlines() if ln.startswith("-") and not ln.startswith("---")]
    plus = [item for ln in plus_lines for item in _classified_tokens(ln)]
    minus = [item for ln in minus_lines for item in _classified_tokens(ln)]
    plus_tokens = [t for t, _ in plus]
    minus_tokens = [t for t, _ in minus]
    h_new = _tokens_in(help_changed)
    h_old = _tokens_in(help_original)
    new_set, old_set = set(h_new), set(h_old)

    ordered: list[str] = []
    seen: set[str] = set()

    def push(seq: Iterable[str]) -> None:
        for t in seq:
            if t not in seen:
                seen.add(t)
                ordered.append(t)

    push(t for t, lit in plus if lit)
    push(t for t, lit in minus if lit and t not in set(plus_tokens))
    push(t for t, lit in plus if not lit)
    push(t for t, lit in minus if not lit and t not in set(plus_tokens))
    push(t for t in h_new if t not in old_set)
    push(t for t in h_old if t not in new_set)
    # keep enough words for ideas but avoid burning the whole budget on noise
    return ordered[:48]


def _args_tokens(args: str) -> list[str]:
    try:
        return shlex.split(args)
    except ValueError:
        return args.split()


def arg_word_mutations(args: str, word: str) -> list[str]:
    tokens = _args_tokens(args)
    out: list[str] = []
    for i in range(len(tokens) - 1, -1, -1):
        if not tokens[i].startswith("-"):
            repl = tokens[:i] + [word] + tokens[i + 1:]
            out.append(join_args(repl))
            break
    if word.startswith("-"):
        out.append(join_args(tokens + [word]))
    return list(dict.fromkeys(out))


def _json_word_mutations(obj: Any, word: str) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        for val in (1, word, True, None):
            d = dict(obj)
            d[word] = val
            out.append(d)
        if obj:
            k0 = next(iter(obj))
            d = dict(obj)
            d[word] = d.pop(k0)
            out.append(d)
            d2 = dict(obj)
            d2[k0] = word
            out.append(d2)
        for k, v in obj.items():
            if isinstance(v, list):
                d = dict(obj)
                d[k] = v + [word]
                out.append(d)
            elif isinstance(v, str):
                d = dict(obj)
                d[k] = v + word
                out.append(d)
    elif isinstance(obj, list):
        out.extend([obj + [word], [word] + obj, [word] if not obj else [word] + obj[1:]])
        if obj:
            out.append([word] + obj[1:])
    else:
        out.extend([{"k": obj, word: 1}, [obj, word], word])
    return out


def stdin_word_mutations(sample: str, word: str) -> list[str]:
    out: list[str] = []
    stripped = sample.strip()
    parsed = None
    if stripped[:1] in "{[" or stripped in {"null", "true", "false"} or re.fullmatch(r"-?\d+(?:\.\d+)?", stripped):
        try:
            parsed = json.loads(sample)
        except Exception:
            parsed = None
    if parsed is not None:
        for obj in _json_word_mutations(parsed, word):
            try:
                out.append(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
            except Exception:
                pass
    # generic text substitutions
    if IDENT_RE.search(sample):
        out.append(IDENT_RE.sub(lambda m: word, sample, count=1))
    if NUMBER_RE.search(sample):
        out.append(NUMBER_RE.sub(lambda m: word, sample, count=1))
    out.append(sample + ("\n" if sample and not sample.endswith("\n") else "") + word + "\n")
    out.append(word + "\n" + sample)
    if '"%s"' % word not in sample:
        out.append(sample + '\n"' + word + '"\n')
    # de-duplicate while preserving order and size limits
    seen: set[str] = set()
    res: list[str] = []
    for s in out:
        if not isinstance(s, str) or len(s.encode("utf-8")) > MAX_INPUT_BYTES:
            continue
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res


def _generic_json_mutations(obj: Any) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        d = dict(obj)
        d[""] = 1
        out.append(d)
        d2 = dict(obj)
        d2["a b"] = "x"
        out.append(d2)
        d3 = dict(obj)
        if obj:
            k0 = next(iter(obj))
            d3[k0] = [obj[k0], obj[k0]]
        else:
            d3["k"] = None
        out.append(d3)
        for val in (None, True, False, 0, -1, 1, 9, 10, 999999):
            d4 = dict(obj)
            d4["x"] = val
            out.append(d4)
    elif isinstance(obj, list):
        out.extend([obj + [obj[-1]] if obj else [None], obj + [], [] if obj else [0]])
        if obj:
            out.append(list(reversed(obj)))
            out.append(obj[1:])
    else:
        out.extend([None, 0, -1, 1, 9, 10, "", "x"])
    return out


def generic_stdin_mutations(sample: str) -> list[str]:
    out: list[str] = ["", sample + "\n", sample]
    stripped = sample.strip()
    parsed = None
    if stripped[:1] in "{[" or stripped in {"null", "true", "false"} or re.fullmatch(r"-?\d+(?:\.\d+)?", stripped):
        try:
            parsed = json.loads(sample)
        except Exception:
            parsed = None
    if parsed is not None:
        for obj in _generic_json_mutations(parsed):
            try:
                out.append(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
            except Exception:
                pass
    lines = sample.splitlines()
    if len(lines) > 1:
        out.extend([
            "\n".join(lines[1:]) + "\n",
            "\n".join(lines[:-1]) + "\n",
            "\n".join(reversed(lines)) + "\n",
            "\n".join([lines[0], lines[0], *lines[1:]]) + "\n",
        ])
    if NUMBER_RE.search(sample):
        for val in ("0", "-1", "1", "9", "10", "999999"):
            out.append(NUMBER_RE.sub(lambda m, v=val: v, sample, count=1))
    if STRING_RE.search(sample):
        for val in ('""', '"x"', '"\\u00e9"', '"\\n"', '"<>&"'):
            out.append(STRING_RE.sub(lambda m, v=val: v, sample, count=1))
    out.append(sample[: max(0, len(sample) // 2)])
    out.append(sample + sample)
    out.append(sample.replace("\n", "\r\n"))
    out.append(sample + "\n\"\\u0000\\t\\\"\\\\\"\n")
    # a long line / unicode edge
    if len(sample) < 200:
        out.append(sample + "\n" + "a" * 512 + "\n")
    seen: set[str] = set()
    res: list[str] = []
    for s in out:
        if len(s.encode("utf-8")) > MAX_INPUT_BYTES:
            continue
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res


def build_ideas_probes(seed: dict, change_words: list[str], max_cases: int = MAX_CASES) -> list[dict]:
    """Build a closed, prioritized list of complete (args, stdin) probe inputs.

    Change-word probes are written first, then altered examples, then the base
    examples. The list is capped at the shared case budget.
    """
    examples = []
    seen_examples: set[tuple[str, str]] = set()
    for ex in seed.get("examples", []):
        key = (ex["args"], ex["stdin"])
        if key not in seen_examples and len(ex["stdin"].encode("utf-8")) <= MAX_INPUT_BYTES:
            seen_examples.add(key)
            examples.append({"args": ex["args"], "stdin": ex["stdin"]})
    if not examples:
        raise ValueError("seed corpus has no examples")

    probes: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(args: str, stdin: str, origin: str) -> bool:
        if len(probes) >= max_cases:
            return False
        if len(stdin.encode("utf-8")) > MAX_INPUT_BYTES:
            return False
        key = (args, stdin)
        if key in seen:
            return False
        seen.add(key)
        probes.append({"args": args, "stdin": stdin, "origin": origin})
        return True

    def example_spread(word: str, limit: int = 3) -> list[dict]:
        # Prefer JSON-like examples for JSON-aware word injection, then spread across args.
        picks = sorted(
            examples,
            key=lambda ex: (
                0 if ex["stdin"].strip()[:1] in "{[" else 1,
                sha256_text(word + "\x00" + ex["args"] + "\x00" + ex["stdin"]),
            ),
        )
        return picks[:limit]

    # 1) change words first (Ficha 028 ordering intent)
    for word in change_words:
        if len(probes) >= 80:
            break
        for ex in example_spread(word, 2):
            for args_mut in arg_word_mutations(ex["args"], word):
                if add(args_mut, ex["stdin"], "change-word-args"):
                    if len(probes) >= max_cases:
                        break
            for s in stdin_word_mutations(ex["stdin"], word)[:4]:
                add(ex["args"], s, "change-word-stdin")
                if len(probes) >= max_cases:
                    break
            if len(probes) >= max_cases:
                break

    # 2) altered examples (remove/repeat/reorder/mix/boundaries)
    for ex in examples:
        muts = generic_stdin_mutations(ex["stdin"])
        for s in muts[:6]:
            add(ex["args"], s, "altered-example")
            if len(probes) >= max_cases:
                break
        if len(probes) >= max_cases:
            break

    # 3) fill with remaining base examples
    for ex in examples:
        add(ex["args"], ex["stdin"], "base-example")
        if len(probes) >= max_cases:
            break

    # 4) if still not full, pair examples with arg variants (still closed list)
    if len(probes) < max_cases:
        for ex in examples:
            args_opts = seed.get("args_variants", [])
            for a in args_opts:
                add(a, ex["stdin"], "arg-variant")
                if len(probes) >= max_cases:
                    break
            if len(probes) >= max_cases:
                break

    return probes[:max_cases]


def build_payload_schema(probes: list[dict]) -> dict:
    """Closed-list ax-domain-1 schema where each enum value is one complete input."""
    payloads = [
        json.dumps({"args": p["args"], "stdin": p["stdin"]}, ensure_ascii=False, separators=(",", ":"))
        for p in probes
    ]
    return {
        "type": "object",
        "properties": {"payload": {"type": "string", "enum": payloads}},
        "required": ["payload"],
        "additionalProperties": False,
    }


def build_fields_schema(args_variants: list[str], stdin_samples: list[str]) -> dict:
    """Structured ax-domain-1 schema: generator combines args and stdin enums."""
    return {
        "type": "object",
        "properties": {
            "args": {"type": "string", "enum": args_variants},
            "stdin": {"type": "string", "enum": stdin_samples},
        },
        "required": ["args", "stdin"],
        "additionalProperties": False,
    }


def build_free_fields_schema(args_variants: list[str]) -> dict:
    """Open stdin text while keeping recorded CLI args for change-word measurement.

    Change words can only alter free-text fields; the closed enum schema used by
    the historical methods rejects tokens outside its recorded values. Args stay
    on their recorded CLI variants because arbitrary shell-like strings are not
    valid argument lists for the subject wrapper; stdin is the text body whose
    literals, identifiers and numbers change-word mutation targets.
    """
    return {
        "type": "object",
        "properties": {
            "args": {"type": "string", "enum": args_variants},
            "stdin": {"type": "string", "minLength": 0, "maxLength": MAX_INPUT_BYTES},
        },
        "required": ["args", "stdin"],
        "additionalProperties": False,
    }


class RepoAdapter:
    id: str = ""
    binary_name: str = ""
    url: str = ""
    commit: str = ""
    license: str = ""
    build_cmd: list[str] = []
    test_cmd: list[str] = ["go", "test", "./..."]
    excluded_flags: set[str] = set()
    excluded_candidate_prefixes: tuple[str, ...] = ()

    def candidate_allowed(self, cand: dict) -> bool:
        rel = str(cand.get("file", ""))
        return not any(rel.startswith(prefix) for prefix in self.excluded_candidate_prefixes)

    def __init__(self, repo_dir: str):
        self.repo_dir = repo_dir

    def extract_seed(self, original_bin: str) -> dict:  # pragma: no cover - interface
        raise NotImplementedError

    def oracle_probes(self, seed: dict, original_bin: str) -> list[dict]:  # pragma: no cover
        raise NotImplementedError

    def build(self, repo_dir: str, out_path: str, env: dict | None = None) -> None:
        cmd = [out_path if part == "{out}" else part for part in self.build_cmd]
        rc, _out, err, _elapsed = run_capture(cmd, cwd=repo_dir, env=env, timeout=120.0)
        if rc != 0:
            raise RuntimeError(f"build failed for {self.id}: {err.decode('utf-8', 'replace')[-500:]}")
