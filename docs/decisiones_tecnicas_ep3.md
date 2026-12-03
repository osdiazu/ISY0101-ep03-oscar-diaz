# Decisiones técnicas de la EP3 (observabilidad)

**D1 · Modelo de trazas inspirado en OpenTelemetry, exportado a JSON Lines.**
Una traza por sesión, spans `sesion > nodo > herramienta`, logs con nivel asociados al span activo.
JSONL porque se analiza con Python, se versiona y se carga en Kibana/Loki/Grafana sin
transformación. *Costo:* no hay colector OTLP. *Evolución:* reemplazar el exportador por el SDK de
OpenTelemetry y enviar a Grafana Tempo o Jaeger sin tocar la instrumentación.

**D2 · Instrumentar sin cambiar la lógica del agente.** Los nodos se envuelven con
`instrumentar_nodo` al ensamblar el grafo y la herramienta se mide dentro de `nodo_ejecutar`.
Así la línea base EP2 medida es exactamente el agente entregado en la EP2.

**D3 · Perfiles `ep2` / `ep3` en el mismo código.** Cada corrección consulta `perfil.corrige("Cn")`.
Permite un antes/después con **las mismas entradas** y que el docente lo reproduzca
(`CESFAM_PERFIL=ep2`). *Costo:* algunas ramas condicionales; se documentan y se prueban en ambos perfiles.

**D4 · Referencia validada en vez de etiquetas manuales por variante.** La "verdad" de cada escenario
es la corrida original/con formulario/sin falla, que a su vez se valida contra el campo `esperado`
del escenario (7/7 en todas las corridas). La precisión es la coincidencia de tipo, estados por
sesión, prioridad, plazo y eventos clave con esa referencia.

**D5 · Conjunto de validación separado.** Las correcciones se diseñaron mirando el conjunto de
ajuste; el de validación (otra semilla, otras paráfrasis, otros formatos de PII y otro relato) mide
si generalizan. Es la cifra que se reporta como desempeño esperado.

**D6 · Dashboard HTML autocontenido en vez de Grafana/Streamlit.** La pauta acepta cualquier
herramienta. Un único `dashboard/index.html` sin servidor ni CDN se abre con doble clic, funciona
sin internet y no requiere instalar nada al evaluador. Tiene filtros, tooltips, tablas por gráfico y
la cascada de trazas. *Costo:* no se actualiza en vivo; se regenera con
`python -m src.observabilidad.cli dashboard`. *Evolución:* los mismos JSONL alimentan un tablero
Grafana con Loki en producción.

**D7 · Runtime compatible con LangGraph para entornos sin PyPI** (`src/compat`). Solo se activa si
`langgraph` no está instalado y queda registrado en cada traza (`runtime`). Reproduce de forma
idéntica las 7 evidencias de escenarios generadas en la EP2 con LangGraph real, y las 62 pruebas
pasan con ambos perfiles. Las cifras de latencia de este informe se midieron con el runtime
compatible; con LangGraph real el tiempo de orquestación cambia y conviene regenerarlas
(`python -m src.observabilidad.cli todo`).

**D8 · Perfilado de memoria muestreado.** `tracemalloc` explicaba la mayor parte del costo de observar
(+57 % → +15 % sin él). Se mide en 1 de cada 10 sesiones: suficiente para la tendencia, barato en producción.

**D9 · Escalamiento pegajoso.** Ningún evento automático (antecedentes recibidos, resultado de
llamada) saca un caso de `escalado` por falla. Se privilegia la seguridad del ciudadano sobre la
autonomía del agente.

**D10 · Truncar el núcleo del caso a 200 caracteres (C5)** es una heurística: separa la lección GES
legítima (similitud 0,75–0,83) del falso positivo por relato común (0,43 con umbral 0,45). Con
embeddings semánticos (sentence-transformers) y resumen por LLM el umbral debe recalibrarse con el
mismo procedimiento.
