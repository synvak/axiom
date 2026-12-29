# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-29  
**Rama activa (PR en curso):** `feat/f02-intent-memory`  
**Base limpia (`main` / `origin/main`):** `b526386` (NO tocar ni fusionar a `main` hasta cerrar la puerta de calidad)  
**Último commit de código verificado:** `60a68e8` + cambios **sin commitear** en el árbol de trabajo (correcciones de Ronda 2)  
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Implementada en la rama `feat/f02-intent-memory`.
- **Ronda 1** (`gpt-6.3-astra`, `medium`, sobre `6eca1e5`): 5C / 14A / 14M / 5B → 5C + P0/P1/P2 corregidos en `60a68e8`.
- **Ronda 2** (`gpt-6.3-astra`, `medium`, sobre `60a68e8`): **0C / 8A / 10M / 3B** → REQUEST CHANGES.
- **Estado (esta pasada):** TODOS los hallazgos de Ronda 2 (A01–A08, M01–M10, B01–B03) corregidos en el árbol de trabajo **sin commitear** con tests de regresión. Verificación local:
  - `blood check` → `ok: check`
  - `blood lint` → `ok: 0 lint findings`
  - `blood test` → `ok listed=0 picked=77 executed=44 passed=77 failed=0 skipped=0 refused=0 cached=33`
  - `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`
- **Pendiente antes de fusionar a `main`:**
  1. Revisión adversarial ciega propia del diff actual (se lanzó un subagente y se detuvo antes de terminar).
  2. Revisión adversarial ciega externa (Ronda 3, modelo indicado por el usuario).
  3. Commit de los cambios y actualización del PR a `main`.

---

## 2. Normas obligatorias de trabajo (permanentes, ver `AGENTS.md`)

1. **Equipo real con Pull Requests:** todo se hace en rama dedicada (`feat/f02-intent-memory`; nunca commit directo en `main`). PR hacia `main` con descripción técnica completa, pruebas, rondas adversariales y CI verde.
2. **Puerta de calidad estricta:** prohibido cerrar `0.2.0` o avanzar a `0.2.1` (y en todas las versiones futuras) mientras queden hallazgos **CRÍTICOS, ALTOS o MEDIOS** sin corregir y sin test de regresión.
3. **Bucle continuo de auto-revisión adversarial ciega:** corregir → tests de regresión → `blood check && blood lint && blood test && blood build -o target/axiom` (0 lint findings, failed=0) → revisión adversarial ciega → repetir hasta 0C/0A/0M.
4. **Revisión externa tras tus iteraciones:** tras salir limpio en tu propia revisión, esperar/ejecutar la revisión del modelo externo indicado por el usuario antes de fusionar el PR.
5. **Reglas innegociables de AXIOM:** nunca modificar la carpeta padre `../` (diseño de solo lectura); núcleo 100 % Blood `0.0.26`, 100 % offline, nunca auto-aprobar decisiones de negocio.

---

## 3. Hallazgos de Ronda 2: qué se cambió (sitio exacto del código)

Todos los cambios están en el árbol de trabajo sin commitear (`git diff` desde `1e1b711`).

### 🟠 ALTOS
- **A01 (replay → falso verde):** nuevo metadato compañero `recording_meta/1` (`ev_*.meta.json`) escrito junto a la evidencia con las reglas activas del store (`RecordingMeta`, `serialize_recording_meta`, `parse_recording_meta`). `replay_from_store` (`app/replay.blood`) aplica las reglas con el motor común `judge_evaluated_comparison` → nunca devuelve `exit 0` si la comparación original fue violación. Si el metadato existe pero está corrupto, falla cerrado (`Corrupted`). Si la evidencia se guardó sin metadato (put directo), `replay` marca `observation_only` (texto) y avisa por stderr en JSON.
- **A02 (reductor sustituía la identidad):** `run_live_campaign_with_evidence` (`app/compare.blood`) conserva intacto el caso primario (`CaseOutcome` original) y adjunta el testigo reducido aparte como `ReducedWitness` (struct en `domain/shrink.blood`), con serialización separada `reduction_witnesses/1` en `ev_*.witness.json`. Las expectativas se aplican SIEMPRE sobre la entrada original.
- **A03 (recuentos alterados):** `recording.cases` contiene solo los casos primarios; los testigos reducidos se guardan en el fichero `.witness.json` aparte. `compare` y `replay` coinciden en `planned` y `attempts` (test `a02_a03_a04_reduction_witness_is_secondary_and_counts_match_replay`).
- **A04 (testigo podía divergir):** `shrink_with_eval` / `shrink_case_events_recorded` (`domain/shrink.blood`) capturan el `RecordedCase` exacto evaluado que justificó cada paso aceptado (`ShrinkResult.reduced_recorded`), sin reejecutar.
- **A05 (put idempotente sobre evidencia irrecuperable):** `store_put_evidence` (`adapters/evidence_store.blood`) en la rama idempotente verifica que `.digest` existe y coincide con `compute_bytes_digest_str(existing)`; si no, `Corrupted`.
- **A06 (limpieza fuera del lock):** `remove_quiet(dpath)` se ejecuta antes de `unlock_and_close_fd(move lock_fd)`.
- **A07 (bytes no limitados):** `max_bytes_for_spec` y helpers saturados (`domain/spec.blood`), rechazo en `parse_domain_spec` si > `MAX_JSON_BYTES`; `generate_case_value_bounded` (fallback a mínimo estructural) en `app/compare.blood`; comprobación `payload.len() > MAX_JSON_BYTES` en `observe_subject_process` (`adapters/runner.blood`).
- **A08 (run_id no único):** `make_run_id()` en `cli/report.blood` combina `std.os.current_pid()`, `std.time.wall_ns()`, `std.perf.now_ns()` y `std.sync.next_unique_id()`, y usa `std.sys.Clock` (añadido a `main.blood`, `package.blood` ya tenía `.Clock`). `render_report_json_mode_with_id` permite pasar `run_id` explícito vía struct `ReportIdentity`.

### 🟡 MEDIOS
- **M01 (`app/compare.blood` + `cli/args.blood`):** round-trip `parse_recording(live.recording_json)` antes de persistir/anunciar evidencia; si falla → `EXIT_INCONCLUSIVE` con `evidence_error` (test `m01_deep_schema_recording_is_not_announced_when_it_fails_its_own_parser`).
- **M02 (`cli/args.blood`):** `parse_proposal(json)` tras generar la propuesta; si falla → `rejected` (exit 4). Test `m02_resolve_rejects_custom_value_that_makes_proposal_unreadable`.
- **M03 (`adapters/decision_store.blood`):** `exists`/lectura de la generación previa si falla → aborta con `IoFailure` sin publicar. Test `m03_backup_generation_failure_aborts_without_publishing`.
- **M04:** `event_log_append_status` (`domain/event_log.blood`) devuelve `bool` (`false` = no-op idempotente); el adaptador retorna sin reescribir ni desplazar `events.prev.json`. Test `m04_idempotent_retry_preserves_physical_previous_generation`.
- **M05:** `validate_decision_event` rechaza `event_id == "genesis"` (`InvalidEvent`). Test `m05_genesis_is_forbidden_as_a_real_event_id`.
- **M06 (`app/verify.blood`, `cli/args.blood`):** nuevo formato de evidencia cerrado `verification/1` (un solo sujeto por caso; `recording/1` exige 2..8), serie de persistencia en `--store`, `evidence_id` real en el informe y `replay` soporta `verification/1` (`parse_verification_recording`, `parse_any_evidence_recording`). Test `m06_verify_persists_evidence_with_real_evidence_id_and_replays`.
- **M07 (`cli/args.blood`):** `resolve --store` carga reglas activas, evalúa con `judge_evaluated_comparison` (excluye preguntas ya resueltas) y si no quedan preguntas pero hay violaciones devuelve `EXIT_VIOLATION` con diagnóstico. Añadido `--fixture-demo` a `resolve`. Test `m07_resolve_with_store_excludes_already_resolved_questions_and_reports_violations`.
- **M08 (`cli/args.blood`, `adapters/decision_store.blood`, `intent_memory_tests.blood`):** nuevo subcomando `confirm-fixture --store <dir> --proposal <path> --event-id <id> --approval-ref <ref> --fixture-demo` (rechazado sin `--fixture-demo`) y `confirm_fixture_proposal`; test E2E de caja negra con reinicio real del binario `target/axiom` (`m08_real_binary_restart_blackbox_compare_resolve_confirm_verify_replay`).
- **M09 (`app/replay.blood`, `domain/expectation.blood`):** `finalize_comparison` (con `detect_cross_case_contradictions`) se ejecuta ANTES de construir `case_summaries`/`details`; `align_judgments_with_contradictions` garantiza que una contradicción no se reinterpreta como verde/violación. Test `m09_details_and_aggregate_agree_after_cross_case_contradiction_in_replay`.
- **M10 (`domain/observation.blood`, `domain/expectation.blood`):** constantes `EXIT_*` y `PROFILE_*` movidas a `domain/observation.blood` (antes en `cli/args.blood`); `LIVE_CAMPAIGN_SCOPE`/`LIVE_CAMPAIGN_DOMAIN`; motor único `judge_outcome`/`apply_rule_to_case` para compare, replay y verify; eliminados evaluadores duplicados. Test `m10_constants_live_in_domain_and_shared_engine_agrees_between_compare_and_verify`.

### 🔵 BAJOS
- **B01 (`cli/args.blood`):** `sanitize_diagnostic` usa `s.floor_char_boundary(max_len)`.
- **B02 (`app/replay.blood`):** `render_replay_text` genera una sola cabecera `AXIOM replay` + `render_report_counts_line` (helper en `cli/report.blood`).
- **B03 (`cli/args.blood`):** `--version` incluye `proposal=proposal/1`, `decision=decision/1`, `suite=suite/1`.
- Tests: `b01_b02_b03_version_sanitize_utf8_and_single_replay_header`, `a08_run_id_is_unique_per_execution_independent_of_content`, `a01_replay_of_stored_violation_never_turns_green`, `a05_idempotent_put_fails_if_existing_record_digest_is_missing_or_wrong`, `a06_failed_publish_cleans_digest_inside_lock_and_leaves_no_record`, `a07_array_of_long_strings_within_node_limit_is_rejected_by_byte_bound`, `a07_generated_case_value_bounded_never_exceeds_json_byte_limit`, `a01_cli_replay_text_of_observation_only_evidence_declares_observation_only`.

### Notas operativas / contratos
- `compare` en vivo usa scope `live` y domain `ax-domain-1` (constantes `LIVE_CAMPAIGN_SCOPE`/`LIVE_CAMPAIGN_DOMAIN`).
- `verify` exige `--store` y persiste siempre `ev_*.json` (`verification/1`) + `ev_*.meta.json` con las reglas activas, devolviendo `evidence_id` real (antes `"none"`).
- `report/1`, `recording/1`, `proposal/1`, `decision/1` no cambiaron su forma pública. `recording_meta/1`, `reduction_witnesses/1` y `verification/1` son registros privados nuevos en el mismo directorio `evidence/`.

---

## 4. Comandos rápidos de arranque

```bash
cd /home/mrrobot/Documentos/Programacion/MisProyectos/AXIOM/producto
export PATH="$HOME/.blood/bin:$PATH"
git status -sb
git diff --stat
blood check && blood lint && blood test && blood build -o target/axiom
```

Informes completos de rondas anteriores (scratch de la sesión previa):
- Ronda 1: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review.md`
- Ronda 2: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review_round2.md`
