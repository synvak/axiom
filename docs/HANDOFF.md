# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-29  
**Rama activa (PR en curso):** `feat/f02-intent-memory`  
**Base limpia (`main` / `origin/main`):** `b526386` (NO tocar ni fusionar a `main` hasta cerrar la puerta de calidad)  
**Último commit de código en la rama:** `eec595d` (Ronda 3) + correcciones de Ronda 4 en el árbol de trabajo (pendientes de commit)  
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Implementada en la rama `feat/f02-intent-memory`.
- **Ronda 1** (`gpt-6.3-astra`, `medium`, sobre `6eca1e5`): 5C / 14A / 14M / 5B → 5C + P0/P1/P2 corregidos en `60a68e8`.
- **Ronda 2** (`gpt-6.3-astra`, `medium`, sobre `60a68e8`): 0C / 8A / 10M / 3B → corregidos en `667b292`.
- **Ronda 3 (auto-revisión ciega propia):** corregida y commiteada en `eec595d`.
- **Ronda 4 (auto-revisión ciega propia sobre `eec595d`):** 14 hallazgos (evidencia grabada, rollback del almacén, precedencia/flags de resolve, controles terminales, stderr en vivo, identidad de binario, presupuesto de campaña, acceso producción con `approval_source/1`, proyección de verify, replay observation-only) → **todos corregidos en el árbol de trabajo con tests de regresión**, pendientes de commit.
- **Estado local verificado:**
  - `blood check` → `ok: check`
  - `blood lint` → `ok: 0 lint findings`
  - `BLOOD_NO_VERDICT_CACHE=1 blood test` → `ok listed=0 picked=106 executed=106 passed=106 failed=0 skipped=0 refused=0`
  - `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`
- **Pendiente antes de fusionar a `main`:**
  1. Commitear las correcciones de Ronda 4.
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

## 3. Resumen de correcciones de Ronda 4 (en árbol antes de commit)

- **Evidencia grabada:** `compare --recorded` y `resolve --recorded` usan el cargador compartido con `recording_meta/1` hermano; `verification/1` exige reglas que cubran todos los casos.
- **Almacén de decisiones:** pre-flight sin mutar el almacén; validación de evento antes de lock/marker; rollback de marker/lock en fallo; `events.json` ausente con cualquier signo de historial falla cerrado.
- **Resolve:** precedencia `inconclusive > violation > needs_decision` reportando todos los incidentes en modos vacío/lista/elección; rechazo de flags huérfanos; `--question` filtra listados; salidas de texto acotadas.
- **Terminal:** `canonical_json` escapa DEL/C1; salidas de texto de report/replay/inbox escapan C0/DEL/C1.
- **Runner / identidad:** stderr capturado en vivo por pipe con aborto >64 KiB; identidad de binario resuelve symlink, exige fichero regular, limita tamaño y hashea por chunks `read_at`.
- **Campaña:** presupuesto acumulado de bytes retenidos; sin serializar recording/witness si no hay `--store`; overflow de witness devuelve `witness_error` sin abortar la comparación primaria.
- **Producción:** codec `approval_source/1` y `--approval-source <file>` para lectura en `compare`/`verify`/`resolve`; CLI nunca confirma producción.
- **Verify / replay:** `verify` comparte `evaluate_recording_with_expectations`; replay observation-only fuerza recuentos/estado coherentes.

Detalle completo en `docs/progress/0.2.0.md` (sección Ronda 4) y `CHANGELOG.md`.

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
