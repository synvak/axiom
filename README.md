# AXIOM

[![CI](https://github.com/synvak/axiom/actions/workflows/ci.yml/badge.svg)](https://github.com/synvak/axiom/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-0.1.0-blue)
![Language](https://img.shields.io/badge/language-Blood%200.0.26-crimson)
![Offline](https://img.shields.io/badge/mode-100%25%20offline-brightgreen)

> Local, deterministic differential behavior & intent verification engine written in **Blood**.

AXIOM compares observable behavior across two or more implementations (or recorded observations) over a bounded JSON domain, shrinks discrepancies into minimal reproducible counterexamples, surfaces neutral business questions when intent is missing, and persists confirmed human decisions as executable regression tests.

## Key Properties

- **100 % Offline & Local:** Zero LLM calls, cloud dependencies, remote databases, or telemetry in normal operation.
- **Strict Value Profile (`strict-int-v1`):** Strict UTF-8 without BOM, exact 53-bit signed integers (`-9007199254740991..=9007199254740991`), no duplicate object keys (even via Unicode escapes), bounded depth (32), size (1 MiB), and node count (65,536).
- **Canonical Identity (`ax-json-1`):** Key-order-independent comparison with RFC 6901 JSON Pointer diff localization.
- **Human Authority:** Discrepancies never pick a winner automatically; confirmed human decisions are stored separately from agent proposals.

## Requirements

- Linux x86-64
- [Blood](https://blood-lang.org) `0.0.26`
- Clang 16+

## Quick Start

```bash
blood check
blood lint
blood test
blood build -o target/axiom
./target/axiom --help
./target/axiom --version

# Recorded comparison (zero process execution)
./target/axiom compare --recorded tests/fixtures/inventario.json --format json

# Live supervised comparison against trusted catalog
./target/axiom compare \
  --old old_inv --new new_inv \
  --schema tests/fixtures/input.json \
  --catalog catalog.json \
  --cases 2 --seed 42 --format json
```

## Architecture

```text
producto/
├── package.blood          # Blood package manifest & capabilities
├── main.blood             # Composition root & stdio/env boundary
├── cli/                   # CLI argument parsing, exit codes & formatters
├── domain/                # Pure core: values, diff, spec, shrink, intent
├── app/                   # Use-case orchestration & budgets
├── adapters/              # Process runner, recordings, stores, MCP
├── docs/progress/         # Persistent state (current.json) & per-version evidence
└── .github/workflows/     # Continuous integration (check, lint, test, build)
```

## Status

See [CHANGELOG.md](CHANGELOG.md) and [docs/progress/current.json](docs/progress/current.json) for current verified milestones.
