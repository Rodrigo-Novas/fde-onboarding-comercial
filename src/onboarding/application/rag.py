import json
import logging
import math
import re
import unicodedata
from collections import Counter
from dataclasses import replace
from pathlib import Path

from pydantic import ValidationError

from ..domain.models import Entrada, Estado, Rol
from ..domain.ports import ErrorProveedor, ModeloLenguaje
from ..domain.rag import Fragmento, Fuente, Indice, SalidaRAG, Seleccion

STOP = frozenset(
    [
        "a",
        "al",
        "ante",
        "como",
        "con",
        "contiene",
        "cual",
        "cuales",
        "cuanto",
        "de",
        "del",
        "dentro",
        "el",
        "en",
        "entre",
        "es",
        "esa",
        "ese",
        "esta",
        "este",
        "exige",
        "hay",
        "la",
        "las",
        "lo",
        "los",
        "mi",
        "para",
        "por",
        "que",
        "quien",
        "se",
        "sera",
        "si",
        "sin",
        "sobre",
        "su",
        "sus",
        "un",
        "una",
        "y",
    ]
)
CODIGO = re.compile(r"\b[A-Z0-9]+(?:-[A-Z0-9]+)+\b", re.IGNORECASE)
PLANTILLA = Path(__file__).with_name("rag_system.txt").read_text()


def palabras(texto: str) -> list[str]:
    normal = unicodedata.normalize("NFKD", texto.casefold())
    normal = "".join(c for c in normal if not unicodedata.combining(c))
    return [t for t in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", normal) if t not in STOP]


def codigos(texto: str) -> set[str]:
    return {m.upper() for m in CODIGO.findall(texto) if any(c.isdigit() for c in m)}


def ranking_bm25(consulta: str, corpus: list[Fragmento]) -> list[str]:
    terminos = set(palabras(consulta))
    bolsas = [Counter(palabras(f.seccion + " " + f.texto)) for f in corpus]
    frecuencia = Counter(t for bolsa in bolsas for t in bolsa)
    longitud_media = sum(b.total() for b in bolsas) / len(bolsas) or 1
    resultados = []
    for f, bolsa in zip(corpus, bolsas):
        valor = 0.0
        for t in terminos & bolsa.keys():
            idf = math.log1p(
                (len(bolsas) - frecuencia[t] + 0.5) / (frecuencia[t] + 0.5)
            )
            norm = 1.2 * (0.25 + 0.75 * bolsa.total() / longitud_media)
            valor += idf * bolsa[t] * 2.2 / (bolsa[t] + norm)
        if valor:
            resultados.append((valor, f.fragmento_id))
    return [i for _, i in sorted(resultados, key=lambda par: (-par[0], par[1]))]


def abstenerse() -> SalidaRAG:
    return SalidaRAG(
        estado=Estado.sin_evidencia,
        respuesta="Información insuficiente en las fuentes autorizadas. Consultá al responsable del proceso.",
        borrador=None,
        requiere_humano=True,
        fuentes=[],
    )


class RAG:
    def __init__(self, indice: Indice, modelo: ModeloLenguaje | None = None):
        self.indice = indice
        self.modelo = modelo

    def buscar(
        self, consulta: str, usuario: Rol, k: int = 3, *, hibrida: bool = True
    ) -> list[Fragmento]:
        if k < 1:
            raise ValueError("k debe ser positivo.")
        rol = Rol(usuario)
        corpus = self.indice.autorizados(rol)
        if not corpus:
            return []
        densa = self.indice.vectorial(
            consulta, rol, min(len(corpus), max(12, k) if hibrida else k)
        )
        if not hibrida:
            return densa
        lexico = ranking_bm25(consulta, corpus)
        por_id = {f.fragmento_id: f for f in corpus}
        puntos: Counter[str] = Counter()
        for ranking in ([f.fragmento_id for f in densa], lexico):
            for puesto, i in enumerate(ranking, 1):
                puntos[i] += 1 / (60 + puesto)
        referencias = codigos(consulta)
        for i in puntos:
            if referencias and referencias <= codigos(por_id[i].texto):
                puntos[i] += 1  # Prioridad de un identificador completo solicitado.
        mejores = sorted(puntos, key=lambda i: (-puntos[i], i))[:k]
        return [replace(por_id[i], puntaje=puntos[i]) for i in mejores]

    def responder(self, entrada: Entrada) -> SalidaRAG:
        fragmentos = self.buscar(entrada.consulta, entrada.rol)
        referencias = codigos(entrada.consulta)
        if referencias:
            fragmentos = [f for f in fragmentos if referencias <= codigos(f.texto)]
        terminos = set(palabras(entrada.consulta))
        if not any(
            terminos.intersection(palabras(f.texto + " " + f.seccion))
            for f in fragmentos
        ):
            return abstenerse()
        # Para definiciones con un único código, una ficha puede contestar literalmente.
        if len(referencias) == 1 and re.search(
            r"\b(significa|identifica)\b", entrada.consulta, re.IGNORECASE
        ):
            codigo = next(iter(referencias))
            patron = (
                rf"(?:^|(?<=[.!?])\s+)({re.escape(codigo)} identifica [^.!?]+[.!?])"
            )
            for f in fragmentos:
                m = re.search(patron, f.texto, re.IGNORECASE)
                if m:
                    return self.con_fuentes(
                        [
                            Fuente(
                                documento=f.documento,
                                seccion=f.seccion,
                                fragmento_id=f.fragmento_id,
                                cita=m.group(1),
                            )
                        ]
                    )
        if self.modelo is None:
            raise ErrorProveedor(
                "configuracion", "Esta consulta requiere un proveedor LLM."
            )
        contexto = {f.fragmento_id: f for f in fragmentos}
        datos = json.dumps(
            {
                "consulta": entrada.consulta,
                "fragmentos": [
                    {
                        "fragmento_id": f.fragmento_id,
                        "documento": f.documento,
                        "seccion": f.seccion,
                        "texto": f.texto,
                    }
                    for f in fragmentos
                ],
            },
            ensure_ascii=False,
        )
        sistema = PLANTILLA
        for _ in range(2):
            respuesta = self.modelo.responder(sistema, datos)
            if respuesta.rechazo:
                return abstenerse()
            try:
                seleccion = Seleccion.model_validate_json(respuesta.texto)
                fuentes = []
                for cita in seleccion.citas:
                    f = contexto.get(cita.fragmento_id)
                    if not f or not cita.cita.strip() or cita.cita not in f.texto:
                        raise ValueError(
                            "La cita no coincide con el fragmento autorizado."
                        )
                    fuentes.append(
                        Fuente(
                            documento=f.documento,
                            seccion=f.seccion,
                            **cita.model_dump(),
                        )
                    )
                return self.con_fuentes(fuentes) if fuentes else abstenerse()
            except (ValidationError, ValueError):
                logging.getLogger(__name__).warning("Selección de fuentes inválida.")
                sistema = (
                    PLANTILLA
                    + "\nCorregí los identificadores, la literalidad y el largo total de las citas (10 a 600 caracteres)."
                )
        return abstenerse()

    @staticmethod
    def con_fuentes(fuentes: list[Fuente]) -> SalidaRAG:
        return SalidaRAG(
            estado=Estado.orientacion,
            respuesta=" ".join(f.cita for f in fuentes),
            borrador=None,
            requiere_humano=False,
            fuentes=fuentes,
        )
