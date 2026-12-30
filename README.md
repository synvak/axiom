# AXIOM

[![CI](https://github.com/synvak/axiom/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/synvak/axiom/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/synvak/axiom?include_prereleases)](https://github.com/synvak/axiom/releases)
[![Blood](https://img.shields.io/badge/Blood-0.0.26-crimson)](https://blood-lang.org)
[![Offline](https://img.shields.io/badge/mode-100%25%20offline-brightgreen)](#design-principles)

**An offline, deterministic differential behavior & intent verification engine written in [Blood](https://blood-lang.org).**

When two implementations (written by humans or AI coding agents) disagree on an edge case, majority voting, test coverage, and LLM judges cannot tell you what your business actually intends. `axiom` finds behavioral disagreements over a bounded JSON domain, shrinks them to a minimal reproducible counterexample, surfaces a neutral question without picking a winner, and turns confirmed human decisions into executable regression tests.

## See it in action (7 vs 4)

Given two inventory implementations receiving a duplicate charge event (`order_id: 42`, `quantity: 3`, `initial_stock: 10`), one deduplicates (`stock: 7`) and the other charges twice (`stock: 4`):

```sh
axiom compare \
  --old old_inv --new new_inv \
  --scope inventario --domain orders-1 \
  --schema tests/fixtures/input.json \
  --catalog catalog.json \
  --cases 2 --seed 42
```

```text
AXIOM compare · scope=inventario · status=needs_decision · exit=1
counts: planned=2 ok=1 needs_decision=1 violation=0 inconclusive=0 skipped=0 attempts=12
coverage: tried=2 of 2 possible (exact) remaining=0 · exhausted=yes · incomplete=no
campaign: generator=ax-gen-3 · seed=42 · schema_sha256=sha256:... · binaries=... · search_attempts=4
boundaries: planned=2 · tested=2 · omitted=0 · truncated=no
case 'case_1': needs_decision (no winner selected)
  input: {"events":[{"order_id":42,"quantity":3},{"order_id":42,"quantity":3}],"initial_stock":10}
  partition [old_inv] => {"stock":4}
  partition [new_inv] => {"stock":7}
```

Or analyze pre-recorded CI observations with **zero process execution**:

```sh
axiom compare --recorded tests/fixtures/inventario.json --format json
```

## Contents

- [See it in action (7 vs 4)](#see-it-in-action-7-vs-4)
- [Why AXIOM](#why-axiom)
- [Installation & Build](#installation--build)
- [Releases & Pre-releases](#releases--pre-releases)
- [Usage](#usage)
- [Dogfooding](#dogfooding)
- [Exit Codes & Precedence](#exit-codes--precedence)
- [Architecture](#architecture)
- [Design Principles](#design-principles)
- [Roadmap](#roadmap)
- [When AXIOM is not the right tool](#when-axiom-is-not-the-right-tool)
- [Security](#security)
- [Contributing](#contributing)

## Why AXIOM

- **Majority is not truth:** If 2 agents return `4` and 1 returns `7`, AXIOM reports `needs_decision` (`exit 1`) and never votes a winner.
- **Errors are never equality:** If two subjects both crash, time out, or emit malformed JSON, AXIOM reports `inconclusive` (`exit 3`), never `observed_ok`.
- **Zero-loss strict JSON (`strict-int-v1`):** Rejects duplicate object keys even via Unicode escapes (`{"a":1,"\u0061":2}`), floats (`1.0`, `1e0`), integers outside ±(2⁵³−1), UTF-8 BOM, lone surrogates, and unbounded nesting.
- **Reproducible & offline:** Seeded generation (`ax-gen-3` default: deterministic ordered boundary corpus for free text limits, valid neighbours, weird characters, optional absence/presence pairs and disjoint alternatives, then SplitMix64 exploration with unbiased rejection sampling, canonical dedup and proven finite-domain exhaustion; `--generator ax-gen-1`/`ax-gen-2` reproduce legacy campaigns), self-identifying campaign evidence (generator, seed, schema and binary SHA-256 fingerprints) with honest tried/explored/boundary coverage, separate single-execution search and 3-attempt empirical confirmation (every candidate finding plus a deterministic control sample; an unreproduced finding stays inconclusive and search alone never yields green), `ax-domain-1` free text (`minLength`/`maxLength`), optional object properties and disjoint `oneOf`/`anyOf` alternatives, canonical JSON (`ax-json-1`), RFC 6901 JSON Pointer diffs, optional inert seed corpus from tests/docs with provenance and deterministic alteration rounds (`--corpus`), deterministic change words/numbers read inertly from unified diffs and version help (`--change-diff`, `--change-help-old`/`--change-help-new`, capped at 48 words/60-byte tokens, public metadata keeps only hashes/counters/rank+word-index refs, new-only words altered before common words, E055/E056), and zero network/LLM/cloud dependencies.

## Installation & Build

### Requirements
- Linux x86-64
- [Blood](https://blood-lang.org) `0.0.26`
- Clang 16+

### Build & verify from source

```sh
# Build subjects + CLI first when running the full suite from a clean checkout
mkdir -p target/subjects
for s in inv_dedup inv_apply_all bad_trailing bad_hang noisy; do
  (cd "subjects/${s}" && blood build -o "../../target/subjects/${s}")
done
blood build axiom.dogfood.current.main -o target/subjects/dogfood_canon_current
blood build axiom.dogfood.reference.main -o target/subjects/dogfood_canon_reference
blood build -o target/axiom

blood check
blood lint
blood test
./target/axiom --version
```

## Releases & Pre-releases

Publishing is **authorized, never automatic**: closing an internal milestone,
merging a PR or reaching a version number does not publish a release. Only an
explicitly authorized tag push triggers `.github/workflows/release.yml`.

- **Stable tag:** `vX.Y.Z` (published as a normal release only when `X > 0`).
- **Pre-release tag:** `vX.Y.Z-rc.N`, `vX.Y.Z-pre.N`, etc. (strict SemVer
  2.0.0, including prerelease numeric identifiers without leading zeros);
  all `v0.*` tags are also marked **pre-release**.
- The tag's core `X.Y.Z` version must equal both `package.blood` and
  `AXIOM_VERSION` in `cli/args.blood`, and `CHANGELOG.md` must contain that
  exact version section. The binary reports `axiom X.Y.Z ...` (the core
  version; a `-rc.N` suffix lives only in the tag and GitHub pre-release flag).
- The tagged commit must be reachable from `main`, and the remote tag must
  still resolve to that same commit at publish time.
- An existing GitHub Release **or draft** for the tag is **never overwritten**
  (`--clobber` is not used); a version is immutable once published.
- The `publish` job uses the GitHub `release` environment. Configure
  **Settings → Environments → `release` → Required reviewers** (and a tag
  protection ruleset for `v*`) to make authorization an explicit external gate.

For maintainers, configure that `release` environment once before the first
authorized publication. The Blood `0.0.26` archive hash is pinned literally in
`.github/actions/setup-blood/action.yml` (not fetched from the same release as
a mutable checksum file).

When authorized, the release flow is:

```sh
git switch main
git pull --ff-only
git tag -a v0.2.1 -m "AXIOM 0.2.1"        # or e.g. v0.2.2-rc.1
git push origin v0.2.1
```

The workflow runs in this order:

1. `validate` checks the tag format, version metadata, `main` ancestry and
   published-release immutability with a read-scoped token (GitHub may hide
   drafts from read tokens).
2. `quality` runs the same reusable CI quality gate used by pull requests
   (`ci.yml`: shell regression tests for the release scripts, Blood check,
   lint, 170+ tests, CLI/dogfood smoke, release package dry-run and out-of-tree
   install smoke, detector-bench self-checks when present).
3. The `publish` job waits for the `release` environment gate (required
   reviewers), then immediately runs a lightweight write-scoped
   `publish-release.sh --preflight` to re-check tag provenance and
   immutability **including drafts** before installing Blood or building.
   It then installs Blood, builds the `--release` binary, verifies
   `axiom <core version>`, packages
   `axiom-<tag>-linux-x86_64.tar.gz` + `SHA256SUMS.txt`, installs the archive
   in a temporary directory outside the source tree and smoke-tests it.
4. It creates a **draft** release through the API, uploads both assets with
   `curl` (explicit `Content-Length`, retries, timeouts, credentials and
   `upload_url` tied to the release id), verifies the draft has exactly two
   assets in `uploaded` state with the exact local sizes, and only then
   publishes the same release **id** (draft-then-publish). A failed upload
   leaves an unpublished draft rather than a partial public release; because
   existing releases and drafts are never overwritten, remove/inspect a
   leftover draft manually before retrying.

Pull requests and `main` pushes run `.github/workflows/ci.yml`, including the
release package dry-run (same packaging and out-of-tree install smoke) and,
when `bench/detector/` exists, the Python detector-bench self-checks. The
release helper scripts under `.github/scripts/` are covered by stubbed
`gh`/`git`/`curl` regression tests executed right after checkout. The detector
measurement bench, its sealed-truth workflow and reproduction commands live in
[`bench/detector/README.md`](bench/detector/README.md).

## Usage

```sh
# Help & version (never executes subjects or reads workspace config)
axiom --help
axiom --version

# Compare recorded observations (zero process execution)
axiom compare --recorded tests/fixtures/inventario.json
axiom compare --recorded tests/fixtures/inventario.json --format json

# Compare two registered binaries over a bounded ax-domain-1 schema.
# Live compare requires the operator's own --scope/--domain; new campaigns use
# ax-gen-3 (boundary corpus + seeded exploration) by default; pass --generator
# ax-gen-1 or ax-gen-2 only to reproduce old campaigns. ax-domain-1 supports
# free text via minLength/maxLength, optional properties (required subset) and
# pairwise-disjoint oneOf/anyOf alternatives.
axiom compare \
  --old old_inv --new new_inv \
  --scope inventario --domain orders-1 \
  --schema tests/fixtures/input.json \
  --catalog catalog.json \
  --cases 100 --seed 42 --max-invocations 10000 --deadline-ms 120000 --format json

# Add real input examples from tests/docs as inert seed corpus and alter them
# deterministically (remove/repeat/reorder/mix, keeping new-shape inputs for later rounds)
axiom compare \
  --old old_inv --new new_inv \
  --scope inventario --domain orders-1 \
  --schema tests/fixtures/input.json \
  --catalog catalog.json \
  --cases 100 --seed 42 \
  --corpus ./tests --corpus-rounds 2 --corpus-cases 64 --format json

# Guide alteration with words/numbers from the change (inert reads): the unified
# diff and old/new help pair require --corpus and effective --corpus-rounds >= 1.
# Max 1 MiB per file, 60-byte tokens, 48 words; new-only words are tried before
# common words. Public metadata keeps only hashes/counters and word indexes.
axiom compare \
  --old old_inv --new new_inv \
  --scope inventario --domain orders-1 \
  --schema tests/fixtures/input.json \
  --catalog catalog.json \
  --cases 100 --seed 42 \
  --corpus ./tests --corpus-rounds 2 --corpus-cases 64 \
  --change-diff change.diff \
  --change-help-old old-help.txt --change-help-new new-help.txt \
  --format json

# Compare real standalone programs without a JSON wrapper (full-program-v1)
# Fixed args and initial files come from the trusted catalog; stdin receives the
# generated strict JSON input. Stable nonzero exit codes are comparable behavior,
# stdout/stderr are observed as UTF-8 text or raw bytes (hex chunks), and each
# attempt's randomized workdir is normalized to <workdir>. Infrastructure failures
# (timeout/spawn/signal/output limit) remain inconclusive. Catalog args/files are
# a closed bounded schema (NUL-free args, safe relative unique/non-conflicting
# paths, <=65536 bytes per file) and subjects run in an isolated cwd containing
# only their declared files. Evidence persistence (--store) is not yet part of
# full-program-v1 (recording/1 stays strict-int-v1).
axiom compare \
  --old cat --new wc \
  --profile full-program-v1 --scope tests --domain foreign-1 \
  --schema tests/fixtures/input.json \
  --catalog catalog-with-args-files.json \
  --cases 10 --seed 42 --format json

# Replay, inspect, explain or resolve stored evidence by the report's local run id
axiom replay --store prod_store --run <report.run_id> --format json
axiom inspect --store prod_store --run <report.run_id> --format json
axiom explain --recorded tests/fixtures/inventario.json --case duplicate --format json
axiom resolve --store prod_store --run <report.run_id>

# Read-only access to an external production store (signed approver proofs)
axiom compare --recorded rec.json --store prod_store \
  --approval-source approval_source.json \
  --approval-public-key approver_pubkey.txt --format json
```

## Dogfooding

AXIOM audits itself with its own `compare` / `inspect` / `replay` pipeline. `blood test -k dogfood` runs two evidence-producing loops:

- **Golden corpus:** records, inspects and replays the shipped fixture recordings (`inventario`, `descuentos`, `errores`).
- **Differential `ax-json-1` audit:** compares the production canonical JSON serializer against an independent reference implementation over 60 generated cases (60 inputs explored once per subject = 120 search attempts, control sample of 6 inputs confirmed with 3 attempts per subject = 36 verdict attempts), requiring `observed_ok` with zero violations.

```sh
BLOOD_NO_VERDICT_CACHE=1 blood test -k dogfood
```

Build the two dogfood subjects (`target/subjects/dogfood_canon_current` and `dogfood_canon_reference`) as shown above first. Persistent evidence collection commands and expected counts live in [`dogfood/README.md`](dogfood/README.md).

## Exit Codes & Precedence

When multiple conditions occur in a run, all findings are preserved and the highest-precedence status determines the process exit code:

| Precedence | Exit | Status | Meaning |
|---:|---:|---|---|
| 1 | `70` | `internal_error` | Broken invariant or internal I/O failure |
| 2 | `4` | `rejected` | Invalid CLI flags, schema, catalog, or recording before execution |
| 3 | `3` | `inconclusive` | Timeout, crash, invalid JSON, instability (e.g. `7, 7, 4`), or budget exhausted |
| 4 | `2` | `violation` | At least one subject violates an active confirmed expectation |
| 5 | `1` | `needs_decision` | Stable behavioral disagreement without an active business rule |
| 6 | `0` | `observed_ok` | Full planned coverage with no pending discrepancies or violations |

## Architecture

```mermaid
flowchart TD
    CLI["CLI (cli/args.blood, cli/report.blood)"] --> APP["Use Cases (app/compare.blood)"]
    APP --> CORE["Pure Domain (domain/value, diff, spec, observation, shrink)"]
    APP --> ADAPTERS["Adapters (adapters/runner, evidence_store)"]
    ADAPTERS --> OS["Blood std.sys (Process, Fs, Stdio)"]
```

```text
.
├── package.blood              # Blood manifest & explicit host capabilities
├── main.blood                 # Composition root & stdio/env boundary
├── cli/                       # Flag parsing, exit codes, text & report/1 JSON formatters
├── domain/                    # Pure core: strict-int-v1, ax-json-1, ax-domain-1, partitions, shrinking
├── app/                       # Live campaign orchestration & budgets
├── adapters/                  # Linear PipeChild process runner (strict-int-v1 & full-program-v1) & atomic private evidence store
├── subjects/                  # Standalone synthetic Blood binaries for runner & E2E tests
├── dogfood/                   # Self-audit harness (golden corpus + differential ax-json-1 check)
├── tests/fixtures/            # Self-contained JSON fixtures (inventario, descuentos, errores, input)
├── docs/progress/             # Persistent milestone state (current.json) & per-version evidence
└── .github/workflows/         # CI (check, lint, test, E2E smoke) & tagged release packaging
```

## Design Principles

1. **100 % Local & Offline:** Zero LLM calls, telemetry, or remote services in normal workflows.
2. **Closed Trusted Catalog:** Arbitrary paths or shell strings are never executed; live runs require an operator-registered catalog.
3. **Human Authority Boundary:** Proposals and imported data never self-approve; confirmed human decisions are stored separately from agent outputs.
4. **Effect-Explicit Blood Core:** Host access (`Fs`, `Process`, `Clock`, `Stdio`) is declared via Blood's `needs` system and substituted cleanly in tests (`MemFs`, `Clock.Fixed`).

## Roadmap

| Phase | Versions | Goal | Status |
|---|---|---|---|
| **F01** | `0.0.1` – `0.1.0` | Viability, strict JSON, canonical diff, supervised runner, shrinking & live CLI | Verified (`v0.1.0`) |
| **F02** | `0.1.1` – `0.2.0` | Intent Memory: private evidence store, data replay, proposals, human authority & `verify` | Verified (`0.2.0`) |
| **F03** | `0.2.1` – `0.3.0` | Real detector: finds behavior changes without being told where to look, proven blind | In progress (`0.2.8`) |
| **F04** | `0.3.1` – `0.4.0` | Real human approval and bounded agent interface (local MCP server reusing the same engine) | Planned |
| **F05** | `0.4.1` – `0.5.0` | CI and provenance: actionable reports without running incoming changes in a privileged context | Planned |
| **F06–F08** | `0.5.1` – `0.8.0` | Remaining exploration/counterexamples, multi-agent revisions, crash-safe memory | Planned |
| **F09–F10** | `0.8.1` – `1.0.0` | Stabilization, measurement, packaging & stable `1.0.0` contract | Planned |

## When AXIOM is not the right tool

- **General equivalence proving:** AXIOM compares observable behavior over a bounded JSON domain; it does not prove equivalence of arbitrary programs.
- **Unbounded floating-point math:** `strict-int-v1` deliberately rejects floats and exponents (represent money in integer minor units).
- **Automated business policy invention:** AXIOM will never guess whether your business should allow duplicate charges or negative stock.

## Security

See [SECURITY.md](SECURITY.md) for our threat model, trust boundaries, and vulnerability reporting process.

**Important scope notes:**

- **Digests are not signatures:** AXIOM uses SHA-256 for cryptographic content pins (registered binaries), evidence integrity digests, and content-addressed evidence/run ids, and 64-bit FNV-1a for internal case-identity indexing and approval binding checks. These detect corruption and consistency mismatches, but they are **not** digital signatures and do not defend against an adversary who can write to the local store or binaries. Production approvals use separate Ed25519-signed `approval_source/2` proofs.
- **Local threat model:** The private evidence/decision stores protect against accidental overwrites, partial writes, inconsistent metadata, and agent/CLI misuse on a single operator machine. Protect the store directory with OS permissions and backups; AXIOM does not replace filesystem access control.
- **Production approval boundary:** The CLI exposes only `axiom confirm-fixture` and requires `--fixture-demo`; it can never confirm a production decision. Production confirmation requires an external approver supplying an `ApprovalSource` through the internal approval port (`confirm_proposal_to_store`), with proofs bound to the exact proposal/event. Read-only commands can load a production store only when the operator supplies an Ed25519-signed `--approval-source <file>` (`approval_source/2`) together with the out-of-band trusted `--approval-public-key <file>`; these invocations never write evidence or lock files into the production store (`evidence_id` is `"none"`). No agent command auto-approves business rules.
- **Bounded runtime:** Live runner streams stdin via non-blocking `write_some` while draining stdout/stderr live over pipes (1 MiB / 64 KiB limits) and aborts on overflow; campaigns enforce a 120 s wall-clock deadline (configurable down via `--deadline-ms`, max 120000) plus 256 MiB cumulative retained-value budgets (compare and verify), with default 10,000 essential invocations configurable up to 3,000,000 via `--max-invocations`; catalogs are capped at 256 subjects and only selected subjects are pinned/hashed (once per attempt); recordings/evidence/decision logs are bounded at 16 MiB with 1 MiB, depth 32 and 65,536 nodes per embedded value. Private stores enforce 0700 directories and 0600 files/locks (existing managed dirs must be real directories, not symlinks) and keep fixture-demo and production evidence in separate trust zones; imported sibling metadata is untrusted and its rules never grant authority; binary identity pins resolve symlinks, require regular files (non-blocking no-follow open, rejecting FIFO/device paths), cap artifact size, stream hashes and execute the verified fd (scripts via a private verified copy); human text outputs escape C0/DEL/C1 control characters while canonical JSON preserves the `ax-json-1` contract bytes (escaping only U+0000–U+001F). **Degraded supervision profile:** Blood's stdlib does not impose a 256 MiB cgroup/rlimit memory cap or catch descendants that escape the process group with `setsid`; restrict execution to trusted local binaries and use OS-level isolation (cgroups/users) where those guarantees are required.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, Blood verification gates (`blood check`, `blood lint`, `blood test`), pull-request and release workflow, and the [Code of Conduct](CODE_OF_CONDUCT.md). Security reports follow [SECURITY.md](SECURITY.md).
