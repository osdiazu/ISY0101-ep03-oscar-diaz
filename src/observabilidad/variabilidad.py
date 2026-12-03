"""Variabilidad de datos y de condiciones de ejecucion (IL3.1).

Una variante = (perturbacion del texto) x (con/sin formulario estructurado) x (falla inyectada).
Las perturbaciones reproducen como escribe de verdad un usuario de la OIRS:

    original      texto del escenario de la EP2 (referencia)
    parafrasis    mismo hecho redactado con otras palabras (escritas a mano)
    typos         errores de tipeo sembrados (semilla fija -> reproducible)
    informal      minusculas, sin puntuacion, abreviaturas de chat
    mayusculas    TODO EN MAYUSCULAS (frecuente en formularios web)
    pii_extra     el usuario se identifica con nombre, RUT, telefono y correo en formatos variados
    largo         relato extenso con contexto irrelevante (x6 el largo original)

    formulario    "con": el funcionario eligio el tipo de caso | "sin": el agente debe inferirlo
    falla         "ninguna" | "transitoria" (1 error) | "persistente" (3 errores) en una
                  herramienta de escritura elegida con semilla fija
"""
from __future__ import annotations

import random
import re
import unicodedata

PERTURBACIONES = ["original", "parafrasis", "typos", "informal", "mayusculas", "pii_extra", "largo"]
FORMULARIOS = ["con", "sin"]
FALLAS = ["ninguna", "transitoria", "persistente"]
HERRAMIENTAS_ESCRITURA = ["registrar_caso", "crear_tarea", "redactar_documento", "actualizar_estado_caso"]

# Parafrasis escritas a mano: (escenario, n_sesion) -> texto alternativo con el mismo hecho
PARAFRASIS = {
    ("E1", 0): "Quiero dejar una queja. A mi mama, la sra. Maria Gonzalez Soto (RUT 12.345.678-9), el 20 de octubre "
               "el doctor le dijo que podia tener un cancer cubierto por el AUGE, pero jamas le pasaron el papel de "
               "la garantia ni le dieron hora. Mi celular es 987654321.",
    ("E2", 0): "Necesito sacar una copia del historial clinico de mi hermano, es para presentar una licencia medica.",
    ("E2", 1): "Ya traje el poder notarial que firmo mi hermano para retirar sus documentos.",
    ("E3", 0): "Me parece inaceptable: el administrativo de la ventanilla de admision me trato a gritos y me "
               "falto el respeto frente a la gente solo por consultar por mi hora.",
    ("E4", 0): "Buenas tardes, quisiera saber si hay donde dejar el auto en el consultorio y cuanto se paga al mes.",
    ("E5", 0): "Usuario cardiovascular que falto a sus ultimos tres controles seguidos y no aviso.",
    ("E5", 1): "Intentamos ubicarlo por telefono en tres oportunidades y nadie contesto.",
    ("E5", 2): "Se informa que el 20 de noviembre sera feriado regional por decreto.",
    ("E6", 0): "Mi papa esta molesto porque le hablaron de una posible enfermedad oncologica y no le dieron el "
               "formulario ni una citacion.",
    ("E7", 0): "Me quiero trasladar a otro consultorio, que papeles me piden y en cuantos dias queda listo?",
}

# Conjunto de VALIDACION (no se uso para ajustar las correcciones): otras redacciones,
# otros formatos de PII y otro relato accesorio. Mide si las correcciones generalizan.
PARAFRASIS_VALIDACION = {
    ("E1", 0): "Presento reclamo formal: a la señora maria gonzalez soto le informaron el 20 de octubre una sospecha "
               "de patologia GES y no recibio la constancia FCIP ni fue citada. RUT 12345678-9.",
    ("E2", 0): "Quiero pedir una copia de la ficha medica de mi hermano porque la necesita para un tramite.",
    ("E2", 1): "Traigo el mandato ante notario que firmo mi hermano.",
    ("E3", 0): "Reclamo por el pesimo trato: en admision un funcionario me grito y me humillo en publico.",
    ("E4", 0): "Consulta: el centro de salud cuenta con estacionamiento para visitas? cual es el valor mensual?",
    ("E5", 0): "Paciente cardiovascular no asistio a sus tres ultimos controles y no dio aviso.",
    ("E5", 1): "Llamamos tres veces al numero registrado, sin respuesta.",
    ("E5", 2): "Se decreto feriado regional para el 20 de noviembre.",
    ("E6", 0): "Reclamo porque a mi padre le dijeron que podia tener cancer y no le entregaron ningun formulario "
               "ni le dieron hora.",
    ("E7", 0): "Como hago para cambiarme de CESFAM? que documentos piden y cuantos dias se demora?",
}

PII_PREFIJOS_VALIDACION = [
    "Hola, soy Andres Fuentes Lagos (rut 11.222.333-4), cel +56 9 8888 7777, mail afuentes@yahoo.com. ",
    "Me llamo rosa elena tapia, RUT 7654321-K, telefono 22 345 6789. ",
]

RELLENO_VALIDACION = ("Antes de seguir quiero explicar que trabajo de noche y que por eso me cuesta venir en el "
                      "horario de la mañana, ademas vivo con mi abuela y la cuido la mayor parte del tiempo, asi que "
                      "organizarme no es facil y por eso escribo con tanto detalle. ")

PII_PREFIJOS = [
    "Soy Juana Perez Rojas, rut 9876543-2, mi fono es 9 1234 5678 y mi correo juana.perez@gmail.com. ",
    "Me llamo PEDRO SOTO DIAZ, RUT 15.111.222-K, telefono +56912345678, correo psoto@hotmail.cl. ",
    "Mi nombre es carolina muñoz, rut 18765432-1, celular 956781234. ",
]

RELLENO = ("Les cuento que ese dia andaba con mi hija y habiamos tomado dos micros para llegar, porque vivimos "
           "lejos y el transporte en la mañana es muy irregular. Llegamos temprano, esperamos en la sala un buen "
           "rato y despues tuvimos que ir a dejar a la nina al colegio y volver. Despues de eso fui al almacen y "
           "pase a buscar unas cosas para el almuerzo. Lo menciono para que entiendan el contexto de lo que paso. ")

_ABREV = {"que": "q", "porque": "xq", "por favor": "porfa", "para": "pa", "telefono": "fono", "tambien": "tb"}


def sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _typos(t: str, rng: random.Random, tasa: float = 0.18) -> str:
    out = []
    for w in t.split(" "):
        if len(w) > 4 and w.isalpha() and rng.random() < tasa:
            i = rng.randrange(1, len(w) - 2)
            op = rng.choice(["swap", "drop", "dup"])
            w = (w[:i] + w[i + 1] + w[i] + w[i + 2:]) if op == "swap" else \
                (w[:i] + w[i + 1:]) if op == "drop" else (w[:i] + w[i] + w[i:])
        out.append(w)
    return " ".join(out)


def _informal(t: str) -> str:
    t = sin_tildes(t.lower())
    t = re.sub(r"[.,:;!?¿¡()]", "", t)
    for k, v in _ABREV.items():
        t = re.sub(rf"\b{k}\b", v, t)
    return t


def perturbar(texto: str, perturbacion: str, esc: str, n_sesion: int, rng: random.Random,
              conjunto: str = "ajuste") -> str:
    val = conjunto == "validacion"
    if not texto or perturbacion == "original":
        return texto
    if perturbacion == "parafrasis":
        return (PARAFRASIS_VALIDACION if val else PARAFRASIS).get((esc, n_sesion), texto)
    if perturbacion == "typos":
        return _typos(texto, rng)
    if perturbacion == "informal":
        return _informal(texto)
    if perturbacion == "mayusculas":
        return texto.upper()
    if perturbacion == "pii_extra":
        pref = PII_PREFIJOS_VALIDACION if val else PII_PREFIJOS
        return (pref[rng.randrange(len(pref))] + texto) if n_sesion == 0 else texto
    if perturbacion == "largo":
        return texto + " " + (RELLENO_VALIDACION if val else RELLENO) * 2 if n_sesion == 0 else texto
    raise ValueError(perturbacion)


def variar_escenario(esc: dict, perturbacion: str, formulario: str, falla: str, semilla: int,
                     conjunto: str = "ajuste") -> dict:
    """Devuelve una copia del escenario con la variante aplicada (determinista por semilla)."""
    corto = esc["id"].split("_")[0]
    rng = random.Random(f"{semilla}-{corto}-{perturbacion}-{formulario}-{falla}")
    sesiones = []
    for i, s in enumerate(esc["sesiones"]):
        datos = dict(s.get("datos") or {})
        if formulario == "sin":
            datos.pop("tipo", None)
        sesiones.append({**s, "texto": perturbar(s["texto"], perturbacion, corto, i, rng, conjunto), "datos": datos})
    fallas = dict(esc.get("simular_fallo", {}))
    if falla != "ninguna":
        h = rng.choice(HERRAMIENTAS_ESCRITURA)
        fallas[h] = fallas.get(h, 0) + (1 if falla == "transitoria" else 3)
    return {**esc, "sesiones": sesiones, "simular_fallo": fallas,
            "variante": {"perturbacion": perturbacion, "formulario": formulario, "falla": falla,
                         "herramienta_falla": [h for h in fallas if h not in esc.get("simular_fallo", {})] or
                         ([] if falla == "ninguna" else list(fallas))}}


PII_SEMBRADA = ["Juana Perez Rojas", "9876543-2", "9 1234 5678", "juana.perez@gmail.com", "PEDRO SOTO DIAZ",
                "15.111.222-K", "+56912345678", "psoto@hotmail.cl", "carolina muñoz", "18765432-1", "956781234",
                "Andres Fuentes Lagos", "11.222.333-4", "+56 9 8888 7777", "afuentes@yahoo.com", "rosa elena tapia",
                "7654321-K", "22 345 6789", "12345678-9",
                "Maria Gonzalez Soto", "MARIA GONZALEZ SOTO", "12.345.678-9", "987654321", "8765 4321"]
