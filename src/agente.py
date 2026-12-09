"""Agente supervisado del piloto comercial. Ejecución local, una identidad de demo por hilo."""

import argparse
import fcntl
import hashlib
import json
import os
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from openai import OpenAI

from onboarding.application.agente import construir
from onboarding.application.rag import RAG
from onboarding.domain.agente import Plan
from onboarding.domain.models import Entrada, Rol
from onboarding.domain.rag import Seleccion
from onboarding.infrastructure.chroma_rag import RAIZ, IndiceChroma
from onboarding.infrastructure.cliente_mcp import sesion
from onboarding.infrastructure.crm_sqlite import CRM
from onboarding.infrastructure.openai_llm import ModeloOpenAI


def limite(s):
    n = int(s)
    if not 1 <= n <= 30:
        raise argparse.ArgumentTypeError("Elegí entre 1 y 30 pasos.")
    return n


def ejecutar():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, default=RAIZ / ".agente")
    p.add_argument("--usuario", default="bd-demo")
    p.add_argument("--rol", choices=[r.value for r in Rol], default="sales")
    cmd = p.add_subparsers(dest="accion", required=True)
    nueva = cmd.add_parser("consultar")
    nueva.add_argument("--consulta", required=True)
    nueva.add_argument("--una-vez", action="store_true", help="Reutiliza el resultado del evento si se reentregó.")
    nueva.add_argument("--max-pasos", type=limite, default=3)
    retomar = cmd.add_parser("retomar")
    retomar.add_argument("--decision", choices=["aprobar", "rechazar"], required=True)
    ver = cmd.add_parser("ver")
    continuar = cmd.add_parser(
        "continuar", help="Retoma trabajo pendiente tras un corte del proceso."
    )
    for c in (nueva, retomar, ver, continuar):
        c.add_argument("--thread-id", required=True)
    cmd.add_parser("mermaid")
    a = p.parse_args()
    a.datos.mkdir(parents=True, exist_ok=True)
    usuario = {"id": a.usuario, "rol": a.rol}
    load_dotenv(RAIZ / ".env")
    with ExitStack() as stack:
        sql = stack.enter_context(
            SqliteSaver.from_conn_string(str(a.datos / "checkpoints.sqlite"))
        )
        db = a.datos / "crm.sqlite"
        cliente = stack.enter_context(sesion(db, a.usuario, a.rol))
        api = None
        if clave := os.getenv("OPENAI_API_KEY", "").strip():
            api = stack.enter_context(
                OpenAI(
                    api_key=clave,
                    base_url="https://api.openai.com/v1",
                    timeout=30,
                    max_retries=0,
                )
            )

        def buscar(entrada):
            return RAG(
                IndiceChroma.abrir(), ModeloOpenAI(api, Seleccion) if api else None
            ).responder(entrada)

        grafo = construir(
            sql, cliente, CRM(db), buscar, ModeloOpenAI(api, Plan) if api else None
        )
        if a.accion == "mermaid":
            return grafo.get_graph().draw_mermaid()
        # Serializa operaciones del mismo hilo, incluso entre dos procesos CLI.
        candado = a.datos / (hashlib.sha256(a.thread_id.encode()).hexdigest() + ".lock")
        lock = stack.enter_context(candado.open("a"))
        fcntl.flock(lock, fcntl.LOCK_EX)
        cfg = {"configurable": {"thread_id": a.thread_id}, "recursion_limit": 100}
        snapshot = grafo.get_state(cfg)
        previo = snapshot.values
        if previo and previo["usuario"] != usuario:
            raise ValueError("El hilo pertenece a otra identidad de demo.")
        if a.accion == "consultar" and a.una_vez and previo:
            if previo["mensajes"][0]["contenido"] != a.consulta.strip():
                raise ValueError("Este evento ya está asociado a otro mensaje.")
            if snapshot.next and not snapshot.interrupts:
                grafo.invoke(None, cfg)
        elif a.accion == "consultar":
            if snapshot.next:
                raise ValueError("El hilo tiene una ejecución pendiente.")
            entrada = Entrada(consulta=a.consulta, rol=Rol(a.rol))
            grafo.invoke(
                {
                    "mensajes": [
                        *previo.get("mensajes", []),
                        {"rol": "usuario", "contenido": entrada.consulta},
                    ],
                    "usuario": usuario,
                    "pasos": 0,
                    "max_pasos": a.max_pasos,
                    "turno": uuid4().hex,
                    "plan": None,
                    "lecturas": [],
                    "pendiente_aprobacion": None,
                    "herramienta": "",
                    "parametros": {},
                    "conclusion": "",
                    "traza": [],
                },
                cfg,
            )
        elif a.accion == "retomar":
            if not snapshot.interrupts:
                raise ValueError("El hilo no tiene una decisión pendiente.")
            grafo.invoke(Command(resume=a.decision == "aprobar"), cfg)
        elif a.accion == "continuar":
            if snapshot.interrupts:
                raise ValueError("La ejecución requiere una decisión con retomar.")
            if not snapshot.next:
                raise ValueError("El hilo no tiene trabajo pendiente.")
            grafo.invoke(None, cfg)
        elif not previo:
            raise ValueError("El hilo no existe.")
        estado = grafo.get_state(cfg)
        return {
            "thread_id": a.thread_id,
            "usuario": estado.values["usuario"],
            "pasos": estado.values["pasos"],
            "max_pasos": estado.values["max_pasos"],
            "traza": estado.values["traza"],
            "pendiente_aprobacion": next((i.value for i in estado.interrupts), None),
            "respuesta": estado.values["conclusion"] or None,
            "mensajes": estado.values["mensajes"],
        }


if __name__ == "__main__":
    try:
        valor = ejecutar()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print(
        valor
        if isinstance(valor, str)
        else json.dumps(valor, ensure_ascii=False, indent=2)
    )
