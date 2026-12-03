# Observabilidad del Agente de Casos CESFAM — métricas, trazas, dashboard y mejoras

Tercera parte del proyecto del curso **ISY0101 Ingeniería de Soluciones con IA (Duoc UC)**.
Sobre el agente LangGraph de la EP2, que gestiona reclamos, solicitudes de ficha, consultas y
rescates de inasistentes de un CESFAM, esta entrega:

1. **instrumenta** el agente con trazas jerárquicas (sesión > nodo > herramienta) y logs estructurados sin datos personales;
2. lo somete a una **campaña con variabilidad de datos** (paráfrasis, typos, chat informal, MAYÚSCULAS, PII, relatos largos, sin formulario y fallas inyectadas);
3. **mide** precisión, consistencia, frecuencia de errores, latencia y uso de recursos;
4. **analiza los registros** para encontrar puntos de falla y cuellos de botella;
5. **corrige** lo encontrado (C1–C7) y compara **antes/después con las mismas entradas**, más un **conjunto de validación no visto**;
6. lo muestra en un **dashboard interactivo** (`dashboard/index.html`).

> Evaluación Parcial N°3 · Autor: **Oscar Díaz Ulloa** (trabajo individual) · Docente: Jaime Menéndez
> Proyecto previo: [EP1 — RAG documental](https://github.com/osdiazu/ISY0101-ep01-oscar-diaz) ·
> [EP2 — agente LangGraph](https://github.com/osdiazu/ISY0101-ep02-oscar-diaz)

---

## 1. Resultados

Cada corrida: 44 réplicas × 7 escenarios = **440 sesiones** (~12.000 spans). *Ajuste* = variantes
usadas para diagnosticar; *validación* = otra semilla, otras paráfrasis y formatos de PII nunca vistos.

| Métrica | EP2 ajuste | **EP3 ajuste** | EP2 validación | **EP3 validación** |
|---|---|---|---|---|
| Exactitud de la decisión (tipo, estados, prioridad, plazo, eventos) | 88,8 % | **100 %** | 89,8 % | **98,0 %** |
| Consistencia entre variantes de un mismo caso | 88,8 % | **100 %** | 89,8 % | **98,0 %** |
| Repetibilidad (misma entrada 3 veces) | 100 % | 100 % | 100 % | 100 % |
| Falla transitoria bien manejada | 88,5 % | **100 %** | 91,4 % | **100 %** |
| Falla persistente bien manejada (escala, no declara éxito) | 34,8 % | **100 %** | 28,6 % | **100 %** |
| Casos con fuga de PII (de 80 con PII sembrada) | 54 | **0** | 61 | **24** |
| PII en trazas y logs | 0 | 0 | 0 | 0 |
| Latencia por sesión p50 / p95 | 82,6 / 148,7 ms | **52,6 / 121,2 ms** | 81,9 / 151,2 ms | **54,1 / 118,0 ms** |
| Primera sesión del proceso (arranque en frío) | 3.818 ms | **130 ms** | 3.774 ms | **135 ms** |
| Búsqueda en memoria con 20.000 casos (p50) | 547 ms | **86 ms** | | |
| Costo de la observabilidad (13 sesiones) | +57 % | **+8 %** | | |

Hallazgos, causas raíz, correcciones y límites que quedan: [`docs/hallazgos_y_correcciones.md`](docs/hallazgos_y_correcciones.md).
El 98 % de validación es la cifra honesta de desempeño esperado; las 2 fallas restantes son typos
sobre palabras clave y el residuo de PII es un formato de teléfono fijo no cubierto (R1, R2).

![Dashboard](docs/capturas/01_resumen.png)

---

## 2. Instalación

Requisitos: **Python 3.10+**. No requiere GPU ni clave de API.

```bash
git clone https://github.com/osdiazu/ISY0101-ep03-oscar-diaz
cd ISY0101-ep03-oscar-diaz
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`psutil` (RSS del proceso) es opcional. `playwright` solo se usa para regenerar las capturas.

> **Runtime compatible.** Si `langgraph`/`langchain-core` no están instalados (por ejemplo, en un
> entorno sin acceso a PyPI), `src/compat` registra un runtime mínimo con la misma semántica
> (`StateGraph`, reducers, checkpointer por `thread_id`, `@tool`). Con él se reproducen **idénticas**
> las 7 evidencias que la EP2 generó con LangGraph real. Cada traza registra cuál se usó
> (`attrs.runtime`). Las cifras de este README se midieron con el runtime compatible; con LangGraph
> instalado, `python -m src.observabilidad.cli todo` las regenera.

---

## 3. Cómo ejecutarlo

```bash
# Pruebas: 21 RAG (EP1) + 28 agente (EP2) + 13 observabilidad (EP3) = 62
python -m pytest tests/ -v
CESFAM_PERFIL=ep2 python -m pytest tests/ -q      # las mismas pruebas con el agente original

# Pipeline completo (~4 min): 4 campañas + métricas + análisis + escalabilidad + dashboard
python -m src.observabilidad.cli todo

# Partes por separado
python -m src.observabilidad.cli campana --perfil ep2 --conjunto ajuste      # línea base
python -m src.observabilidad.cli campana --perfil ep3 --conjunto validacion  # corregido, no visto
python -m src.observabilidad.cli analizar --dir evidencias/observabilidad/ep2
python -m src.observabilidad.cli traza --dir evidencias/observabilidad/ep3 --trace <trace_id>
python -m src.observabilidad.cli escalabilidad
python -m src.observabilidad.cli dashboard        # -> dashboard/index.html (abrir con doble clic)

# El agente de la EP2 sigue disponible (ahora instrumentado)
python -m src.agente.cli reiniciar && python -m src.agente.cli todos
```

Variables: `CESFAM_PERFIL=ep2|ep3` (agente antes/después, por defecto `ep3`),
`CESFAM_OBS=0` (apaga trazas), `CESFAM_OBS_DIR` (destino de trazas; por defecto `runtime/obs/`).

---

## 4. Qué se implementó (mapa a la pauta)

| Indicador | Dónde | Evidencia |
|---|---|---|
| **IE1** precisión, consistencia y errores con variabilidad | `src/observabilidad/variabilidad.py`, `campana.py`, `metricas.py` | `evidencias/observabilidad/*/metricas.json` |
| **IE2** latencia y uso de recursos | `trazador.py` (reloj, CPU, memoria, RSS, tamaño del estado), `escalabilidad.py` | pestaña *Latencia y recursos*, `escalabilidad.json` |
| **IE3** análisis de logs y trazas | `analisis.py` (hallazgos F1–F6, cascada de trazas) | `*/analisis.md`, pestaña *Trazas y hallazgos* |
| **IE4** dashboard | `dashboard.py` → `dashboard/index.html` | `docs/capturas/` |
| **IE5** informe técnico | `docs/Informe_EP3_Observabilidad_CESFAM.docx` | |
| **IE6–IE7** análisis crítico, mejora y escalabilidad | `docs/hallazgos_y_correcciones.md`, perfiles `ep2`/`ep3` (`src/perfil.py`) | antes/después + validación |
| **IE8** ética y privacidad | `docs/etica_privacidad.md`, C1–C2, sanitización de trazas | `test_trazas_y_logs_no_contienen_pii` |

### Métricas

| Familia | Métrica | Cómo se calcula |
|---|---|---|
| Precisión | exactitud por componente | coincidencia con la referencia validada (tipo, estados por sesión, prioridad, plazo, eventos) |
| Precisión (RAG) | recall@4, cobertura del dato clave, precisión de citas, abstención | set dorado de la EP1 con preguntas perturbadas |
| Consistencia | repetibilidad · acuerdo entre variantes | misma entrada 3 veces · acuerdo con la decisión modal del grupo escenario × formulario |
| Errores | tasa por herramienta · manejo de fallas · excepciones · fugas de PII | spans con error · criterio transitoria/persistente · PII sembrada buscada en estado, documentos, memoria y trazas |
| Latencia | p50/p95/p99 por sesión, nodo y herramienta; aporte al tiempo total; arranque en frío | spans |
| Recursos | CPU por sesión, pico de memoria, RSS, bytes del estado persistido por sesión, iteraciones | spans de sesión |

### Correcciones (`perfil.corrige("Cn")`)

C1 fallas persistentes y off-by-one de reintentos · C2 anonimización de nombres · C3 consulta focalizada
al RAG · C4 vocabulario ciudadano · C5 memoria sobre el núcleo del caso · C6 precalentamiento, caché y
búsqueda vectorizada · C7 exportador por lotes y memoria muestreada.

---

## 5. Estructura

```
src/
  observabilidad/      trazador · variabilidad · campana · metricas · analisis · escalabilidad · dashboard · cli
  perfil.py            interruptor ep2/ep3 y catálogo de correcciones C1–C7
  compat/              runtime compatible con LangGraph (solo si falta el paquete)
  agente/              agente LangGraph de la EP2 (instrumentado + correcciones)
  *.py                 RAG híbrido de la EP1
tests/                 test_rag_ep1 · test_agente_ep2 · test_observabilidad_ep3
escenarios/            7 escenarios E1–E7 de la EP2 (base de la campaña)
dashboard/index.html   tablero interactivo autocontenido
evidencias/
  observabilidad/      ep2 · ep3 · ep2_validacion · ep3_validacion (trazas, eventos, resultados, métricas, análisis)
                       escalabilidad.json · iteraciones/ (métricas de la 1a iteración de correcciones)
  salida_pruebas.txt
docs/
  Informe_EP3_Observabilidad_CESFAM.docx / .pdf   informe técnico (5 páginas)
  hallazgos_y_correcciones.md · decisiones_tecnicas_ep3.md · etica_privacidad.md · bocetos_observabilidad.md
  capturas/            capturas del dashboard
  ep2/, ep1/           documentación de las entregas anteriores
```

Los archivos `trazas.jsonl`, `eventos.jsonl` y `resultados.jsonl` de las evidencias se guardan comprimidos
(`.jsonl.gz`); las herramientas de análisis leen ambos formatos.

---

## 6. Uso de IA

Este trabajo se desarrolló con asistencia de Claude (Anthropic) para programación, análisis y redacción,
según la guía de citación de la Biblioteca Duoc UC. El diseño, la revisión de resultados y las decisiones
son del autor. Ver la sección de referencias del informe.
