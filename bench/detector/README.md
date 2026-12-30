# AXIOM detector measurement bench (`0.2.2` · Ficha 022)

This directory is the **measurement bench for the detector** required by F03 /
Ficha 022 (ADR-037). It lives **outside the Blood core** on purpose: it is a
development and evidence harness, not part of the AXIOM product runtime. No
Blood source file is modified by this bench.

Its job is to answer "does an idea detect more, or was it just lucky?" with a
reproducible experiment instead of a single anecdote:

- It generates automatic Go source mutations in two pinned, non-exam
  repositories (`tomnomnom/gron` and `tdewolff/minify`) with
  `tools/gomutate`.
- A mutation is kept only when the repository's own tests stay **green**.
  Green candidates are probed by an independent differential oracle
  (`lib/oracle.py`, stable `(args, stdin)` probes run against original and
  changed binaries). Only candidates with a repeatable behavioral witness are
  truth `breaking`; semantics-preserving comment/declaration edits are truth
  `neutral`; tests that turn red are discarded and counted (**E043**).
- Truth is written to a sealed directory outside the evaluator workspace
  (`AXIOM_BENCH_SEALED`) and its SHA-256 is pinned before evaluation.
- Four methods are evaluated on the **same changes, seeds, seed corpus and
  budget**: `axiom_current`, `axiom_ideas`, `naive_script`, and `behave`.
  Each result row carries a comparison key; a mismatch annuls that change's
  comparison (**E044**).
- Results are frozen (SHA-256) **before** truth is unsealed and joined into the
  per-change/per-method report.

## Layout

```text
bench/detector/
├── config.json              pinned repos, seeds, budgets, behave asset hash
├── lib/
│   ├── setup_env.py         one-time workspace prep (network only here)
│   ├── generate.py          mutations -> green -> oracle witness -> sealed truth
│   ├── mutations.py         gomutate loader, test/classification, neutral edits
│   ├── oracle.py            independent stable probes + witness confirmation
│   ├── evaluate.py          runs methods without reading sealed truth; freezes results
│   ├── methods.py           the four methods under equal budget
│   ├── naive_diff.py        naive comparison script baseline
│   ├── behave_runner.py     comparable free-tool adapter (`behave diff`)
│   ├── join.py              unseals truth after freeze, validates E044, renders tables
│   ├── common.py            hashing, capture with process-group timeout, sealing guard
│   └── adapters/{gron,minify}.py  pinned repo adapters, seeds, oracle probes
├── tools/gomutate/          small Go AST mutation generator
│   └── cmd/subjectwrap/     Go AXIOM subject wrapper (JSON stdin/stdout protocol)
├── tests/test_selfcheck.py  E043/E044 + oracle/timeout/sealing/probe self-checks
└── README.md
```

The evaluator path (`evaluate.py` + `methods.py` + `naive_diff.py` +
`behave_runner.py`) never reads `truth.json` or `oracle/` from the sealed
directory. The only truth reference exposed to the workspace is
`TRUTH_SHA256.txt`/`manifest.truth_sha256` (a hash).

## Reproduce

Requirements: Linux x86-64, Go toolchain with module cache, Python 3.11+, and
an AXIOM `0.2.1` checkout. Defaults:

```sh
export AXIOM_BENCH_WORKDIR="$HOME/Documentos/Projects/axiom-bench-work/0.2.2"
export AXIOM_BENCH_SEALED="$HOME/Documentos/Projects/axiom-bench-sealed/0.2.2"
```

From `producto/`:

```sh
# 1) One-time setup: clone pinned commits, fetch Go modules, download the
#    pinned behave v0.1.8 asset (SHA-256 checked), build gomutate, original
#    repo binaries and the frozen AXIOM 0.2.1 binary. Network is used only here.
PYTHONPATH=bench/detector python3 -m lib.setup_env

# Subsequent runs can reuse the workspace cache fully offline with --offline.

# 2) Generate ~50 test-green changes (20 breaking + 5 neutral per repo),
#    seal truth outside the workspace, pin its SHA-256 in the manifest.
PYTHONPATH=bench/detector python3 -u -m lib.generate

# 3) Evaluate the four methods WITHOUT reading sealed truth and freeze results.
#    Default uses the official manifest seed; add --seeds for a repeatable
#    multi-seed audit (e.g. --seeds 42,43,...,61).
PYTHONPATH=bench/detector python3 -u -m lib.evaluate

# 4) Unseal truth after results.sha256 is frozen, validate E044, render report.
PYTHONPATH=bench/detector python3 -u -m lib.join

# Self-checks (E043, E044, oracle, timeout kill, sealing, probe ordering)
PYTHONPATH=bench/detector python3 -m unittest discover -s bench/detector/tests -v
```

The workspace and sealed directory must be outside the product repository and
the sealed directory must be outside the workspace; both modules enforce this
and refuse to run otherwise.

### Optional `axiom_corpus` measurement (AXIOM 0.2.6, Ficha 026)

The default method list above stays the frozen four-method `0.2.2` bench. To
measure the optional `--corpus` alteration feature on an existing workspace
(using its same manifest/changes/truth without regenerating truth), pass a
materialized tests/docs corpus and select `axiom_current,axiom_corpus`:

```sh
PYTHONPATH=bench/detector python3 -m lib.corpus_fixture \
  --workspace "$AXIOM_BENCH_WORKDIR_026" --out "$AXIOM_BENCH_WORKDIR_026/corpus"
PYTHONPATH=bench/detector python3 -u -m lib.evaluate \
  --workspace "$AXIOM_BENCH_WORKDIR_026" --methods axiom_current,axiom_corpus \
  --corpus-root "$AXIOM_BENCH_WORKDIR_026/corpus" --corpus-rounds 2 --corpus-cases 64
PYTHONPATH=bench/detector python3 -u -m lib.join \
  --workspace "$AXIOM_BENCH_WORKDIR_026" \
  --sealed-dir "$HOME/Documentos/Projects/axiom-bench-sealed/0.2.2"
```

`lib.corpus_fixture` wraps each exact real example from the pinned repositories'
testdata/test-corpus files in the adapter's `{args,stdin}` schema under `tests/`
(or `docs/` when an exact documented value exists), rejecting synthetic adapter
samples. The workspace manifest must point at the AXIOM 0.2.6 binary (update
only its `axiom` entry; truth and changes stay unchanged). The corpus method
records `corpus_sha256`, `corpus_rounds` and `corpus_cases_requested` per row;
`join` still applies E044 to the shared change/binary/diff/seed/budget inputs.
Ficha 026 evidence lives in `docs/progress/0.2.6-bench.md` and
`docs/progress/0.2.6-bench-report.md`.

### Optional `axiom_change` measurement (AXIOM 0.2.8, Ficha 028)

To measure the change-word guided corpus alteration on the same frozen
workspace, select `axiom_corpus_free,axiom_change`:

```sh
PYTHONPATH=bench/detector python3 -u -m lib.evaluate \
  --workspace "$AXIOM_BENCH_WORKDIR_028" \
  --methods axiom_corpus_free,axiom_change \
  --corpus-root "$AXIOM_BENCH_WORKDIR_028/corpus" \
  --corpus-rounds 2 --corpus-cases 64
PYTHONPATH=bench/detector python3 -u -m lib.join \
  --workspace "$AXIOM_BENCH_WORKDIR_028" \
  --sealed-dir "$HOME/Documentos/Projects/axiom-bench-sealed/0.2.2"
```

Both methods use the same free-stdin schema (`args` keeps the documented CLI
variants and `stdin` is open text with the adapter's byte limit) so change words
can mutate free text while structural corpus seeds still validate. The control
method `axiom_corpus_free` runs the corpus alteration without change flags;
`axiom_change` adds `--change-diff` from the pinned diff and `--change-help-old`
/ `--change-help-new` captured inertly from the original and changed binaries.
Only hashes of those inputs are stored in rows. E044 still checks the shared
change/binary/diff/seed/budget key; the per-method `inputs_sha256` includes the
free-schema hash and, for `axiom_change`, the diff/help hashes.

## Pinned configuration (`config.json`)

| Area | Values |
|---|---|
| Repos | `gron` @ `88a6234e…` (MIT), `minify` @ `326bee20…` (MIT) — not the 0.3.0 exam repo |
| AXIOM under test | `0.2.1` (code baseline `c9b4384`, frozen build hash recorded in `setup.json`) |
| Free tool | `behave` `0.1.8`, release asset SHA-256 `98eee8b1…` |
| Generation seed | `424242`; 20 breaking + 5 neutral per repo, max 4 accepted per file, max 7000 candidates/repo, 12 workers, 30 s test timeout |
| Oracle seed | `7`; stability runs `3`; per-probe timeout `2 s` |
| Evaluation budget | `max_cases=100`, `seed=42`, `per_call_timeout_s=2` (shared effective subject timeout `1.75 s`, below AXIOM's 2 s attempt limit), AXIOM `deadline_ms=120000`, `max_invocations=10000` |

`gomutate` emits deterministic AST-level candidates (operators, integer/string
literals, booleans, `++`/`--`, assignment operators) over non-test `.go` files;
identical `(file, span, replacement)` candidates are deduplicated, and the
generator also rejects duplicate accepted diffs by SHA-256. Mutation selection
order is a deterministic hash of `generation_seed:repo:candidate`; final change
IDs/order are a deterministic hash of `generation_seed:repo:diff` only. Stable
oracle probes are deterministically shuffled with the oracle seed. Builds use
`-trimpath -buildvcs=false`, so changed binary hashes do not depend on the
worker copy path. `setup.json` records the Go/Python toolchain versions and
pinned binary hashes (`config.json` pins the AXIOM and behave binaries).

Generated outputs in the workspace:

- `manifest.json` — changes, binaries, diff files and hashes (no truth).
- `TRUTH_SHA256.txt` — 64-hex digest of sealed `truth.json`.
- `generation/discards_<repo>.json` — E043 counters and discarded candidate
  samples (`test_red`, `compile_error`, `timeout`, `unproven_discard`, …).
- `results.json` + `results.sha256` — frozen method rows.
- `report.json` + `report.md` — joined table per change and per method with
  seeds, times, adapter lines and hashes.

Sealed outputs (`AXIOM_BENCH_SEALED`): `truth.json` and
`oracle/<repo>_probes.json`. `lib.join` refuses to join unless
`results.sha256`, `TRUTH_SHA256.txt` and `manifest.truth_sha256` all agree and
truth is outside the workspace.

## Acceptance evidence

- **E043 — red test ⇒ discarded and counted.** Every candidate runs the repo's
  own `go test ./...` first. `classify_test_output` returns `test_red` only for
  real test failures (`--- FAIL`/`panic`), and classifies build/setup errors as
  `compile_error` (including `[setup failed]`) and timeouts (`rc=124`) as
  `timeout`. Non-green candidates never reach manifest/truth; they are recorded
  in `discards_<repo>.json` with status and output tail and counted in
  `stats["test_red"]`. `join.py` aggregates `e043.test_red_discarded_total`
  and examples. Covered by `E043TestRedDiscardTest` (real `gomutate`
  candidate `binop:+->-` turns a fixture test red, discarded and counted;
  further assertions for compile/setup errors and timeouts).
- **E044 — methods compared with different inputs ⇒ comparison annulled.**
  `comparison_key` is a SHA-256 over `{change_id, repo, original_sha256,
  changed_sha256, diff_sha256, seed_corpus_sha256, budget}`.
  `join.validate_comparison` recomputes the expected key from the manifest
  and annuls every method row of a change when any row carries a
  different/missing key (`reason: inputs_mismatch`); annulled changes are
  excluded from metrics and listed under `e044.annulled`. Duplicate
  `(change_id, method, seed)` rows are rejected by `join.build_report` and
  `e044.comparisons_checked` counts every validated `(change_id, seed)` pair
  (missing rows in a non-official seed stay in the denominator as no-verdict).
  Each row also records `inputs_sha256` as an input-plan fingerprint
  (schema+seed for AXIOM variants; for an incomplete campaign it identifies
  the requested plan, not the executed subset; executed examples for the
  naive script; spec tree for behave) and rows carry `seed`. Covered by
  `E044ComparisonKeyTest` (mismatch annuls, matching inputs score, missing
  verdict differs from annulment, duplicate rows rejected).
- **Harness fixes after the 0.2.2 report.** The Python per-invocation wrapper
  was replaced by `tools/gomutate/cmd/subjectwrap` (Go) to remove ~30 ms of
  interpreter startup per subject call. Timeouts/spawn errors now exit
  non-zero without a comparable JSON value (I02: two timeouts can never be
  reported as `observed_ok`). `join` reports separate **breaking confirmed**
  (visible even when a partial campaign is inconclusive) from **official
  verdict**; neutral rows also show how many actually had a verdict.
  `--seeds` runs a repeatable multi-seed audit and the report publishes the
  per-seed range. The historical `docs/progress/0.2.2-report.md` stays frozen
  as evidence of the original harness.

## Known limits (honest scope)

- This is the development/measurement bench of 0.2.2, not the 0.3.0 blind exam
  (which requires a fresh repository, 40 breaking + 10 neutral changes and a
  pre-written pass criterion).
- Detection uses a shared budget (cases/seed/corpus); it measures observed
  behavioral differences over generated cases, not equivalence proofs.
- `behave` probes the original binary itself with the shared `max_cases` and
  effective per-case timeout; its CLI has no external seed-corpus input, so
  rows record `seed_corpus_used: false` while still sharing the change
  binaries and budget contract.
- Adapter lines in the report are a coarse maintenance-cost indicator:
  `naive_diff.py` and `behave_runner.py` for baselines; for AXIOM variants only
  `run_axiom_variant` plus `subjectwrap/main.go` (Go) and the shared
  `adapters/base.py` + `adapters/<repo>.py` (no longer all of `methods.py`).
- `behave` and the naive script are fixed baselines; no tuning was added to
  make them lose.
