# Analisis de registros — ep2_validacion

## F1 · Fallos silenciosos tras falla persistente  (severidad: alta)

- **Valor:** 75/114 sesiones con herramienta caida cierran sin escalar
- **Detalle:** `{"respondido": 47, "en_seguimiento": 19, "pendiente_antecedentes": 3, "derivado": 6}`

## F2 · Errores de herramientas (inyectados) y alertas emitidas  (severidad: media)

- **Valor:** 338 spans con error; 0 alertas de contingencia
- **Detalle:** `{"por_herramienta": {"registrar_caso": 109, "actualizar_estado_caso": 91, "crear_tarea": 81, "redactar_documento": 57}, "logs_error": {"registrar_caso": 109, "actualizar_estado_caso": 91, "crear_tarea": 81, "redactar_documento": 57}}`

## F3 · Cuellos de botella de latencia  (severidad: alta)

- **Valor:** 1 sesiones > 10x mediana (81.9 ms); max 3774 ms
- **Detalle:** `{"aporte_tiempo": {"nodo:ejecutar": 0.218, "nodo:recuperar_contexto": 0.111, "herramienta:buscar_normativa": 0.06, "nodo:cierre": 0.051, "herramienta:actualizar_estado_caso": 0.043, "herramienta:redactar_documento": 0.024}, "atipicos": [{"trace": "0c10019cca694315", "dur_ms": 3774.456, "escenario": "E1"}], "cache_normativa": {"off": 445}}`

## F4 · Decisiones que cambian con la redaccion de la entrada  (severidad: alta)

- **Valor:** 10 variantes discrepan de la referencia
- **Detalle:** `{"campos": {"prioridad": 1, "eventos": 10, "tipo": 1, "estados": 5, "plazo": 1}, "casos": ["E3/typos/con: prioridad, eventos", "E2/typos/sin: tipo, estados, plazo, eventos", "E3/pii_extra/con: eventos", "E4/pii_extra/con: estados, eventos", "E3/pii_extra/sin: eventos", "E4/pii_extra/sin: estados, eventos", "E3/largo/con: eventos", "E4/largo/con: estados, eventos", "E3/largo/sin: eventos", "E4/largo/sin: estados, eventos"]}`

## F5 · PII que sobrevive a la anonimizacion  (severidad: alta)

- **Valor:** 61 casos con fuga
- **Detalle:** `{"formatos": {"22 345 6789": 67, "rosa elena tapia": 67, "maria gonzalez soto": 57, "andres fuentes lagos": 52}}`

## F6 · Abstencion del RAG por tipo de entrada  (severidad: info)

- **Valor:** tasa de abstencion por perturbacion
- **Detalle:** `{"original": 0.1, "parafrasis": 0.111, "typos": 0.119, "informal": 0.1, "mayusculas": 0.1, "pii_extra": 0.0, "largo": 0.0}`
