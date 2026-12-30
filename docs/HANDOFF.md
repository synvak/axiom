# AXIOM — Documento de Handoff y Continuación

**Fecha:** 2026-12-30  
**Rama activa:** `main` (sin rama de trabajo abierta; próxima rama para Ficha 022)  
**Base limpia (`main` / `origin/main`):** `c9b4384` (PR #4 fusionado: 0.2.1 / Ficha 021 cerrada; PR #1/#2/#3 fusionados antes con CI verde)  
**Último hito de código:** Ficha 021 — servicios de aplicación compartidos (`app/services.blood`), CLI conectada, CI endurecida, hallazgos REV8/REV9 corregidos, re-revisión externa APTO en `bde2f46` y **PR #4 fusionado en `main` (`c9b4384`)**; 170/170 tests
**Compilador obligatorio:** Blood `0.0.26` (`export PATH="$HOME/.blood/bin:$PATH"`)

> **Hoja de ruta actualizada el 30-12-2026 (leer antes de seguir):** `fases/F03.md`, `fases/INDICE.md` y `adr/ADR-037` a `ADR-042`. La Ficha 022 (`0.2.2`) **ya no es el perfil MCP**: es el **banco de medida del detector** (ADR-037). El perfil MCP y el transporte pasan a F04 (`0.3.2`–`0.4.0`), después de la aprobación humana real (`0.3.1`, ADR-042).

---

## 1. Dónde estamos exactamente

- **Fase F01 (`0.0.1`–`0.1.0`):** Completa y publicada como `v0.1.0` en `main` (CI verde).
- **Fase F02 (`0.1.1`–`0.2.0`):** Completa y cerrada en `main` (`23464f1`); `REV5-B01` queda como mejora futura no bloqueante.
- **Ronda 1** (`gpt-6.3-astra`, `medium`, sobre `6eca1e5`): 5C / 14A / 14M / 5B → 5C + P0/P1/P2 corregidos en `60a68e8`.
- **Ronda 2** (`gpt-6.3-astra`, `medium`, sobre `60a68e8`): 0C / 8A / 10M / 3B → corregidos en `667b292`.
- **Ronda 3 (auto-revisión ciega propia):** corregida y commiteada en `eec595d`.
- **Ronda 4 (auto-revisión ciega propia sobre `eec595d`):** 14 hallazgos → corregidos y commiteados en `784f545` (106/106 tests).
- **Ronda 5 (auto-revisión ciega propia sobre `784f545`):** 0C / 4 altos únicos / ~9 medios únicos / ~8 bajos (contrato `ax-json-1`, `write_some` con topes vivos, lock del almacén nunca desenlazado + recarga dentro del lock, escritura de evidencia en store producción, `approval_source/2` firmada Ed25519 con clave pública out-of-band, `events.prev.json` ausente/vacío, escrituras durables, deadline 120 s, presupuesto de verify, flags huérfanos de resolve) → **corregidos y commiteados en `6d9b2d5`**.
- **Ronda 6 (auto-revisión ciega propia sobre `6d9b2d5`):** presupuestos guía 05 (10 000 invocaciones por defecto hasta 3 000 000 con `--max-invocations`, `--deadline-ms`, 256 candidatos de reducción, 3 000 invocaciones secundarias, 256 MiB retenidos), referencia `run_id` del informe resoluble por `replay/resolve --run`, marcador físico de store solo-evidencia fixture, orden de publicación log→marcadores y registro durable 0600, backfill legacy, `prev == current`, terminación del grupo de procesos en éxito normal, workdir privado único, preflight de deadline y verify parcial con `skipped` → **corregidos y commiteados en `ec65f1b`** con tests de regresión.
- **Ronda 7 (auto-revisión ciega propia sobre `ec65f1b`/`9191e29`):** evidencia parcial conserva `skipped` en `recording/1` y `verification/1` (replay/resolve sin falsos verdes), límites de 16 MiB para grabaciones/evidencia/log de decisiones con 1 MiB y profundidad 32 por valor embebido (sobres admiten contenedor sin rechazar valores válidos), aislamiento fixture completo (metadatos fixture en `--recorded`, `replay --store` exige `--fixture-demo`, `resolve --recorded` legible, marcador tras bundle válido y upgrade a marcador de decisión), catálogo máximo 256 sujetos y pinning solo de seleccionados con deadline y un solo hash por intento, `run_id`/`evidence_id` en informes de texto, `--deadline-ms` acotado a 120000 ms, directorios 0700/locks y propuestas 0600, witness huérfano rechazado en put idempotente, origen correcto en vista privada y summaries de replay observation-only recomputados, perfil degradado de memoria/supervisión declarado → **corregidos y commiteados en `9688b35`** con tests de regresión.
- **Ronda 8 (auto-revisión ciega propia sobre `9688b35`/`8924f8c`):** metadatos hermanos `recording_meta/1` importados son no confiables (I03/I07): sus `active_rules` nunca conceden autoridad de expectativa en compare/replay/resolve; replay importado queda observation-only y `verification/1` exige reglas de un decision store confiable; `recording/1` vuelve a ser contrato cerrado (sin `skipped`; cobertura parcial en `recording_meta/1` y `verification/1`); límites de 1 MiB por valor embebido (no por caso) manteniendo sobre de 16 MiB; directorios existentes gestionados 0700 reales (sin symlinks), locks existentes 0600 regulares y recheck en creación concurrente; topes de 16 MiB compartidos para evidencia/metadatos/witness/propuesta/approval; compare/verify conservan el caso ejecutado al exceder presupuesto retenido y cuentan solo casos nunca iniciados como `skipped`; replay `--store` verifica el marcador físico fixture y rechaza evidencia producción en store fixture incluso con `--fixture-demo`; `resolve --recorded` con metadatos fixture exige `--fixture-demo`; carga lineal del log de decisiones y ordenación `O(n log n)` en verify; validación pre-publicación con parser estricto; tope `report/1` de `planned` (3 000 000) → **corregidos y commiteados en `027dacb`** con tests de regresión.
- **Ronda 9 (auto-revisión ciega propia sobre `027dacb`):** tope de 65 536 nodos por valor embebido (no por sobre de 16 MiB) con `value_nodes_ok` y parser parametrizado; aislamiento fixture/producción en el mismo almacén (compare/verify/confirm-fixture no contaminan un store con evidencia de otra zona; `resolve --store` aplica la misma regla física que `replay --store`); fallos de persistencia (`resolve --out`, bloqueo del almacén en `confirm-fixture`) salen como inconcluso (exit 3); identidad de artefacto ligada al fd abierto (hash+stat del mismo fd y ejecución del inodo verificado: ELF vía `/proc/self/fd/<raw>`, scripts vía copia privada verificada, recheck `stat_fd` post-spawn) → **corregidos y commiteados en `b4b0434`** con tests de regresión.
- **Ronda 10 (auto-revisión ciega propia sobre `b4b0434`):** regresión introducida por R9 al abrir el artefacto antes de validar el tipo: `Fs.open(.Read)` podía bloquearse en un FIFO (o abrir un dispositivo) antes de `stat_fd`; ahora runner e identity pinner abren con `.ReadNonBlockNoFollow` y rechazan FIFO/dispositivo sin bloquear ni seguir symlinks cambiados → **corregido y commiteado en `31f1a86`** con test de regresión (FIFO + `/dev/null`).
- **Ronda 11 (auto-revisión ciega focalizada sobre `31f1a86`):** revisados el diff R9/R10 y las superficies de runner (fd-bound + open no bloqueante), almacén de evidencia/decisiones, aislamiento fixture/producción, CLI, parser de valores y límites por valor embebido → **0C / 0A / 0M**; sin cambios de código.
- **Ronda 12 (revisión adversarial ciega externa — Gemini Neon Medium sobre `31f1a86`):** veredicto inicial **NO APTO** con 0C / 2 Altos / 4 Medios / 2 Bajos (`REV-A01` FIFO + symlinks internos del almacén/locks, `REV-A02` fuga de descriptores heredados `fd>=3` a sujetos, `REV-M01` desajustes `verification/1` entre verify/replay/compare, `REV-M02` FNV-1a no criptográfico en identidad de binarios/evidencia/ids, `REV-M03` `inspect` no implementado, `REV-M04` generador SplitMix64 divergente de `ax-gen-1` y sin dedup/agotamiento, `REV-B01` cuota preventiva de evidencia/deadline en pinning, `REV-B02` contradicciones `O(n²)` y doble carga del almacén en resolve) → **todos corregidos y commiteados en `b1ee359`** con 9 tests de regresión nuevos.
- **Ronda 13 (re-revisión adversarial ciega externa — Gemini Neon Medium sobre `b1ee359`):** confirmó corregidos `REV-A01`, `REV-A02`, `REV-M01..M04`, `REV-B01`, `REV-B02` y detectó 0C / 0A / 1 Medio / 1 Bajo residuales: `REV2-M01` (rutas de lectura seguían symlinks en directorios `<store>`, `decisions/`, `evidence/`) y `REV2-B01` (desbordamiento de la cuota de 16 MiB de evidencia descartaba el prefijo válido y ocultaba el motivo). → **corregidos y commiteados en `5a38e2b`** con 2 tests de regresión nuevos.
- **Ronda 14 (re-revisión adversarial ciega externa — Gemini Neon Medium sobre `5a38e2b`):** confirmó corregidos `REV2-B01` y `REV2-M01` sin barra final, y detectó 0C / 0A / 1 Medio / 0B: `REV3-M01` (`--store <symlink>/`, `<symlink>///`, `<symlink>/.` evadían la validación `lstat` al resolver el enlace) → **corregido y commiteado en `3e72c80`** con normalización léxica (`std.path.normalize`) en validadores, helpers de rutas y puntos de entrada del almacén + test de regresión para lecturas y escrituras.
- **Ronda 15 (re-revisión adversarial ciega externa — Gemini Neon Medium sobre `3e72c80`):** veredicto **APTO** — 0 Críticos / 0 Altos / 0 Medios / 0 Bajos; `blood check` ok, `blood lint` 0 findings, `blood test` 160/160 (cached 47), `blood build` ok; caja negra de `<symlink>/`, `<symlink>///`, `<symlink>/.`, `<symlink>/./`, `<symlink>/sub/..`, symlinks colgantes/a archivo, `decisions/`/`evidence/` enlazados y stores reales válidos conforme al contrato (`exit=4` lecturas, `exit=3` `confirm-fixture` por `IoFailure`), sin mutar destinos.
- **Ronda 17 (re-revisión adversarial ciega externa — Gemini Neon Medium sobre `d3caf83`):** veredicto **APTO** — 0 Críticos / 0 Altos / 0 Medios / 1 Bajo informativo (`REV5-B01`: falta test unitario directo de `argv[0]` basename/intersección con `observe_subject_process`; no bloqueante para 0.2.0). Caja negra verificó basename preservado directo y vía symlink, `leaked_fds == 0`, `stat(argv[0])` ENOENT tras exec (CLOEXEC), nombres ELF raros/200 chars/colisiones, cleanup 0 `/tmp/axiom_attempt_*`, `/bin/cat`, binarios propios, scripts y rechazo de store symlink `REV3-M01`.
- **Ronda 16 (hallazgo de CI en PR #1 — Ubuntu 26.04 rust-coreutils):** el runner ejecutaba ELF con `argv[0] = /proc/self/fd/<raw>`; rust-coreutils exige que el basename de `argv[0]` coincida con `/proc/self/exe` y rechazaba `/bin/cat` y `/bin/echo` con `Security violation: Requested utility ... does not match executable name`, vaciando stdout en campañas y rompiendo 2 tests. Corregido en `d3caf83`: symlink privado en workdir 0700 con el basename del binario resuelto apuntando a `/proc/self/fd/<raw>`, preservando `argv[0]` e identidad fd-bound sin copiar binarios; test de swap de path portado a `/bin/sh -c`. CI del PR #1 **verde** (check, lint, 160/160, smoke).
- **Ronda 18 (dogfooding harness 0.2.x en `feat/dogfood-differential` sobre `35af454`):** AXIOM se audita a sí mismo con su propio `compare`/`inspect`/`replay`: corpus dorado de `inventario`/`descuentos`/`errores` (evidencia fixture verificada + replay con mismos recuentos) y auditoría diferencial del `canonical_json` de producción frente a una implementación independiente de `ax-json-1` (60 casos × 2 sujetos × 3 intentos = 360 intentos, `observed_ok`, 0 violaciones). Sujetos en `dogfood/{export,current,reference}.blood`, dominio en `tests/fixtures/dogfood_canon_schema.json`, tests en `dogfood_tests.blood`, comandos/datos persistentes en `dogfood/README.md`; CI/README/CONTRIBUTING/HANDOFF construyen los sujetos dogfood antes de la suite.
- **Ronda 19 (revisión externa sobre `70c61ed` — Gemini Neon Medium):** veredicto inicial **NO APTO** (0C / 1A / 2M / 2B: `REV6-A01` release.yml sin sujetos dogfood; `REV6-M01` corpus dorado sin recuentos exactos ni paridad completa; `REV6-M02` schema dogfood con puntos ciegos; `REV6-B01` catálogo temporal no aislado; `REV6-B02` comentario/estado PR #1) → **corregidos en `908c631`**; re-revisión sobre `908c631` **APTO** (0C / 0A / 0M / 1B no bloqueante `REV7-B01`), corregido en `d8f378d` con paridad completa de `replay` en el test diferencial. Caja negra: 8/8 valores `a_text`, longitudes 0–4, extremos `±9007199254740991`, `{}`/`[]`, claves especiales y 8 mutantes `ax-json-1` detectados.
- **Estado local (verificado tras Ronda 19):**
  - `blood check` → `ok: check`
  - `blood lint` → `ok: 0 lint findings`
  - `BLOOD_NO_VERDICT_CACHE=1 blood test` → `ok listed=0 picked=162 executed=162 passed=162 failed=0 skipped=0 refused=0`
  - `blood build -o target/axiom` → `ok: built axiom.main -> target/axiom`
  - CI GitHub Actions PR #2 (head `e881688`, incluye `908c631` y `d8f378d`) → **verde** (check, lint, test 162/162, smoke); PR #2 fusionado en `main` (`46e2d10`).
  - Revisión externa final: **APTO** en `908c631` (0C / 0A / 0M / 1B no bloqueante `REV7-B01`, corregido en `d8f378d`).
- **Ronda 20 (cierre 0.2.0 y arranque F03 · 0.2.1):** 0.2.0/F02 **cerrado** en `main` (`23464f1`) tras PR #1 (F02), PR #2 (dogfooding, revisión externa APTO) y PR #3 (docs), CI verde y 162 tests al cierre. En `feat/f03-application-services`: Ficha 021 extrae cinco operaciones de aplicación con DTO cerrados en `app/services.blood` (`compare_implementations`, `find_counterexample`, `list_unresolved_decisions`, `verify_behavior`, `explain_difference`), conecta `compare`/`resolve`/`verify` de la CLI sin cambiar salidas y añade ensayos E041 (paridad clasificación interna vs CLI), E042 (error de serialización no modifica `decisions/events.json`) y cobertura de las cinco operaciones (`services_tests.blood`); CI endurecida (checkout pinneado por SHA, concurrencia, timeouts, cache fría forzada, validación JSON de fixtures/progress, smoke CLI de dogfooding, verificación SHA-256 del archivo de release). Versión local `0.2.1`, suite 166/166 cold.
- **Ronda 21 (revisión adversarial externa PR #4 sobre `29ee7fd`):** veredicto inicial **NO APTO** 0C / 0A / 4M / 3B (`REV8-M01` witnesses/primary sin validar, `REV8-M02` E042 probaba deserialización de entrada y no fallo real de emisión, `REV8-M03` `explain_difference` colisionaba ruta raíz `""` con ausencia de diff, `REV8-M04` expectativas duplicadas en `compare` live y E041 sin reglas activas, `REV8-B01` cancelación CI también en `main` + temporales fijos, `REV8-B02` release sin verificar versión contra tag, `REV8-B03` visibilidad inconsistente). → **corregidos en rama con tests de regresión**: `find_counterexample` valida primary/witness/degree y expone `original_case_id`; E042 provoca fallo real de emisión `resolve --out` tras invocar servicios y comprueba `decisions/events.json` byte a byte recargable; `explain_difference` usa `Option<str>` con cobertura raíz/anidado/ObservedOk/Inconclusive; `apply_expectation_table` compartido y E041 con tabla activa del store; CI cancela solo fuera de `main`, smoke en `mktemp -d` con `trap` y `json.tool`; release valida `axiom <tag> ` contra `--version`; cinco operaciones `pub fn` y comando `explain` cableado. Suite local **169/169 cold**, `check` ok, `lint` 0 findings, `build` ok. Pendiente commit/push, CI y re-revisión externa.
- **Ronda 22 (re-revisión externa PR #4 sobre `8f9cbe4`):** veredicto **NO APTO** 0C / 0A / 1M / 2B (`REV9-M01` `handle_explain` aceptaba `verification/1` sin cobertura de reglas confiables en `--recorded` y `--store --run`, falso verde `observed_ok`; `REV9-B01` `help_text` sin `explain` y comentario `R11/M03` desplazado; `REV9-B02` `dogfood_store` fuera del `trap` del smoke). → **corregidos en rama**: rechazo `verification/1` en `explain --recorded`, comprobación `verification_rules_cover` en `--store --run`, test de regresión para ambos caminos (exit 4), ayuda actualizada, comentario recolocado y `dogfood_store="${smoke_dir}/dogfood_store"` con `mkdir -m 700`. Suite local **170/170 cold**, `check` ok, `lint` 0 findings, `build` ok. Re-revisión externa sobre `bde2f46`: **APTO** 0C / 0A / 0M / 0B (REV10), CI verde.
- **Ronda 23 (re-revisión externa PR #4 sobre `bde2f46` — Gemini Neon Medium):** veredicto **APTO** 0C / 0A / 0M / 0B; `REV9-M01` (`explain --recorded` con `verification/1` → exit 4; `explain --store --run` exige cobertura de reglas activas confiables → exit 0 con `explain/1` cuando existe), `REV9-B01` (`--help` incluye `explain`, comentario `R11/M03` sobre `handle_inspect`) y `REV9-B02` (`dogfood_store` dentro de `smoke_dir` con `0700` y `trap`) verificados cerrados por código, tests y caja negra. `check` ok, `lint` 0 findings, `test` 170/170 cold, `build` ok; CI GitHub Actions verde en `bde2f46`. PR #4 fusionado en `main` (`c9b4384`).
- **Ronda 24 (cierre 0.2.1 y actualización de hoja de ruta del 30-12):** PR #4 fusionado en `main` (`c9b4384`) tras Ronda 23 APTO y CI verde; `main`/`origin/main` verificados en `c9b4384`. Relectura de la hoja de ruta vigente: `fases/F03.md` (nueva), `fases/INDICE.md` y `adr/ADR-037`–`ADR-042`. Cambios de plan que afectan a F03: **0.2.2 / Ficha 022 pasa a ser el banco de medida del detector (ADR-037)**; 0.2.3 evidencia completa, ámbito propio y verde honesto (ADR-041); 0.2.4 programa entero (ADR-039); 0.2.5 búsqueda separada y pasada rápida (ADR-038); 0.2.6 ejemplos reales alterados (ADR-040); 0.2.7 textos libres, bordes y opcionales; 0.2.8 palabras del cambio; 0.2.9 firma y reducción para textos; 0.3.0 examen ciego. MCP queda fuera de F03 (F04: 0.3.1 aprobación humana real / ADR-042; 0.3.2 perfil MCP y transporte).
- **Pendiente:**
  1. Continuar F03 por **Ficha 022 (`0.2.2` · Banco de medida del detector, ADR-037)**: fuera de Blood, generar ~50 cambios automáticos que dejen los tests en verde en dos repositorios distintos de los de examen, guardar la verdad sellada fuera del alcance de quien evalúa, y medir a igual presupuesto con las mismas entradas: AXIOM actual (línea base: gojq 2/7, goawk 5/10 con 0.2.1 congelado), AXIOM con ejemplos alterados + palabras del cambio como lista cerrada, un script de comparación y una herramienta gratuita comparable. Si las ideas no suben ~20 puntos, replantear antes de programar. Ensayos E043 (cambio que pone un test en rojo → descartado y contado) y E044 (dos métodos comparados con entradas distintas → comparación anulada); evidencia de cierre: tabla por cambio y por método, con semillas, tiempos y líneas de adaptador. Después: 0.2.3 → 0.2.9 → 0.3.0 (examen ciego, ≥60 % con 40 roturas + 10 neutros, superar script y herramientas gratuitas).
  2. `REV5-B01` permanece como mejora futura no bloqueante.
  3. Telemetría local-only opcional instalada fuera del repo (`~/.local/bin/axiom`, `axiom-metrics`, datos en `~/.local/state/axiom/telemetry`); nunca se sube ni tiene red.

---

## 2. Normas obligatorias de trabajo (permanentes, ver `AGENTS.md`)

1. **Equipo real con Pull Requests:** todo se hace en rama dedicada (`feat/...`, `fix/...`, `docs/...`; nunca commit directo en `main`). PR hacia `main` con descripción técnica completa, pruebas, rondas adversariales y CI verde.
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

## 3b. Resumen de correcciones de Ronda 6 (commit `ec65f1b`)

- **Presupuestos guía 05:** 10 000 invocaciones esenciales por defecto, configurable hasta 3 000 000 (`--max-invocations`), `--deadline-ms`, 256 candidatos de reducción por hallazgo, 3 000 invocaciones secundarias y 256 MiB retenidos; preflight antes de lanzar sujetos.
- **Referencia de ejecución:** `run_reference/1` (`run_<id>.run.json`) permite `replay/resolve --store --run <report.run_id>` resolviendo al `evidence_id`; conflictos y alias corruptos fallan cerrado.
- **Aislamiento fixture:** store solo-evidencia marcado físicamente (`fixture-demo-evidence`), rechazado en producción; marcadores fixture de decisión y evidencia distintos.
- **Durabilidad:** log publicado antes de marcadores; `prev == current` aceptado como backup interrumpido; vacío actual con `prev` no vacío falla cerrado; backfill legacy de `.initialized`/marcador; `durable_write_private` 0600 y éxito tras rename.
- **Runner:** terminación del grupo de procesos en éxito normal, workdir privado único por intento, preflight de deadline y rechazo de trabajo ya vencido.
- **Verify parcial:** deadline antes de pinning/hash; agotamiento conserva casos completados y cuenta el resto como `skipped` (exit 3), sin evidencia vacía.

## 3c. Resumen de correcciones de Ronda 7 (commit `9688b35`)

- **Evidencia parcial honesta:** `recording/1` y `verification/1` admiten `skipped`; replay/resolve lo conservan; el caso que excede el presupuesto retenido no se retiene y cuenta como skipped junto al resto.
- **Límites y sobres:** `MAX_RECORDING_BYTES=16 MiB` para grabaciones/evidencia/log de decisiones, 1 MiB y profundidad 32 por valor embebido (`value_depth_ok`), parser con profundidad de sobre y `validate_decision_event` valida tamaño/profundidad de valores.
- **Fixture production:** metadatos fixture en `--recorded` requieren `--fixture-demo`; `replay --store` acepta `--fixture-demo` y rechaza fixture en producción; `resolve --recorded` con metadatos fixture es legible; marcador de evidencia solo tras bundle válido y upgrade a marcador de decisión.
- **Catálogo/IO:** máximo 256 sujetos de catálogo; pinning solo de sujetos seleccionados con deadline; un único hash de identidad por intento.
- **Privacidad/CLI:** `--deadline-ms` máximo 120000 ms; directorios 0700, locks y propuestas `--out` 0600; `run_id`/`evidence_id` en informes de texto; origen correcto en inbox; summaries observation-only recomputados; witness huérfano rechazado en put idempotente.
- **Perfil degradado:** documentado que Blood std no impone cgroup/rlimit de memoria ni captura descendientes con `setsid`; usar aislamiento OS y binarios de confianza.

## 3d. Resumen de correcciones de Ronda 8 (commit `027dacb`)

- **Metadatos importados no confiables (I03/I07):** `recording_meta/1` hermano de `--recorded` es dato importado; sus `active_rules` no conceden autoridad en compare/replay/resolve. Replay importado es observation-only (inconcluso forzado) y `verification/1` requiere reglas activas de un decision store confiable.
- **Contrato cerrado `recording/1`:** sin campo `skipped` (coincide con `contratos/recording.schema.json`); cobertura parcial en `recording_meta/1` y `verification/1`, preservada en store/replay. Límites por valor embebido (`MAX_JSON_BYTES`), no por caso completo; sobre documental 16 MiB.
- **Endurecimiento de almacén:** directorios gestionados existentes reales 0700 (symlinks rechazados), locks existentes 0600 regulares, recheck en creación concurrente; `MemFs` sin bits POSIX sigue soportado.
- **Límites y contabilidad de campaña:** witness/evidencia/metadatos/propuesta/approval comparten tope 16 MiB; compare/verify se detienen antes de superar el tope documental y conservan el caso ejecutado aunque exceda el presupuesto retenido (solo los nunca iniciados cuentan como `skipped`).
- **Aislamiento fixture en replay:** `replay --store` verifica el marcador físico fixture y rechaza evidencia producción en store fixture incluso con `--fixture-demo`; `resolve --recorded` con metadatos fixture exige `--fixture-demo`.
- **Escala/límites:** carga lineal del log (`EventLogLoadState`, mapa ordenado), ordenación `O(n log n)` en verify, validación pre-publicación con parser estricto y tope `report/1` de `planned` (3 000 000).
- **Tests r8:** esquema cerrado/límites por valor, permisos/symlink/lock de almacén, framing LF con entrada de tamaño máximo, retención de caso ejecutado sobre presupuesto en compare/verify, rechazo de evidencia producción en store fixture, y metadatos hermanos no confiables.

## 3e. Resumen de correcciones de Ronda 9 (commit `b4b0434`)

- **Límite por valor embebido:** los sobres (`recording/1`, `verification/1`, `proposal/1`, `decision_log/1`, approval) quedan acotados por su tope documental de 16 MiB; el límite de 65 536 nodos de `strict-int-v1` se aplica por valor embebido (`value_nodes_ok`), no al sobre completo. Parser parametrizado por `max_nodes`.
- **Zonas de confianza fixture/producción:** un almacén no puede mezclar evidencia fixture-demo y producción. `compare`/`verify`/`confirm-fixture` rechazan escrituras de la otra zona antes de mutar el almacén; `resolve --store` exige `--fixture-demo` ante marcador fixture y rechaza evidencia producción en store fixture.
- **Persistencia inconclusa:** los fallos de escritura `resolve --out` y de E/S del almacén en `confirm-fixture` devuelven exit 3 (inconcluso), no 4 (rechazado).
- **Runner ligado al fd:** el artefacto resuelto se abre una sola vez; el mismo fd se estatifica y hashea (sin carrera path/stat), y se ejecuta el inodo verificado: ELF por `/proc/self/fd/<raw>` y scripts por copia privada verificada; recheck `stat_fd` tras el spawn para detectar modificación in-place; el fd se cierra en todas las salidas.

## 3f. Resumen de correcciones de Ronda 10 (commit `31f1a86`)

- **Apertura no bloqueante y sin seguir symlink:** `compute_binary_identity_until` y `observe_subject_process_until` abren el artefacto con `ReadNonBlockNoFollow` antes de validar `kind == File` y tamaño en `stat_fd`; un FIFO/dispositivo del catálogo falla cerrado sin colgar el open y un symlink cambiado tras `resolve` no se sigue.
- **Test de regresión:** `r9_runner_fd_bound_identity_script_fallback_and_path_swap` ampliado con `mkfifo`, rechazo de `observe_subject_process` y rechazo de `/dev/null`.

## 3g. Resumen de correcciones de Ronda 12 (revisión externa, commit `b1ee359`)

- **`REV-A01`:** `read_text_bounded` abre no bloqueante, valida `kind==File` y tamaño sobre el fd abierto antes de leer; rutas CLI FIFO/dispositivo fallan sin colgarse. Registros internos, locks y sidecars del almacén abren no-follow (`ReadNonBlockNoFollow`/`ReadWriteCreateNoFollow`): symlinks en `decisions/events.json`, `decisions/store.lock` y evidencia/metadatos fallan cerrado.
- **`REV-A02`:** antes de `spawn_io` se marcan close-on-exec todos los descriptores abiertos `>= 3` (vía `/proc/self/fd` o barrido acotado): el sujeto no hereda descriptores del operador/orquestador.
- **`REV-M01`:** `compare --recorded` rechaza `verification/1`; `replay --recorded` rechaza `verification/1` de forma uniforme con o sin `.meta.json`; `replay --store` de un run `verify` emite `mode:"verify"`.
- **`REV-M02`:** SHA-256 para identidad de binarios (`sha256:<hex>`), digest de evidencia (`sha256:<len>:<hex>`) e ids direccionados por contenido (tag 256 bits base64url sin padding); FNV-1a queda solo para índices/vinculación internos.
- **`REV-M03`:** `axiom inspect [--store <dir>] --run <id> [--fixture-demo] [--format text|json]` solo lectura (sin spawn): valida alias/digest/id y muestra metadatos, cobertura, intentos y limitaciones.
- **`REV-M04`:** generador `ax-gen-1` (LCG 1664525/1013904223 mod 2^32, vector seed 42), rechazo sin sesgo 32/64 bits, dedup por bytes canónicos, cardinalidad exacta saturada, objetivo ajustado con agotamiento probado, límite `20×objetivo+100`, campaña incompleta contabilizada y nota de agotamiento en stderr; preflight CLI con objetivo ajustado.
- **`REV-B01`:** cuota de evidencia con tamaño real del caso registrado; pinning seleccionado con `compute_binary_identity_until(deadline_ns)`.
- **`REV-B02`:** contradicciones entre casos indexadas en `O(n)` por `(entrada canónica, sujeto)`; `resolve --store` carga el almacén una vez y reutiliza el log.

## 3h. Resumen de correcciones de Ronda 13 (re-revisión externa, commit `5a38e2b`)

- **`REV2-M01`:** nueva validación `existing_private_dir_ok`/`require_private_store_dir` con `lstat` (directorio real 0700, nunca symlink) aplicada a `<store>`, `<store>/decisions` y `<store>/evidence` en todas las rutas de lectura (`decision_store_load_inner`, `decision_store_fixture_marker_present`, `store_get_evidence*`, `evidence_store_env_mismatch`, `resolve_evidence_reference`): symlinks en cualquier directorio del almacén fallan cerrado en compare/replay/inspect/resolve/verify; los directorios ausentes siguen tratándose como store fresco.
- **`REV2-B01`:** si el siguiente caso haría superar el tope documental de 16 MiB, se conserva el prefijo ya grabado en `recording/1`, el caso excedido no se añade y se contabiliza como `skipped` (con `recording_meta/1` para replay consistente), y el diagnóstico real del límite de evidencia se propaga en stderr en vez de sustituirse por el error genérico de grabación ausente.

## 3i. Resumen de correcciones de Ronda 14 (re-revisión externa, commit `3e72c80`)

- **`REV3-M01`:** `std.path.normalize` en `normalize_store_path` aplicado en `dir_is_private`, `existing_private_dir_ok`, `ensure_private_dir`, `ensure_private_parent_dirs`, en todos los constructores de rutas y en los puntos de entrada/lectura/escritura de `evidence_store` y `decision_store`: `<symlink>/`, `<symlink>///`, `<symlink>/.` y combinaciones symlink+`..` se validan sobre el componente final real y se rechazan en lecturas (`replay`, `inspect`, `resolve`, `compare`, `verify`) y escrituras (`compare` live, `confirm-fixture`), también con `decisions/` enlazado y barra final en el store.

Detalle completo en `docs/progress/0.2.0.md` (secciones Ronda 5–14) y `CHANGELOG.md`.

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
blood build axiom.dogfood.current.main -o target/subjects/dogfood_canon_current
blood build axiom.dogfood.reference.main -o target/subjects/dogfood_canon_reference
blood build -o target/axiom
blood check && blood lint && BLOOD_NO_VERDICT_CACHE=1 blood test && blood build -o target/axiom
```

Informes completos de rondas anteriores (scratch de sesiones previas):
- Ronda 1: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review.md`
- Ronda 2: `/home/mrrobot/.gemini/antigravity/brain/56d40604-1c73-4c76-83ff-627db2fa1042/scratch/astra_review_round2.md`
