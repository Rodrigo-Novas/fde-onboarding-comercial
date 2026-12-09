"""Servidor local MCP de herramientas por stdio, versión negociada 2025-06-18."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from onboarding.domain.agente import Escritura, Lectura
from onboarding.infrastructure.legacy_http import conectar_legacy

VERSION = "2025-06-18"
HERRAMIENTAS = [
    {
        "name": "consultar_oportunidad",
        "description": "Lee cliente, próximo seguimiento y versión actual de una oportunidad por ID. Solo lectura, para Sales.",
        "inputSchema": Lectura.model_json_schema(),
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "registrar_seguimiento",
        "description": "Actualiza el próximo seguimiento de una oportunidad de Sales. Exige aprobación humana para el texto, versión y operación exactos.",
        "inputSchema": Escritura.model_json_schema(),
        "annotations": {"readOnlyHint": False, "idempotentHint": True},
    },
]


class FalloRPC(Exception):
    def __init__(self, codigo, mensaje):
        self.codigo = codigo
        super().__init__(mensaje)


class Servidor:
    def __init__(self, crm, usuario, rol):
        self.crm, self.usuario, self.rol = crm, usuario, rol
        self.iniciado = self.listo = False

    def ejecutar(self, metodo, params):
        if metodo == "initialize":
            if self.iniciado or not isinstance(params.get("protocolVersion"), str):
                raise FalloRPC(-32602, "Inicialización inválida")
            self.iniciado = True
            return {
                "protocolVersion": VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "crm-onboarding", "version": "1.0"},
            }
        if metodo == "notifications/initialized":
            self.listo = self.iniciado
            return {}
        if metodo == "ping":
            return {}
        if not self.listo:
            raise FalloRPC(-32600, "Sesión MCP sin inicializar")
        if metodo == "tools/list":
            return {"tools": HERRAMIENTAS if self.rol == "sales" else []}
        if metodo != "tools/call":
            raise FalloRPC(-32601, "Método desconocido")
        nombre = params.get("name")
        if self.rol != "sales" or nombre not in {h["name"] for h in HERRAMIENTAS}:
            raise FalloRPC(-32602, "Herramienta no disponible")
        try:
            args = params.get("arguments", {})
            if nombre == "consultar_oportunidad":
                resultado = self.crm.leer(Lectura.model_validate(args))
            else:
                resultado = self.crm.registrar(
                    Escritura.model_validate(args), self.usuario
                )
            return {
                "content": [
                    {"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}
                ],
                "isError": False,
            }
        except (ValueError, ValidationError) as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}

    def procesar(self, linea):
        ident = None
        try:
            try:
                msg = json.loads(linea)
            except ValueError:
                raise FalloRPC(-32700, "JSON inválido") from None
            if (
                not isinstance(msg, dict)
                or msg.get("jsonrpc") != "2.0"
                or not isinstance(msg.get("method"), str)
            ):
                raise FalloRPC(-32600, "Petición inválida")
            notificacion = "id" not in msg
            ident = msg.get("id")
            if notificacion:
                if msg["method"] == "notifications/initialized":
                    self.ejecutar(msg["method"], {})
                return None
            if type(ident) not in (str, int):
                ident = None
                raise FalloRPC(-32600, "El id de petición MCP debe ser entero o texto")
            params = msg.get("params", {})
            if not isinstance(params, dict):
                raise FalloRPC(-32602, "Parámetros inválidos")
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": self.ejecutar(msg["method"], params),
            }
        except FalloRPC as exc:
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "error": {"code": exc.codigo, "message": str(exc)},
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--usuario", required=True)
    parser.add_argument(
        "--rol", choices=["sales", "compliance", "legales"], required=True
    )
    args = parser.parse_args()
    with conectar_legacy(args.db) as legacy:
        servidor = Servidor(legacy, args.usuario, args.rol)
        for linea in sys.stdin:
            respuesta = servidor.procesar(linea)
            if respuesta is not None:
                print(json.dumps(respuesta, ensure_ascii=False), flush=True)
