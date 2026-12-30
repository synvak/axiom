# AXIOM · Instrucciones del proyecto

## Contexto y fuentes
- **Diseño de solo lectura:** `../` (`PROMPT.md`, `guia/`, `fases/`, `adr/`, `contratos/`, `datos/`). Nunca modificar el paquete de diseño.
- **Estado persistente:** `docs/progress/current.json` y fichas por versión `docs/progress/<version>.md`.
- **Lenguaje obligatorio:** Blood `0.0.26` (`~/.blood/bin/blood`, origen `anomalyco/blood`). Prohibido sustituir el núcleo por Rust o Python (ADR-001).

## Comandos verificados
```bash
export PATH="$HOME/.blood/bin:$PATH"
blood check                    # verificación de tipos y propiedad
blood lint                     # reglas de solidez, estilo y código muerto
blood test                     # suite completa de tests
blood test -k <filtro>         # test selectivo
blood build -o target/axiom    # compilar binario CLI local
# Orden limpio: compilar subjects + target/axiom ANTES de blood test (el test E2E usa el binario)
```

## Invariantes (I01–I12)
- **I01:** Determinismo de núcleo de informe (tiempos aparte).
- **I02:** Entrada inválida, ausente, timeout, truncado o crash nunca equivalen a igualdad de valores.
- **I03:** Solo una decisión humana vigente, aplicable y autorizada fija una expectativa.
- **I04:** Original conservado; toda reducción respeta validez, estabilidad y firma.
- **I05:** Toda conclusión incluye alcance, recuento y evidencia reproducible.
- **I06:** Fallos/cancelaciones no corrompen decisiones confirmadas.
- **I07:** Datos, agentes y ramas entrantes nunca conceden autoridad para ejecutar, publicar ni aprobar.
- **I08:** CLI, MCP y CI llaman al mismo motor y política versionada.
- **I09:** Límites globales en generación, intentos, reducción, archivos e informes.
- **I10:** Sin secretos, entradas privadas ni controles de terminal en salidas públicas.
- **I11:** Cambios semánticos con rastro, migración y lectura/restauración previa.
- **I12:** Toda capacidad anunciada tiene evidencia negra de extremo a extremo.

## Práctica TDD obligatoria (red → green → refactor)
- **Primero el comportamiento, después el código:** antes de tocar código de producción, escribe la lista breve de comportamientos/casos de aceptación y convierte el primero en una prueba que falle por la razón esperada. Ejecuta `blood test -k <filtro>` y guarda en `docs/progress/<version>.md` el comando y el fallo observado (evidencia roja).
- **Pasos pequeños y verticales:** implementa solo lo mínimo para pasar la prueba en rojo; vuelve a ejecutarla en verde; refactoriza únicamente con la suite en verde. No adelantes funcionalidades especulativas ni escribas producción sin prueba que la exija.
- **Regresiones y comportamiento nuevo:** todo bugfix o cambio de comportamiento añade o actualiza una prueba de regresión que habría fallado antes del cambio. No debilites aserciones, no añadas excepciones ni cambies expectativas o presupuestos para forzar verde.
- **Pruebas honestas y deterministas:** una conducta por prueba, offline y sin red, con controles negativos significativos (entrada inválida, límite, error de infraestructura) y sin tautologías. Prefiere pruebas negras de extremo a extremo para capacidades públicas y añade unitarias donde acoten la causa; respeta los contratos cerrados y los límites de recursos.
- **Puerta completa antes de commitear/PR:** `blood check`, `blood lint` (0 hallazgos) y `blood test` (0 fallos, 0 omitidos) en verde; las pruebas van en el mismo commit que la implementación que justifican (o en commits rojo/verde separados solo si el CI los acepta) y el cierre documenta el ciclo rojo → verde.

## Fronteras y normas de equipo
- Trabajo 100 % offline en ejecución normal (sin red, sin LLM, sin telemetría).
- Ningún agente aprueba decisiones de negocio en nombre del usuario.
- **Flujo de equipo real con PRs:** todo trabajo nuevo o corrección se desarrolla en una rama dedicada (`feat/...`, `fix/...`), se somete a revisión adversarial y CI, se abre Pull Request hacia `main` y solo se fusiona tras verificar todos los controles.
- **Puerta de calidad obligatoria antes de avanzar de hito/versión:** no se avanza a la siguiente fase ni se cierra un corte (ej. `0.2.0` → `0.2.1`) mientras queden hallazgos **CRÍTICOS**, **ALTOS** o **MEDIOS** sin corregir y sin test de regresión.
- **Bucle continuo de auto-revisión adversarial ciega:** iterar sin parar (corregir → añadir tests de regresión → `blood check && blood lint && blood test` → hacerse una revisión adversarial ciega a sí mismo) hasta no encontrar más fallos críticos, altos ni medios. Tras esas iteraciones propias limpias, esperar/ejecutar la revisión adversarial ciega del modelo externo que indique el usuario antes de fusionar el PR a `main`.
- **Punto de traspaso activo:** consultar `docs/HANDOFF.md` y `docs/progress/current.json` al retomar sesión.
