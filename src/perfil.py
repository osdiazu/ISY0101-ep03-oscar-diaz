"""Perfil de ejecucion: permite comparar el agente ANTES y DESPUES de las correcciones.

    ep2  comportamiento original de la Evaluacion Parcial 2 (linea base)
    ep3  con las correcciones C1..C7 derivadas del analisis de observabilidad (por defecto)

Se elige con la variable de entorno CESFAM_PERFIL o con `establecer()`. Cada correccion
consulta `corrige("Cn")`; el detalle de cada una esta en docs/hallazgos_y_correcciones.md.
"""
from __future__ import annotations

import os

CORRECCIONES = {
    "C1": "Fallas persistentes: escalamiento que no se sobrescribe, cierre omitido y canal de contingencia",
    "C2": "Anonimizacion de nombres insensible a mayusculas y con autoidentificacion",
    "C3": "Consulta focalizada al RAG: sin autoidentificacion ni relato accesorio",
    "C4": "Vocabulario ciudadano: sinonimos en el router RAG y en el clasificador",
    "C5": "Memoria de largo plazo sobre el nucleo del caso y umbral propio para aplicar lecciones",
    "C6": "Rendimiento: precalentamiento, cache de normativa y busqueda vectorizada en memoria",
    "C7": "Exportador de trazas con buffer (menor sobrecosto de observabilidad)",
}

_PERFIL = os.environ.get("CESFAM_PERFIL", "ep3")


def actual() -> str:
    return _PERFIL


def establecer(perfil: str) -> None:
    global _PERFIL
    if perfil not in ("ep2", "ep3"):
        raise ValueError(perfil)
    _PERFIL = perfil


def corrige(codigo: str) -> bool:
    return _PERFIL == "ep3" and codigo in CORRECCIONES
