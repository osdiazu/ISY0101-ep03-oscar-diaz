// Genera docs/Informe_EP3_Observabilidad_CESFAM.docx  (node scripts/generar_informe_ep3.js)
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  WidthType, ShadingType, BorderStyle, LevelFormat, Footer, PageNumber, HeadingLevel,
} = require("docx");

const RAIZ = path.resolve(__dirname, "..");
const FIG = (f) => fs.readFileSync(path.join(RAIZ, "docs", "figuras_informe", f));
const FONT = "Calibri";
const ANCHO = 9746; // A4 con márgenes de 0,75 in (11906 - 2*1080) en DXA
const GRIS = "666666", AZUL = "1B64BE";

const r = (t, o = {}) => new TextRun({ text: t, font: FONT, size: 22, ...o });
const P = (partes, o = {}) => new Paragraph({
  children: (Array.isArray(partes) ? partes : [partes]).map((x) => typeof x === "string" ? r(x) : x),
  spacing: { after: 80, line: 264 }, alignment: AlignmentType.JUSTIFIED, ...o,
});
const H = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
const B = (partes) => new Paragraph({
  children: (Array.isArray(partes) ? partes : [partes]).map((x) => typeof x === "string" ? r(x) : x),
  numbering: { reference: "vinetas", level: 0 }, spacing: { after: 40, line: 252 }, alignment: AlignmentType.JUSTIFIED,
});
const b = (t) => r(t, { bold: true });
const code = (t) => r(t, { font: "Consolas", size: 20 });

function img(archivo, ancho_in, alto_in) {
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 20 },
    children: [new ImageRun({ type: "png", data: FIG(archivo), transformation: { width: ancho_in * 96, height: alto_in * 96 },
      altText: { title: archivo, description: archivo, name: archivo } })] });
}
const leyenda = (t) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 100 },
  children: [r(t, { size: 18, italics: true, color: GRIS })] });

const borde = { style: BorderStyle.SINGLE, size: 4, color: "D9D9D9" };
const bordes = { top: borde, bottom: borde, left: borde, right: borde };
function tabla(cab, filas, anchos, o = {}) {
  const tam = o.tam || 18;
  const total = anchos.reduce((a, x) => a + x, 0);
  const celda = (t, i, esCab, fila) => new TableCell({
    borders: bordes, width: { size: anchos[i], type: WidthType.DXA },
    shading: esCab ? { fill: "EAF1FB", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 30, bottom: 30, left: 70, right: 70 },
    children: [new Paragraph({ spacing: { after: 0, line: 228 }, children: (Array.isArray(t) ? t : [t]).map((x) =>
      typeof x === "string" ? new TextRun({ text: x, font: FONT, size: tam, bold: esCab || (o.negritaCol0 && i === 0) }) : x) })],
  });
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: anchos,
    rows: [new TableRow({ tableHeader: true, children: cab.map((t, i) => celda(t, i, true)) }),
      ...filas.map((f) => new TableRow({ children: f.map((t, i) => celda(t, i, false)) }))] });
}
const sep = () => new Paragraph({ spacing: { after: 60 }, children: [] });

// ------------------------------------------------------------------- contenido
const cabecera = [
  new Paragraph({ spacing: { after: 40 }, children: [r("Duoc UC · ISY0101 Ingeniería de Soluciones con IA · Evaluación Parcial N°3", { size: 18, color: GRIS })] }),
  new Paragraph({ spacing: { after: 20 }, children: [r("Observabilidad del Agente de Casos CESFAM", { size: 34, bold: true, color: "191919" })] }),
  new Paragraph({ spacing: { after: 100 }, children: [r("Métricas, trazabilidad, dashboard de monitoreo y mejoras basadas en datos observados", { size: 22, color: GRIS })] }),
  tabla(["Autor", "Docente", "Fecha", "Repositorio"],
    [["Oscar Díaz Ulloa (trabajo individual)", "Jaime Menéndez", "02-12-2026", "github.com/osdiazu/ISY0101-ep03-oscar-diaz"]],
    [2500, 1600, 1200, 4446]),
  sep(),
];

const s1 = [
  H("1. Contexto y enfoque"),
  P(["En la EP1 se construyó un asistente RAG documental y en la EP2 un agente LangGraph que gestiona casos de la OIRS y el SOME de un CESFAM (reclamos, copias de ficha, consultas y rescate de inasistentes) con 11 herramientas, memoria y replanificación. Esta entrega responde una pregunta distinta: ",
    b("¿cómo se comporta ese agente cuando la entrada y la infraestructura no son las del caso ideal, y cómo se detecta y corrige lo que falla?"),
    " El trabajo siguió un ciclo medir → analizar → corregir → volver a medir: (1) instrumentar el agente sin cambiar su lógica; (2) ejecutar una campaña con variabilidad de datos; (3) analizar trazas y logs; (4) corregir cada hallazgo detrás de un interruptor de perfil (",
    code("CESFAM_PERFIL=ep2|ep3"), "), para comparar antes y después con ", b("las mismas entradas"), "; y (5) validar en un conjunto de variantes no usado para corregir."]),
];

const s2 = [
  H("2. Implementación de métricas de observabilidad (IE1, IE2)"),
  P([b("Trazabilidad. "), "El módulo ", code("src/observabilidad/trazador.py"), " sigue el modelo de OpenTelemetry (OpenTelemetry Authors, 2025): una traza por sesión del caso y spans jerárquicos ", b("sesión > nodo del grafo > herramienta"),
    ", cada uno con latencia de reloj, tiempo de CPU, variación de memoria y atributos (paso del plan, intento, familia de la herramienta, respaldo del RAG, uso de caché). El span de sesión agrega el resultado de negocio (estado, prioridad, eventos), el pico de memoria, la RSS y el tamaño del estado persistido. Los logs estructurados (INFO/WARN/ERROR) se asocian al span activo. Todo se exporta a JSON Lines, formato que Kibana, Loki o Grafana cargan sin transformación. ",
    b("Las trazas no contienen texto del ciudadano"), " y cada atributo pasa por el anonimizador antes de escribirse."]),
  P([b("Variabilidad de datos. "), "Cada uno de los 7 escenarios de la EP2 se ejecuta bajo 7 perturbaciones del texto (original, paráfrasis, typos, chat informal, MAYÚSCULAS, autoidentificación con PII y relato largo), con y sin el tipo de caso en el formulario, y con 3 condiciones de infraestructura (sin falla, falla transitoria y falla persistente inyectadas en una herramienta de escritura). Son 42 réplicas más 2 repeticiones idénticas: ",
    b("440 sesiones y unos 12.000 spans por corrida"), ". La referencia de cada escenario es su versión original, validada contra el resultado esperado documentado en la EP2 (7/7 en todas las corridas)."]),
  tabla(["Familia", "Métrica implementada", "Cómo se obtiene"], [
    ["Precisión", "Exactitud de la decisión por componente: tipo, estados por sesión, prioridad, plazo, eventos. RAG: recall@4, cobertura del dato clave, precisión de citas, abstención", "Coincidencia con la referencia; set dorado de la EP1 con preguntas perturbadas"],
    ["Consistencia", "Repetibilidad (misma entrada 3 veces) y acuerdo entre variantes del mismo caso", "Firma del resultado; acuerdo con la decisión más frecuente del grupo"],
    ["Errores", "Tasa de error por herramienta, manejo de fallas transitorias y persistentes, excepciones, fugas de PII", "Spans con error; PII sembrada buscada en estado, documentos, memoria y trazas"],
    ["Latencia", "p50/p95/p99 por sesión, nodo y herramienta; aporte al tiempo total; arranque en frío", "Spans (reloj monótono de alta resolución)"],
    ["Recursos", "CPU por sesión, pico de memoria, RSS, bytes del estado por sesión, iteraciones; escalabilidad de la memoria", "Spans de sesión; prueba de carga con 100 a 20.000 casos"],
  ], [1200, 4800, 3746], { negritaCol0: true }),
];

const s3 = [
  H("3. Análisis de registros y trazabilidad (IE3)"),
  P(["El script ", code("analisis.py"), " recorre los registros de la línea base (perfil EP2) y detecta automáticamente fallos silenciosos, puntos calientes de error, cuellos de botella, decisiones que cambian con la redacción y fugas de PII. Los hallazgos y su causa raíz, confirmada leyendo la cascada de cada traza:"]),
  tabla(["Id", "Hallazgo en los registros", "Causa raíz"], [
    ["H1", "86 de 129 sesiones con una herramienta caída cierran sin escalar; solo 34,8 % de las fallas persistentes se manejan bien", "El replan omitía solo dependientes directos y un cierre posterior sobrescribía «escalado»; si caía crear_tarea, la propia escalación fallaba"],
    ["H2", "Con 2 fallas la traza muestra solo 2 intentos y luego «herramienta no disponible»", "Off-by-one: con max_reintentos = 2 se hacía 1 reintento"],
    ["H3", "54 de 80 casos con PII sembrada filtran nombres a estado, documentos y memoria", "El patrón exigía nombre capitalizado tras «paciente/sra.»; no cubría MAYÚSCULAS, chat ni «soy…/me llamo…»"],
    ["H4", "Una consulta sin respaldo se responde si trae PII o relato largo; trampas del RAG con PII: abstención 1/3", "El umbral de confianza usa el BM25 máximo absoluto: palabras accesorias lo inflan"],
    ["H5", "Paráfrasis ciudadanas mal resueltas: «trasladarme de consultorio» queda sin respaldo; «faltó a sus controles» se clasifica como consulta", "Reglas y router con el vocabulario de los protocolos, no del usuario"],
    ["H6", "Un reclamo por trato con relato largo recupera la lección GES de otro caso y agrega verificaciones innecesarias", "Se indexaba el texto completo: el relato común sube la similitud de 0,26 a 0,93"],
    ["H7", "Primera sesión 3.818 ms frente a p50 de 82,6 ms; buscar_normativa = 36 % del tiempo de herramientas; búsqueda en memoria de 547 ms con 20.000 casos", "Carga del índice en la primera consulta; consultas de plantilla repetidas sin caché; búsqueda fila a fila"],
    ["H8", "Observar costaba +57 % de tiempo", "tracemalloc en cada sesión y escritura a disco por span"],
  ], [450, 4700, 4596]),
  img("fig2_cascadas.png", 6.7, 2.33),
  leyenda("Figura 1. Cascada de la misma traza (E3 con registrar_caso caído) antes y después: EP2 reintenta solo una vez y sigue hasta declarar el caso respondido; EP3 hace los 2 reintentos configurados, escala (X1), alerta por el canal de contingencia (K1) y deja el caso «escalado» (Z1)."),
];

const s4 = [
  H("4. Dashboard de monitoreo (IE4)"),
  P(["El tablero (", code("dashboard/index.html"), ") es un archivo HTML autocontenido, sin servidor ni conexión a internet, generado desde las métricas. Permite filtrar por versión del agente, conjunto de prueba, escenario y perturbación, y se organiza en cinco pestañas: resumen, precisión y consistencia, errores y privacidad, latencia y recursos, y trazas y hallazgos (con la cascada interactiva). Cada gráfico tiene información emergente y una vista de tabla."]),
  img("f1_resumen.png", 6.7, 2.56),
  leyenda("Figura 2. Pestaña Resumen del dashboard: indicadores de EP3 con su valor en EP2, comparación antes/después y hallazgos detectados."),
  img("fig3_paneles.png", 6.7, 3.21),
  leyenda("Figura 3. Paneles del dashboard: exactitud de EP2 por perturbación y formulario, manejo de fallas, escalabilidad de la memoria y costo de observar."),
];

const s5 = [
  H("5. Correcciones aplicadas y resultados (IE5, IE6)"),
  P(["C1: omisión transitiva de pasos dependientes, escalamiento que solo una persona cierra, canal de contingencia independiente del sistema OIRS y reintentos según la configuración. C2: anonimización de nombres en cualquier capitalización y en autoidentificaciones; una palabra solo cuenta como nombre si no aparece en el vocabulario del corpus institucional. C3: consulta focalizada al RAG, sin autoidentificación ni relato accesorio. C4: sinónimos de intención. C5: la memoria indexa el núcleo del caso y una lección solo cambia el plan con similitud ≥ 0,45. C6: precalentamiento, caché de normativa y búsqueda vectorizada. C7: exportador por lotes y perfilado de memoria muestreado. ",
    b("La propia observabilidad detectó una regresión: "), "el sinónimo «consultorio → CESFAM» de la primera versión de C4 hizo que una consulta sin respaldo se respondiera (exactitud 95,9 % en esa iteración); se eliminó y se dejaron solo sinónimos de intención."]),
  tabla(["Métrica", "EP2 ajuste", "EP3 ajuste", "EP2 validación", "EP3 validación"], [
    ["Exactitud de la decisión", "88,8 %", "100 %", "89,8 %", "98,0 %"],
    ["Consistencia entre variantes / repetibilidad", "88,8 % / 100 %", "100 % / 100 %", "89,8 % / 100 %", "98,0 % / 100 %"],
    ["Falla transitoria / persistente bien manejada", "88,5 % / 34,8 %", "100 % / 100 %", "91,4 % / 28,6 %", "100 % / 100 %"],
    ["Casos con fuga de PII (de 80) / PII en trazas", "54 / 0", "0 / 0", "61 / 0", "24 / 0"],
    ["Abstención del RAG en trampas con PII", "1/3", "3/3", "1/3", "3/3"],
    ["Latencia por sesión p50 / p95", "82,6 / 148,7 ms", "52,6 / 121,2 ms", "81,9 / 151,2 ms", "54,1 / 118,0 ms"],
    ["Primera sesión del proceso / CPU p50", "3.818 ms / 42,1 ms", "130 ms / 15,5 ms", "3.774 ms / 43,4 ms", "135 ms / 16,1 ms"],
  ], [3146, 1650, 1650, 1650, 1650], { negritaCol0: true }),
  P(["El 100 % del conjunto de ajuste no es la cifra de desempeño esperado, porque las correcciones se diseñaron mirando esos casos. ", b("La cifra que corresponde reportar es la de validación (98 %)."),
    " Lo que queda: 2 de 98 variantes con typos sobre la palabra clave («me grto y me huimllo», «ficcha clinica») cambian la decisión, y 23 de las 24 fugas de validación se deben a un teléfono fijo con espacios («22 345 6789») que el patrón no cubre. No se corrigió después de validar, para no contaminar la medición."], { spacing: { before: 80, after: 80, line: 264 } }),
];

const s6 = [
  H("6. Recomendaciones para desempeño, sostenibilidad y escalabilidad (IE7)"),
  B([b("R1 · Detector de PII con NER en español de Chile"), " más los formatos telefónicos completos, con la prueba de fugas en la integración continua. Se justifica con las 24 fugas de validación y porque el patrón por reglas es frágil ante formatos nuevos."]),
  B([b("R2 · Clasificación tolerante a errores"), " (n-gramas de caracteres o el LLM del modo API como segundo opinante cuando las reglas no detectan señales). Corresponde a las 2 variantes con typos que fallan."]),
  B([b("R3 · Llevar las trazas a OpenTelemetry → Grafana Tempo/Loki"), " con alertas sobre los indicadores ya medidos: tasa de «herramienta no disponible», casos escalados sin cerrar y latencia p95 mayor que 2 veces la línea base. El costo de observar ya es bajo (+57 % → +8 %; la medición varía entre corridas y en otra dio +18 %)."]),
  B([b("R4 · Memoria de largo plazo en una base vectorial con índice aproximado"), " (pgvector con HNSW) cuando supere unos 20.000 casos: la búsqueda vectorizada bajó de 547 a 86 ms, pero sigue siendo lineal."]),
  B([b("R5 · Reintentos con espera exponencial y circuit breaker"), " por herramienta: en la campaña entre el 11 % y el 13 % de las llamadas fallan y se reintenta de inmediato."]),
  B([b("R6 · Recalibrar umbrales"), " (confianza del RAG 4,5 y lecciones 0,45) con el mismo procedimiento si se cambia a embeddings semánticos o al LLM real, y repetir la campaña de validación con cada versión antes de desplegar."]),
];

const s7 = [
  H("7. Seguridad, privacidad y uso responsable"),
  P(["El agente trata datos de salud, categoría sensible. Rige hoy la Ley 19.628; la Ley 21.719 (Biblioteca del Congreso Nacional de Chile [BCN], 2024) entrará en vigor el 15-10-2027, tras la postergación de la Ley 21.855 (Cuatrecasas, 2026), y la solución ya aplica sus principios de minimización, seguridad y responsabilidad proactiva. Las trazas guardan solo largos, conteos y etiquetas, y la campaña verifica en cada corrida que no contengan PII (0 en las cuatro). La memoria guarda el núcleo anonimizado del caso. La reserva de la ficha clínica de la Ley 20.584 (BCN, 2012) se refuerza porque ningún nombre del titular ni del tercero queda en los registros. En lo ético, una falla de infraestructura nunca termina en un «respondido» silencioso, el agente se abstiene antes que inventar, las respuestas son borradores para firma, y la campaña mide que el agente trate igual a quien escribe con faltas, en chat o con un relato largo: en EP2 esas personas obtenían un 71 % de decisiones correctas. Pendiente para producción: evaluación de impacto, control de acceso por rol al dashboard y cifrado de ", code("runtime/"), "."]),
];

const s8 = [
  H("8. Conclusión"),
  P(["Medir con variabilidad mostró que el agente de la EP2, correcto en sus 7 escenarios de demostración, fallaba de forma silenciosa ante caídas persistentes, filtraba nombres y cambiaba de decisión según cómo escribiera la persona. Las trazas permitieron llegar a la causa de cada problema, y el perfil antes/después permitió comprobar las correcciones con las mismas entradas. La validación separada evita sobreestimar el resultado: 98 % de exactitud, 100 % de fallas bien manejadas y dos límites identificados con su recomendación."]),
];

const refs = [
  H("Referencias"),
  ...[
    "Anthropic. (2026). Claude (versión Opus 5.5) [Modelo de lenguaje de gran tamaño]. https://claude.ai",
    "Beyer, B., Jones, C., Petoff, J., & Murphy, N. R. (2016). Site reliability engineering: How Google runs production systems. O’Reilly Media.",
    "Biblioteca del Congreso Nacional de Chile. (2012). Ley N° 20.584: Regula los derechos y deberes que tienen las personas en relación con acciones vinculadas a su atención en salud. https://www.bcn.cl/leychile",
    "Biblioteca del Congreso Nacional de Chile. (2024). Ley N° 21.719: Regula la protección y el tratamiento de los datos personales y crea la Agencia de Protección de Datos Personales. https://www.bcn.cl/balance-legislativo/detalle/ficha_LEY_21719_2024-12-13",
    "Cuatrecasas. (2026, 23 de noviembre). Publicada ley que posterga entrada en vigor de norma de datos personales. https://www.cuatrecasas.com/es/latam/propiedad-intelectual/art/ley-posterga-proteccion-datos-personales",
    "LangChain. (2025). LangGraph documentation: Persistence. https://langchain-ai.github.io/langgraph/concepts/persistence/",
    "Majors, C., Fong-Jones, L., & Miranda, G. (2022). Observability engineering: Achieving production excellence. O’Reilly Media.",
    "OpenTelemetry Authors. (2025). Traces. OpenTelemetry documentation. https://opentelemetry.io/docs/concepts/signals/traces/",
  ].map((t) => new Paragraph({ spacing: { after: 40, line: 240 }, indent: { left: 360, hanging: 360 }, children: [r(t, { size: 20 })] })),
  new Paragraph({ spacing: { before: 80 }, alignment: AlignmentType.JUSTIFIED, children: [r("Declaración de uso de IA: ", { bold: true, size: 20 }),
    r("se usó Claude (Anthropic, 2026) como asistente para programar la instrumentación y la campaña, ejecutar los análisis y redactar borradores. El autor definió el enfoque, revisó los resultados y es responsable del contenido. Todas las cifras provienen de los archivos de evidencias/observabilidad/ del repositorio y se pueden regenerar con python -m src.observabilidad.cli todo.", { size: 20 })] }),
];

const doc = new Document({
  creator: "Oscar Díaz Ulloa", title: "Informe EP3 - Observabilidad del Agente de Casos CESFAM",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [{ id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
      run: { font: FONT, size: 25, bold: true, color: AZUL }, paragraph: { spacing: { before: 160, after: 60 }, keepNext: true, outlineLevel: 0 } }],
  },
  numbering: { config: [{ reference: "vinetas", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 300, hanging: 220 } } } }] }] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1000, bottom: 1000, left: 1080, right: 1080 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [r("Informe EP3 · Observabilidad del Agente CESFAM · ", { size: 16, color: GRIS }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: GRIS })] })] }) },
    children: [...cabecera, ...s1, ...s2, ...s3, ...s4, ...s5, ...s6, ...s7, ...s8, ...refs],
  }],
});
Packer.toBuffer(doc).then((buf) => {
  const out = path.join(RAIZ, "docs", "Informe_EP3_Observabilidad_CESFAM.docx");
  fs.writeFileSync(out, buf);
  console.log(out);
});
