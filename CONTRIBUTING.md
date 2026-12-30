# Contributing to AXIOM

Thank you for your interest in contributing to **AXIOM**.

## Development Setup

1. Install Clang 16+ and pinned **Blood `0.0.26`** (SHA-256 verified from [`anomalyco/blood`](https://github.com/anomalyco/blood/releases/tag/v0.0.26)).
2. Build synthetic test subjects and the CLI binary (the black-box E2E test runs `target/axiom`):
   ```sh
   mkdir -p target/subjects
   for s in inv_dedup inv_apply_all bad_trailing bad_hang noisy; do
     (cd "subjects/${s}" && blood build -o "../../target/subjects/${s}")
   done
   blood build axiom.dogfood.current.main -o target/subjects/dogfood_canon_current
   blood build axiom.dogfood.reference.main -o target/subjects/dogfood_canon_reference
   blood build -o target/axiom
   ```
3. Run the full quality gate (optionally `blood test -k dogfood` for the self-audit loop; see [`dogfood/README.md`](dogfood/README.md)):
   ```sh
   blood check
   blood lint
   blood test
   blood build -o target/axiom
   ```

## Releases and Pre-releases

- CI (`.github/workflows/ci.yml`) is reusable and runs on PRs, `main` pushes and
  as the quality gate of `.github/workflows/release.yml`. It includes Blood
  check/lint/tests, CLI/dogfood smoke, a release package dry-run with an
  out-of-tree install smoke, and detector-bench self-checks when present.
- Releases are prepared but **not automatic**: only an explicitly authorized
  tag push (`vX.Y.Z` stable, `vX.Y.Z-rc.N`/`-pre.N` pre-release; all `v0.*` are
  pre-releases) triggers publishing.
- The tag core version must match `package.blood`, `AXIOM_VERSION` and the
  `CHANGELOG.md` section; the commit must be reachable from `main`; existing
  releases and drafts are never overwritten; the remote tag is re-checked at
  publish time. `validate` only sees published releases with its read token;
  `publish` runs the authoritative draft-aware preflight before installing
  Blood or building. See README "Releases & Pre-releases".
- Before authorized publication, maintainers should configure the `release`
  GitHub environment with **Required reviewers** and a tag protection ruleset
  for `v*`, so publishing has an explicit external authorization gate.

## Pull Requests, CI and Branch Protection

- `main` requires a Pull Request with both required checks green
  (`Blood Check, Lint, Test & Build` and `Detector Bench Self-Checks`),
  up-to-date with `main`, resolved review conversations, no force-push and no
  direct deletion.
- PR titles must follow **Conventional Commits** (`feat(scope): summary`,
  `fix(scope): summary`, `docs: ...`, `chore(ci): ...`) and are validated by CI.
- Releases are protected by the `release` environment with a required reviewer
  and by a `v*` tag ruleset. Release jobs do not persist checkout credentials
  (`persist-credentials: false`); their provenance checks (`git fetch` and
  `git ls-remote origin`) rely on anonymous read access to the public `origin`
  repository. A private fork would need an ephemeral read credential injected
  for those git commands.
- Never report security vulnerabilities in a public issue; follow
  [SECURITY.md](SECURITY.md) instead.
- By participating you agree to follow our
  [Code of Conduct](CODE_OF_CONDUCT.md).

## Engineering Rules

- **Blood core only:** CLI, domain, application, adapters, and tests are written in Blood. Do not introduce a second core in Rust or Python.
- **Zero-warning policy:** Every pull request must pass `blood check`, `blood lint` (0 findings), and `blood test` (0 failures, 0 skipped).
- **TDD rule (Red → Green → Refactor):** Before writing production code, write a short behavior/test list and start with a failing test that fails for the expected reason (run `blood test -k <filter>` and record the red evidence in `docs/progress/<version>.md`). Make the minimal vertical change to pass it, then refactor only while the suite is green. Every bug fix or behavior change adds a regression test; keep tests deterministic, offline, one behavior per test, with meaningful negative controls. Never weaken assertions or alter fixtures/budgets to force a green result. The full gate (`blood check`, `blood lint` 0 findings, `blood test` 0 failures/0 skipped) must pass before commit and PR.
- **Explicit effects:** Keep `domain/` pure (no `Fs`, `Process`, `Clock`, `Env`, or `Stdio`). Pass host services through explicit Blood `needs` clauses.
- **No silent catches or secret leaks:** Match expected error types explicitly and keep public outputs free of machine paths or secrets.
- **Conventional Commits:** Use `feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)` with clear scope.
