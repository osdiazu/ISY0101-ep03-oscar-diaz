"""Pruebas de la capa de observabilidad y de las correcciones de la EP3.

Cubren: trazas jerarquicas y sin PII (IL3.1-IL3.3), metricas sobre registros (IL3.1),
analisis de logs (IL3.2) y cada correccion C1..C7 comparando perfil ep2 vs ep3 (IL3.4).
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import guardrails, perfil  # noqa: E402
from src.agente import calendario, registro  # noqa: E402
from src.agente.config_agente import CONFIG_AGENTE  # noqa: E402
from src.agente.herramientas import CATALOGO, reiniciar_singletons  # noqa: E402
from src.observabilidad import analisis, metricas, trazador  # noqa: E402
from src.observabilidad.variabilidad import PERTURBACIONES, perturbar, variar_escenario  # noqa: E402

ESC = Path(__file__).resolve().parents[1] / "escenarios"


def _limpio(p="ep3"):
    perfil.establecer(p)
    reiniciar_singletons()
    calendario.limpiar_feriados_extra()
    registro.INYECTOR.limpiar()
    CONFIG_AGENTE.runtime_dir = Path(tempfile.mkdtemp(prefix="cesfam_ep3t_"))
    obs = CONFIG_AGENTE.runtime_dir / "obs"
    return trazador.configurar(obs, por_lotes=False)


def _agente():
    from src.agente.grafo import AgenteCasos

    return AgenteCasos()


def _esc(n):
    return json.loads(next(ESC.glob(f"{n}_*.json")).read_text(encoding="utf-8"))


def _correr(esc, ag=None):
    ag = ag or _agente()
    for h, k in esc.get("simular_fallo", {}).items():
        registro.INYECTOR.programar(h, k)
    return [ag.procesar(esc["folio"], s["texto"], s["fecha"], s.get("datos")) for s in esc["sesiones"]], ag


# ======================================================================== trazas

def test_traza_jerarquica_sesion_nodo_herramienta():
    tz = _limpio()
    _correr(_esc("E1"))
    sp = tz.buffer_spans
    tipos = {s["tipo"] for s in sp}
    assert {"sesion", "nodo", "herramienta"} <= tipos
    raiz = next(s for s in sp if s["tipo"] == "sesion")
    hijos = [s for s in sp if s["trace_id"] == raiz["trace_id"]]
    assert all(s["parent_id"] for s in hijos if s is not raiz)
    tools = [s for s in hijos if s["tipo"] == "herramienta"]
    assert all(s["dur_ms"] >= 0 and "familia" in s["attrs"] for s in tools)
    assert raiz["attrs"]["estado_caso"] == "respondido" and raiz["attrs"]["estado_bytes"] > 0


def test_trazas_y_logs_no_contienen_pii():
    tz = _limpio()
    esc = _esc("E1")       # el texto trae nombre, RUT y telefono
    _correr(esc)
    volcado = (CONFIG_AGENTE.runtime_dir / "obs" / "trazas.jsonl").read_text(encoding="utf-8")
    volcado += (CONFIG_AGENTE.runtime_dir / "obs" / "eventos.jsonl").read_text(encoding="utf-8") \
        if (CONFIG_AGENTE.runtime_dir / "obs" / "eventos.jsonl").exists() else ""
    for dato in ("Maria Gonzalez", "12.345.678-9", "8765 4321"):
        assert dato not in volcado
    assert tz.buffer_spans


def test_error_de_herramienta_queda_como_span_con_error_y_log():
    tz = _limpio()
    _correr(_esc("E7"))       # falla simulada de registrar_caso
    err = [s for s in tz.buffer_spans if s["tipo"] == "herramienta" and s["estado"] == "error"]
    assert err and err[0]["nombre"] == "registrar_caso" and "FalloSimulado" in err[0]["error"]
    assert any(l["nivel"] == "ERROR" and l["attrs"].get("herramienta") == "registrar_caso" for l in tz.buffer_logs)


def test_exportador_por_lotes_escribe_todo_al_vaciar():
    perfil.establecer("ep3")
    d = Path(tempfile.mkdtemp())
    tz = trazador.Trazador(d, por_lotes=True)
    for i in range(7):
        with tz.span(f"s{i}", "nodo"):
            pass
    assert not (d / "trazas.jsonl").exists()          # aun en memoria
    tz.flush()
    assert len((d / "trazas.jsonl").read_text(encoding="utf-8").splitlines()) == 7


# =================================================================== variabilidad

def test_perturbaciones_deterministas_y_distintas():
    import random

    t = "Reclamo: el funcionario de admision me grito y me humillo delante de todos."
    salidas = {p: perturbar(t, p, "E3", 0, random.Random(1)) for p in PERTURBACIONES}
    assert salidas["original"] == t and salidas["mayusculas"] == t.upper()
    assert salidas["typos"] == perturbar(t, "typos", "E3", 0, random.Random(1))
    assert len(set(salidas.values())) == len(PERTURBACIONES)
    v = variar_escenario(_esc("E2"), "original", "sin", "persistente", 7)
    assert all("tipo" not in s["datos"] for s in v["sesiones"])
    assert sum(v["simular_fallo"].values()) == 3


# ===================================================================== correcciones

def test_c1_falla_persistente_escala_en_vez_de_responder():
    esc = _esc("E3")
    esc["simular_fallo"] = {"registrar_caso": 3}
    _limpio("ep2")
    (f2,), _ = _correr(dict(esc))
    _limpio("ep3")
    (f3,), _ = _correr(dict(esc))
    assert f2["resumen_sesion"]["estado_caso"] == "respondido"        # EP2: fallo silencioso
    assert f3["resumen_sesion"]["estado_caso"] == "escalado"
    assert (CONFIG_AGENTE.runtime_dir / "contingencia.jsonl").exists()
    assert registro.obtener_caso(esc["folio"]) is None or registro.obtener_caso(esc["folio"])["estado"] != "respondido"


def test_c1_dos_fallas_son_transitorias_con_max_reintentos_2():
    esc = _esc("E7")
    esc["simular_fallo"] = {"registrar_caso": 2}
    _limpio("ep2")
    (f2,), _ = _correr(dict(esc))
    _limpio("ep3")
    (f3,), _ = _correr(dict(esc))
    # EP2: off-by-one, con 2 fallas ya declaraba la herramienta "no disponible"
    assert "herramienta_no_disponible" in f2["resumen_sesion"]["eventos"]
    assert "herramienta_no_disponible" not in f3["resumen_sesion"]["eventos"]
    assert f3["resumen_sesion"]["estado_caso"] == "respondido"


def test_c2_anonimiza_nombres_en_mayusculas_minusculas_y_autoidentificacion():
    for p in ("ep2", "ep3"):
        perfil.establecer(p)
        r = [guardrails.anonimizar(t).texto for t in (
            "RECLAMO DE LA PACIENTE MARIA GONZALEZ SOTO", "soy juana perez rojas y reclamo", "Me llamo Pedro Soto Diaz.")]
        if p == "ep2":
            assert any("MARIA" in x or "juana" in x or "Pedro" in x for x in r)
        else:
            assert not any(n in x for x in r for n in ("MARIA", "juana", "Pedro"))
    perfil.establecer("ep3")
    assert guardrails.anonimizar("Paciente del programa cardiovascular").texto == "Paciente del programa cardiovascular"


def test_c3_relato_con_pii_no_rompe_la_abstencion():
    from src.agente.herramientas import rag

    trampa = "Soy Juana Perez, rut 9876543-2, fono 912345678, correo jp@gmail.com. Cual es el presupuesto anual del CESFAM para 2027?"
    perfil.establecer("ep3")
    assert rag().responder(trampa).traza.abstenido
    perfil.establecer("ep2")
    assert not rag().responder(trampa).traza.abstenido                # EP2: respondia con evidencia irrelevante
    perfil.establecer("ep3")


def test_c4_parafrasis_ciudadana_se_clasifica_y_recupera():
    from src.agente import planificador

    perfil.establecer("ep3")
    c = planificador.clasificar("usuario cardiovascular que falto a sus ultimos tres controles seguidos", {})
    assert c["tipo"] == "rescate_nsp"
    r = CATALOGO["buscar_normativa"].invoke({"consulta": "Me quiero trasladar a otro consultorio, que papeles me piden?"})
    assert r["respaldo"] and "FAQ-008" in r["documentos"]


def test_c5_relato_comun_no_activa_lecciones_ajenas():
    from src.observabilidad.variabilidad import RELLENO

    _limpio("ep3")
    ag = _agente()
    e1, e3 = _esc("E1"), _esc("E3")
    for e in (e1, e3):
        e["sesiones"][0]["texto"] += " " + RELLENO * 2
    _correr(e1, ag)
    (f,), _ = _correr(e3, ag)
    assert not any(p.get("origen") == "memoria" for p in f["plan"])
    # y la leccion legitima del E6 se sigue aplicando
    (f6,), _ = _correr(_esc("E6"), ag)
    assert any(p.get("origen") == "memoria" for p in f6["plan"])


def test_c6_cache_de_normativa_y_busqueda_vectorizada_equivalente():
    from src.agente.memoria import MemoriaLargoPlazo

    _limpio("ep3")
    a = CATALOGO["buscar_normativa"].invoke({"consulta": "plazo de respuesta de un reclamo"})
    b = CATALOGO["buscar_normativa"].invoke({"consulta": "plazo de respuesta de un reclamo"})
    assert a == b
    m = MemoriaLargoPlazo()
    for i, t in enumerate(["reclamo por trato", "copia de ficha clinica", "sospecha ges sin fcip", "cambio de cesfam"]):
        m.put("casos", f"F{i}", t)
    perfil.establecer("ep2")
    r2 = m.search("casos", "reclamo ges sin formulario fcip", umbral=0.0)
    perfil.establecer("ep3")
    r3 = m.search("casos", "reclamo ges sin formulario fcip", umbral=0.0)
    assert [x["clave"] for x in r2] == [x["clave"] for x in r3]
    assert all(abs(x["similitud"] - y["similitud"]) < 1e-3 for x, y in zip(r2, r3))


# ======================================================================= metricas

def test_metricas_y_analisis_sobre_mini_campana(tmp_path=None):
    from src.observabilidad import campana

    d = Path(tempfile.mkdtemp())
    orig = campana.PERTURBACIONES if hasattr(campana, "PERTURBACIONES") else None
    try:
        campana.PERTURBACIONES = ["original", "mayusculas"]
        campana.FORMULARIOS = ["con"]
        campana.FALLAS = ["ninguna", "persistente"]
        campana.ejecutar("ep3", salida=d, repeticiones=2, verbose=False)
    finally:
        from src.observabilidad import variabilidad as v

        campana.PERTURBACIONES, campana.FORMULARIOS, campana.FALLAS = v.PERTURBACIONES, v.FORMULARIOS, v.FALLAS
    m = metricas.guardar(d)
    assert all(m["precision"]["referencia_valida"].values())
    assert m["consistencia"]["repetibilidad"] == 1.0
    assert m["errores"]["pii"]["pii_en_trazas"] == 0
    assert set(m["latencia"]["por_nodo"]) >= {"ingreso", "planificar", "ejecutar", "evaluar", "cierre"}
    a = analisis.guardar(d)
    assert {h["id"] for h in a["hallazgos"]} == {"F1", "F2", "F3", "F4", "F5", "F6"}
    perfil.establecer("ep3")
