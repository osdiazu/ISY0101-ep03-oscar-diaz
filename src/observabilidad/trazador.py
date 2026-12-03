"""Trazabilidad del agente: spans jerarquicos y logs estructurados (IL3.1, IL3.2).

Modelo de datos inspirado en OpenTelemetry (trace -> spans -> atributos/eventos):

    trace  = una SESION de un caso (un `AgenteCasos.procesar`)
    span   = sesion | nodo del grafo | herramienta invocada
    log    = evento puntual con nivel (INFO / WARN / ERROR) asociado a un span

Cada span registra latencia de reloj (`dur_ms`), tiempo de CPU (`cpu_ms`), variacion de
memoria Python (`mem_kb`) y, a nivel de sesion, el pico de memoria (`mem_pico_kb`), la RSS
del proceso y el tamano del estado persistido (checkpoint). Se exportan a JSON Lines:

    <obs_dir>/trazas.jsonl   un span por linea
    <obs_dir>/eventos.jsonl  un log por linea

PRIVACIDAD (IL3.3): los atributos nunca contienen el texto del ciudadano; solo largos,
conteos y etiquetas. Ademas todo atributo de texto pasa por `guardrails.anonimizar`
antes de escribirse (defensa en profundidad) y los logs se rotan por tamano.
"""
from __future__ import annotations

import atexit
import contextvars
import json
import os
import threading
import time
import tracemalloc
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .. import guardrails

VERSION_ESQUEMA = "1.0"
_span_actual: contextvars.ContextVar = contextvars.ContextVar("span_actual", default=None)
_etiquetas: contextvars.ContextVar = contextvars.ContextVar("etiquetas", default={})

try:  # RSS del proceso (opcional)
    import psutil  # type: ignore

    _PROC = psutil.Process()
except Exception:  # pragma: no cover
    _PROC = None


def _ahora() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def _sanitizar(valor):
    """Ningun string sale del proceso sin pasar por el anonimizador de la EP1."""
    if isinstance(valor, str):
        return guardrails.anonimizar(valor).texto[:300]
    if isinstance(valor, dict):
        return {k: _sanitizar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sanitizar(v) for v in valor][:50]
    return valor


class Span:
    __slots__ = ("trace_id", "span_id", "parent_id", "nombre", "tipo", "inicio", "attrs",
                 "estado", "error", "_t0", "_c0", "_m0", "t_ns", "dur_ms", "cpu_ms", "mem_kb")

    def __init__(self, nombre, tipo, parent: "Span | None", attrs):
        self.trace_id = parent.trace_id if parent else uuid.uuid4().hex[:16]
        self.span_id = uuid.uuid4().hex[:12]
        self.parent_id = parent.span_id if parent else None
        self.nombre, self.tipo, self.attrs = nombre, tipo, dict(attrs or {})
        self.inicio = _ahora()
        self.t_ns = time.perf_counter_ns()      # reloj monotono de alta resolucion (orden y desfase intra-traza)
        self.estado, self.error = "ok", None
        self._t0, self._c0 = time.perf_counter(), time.process_time()
        self._m0 = tracemalloc.get_traced_memory()[0] if tracemalloc.is_tracing() else 0
        self.dur_ms = self.cpu_ms = self.mem_kb = 0.0

    def set(self, **attrs):
        self.attrs.update(attrs)
        return self

    def fallar(self, error: str):
        self.estado, self.error = "error", error

    def cerrar(self):
        self.dur_ms = round((time.perf_counter() - self._t0) * 1000, 3)
        self.cpu_ms = round((time.process_time() - self._c0) * 1000, 3)
        if tracemalloc.is_tracing():
            self.mem_kb = round((tracemalloc.get_traced_memory()[0] - self._m0) / 1024, 1)

    def to_dict(self) -> dict:
        return {"kind": "span", "schema": VERSION_ESQUEMA, "trace_id": self.trace_id, "span_id": self.span_id,
                "parent_id": self.parent_id, "nombre": self.nombre, "tipo": self.tipo, "inicio": self.inicio,
                "t_ns": self.t_ns,
                "dur_ms": self.dur_ms, "cpu_ms": self.cpu_ms, "mem_kb": self.mem_kb, "estado": self.estado,
                "error": _sanitizar(self.error), "attrs": _sanitizar({**_etiquetas.get(), **self.attrs})}


class Trazador:
    """Recolector de spans y logs con exportacion a JSON Lines (thread-safe)."""

    def __init__(self, directorio: Path | None = None, activo: bool = True, max_mb: float = 50.0,
                 por_lotes: bool | None = None, muestreo_memoria: float | None = None):
        self.directorio = Path(directorio) if directorio else None
        self.activo = activo
        # None = lo decide el perfil (C7): por lotes y perfilado de memoria en 1 de cada 10 sesiones
        self.por_lotes = por_lotes
        self.muestreo_memoria = muestreo_memoria
        self._n_sesiones = 0
        self.max_bytes = int(max_mb * 1024 * 1024)
        self.buffer_spans: list[dict] = []
        self._pendientes: dict[str, list[str]] = {"trazas.jsonl": [], "eventos.jsonl": []}
        self.buffer_logs: list[dict] = []
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- exportacion
    def _escribir(self, archivo: str, registro: dict):
        if self.directorio is None:
            return
        from ..perfil import corrige

        lotes = corrige("C7") if self.por_lotes is None else self.por_lotes
        if lotes:                               # EP3 / C7: escritura por lotes
            self._pendientes[archivo].append(json.dumps(registro, ensure_ascii=False))
            if len(self._pendientes[archivo]) >= 500:
                self._vaciar(archivo)
            return
        self._a_disco(archivo, [json.dumps(registro, ensure_ascii=False)])

    def _vaciar(self, archivo: str | None = None):
        for a in ([archivo] if archivo else list(self._pendientes)):
            if self._pendientes[a]:
                self._a_disco(a, self._pendientes[a])
                self._pendientes[a] = []

    def flush(self):
        with self._lock:
            self._vaciar()

    def _a_disco(self, archivo: str, lineas: list[str]):
        self.directorio.mkdir(parents=True, exist_ok=True)
        ruta = self.directorio / archivo
        if ruta.exists() and ruta.stat().st_size > self.max_bytes:     # rotacion simple
            ruta.replace(ruta.with_suffix(f".{datetime.now():%Y%m%d%H%M%S}.jsonl"))
        with ruta.open("a", encoding="utf-8") as f:
            f.write("\n".join(lineas) + "\n")

    def exportar_span(self, sp: Span):
        d = sp.to_dict()
        with self._lock:
            self.buffer_spans.append(d)
            self._escribir("trazas.jsonl", d)

    def log(self, nivel: str, mensaje: str, **attrs):
        if not self.activo:
            return
        sp = _span_actual.get()
        d = {"kind": "log", "schema": VERSION_ESQUEMA, "ts": _ahora(), "nivel": nivel,
             "trace_id": sp.trace_id if sp else None, "span_id": sp.span_id if sp else None,
             "mensaje": _sanitizar(mensaje), "attrs": _sanitizar({**_etiquetas.get(), **attrs})}
        with self._lock:
            self.buffer_logs.append(d)
            self._escribir("eventos.jsonl", d)

    # ---------------------------------------------------------------------- spans
    @contextmanager
    def span(self, nombre: str, tipo: str, **attrs):
        if not self.activo:
            yield _NULO
            return
        sp = Span(nombre, tipo, _span_actual.get(), attrs)
        token = _span_actual.set(sp)
        try:
            yield sp
        except Exception as e:
            sp.fallar(f"{type(e).__name__}: {e}")
            raise
        finally:
            sp.cerrar()
            _span_actual.reset(token)
            self.exportar_span(sp)

    @contextmanager
    def sesion(self, **attrs):
        """Span raiz de una sesion: agrega pico de memoria y RSS."""
        if not self.activo:
            yield _NULO
            return
        from ..perfil import corrige

        tasa = self.muestreo_memoria if self.muestreo_memoria is not None else (0.1 if corrige("C7") else 1.0)
        perfilar = tasa > 0 and (self._n_sesiones % max(1, round(1 / tasa)) == 0)
        self._n_sesiones += 1
        propio = perfilar and not tracemalloc.is_tracing()
        if propio:
            tracemalloc.start()
        if perfilar:
            tracemalloc.reset_peak()
        with self.span("sesion", "sesion", **attrs) as sp:
            try:
                yield sp
            finally:
                if perfilar:     # tracemalloc es costoso: en EP3 se muestrea (C7)
                    sp.set(mem_pico_kb=round(tracemalloc.get_traced_memory()[1] / 1024, 1))
                if _PROC is not None:
                    sp.set(rss_mb=round(_PROC.memory_info().rss / 1024 / 1024, 1))
        if propio:
            tracemalloc.stop()
        if self.directorio is not None and sum(map(len, self._pendientes.values())) >= 200:
            self.flush()

    def limpiar_buffer(self):
        with self._lock:
            self.buffer_spans.clear()
            self.buffer_logs.clear()


class _Nulo:
    def set(self, **_):
        return self

    def fallar(self, *_):
        pass


_NULO = _Nulo()


@contextmanager
def anotar(**attrs):
    """Agrega atributos al span activo (si lo hay)."""
    sp = _span_actual.get()
    if sp is not None:
        sp.set(**attrs)


@contextmanager
def etiquetas(**kv):
    """Etiquetas de contexto (escenario, variante, perfil...) que heredan todos los spans."""
    token = _etiquetas.set({**_etiquetas.get(), **kv})
    try:
        yield
    finally:
        _etiquetas.reset(token)


# ---------------------------------------------------------------- singleton global
_GLOBAL: Trazador | None = None


def trazador() -> Trazador:
    global _GLOBAL
    if _GLOBAL is None:
        activo = os.environ.get("CESFAM_OBS", "1") != "0"
        d = os.environ.get("CESFAM_OBS_DIR")
        if d is None:
            from ..agente.config_agente import CONFIG_AGENTE

            d = str(CONFIG_AGENTE.runtime_dir / "obs")
        _GLOBAL = Trazador(Path(d) if d else None, activo=activo)
    return _GLOBAL


atexit.register(lambda: _GLOBAL.flush() if _GLOBAL is not None else None)


def configurar(directorio: Path | None, activo: bool = True, **kw) -> Trazador:
    global _GLOBAL
    if _GLOBAL is not None:
        _GLOBAL.flush()
    _GLOBAL = Trazador(directorio, activo=activo, **kw)
    return _GLOBAL


def instrumentar_nodo(nombre: str, funcion):
    """Envuelve un nodo de LangGraph en un span; anota que claves del estado actualizo."""

    def envoltura(estado):
        tz = trazador()
        with tz.span(nombre, "nodo", iteracion=estado.get("iteraciones", 0)) as sp:
            upd = funcion(estado)
            if isinstance(upd, dict):
                sp.set(claves_actualizadas=sorted(k for k in upd if k != "bitacora"),
                       eventos=[e.get("tipo") for e in upd.get("eventos_pendientes", []) or []])
            return upd

    envoltura.__name__ = getattr(funcion, "__name__", nombre)
    return envoltura
