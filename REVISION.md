# REVISION.md — Correcciones de auditoría 30-12 (AXIOM)

**Fecha:** 2026-12-30
**Commit inicial de la sesión:** `20e1720` (rama `ci/release-readiness`; `git rev-parse HEAD` al empezar).
**Base de trabajo:** `origin/main` = `6144f72` (merge de PR #6).

## Ramas y commits finales

- `fix/audit-30-12-findings` (rama de trabajo actual, base `6144f72`):
  - `8e9a33b` — `fix(generator): do not announce proven exhaustion when generation is incomplete`
  - `601a15f` — `docs(progress): sync main 6144f72 and record PR #5/#6 review traceability`
  - este archivo (`REVISION.md`) en el commit siguiente.
- `feat/f03-detector-bench` (rebasada a `6144f72`, sin fusionar):
  - `3dd2098` — `feat(f03): track detector measurement bench with zombie-safe timeout self-check`

No se hizo `git push`, ni merge, ni commit en `main`; no se tocó `../` (paquete de diseño). La rama local `main` sigue en `87f207e` por la regla de trabajar siempre en rama propia.

## Qué hice (por hallazgo de la auditoría externa)

1. **Hallazgo 1 (CONFIRMADO MEDIO)** — `app/compare.blood`: `generation_exhausted` ya no se toma antes de generar; ahora es `target_info.1 && !generation_incomplete && skipped == 0`. Con esto una campaña incompleta (p. ej. 2 booleanos con `--cases 10` y semilla 42) solo emite `campaign incomplete` y nunca `proven domain exhaustion`; los agotamientos reales (Bool, Int acotado) siguen anunciándose. Tests de regresión nuevos:
   - `campaign_tests.blood` · `r25_audit_multi_bool_incomplete_is_not_reported_as_proven_exhaustion` (verifica target 4, planned 4, skipped 1, 3 entradas únicas, ausencia de `01`, y nota sin agotamiento).
   - `cli_tests.blood` · `r25_audit_cli_does_not_announce_proven_exhaustion_when_incomplete` (caja negra CLI: `--cases 10` → exit 3 inconcluso, `planned=4/skipped=1`, stderr solo con `campaign incomplete`; `--cases 3` → exit 0 sin aviso de agotamiento).
   - `ax-gen-2` y la cobertura multi-booleano completa siguen asignados a Ficha 023 (`0.2.3`, ADR-041) en la hoja de ruta `fases/F03.md`.
2. **Hallazgo 2 (CONFIRMADO BAJO)** — docs sincronizados: `docs/HANDOFF.md` (cabecera y Ronda 25), `docs/progress/current.json` (`revision` a `main (6144f72)`, entradas de ronda/gates para PR #5/#6) y filas obsoletas de `docs/progress/0.2.1.md` (omisión MCP a F04 y referencias residuales de la tabla de correspondencia).
3. **Hallazgo 3 (CONFIRMADO, B docs / M proceso PR #6)** — se documenta en `HANDOFF.md`/`current.json` el registro de revisiones externas de PR #6 (`5f28a77` 1C/3A/2M/1B → `dae2ca6` 0C/1A/3M/2B → `9f35052` APTO 0C/0A/0M/2B → `20e1720` APTO 0C/0A/0M/0B, todas con Gemini Neon Medium vía `agy`) y la ausencia de constancia externa de PR #5 (docs-only).
4. **Hallazgo 4 (PARCIAL BAJO)** — `bench/detector/` guardado en `feat/f03-detector-bench` rebasada a `6144f72`. En `bench/detector/tests/test_selfcheck.py` se añadió `process_is_alive()` que parsea `/proc/<pid>/stat` con `rfind(")")` y trata `Z`/`X`/`x` como terminado (más test `test_process_is_alive_treats_zombie_as_dead`); el test de timeout usa ese helper.

## Órdenes ejecutadas y resultados

- `blood test -k r25_audit` **antes** del arreglo → `picked=2 executed=2 passed=0 failed=2` (rojo esperado: fallaban las aserciones de ausencia de agotamiento).
- `blood test -k r25_audit` **después** → `passed=2 failed=0`.
- `blood check` → `ok: check`.
- `blood lint` → `ok: 0 lint findings`.
- `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`.
- `BLOOD_NO_VERDICT_CACHE=1 blood test` → `listed=0 picked=172 executed=172 passed=172 failed=0 skipped=0 refused=0`.
- `python3 -m json.tool docs/progress/current.json` → OK.
- `.github/scripts/check-version-metadata.sh` → `0.2.1`.
- `.github/scripts/test-release-scripts.sh` → `all CI/release script regression tests passed`.
- `PYTHONPATH=bench/detector python3 -m unittest discover -s bench/detector/tests -v` → `Ran 12 tests ... OK` (en `feat/f03-detector-bench`).
- Revisión externa ciega (Gemini 4 Neon Medium vía `agy --model gemini-4-neon-medium --mode plan --sandbox`, solo lectura):
  - auditoría inicial sobre `20e1720`/`6144f72` → hallazgos 1 MEDIO, 2 BAJO, 3 CONFIRMADO, 4 PARCIAL BAJO (salida scratch `/tmp/opencode/review-audit-30-12.md`).
  - revisión de las correcciones → **APTO 0C/0A/0M/1B**; el Bajo residual (filas de la tabla de `0.2.1.md`) se corrigió y se añadió de nuevo al commit de docs.

## Qué no probé

- El banco de medida completo (clones/red de `gron` y `minify`, generación/evaluación/unjoin) no se ejecutó: requiere red y la regla del proyecto es offline; solo se ejecutó su self-check offline.
- El self-check del bench no se re-ejecutó dentro de un PID namespace sin reaper (entorno que motivó el falso rojo por zombie); se cubrió con el test unitario del parser de estado `/proc`.
- `ax-gen-2`, E045/E046 y el informe de combinaciones probadas no se implementaron: corresponden a Ficha 023 (`0.2.3`, ADR-041).
- No se probó CI remoto, publicación ni flujo real de release (sin push ni merge por regla).

## Dudas / notas

- **DUDA (alcance Hallazgo 1):** la corrección elimina la contradicción y el anuncio falso, pero `ax-gen-1` sigue sin alcanzar las 4 combinaciones de 2 booleanos (limitación conocida y planificada para `ax-gen-2` en Ficha 023). La revisión externa consideró suficiente este alcance para la corrección inmediata y APTO el conjunto.
- **DUDA (proceso PR #5):** se documenta que PR #5 (docs-only) no tiene constancia de revisión externa; no se inventó una dispensa formal.
- `main` local no se fast-forwardeó a `6144f72` para respetar la regla de trabajar siempre en rama propia; se indicó explícitamente en `HANDOFF.md`.
