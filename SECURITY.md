# Security Policy

## Threat Model

AXIOM treats all external inputs — recorded JSON files, domain schemas, subject stdout/stderr, pull-request data, and agent proposals — as **untrusted data**.

### Enforced Boundaries

- **No shell execution:** Live subjects are spawned directly via Blood's `std.sys.spawn_stdin` in isolated process groups with a cleared environment (`env = []`) and strict per-attempt timeouts.
- **Closed trusted catalog:** Live comparison refuses to execute any binary not explicitly registered in the operator-provided catalog (`--catalog`).
- **Zero-execution recording mode:** `axiom compare --recorded` and `axiom replay` never invoke `std.sys.Process`.
- **Bounded parsing (`strict-int-v1`):** Hard limits on input size (1 MiB), nesting depth (32), node count (65,536), and decoded string length (65,536 bytes) are enforced before allocating large structures.
- **Path traversal prevention:** Evidence and run identifiers are strictly validated (`^[a-zA-Z0-9_-]{1,64}$`) before constructing filesystem paths.
- **Human authority separation:** Proposals, imported recordings, and agent outputs cannot grant execution, approval, or publication authority.
- **Offline by default:** AXIOM makes zero outbound network calls during normal execution.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities.
Use GitHub's private Security Advisories on [`synvak/axiom`](https://github.com/synvak/axiom/security/advisories/new) or contact the maintainer privately with:

1. Affected version/commit and environment.
2. Minimal reproduction input and command.
3. Observed vs. expected security boundary behavior.
