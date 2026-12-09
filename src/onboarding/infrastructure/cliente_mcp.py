import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

SERVIDOR = Path(__file__).resolve().parents[2] / "servidor_mcp.py"


class ClienteMCP:
    def __init__(self, proceso):
        self.proceso = proceso
        self.numero = 0

    def enviar(self, mensaje):
        self.proceso.stdin.write(json.dumps({"jsonrpc": "2.0", **mensaje}) + "\n")
        self.proceso.stdin.flush()

    def rpc(self, metodo, params):
        self.numero += 1
        self.enviar({"id": self.numero, "method": metodo, "params": params})
        linea = self.proceso.stdout.readline()
        if not linea:
            raise RuntimeError("El servidor MCP cerró la conexión.")
        res = json.loads(linea)
        if res.get("id") != self.numero or res.get("jsonrpc") != "2.0":
            raise RuntimeError("Respuesta MCP inesperada.")
        if "error" in res:
            raise ValueError(res["error"]["message"])
        return res["result"]

    def listar(self):
        return self.rpc("tools/list", {})["tools"]

    def llamar(self, nombre, parametros):
        res = self.rpc("tools/call", {"name": nombre, "arguments": parametros})
        texto = res["content"][0]["text"]
        if res.get("isError"):
            raise ValueError(texto)
        return json.loads(texto)


@contextmanager
def sesion(db: Path, usuario: str, rol: str):
    with subprocess.Popen(
        [
            sys.executable,
            str(SERVIDOR),
            "--db",
            str(db),
            "--usuario",
            usuario,
            "--rol",
            rol,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as proceso:
        try:
            cliente = ClienteMCP(proceso)
            negociado = cliente.rpc(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "onboarding-cli", "version": "1.0"},
                },
            )
            if negociado["protocolVersion"] != "2025-06-18":
                raise RuntimeError("Versión MCP incompatible.")
            cliente.enviar({"method": "notifications/initialized"})
            yield cliente
        finally:
            proceso.stdin.close()
            try:
                proceso.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proceso.kill()
