# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-29  
**Rama activa (PR en curso):** `feat/f02-intent-memory`  
**Base limpia (`main` / `origin/main`):** `b526386` (NO tocar ni fusionar a `main` hasta cerrar la puerta de calidad)  
**Último commit de código verificado en la rama:** `667b292` (Ronda 2) + correcciones de Ronda 3 en el árbol de trabajo (se commitean junto con esta documentación)  
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Implementada en la rama `feat/f02-intent-memory`.
- **Ronda 1** (`gpt-6.3-astra`, `medium`, sobre `6eca1e5`): 5C / 14A / 14M / 5B → 5C + P0/P1/P2 corregidos en `60a68e8`.
- **Ronda 2** (`gpt-6.3-astra`, `medium`, sobre `60a68e8`): 0C / 8A / 10M / 3B → corregidos en `667b292`.
- **Ronda 3 (auto-revisión ciega propia):** dos revisiones ciegas (auditoría completa del producto + revisión del diff de Ronda 2) con hallazgos C/A/M/B → **todos corregidos** en el árbol de trabajo con tests de regresión, pendientes de commit y de nueva pasada ciega.
- **Estado local verificado:**
  - `blood check` → `ok: check`
  - `blood lint` → `ok: 0 lint findings`
  - `BLOOD_NO_VERDICT_CACHE=1 blood test` → `ok listed=0 picked=95 executed=95 passed=95 failed=0 skipped=0 refused=0`
  - `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`
- **Pendiente antes de fusionar a `main`:**
  1. Commitear las correcciones de Ronda 3.
  2. Relanzar auto-revisión adversarial ciega sobre el HEAD resultante y repetir hasta 0C/0A/0M.
  3. Revisión adversarial ciega externa (Ronda 3, modelo indicado por el usuario).
  4. Actualizar PR hacia `main` y fusionar solo con CI verde.

---

## 2. Normas obligatorias de trabajo (permanentes, ver `AGENTS.md`)

1. **Equipo real con Pull Requests:** todo se hace en rama dedicada (`feat/f02-intent-memory`; nunca commit directo en `main`). PR hacia `main` con descripción técnica completa, pruebas, rondas adversariales y CI verde.
2. **Puerta de calidad estricta:** prohibido cerrar `0.2.0` o avanzar a `0.2.1` (y en todas las versiones futuras) mientras queden hallazgos **CRÍTICOS, ALTOS o MEDIOS** sin corregir y sin test de regresión.
3. **Bucle continuo de auto-revisión adversarial ciega:** corregir → tests de regresión → `blood check && blood lint && blood test && blood build -o target/axiom` (0 lint findings, failed=0) → revisión adversarial ciega → repetir hasta 0C/0A/0M.
4. **Revisión externa tras tus iteraciones:** tras salir limpio en tu propia revisión, esperar/ejecutar la revisión del modelo externo indicado por el usuario antes de fusionar el PR.
5. **Reglas innegociables de AXIOM:** nunca modificar la carpeta padre `../` (diseño de solo lectura); núcleo 100 % Blood `0.0.26`, 100 % offline, nunca auto-aprobar decisiones de negocio.

---

## 3. Correcciones de Ronda 3 (auto-revisión ciega propia, en árbol antes de commit)

### Evidencia, replay y verificación (C/A/M)
- **Bundle atómico de evidencia (`adapters/evidence_store.blood`):** `store_put_evidence_bundle` publica payload primario + `.digest` + `.meta.json` + witness opcional bajo lock exclusivo, con rollback de sidecars si falla una escritura y verificación byte a byte en reintentos idempotentes. `evidence_id` liga `payload|meta_json|witness`; el load valida esa unión y falla cerrado si falta/corrompe cualquier pieza.
- **Metadato `recording_meta/1` estricto (`domain/expectation.blood`):** parser cerrado que rechaza claves desconocidas, IDs inválidos, políticas inválidas y duplicados; metadatos corruptos fallan cerrado. `replay --recorded` usa el metadato hermano si existe o marca `observation_only` (exit 3) si no; nunca produce falso verde.
- **Motor único de proyección de juicios:** compare/replay/verify comparten la misma proyección (`judge_evaluated_comparison`/detalle) y `details`/`verdicts` quedan alineados también con contradicciones entre casos.
- **`verification/1` cerrado (`app/verify.blood`):** serializer/parser validan 1 serie por caso, exactamente 3 intentos, presupuesto acotado; el CLI hace round-trip antes de persistir/anunciar y guarda bundle con metadata de la suite; `resolve` acepta `recording/1` y `verification/1`.
- **`compare`/`verify`/`resolve --store`:** validan el store antes de lanzar sujetos (no gastan procesos si el store es inválido), `resolve` usa `event_log_head`, soporta `verification/1`, prioriza violaciones, exige `--question` con varias preguntas y rechaza flags huérfanos; `confirm-fixture` sanea `--store`.
- **Testigos de reducción:** `steps_tried`, `accepted_steps`, `rejected_steps`, `degree`, `outcome_category`, `secondary_attempts`; overflow falla la evidencia en vez de descartar; generación `.None` falla la campaña; presupuesto máximo comprobado; `shrink` distingue error real del sujeto de agotamiento de presupuesto.

### Almacén de decisiones y autoridad (C/A/M)
- **Integridad del log (`adapters/decision_store.blood`, `domain/event_log.blood`):** detección de log ausente/vacío/duplicado, validación de que `events.prev.json` es prefijo exacto de la generación actual, creación atómica con marker `.fixture-demo`; un store fixture no puede cargarse en producción. `genesis` rechazado como `event_id`.
- **Aprobación en producción:** `confirm_proposal_to_store` (puerto interno) exige `ApprovalSource` externo y liga cada `ApprovalProof` a `event_id` + digest recalculado; campos de proof privados. El CLI solo expone `confirm-fixture` y exige `--fixture-demo`; ningún agente/CLI puede confirmar en producción.

### Runner y límites (A/M)
- **Identidad por contenido (`adapters/runner.blood`):** pin de digest del binario (`content:<len>:<fnv64>`) y recheck del binario resuelto antes de spawn; artefacto ausente falla cerrado.
- **Captura acotada:** stdout en streaming con corte a 1 MiB (`OutputLimit`), stderr a fichero en workdir temporal con límite 64 KiB, workdir obligatorio por intento y limpieza; inputs > 1 MiB rechazados antes de crear workdir.
- **Límites de dominio:** `max_bytes_for_spec` reserva 1 byte para el LF del stdin; fallback de generación acotado; `sanitize_diagnostic` escapa controles C1 y acota el resultado final a 256 bytes sin cortar UTF-8.

### Documentación y notas de seguridad
- `SECURITY.md` y `README.md` documentan que los digests FNV-1a 64-bit **no son criptográficos** (son consistencia/collision-check, no firmas), el modelo de amenaza local y que el flujo de aprobación de producción no está expuesto por CLI/agente.

### Tests de regresión nuevos (R3)
`r3_evidence_bundle_binds_metadata_and_fails_closed`, `r3_evidence_bundle_rolls_back_partial_writes_and_binds_witnesses`, `r3_recording_meta_parser_is_closed_and_rejects_invalid_ids`, `r3_replay_recorded_applies_sibling_meta_and_never_false_greens`, `r3_compare_and_replay_details_agree_on_contradiction_with_rule`, `r3_decision_log_missing_empty_or_duplicated_fails_closed`, `r3_decision_previous_generation_must_be_prefix_of_current`, `r3_production_approval_flow_and_fixture_store_isolation`, `r3_resolve_uses_store_head_for_next_decision_and_reports_mixed_incidents`, `r3_event_approval_proof_is_bound_to_exact_event_id`, `r3_compare_live_validates_store_before_spawning_subjects`, `r3_witness_overflow_fails_evidence_step_instead_of_silent_drop`, `r3_runner_fails_closed_on_missing_artifact_and_bounds_noisy_stdout`, `r3_content_digest_pin_detects_binary_bytes_changed_after_pin`, `r3_shrink_real_subject_error_is_rejected_candidate_not_budget_exhaustion`, `r3_verification_format_is_closed_and_serializer_rejects_invalid_cases`, `r3_sanitize_caps_final_bytes_and_escapes_c1_controls`, `r3_resolve_multiple_questions_requires_explicit_question_and_rejects_orphan_flags`.

### Notas operativas / contratos
- `compare` en vivo usa scope `live` y domain `ax-domain-1` (constantes `LIVE_CAMPAIGN_SCOPE`/`LIVE_CAMPAIGN_DOMAIN`).
- `verify` exige `--store` y persiste siempre `ev_*.json` (`verification/1`) + `ev_*.meta.json` con las reglas activas, devolviendo `evidence_id` real.
- `report/1`, `recording/1`, `proposal/1`, `decision/1` no cambiaron su forma pública. `recording_meta/1`, `reduction_witnesses/1` y `verification/1` son registros privados nuevos en el mismo directorio `evidence/`.
- `subjects/noisy` es un sujeto sintético nuevo para probar el límite de stdout; CI/release lo compilan junto a los demás y construyen `target/axiom` antes de `blood test`.
- `FnV-1a 64-bit` se usa para identidad/digests de consistencia; no es criptográfico y no debe presentarse como firma de seguridad.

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

Informes completos de rondas anteriores (scratch de la sesión previa):
- Ronda 1: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review.md`
- Ronda 2: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review_round2.md`
