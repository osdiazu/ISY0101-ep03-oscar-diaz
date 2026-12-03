# Seguridad, privacidad y uso responsable en producción (IL3.3)

El agente procesa reclamos y solicitudes de ciudadanos de un CESFAM: datos personales y, en
muchos casos, **datos sensibles de salud**. Esta sección explica cómo la solución, incluida la capa
de observabilidad, cumple el marco normativo chileno y qué falta para un despliegue real.

## Marco normativo aplicado

| Norma | Qué exige | Cómo lo aborda la solución |
|---|---|---|
| Ley 19.628 (rige hoy) | Tratamiento de datos personales con finalidad y reserva | Los registros guardan solo lo necesario para operar y auditar |
| Ley 21.719 (publicada el 13-12-2024; la Ley 21.855, publicada el 23-11-2026, postergó su vigencia al 15-10-2027) | Licitud, finalidad, **minimización**, proporcionalidad, seguridad, responsabilidad proactiva; datos de salud como categoría sensible; derechos ARCOP | Minimización en trazas (solo largos, conteos y etiquetas), anonimización antes de persistir, retención acotada, registro de actividades vía trazas |
| Ley 20.584 (derechos y deberes de los pacientes) | Reserva de la ficha clínica; acceso solo a titular, representante o tercero con mandato | La herramienta `verificar_requisitos_ficha` (EP2) exige mandato; la EP3 asegura que ni el nombre del titular ni del tercero queden en memoria o en logs |
| Ley 19.966 (GES) | Plazos de garantía de oportunidad y constancia FCIP | Las trazas permiten auditar qué verificación de plazos hizo el agente en cada caso |

La solución se diseña desde ya conforme a la Ley 21.719: entrará en vigencia durante la vida útil
del sistema y sus principios (minimización, seguridad, responsabilidad proactiva) son buena práctica hoy.

## Privacidad por diseño en la observabilidad

1. **Las trazas no contienen el texto del ciudadano.** Cada span registra largo del texto, campos
   del formulario (nombres de campo, no valores), conteo de PII detectada, estado y tiempos.
2. **Defensa en profundidad.** Todo atributo de texto pasa por `guardrails.anonimizar` antes de
   escribirse (`trazador._sanitizar`). Prueba automática: `test_trazas_y_logs_no_contienen_pii`.
3. **Medición continua de fugas.** La campaña siembra PII y la busca en estado, documentos,
   memoria y trazas. Resultado EP3: 0 fugas en trazas en las cuatro corridas; 0/80 casos con fuga en
   el conjunto de ajuste y 24/80 en validación (formato de teléfono fijo no cubierto, ver R1).
4. **Memoria de largo plazo sobre el núcleo anonimizado** (C2 + C5): no guarda nombres ni relato
   accesorio, y no conserva autoidentificaciones.
5. **Rotación de logs** a 50 MB y directorio configurable (`CESFAM_OBS_DIR`), para aplicar una
   política de retención (propuesta: 90 días en caliente, luego agregados sin identificadores).
6. **El folio es un identificador interno**, no un dato del paciente; permite auditar sin exponer.

## Uso responsable y supervisión humana

- **Ninguna falla termina en un "respondido" silencioso** (C1). Si una herramienta del sistema OIRS
  no responde, el caso queda `escalado`, se crea una tarea a la Jefatura OIRS y se emite una alerta
  por un canal independiente. Solo una persona puede sacar un caso de `escalado`.
- **Abstención antes que alucinación** (C3). Si la evidencia no responde la pregunta, el agente se
  abstiene y deriva. La EP3 corrigió el caso en que un relato con datos personales hacía que el
  agente respondiera preguntas sin respaldo.
- **Las respuestas son borradores para firma de jefatura**, no comunicaciones automáticas.
- **Decisiones explicables:** cada cambio de plan queda en la bitácora y en la traza
  (evento → replanificación → herramienta), lo que permite responder un reclamo ante la
  Superintendencia de Salud con el detalle de lo que hizo el agente.
- **Equidad ante la forma de escribir.** La campaña mide si el agente decide distinto según cómo
  escribe la persona (mayúsculas, chat, typos, relato largo). EP2 trataba peor a quien escribía un
  relato largo o se identificaba (71 % de exactitud); EP3 llega a 100 % en ajuste y 98 % en validación.

## Pendiente para un entorno productivo

- Evaluación de impacto en protección de datos (EIPD) antes de pasar a producción.
- Control de acceso por rol al dashboard y a `evidencias/` (en el repositorio académico los datos son sintéticos).
- Cifrado en reposo de `runtime/` (checkpoints y memoria) y del destino de las trazas.
- Detector de PII basado en NER entrenado en español de Chile (R1) y prueba de fugas en el pipeline de CI.
- Con el LLM real (modo API), acuerdo de tratamiento de datos con el proveedor y envío solo de texto anonimizado (ya implementado en la EP1).
