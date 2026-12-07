"""CLI de PE3. La identidad de rol de esta CLI es demostrativa."""

import argparse
import json
import os
import sys
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError

from onboarding.application.rag import RAG
from onboarding.domain.models import Entrada, Rol
from onboarding.domain.ports import ErrorProveedor
from onboarding.domain.rag import Seleccion
from onboarding.infrastructure.chroma_rag import (
    ALMACEN,
    DOCUMENTOS,
    RAIZ,
    IndiceChroma,
    ingestar,
)
from onboarding.infrastructure.openai_llm import ModeloOpenAI


def resumen_ingesta(col, tamano, solape):
    # Muestra administrativa de ingesta; el camino de búsqueda siempre lleva ACL.
    muestra = col.get(limit=1, include=["metadatas"])
    return {
        "coleccion": col.name,
        "fragmentos": col.count(),
        "tamano": tamano,
        "solape": solape,
        "fragmento_id": muestra["ids"][0],
        "metadatos": muestra["metadatas"][0],
    }


def ejecutar() -> dict | list:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--almacen", type=Path, default=ALMACEN)
    sub = args.add_subparsers(dest="accion", required=True)
    carga = sub.add_parser("ingestar")
    carga.add_argument("--documentos", type=Path, default=DOCUMENTOS)
    carga.add_argument("--tamano", type=int, default=430)
    carga.add_argument("--solape", type=int, default=60)
    busqueda = sub.add_parser("buscar")
    busqueda.add_argument("--k", type=int, default=3)
    busqueda.add_argument("--solo-vectorial", action="store_true")
    respuesta = sub.add_parser("responder")
    for cmd in (busqueda, respuesta):
        cmd.add_argument("--rol", choices=[r.value for r in Rol], required=True)
        cmd.add_argument("--consulta", required=True)
    op = args.parse_args()
    if op.accion == "ingestar":
        col = ingestar(
            op.documentos, almacen=op.almacen, tamano=op.tamano, solape=op.solape
        )
        return resumen_ingesta(col, op.tamano, op.solape)
    indice = IndiceChroma.abrir(op.almacen)
    entrada = Entrada(consulta=op.consulta, rol=Rol(op.rol))
    if op.accion == "buscar":
        return [
            asdict(f)
            for f in RAG(indice).buscar(
                entrada.consulta, entrada.rol, op.k, hibrida=not op.solo_vectorial
            )
        ]
    load_dotenv(RAIZ / ".env")
    with ExitStack() as stack:
        modelo = None
        if clave := os.getenv("OPENAI_API_KEY", "").strip():
            cliente = stack.enter_context(
                OpenAI(
                    api_key=clave,
                    base_url="https://api.openai.com/v1",
                    timeout=30,
                    max_retries=0,
                )
            )
            modelo = ModeloOpenAI(cliente, Seleccion)
        return RAG(indice, modelo).responder(entrada).model_dump(mode="json")


if __name__ == "__main__":
    try:
        resultado = ejecutar()
    except ErrorProveedor as exc:
        print(
            json.dumps(
                {"error": {"codigo": exc.codigo, "mensaje": str(exc)}},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        sys.exit(1)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        sys.exit(f"No se pudo completar la operación: {exc}")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
