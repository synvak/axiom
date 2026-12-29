# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-29  
**Rama activa (PR en curso):** `feat/f02-intent-memory`  
**Base limpia (`main` / `origin/main`):** `b526386` (NO tocar ni fusionar a `main` hasta cerrar la puerta de calidad)  
**Último commit de código verificado:** `60a68e8` (`57/57` tests en verde, `0` hallazgos de `blood lint`, binario `target/axiom` compilado)  
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Implementada en la rama `feat/f02-intent-memory`, junto con:
  - Hotfix de los hallazgos iniciales de Claude (particiones reales tras `shrink` y persistencia real `--store` en `compare`).
  - Corrección completa de los **5 hallazgos CRÍTICOS** y la mayoría de altos/medios de la **Ronda 1** de revisión adversarial ciega (`gpt-6.3-astra`, `medium`): bajamos de **38 hallazgos (5C / 14A / 14M / 5B)** en `6eca1e5` a **21 hallazgos (0C / 8A / 10M / 3B)** en `60a68e8`.
- **Estado actual del dictamen (`Ronda 2` de `gpt-6.3-astra` sobre `60a68e8`):**
  - **🔴 REQUEST CHANGES — NO FUSIONAR A `main`, NO CERRAR `0.2.0`, NO AVANZAR A `0.2.1`.**
  - **0 CRÍTICOS**, **8 ALTOS**, **10 MEDIOS**, **3 BAJOS** pendientes de cerrar antes de la Ronda 3.

---

## 2. Normas obligatorias de trabajo para el siguiente agente

El propietario ha establecido estas reglas de forma permanente (también reflejadas en `AGENTS.md`):

1. **Trabajar como un equipo real con Pull Requests:**
   - Todo el trabajo se hace en rama dedicada (`feat/f02-intent-memory` para este hito; nunca commitear directo en `main`).
   - Cuando la rama esté limpia, abrir PR hacia `main` con descripción técnica completa, resultados de pruebas, resumen de rondas adversariales y CI verde.
   - Solo fusionar a `main` cuando el PR esté aprobado/limpio y CI esté en verde.
2. **Puerta de calidad estricta antes de pasar de versión:**
   - **Prohibido** cerrar `0.2.0` o avanzar a `0.2.1` (y así en TODAS las versiones futuras) mientras queden hallazgos **CRÍTICOS, ALTOS o MEDIOS** sin corregir y sin test de regresión.
   - No importa cuántas iteraciones/parches hagan falta (`0.2.0-rc1`, `rc2`, etc.): se itera hasta dejar el código lo más limpio posible.
3. **Bucle obligatorio de iteración continua con auto-revisión adversarial ciega:**
   - En cada ciclo:
     1. Corrige los hallazgos pendientes con el mínimo cambio limpio en Blood.
     2. Añade **tests de regresión** que demuestren explícitamente el fallo anterior y verifiquen el comportamiento esperado (sin debilitar ni borrar tests existentes).
     3. Ejecuta `export PATH="$HOME/.blood/bin:$PATH" && blood check && blood lint && blood test && blood build -o target/axiom` (debe dar `0 lint findings` y `failed=0`).
     4. **Hazte a ti mismo una revisión adversarial ciega** (idealmente lanzando un subagente limpio de solo lectura o entrando en modo auditor crítico sin confiar en tus explicaciones previas) intentando refutar tu propio código y tus propios tests.
     5. Si encuentras cualquier fallo **CRÍTICO, ALTO o MEDIO**, **vuelve al paso 1 y repite el bucle sin parar** hasta que tu propia revisión adversarial ciega no encuentre fallos relevantes.
4. **Revisión adversarial ciega externa tras tus iteraciones:**
   - Cuando hayas iterado sin parar hasta que tu propia revisión adversarial ciega salga limpia (0 críticos, 0 altos, 0 medios), informa al usuario con el commit y resumen para que **otro modelo externo que él indique** (ej. Ronda 3 con `gpt-6.3-astra` u otro modelo elegido por el usuario) realice una nueva revisión adversarial ciega antes de fusionar el PR a `main`.
5. **Reglas de AXIOM innegociables:**
   - Nunca modificar la carpeta padre `../` (`PROMPT.md`, `guia/`, `fases/`, `adr/`, `contratos/`, `datos/`): es diseño de solo lectura.
   - Núcleo 100 % en Blood `0.0.26`, 100 % offline en ejecución normal, nunca auto-aprobar decisiones de negocio.

---

## 3. Lista exacta de hallazgos pendientes de Ronda 2 (commit `60a68e8`)

### 🟠 ALTOS (8 bloqueantes — corregir TODOS con test de regresión)

1. **A01 — `replay` convierte una violación en falso verde**
   - **Archivos:** `cli/args.blood:166-179`, `app/replay.blood:36-68`, `domain/expectation.blood:158-175`.
   - **Problema:** `compare --store` aplica expectativas (`exit 2`, `violation`), pero `replay` llama a `evaluate_case(c)` sin expectativas y devuelve `exit 0` (`observed_ok`) sobre la misma evidencia.
   - **Fix esperado:** Permitir/cargar expectativas vigentes (o metadato de juicio/cabeza aplicada) en `replay --store` y/o declarar explícitamente cuando se hace replay solo de observaciones, garantizando que reproducir una violación A10 nunca devuelva falso verde `exit 0`.

2. **A02 — El reductor sustituye la identidad sobre la que se aplica la expectativa**
   - **Archivos:** `app/compare.blood:169-205`, `cli/args.blood:240-249`, `domain/expectation.blood:178-217`.
   - **Problema:** `run_live_campaign_with_evidence` sobrescribe `outcome.input` con `shrunk.reduced` antes de aplicar expectativas, cambiando la `CaseIdentity` evaluada respecto al caso original.
   - **Fix esperado:** Conservar el caso original y su `CaseIdentity` intactos para la evaluación de expectativas; adjuntar el testigo reducido como evidencia secundaria vinculada (`reduced_witness: Option<ReducedWitness>`), nunca como sustituto semántico del caso primario.

3. **A03 — La reducción altera los recuentos al reproducir la campaña (`planned` y `attempts`)**
   - **Archivos:** `app/compare.blood:181-205`, `app/replay.blood:44-57`, `domain/observation.blood:473-525`.
   - **Problema:** `recorded_cases.push(move red_obs.recorded)` mete el testigo reducido dentro de `recording.cases` junto al caso original; luego `replay` cuenta `planned=2, attempts=12` cuando `compare` reportó `planned=1, attempts=6`.
   - **Fix esperado:** Guardar las observaciones primarias en `recording.cases` (sin mezclarlas con testigos reducidos) y persistir los testigos/intentos secundarios aparte (p. ej. metadato/fichero secundario de reducción en el store) para que `compare` y `replay` coincidan exactamente en `planned` y `attempts`.

4. **A04 — La evidencia del testigo reducido puede divergir del resultado mostrado**
   - **Archivos:** `app/compare.blood:175-195`, `domain/shrink.blood:175-195`, `adapters/runner.blood:40-46,95-97`.
   - **Problema:** Tras aceptar una reducción, `compare.blood` volvía a ejecutar los sujetos (`observe_case_live_recorded`) para persistir el testigo; si el presupuesto secundario se agotó o el sujeto varió, el informe muestra la observación anterior y la evidencia guarda otra incompatible.
   - **Fix esperado:** Que `shrink_case_events` / `eval_fn` conserve directamente el `RecordedCase` exacto que justificó la aceptación del candidato, eliminando por completo la reejecución posterior.

5. **A05 — Escritura idempotente en `evidence_store` puede declarar éxito sobre evidencia irrecuperable**
   - **Archivos:** `adapters/evidence_store.blood:155-166,197-222`.
   - **Problema:** Si el `.json` existe con bytes idénticos pero falta o está corrupto su `.digest`, `store_put_evidence` devolvía `Ok(())` y luego `store_get_evidence` fallaba con `Corrupted`.
   - **Fix esperado:** En la rama idempotente (dentro del lock), verificar también que el `.digest` existe y coincide con `compute_bytes_digest_str(existing)` (o fallar con `Corrupted` si falta/diverge), garantizando que `store_put_evidence == Ok` implica siempre `store_get_evidence == Ok`.

6. **A06 — Limpieza de escritura fallida fuera del bloqueo en `evidence_store`**
   - **Archivos:** `adapters/evidence_store.blood:169-193`.
   - **Problema:** `unlock_and_close_fd(move lock_fd)` se llamaba antes de `if !wrote_data { remove_quiet(dpath) }`, dejando la limpieza fuera de la sección crítica.
   - **Fix esperado:** Ejecutar `remove_quiet(dpath)` **antes** de liberar `lock_fd`.

7. **A07 — La generación limita nodos, pero no el tamaño real en bytes de la entrada**
   - **Archivos:** `domain/spec.blood:232-261,309-348`, `adapters/runner.blood:125-135`.
   - **Problema:** `max_nodes_for_spec` cuenta `.StrEnum => 1`, permitiendo arrays de cadenas largas que caben en 65.536 nodos pero superan `MAX_JSON_BYTES` (1 MiB) al serializarse.
   - **Fix esperado:** Añadir `max_bytes_for_spec(spec)` con aritmética saturada (calculando longitud máxima de strings escapados + overhead JSON) y rechazar en `parse_domain_spec` si excede `MAX_JSON_BYTES`, además de comprobar `payload.len() > MAX_JSON_BYTES` en `observe_subject_process` antes de enviar al hijo.

8. **A08 — `run_id` no identifica una ejecución única independiente del contenido**
   - **Archivos:** `cli/report.blood:3-13`, `cli/args.blood:176-194,251-269,424-429`.
   - **Problema:** Dos ejecuciones de `verify` sobre sujetos distintos (`inv_dedup` verde vs `inv_apply_all` rojo) con `evidence_id="none"` producen el mismo `run_id`.
   - **Fix esperado:** Generar un `run_id` único por ejecución (p. ej. combinando `std.sys.Fs.temp_seed` o reloj monotónico + contador local, separado de la identidad reproducible del contenido), siempre `<= 64` caracteres `[a-zA-Z0-9_-]`.

---

### 🟡 MEDIOS (10 — corregir TODOS los posibles con test de regresión)

- **M01 (`app/compare.blood`, `adapters/evidence_store.blood`):** Validar round-trip (`parse_recording(payload)`) antes de anunciar una evidencia de grabación como disponible.
- **M02 (`domain/proposal.blood`, `cli/args.blood`):** Validar round-trip (`parse_proposal(json)`) antes de exportar una propuesta con `exit 0` (evita fallos de profundidad al envolver `--custom`).
- **M03 (`adapters/decision_store.blood:203-230`):** Si `exists(path)` o la lectura/escritura de `events.prev.json` falla por `IoError`, abortar con error en lugar de continuar publicando sin respaldo.
- **M04 (`domain/event_log.blood`, `adapters/decision_store.blood`):** Si `event_log_append` es un no-op idempotente (evento ya presente con cuerpo idéntico), retornar inmediatamente sin reescribir `events.prev.json` ni `events.json` (preservando la generación anterior real).
- **M05 (`domain/event_log.blood:55-75`):** Prohibir `"genesis"` como `event_id` de un evento real para que la cabeza inicial y una cabeza de evento sean siempre inequívocas.
- **M06 (`app/verify.blood`, `cli/args.blood`):** Persistir la evidencia `recording/1` de `verify` en `--store` cuando esté disponible y emitir su `evidence_id` real (en lugar de `"none"` siempre).
- **M07 (`cli/args.blood:514-536`):** En `resolve --store`, cargar las expectativas activas y excluir preguntas ya resueltas (distinguiendo `needs_decision` de `violation` y de casos ya cubiertos).
- **M08 (`cli/args.blood`, `intent_memory_tests.blood`):** Añadir un subcomando/flujo CLI explícito y aislado de demostración de fixtures (p. ej. `axiom confirm-fixture --store <dir> --proposal <path> --event-id <id> --approval-ref <ref> --fixture-demo`, rechazado fuera de `--fixture-demo`) y un test de caja negra con reinicio REAL del binario `target/axiom` (`compare -> resolve -> confirm-fixture -> verify`).
- **M09 (`app/replay.blood`, `domain/expectation.blood`, `domain/observation.blood`):** Construir `case_summaries` y `details` **después** de `detect_cross_case_contradictions` para que nunca discrepen del resultado agregado.
- **M10 (`cli/args.blood`, `domain/observation.blood`, `domain/expectation.blood`):** Mover las constantes de perfil (`PROFILE_*`) y códigos de resultado al dominio (o a `domain/constants.blood`), y unificar los dos evaluadores de expectativas en un único motor común.

### 🔵 BAJOS (3 — fáciles de cerrar en la misma pasada)

- **B01 (`cli/args.blood:31-53`):** Truncar `sanitize_diagnostic` respetando límites de caracteres UTF-8 válidos (no cortar a mitad de una secuencia multibyte).
- **B02 (`app/replay.blood:71-74`):** Evitar doble cabecera `AXIOM replay` + `AXIOM compare` en salida textual de `replay`.
- **B03 (`cli/args.blood:27-29`):** Incluir `proposal=proposal/1`, `decision=decision/1` y `suite=suite/1` en `--version`.

---

## 4. Comandos rápidos de arranque para el siguiente agente

```bash
cd /home/mrrobot/Documentos/Programacion/MisProyectos/AXIOM/producto
export PATH="$HOME/.blood/bin:$PATH"
git status -sb
git log -n 8 --oneline
blood check && blood lint && blood test && blood build -o target/axiom
```

Informes completos de las dos rondas anteriores (en scratch de la sesión previa):
- Ronda 1: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review.md`
- Ronda 2: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review_round2.md`
