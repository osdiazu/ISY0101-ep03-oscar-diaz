# Bocetos de diseño — capa de observabilidad y dashboard (EP3)

## 1. Arquitectura de observabilidad

```mermaid
flowchart LR
    subgraph Agente["Agente LangGraph (EP2)"]
        S[AgenteCasos.procesar<br/>span raíz: sesion] --> N1[ingreso]
        N1 --> N2[recuperar_contexto] --> N3[planificar] --> N4[ejecutar] --> N5[evaluar]
        N5 -->|continuar| N4
        N5 -->|replanificar| N3
        N5 -->|cerrar| N6[cierre]
        N4 --> T[(herramientas<br/>span por invocación)]
    end
    S & N1 & N2 & N3 & N4 & N5 & N6 & T -->|spans + logs| TZ[Trazador<br/>sanitiza PII, lotes,<br/>memoria muestreada]
    TZ --> J1[trazas.jsonl]
    TZ --> J2[eventos.jsonl]
    C[Campaña con variabilidad<br/>7 perturbaciones × 2 formularios × 3 fallas] --> S
    C --> R[resultados.jsonl<br/>esperado vs observado]
    J1 & J2 & R --> M[metricas.py<br/>precisión · consistencia · errores<br/>latencia · recursos]
    J1 & J2 & R --> A[analisis.py<br/>hallazgos F1–F6]
    M & A & E[escalabilidad.py] --> D[dashboard/index.html]
```

## 2. Boceto del dashboard (wireframe)

```
+--------------------------------------------------------------------------------------+
| Observabilidad del agente CESFAM                                                     |
| [EP2 antes | EP3 después]  [Ajuste | Validación]  [Escenario ▾]  [Perturbación ▾]    |
|--------------------------------------------------------------------------------------|
| Resumen | Precisión y consistencia | Errores y privacidad | Latencia y recursos | Trazas |
|--------------------------------------------------------------------------------------|
| [Exactitud] [Consistencia] [Fallas persistentes] [Fugas PII] [p95] [1ª sesión]        |
|  100%  ↑      100%            100% ↑               0%           114ms   0.13 s ↓     |
|                                                                                      |
| +--------------- Antes / después (barras) ----------+ +---- Hallazgos F1–F6 ------+ |
| |  ▇▇ ▇▇  ▇▇ ▇▇  ▇▇ ▇▇  ▂▂ ▇▇  ▂▂ ▇▇  ▂▂ ▇▇           | | F1 ● Resuelto              | |
| |  exact cons trans pers  PII  RAG                   | | F3 ● Media ...             | |
| +----------------------------------------------------+ +----------------------------+ |
|                                                                                      |
| Trazas: cascada  sesion ███████████████████████████████████████                     |
|                    ingreso ▏                                                         |
|                    ejecutar  ▇  R1 registrar_caso ▌ (error, rojo)                    |
|                    ...                                                               |
+--------------------------------------------------------------------------------------+
```

Criterios de diseño:

- **Una pregunta por gráfico** y el título dice cuál. EP2 siempre naranjo, EP3 siempre azul
  (el color sigue a la versión, nunca al ranking).
- **Barras para comparar**, histograma logarítmico para latencia (la cola importa más que la media),
  mapa de calor de un tono para exactitud perturbación × formulario, líneas log-log para escalabilidad,
  cascada para trazas.
- **Accesibilidad:** leyenda en todo gráfico con dos series, tooltips por marca, botón "Tabla" en cada
  gráfico, estados con icono + texto (no solo color), modo oscuro.
- **Sin dependencias:** HTML + SVG + JS en un archivo; abre sin internet.

## 3. Capturas del dashboard

`docs/capturas/01_resumen.png` … `07_latencia_ep2.png` (generadas con Playwright sobre `dashboard/index.html`).
