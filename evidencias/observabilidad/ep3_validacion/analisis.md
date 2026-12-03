# Analisis de registros — ep3_validacion

## F1 · Fallos silenciosos tras falla persistente  (severidad: ok)

- **Valor:** 0/114 sesiones con herramienta caida cierran sin escalar
- **Detalle:** `{}`

## F2 · Errores de herramientas (inyectados) y alertas emitidas  (severidad: media)

- **Valor:** 390 spans con error; 86 alertas de contingencia
- **Detalle:** `{"por_herramienta": {"registrar_caso": 131, "actualizar_estado_caso": 106, "crear_tarea": 87, "redactar_documento": 66}, "logs_error": {"registrar_caso": 153, "actualizar_estado_caso": 133, "crear_tarea": 111, "redactar_documento": 79}}`

## F3 · Cuellos de botella de latencia  (severidad: media)

- **Valor:** 0 sesiones > 10x mediana (54.1 ms); max 249 ms
- **Detalle:** `{"aporte_tiempo": {"nodo:ejecutar": 0.208, "herramienta:actualizar_estado_caso": 0.068, "nodo:cierre": 0.059, "herramienta:buscar_normativa": 0.036, "herramienta:registrar_caso": 0.031, "herramienta:redactar_documento": 0.026}, "atipicos": [], "cache_normativa": {"miss": 307, "hit": 126}}`

## F4 · Decisiones que cambian con la redaccion de la entrada  (severidad: alta)

- **Valor:** 2 variantes discrepan de la referencia
- **Detalle:** `{"campos": {"prioridad": 1, "eventos": 2, "tipo": 1, "estados": 1, "plazo": 1}, "casos": ["E3/typos/con: prioridad, eventos", "E2/typos/sin: tipo, estados, plazo, eventos"]}`

## F5 · PII que sobrevive a la anonimizacion  (severidad: alta)

- **Valor:** 24 casos con fuga
- **Detalle:** `{"formatos": {"22 345 6789": 44, "maria gonzalez soto": 3}}`

## F6 · Abstencion del RAG por tipo de entrada  (severidad: info)

- **Valor:** tasa de abstencion por perturbacion
- **Detalle:** `{"original": 0.143, "parafrasis": 0.143, "typos": 0.171, "informal": 0.143, "mayusculas": 0.143, "pii_extra": 0.143, "largo": 0.143}`
