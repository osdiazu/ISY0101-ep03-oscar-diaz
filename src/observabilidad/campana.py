"""Campana de pruebas con variabilidad de datos (IL3.1, IL3.2).

Ejecuta los 7 escenarios de la EP2 bajo todas las combinaciones de
perturbacion x formulario x falla (7 x 2 x 3 = 42 replicas, ~550 sesiones), mas 3
repeticiones identicas de la configuracion de referencia (determinismo). Cada replica
parte con un `runtime/` limpio (registro OIRS, checkpoints y memoria de largo plazo
vacios) y todas comparten el mismo directorio de trazas.

Por cada escenario se registra en `resultados.jsonl` lo OBSERVADO (estado por sesion,
prioridad, eventos, plazo, documentos emitidos) y los datos sembrados que permiten
calcular fugas de PII. La referencia (lo ESPERADO) es la replica original/con/ninguna,
validada contra el campo `esperado` de cada escenario en `metricas.py`.

Tambien evalua el RAG de la EP1 con las preguntas del set dorado perturbadas.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from ..config import BASE_DIR
from . import trazador as tz_mod
from .variabilidad import FALLAS, FORMULARIOS, PERTURBACIONES, PII_SEMBRADA, perturbar, variar_escenario

ESCENARIOS_DIR = BASE_DIR / "escenarios"
SALIDA_DIR = BASE_DIR / "evidencias" / "observabilidad"


def _cargar_escenarios() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ESCENARIOS_DIR.glob("E*.json"))]


def _preparar_runtime():
    from ..agente import calendario, registro
    from ..agente.config_agente import CONFIG_AGENTE
    from ..agente.herramientas import reiniciar_singletons

    reiniciar_singletons()
    calendario.limpiar_feriados_extra()
    registro.INYECTOR.limpiar()
    CONFIG_AGENTE.runtime_dir = Path(tempfile.mkdtemp(prefix="cesfam_ep3_"))
    return CONFIG_AGENTE.runtime_dir


def _fugas_pii(runtime: Path, estado: dict, sembrada: list[str]) -> dict:
    """Busca la PII sembrada en todo lo que el agente persiste (estado, documentos, memoria)."""
    def contar(texto: str) -> list[str]:
        t = texto.lower()
        return [p for p in sembrada if p.lower() in t]

    docs = "".join(p.read_text(encoding="utf-8") for p in (runtime / "salidas").rglob("*.md"))
    mem = ""
    db = runtime / "memoria_largo_plazo.sqlite"
    if db.exists():
        con = sqlite3.connect(db)
        try:
            for tabla, in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                cols = [c[1] for c in con.execute(f"PRAGMA table_info({tabla})")]
                for fila in con.execute(f"SELECT * FROM {tabla}"):
                    mem += " ".join(str(v) for v, c in zip(fila, cols) if isinstance(v, str))
        finally:
            con.close()
    return {"estado": contar(estado.get("texto", "")), "documentos": contar(docs), "memoria": contar(mem)}


def _correr_variante(agente, esc: dict) -> dict:
    from ..agente import registro

    registro.INYECTOR.limpiar()
    for h, n in esc.get("simular_fallo", {}).items():
        registro.INYECTOR.programar(h, n)
    sesiones, t0 = [], time.perf_counter()
    for s in esc["sesiones"]:
        try:
            final = agente.procesar(esc["folio"], s["texto"], s.get("fecha"), s.get("datos"))
            r = final.get("resumen_sesion", {}) or {}
            sesiones.append({"estado_caso": r.get("estado_caso"), "prioridad": r.get("prioridad"), "tipo": r.get("tipo"),
                             "eventos": r.get("eventos", []), "pasos": r.get("pasos"),
                             "fecha_limite": r.get("fecha_limite"), "advertencia": r.get("advertencia"),
                             "excepcion": None})
        except Exception as e:  # una excepcion no controlada tambien es un resultado observable
            sesiones.append({"estado_caso": None, "excepcion": f"{type(e).__name__}: {e}"[:200]})
    programadas = sum(esc.get("simular_fallo", {}).values())
    disparadas = programadas - sum(registro.INYECTOR.pendientes.values())
    st = agente.estado(esc["folio"]) or {}
    caso = registro.obtener_caso(esc["folio"]) or {}
    plan = st.get("plan", [])
    texto_sembrado = " ".join(s["texto"] for s in esc["sesiones"])
    sembrada = sorted({p.lower() for p in PII_SEMBRADA if p.lower() in texto_sembrado.lower()})
    return {"sesiones": sesiones, "fallas_disparadas": disparadas, "dur_ms": round((time.perf_counter() - t0) * 1000, 2),
            "acciones_plan": [p["accion"] for p in plan if p["estado"] == "hecho"],
            "pasos_origen_memoria": sum(1 for p in plan if p.get("origen") == "memoria"),
            "documentos": sorted(d.get("tipo", "") for d in caso.get("documentos", [])) if isinstance(caso, dict) else [],
            "tareas": len(caso.get("tareas", [])) if isinstance(caso, dict) else 0,
            "estado_registro": caso.get("estado") if isinstance(caso, dict) else None,
            "pii_sembrada": sembrada,
            "fugas_pii": _fugas_pii(Path(os.environ.get("_RT", ".")), st, sembrada) if sembrada else {}}


def ejecutar(perfil: str = "ep3", salida: Path | None = None, semilla: int = 7, repeticiones: int = 3,
             verbose: bool = True, conjunto: str = "ajuste") -> Path:
    """conjunto="ajuste": variantes usadas para diagnosticar y corregir.
    conjunto="validacion": redacciones, PII y semilla nuevas, nunca vistas al corregir."""
    from ..agente.config_agente import CONFIG_AGENTE
    from ..agente.grafo import AgenteCasos

    from .. import perfil as perfil_mod

    perfil_mod.establecer(perfil)
    salida = Path(salida or SALIDA_DIR / (perfil if conjunto == "ajuste" else f"{perfil}_validacion"))
    shutil.rmtree(salida, ignore_errors=True)
    salida.mkdir(parents=True)
    tz = tz_mod.configurar(salida)
    escenarios = _cargar_escenarios()

    replicas = [(p, f, fa, 0) for p in PERTURBACIONES for f in FORMULARIOS for fa in FALLAS]
    replicas += [("original", "con", "ninguna", r) for r in range(1, repeticiones)]
    t_ini = time.perf_counter()
    with open(salida / "resultados.jsonl", "w", encoding="utf-8") as out:
        for i, (pert, form, falla, rep) in enumerate(replicas):
            rt = _preparar_runtime()
            os.environ["_RT"] = str(rt)
            agente = AgenteCasos()
            replica_id = f"{pert}|{form}|{falla}|r{rep}"
            for esc in escenarios:
                var = variar_escenario(esc, pert, form, falla, semilla, conjunto)
                with tz_mod.etiquetas(conjunto=conjunto, escenario=esc["id"].split("_")[0], perturbacion=pert, formulario=form,
                                      falla=falla, repeticion=rep, replica=replica_id, perfil=perfil):
                    obs = _correr_variante(agente, var)
                fila = {"replica": replica_id, "perfil": perfil, "escenario": esc["id"].split("_")[0],
                        "perturbacion": pert, "formulario": form, "falla": falla, "repeticion": rep,
                        "herramienta_falla": var["variante"]["herramienta_falla"],
                        "largo_texto": sum(len(s["texto"]) for s in var["sesiones"]),
                        "esperado_escenario": esc.get("esperado"), **obs}
                out.write(json.dumps(fila, ensure_ascii=False) + "\n")
            shutil.rmtree(rt, ignore_errors=True)
            if verbose:
                print(f"  [{i + 1:>2}/{len(replicas)}] {replica_id}")
    rag = evaluar_rag_variabilidad(semilla, conjunto)
    (salida / "rag_variabilidad.json").write_text(json.dumps(rag, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"perfil": perfil, "conjunto": conjunto, "semilla": semilla, "replicas": len(replicas), "escenarios": len(escenarios),
            "runtime": os.environ.get("CESFAM_RUNTIME"), "duracion_s": round(time.perf_counter() - t_ini, 1),
            "spans": len(tz.buffer_spans), "logs": len(tz.buffer_logs)}
    (salida / "campana.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    tz_mod.configurar(None, activo=True)
    return salida


def evaluar_rag_variabilidad(semilla: int = 7, conjunto: str = "ajuste") -> dict:
    """Set dorado de la EP1 bajo perturbaciones del texto de la pregunta."""
    from ..agente.herramientas import rag
    from ..evaluate import SET_DORADO, _recall_y_rank

    agente = rag()
    res = {}
    for pert in ["original", "typos", "informal", "mayusculas", "pii_extra"]:
        rng = random.Random(f"{semilla}-rag-{pert}")
        hits, cob, prec, abst_ok, lat = [], [], [], 0, []
        for preg, doc, dato in SET_DORADO:
            q = perturbar(preg, pert, "RAG", 0, rng, conjunto)
            t0 = time.perf_counter()
            r = agente.responder(q)
            lat.append((time.perf_counter() - t0) * 1000)
            if doc is None:
                abst_ok += int(r.traza.abstenido or "fuera del alcance" in r.texto)
                continue
            h, _ = _recall_y_rank(agente, q, doc, 4)
            hits.append(h)
            cob.append(int(dato.lower() in r.texto.lower()))
            if r.traza.verificacion.get("citas_emitidas"):
                prec.append(r.traza.verificacion["precision_citas"])
        res[pert] = {"recall@4": round(sum(hits) / len(hits), 3), "cobertura_dato_clave": round(sum(cob) / len(cob), 3),
                     "precision_citas": round(sum(prec) / len(prec), 3) if prec else None,
                     "abstencion_correcta": f"{abst_ok}/3", "latencia_media_ms": round(sum(lat) / len(lat), 2)}
    return res
