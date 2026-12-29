# Security Policy

## Threat Model

AXIOM treats all external inputs — recorded JSON files, domain schemas, subject stdout/stderr, pull-request data, and agent proposals — as **untrusted data**.

### Enforced Boundaries

- **No shell execution:** Live subjects are spawned directly via Blood's `std.sys.spawn_stdin` in isolated process groups with a cleared environment (`env = []`) and strict per-attempt timeouts. stdin is streamed with non-blocking `write_some` while stdout (1 MiB) and stderr (64 KiB) are read live through pipes; the child is aborted as soon as either bound is exceeded. Normal completion also terminates remaining process-group descendants; each attempt runs in a fresh private 0700 workdir. Campaigns enforce a 120 s monotonic wall-clock deadline (configurable down via `--deadline-ms`, max 120000), a default 10,000 essential invocations (configurable up to 3,000,000), and cumulative retained-value budgets. **Degraded supervision profile:** the runner does not impose a cgroup/rlimit 256 MiB memory cap and cannot kill descendants that escape the process group via `setsid`; operators must restrict execution to trusted registered binaries and provide OS-level isolation where those guarantees are required.
- **Closed trusted catalog:** Live comparison refuses to execute any binary not explicitly registered in the operator-provided catalog (`--catalog`); catalogs are capped at 256 subjects and only the subjects selected for the campaign are pinned (with deadline checks and one content hash per attempt).
- **Zero-execution recording mode:** `axiom compare --recorded` and `axiom replay` never invoke `std.sys.Process`.
- **Bounded parsing (`strict-int-v1`):** Hard limits on input size (1 MiB), nesting depth (32), node count (65,536), and decoded string length (65,536 bytes) are enforced before allocating large structures.
- **Path traversal prevention:** Evidence and run identifiers are strictly validated (`^[a-zA-Z0-9_-]{1,64}$`) before constructing filesystem paths.
- **Human authority separation:** Proposals, imported recordings, and agent outputs cannot grant execution, approval, or publication authority.
- **Offline by default:** AXIOM makes zero outbound network calls during normal execution.
- **Fixture/production approval isolation:** Fixture stores are physically marked (`.fixture-demo`, with a distinct evidence-only content marker) and cannot be loaded in production mode; failed fixture attempts validate before creating any marker/lock and roll back any marker created by the failed attempt. The lock file is never unlinked; an orphan lock alone cannot poison a fresh store. The CLI only provides `confirm-fixture` behind `--fixture-demo`; production confirmation requires an external approver-supplied `ApprovalSource` through `confirm_proposal_to_store` (package-internal port) with event-bound proofs. Read-only CLI commands (`compare`/`verify`/`resolve`) can load a production store only when an external `--approval-source <file>` (`approval_source/2`, Ed25519-signed) is supplied together with the out-of-band trusted `--approval-public-key <file>`. Those invocations are strictly read-only: they never persist evidence or create lock files in the production store (`evidence_id` is `"none"`).
- **Evidence/document bounds:** individual recordings/evidence/decision logs are capped at 16 MiB; each embedded strict-int-v1 value remains capped at 1 MiB and depth 32, while envelope framing depth is accounted separately so valid deep values round-trip. `recording/1` stays the closed contract (no `skipped` field); partial coverage lives in companion `recording_meta/1` and `verification/1`. Sibling metadata is untrusted: `active_rules` never grant expectation authority outside a trusted decision store. Fixture-origin metadata requires explicit fixture mode in compare/replay/resolve, and `replay --store` rejects fixture evidence in production and production evidence in a fixture-marked store.
- **Durable state and recovery:** Confirmed decision-log updates, fixture/initialization markers, previous generations, run references, and evidence bundle files are written with a private atomic writer (mode 0600, fsync + atomic rename + best-effort directory sync). The decision log is published before markers, and an interrupted backup (`prev == current`) remains readable. Existing managed store directories must be real 0700 directories (symlinks rejected) and existing locks must be private 0600 regular files. Missing or empty `events.prev.json` after a multi-event log, a missing `events.json` while `.initialized`/previous/fixture markers exist, a `prev` generation longer than or not a prefix of the current log, and corrupted run references all fail closed.
- **Bounded artifacts and terminal output:** Binary identity pins resolve symlinks, require regular files, cap artifact size, and hash via streamed `read_at` chunks. The runner opens the resolved artifact once, stat/hashes that same fd, and executes FD-bound (ELF via `/proc/self/fd/<raw>`, scripts via a verified private copy) with a post-spawn `stat_fd` recheck, so swapping the path after the identity check cannot swap the executed program. Human text outputs escape C0/DEL/C1 control characters and cap report size; canonical JSON (`ax-json-1`) escapes only U+0000–U+001F and emits DEL/C1 as direct UTF-8 bytes per the contract, so machine JSON consumers must not print untrusted strings directly to a terminal.

## Cryptographic Scope (Non-Cryptographic Digests and External Signatures)

AXIOM uses **64-bit FNV-1a** for deterministic case identities, evidence digests, approval binding digests, and binary content pins. These values are consistency and corruption detectors, not cryptographic hash functions or digital signatures. An attacker who can write to the local store, evidence directory, catalog binaries, or config can also rewrite the corresponding digests. Operators must protect these paths with OS permissions and trusted backups.

External `approval_source/2` proof files are authenticated with **Ed25519** (`std.crypto.ed25519_verify_bytes`) over the canonical unsigned proof document. The CLI requires the trusted public key out-of-band (`--approval-public-key`); the secret seed must stay with the external approver and must never be placed in the store, the repository, or the CLI environment. An operator/agent running as the same OS identity can still supply a different key or read files that identity can read; strong separation requires a different OS identity or protected key custody, consistent with the local threat model below.

## Local Threat Model

AXIOM is designed for a single operator on a local machine. It defends against untrusted input data, malformed JSON, stale or partial writes, inconsistent judge metadata, accidental rule overwrites, and an agent/CLI attempting to confirm business decisions on its own. It does **not** defend against a malicious local user with filesystem write access, process-memory inspection, binary replacement before pinning, or a compromised OS; those require OS-level isolation and external signing/attestation infrastructure.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities.
Use GitHub's private Security Advisories on [`synvak/axiom`](https://github.com/synvak/axiom/security/advisories/new) or contact the maintainer privately with:

1. Affected version/commit and environment.
2. Minimal reproduction input and command.
3. Observed vs. expected security boundary behavior.
