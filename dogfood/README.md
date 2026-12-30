# AXIOM dogfooding harness

This directory uses AXIOM's own `compare`, `inspect` and `replay` pipeline on
two self-contained surfaces, producing reproducible evidence in local stores:

1. **Golden corpus:** replays the shipped `tests/fixtures/{inventario,descuentos,errores}.json`
   recordings, verifies the stored evidence and replays it again.
2. **Differential self-audit:** compares AXIOM's production `canonical_json`
   (`dogfood/export.blood` + `dogfood/current.blood`) against an independent
   `ax-json-1` serializer (`dogfood/reference.blood`) over the bounded schema
   `tests/fixtures/dogfood_canon_schema.json`. Inputs are parsed and object keys
   reversed before serialization so key sorting is exercised; outputs are
   hex-encoded to expose byte-level drift. The campaign explores 60 cases once
   per subject (120 search attempts) and confirms the deterministic control
   sample of 6 inputs with 3 attempts per subject (36 confirmation attempts, so
   reports show `planned=6 ok=6 attempts=36` and `explored=60 search_attempts=120`)
   and must stay `observed_ok`.

`dogfood_tests.blood` runs both loops as part of `blood test`:

- `dogfood_golden_corpus_records_inspects_and_replays_fixture_evidence`
- `dogfood_canon_reference_matches_production_canonical_json`

## Build and test

```sh
export PATH="$HOME/.blood/bin:$PATH"
mkdir -p target/subjects
for s in inv_dedup inv_apply_all bad_trailing bad_hang noisy; do
  (cd "subjects/${s}" && blood build -o "../../target/subjects/${s}")
done
blood build axiom.dogfood.current.main -o target/subjects/dogfood_canon_current
blood build axiom.dogfood.reference.main -o target/subjects/dogfood_canon_reference
blood build -o target/axiom

BLOOD_NO_VERDICT_CACHE=1 blood test -k dogfood
```

## Collect persistent evidence data

The tests clean their own stores, so use a dedicated `target/dogfood_store` to
inspect or replay the generated data manually:

```sh
rm -rf target/dogfood_store target/dogfood_canon_catalog.json
for f in inventario descuentos errores; do
  ./target/axiom compare --recorded "tests/fixtures/${f}.json" \
    --store target/dogfood_store --fixture-demo --format json
done

cat > target/dogfood_canon_catalog.json <<'EOF'
{"subjects":[{"id":"canon_ref","path":"target/subjects/dogfood_canon_reference"},{"id":"canon_cur","path":"target/subjects/dogfood_canon_current"}]}
EOF

./target/axiom compare \
  --old canon_ref --new canon_cur \
  --scope dogfood --domain dogfood-domain-1 \
  --schema tests/fixtures/dogfood_canon_schema.json \
  --catalog target/dogfood_canon_catalog.json \
  --cases 60 --seed 42 \
  --store target/dogfood_store --fixture-demo --format json
```

Expected results:

| Command | Exit | Status | Notes |
|---|---:|---|---|
| `compare --recorded inventario.json` | `1` | `needs_decision` | `planned=2`, `ok=1`, `needs_decision=1`, `attempts=18` |
| `compare --recorded descuentos.json` | `1` | `needs_decision` | `planned=2`, `ok=1`, `needs_decision=1`, `attempts=12` |
| `compare --recorded errores.json` | `3` | `inconclusive` | `planned=3`, `inconclusive=2`, `needs_decision=1`, `attempts=18` |
| `compare --old canon_ref --new canon_cur ...` | `0` | `observed_ok` | `planned=6`, `ok=6`, `violation=0`, `attempts=36`; coverage `tried=6`, `explored=60`, `search_attempts=120` |

Every report carries a `run_id` and `evidence_id`; the referenced evidence can
be inspected and replayed without executing subjects:

```sh
./target/axiom inspect --store target/dogfood_store --run <run_id> --fixture-demo --format json
./target/axiom replay  --store target/dogfood_store --run <run_id> --fixture-demo --format json
```

The differential campaign runs entirely offline and only needs the built
subjects under `target/subjects/`; keep those binaries in sync with the
production `canonical_json` after changing `domain/diff.blood`.
