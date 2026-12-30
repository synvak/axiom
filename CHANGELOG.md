# Changelog

All notable increments to AXIOM are documented in this file.
Until `1.0.0`, version numbers represent internal verified milestones; external publication requires explicit authorization.

## [0.2.6] - 2026-12-30
### Added (F03 · Ficha 026 — Ejemplos reales alterados, ADR-040)
- **Inert seed corpus from tests and docs (`--corpus <path>`):** scans a bounded tree (regular files only, symlinks/special files skipped, `MAX_CORPUS_FILES`/`MAX_CORPUS_FILE_BYTES`/`MAX_CORPUS_TOTAL_BYTES`/depth caps) and extracts strict JSON values that validate against the domain schema from test files and documentation as inert text; nothing found in a document is ever executed. Equal canonical values merge into one seed case that keeps every source reference (`test:rel:line`, `doc:rel:line`) and a deterministic `sha256` corpus identity; invalid JSON/domain values are ignored and counted.
- **Deterministic alteration rounds (`--corpus-rounds`, `--corpus-cases`):** approved generated cases and corpus seeds feed remove, repeat, reorder and mix mutations (`ax-domain-1`-validated, deduplicated, seed/round/parent-rotated, bounded per parent); corpus seeds are loaded as planned cases alongside the approved cases and each mutation keeps provenance (`mutation:round=R:op=...:parent=case_N`). Inputs that expose a new structural response shape are retained and altered again in later reproducible rounds; when no new shape appears only the first round runs. `--corpus` is live-only (rejected with `--recorded`), flags are range-checked and defaults are 2 rounds / 64 cases.
- **Evidence and inspection:** `recording_meta/1` gains an optional closed `corpus` block (format `seed_corpus/1`, sha256, rounds, files/skipped_files, extracted/unique/mutated/cases, truncated, per-case origin references) cross-checked against `CampaignEvidence` `corpus_sha256`/`corpus_cases`; the strict parser validates bounds, unique ids, reference syntax and closed keys. `compare` text coverage reports the corpus identity/cases, `inspect` JSON adds `corpus` and text shows corpus counters/origins, and `compare --recorded --store` preserves the imported corpus metadata.
- **Acceptance and regression tests:** `corpus_tests.blood` covers E051 (same value from test and doc becomes one case with two references and inert shell text is never executed), E052 (same seed + same corpus produce identical evidence payloads and metadata), alteration coverage of remove/repeat/reorder/mix + round 2 retention, no-new-shape single round, invalid corpus path/rounds/recorded-mix rejections, and closed corpus metadata round-trip/cross-check/unknown-key/reference validation; version `0.2.6`, README/CHANGELOG/docs updated.
- **Measurement bench evidence:** the 0.2.2 detector bench was extended outside Blood with an optional `axiom_corpus` method (`bench/detector/lib/{methods,evaluate,join,corpus_fixture}.py`, 33/33 self-checks) and run against the frozen 50-change truth with AXIOM 0.2.6: `axiom_current` without corpus detected 27/40 breaking changes (67.5%, 0/10 false alarms) and `axiom_corpus` with real tests corpus and alteration rounds detected 33/40 (82.5%, 0/10 false alarms), `E044 annulled=0`; `minify` rose 14/20 → 20/20 and `gron` stayed 13/20. Multi-seed audit (evaluation seeds 42–46): mean `axiom_current` 60.5% (min 55.0%, max 67.5%) vs `axiom_corpus` 77.5% (min 72.5%, max 82.5%), improvement in all 5 seeds, 0/10 false alarms in every seed/method. Evidence: `docs/progress/0.2.6-bench.md`, `docs/progress/0.2.6-bench-report.md` and `docs/progress/0.2.6-bench-multiseed.md`.
- **External review and closure:** blind adversarial review R1 (Gemini 4 Neon Medium via `agy`) found 1 High + 3 Medium + 2 Low (preflight corpus timing/control-sample mismatch, imported corpus metadata validation, extraction attempt bound, control-character filenames, `adapter_lines`, usage/HANDOFF); fixed with regression tests in `9373651`. Re-review R2: **APTO 0C/0A/0M/1B**; the low replay corpus-origin validation fixed in `3b9f139`. **0.2.6 closed:** PR #21 merged into `main` as `8366f4a`; main CI run 52822810470 green (207/207 Blood tests cold + 33 bench self-checks).

## [0.2.5] - 2026-12-30
### Added (F03 · Ficha 025 — Búsqueda separada y pasada rápida)
- **Search is not judging (ADR-038):** live `compare` now explores every planned input once per subject (40 search attempts for 20 cases x 2 subjects) and only classifies single-observation differences or errors as candidates; exploration never builds a `CaseOutcome`, never emits green and never satisfies an expectation rule. Every candidate finding and a deterministic control sample of clean inputs (all inputs for campaigns of <=10; otherwise every 10th index starting at 0, i.e. `ceil(target/10)`) are confirmed with the stable three-attempt-per-subject profile (ADR-013).
- **E049 unreproduced findings stay inconclusive:** a candidate difference that does not repeat under confirmation is forced to `inconclusive` with all subjects marked unstable, in live campaigns and when re-evaluated from stored/imported evidence. `recording_meta/1` records `unreproduced_cases` and replay/compare/resolve/explain fail closed on unknown ids, reject unreproduced metadata on `verification/1`, keep the finding inconclusive even when an active expectation rule would match the equal confirmation values, and preserve the metadata when `compare --recorded --store` persists imported evidence.
- **E050 no green from exploration alone:** clean exploration-only inputs are not verdict cases; an `observed_ok` outcome requires confirmation of the control sample. A budget that covers only exploration (for example cases 20 with `--max-invocations 51`) is rejected before spawning any subject; one invocation less than the new minimum is rejected with `essential invocations`.
- **Honest attempts and coverage split:** report `attempts` counts confirmed observations only; campaign evidence adds `explored` and `search_attempts` (legacy metadata without them treats `explored = tried`), text coverage shows `explored=N` when it differs from `tried` and `search_attempts=N`. A clean 20-case campaign now needs 52 invocations (40 exploration + 2 control cases x 2 subjects x 3 confirmation) instead of 120, and reports `planned=2 ok=2 attempts=12 explored=20`. Candidate confirmation consumes remaining budget; partial/evidence/deadline accounting keeps `explored + skipped == target`.
- **Acceptance and regression tests:** `fast_pass_tests.blood` covers E049 live + store/replay, E050 no-green-from-exploration and pre-spawn budget rejection, the 52-vs-51 boundary and 20-case control-sample count, plus `unreproduced` metadata fail-closed/rule-resistance/store preservation; `expectation_tests.blood` extends closed metadata parsing/round-trip validation for `explored`, `search_attempts`, `unreproduced_cases`, unknown ids/types/duplicates/bounds and legacy compatibility; campaign/dogfood tests updated for the new confirmed-report counts; version `0.2.5`, README/CHANGELOG/dogfood/CI smoke expectations updated.
- **0.2.5 closed:** PR #18 merged into `main` as `4885e1f` after external blind re-review R2 **APTO**; `main` CI green (195/195 Blood tests cold + Detector Bench Self-Checks).

## [0.2.4] - 2026-12-30
### Added (F03 · Ficha 024 — Programa entero)
- **New `full-program-v1` observation profile (`compare --profile full-program-v1`):** receives fixed `args` and initial `files` from the trusted catalog (never derived from generated JSON), delivers the generated canonical strict-int JSON value on stdin, and observes exit code, stdout and stderr without requiring zero exit or JSON output. Trusted catalog entries are a closed schema with bounded `args` (count/size/NUL-free) and `files` (count/per-file/total bytes, validated relative paths, parent directories created inside the isolated attempt workdir).
- **Stable nonzero is comparable behavior; infrastructure failures stay separate:** every stable `0..255` exit code is part of the observed value (`{"exit_code":N,"stdout":...,"stderr":...}`), so error-before/success-after is a visible `needs_decision` difference (E047); timeout, spawn error, signal, cancelled and output-limit remain typed `Attempt.Err` and never become equality.
- **Text-or-bytes observations with declared workdir normalization:** valid UTF-8 streams are compared as chunked text, arbitrary bytes as lowercase hex chunks (`encoding: "bytes"`); every occurrence of the per-attempt randomized workdir path is replaced with `<workdir>` before comparison, so messages citing the temporary folder do not raise false alarms (E048). Output caps remain 1 MiB stdout / 64 KiB stderr and the encoded observed value must fit the 1 MiB strict-int value cap.
- **Safe profile boundaries:** `--profile` is live-only (rejected with `--recorded`), unknown profiles are rejected before work, `strict-int-v1` remains the default and refuses selected catalog subjects carrying `args`/`files`, `verify` refuses such subjects, and `--store`/evidence persistence is rejected for `full-program-v1` because the read-only `recording/1` contract is strict-int-v1 (next contract version will cover full-program evidence).
- **Acceptance and regression tests:** CLI E047 error-vs-success difference, CLI E048 `pwd`-style temp-dir message normalization, CLI args/files/stdin/nonzero/bytes/diagnostic bounds plus profile rejections, runner tests separating stable nonzero from timeout/signal/spawn/output-limit, text vs bytes hex encoding, workdir normalization across retries, and catalog validation negatives (`../escape`, absolute path, NUL arg, duplicate/prefix-conflicting file paths). Pinned catalog identities preserve `args`/`files`; each attempt runs in an isolated `cwd` containing only declared files while the verified script copy/ELF symlink lives in a separate private `bin/` directory; the per-file content cap is aligned to the effective 65,536-byte strict JSON string limit. Also compared real foreign programs without wrappers: `/bin/cat` vs `/usr/bin/wc -c` shows the visible output difference (`"false\u000a"` vs `"6\u000a"`) and `/bin/pwd` vs `/bin/pwd` is `observed_ok` after workdir normalization (evidence in `docs/progress/0.2.4.md`).
- **0.2.4 closed:** PR #15 merged into `main` as `45f3ab8` after external R2 **APTO 0C/0A/0M/1B**; PR #16 (`7dfc4b5`, merged as `dbfab6e`) made the E048 CLI test self-contained after main CI exposed order-dependent schema reuse (exit 4 on clean checkout); main CI green (188 Blood tests cold + detector bench self-checks).
### Added (TDD working rule)
- **Mandatory red → green → refactor TDD rule** in `AGENTS.md` and `CONTRIBUTING.md`: list behaviors first, write a failing test that fails for the expected reason (record command + observed failure in `docs/progress/<version>.md`), make the minimal vertical change, refactor only green, add regressions for every behavior change/bugfix, keep tests deterministic/offline with negative controls, never weaken assertions to force green, and pass `blood check && blood lint (0 findings) && blood test (0 failures/0 skipped)` before commit/PR.

## [0.2.3] - 2026-12-30
### Added (F03 · Ficha 023 — Evidencia completa, ámbito propio y verde honesto)
- **`ax-gen-2` generator and `--generator` selection:** new SplitMix64 64-bit stream with unbiased rejection sampling (independent of the `ax-gen-1` low-bit correlation), deterministic vectors and legacy `ax-gen-1` selection preserved for reproducing old campaigns; new live campaigns default to `ax-gen-2` and never announce exhaustion before generation completes.
- **Self-identifying campaign evidence:** live `compare` and `verify` persist a closed `campaign` block inside `recording_meta/1` with generator id, seed, full domain schema + `schema_sha256`, subject binary SHA-256 fingerprints, and `requested/target/tried/possible/possible_exact/exhausted/incomplete`; strict parsing validates schema hash, exact domain cardinality, effective target, exhaustion/incompleteness and attempted+skipped accounting, rejects mixed shapes and untrusted metadata whose tried count disagrees with the recording, and keeps legacy metadata without `campaign` readable.
- **Own scope and domain for live compare:** `compare` now requires `--scope <id>` and `--domain <id>` (validated ids), records them in comparison/evidence/report, and applies only rules of that own scope/domain so two projects sharing a store never share a rule by accident (E046); `--recorded` rejects live flags.
- **Honest coverage in reports:** text reports (compare/verify/replay) and `inspect` declare `coverage: tried=N of M possible ... exhausted/incomplete` plus `campaign: generator/seed/schema_sha256/binaries`; partial campaigns are never presented as exhaustive, `inspect` adds the `campaign` object and `not_exhaustive` limitation, and `report/1` JSON stays closed/unchanged.
- **Acceptance and regression tests:** E045 (`ax-gen-2` two booleans reach all four combinations), E046 (same input in two scopes/domains of one store does not share rules), generator vectors/bounds, campaign metadata round-trip/strict rejection (cardinality/target/exhaustion/shape/skipped), text/JSON report coverage, stored evidence inspect/replay/verify coverage, forged metadata mismatch, and CLI flag/generator rejection (180 Blood tests cold).
### Fixed (Bench harness sanitation before 0.2.3)
- **Go subject wrapper replaces the Python per-invocation wrapper:** `bench/detector/tools/gomutate/cmd/subjectwrap` keeps the JSON protocol, minimal environment, isolated per-call workdir, bounded output with full SHA-256 hashes and process-group timeout; removes ~30 ms Python startup per subject call.
- **I02 timeouts/spawn failures emit no comparable JSON:** wrapper exits 124/127 without a value payload, so timeouts can no longer become `observed_ok`; covered by self-checks.
- **Confirmed finding vs official verdict:** rows carry `confirmed`, `differences_observed`, `seed` and `inputs_sha256`; `join` reports confirmed detections separately from official verdicts, counts neutrals with a real verdict, and adds per-repo breakdown without changing AXIOM's `inconclusive` status.
- **Multi-seed audit (`--seeds`):** repeats only AXIOM methods per seed and publishes mean/min/max ranges; 20-seed audit (42–61, `results sha256=94da286c08c789707591422e36e16a91be38a09504b56c5d47a74d68c568254e`, `annulled=0`): `axiom_current` 40.8% confirmed mean (min 12.5%, max 67.5%; seed 42 is the max), 24.5% official-verdict mean; `axiom_ideas` 35.0% constant; naive 55.0% and behave 25.0%. Evidence: `docs/progress/0.2.2-harness-fix.md` and `docs/progress/0.2.2-harness-fix-multiseed.md`.
- **Honest adapter lines and traceability:** `adapter_lines` counts only the AXIOM method function + Go wrapper + shared adapters; E044 rejects duplicate `(change_id, method, seed)` rows; bench self-checks expanded for wrapper, timeout/invalid input, partial finding and multi-seed audit.

## [0.2.2] - 2026-12-30
### Added (F03 · Ficha 022 — Banco de medida del detector)
- **Measurement bench outside Blood (`bench/detector/`):** `tools/gomutate` generates deterministic AST Go mutations in pinned non-exam repos `gron` (`88a6234e…`) and `minify` (`326bee20…`); `lib/generate.py` keeps only test-green candidates, confirms stable differential-oracle witnesses and seals truth in `AXIOM_BENCH_SEALED` outside the workspace and the product repository; `lib/evaluate.py` runs the four shared-budget methods (`axiom_current`, `axiom_ideas`, `naive_script`, `behave`) with the frozen AXIOM `0.2.1` binary and freezes results; `lib/join.py` unseals truth only after `results.sha256` is pinned, validates E044 `comparison_key` from hashes on disk and renders the per-change/per-method report.
- **Evidence (50 changes):** 20 breaking + 5 neutral per repo (gron tested 312 candidates; minify tested 5676 of 23456 with cap raised to 7000); `truth sha256=627886690c7d1405cdeeccc4f557be5f0fdfe1b801e7efe302b770243b7ce2c0`, `results sha256=ca3a503eaf5a026a2ae21ef1861707499f160794390a523d95a31184367dd7cc`; E043 discards `test_red=2381`, `compile_error=504`, `unproven=3045`; E044 `annulled=0`. Results: `axiom_current` 17/40 breaking (42.5%, 25 no-verdict on gron from incomplete `ax-gen-1` campaign), `axiom_ideas` 14/40 (35.0%), `naive_script` 22/40 (55.0%), `behave` 10/40 (25.0%), 0 false alarms on 10 neutrals. Ideas do not gain the required ~20 points: redesign them before programming 0.2.6/0.2.8 and fix incomplete generation in 0.2.3 (`ax-gen-2`). Full evidence table: `docs/progress/0.2.2-report.md`. External reviews of the bench (Gemini 4 Neon Medium): Round 1 NO APTO → fixed; Round 2 NO APTO 0C/0A/4M/5B → fixed in `b3d4b20`; Round 3 APTO 0C/0A/0M/3B → lows fixed in `8027c62`/`0440b4e`; Round 4 APTO 0C/0A/0M/3B (`REV-B4-01..03` fixed in docs closure); PR #10 CI green and merged into `main` as `89d3264` — **0.2.2 closed**.
- **Bench self-checks (21 Python tests):** E043 red-test discard/count and compile/timeout split, E044 mismatch annulment and matching score, oracle witness/stability and minimal subject environment, sealed-directory guards, isolated per-invocation temp dirs, timeout process-group kill, zombie-safe liveness, wrapper hashes/protocol rejection, deterministic closed-list probes, gomutate dedup and duplicate join rows rejection.
### Added (Repository governance and security)
- **Community and governance files:** `.github/CODEOWNERS`, issue forms (`bug_report`, `feature_request`, `config.yml` linking private Security Advisories), `PULL_REQUEST_TEMPLATE.md` with security/compatibility checklist, Contributor Covenant 2.1 `CODE_OF_CONDUCT.md` with exact private reporting channels, and `CONTRIBUTING.md`/`README.md` links.
- **Dependency automation and CI hygiene:** weekly Dependabot for `github-actions` and the bench's Go module (`/bench/detector/tools/gomutate`) after the module landed; CI validates Conventional Commits PR titles on `opened`/`synchronize`/`reopened`/`edited` (rejecting whitespace-only summaries) via `check-pr-title.sh`, validates every Dependabot directory/manifest via `check-dependabot-paths.py`, and all `actions/checkout` uses set `persist-credentials: false`. External review PR #8: Round 1 NO APTO 0C/0A/2M/2B → Round 2 APTO 0C/0A/0M/1B; merged as `e40fe4f`.
### Fixed (Audit 30-12 correction)
- **Incomplete generation no longer announces proven exhaustion:** `generation_exhausted` is derived only after all planned unique inputs are generated (`target_info.1 && !generation_incomplete && skipped == 0`), so a multi-boolean incomplete campaign reports `campaign incomplete` without `proven domain exhaustion`; covered by campaign/CLI regression tests (172 tests total); `ax-gen-2` full coverage remains Ficha 023.
### Changed (CI and release readiness)
- **Reusable CI quality gate:** `.github/workflows/ci.yml` is callable via `workflow_call` and is reused by `.github/workflows/release.yml`, so release publishing runs the exact same checks as PRs/main (Blood check, lint, tests, CLI/dogfood smoke, version metadata consistency via shared `.github/scripts/check-version-metadata.sh`, release package dry-run and out-of-tree install smoke, plus detector-bench self-checks when `bench/detector/` is present). PR-only cancellation avoids cancelling main/tag runs.
- **Pinned Blood setup deduplicated:** shared local composite action `.github/actions/setup-blood` installs Clang and the pinned Blood 0.0.26 toolchain with the archive SHA-256 literal pinned in the action (not downloaded from the same release), with curl retries.
- **Release hardening (ADR-035):** strict SemVer 2.0.0 tag validation (`vX.Y.Z` or `vX.Y.Z-PRERELEASE`, rejecting numeric prerelease identifiers with leading zeros), shared strict core-version/metadata validation, tag commit must be reachable from `main` and remote tag identity is re-validated at publish time, prerelease classification (`v0.*` and `*-rc.N`/`-pre.N`), immutable draft-then-publish by release id through the GitHub API (works for drafts; assets uploaded with `curl` using the returned `upload_url`, explicit `Content-Length` and retries; draft verified to have exactly two `uploaded` assets with exact local sizes before `PATCH draft=false`), no `--clobber` and no duplicate release/draft, `environment: release` for external required-reviewer authorization, a draft-aware `publish` preflight before Blood setup/build (while `validate` documents its read-token visibility limit), and an out-of-tree installed-archive smoke test before publishing.
- **Release helper regression tests:** validation/publishing logic lives in executable scripts under `.github/scripts/` and is covered in CI right after checkout by `test-release-scripts.sh` using stub `gh`/`git`/`curl` binaries (strict tags, literal changelog section, paginated draft immutability, moved-tag TOCTOU, upload headers/Content-Length/retries, asset state/size/count verification, upload failure leaving an unpublished draft, lightweight/annotated tags and prerelease flags; all tags derived from the live package version).

## [0.2.1] - 2026-12-30
### Added (F03 · Ficha 021 — Servicios de aplicación)
- **Five shared application operations with closed DTOs** in `app/services.blood`: `compare_implementations`, `find_counterexample`, `list_unresolved_decisions`, `verify_behavior` and `explain_difference`; CLI `compare`/`resolve`/`verify` now call the shared operations without changing outputs. Added `axiom explain` (recorded or store/run) to expose `explain_difference`/`find_counterexample`.
- **F03 acceptance tests**: `E041` internal compare operation vs CLI classification parity over `inventario`/`descuentos`/`errores` (including active expectation rules from a fixture store); `E042` real emission failure on `resolve --out` after invoking the shared services leaves `decisions/events.json` byte-identical and reloadable; all five operations and counterexample/explain edge cases covered (`services_tests.blood`, suite 170 tests).
- **CI hardening:** pinned `actions/checkout` by commit SHA, `concurrency` cancellation only for non-main refs, job timeouts, forced cold test cache (`BLOOD_NO_VERDICT_CACHE=1`), tracked JSON fixture/progress validation, CLI dogfood smoke in isolated `mktemp -d` temporaries with `trap` cleanup and `python3 -m json.tool` validation (golden error fixture + differential `observed_ok`/360 attempts), release archive SHA-256 verification and binary version vs tag check.
- **Round 22 external re-review fixes (PR #4, `8f9cbe4`):** `REV9-M01` `explain` now rejects `verification/1` in `--recorded` mode and requires trusted active-rule coverage for `verification/1` in `--store --run` mode (tests for both paths, exit 4); `REV9-B01` `explain` documented in `--help` and `R11/M03` comment restored over `handle_inspect`; `REV9-B02` dogfood smoke store moved inside the trapped `mktemp -d` directory with mode 0700. Suite 170 tests cold.
- **Round 23 external re-review (PR #4, `bde2f46`):** **APTO** 0C/0A/0M/0B (`REV9-M01`, `REV9-B01`, `REV9-B02` verified closed by code, tests and black-box); GitHub Actions CI green.
- **Round 21 external review fixes (PR #4):** `REV8-M01..M04` and `REV8-B01..B03` closed with regression tests: validated counterexample witnesses/primary cases and `original_case_id`, real emission-failure E042, `first_diff_path: Option<str>` distinguishing root/nested/absent diffs, shared `apply_expectation_table` projection with active-rule E041 parity, uniform `pub fn` boundary with wired `explain`, CI cancellation isolation and release tag/version guard.
- **0.2.0 closed:** F02 verified and merged (PR #1/#2/#3, main `23464f1`, 162 tests at closure), dogfooding external review APTO; `REV5-B01` remains a future non-blocking improvement.
- **0.2.1 closed:** PR #4 merged into `main` (`c9b4384`) after Round 23 external APTO and green CI. Roadmap updated 2026-12-30 (`fases/F03.md`, `ADR-037..042`): next is Ficha 022 (0.2.2 detector measurement bench), MCP moves to F04.

## [0.2.0] - 2026-12-29
### Added (Dogfooding harness, 0.2.x experiment)
- **Self-audit pipeline:** AXIOM now exercises its own `compare` / `inspect` / `replay` stack on two reproducible loops (`dogfood_tests.blood`): a golden corpus over the shipped fixture recordings (`inventario` -> `needs_decision`, `descuentos` -> `needs_decision`, `errores` -> `inconclusive`, with verified stored evidence and matching replay counts) and a differential audit of production `canonical_json` against an independent `ax-json-1` reference implementation over a bounded schema (60 cases x 2 subjects x 3 attempts = 360 attempts, `observed_ok`, zero violations).
- **Dogfood subjects and docs:** `dogfood/{export,current,reference}.blood`, `tests/fixtures/dogfood_canon_schema.json`, and `dogfood/README.md` with persistent evidence-collection commands (`target/dogfood_store`); CI, README, CONTRIBUTING and HANDOFF build both dogfood subjects before `blood test` (full suite 162/162).
### Fixed (CI portability regression: fd-bound ELF argv[0] basename)
- **Runner argv[0] preservation on rust-coreutils systems:** fd-bound ELF execution now runs the verified open inode through a private 0700 workdir symlink named after the resolved binary basename (pointing at `/proc/self/fd/<raw>`) instead of passing `/proc/self/fd/<raw>` as argv[0]. Ubuntu 26.04 rust-coreutils rejects any argv[0] whose basename differs from `/proc/self/exe` (`Security violation: Requested utility 5 does not match executable name`), which broke ordinary `/bin/cat` and `/bin/echo` catalog subjects in CI; the private symlink preserves argv[0] semantics without copying large binaries and keeps fd-bound identity.
- **Test portability:** the fd-swap runner test now copies `/bin/sh` (ELF, not a multicall coreutils binary) and uses `-c 'echo verified'`, so it exercises the same fd-bound execution property on both GNU and rust-coreutils distributions.
- **CI:** full GitHub Actions workflow green (`blood check`, `blood lint`, `blood test` 160/160, smoke tests).
### Fixed (Round 14 external re-review residual on 5a38e2b)
- **REV3-M01 (store symlink validation bypass via trailing slash / `.` / `..`):** store paths are lexically normalized (`std.path.normalize`) before validation and before every join/path helper and store entry point, so `--store <symlink>/`, `--store <symlink>///`, `--store <symlink>/.` and symlink+`..` combinations are validated on the real final component and rejected consistently on read paths (`replay`, `inspect`, `resolve`, `compare`, `verify`) and write paths (`compare` live, `confirm-fixture`), including symlinked `decisions/` with root trailing-slash variants.
- **Regression test:** `r14_rev3_m01_store_path_trailing_slash_and_dot_do_not_bypass_dir_validation`; full suite 160 tests.
### Fixed (Round 13 external re-review residuals on b1ee359)
- **REV2-M01 (symlinked store directories on read paths):** every read path now validates existing `<store>`, `<store>/decisions` and `<store>/evidence` with `lstat` (real 0700 directory, never a symlink) before reading decisions, evidence, run references or fixture markers, so a symlinked store root or subdirectory fails closed in `compare`, `replay`, `inspect`, `resolve` and `verify`.
- **REV2-B01 (16 MiB evidence quota overflow):** when the next case would exceed the evidence document cap, the previously retained case prefix is preserved in `recording/1` with the overflowing case dropped and counted in `skipped` (replayable/consistent planned counts), and the real evidence-limit diagnostic is propagated on stderr instead of being replaced by the generic missing-recording error.
- **Regression tests:** `r12_rev2_m01_symlinked_store_directories_fail_closed_on_read_paths` and `r12_rev2_b01_evidence_quota_overflow_preserves_retained_prefix`; full suite 159 tests.
### Fixed (Round 12 external blind adversarial review on 31f1a86)
- **REV-A01 (bounded reads and store symlinks):** `read_text_bounded` opens non-blocking and validates the opened fd kind/size before reading (CLI paths reject FIFO/device without blocking); internal store records, locks and sidecars open no-follow so symlinks inside the private store (`decisions/events.json`, `decisions/store.lock`, evidence payloads/sidecars) fail closed.
- **REV-A02 (descriptor leak to subjects):** every open descriptor `>= 3` is marked close-on-exec before spawning a subject, so operator/orchestrator descriptors are not inherited by untrusted child processes.
- **REV-M01 (verification/1 consistency):** `compare --recorded` only accepts `recording/1`; `replay --recorded` rejects `verification/1` uniformly with or without sibling metadata; `replay --store` of a verify run reports `mode: "verify"`.
- **REV-M02 (cryptographic digests):** binary pins, evidence integrity digests and content-addressed evidence/run ids switch from 64-bit FNV-1a to SHA-256 (`sha256:<hex>` / `sha256:<len>:<hex>`, ids use the full 256-bit tag).
- **REV-M03 (`inspect`):** implemented read-only `axiom inspect [--store <dir>] --run <id> [--fixture-demo] [--format text|json]` (no process spawn): verifies run reference/digest/id binding and reports metadata, coverage, attempts and limitations.
- **REV-M04 (`ax-gen-1`):** live generation uses the normative ax-gen-1 LCG with unbiased rejection sampling (32-bit and high-low 64-bit), canonical-byte dedup, exact saturated domain cardinality, adjusted target with proven exhaustion, 20×target+100 sampling attempt limit, incomplete campaign accounting, and stderr exhaustion notes; CLI budget precheck uses the adjusted target.
- **REV-B01/B02:** evidence quota checks the real recorded case size instead of a worst-case estimate, selected-subject pinning uses `compute_binary_identity_until(deadline_ns)`, cross-case contradiction detection is O(n) via `(canonical input, subject)` indexing, and `resolve --store` loads the decision store once.
- **Regression tests:** 9 new r11 tests covering FIFO/symlink store rejection, inherited fd visibility, verification replay mode/rejections, SHA-256 vectors/id binding, `inspect` metadata/tampering/isolation, ax-gen-1 vectors/cardinality/exhaustion/incomplete campaigns, CLI exhaustion notes/precheck, and linear contradiction checks; full suite 157 tests.
### Fixed (Round 10 self blind reviews)
- **Non-blocking, no-follow artifact open:** the runner and identity pinner now open the resolved artifact with `ReadNonBlockNoFollow` before validating regular-file kind on the fd, so a catalog entry pointing at a FIFO/device cannot hang the campaign in a blocking open and a symlink swapped in after resolution is not followed; FIFO and `/dev/null` rejection added to the runner regression test.
### Fixed (Round 9 self blind reviews)
- **Per-embedded-value node cap:** envelope framing (`recording/1`, `verification/1`, `proposal/1`, `decision_log/1`, approval proofs) is bounded by its 16 MiB document cap, while the 65,536-node `strict-int-v1` limit is enforced per embedded value (`value_nodes_ok`), so a valid envelope may aggregate many large-but-valid cases or events without being rejected.
- **Fixture/production trust-zone isolation:** fixture-demo writes are rejected when a store already contains production evidence (and production writes when it contains fixture evidence), preventing `compare`, `verify` and `confirm-fixture` from contaminating an existing store with mixed-origin data; `resolve --store` enforces the same physical fixture-store isolation as `replay --store`.
- **Persistence failures are inconclusive:** `resolve --out` write failures and `confirm-fixture` store I/O failures now exit 3 (inconclusive) instead of being misreported as CLI rejections (exit 4).
- **FD-bound runner identity/execution:** the resolved artifact is opened once, stat/hashed through that same fd, and executed without a path-based TOCTOU: ELF binaries via `/proc/self/fd/<raw>` and non-ELF scripts via a verified private copy; a post-spawn `stat_fd` recheck detects in-place modification of the hashed inode, and the fd is closed on every exit path.
- **Regression tests:** r9 tests for live compare with many-node inputs round-tripping stored evidence, fixture write isolation and persistence exit codes, decision-log aggregate node values, per-embedded-value recording node limits, and fd-bound identity/script fallback/path-swap resistance.
### Fixed (Round 8 self blind reviews)
- **Untrusted imported metadata (I03/I07):** sibling `recording_meta/1` next to `--recorded` evidence is untrusted data; its `active_rules` never grant expectation authority in `compare`/`replay`/`resolve`. Imported replay stays observation-only (forced inconclusive), and `verification/1` requires active rules from a trusted decision store.
- **Closed recording contract:** `recording/1` no longer carries `skipped` (matches `contratos/recording.schema.json`); partial coverage lives in companion `recording_meta/1` and is preserved through store/replay. Limits are enforced per embedded value (`MAX_JSON_BYTES`), not per whole case, while the 16 MiB document envelope remains.
- **Store hardening:** existing managed store directories must be real 0700 directories (symlinks rejected), existing lock descriptors must be private 0600 regular files, and concurrent directory creation re-checks the winner. In-memory `MemFs` layers without POSIX mode bits remain supported.
- **Evidence/document caps and campaign accounting:** witness/evidence/meta/proposal/approval artifacts share the 16 MiB cap; live compare/verify stop before exceeding the evidence doc cap and retain executed cases even when a retained budget overrun happens (only never-started cases are skipped).
- **Replay fixture isolation:** `replay --store` checks the physical fixture store marker and rejects production evidence in a fixture-marked store even with `--fixture-demo`; imported `--recorded` fixture metadata requires `--fixture-demo` in resolve as well.
- **Scale/limits:** decision-log load and active-rule fold are linear (`EventLogLoadState`, ordered map); verify suite sorting is `O(n log n)`; pre-publish decision-log validation uses the strict parser; report/1 planned-count cap (3,000,000) is enforced on recordings/meta.
- **Regression tests:** added r8 tests for recording closed schema/value limits, store permission/symlink/lock checks, max-size input LF framing, executed-over-budget retention in compare/verify, fixture-store production-evidence rejection, and untrusted sibling metadata handling.
### Fixed (Round 2 adversarial review: A01-A08, M01-M10, B01-B03)
- **A01:** `replay --store` now applies the stored active intent rules (companion `recording_meta/1` record), never turning a violation into a false green; observation-only replay is declared explicitly and corrupt metadata fails closed.
- **A02/A03/A04:** reduction witnesses are secondary evidence stored apart (`reduction_witnesses/1` in `ev_*.witness.json`) and captured from the accepted evaluation; primary cases keep original input, identity, counts and recording, so `compare` and `replay` counts match.
- **A05/A06:** idempotent evidence puts verify the digest exists and matches; failed-publish digest cleanup runs inside the lock.
- **A07:** domain generation is bounded by serialized JSON bytes (`max_bytes_for_spec`, `generate_case_value_bounded`) and the runner rejects oversized payloads before spawning.
- **A08:** `run_id` is a unique per-execution reference (pid + wall clock + monotonic time + sequence), independent of content.
- **M01/M02:** round-trip validation before announcing stored recordings and before exporting `proposal/1`.
- **M03/M04/M05:** previous-generation preservation aborts on I/O error, idempotent retries leave `events.prev.json` untouched, and `"genesis"` is rejected as a real `event_id`.
- **M06:** `verify` persists its observations (`verification/1` evidence + judgment metadata) and reports a real `evidence_id`; `replay` supports `verification/1`.
- **M07:** `resolve --store` consults active rules, excludes resolved questions and reports violations (`--fixture-demo` supported).
- **M08:** isolated `confirm-fixture` CLI command (requires `--fixture-demo`) and a real-binary restart black-box test (`compare -> resolve -> confirm-fixture -> verify -> replay`).
- **M09/M10:** summaries/details derived from the definitive post-contradiction classification; shared expectation engine and domain-level profile/exit constants.
- **B01/B02/B03:** UTF-8 safe diagnostic truncation, single `AXIOM replay` header, and `--version` lists proposal/decision/suite profiles.

### Fixed (Round 7 self blind reviews)
- **Partial evidence:** `verification/1` carries `skipped` (later R8 moves recording coverage to `recording_meta/1`, keeping `recording/1` closed); replay/resolve preserve planned/skipped/exit counts; over-budget cases are not retained and count as skipped; verify never emits empty evidence.
- **Limits and envelopes:** recording/evidence/decision-log documents up to 16 MiB, with 1 MiB and depth 32 enforced per embedded strict-int value; envelope framing depth is allowed without rejecting valid values; decision event validation enforces value limits.
- **Fixture isolation:** fixture-origin recorded metadata requires `--fixture-demo` (no production laundering); `replay --store` supports `--fixture-demo` and rejects fixture evidence in production; `resolve --recorded` works with fixture metadata; evidence fixture marker is written only after a valid bundle and upgrades to the decision marker.
- **Catalog/IO bounds:** catalog capped at 256 subjects; only selected subjects are pinned, with deadline checks; binary identity is hashed once per attempt.
- **CLI/privacy:** `--deadline-ms` capped at 120000; text reports include `run_id`/`evidence_id`; store dirs are 0700, locks and proposal `--out` files 0600; resolve private view reports the correct origin; observation-only replay summaries are recomputed; idempotent bundle puts reject orphan witnesses.
- **Declared degraded profile:** README/SECURITY state that Blood std does not enforce cgroup/rlimit memory limits or catch `setsid` descendants; use OS-level isolation for untrusted subjects.

### Fixed (Round 6 self blind reviews)
- **Guide 05 budgets:** default campaign budget is 10,000 essential invocations, operator-configurable up to 3,000,000 via `--max-invocations`; `--deadline-ms` configures the campaign wall-clock deadline; shrink accepts up to 256 candidates per finding with 3,000 secondary invocations; retained-value cap is 256 MiB. Preflight rejects over-budget campaigns before spawning.
- **Report run references:** every report with evidence persists a `run_reference/1` alias (`run_<id>.run.json`) so `replay --store --run <report.run_id>` and `resolve --store --run <report.run_id>` resolve to the content-addressed evidence id; conflicting or corrupted aliases fail closed.
- **Fixture isolation:** evidence-only fixture stores are physically marked and production access is rejected; fixture decision/evidence markers remain distinct and the fixture marker is never backfilled in production.
- **Decision/evidence durability:** the log is published before markers (crash never leaves markers without a log); `events.prev.json == events.json` is accepted as an interrupted backup; an empty current log with non-empty previous generation fails closed; legacy verified logs backfill `.initialized` and fixture markers; private store writes use mode 0600 and report success once the atomic rename published the file.
- **Runner/process isolation:** normal subject completion terminates remaining process-group descendants; each attempt gets a fresh private 0700 workdir with a unique id; already-expired deadlines are rejected before reserving budget or hashing binaries.
- **Partial verify:** the deadline starts before catalog pinning; deadline/retained-budget exhaustion preserves completed cases and counts remaining planned cases as `skipped` (inconclusive exit), avoiding an unparseable empty verification document.
- **Tests:** regression coverage for run aliases, fixture evidence markers, budget flag ranges, process-group descendants, private workdirs, recovery/backfill states, and partial verify accounting.

### Fixed (Round 5 self blind reviews)
- **Canonical contract (`ax-json-1`):** `canonical_json` once again escapes only U+0000–U+001F and emits DEL/C1 as direct UTF-8 bytes; terminal neutralization lives exclusively in human text renderers, never in identity/approval bytes or machine JSON.
- **Runner live bounds:** stdin is streamed with non-blocking `write_some` in the same loop that drains stdout/stderr, so the 1 MiB/64 KiB limits abort immediately even with >64 KiB inputs; polling sleeps briefly when idle instead of busy-spinning.
- **Decision store locking/durability:** the lock inode is never unlinked; state is re-read inside the lock instead of trusting a stale fresh-store snapshot; orphan lock-only stores remain usable; `.initialized` markers and missing/empty/non-prefix `events.prev.json` checks fail closed; confirmed writes use `write_durable(..., .Stable)`; failed attempts roll back only markers they created.
- **Signed external approval source:** `approval_source/2` is signed with Ed25519 and requires an out-of-band `--approval-public-key <file>`; proofs embed raw JSON values so canonical inputs >64 KiB round-trip; production `--approval-source` access never writes evidence or lock files (`evidence_id` `"none"`).
- **Resolve flags:** `--proposal-id`, `--base-head` and `--out` are rejected unless an actual proposal choice (`--option`/`--custom`) was selected, including `--defer`/`--needs-context`.
- **Campaign/verify budgets:** compare and verify enforce a 120 s monotonic wall-clock deadline; verify enforces the cumulative retained-value byte budget and no longer clones the full recording before serialization.
- **Projection/UX/tests:** unstable subjects receive one Unstable verdict (no duplicate Matched/Violated verdict); `confirm-fixture` stdout no longer prints the machine store path; help text matches the two-subject live CLI; added regression tests for chunk-boundary identity hashing, large-input live stderr bounds, prev-generation absence, post-lock failure recovery, signed/production read-only verify, and orphan resolve flags.

### Fixed (Round 4 self blind reviews)
- **Recorded evidence:** `compare --recorded` and `resolve --recorded` share the sibling `recording_meta/1` loader with `replay`; `verification/1` is rejected unless effective rules cover every case, so it can never false-green as `observed_ok`.
- **Decision store rollback:** `confirm-fixture`/append validates the store and event before creating any lock or fixture marker, rolls back a newly created marker/lock on failure, and never poisons a production store; missing `events.json` fails closed when any history sign (previous generation, lock, or marker) exists.
- **Resolve precedence and flags:** exit precedence matches `finalize_comparison` (`inconclusive > violation > needs_decision`) in empty/list/choice modes, all incidents are reported, orphan `--proposal-id/--base-head/--out` flags are rejected outside proposal mode, and `--question` filters listings.
- **Terminal safety:** report/replay/inbox text outputs neutralize C0/DEL/C1 control characters; replay and resolve text outputs are bounded by `MAX_REPORT_TEXT_BYTES`.
- **Runner and identity:** stderr is captured live through a pipe and aborts above 64 KiB (no temp-file/stat bypass); binary identity resolves symlink targets, requires a regular file, caps artifact size, and streams the content hash via `read_at` chunks.
- **Campaign bounds:** live campaigns enforce a cumulative retained-value byte budget, skip recording/witness serialization when `--store` is absent, and report witness overflow as a diagnostic `witness_error` without aborting the campaign or losing the primary comparison.
- **Production read-only access:** added external `approval_source` signed codec and `--approval-source <file>` for `compare`/`verify`/`resolve`; the CLI still can never confirm production decisions.
- **Verify projection:** `verify` routes through the shared `evaluate_recording_with_expectations` projection so details, counts and categories match compare/replay.
- **Observation-only replay:** forced inconclusive comparison keeps JSON counts/cases/status consistent.

### Fixed (Round 3 self blind reviews)
- **Evidence/replay:** atomic evidence bundles bind payload + digest + judgment metadata + optional reduction witnesses (`evidence_id = f(payload, meta, witness)`), with sidecar rollback and fail-closed strict loading; `recording_meta/1` parser is closed; `replay` applies sibling metadata or explicitly reports `observation_only`; compare/replay/verify share one judgment projection.
- **Verify/resolve:** closed `verification/1` format (one subject, three attempts, bounded budget), round-trip validation before persistence, store pre-validation before spawning subjects, and `resolve --store` uses the real event-log head, supports both `recording/1` and `verification/1`, prioritizes violations, and requires `--question` when multiple questions exist.
- **Decision store/authority:** missing/empty/duplicated logs fail closed; `events.prev.json` must be an exact prefix of the current generation; fixture stores carry `.fixture-demo` isolation markers; production confirmation uses an external `ApprovalSource` port (`confirm_proposal_to_store`) with proofs bound to exact `event_id` and recomputed digest; CLI only exposes fixture-confirm under `--fixture-demo`.
- **Runner/limits:** content-based binary identity pins and rechecks the resolved binary before spawn; missing artifacts fail closed; stdout is streamed and capped at 1 MiB while stderr goes to a bounded workdir file; inputs over 1 MiB are rejected before creating a workdir; `max_bytes_for_spec` reserves the LF byte; diagnostics escape C1 controls and cap final output at 256 bytes.
- **Docs/security:** documented that FNV-1a 64-bit digests are non-cryptographic consistency checks (not signatures), the local threat model, and that production approval is not exposed to the CLI/agent.
- **CI/tests:** compile `subjects/noisy` and `target/axiom` before running tests; full suite now 106 tests.

### Added
- **Phase F02 Milestone (Operational Intent Memory):** Atomic persistent decision log store (`adapters/decision_store.blood`) with full event-chain revalidation on load, `confirm_proposal_to_store`, and `axiom verify` CLI (`--store`, `--scope`, `--domain`, `--subject`, `--catalog`, `--fixture-demo`, `--format text|json`).
- End-to-end restart survival (`E039`), production isolation blocking `fixture` rules without `--fixture-demo`, and empty-suite rejection after revocation (`E040`).

## [0.1.9] - 2026-12-29
### Added
- Deterministic `suite/1` regression projection and live `verify_subject_live` engine (`app/verify.blood`) with byte-identical view regeneration, empty-suite rejection (`E037`), and green/red verification against compiled subjects (`E038`).

### Fixed
- **Critical (`app/compare.blood`, `domain/shrink.blood`):** Shrinking a counterexample now updates `CaseOutcome` with the **real observed partitions** of the reduced input instead of reusing stale partitions from the original unreduced input.
- **High (`cli/args.blood`, `cli/report.blood`):** Added `--store <dir>` persistence to `axiom compare` so `evidence_id` always refers to an atomically persisted `recording/1` artifact (or `"none"` when unpersisted, never a nonexistent `ev_live`).

## [0.1.8] - 2026-12-29
### Added
- Immutable `decision/1` event log (`domain/event_log.blood`) supporting `Confirm`, `Supersede`, and `Revoke`, linear predecessor folding per `CaseIdentity`, idempotent retries (`E035`), conflict and bifurcation detection (`E036`), and `decision/1` JSON codec.

## [0.1.7] - 2026-12-29
### Added
- Approval authority port (`domain/approval.blood`) binding `ApprovalProof` to exact canonical proposal content, scope, and `base_head`, rejecting self-asserted `human_confirmed` claims (`E033`), blocking `fixture` proofs in production, and invalidating proofs on any post-review edit (`E034`).

## [0.1.6] - 2026-12-29
### Added
- Draft resolution and `proposal/1` codec (`domain/proposal.blood`) supporting observed options, custom `strict-int-v1` values (`E032`), deferral, context requests, and strict refusal on missing TTY or EOF (`E031`) without activating any rule.

## [0.1.5] - 2026-12-29
### Added
- Neutral question inbox (`domain/inbox.blood`) collapsing identical inputs into single questions with all case references (`E029`), sorting distinct outputs without subject/model names, and grouping by signature strictly for navigation without collective approval (`E030`).

## [0.1.4] - 2026-12-29
### Added
- Composite case identity (`domain/identity.blood`) over `(scope, domain, policy, canonical_json(input))` with length-delimited FNV-1a indexing and byte-for-byte collision verification, isolating rules across `inventario`, `descuentos`, and policies (`E027`, `E028`).

## [0.1.3] - 2026-12-29
### Added
- Post-partition exact expectation evaluator (`domain/expectation.blood`) with `RuleScope`, `ExpectationTable`, and per-subject verdicts (`Matched`, `Violated`, `Unstable`, `Errored`), detecting unanimous wrong agreement as `exit 2` (`E025`) while strictly isolating distinct inputs (`E026`).

## [0.1.2] - 2026-12-29
### Added
- Zero-process data replay engine (`app/replay.blood`) and `axiom replay` CLI command (`--recorded <path>` or `--store <dir> --run <id>`) statically free of `std.sys.Process`, recomputing case classification, counterexample signatures, and missing-attempt counts (`E023`, `E024`).

## [0.1.1] - 2026-12-29
### Added
- Atomic private evidence store (`adapters/evidence_store.blood`) using Blood's `std.sys.Fs.write_atomic`, strict identifier validation, byte-identical idempotency, conflict detection (`E021`), and atomic write-failure safety (`E022`).

## [0.1.0] - 2026-12-29
### Added
- **Phase F01 Milestone (First Deliverable Cut):** Full end-to-end live differential comparison engine (`app/compare.blood`) wired to `axiom compare --old <id> --new <id> --schema <path> --catalog <path> [--cases N] [--seed N] [--format text|json]`.
- Verified end-to-end from a separate clean directory without network:
  - **E020:** Stable inventory discrepancy (`old_inv` = `{"stock":4}` vs `new_inv` = `{"stock":7}`) returning `exit 1` (`needs_decision`) with `report/1` JSON validated against `contratos/report.schema.json`.
  - **Positive control:** Two equivalent subjects returning `exit 0` (`observed_ok`).
  - **E019:** Two subjects failing identically returning `exit 3` (`inconclusive`).

## [0.0.9] - 2026-12-29
### Added
- Counterexample signature (`ADR-016`) and bounded descent shrinker (`ADR-017`) in `domain/shrink.blood`.
- Preserves original counterexample untouched (I04), validates every shrunk candidate against `ax-domain-1`, removes superfluous no-op events (E017), and rejects deletions that break the discrepancy signature (E018).

## [0.0.8] - 2026-12-29
### Added
- `ax-domain-1` schema compiler and validator (`domain/spec.blood`) rejecting `$ref`, unknown keywords, and invalid ranges (`minItems > maxItems`, `minimum > maximum`, E016).
- Deterministic seeded case generator (`SplitMix64` with boundary coverage) and 3-attempt empirical stability check rejecting `7, 7, 4` as `inconclusive` (E015).

## [0.0.7] - 2026-12-29
### Added
- Supervised process runner (`adapters/runner.blood`) using Blood's linear `PipeChild` (`std.sys.spawn_stdin`), clean child environment, per-attempt timeout with process-group kill/reap, closed `TrustedCatalog` (ADR-011), and checked `Budget` (ADR-012).
- Four standalone synthetic Blood subjects (`inv_dedup`, `inv_apply_all`, `bad_trailing`, `bad_hang`) verifying live 7 vs 4 discrepancy, bounded timeout without orphans (E013), and trailing-text protocol error (E014).

## [0.0.6] - 2026-12-29
### Added
- `axiom compare --recorded <path> [--format text|json]` CLI mode with strict flag validation (rejecting generation flags in recorded mode).
- `report/1` JSON serializer (`cli/report.blood`) validated against `contratos/report.schema.json` and neutral human-readable text output (E011, E012).

## [0.0.5] - 2026-12-29
### Added
- `recording/1` strict parser, stability checker, and multi-subject canonical partitioning engine in `domain/observation.blood`.
- Verified first inventory behavior discrepancy (**7 vs 4** across 3 subjects without choosing a winner) and error non-equivalence (`inventario.json`, `errores.json`, E009, E010).

## [0.0.4] - 2026-12-29
### Added
- Canonical JSON serializer (`ax-json-1`), RFC 6901 JSON Pointer escape/unescape, and key-order-independent typed structural diff (`Presence`, `TypeMismatch`, `ValueMismatch`, `ArrayLength`) in `domain/diff.blood` (E007, E008).

## [0.0.3] - 2026-12-29
### Added
- Strict JSON value reader (`strict-int-v1`) in `domain/value.blood` with zero-loss 53-bit integer bounds, `-0` normalization, duplicate-key rejection after escape decoding, UTF-16 surrogate pair decoding, UTF-8 BOM rejection, and depth/node/size/string limits (E005, E006).

## [0.0.2] - 2026-12-29
### Added
- Blood package `axiom` (`package.blood`) with explicit host capabilities (`Stdio`, `Env`, `Fs`, `Process`, `Clock`).
- Offline CLI skeleton (`cli/args.blood`, `main.blood`) supporting `help`, `--help`, `-h`, `--version`, `-V`, and strict rejection (`exit 4`) of unknown options/commands.
- End-to-end binary verification from an empty working directory (E003, E004).
- Project documentation (`README.md`, `AGENTS.md`, `CHANGELOG.md`) and GitHub Actions CI workflow.

## [0.0.1] - 2026-12-29
### Verified
- Blood `0.0.26` toolchain installation (SHA-256 verified from `anomalyco/blood`) and machine inventory.
- Compiler absence diagnostic without language fallback (E001).
- Warm-cache red/green test verification in an external probe (E002) and Blood effect substitution (`Clock.Fixed`, `MemFs`, ADR-004).
