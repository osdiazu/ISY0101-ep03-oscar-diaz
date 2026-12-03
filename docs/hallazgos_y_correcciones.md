# Hallazgos del análisis de registros y correcciones aplicadas (EP3)

Fuente de todas las cifras: `evidencias/observabilidad/<corrida>/metricas.json` y `analisis.json`.
Corridas: `ep2` y `ep3` usan el **conjunto de ajuste** (semilla 7); `ep2_validacion` y
`ep3_validacion` usan el **conjunto de validación** (semilla 2026, paráfrasis, formatos de PII y
relato nuevos, nunca usados para corregir). Cada corrida = 44 réplicas × 7 escenarios = 440 sesiones.

## Ciclo de trabajo

1. Instrumentar el agente de la EP2 sin cambiar su lógica (perfil `ep2`).
2. Ejecutar la campaña con variabilidad y analizar `trazas.jsonl`, `eventos.jsonl`, `resultados.jsonl`.
3. Corregir cada hallazgo detrás de un interruptor (`src/perfil.py`, códigos C1–C7).
4. Reejecutar **las mismas entradas** con el perfil `ep3` (antes/después comparable).
5. Validar en un conjunto no visto para medir generalización y no sobreajuste.

## Hallazgos (perfil EP2, conjunto de ajuste)

| Id | Hallazgo | Evidencia en los registros | Causa raíz |
|---|---|---|---|
| H1 | **Fallos silenciosos**: con una herramienta caída el caso se declara "respondido" | 86 de 129 sesiones con `herramienta_no_disponible` cierran sin estado `escalado`; manejo correcto de fallas persistentes 34,8 % | El replan omitía solo dependientes **directos**; un `actualizar_estado_caso` posterior sobrescribía `escalado`. Si la caída era `crear_tarea`, la propia escalación fallaba |
| H2 | **Reintentos off-by-one** | Trazas de E7 con 2 fallas: el span `registrar_caso` aparece 2 veces y luego el evento `herramienta_no_disponible` | `reint < max_reintentos` permitía 1 reintento cuando la configuración y la documentación dicen 2 |
| H3 | **Fuga de nombres** en estado, documentos y memoria | 54/80 casos con PII sembrada filtran nombres (texto en MAYÚSCULAS, minúsculas de chat, "soy…", "me llamo…") | El regex exigía nombres capitalizados tras un tratamiento ("paciente", "sra.") |
| H4 | **El relato accesorio rompe la abstención del RAG** | E4 (estacionamiento, sin respaldo) termina "respondido" con PII o relato largo; preguntas trampa del set dorado con PII: abstención 1/3 | El *gate* de confianza usa el BM25 máximo absoluto: palabras irrelevantes ("correo", "teléfono", "sala") lo inflan |
| H5 | **Vocabulario ciudadano no reconocido** | E7 paráfrasis ("trasladarme de consultorio, qué papeles") → `sin_respaldo`; E5 paráfrasis sin formulario ("faltó a sus controles") → clasificado como consulta | Reglas léxicas y router con el vocabulario de los protocolos, no el del usuario |
| H6 | **Memoria contaminada por texto común** | E3 con PII o relato largo recupera la lección GES del E1 y agrega una verificación FCIP innecesaria (`dato_faltante`). Similitud E3–E1: 0,26 → 0,93 solo por el relato compartido | Se indexaba el texto completo; el *boilerplate* domina los n-gramas |
| H7 | **Arranque en frío y consultas repetidas** | 1ª sesión 3.818 ms vs p50 82,6 ms; `buscar_normativa` = 36 % del tiempo de herramientas con consultas de plantilla idénticas; `recuperar_contexto` máx. 3,4 s | El índice RAG y las dependencias se cargan en la primera consulta; sin caché; búsqueda en memoria fila a fila (O(N) con JSON por fila: 547 ms con 20.000 casos) |
| H8 | **La observabilidad cuesta** | 13 sesiones: 480 ms sin trazas vs 755 ms con trazas (+57 %) | `tracemalloc` en cada sesión y escritura a disco por cada span |

## Correcciones (perfil EP3)

| Código | Corrección | Archivo |
|---|---|---|
| C1 | Omisión **transitiva** de dependientes, cierre automático omitido, escalamiento "pegajoso" (solo una persona lo cierra), canal `notificar_contingencia` independiente del sistema OIRS, reintentos = `max_reintentos` | `planificador.py`, `grafo.py`, `herramientas.py` |
| C2 | Anonimización de nombres en cualquier capitalización y con autoidentificación; una palabra solo es nombre si no está en el vocabulario del corpus institucional | `guardrails.py` |
| C3 | Consulta **focalizada** al RAG: sin autoidentificación ni marcas de PII; si el relato es largo, solo las oraciones interrogativas | `guardrails.focalizar`, `agent.py` |
| C4 | Sinónimos de **intención** en el router (traslado → cambio de CESFAM, papeles → documentos, poder notarial → mandato) y patrones ciudadanos en el clasificador | `agent.py`, `planificador.py` |
| C5 | La memoria indexa el **núcleo** del caso (200 caracteres focalizados) y una lección solo modifica el plan con similitud ≥ 0,45 | `grafo.py`, `planificador.py`, `config_agente.py` |
| C6 | Precalentamiento al iniciar, caché de `buscar_normativa`, búsqueda vectorizada en memoria (matriz en RAM) | `grafo.py`, `herramientas.py`, `memoria.py` |
| C7 | Exportador de trazas por lotes y perfilado de memoria muestreado (1 de cada 10 sesiones) | `trazador.py` |

## Una regresión detectada por la propia observabilidad

La primera versión de C4 incluía el sinónimo "consultorio → CESFAM". La segunda campaña mostró que
E4 parafraseado ("dónde dejar el auto en el consultorio") pasaba a "respondido" con evidencia de
urgencias: el término agregado elevaba el BM25 sobre el umbral (`iteraciones/ep3_iteracion1_metricas.json`,
exactitud 95,9 %). Se eliminó el sinónimo de lugar y se mantuvieron solo sinónimos de intención.
En la misma iteración las trazas de E2 mostraron que un evento de una sesión posterior
("antecedentes recibidos") devolvía el caso a `abierto`, y se agregó el escalamiento pegajoso.

## Resultado antes / después

| Métrica | EP2 ajuste | EP3 ajuste | EP2 validación | EP3 validación |
|---|---|---|---|---|
| Exactitud de la decisión | 88,8 % | 100 % | 89,8 % | 98,0 % |
| Consistencia entre variantes | 88,8 % | 100 % | 89,8 % | 98,0 % |
| Repetibilidad (3 corridas idénticas) | 100 % | 100 % | 100 % | 100 % |
| Falla transitoria bien manejada | 88,5 % | 100 % | 91,4 % | 100 % |
| Falla persistente bien manejada | 34,8 % | 100 % | 28,6 % | 100 % |
| Casos con fuga de PII (de 80) | 54 | 0 | 61 | 24 |
| PII en trazas y logs | 0 | 0 | 0 | 0 |
| Abstención del RAG en trampas con PII | 1/3 | 3/3 | 1/3 | 3/3 |
| Latencia p50 / p95 por sesión | 82,6 / 148,7 ms | 52,6 / 121,2 ms | 81,9 / 151,2 ms | 54,1 / 118,0 ms |
| Primera sesión del proceso | 3.818 ms | 130 ms | 3.774 ms | 135 ms |
| CPU por sesión (p50) | 42,1 ms | 15,5 ms | 43,4 ms | 16,1 ms |

Escalabilidad (`escalabilidad.json`): búsqueda en memoria con 20.000 casos 547 ms → 86 ms; costo de
la observabilidad +57 % → +8 % (la medición varía entre corridas; en otra ejecución dio +18 %).

## Límites que quedan (validación)

- **Teléfono fijo con espacios** ("22 345 6789"): 23 de los 24 casos con fuga en validación. El
  regex no cubre el formato de 9 dígitos de red fija. No se corrigió después de la validación para
  no contaminarla; queda como recomendación R1.
- **Typos sobre la palabra clave**: "me grto y me huimllo" (E3) pierde la bandera de trato y no
  escala; "ficcha clinica" sin formulario (E2) se clasifica como consulta. 2 de 98 casos cambian la
  decisión, y en 1 caso un typo cerca del disparador deja pasar un nombre. Las reglas léxicas no
  toleran errores en la palabra clave → recomendación R2.
- El 100 % del conjunto de ajuste no es la cifra a reportar como desempeño esperado: las
  correcciones se diseñaron mirando esos casos. La cifra honesta es la de validación (98 %).
