"""Pruebas de escalabilidad y de sobrecosto de la observabilidad (IL3.1, IL3.4).

1. Memoria de largo plazo: latencia de `search` segun el numero de casos guardados
   (busqueda fila a fila de la EP2 vs matriz vectorizada de la correccion C6).
2. Sobrecosto de la instrumentacion: tiempo de los 7 escenarios sin trazas, con trazas
   escritas linea a linea (EP2) y con exportador por lotes (C7).
3. Arranque en frio: costo de construir el indice RAG y el codificador.
"""
from __future__ import annotations

import json
import random
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from .. import perfil
from ..config import BASE_DIR

SALIDA = BASE_DIR / "evidencias" / "observabilidad" / "escalabilidad.json"
TIPOS = ["reclamo", "consulta", "solicitud_ficha", "rescate_nsp"]
FRASES = ["no me entregaron el formulario", "me trataron mal en admision", "perdi mi hora de control",
          "necesito copia de la ficha", "el medico no llego", "la farmacia no tenia el remedio",
          "tres inasistencias seguidas", "quiero cambiarme de cesfam", "demora en la interconsulta",
          "no me avisaron el cambio de hora", "sospecha GES sin constancia", "reclamo por espera en SAPU"]


def _memoria_con(n: int, rng: random.Random):
    from ..agente.config_agente import CONFIG_AGENTE
    from ..agente.memoria import MemoriaLargoPlazo

    CONFIG_AGENTE.runtime_dir = Path(tempfile.mkdtemp(prefix="cesfam_escala_"))
    m = MemoriaLargoPlazo()
    from ..agente.memoria import codificador

    cod = codificador()
    filas = []
    for i in range(n):
        t = f"{rng.choice(TIPOS)}: {rng.choice(FRASES)}; {rng.choice(FRASES)} ({i})"
        filas.append(("casos", f"F-{i}", t, json.dumps({"folio": f"F-{i}"}), cod.codificar(t).tobytes(), "2026-11-01"))
    m.con.executemany("INSERT OR REPLACE INTO memorias VALUES (?,?,?,?,?,?)", filas)
    m.con.commit()
    return m


def memoria_vs_tamano(tamanos=(100, 1000, 5000, 20000), consultas: int = 15) -> dict:
    rng = random.Random(11)
    res = {}
    for n in tamanos:
        m = _memoria_con(n, rng)
        fila = {}
        for p in ("ep2", "ep3"):
            perfil.establecer(p)
            m._indice.clear()
            m.search("casos", "precalentar", k=3)                  # primera llamada (construye la matriz en C6)
            lat = []
            for _ in range(consultas):
                q = f"{rng.choice(TIPOS)}: {rng.choice(FRASES)}"
                t0 = time.perf_counter()
                m.search("casos", q, k=3)
                lat.append((time.perf_counter() - t0) * 1000)
            fila[p] = {"p50_ms": round(statistics.median(lat), 2), "max_ms": round(max(lat), 2)}
        m.cerrar()
        shutil.rmtree(m.cfg.runtime_dir, ignore_errors=True)
        res[str(n)] = fila
    perfil.establecer("ep3")
    return res


def sobrecosto_observabilidad(repeticiones: int = 5) -> dict:
    from ..agente import calendario, registro
    from ..agente.config_agente import CONFIG_AGENTE
    from ..agente.grafo import AgenteCasos
    from ..agente.herramientas import reiniciar_singletons
    from . import trazador as tz

    escenarios = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((BASE_DIR / "escenarios").glob("E*.json"))]

    perfil.establecer("ep3")      # mismo agente en todas las mediciones: solo cambia el exportador

    def correr(modo: str) -> float:
        obs = Path(tempfile.mkdtemp(prefix="cesfam_obs_"))
        cfg = {"sin": {}, "linea": {"por_lotes": False, "muestreo_memoria": 1.0},
               "linea_sin_memoria": {"por_lotes": False, "muestreo_memoria": 0.0},
               "lotes": {"por_lotes": True, "muestreo_memoria": 0.1}}[modo]
        tz.configurar(obs if modo != "sin" else None, activo=modo != "sin", **cfg)
        tiempos = []
        for _ in range(repeticiones):
            reiniciar_singletons()
            calendario.limpiar_feriados_extra()
            CONFIG_AGENTE.runtime_dir = Path(tempfile.mkdtemp(prefix="cesfam_oh_"))
            ag = AgenteCasos()
            t0 = time.perf_counter()
            for esc in escenarios:
                registro.INYECTOR.limpiar()
                for h, n in esc.get("simular_fallo", {}).items():
                    registro.INYECTOR.programar(h, n)
                for s in esc["sesiones"]:
                    ag.procesar(esc["folio"], s["texto"], s["fecha"], s.get("datos"))
            tz.trazador().flush()
            tiempos.append((time.perf_counter() - t0) * 1000)
            shutil.rmtree(CONFIG_AGENTE.runtime_dir, ignore_errors=True)
        shutil.rmtree(obs, ignore_errors=True)
        return round(statistics.median(tiempos), 1)

    correr("sin")                                    # calentamiento (indice RAG, codificador)
    base = correr("sin")
    linea = correr("linea")
    sin_mem = correr("linea_sin_memoria")
    lotes = correr("lotes")
    tz.configurar(None, activo=True)
    pct = lambda x: round((x / base - 1) * 100, 1)
    return {"sin_trazas_ms": base,
            "ep2_linea_a_linea_con_tracemalloc_ms": linea, "linea_a_linea_sin_tracemalloc_ms": sin_mem,
            "ep3_lotes_tracemalloc_muestreado_ms": lotes,
            "sobrecosto_ep2_pct": pct(linea), "sobrecosto_sin_tracemalloc_pct": pct(sin_mem),
            "sobrecosto_ep3_pct": pct(lotes),
            "nota": "13 sesiones (7 escenarios) por repeticion, mediana de 5 repeticiones; mismo agente (perfil ep3), "
                    "solo cambia la configuracion del exportador de trazas."}


def arranque_en_frio(repeticiones: int = 3) -> dict:
    """Proceso nuevo: importacion de dependencias + indice RAG + codificador (lo que paga el 1er usuario en EP2)."""
    import subprocess
    import sys

    codigo = ("import time;t=time.perf_counter();from src.agent import AgenteDocumental;t1=time.perf_counter();"
              "AgenteDocumental();t2=time.perf_counter();from src.agente.memoria import Codificador;"
              "Codificador().codificar('x');t3=time.perf_counter();"
              "print(round((t1-t)*1000,1),round((t2-t1)*1000,1),round((t3-t2)*1000,1))")
    med = []
    for _ in range(repeticiones):
        out = subprocess.run([sys.executable, "-c", codigo], cwd=BASE_DIR, capture_output=True, text=True, check=True)
        med.append([float(x) for x in out.stdout.split()])
    m = [round(statistics.median(c), 1) for c in zip(*med)]
    return {"importacion_ms": m[0], "indice_rag_ms": m[1], "codificador_ms": m[2], "total_ms": round(sum(m), 1)}


def ejecutar() -> dict:
    res = {"memoria_vs_tamano": memoria_vs_tamano(), "sobrecosto_observabilidad": sobrecosto_observabilidad(),
           "arranque_en_frio": arranque_en_frio()}
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res
