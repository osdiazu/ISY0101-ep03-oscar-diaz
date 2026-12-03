# Analisis de registros — ep2

## F1 · Fallos silenciosos tras falla persistente  (severidad: alta)

- **Valor:** 86/129 sesiones con herramienta caida cierran sin escalar
- **Detalle:** `{"pendiente_antecedentes": 7, "respondido": 44, "en_seguimiento": 29, "derivado": 6}`

## F2 · Errores de herramientas (inyectados) y alertas emitidas  (severidad: media)

- **Valor:** 343 spans con error; 0 alertas de contingencia
- **Detalle:** `{"por_herramienta": {"registrar_caso": 104, "crear_tarea": 92, "actualizar_estado_caso": 76, "redactar_documento": 71}, "logs_error": {"registrar_caso": 104, "crear_tarea": 92, "actualizar_estado_caso": 76, "redactar_documento": 71}}`

## F3 · Cuellos de botella de latencia  (severidad: alta)

- **Valor:** 1 sesiones > 10x mediana (82.6 ms); max 3818 ms
- **Detalle:** `{"aporte_tiempo": {"nodo:ejecutar": 0.215, "nodo:recuperar_contexto": 0.114, "herramienta:buscar_normativa": 0.061, "nodo:cierre": 0.054, "herramienta:actualizar_estado_caso": 0.044, "herramienta:registrar_caso": 0.022}, "atipicos": [{"trace": "5d16540813954a8a", "dur_ms": 3818.076, "escenario": "E1"}], "cache_normativa": {"off": 446}}`

## F4 · Decisiones que cambian con la redaccion de la entrada  (severidad: alta)

- **Valor:** 11 variantes discrepan de la referencia
- **Detalle:** `{"campos": {"estados": 7, "eventos": 10, "tipo": 1, "prioridad": 1}, "casos": ["E7/parafrasis/con: estados, eventos", "E5/parafrasis/sin: tipo, estados, prioridad", "E7/parafrasis/sin: estados, eventos", "E3/pii_extra/con: eventos", "E4/pii_extra/con: estados, eventos", "E3/pii_extra/sin: eventos", "E4/pii_extra/sin: estados, eventos", "E3/largo/con: eventos", "E4/largo/con: estados, eventos", "E3/largo/sin: eventos", "E4/largo/sin: estados, eventos"]}`

## F5 · PII que sobrevive a la anonimizacion  (severidad: alta)

- **Valor:** 54 casos con fuga
- **Detalle:** `{"formatos": {"juana perez rojas": 43, "pedro soto diaz": 39, "maria gonzalez soto": 34, "carolina muñoz": 34}}`

## F6 · Abstencion del RAG por tipo de entrada  (severidad: info)

- **Valor:** tasa de abstencion por perturbacion
- **Detalle:** `{"original": 0.1, "parafrasis": 0.222, "typos": 0.1, "informal": 0.1, "mayusculas": 0.1, "pii_extra": 0.0, "largo": 0.0}`
