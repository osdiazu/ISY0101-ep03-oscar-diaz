"""Analisis automatico de registros de ejecucion (IL3.2).

Lee `trazas.jsonl`, `eventos.jsonl` y `resultados.jsonl` de una campana y detecta:

  F1 fallos silenciosos      sesiones con `herramienta_no_disponible` que igual cierran el caso
  F2 puntos calientes        herramientas y escenarios con mas errores
  F3 cuellos de botella      spans que concentran el tiempo; atipicos > 10x la mediana
  F4 desacuerdos de decision variantes de un mismo caso que terminan distinto (y en que campo)
  F5 privacidad              PII sembrada que sobrevive en estado, documentos o memoria
  F6 confianza del RAG       consultas sin respaldo vs respondidas, por perturbacion

Tambien reconstruye el arbol de una traza (cascada) para inspeccion y para el dashboard.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from .metricas import firma, leer_jsonl


def arbol_traza(spans: list[dict], trace_id: str) -> list[dict]:
    """Spans de una traza en orden de arbol (DFS), con profundidad y desfase relativo (vista de cascada)."""
    sp = [s for s in spans if s["trace_id"] == trace_id]
    if not sp:
        return []
    clave = (lambda s: s["t_ns"]) if all("t_ns" in s for s in sp) else (lambda s: s["inicio"])
    hijos = defaultdict(list)
    for s in sp:
        hijos[s["parent_id"]].append(s)
    raiz = next((s for s in sp if s["parent_id"] is None), None)
    if raiz is None:
        return []
    t0 = raiz.get("t_ns")
    orden = []

    def visitar(s, prof):
        orden.append((s, prof))
        for h in sorted(hijos[s["span_id"]], key=clave):
            visitar(h, prof + 1)

    visitar(raiz, 0)
    return [{"nombre": s["nombre"], "tipo": s["tipo"], "prof": prof, "estado": s["estado"],
             "inicio_ms": round((s["t_ns"] - t0) / 1e6, 3) if t0 is not None and "t_ns" in s else 0.0,
             "dur_ms": s["dur_ms"], "error": s.get("error"),
             "attrs": {k: v for k, v in s["attrs"].items() if k in ("paso", "intento", "familia", "cache", "respaldo",
                                                                     "eventos", "estado_caso", "iteracion")}}
            for s, prof in orden]


def analizar(directorio: Path) -> dict:
    d = Path(directorio)
    spans = leer_jsonl(d / "trazas.jsonl")
    logs = leer_jsonl(d / "eventos.jsonl")
    filas = leer_jsonl(d / "resultados.jsonl")
    sesiones = [s for s in spans if s["tipo"] == "sesion"]
    tools = [s for s in spans if s["tipo"] == "herramienta"]
    hallazgos = []

    # F1 fallos silenciosos ---------------------------------------------------------------
    silenciosos = [s for s in sesiones if "herramienta_no_disponible" in (s["attrs"].get("eventos") or [])
                   and s["attrs"].get("estado_caso") not in ("escalado",)]
    persist = [s for s in sesiones if "herramienta_no_disponible" in (s["attrs"].get("eventos") or [])]
    ejemplo_f1 = silenciosos[0]["trace_id"] if silenciosos else (persist[0]["trace_id"] if persist else None)
    hallazgos.append({"id": "F1", "titulo": "Fallos silenciosos tras falla persistente",
                      "severidad": "alta" if silenciosos else "ok",
                      "valor": f"{len(silenciosos)}/{len(persist)} sesiones con herramienta caida cierran sin escalar",
                      "detalle": dict(Counter(s["attrs"].get("estado_caso") for s in silenciosos)),
                      "traza_ejemplo": ejemplo_f1})

    # F2 puntos calientes ---------------------------------------------------------------
    err_tool = Counter(s["nombre"] for s in tools if s["estado"] == "error")
    err_log = Counter(l["attrs"].get("herramienta") for l in logs if l["nivel"] == "ERROR" and l["attrs"].get("herramienta"))
    alertas = sum(1 for l in logs if l["attrs"].get("alerta"))
    hallazgos.append({"id": "F2", "titulo": "Errores de herramientas (inyectados) y alertas emitidas",
                      "severidad": "media", "valor": f"{sum(err_tool.values())} spans con error; {alertas} alertas de contingencia",
                      "detalle": {"por_herramienta": dict(err_tool.most_common()), "logs_error": dict(err_log.most_common())}})

    # F3 cuellos de botella ---------------------------------------------------------------
    tot = defaultdict(float)
    for s in spans:
        if s["tipo"] in ("nodo", "herramienta"):
            tot[(s["tipo"], s["nombre"])] += s["dur_ms"]
    total_ses = sum(s["dur_ms"] for s in sesiones) or 1
    top = sorted(tot.items(), key=lambda x: -x[1])[:6]
    med = statistics.median([s["dur_ms"] for s in sesiones]) if sesiones else 0
    atipicos = [s for s in sesiones if s["dur_ms"] > 10 * med]
    hallazgos.append({"id": "F3", "titulo": "Cuellos de botella de latencia",
                      "severidad": "alta" if atipicos else "media",
                      "valor": f"{len(atipicos)} sesiones > 10x mediana ({med:.1f} ms); max {max((s['dur_ms'] for s in sesiones), default=0):.0f} ms",
                      "detalle": {"aporte_tiempo": {f"{t}:{n}": round(v / total_ses, 3) for (t, n), v in top},
                                  "atipicos": [{"trace": s["trace_id"], "dur_ms": s["dur_ms"],
                                                "escenario": s["attrs"].get("escenario")} for s in atipicos[:5]],
                                  "cache_normativa": dict(Counter(s["attrs"].get("cache", "sin_dato") for s in tools
                                                                  if s["nombre"] == "buscar_normativa"))},
                      "traza_ejemplo": atipicos[0]["trace_id"] if atipicos else None})

    # F4 desacuerdos ---------------------------------------------------------------------
    refs = {f["escenario"]: firma(f) for f in filas if f["replica"] == "original|con|ninguna|r0"}
    campos = Counter()
    casos = []
    for f in filas:
        if f["falla"] != "ninguna" or f["repeticion"]:
            continue
        fi, r = firma(f), refs[f["escenario"]]
        dif = [k for k in r if r[k] != fi[k]]
        if dif:
            campos.update(dif)
            casos.append(f"{f['escenario']}/{f['perturbacion']}/{f['formulario']}: {', '.join(dif)}")
    hallazgos.append({"id": "F4", "titulo": "Decisiones que cambian con la redaccion de la entrada",
                      "severidad": "alta" if casos else "ok", "valor": f"{len(casos)} variantes discrepan de la referencia",
                      "detalle": {"campos": dict(campos), "casos": casos[:12]}})

    # F5 privacidad ------------------------------------------------------------------------
    fugas = Counter()
    for f in filas:
        for lugar, v in (f.get("fugas_pii") or {}).items():
            for p in v:
                fugas[p] += 1
    hallazgos.append({"id": "F5", "titulo": "PII que sobrevive a la anonimizacion",
                      "severidad": "alta" if fugas else "ok",
                      "valor": f"{sum(1 for f in filas if any((f.get('fugas_pii') or {}).values()))} casos con fuga",
                      "detalle": {"formatos": dict(fugas.most_common(8))}})

    # F6 confianza del RAG ------------------------------------------------------------------
    rag = defaultdict(lambda: [0, 0])
    for s in tools:
        if s["nombre"] == "buscar_normativa" and s["estado"] == "ok" and s["attrs"].get("cache") != "hit":
            rag[s["attrs"].get("perturbacion")][0] += s["attrs"].get("respaldo") is False
            rag[s["attrs"].get("perturbacion")][1] += 1
    hallazgos.append({"id": "F6", "titulo": "Abstencion del RAG por tipo de entrada", "severidad": "info",
                      "valor": "tasa de abstencion por perturbacion",
                      "detalle": {k: round(a / n, 3) for k, (a, n) in rag.items() if n}})

    # trazas de ejemplo para la cascada del dashboard
    ejemplos = {}
    for h in hallazgos:
        if h.get("traza_ejemplo"):
            ejemplos[h["id"]] = arbol_traza(spans, h["traza_ejemplo"])
    ref_e2 = next((s["trace_id"] for s in sesiones if s["attrs"].get("escenario") == "E1"
                   and s["attrs"].get("replica") == "original|con|ninguna|r0"), None)
    if ref_e2:
        ejemplos["referencia_E1"] = arbol_traza(spans, ref_e2)
    persist_ej = next((s["trace_id"] for s in sesiones if "herramienta_no_disponible" in (s["attrs"].get("eventos") or [])
                       and s["attrs"].get("escenario") == "E3"), None)
    if persist_ej:
        ejemplos["falla_persistente_E3"] = arbol_traza(spans, persist_ej)
    return {"hallazgos": hallazgos, "trazas_ejemplo": ejemplos}


def guardar(directorio: Path) -> dict:
    a = analizar(directorio)
    d = Path(directorio)
    (d / "analisis.json").write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")
    lineas = [f"# Analisis de registros — {d.name}", ""]
    for h in a["hallazgos"]:
        lineas += [f"## {h['id']} · {h['titulo']}  (severidad: {h['severidad']})", "", f"- **Valor:** {h['valor']}",
                   f"- **Detalle:** `{json.dumps(h['detalle'], ensure_ascii=False)[:600]}`", ""]
    (d / "analisis.md").write_text("\n".join(lineas), encoding="utf-8")
    return a
