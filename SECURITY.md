# Security Policy

## Threat Model

AXIOM treats all external inputs — recorded JSON files, domain schemas, subject stdout/stderr, pull-request data, and agent proposals — as **untrusted data**.

### Enforced Boundaries

- **No shell execution:** Live subjects are spawned directly via Blood's `std.sys.spawn_stdin` in isolated process groups with a cleared environment (`env = []`) and strict per-attempt timeouts. stdout (1 MiB) and stderr (64 KiB) are read live through pipes and the child is aborted as soon as either bound is exceeded.
- **Closed trusted catalog:** Live comparison refuses to execute any binary not explicitly registered in the operator-provided catalog (`--catalog`).
- **Zero-execution recording mode:** `axiom compare --recorded` and `axiom replay` never invoke `std.sys.Process`.
- **Bounded parsing (`strict-int-v1`):** Hard limits on input size (1 MiB), nesting depth (32), node count (65,536), and decoded string length (65,536 bytes) are enforced before allocating large structures.
- **Path traversal prevention:** Evidence and run identifiers are strictly validated (`^[a-zA-Z0-9_-]{1,64}$`) before constructing filesystem paths.
- **Human authority separation:** Proposals, imported recordings, and agent outputs cannot grant execution, approval, or publication authority.
- **Offline by default:** AXIOM makes zero outbound network calls during normal execution.
- **Fixture/production approval isolation:** Fixture stores are physically marked (`.fixture-demo`) and cannot be loaded in production mode; failed fixture attempts validate before creating any marker/lock and roll back on failure. The CLI only provides `confirm-fixture` behind `--fixture-demo`; production confirmation requires an external approver-supplied `ApprovalSource` through `confirm_proposal_to_store` (package-internal port) with event-bound proofs. Read-only CLI commands (`compare`/`verify`/`resolve`) can load a production store only when an external `--approval-source <file>` (`approval_source/1`) with valid event-bound proofs is supplied.
- **Bounded artifacts and terminal output:** Binary identity pins resolve symlinks, require regular files, cap artifact size, and hash via streamed `read_at` chunks; public text/JSON output escapes C0/DEL/C1 control characters and caps report size.

## Cryptographic Scope (Non-Cryptographic Digests)

AXIOM uses **64-bit FNV-1a** for deterministic case identities, evidence digests, approval binding digests, and binary content pins. These values are consistency and corruption detectors, not cryptographic hash functions or digital signatures. An attacker who can write to the local store, evidence directory, catalog binaries, or config can also rewrite the corresponding digests. Operators must protect these paths with OS permissions and trusted backups.

## Local Threat Model

AXIOM is designed for a single operator on a local machine. It defends against untrusted input data, malformed JSON, stale or partial writes, inconsistent judge metadata, accidental rule overwrites, and an agent/CLI attempting to confirm business decisions on its own. It does **not** defend against a malicious local user with filesystem write access, process-memory inspection, binary replacement before pinning, or a compromised OS; those require OS-level isolation and external signing/attestation infrastructure.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities.
Use GitHub's private Security Advisories on [`synvak/axiom`](https://github.com/synvak/axiom/security/advisories/new) or contact the maintainer privately with:

1. Affected version/commit and environment.
2. Minimal reproduction input and command.
3. Observed vs. expected security boundary behavior.
