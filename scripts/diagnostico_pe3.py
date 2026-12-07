"""Diagnóstico independiente de la implementación; usa el puerto de colección y vectores reales de macOS."""

import json
import math
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from functools import cache
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "pruebas")]
from evaluar_pe3 import medir_config
from test_permisos_pe3 import PermisosChroma

from onboarding.application.rag import RAG
from onboarding.domain.models import Entrada, Rol
from onboarding.infrastructure.chroma_rag import DOCUMENTOS, IndiceChroma, cargar
from rag import resumen_ingesta


@cache
def vectores(textos):
    js = """ObjC.import("NaturalLanguage"); function run(argv) {const m=$.NLEmbedding.sentenceEmbeddingForLanguage("es"); return JSON.stringify(argv.map(s=>ObjC.deepUnwrap(m.vectorForString(s))));}"""
    with tempfile.NamedTemporaryFile(suffix=".js", mode="w") as f:
        f.write(js)
        f.flush()
        return json.loads(
            subprocess.check_output(
                ["osascript", "-l", "JavaScript", f.name, *textos], text=True
            )
        )


class ColeccionReferencia:
    def __init__(self, registros):
        self.name = "referencia-sqlite"
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE docs(id,texto,meta,vector)")
        vs = vectores(tuple(f.texto for f, _ in registros))
        self.db.executemany(
            "INSERT INTO docs VALUES(?,?,?,?)",
            [
                (f.fragmento_id, f.texto, json.dumps(m), json.dumps(v))
                for (f, m), v in zip(registros, vs)
            ],
        )

    def count(self):
        return self.db.execute("select count(*) from docs").fetchone()[0]

    def _filas(self, where):
        if not where:
            return self.db.execute("SELECT * FROM docs").fetchall()
        ((k, v),) = where.items()
        return self.db.execute(
            "SELECT * FROM docs WHERE json_extract(meta,?)=?", ("$." + k, v)
        ).fetchall()

    def get(self, where=None, include=None, limit=None):
        rows = self._filas(where)[:limit]
        return {
            "ids": [r[0] for r in rows],
            "documents": [r[1] for r in rows],
            "metadatas": [json.loads(r[2]) for r in rows],
        }

    def query(self, query_texts, n_results, where, include):
        (v,) = vectores(tuple(query_texts))

        def distancia(row):
            w = json.loads(row[3])
            return 1 - sum(x * y for x, y in zip(v, w)) / (
                math.sqrt(sum(x * x for x in v)) * math.sqrt(sum(x * x for x in w))
            )

        rows = sorted(self._filas(where), key=distancia)[:n_results]
        return {
            "ids": [[r[0] for r in rows]],
            "documents": [[r[1] for r in rows]],
            "metadatas": [[json.loads(r[2]) for r in rows]],
            "distances": [[distancia(r) for r in rows]],
        }


def main():
    preguntas = json.loads((ROOT / "docs/preguntas_pe3.json").read_text())
    reporte = {
        "backend": "SQLite de control + NLEmbedding español (640 dimensiones)",
        "configuraciones": [],
    }
    for tam, sol in ((220, 25), (430, 60)):
        col = ColeccionReferencia(cargar(DOCUMENTOS, tam, sol))
        rag = RAG(IndiceChroma(col))
        cfg = {**resumen_ingesta(col, tam, sol), **medir_config(rag, preguntas)}
        reporte["configuraciones"].append(cfg)
        print(
            tam,
            sol,
            cfg["fragmentos"],
            cfg["resumen"],
            [(f["id"], f["hibrida"][0], f["vectorial"][0]) for f in cfg["filas"][:6]],
        )
    reporte["ingesta"] = resumen_ingesta(col, 430, 60)
    for clave, p in (("con_fuentes", preguntas[0]), ("sin_evidencia", preguntas[6])):
        reporte[clave] = rag.responder(
            Entrada(consulta=p["consulta"], rol=Rol(p["rol"]))
        ).model_dump(mode="json")

    class PermisosReferencia(PermisosChroma):
        @classmethod
        def setUpClass(cls):
            cls.col = col
            cls.indice = IndiceChroma(col)

    salida = StringIO()
    tester = unittest.TextTestRunner(stream=salida, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(PermisosReferencia)
    )
    print(salida.getvalue())
    assert tester.wasSuccessful()
    reporte["tests"] = salida.getvalue()
    (ROOT / "evidencia").mkdir(exist_ok=True)
    print(json.dumps(reporte["ingesta"], ensure_ascii=False))
    (ROOT / "evidencia/pe3-referencia.json").write_text(
        json.dumps(reporte, ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    main()
