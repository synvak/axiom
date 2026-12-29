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

## Engineering Rules

- **Blood core only:** CLI, domain, application, adapters, and tests are written in Blood. Do not introduce a second core in Rust or Python.
- **Zero-warning policy:** Every pull request must pass `blood check`, `blood lint` (0 findings), and `blood test` (0 failures, 0 skipped).
- **Red → Green discipline:** Reproduce the missing behavior or bug with a failing test before implementing the minimal vertical fix.
- **Explicit effects:** Keep `domain/` pure (no `Fs`, `Process`, `Clock`, `Env`, or `Stdio`). Pass host services through explicit Blood `needs` clauses.
- **No silent catches or secret leaks:** Match expected error types explicitly and keep public outputs free of machine paths or secrets.
- **Conventional Commits:** Use `feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)` with clear scope.
