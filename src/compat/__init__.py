"""Runtime minimo compatible con LangGraph / langchain-core (solo respaldo).

El agente se ejecuta normalmente con `langgraph` y `langchain-core` reales (ver
requirements.txt). Este modulo existe para entornos donde esos paquetes NO se pueden
instalar (por ejemplo, un laboratorio sin acceso a PyPI): registra en `sys.modules`
implementaciones minimas de las piezas que usa el agente, con la misma semantica:

- `langgraph.graph.StateGraph`: nodos, aristas, aristas condicionales, reducers
  declarados con `Annotated[...]`, `recursion_limit`, `invoke` y `get_state`.
- `langgraph.checkpoint.memory.MemorySaver` y `langgraph.checkpoint.sqlite.SqliteSaver`:
  persistencia del estado por `thread_id` (el segundo en SQLite, entre procesos).
- `langchain_core.tools.tool`: decorador con `name`, `description` e `invoke(dict)`.

`instalar()` NO hace nada si los paquetes reales estan disponibles. La variable
`CESFAM_RUNTIME` indica cual se uso y se registra en cada traza de observabilidad
(atributo `runtime`), para que los resultados sean trazables a su entorno.
"""
from __future__ import annotations

import copy
import importlib.util
import inspect
import os
import pickle
import sqlite3
import sys
import types
import typing

START = "__start__"
END = "__end__"


class GraphRecursionError(RecursionError):
    pass


# ------------------------------------------------------------------ checkpointers


class MemorySaver:
    def __init__(self):
        self._d: dict[str, dict] = {}

    def cargar(self, tid):
        v = self._d.get(tid)
        return copy.deepcopy(v) if v is not None else None

    def guardar(self, tid, valores):
        self._d[tid] = copy.deepcopy(valores)


class SqliteSaver:
    def __init__(self, con: sqlite3.Connection):
        self.con = con
        con.execute("CREATE TABLE IF NOT EXISTS checkpoints_compat (thread_id TEXT PRIMARY KEY, estado BLOB)")
        con.commit()

    def cargar(self, tid):
        fila = self.con.execute("SELECT estado FROM checkpoints_compat WHERE thread_id=?", (tid,)).fetchone()
        return pickle.loads(fila[0]) if fila else None

    def guardar(self, tid, valores):
        self.con.execute("INSERT OR REPLACE INTO checkpoints_compat VALUES (?, ?)", (tid, pickle.dumps(valores)))
        self.con.commit()


# ---------------------------------------------------------------------- grafo


class _Snapshot:
    def __init__(self, values):
        self.values = values or {}


class _Dibujo:
    def __init__(self, g):
        self.g = g

    def draw_mermaid(self) -> str:
        lineas = ["graph TD;"]
        for a, b in self.g.aristas:
            lineas.append(f"    {a} --> {b};")
        for a, (_, mapa) in self.g.condicionales.items():
            for etiqueta, b in mapa.items():
                lineas.append(f"    {a} -.{etiqueta}.-> {b};")
        return "\n".join(lineas)


class StateGraph:
    def __init__(self, esquema):
        self.esquema = esquema
        self.nodos: dict[str, typing.Callable] = {}
        self.aristas: list[tuple[str, str]] = []
        self.condicionales: dict[str, tuple[typing.Callable, dict]] = {}
        self.reducers: dict[str, typing.Callable] = {}
        for clave, tipo in typing.get_type_hints(esquema, include_extras=True).items():
            meta = getattr(tipo, "__metadata__", None)
            if meta and callable(meta[0]):
                self.reducers[clave] = meta[0]

    def add_node(self, nombre, funcion):
        self.nodos[nombre] = funcion

    def add_edge(self, a, b):
        self.aristas.append((a, b))

    def add_conditional_edges(self, origen, ruta, mapa):
        self.condicionales[origen] = (ruta, dict(mapa))

    def compile(self, checkpointer=None):
        return _Compilado(self, checkpointer or MemorySaver())


class _Compilado:
    def __init__(self, g: StateGraph, cp):
        self.g, self.checkpointer = g, cp
        self._sig = {a: b for a, b in g.aristas}

    def _aplicar(self, estado: dict, upd: dict | None) -> dict:
        for k, v in (upd or {}).items():
            r = self.g.reducers.get(k)
            if r is None:
                estado[k] = v
            elif estado.get(k) is None:          # canal vacio: equivale al valor inicial del tipo
                try:
                    estado[k] = r(None, v)
                except TypeError:
                    estado[k] = r(type(v)(), v)
            else:
                estado[k] = r(estado[k], v)
        return estado

    def invoke(self, entrada: dict, config: dict | None = None):
        config = config or {}
        tid = config.get("configurable", {}).get("thread_id", "default")
        limite = config.get("recursion_limit", 25)
        estado = self.checkpointer.cargar(tid) or {}
        estado = self._aplicar(estado, entrada)
        nodo = self._sig[START]
        pasos = 0
        while nodo != END:
            pasos += 1
            if pasos > limite:
                raise GraphRecursionError(f"recursion_limit={limite} alcanzado")
            upd = self.g.nodos[nodo](copy.deepcopy(estado))
            estado = self._aplicar(estado, upd)
            self.checkpointer.guardar(tid, estado)
            if nodo in self.g.condicionales:
                ruta, mapa = self.g.condicionales[nodo]
                nodo = mapa[ruta(estado)]
            else:
                nodo = self._sig[nodo]
        return copy.deepcopy(estado)

    def get_state(self, config):
        tid = config.get("configurable", {}).get("thread_id", "default")
        return _Snapshot(self.checkpointer.cargar(tid))

    def get_graph(self):
        return _Dibujo(self.g)


# ---------------------------------------------------------------------- tools


class _Tool:
    def __init__(self, f):
        self.func = f
        self.name = f.__name__
        self.description = inspect.cleandoc(f.__doc__ or "")
        self.__doc__ = f.__doc__

    def invoke(self, args: dict):
        return self.func(**(args or {}))

    def __call__(self, *a, **k):
        return self.func(*a, **k)


def tool(f):
    return _Tool(f)


# ------------------------------------------------------------------ instalacion


def _modulo(nombre, **attrs):
    m = types.ModuleType(nombre)
    m.__dict__.update(attrs)
    m.__compat__ = True
    sys.modules[nombre] = m
    return m


def instalar() -> str:
    """Registra el runtime minimo solo si faltan los paquetes reales. Devuelve cual se usa."""
    if os.environ.get("CESFAM_RUNTIME"):
        return os.environ["CESFAM_RUNTIME"]
    real = importlib.util.find_spec("langgraph") is not None and importlib.util.find_spec("langchain_core") is not None
    if real:
        os.environ["CESFAM_RUNTIME"] = "langgraph"
        return "langgraph"
    _modulo("langgraph")
    _modulo("langgraph.graph", StateGraph=StateGraph, START=START, END=END)
    _modulo("langgraph.errors", GraphRecursionError=GraphRecursionError)
    _modulo("langgraph.checkpoint")
    _modulo("langgraph.checkpoint.memory", MemorySaver=MemorySaver)
    _modulo("langgraph.checkpoint.sqlite", SqliteSaver=SqliteSaver)
    _modulo("langchain_core")
    _modulo("langchain_core.tools", tool=tool)
    os.environ["CESFAM_RUNTIME"] = "compat"
    return "compat"
