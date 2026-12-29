# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-29  
**Rama activa (PR en curso):** `feat/f02-intent-memory`  
**Base limpia (`main` / `origin/main`):** `b526386` (NO tocar ni fusionar a `main` hasta cerrar la puerta de calidad)  
**Último commit de código en la rama:** `6d9b2d5` (Ronda 5) + correcciones de Ronda 6 en el árbol de trabajo (pendientes de commit)  
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Implementada en la rama `feat/f02-intent-memory`.
- **Ronda 1** (`gpt-6.3-astra`, `medium`, sobre `6eca1e5`): 5C / 14A / 14M / 5B → 5C + P0/P1/P2 corregidos en `60a68e8`.
- **Ronda 2** (`gpt-6.3-astra`, `medium`, sobre `60a68e8`): 0C / 8A / 10M / 3B → corregidos en `667b292`.
- **Ronda 3 (auto-revisión ciega propia):** corregida y commiteada en `eec595d`.
- **Ronda 4 (auto-revisión ciega propia sobre `eec595d`):** 14 hallazgos → corregidos y commiteados en `784f545` (106/106 tests).
- **Ronda 5 (auto-revisión ciega propia sobre `784f545`):** 0C / 4 altos únicos / ~9 medios únicos / ~8 bajos (contrato `ax-json-1`, `write_some` con topes vivos, lock del almacén nunca desenlazado + recarga dentro del lock, escritura de evidencia en store producción, `approval_source/2` firmada Ed25519 con clave pública out-of-band, `events.prev.json` ausente/vacío, escrituras durables, deadline 120 s, presupuesto de verify, flags huérfanos de resolve) → **corregidos y commiteados en `6d9b2d5`**.
- **Ronda 6 (auto-revisión ciega propia sobre `6d9b2d5`):** presupuestos guía 05 (10 000 invocaciones por defecto hasta 3 000 000 con `--max-invocations`, `--deadline-ms`, 256 candidatos de reducción, 3 000 invocaciones secundarias, 256 MiB retenidos), referencia `run_id` del informe resoluble por `replay/resolve --run`, marcador físico de store solo-evidencia fixture, orden de publicación log→marcadores y registro durable 0600, backfill legacy, `prev == current`, terminación del grupo de procesos en éxito normal, workdir privado único, preflight de deadline y verify parcial con `skipped` → **corregidos en el árbol de trabajo con tests de regresión**, pendientes de commit.
- **Estado local (verificado tras los últimos tests):**
  - `blood check` → `ok: check`
  - `blood lint` → `ok: 0 lint findings`
  - `BLOOD_NO_VERDICT_CACHE=1 blood test` → `ok listed=0 picked=127 executed=127 passed=127 failed=0 skipped=0 refused=0`
  - `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`
- **Pendiente antes de fusionar a `main`:**
  1. Commitear las correcciones de Ronda 6 en `feat/f02-intent-memory`.
  2. Relanzar auto-revisión adversarial ciega sobre el HEAD resultante y repetir hasta 0C/0A/0M.
  3. Revisión adversarial ciega externa (modelo indicado por el usuario).
  4. Actualizar PR hacia `main` y fusionar solo con CI verde.

---

## 2. Normas obligatorias de trabajo (permanentes, ver `AGENTS.md`)

1. **Equipo real con Pull Requests:** todo se hace en rama dedicada (`feat/f02-intent-memory`; nunca commit directo en `main`). PR hacia `main` con descripción técnica completa, pruebas, rondas adversariales y CI verde.
2. **Puerta de calidad estricta:** prohibido cerrar `0.2.0` o avanzar a `0.2.1` (y en todas las versiones futuras) mientras queden hallazgos **CRÍTICOS, ALTOS o MEDIOS** sin corregir y sin test de regresión.
3. **Bucle continuo de auto-revisión adversarial ciega:** corregir → tests de regresión → `blood check && blood lint && blood test && blood build -o target/axiom` (0 lint findings, failed=0) → revisión adversarial ciega → repetir hasta 0C/0A/0M.
4. **Revisión externa tras tus iteraciones:** tras salir limpio en tu propia revisión, esperar/ejecutar la revisión del modelo externo indicado por el usuario antes de fusionar el PR.
5. **Reglas innegociables de AXIOM:** nunca modificar la carpeta padre `../` (diseño de solo lectura); núcleo 100 % Blood `0.0.26`, 100 % offline, nunca auto-aprobar decisiones de negocio.

---

## 3. Resumen de correcciones de Ronda 5 (commit `6d9b2d5`)

- **Canonización/terminal:** `canonical_json` respeta `ax-json-1`; escape terminal solo en renderizadores humanos.
- **Runner:** `write_some` no bloqueante con topes vivos; backoff con `Clock.sleep`; deadline global 120 s.
- **Almacén de decisiones:** lock nunca desenlazado; recarga dentro del lock; `.initialized` + `events.prev.json` estricto; escrituras durables; rollback solo de marcadores propios.
- **Approval source:** `approval_source/2` Ed25519 + `--approval-public-key`; valores JSON crudos >64 KiB; acceso producción read-only.
- **Resolve:** flags de propuesta rechazados salvo con `--option`/`--custom`.
- **Verify/campaña:** presupuesto retenido y deadline en verify/compare.
- **Otros:** veredicto Unstable único, `confirm-fixture` sin ruta de máquina, ayuda coherente, tests de identidad >64 KiB.

## 3b. Resumen de correcciones de Ronda 6 (en árbol antes de commit)

- **Canonización/terminal:** `canonical_json` respeta `ax-json-1` (solo U+0000–U+001F escapados; DEL/C1 UTF-8 directo); el escape C0/DEL/C1 queda en renderizadores de texto humano.
- **Runner:** stdin en streaming con `write_some` no bloqueante en el mismo bucle que drena stdout/stderr con topes vivos; backoff con `Clock.sleep`; deadline global de campaña 120 s.
- **Almacén de decisiones:** lock nunca se desenlaza; estado recargado dentro del lock (sin snapshot obsoleto); lock huérfano solo no envenena; `.initialized` + `events.prev.json` obligatorio y estricto; escrituras `write_durable(..., .Stable)`; rollback solo de marcadores propios.
- **Approval source:** `approval_source/2` firmado con Ed25519 + `--approval-public-key` out-of-band; valores JSON crudos permiten >64 KiB; acceso producción con `--approval-source` es estrictamente read-only (`evidence_id=none`, sin evidence/locks).
- **Resolve:** flags de propuesta rechazados salvo con `--option`/`--custom` (también con `--defer`/`--needs-context`).
- **Verify/campaña:** presupuesto retenido y deadline en verify; sin clonar el recording completo; deadline en compare.
- **Otros:** veredicto Unstable único por sujeto; `confirm-fixture` no imprime ruta de máquina; ayuda coherente con dos sujetos; tests de identidad más allá de 64 KiB, stderr con input grande, cola de fallo post-lock y verify de producción read-only.

Detalle completo en `docs/progress/0.2.0.md` (secciones Ronda 5 y Ronda 6) y `CHANGELOG.md`.

---

## 4. Comandos rápidos de arranque

```bash
cd /home/mrrobot/Documentos/Programacion/MisProyectos/AXIOM/producto
export PATH="$HOME/.blood/bin:$PATH"
git status -sb
git diff --stat
mkdir -p target/subjects
for s in inv_dedup inv_apply_all bad_trailing bad_hang noisy; do
  (cd "subjects/${s}" && blood build -o "../../target/subjects/${s}")
done
blood build -o target/axiom
blood check && blood lint && BLOOD_NO_VERDICT_CACHE=1 blood test && blood build -o target/axiom
```

Informes completos de rondas anteriores (scratch de sesiones previas):
- Ronda 1: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review.md`
- Ronda 2: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review_round2.md`
