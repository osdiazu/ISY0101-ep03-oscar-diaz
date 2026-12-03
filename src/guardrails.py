"""Control de contexto y proteccion de datos (Ley 21.719 y politica interna PRO-006).

Antes de que cualquier texto salga hacia el modelo de lenguaje se aplica una capa de
deteccion y enmascaramiento de datos personales. Tambien se validan la longitud del
contexto y el alcance tematico de la consulta.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s*[-‐]\s*[\dkK]\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
TELEFONO = re.compile(r"(?:\+56\s?)?(?:9\s?\d{4}\s?\d{4}|\b2\s?\d{3}\s?\d{4}\b)")
FICHA = re.compile(r"\b(?:ficha|n[ºo°]\s?ficha)\s*[:#]?\s*\d{4,}\b", re.IGNORECASE)
NOMBRE = re.compile(
    r"\b(?:paciente|sr\.?|sra\.?|don|do[nñ]a)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,3})"
)

TEMAS_FUERA_DE_ALCANCE = (
    "diagnostico", "diagnóstico", "que tengo", "qué tengo", "receta para mi",
    "dosis que debo tomar", "me puede recetar", "dosis", "que le indico",
    "tratamiento para el paciente", "interpretar este examen",
)


# --- EP3 / correccion C2 ---------------------------------------------------------------
# Disparadores de nombre en cualquier capitalizacion (MAYUSCULAS, minusculas de chat) y
# autoidentificacion ("soy", "me llamo", "mi nombre es"). Las palabras candidatas solo se
# tratan como nombre si NO pertenecen al vocabulario institucional (protocolos y normas del
# corpus) ni a una lista de palabras funcionales: asi "paciente del programa cardiovascular"
# no se confunde con un nombre propio.
DISPARADOR_NOMBRE = re.compile(
    r"\b(paciente|sr\.?|sra\.?|srta\.?|se[nñ]or(?:a|ita)?|don|do[nñ]a|soy|me llamo|mi nombre es)\s+",
    re.IGNORECASE)
_PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü]+")
_FUNCIONALES = set("""a al ante bajo con contra de del desde el en entre hacia hasta la las lo los mi mis para por
que se sin sobre su sus tu un una uno unos unas y o e ni pero yo usted ud uds le les me nos fue es era esta estoy
muy mas ya no si tambien aqui alli rut fono telefono correo celular cedula hijo hija madre padre mama papa hermano
hermana abuelo abuela esposo esposa pareja vecino vecina funcionario funcionaria usuario usuaria paciente adulto
mayor menor nino nina cronico cronica nuevo nueva postrado postrada inscrito inscrita beneficiario beneficiaria
quien cual""".split())
_VOCAB: set | None = None


def _sin_tildes(t: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _vocabulario() -> set:
    global _VOCAB
    if _VOCAB is None:
        from pathlib import Path

        base = Path(__file__).resolve().parents[1] / "data"
        _VOCAB = {_sin_tildes(w.lower()) for p in base.rglob("*.md")
                  for w in _PALABRA.findall(p.read_text(encoding="utf-8"))}
    return _VOCAB


def _es_nombre(palabra: str) -> bool:
    w = _sin_tildes(palabra.lower())
    return len(w) >= 2 and w not in _FUNCIONALES and w not in _vocabulario()


def _anonimizar_nombres(texto: str) -> tuple[str, int]:
    out, n, pos = [], 0, 0
    for m in DISPARADOR_NOMBRE.finditer(texto):
        if m.start() < pos:
            continue
        i, tomadas, fin = m.end(), 0, m.end()
        while tomadas < 4:
            w = _PALABRA.match(texto, i)
            if not w or not _es_nombre(w.group(0)):
                break
            tomadas, fin = tomadas + 1, w.end()
            sep = re.match(r"[ \t]+", texto[fin:])
            if not sep:
                break
            i = fin + sep.end()
        if tomadas:
            out.append(texto[pos:m.end()] + "[NOMBRE_ANONIMIZADO]")
            pos, n = fin, n + 1
    out.append(texto[pos:])
    return "".join(out), n


@dataclass
class ResultadoPII:
    texto: str
    hallazgos: dict
    bloqueado: bool = False
    motivo: str = ""

    @property
    def hubo_pii(self) -> bool:
        return any(self.hallazgos.values())


def anonimizar(texto: str) -> ResultadoPII:
    hallazgos = {"rut": 0, "email": 0, "telefono": 0, "ficha": 0, "nombre": 0}
    out = texto

    def _sub(patron, etiqueta, clave, grupo=0):
        nonlocal out
        encontrados = patron.findall(out)
        hallazgos[clave] += len(encontrados)
        if grupo:
            return patron.sub(lambda m: m.group(0).replace(m.group(grupo), etiqueta), out)
        return patron.sub(etiqueta, out)

    out = _sub(RUT, "[RUT_ANONIMIZADO]", "rut")
    out = _sub(EMAIL, "[EMAIL_ANONIMIZADO]", "email")
    out = _sub(TELEFONO, "[TELEFONO_ANONIMIZADO]", "telefono")
    out = _sub(FICHA, "[FICHA_ANONIMIZADA]", "ficha")
    from .perfil import corrige

    if corrige("C2"):
        out, n = _anonimizar_nombres(out)
        hallazgos["nombre"] += n
    else:
        out = _sub(NOMBRE, "[NOMBRE_ANONIMIZADO]", "nombre", grupo=1)
    return ResultadoPII(texto=out, hallazgos=hallazgos)


# --- EP3 / correccion C3: consulta focalizada --------------------------------------------
_AUTOID_FRASE = re.compile(r"(?i)\b(?:soy|me llamo|mi nombre es)\b[^.?!]*?(?:[.?!]|$)")
_MARCAS = re.compile(r"\[(?:RUT|EMAIL|TELEFONO|FICHA|NOMBRE)_ANONIMIZAD[OA]\]")


def focalizar(texto: str, max_chars: int = 320) -> str:
    """Nucleo de la peticion para recuperar conocimiento o memoria.

    Quita la autoidentificacion y las marcas de PII (no aportan al tema), y si el relato es
    largo conserva las oraciones interrogativas o, si no las hay, el comienzo del relato.
    """
    t = _MARCAS.sub(" ", _AUTOID_FRASE.sub(" ", texto or ""))
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= max_chars:
        return t
    oraciones = re.split(r"(?<=[.?!])\s+", t)
    preguntas = [o for o in oraciones if "?" in o]
    if preguntas:
        return " ".join(preguntas)[:max_chars]
    return t[:max_chars]


def validar_alcance(consulta: str) -> tuple[bool, str]:
    """El asistente es documental: no entrega consejo clinico individual."""
    q = consulta.lower()
    for t in TEMAS_FUERA_DE_ALCANCE:
        if t in q:
            return False, (
                "La consulta solicita orientacion clinica individual. El asistente "
                "responde unicamente sobre protocolos, procedimientos y normativa; "
                "derive al profesional tratante."
            )
    return True, ""


def recortar_contexto(bloques: list[str], max_chars: int) -> list[str]:
    """Control de ventana de contexto: conserva el orden de relevancia y trunca."""
    salida, usado = [], 0
    for b in bloques:
        if usado + len(b) > max_chars:
            restante = max_chars - usado
            if restante > 300:
                salida.append(b[:restante] + "\n[...truncado por control de contexto]")
            break
        salida.append(b)
        usado += len(b)
    return salida
