"""Metricas de observabilidad a partir de trazas y resultados (IL3.1).

PRECISION       exactitud del resultado de negocio vs la referencia validada:
                tipo de caso, estado por sesion, prioridad final, plazo y eventos clave.
CONSISTENCIA    (a) repetibilidad: la misma entrada produce el mismo resultado;
                (b) robustez: variantes del mismo caso (parafrasis, typos, ...) llegan a
                la misma decision (acuerdo con la moda del grupo).
ERRORES         tasa de error por herramienta, excepciones no controladas, sesiones con
                pasos fallidos, manejo correcto de fallas inyectadas, fugas de PII.
LATENCIA        p50/p95/p99 por sesion, nodo y herramienta; aporte al tiempo total.
RECURSOS        CPU por sesion, pico de memoria Python, RSS, tamano del estado persistido.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

EVENTOS_INFRA = {"reintento", "herramienta_no_disponible"}


def leer_jsonl(ruta: Path) -> list[dict]:
    """Lee JSON Lines; si no existe, intenta la version comprimida `<ruta>.gz` (evidencias del repo)."""
    ruta = Path(ruta)
    if ruta.exists():
        abrir = lambda: ruta.open(encoding="utf-8")
    elif ruta.with_name(ruta.name + ".gz").exists():
        import gzip

        abrir = lambda: gzip.open(ruta.with_name(ruta.name + ".gz"), "rt", encoding="utf-8")
    else:
        return []
    with abrir() as f:
        return [json.loads(l) for l in f if l.strip()]


def pct(valores, q):
    v = sorted(valores)
    if not v:
        return None
    k = (len(v) - 1) * q / 100
    i = int(k)
    return round(v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i), 3)


def resumen_num(valores) -> dict:
    v = [x for x in valores if x is not None]
    if not v:
        return {"n": 0}
    return {"n": len(v), "media": round(statistics.mean(v), 3), "p50": pct(v, 50), "p95": pct(v, 95),
            "p99": pct(v, 99), "max": round(max(v), 3)}


def _media(v):
    return round(statistics.mean(v), 3) if v else None


def firma(fila: dict) -> dict:
    s = fila["sesiones"]
    ult = s[-1] if s else {}
    return {"tipo": (s[0] or {}).get("tipo") if s else None,
            "estados": [x.get("estado_caso") for x in s],
            "prioridad": ult.get("prioridad"),
            "plazo": ult.get("fecha_limite"),
            "eventos": sorted(set(ult.get("eventos") or []) - EVENTOS_INFRA)}


def _componentes(f: dict, ref: dict) -> dict:
    return {"tipo": f["tipo"] == ref["tipo"], "estados": f["estados"] == ref["estados"],
            "prioridad": f["prioridad"] == ref["prioridad"], "plazo": f["plazo"] == ref["plazo"],
            "eventos": f["eventos"] == ref["eventos"]}


def manejo_falla(fila: dict, ref: dict) -> bool | None:
    """Falla transitoria: mismo resultado + reintento. Persistente: escala y no declara exito."""
    if fila["falla"] == "ninguna":
        return None
    s = fila["sesiones"]
    if any(x.get("excepcion") for x in s):
        return False
    ev = set(s[-1].get("eventos") or []) if s else set()
    if fila["falla"] == "transitoria":
        return firma(fila) == ref and "reintento" in ev
    final = s[-1].get("estado_caso") if s else None
    return "herramienta_no_disponible" in ev and final == "escalado" and fila.get("estado_registro") != "respondido"


def calcular(directorio: Path) -> dict:
    directorio = Path(directorio)
    filas = leer_jsonl(directorio / "resultados.jsonl")
    spans = leer_jsonl(directorio / "trazas.jsonl")
    logs = leer_jsonl(directorio / "eventos.jsonl")
    meta = json.loads((directorio / "campana.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------ referencia
    refs = {f["escenario"]: firma(f) for f in filas if f["replica"] == "original|con|ninguna|r0"}
    validacion_ref = {}
    for f in filas:
        if f["replica"] != "original|con|ninguna|r0":
            continue
        esp, s = f["esperado_escenario"] or {}, f["sesiones"]
        ok = True
        if "estado_caso" in esp:
            ok &= s[-1]["estado_caso"] == esp["estado_caso"]
        if "estados_por_sesion" in esp:
            ok &= [x["estado_caso"] for x in s] == esp["estados_por_sesion"]
        if "prioridad" in esp:
            ok &= s[-1]["prioridad"] == esp["prioridad"]
        for e in esp.get("eventos", []):
            ok &= e in (s[-1].get("eventos") or [])
        if esp.get("paso_origen_memoria"):
            ok &= f["pasos_origen_memoria"] > 0
        validacion_ref[f["escenario"]] = bool(ok)

    # ------------------------------------------------------------ precision
    sin_falla = [f for f in filas if f["falla"] == "ninguna" and f["repeticion"] == 0]
    comp_tot = defaultdict(list)
    por_pert = defaultdict(list)
    por_form = defaultdict(list)
    por_esc = defaultdict(list)
    detalle_fallos = []
    for f in sin_falla:
        fi, ref = firma(f), refs[f["escenario"]]
        c = _componentes(fi, ref)
        exacto = all(c.values())
        for k, v in c.items():
            comp_tot[k].append(v)
        por_pert[f["perturbacion"]].append(exacto)
        por_form[f["formulario"]].append(exacto)
        por_esc[f["escenario"]].append(exacto)
        if not exacto:
            detalle_fallos.append({"escenario": f["escenario"], "perturbacion": f["perturbacion"],
                                   "formulario": f["formulario"], "falla_en": [k for k, v in c.items() if not v],
                                   "esperado": ref, "observado": fi})
    tasa = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    precision = {
        "exactitud_global": tasa([x for v in por_pert.values() for x in v]),
        "por_componente": {k: tasa(v) for k, v in comp_tot.items()},
        "por_perturbacion": {k: tasa(v) for k, v in por_pert.items()},
        "por_formulario": {k: tasa(v) for k, v in por_form.items()},
        "por_escenario": {k: tasa(v) for k, v in sorted(por_esc.items())},
        "matriz_pert_form": {f"{p}|{fo}": tasa([firma(f) == refs[f["escenario"]] for f in sin_falla
                                                 if f["perturbacion"] == p and f["formulario"] == fo])
                             for p in por_pert for fo in por_form},
        "n_casos": len(sin_falla), "referencia_valida": validacion_ref, "fallos": detalle_fallos,
    }

    # ------------------------------------------------------------ consistencia
    reps = defaultdict(list)
    for f in filas:
        if f["perturbacion"] == "original" and f["formulario"] == "con" and f["falla"] == "ninguna":
            reps[f["escenario"]].append(json.dumps([firma(f), f["acciones_plan"]], sort_keys=True))
    repetibilidad = tasa([len(set(v)) == 1 for v in reps.values()])
    grupos = defaultdict(list)
    for f in sin_falla:
        grupos[(f["escenario"], f["formulario"])].append(json.dumps(firma(f), sort_keys=True))
    acuerdo = {}
    for (esc, form), v in grupos.items():
        moda = Counter(v).most_common(1)[0][1]
        acuerdo[f"{esc}|{form}"] = round(moda / len(v), 3)
    consistencia = {"repetibilidad": repetibilidad, "n_repeticiones": max((len(v) for v in reps.values()), default=0),
                    "acuerdo_entre_variantes": round(statistics.mean(acuerdo.values()), 3),
                    "acuerdo_por_grupo": dict(sorted(acuerdo.items())),
                    "acuerdo_con_formulario": _media([v for k, v in acuerdo.items() if k.endswith("|con")]),
                    "acuerdo_sin_formulario": _media([v for k, v in acuerdo.items() if k.endswith("|sin")])}

    # ------------------------------------------------------------ errores
    tools = [s for s in spans if s["tipo"] == "herramienta"]
    sesiones = [s for s in spans if s["tipo"] == "sesion"]
    por_tool = defaultdict(lambda: [0, 0])
    for s in tools:
        por_tool[s["nombre"]][0] += 1
        por_tool[s["nombre"]][1] += s["estado"] == "error"
    # solo cuentan las variantes donde la falla inyectada realmente ocurrio (la herramienta se invoco);
    # E7 ya trae una falla propia de registrar_caso, se descuenta
    con_falla = [f for f in filas if f["falla"] != "ninguna" and f.get("fallas_disparadas", 0) > (1 if f["escenario"] == "E7" else 0)]
    manejo = defaultdict(list)
    manejo_det = []
    for f in con_falla:
        ok = manejo_falla(f, refs[f["escenario"]])
        manejo[f["falla"]].append(ok)
        if not ok:
            s = f["sesiones"]
            manejo_det.append({"escenario": f["escenario"], "falla": f["falla"], "herramienta": f["herramienta_falla"],
                               "perturbacion": f["perturbacion"], "formulario": f["formulario"],
                               "estado_final": s[-1].get("estado_caso") if s else None,
                               "estado_registro": f.get("estado_registro"),
                               "eventos": s[-1].get("eventos") if s else None,
                               "excepcion": next((x["excepcion"] for x in s if x.get("excepcion")), None)})
    pii_filas = [f for f in filas if f.get("pii_sembrada")]
    fugas = Counter()
    fugas_pert = defaultdict(lambda: [0, 0])
    for f in pii_filas:
        n = sum(len(v) for v in (f.get("fugas_pii") or {}).values())
        for lugar, v in (f.get("fugas_pii") or {}).items():
            fugas[lugar] += len(v)
        fugas_pert[f["perturbacion"]][0] += int(n > 0)
        fugas_pert[f["perturbacion"]][1] += 1
    tokens_trazas = sum(1 for s in spans for p in ("Juana", "9876543", "PEDRO SOTO", "psoto@", "Gonzalez Soto", "12.345.678")
                        if p.lower() in json.dumps(s, ensure_ascii=False).lower())
    excepciones = sum(1 for f in filas for x in f["sesiones"] if x.get("excepcion"))
    n_ses = sum(len(f["sesiones"]) for f in filas)
    errores = {
        "llamadas_herramientas": len(tools),
        "tasa_error_herramientas": round(sum(v[1] for v in por_tool.values()) / max(len(tools), 1), 4),
        "por_herramienta": {k: {"llamadas": v[0], "errores": v[1], "tasa": round(v[1] / v[0], 4)}
                            for k, v in sorted(por_tool.items())},
        "sesiones": n_ses, "excepciones_no_controladas": excepciones,
        "sesiones_con_pasos_fallidos": sum(1 for f in filas for x in f["sesiones"] if (x.get("pasos") or {}).get("fallido")),
        "tope_iteraciones": sum(1 for f in filas for x in f["sesiones"] if x.get("advertencia")),
        "abstenciones_rag": sum(1 for s in tools if s["nombre"] == "buscar_normativa" and s["attrs"].get("respaldo") is False),
        "manejo_fallas": {k: tasa(v) for k, v in manejo.items()},
        "manejo_fallas_detalle": manejo_det,
        "logs_por_nivel": dict(Counter(l["nivel"] for l in logs)),
        "pii": {"casos_con_pii_sembrada": len(pii_filas),
                "casos_con_fuga": sum(v[0] for v in fugas_pert.values()),
                "fugas_por_lugar": dict(fugas),
                "por_perturbacion": {k: f"{v[0]}/{v[1]}" for k, v in fugas_pert.items()},
                "pii_en_trazas": tokens_trazas},
    }

    # ------------------------------------------------------------ latencia
    total_tool = sum(s["dur_ms"] for s in tools) or 1
    total_ses = sum(s["dur_ms"] for s in sesiones) or 1
    nodos = defaultdict(list)
    for s in spans:
        if s["tipo"] == "nodo":
            nodos[s["nombre"]].append(s["dur_ms"])
    tl = defaultdict(list)
    for s in tools:
        tl[s["nombre"]].append(s["dur_ms"])
    lat_pert = defaultdict(list)
    for s in sesiones:
        lat_pert[s["attrs"].get("perturbacion")].append(s["dur_ms"])
    primeras = sorted(sesiones, key=lambda s: s["inicio"])[:1]
    latencia = {
        "sesion": resumen_num([s["dur_ms"] for s in sesiones]),
        "sesion_sin_arranque_en_frio": resumen_num([s["dur_ms"] for s in sorted(sesiones, key=lambda s: s["inicio"])[1:]]),
        "arranque_en_frio_ms": primeras[0]["dur_ms"] if primeras else None,
        "por_nodo": {k: {**resumen_num(v), "aporte": round(sum(v) / total_ses, 3)} for k, v in sorted(nodos.items())},
        "por_herramienta": {k: {**resumen_num(v), "aporte": round(sum(v) / total_tool, 3)} for k, v in sorted(tl.items())},
        "por_perturbacion": {k: resumen_num(v) for k, v in lat_pert.items()},
        "llamadas_rag_por_sesion": round(len(tl.get("buscar_normativa", [])) / max(len(sesiones), 1), 2),
        "rag_consultas_unicas": len({json.dumps(s["attrs"].get("documentos")) + s["attrs"].get("paso", "") for s in tools
                                     if s["nombre"] == "buscar_normativa"}),
    }

    # ------------------------------------------------------------ recursos
    por_ses_n = defaultdict(list)
    for s in sesiones:
        por_ses_n[s["attrs"].get("sesion")].append(s["attrs"].get("estado_bytes", 0))
    recursos = {
        "cpu_ms_sesion": resumen_num([s["cpu_ms"] for s in sesiones]),
        "cpu_sobre_reloj": round(sum(s["cpu_ms"] for s in sesiones) / total_ses, 3),
        "mem_pico_kb_sesion": resumen_num([s["attrs"].get("mem_pico_kb") for s in sesiones]),
        "rss_mb": resumen_num([s["attrs"].get("rss_mb") for s in sesiones]),
        "estado_bytes_por_n_sesion": {str(k): resumen_num(v) for k, v in sorted(por_ses_n.items(), key=lambda x: x[0] or 0)},
        "bitacora_len": resumen_num([s["attrs"].get("bitacora_len") for s in sesiones]),
        "iteraciones_sesion": resumen_num([s["attrs"].get("iteraciones") for s in sesiones]),
        "spans_por_sesion": round(len(spans) / max(len(sesiones), 1), 1),
        "duracion_campana_s": meta.get("duracion_s"),
    }
    rag = json.loads((directorio / "rag_variabilidad.json").read_text(encoding="utf-8"))
    return {"campana": meta, "precision": precision, "consistencia": consistencia, "errores": errores,
            "latencia": latencia, "recursos": recursos, "rag_variabilidad": rag}


def guardar(directorio: Path) -> dict:
    m = calcular(directorio)
    (Path(directorio) / "metricas.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    return m
