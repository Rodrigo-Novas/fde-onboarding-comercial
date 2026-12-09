"""Servidor WSGI del CRM ficticio. OAuth2 de cliente confidencial con tokens opacos."""

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import time
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs


from ..domain.agente import Escritura, Lectura
from .crm_sqlite import CRM

MAX_BODY = 65536
TOKEN_TTL = 300
CLIENTES = {"mcp-lector": "lectura", "mcp-editor": "escritura"}


def claves_locales(carpeta: Path) -> dict:
    """Publicación atómica de secretos de demo, compartidos solo por sus procesos locales."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "pe5-claves.json"
    if not ruta.exists():
        with tempfile.NamedTemporaryFile(mode="w", dir=carpeta, delete=False) as f:
            json.dump(
                {k: secrets.token_urlsafe(32) for k in (*CLIENTES, "webhook", "canal")},
                f,
            )
        try:
            os.link(f.name, ruta)
        except FileExistsError:
            pass
        finally:
            os.unlink(f.name)
    return json.loads(ruta.read_text())


class FalloHTTP(Exception):
    def __init__(self, estado, mensaje):
        self.estado = estado
        super().__init__(mensaje)


def cuerpo(env):
    try:
        n = int(env.get("CONTENT_LENGTH") or 0)
    except ValueError:
        raise FalloHTTP(400, "longitud_invalida") from None
    if not 0 <= n <= MAX_BODY:
        raise FalloHTTP(413, "cuerpo_demasiado_grande")
    return env["wsgi.input"].read(n)


def aplicacion(rutas):
    def wsgi(env, inicio):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Cache-Control", "no-store"),
        ]
        try:
            datos = rutas(env)
            codigo = 200
        except FalloHTTP as exc:
            codigo, datos = exc.estado, {"error": str(exc)}
            if codigo == 401 and env["PATH_INFO"] != "/webhook":
                headers.append(
                    (
                        "WWW-Authenticate",
                        'Basic realm="token"'
                        if env["PATH_INFO"] == "/token"
                        else "Bearer",
                    )
                )
        except (ValueError, KeyError, TypeError, UnicodeError):
            codigo, datos = 400, {"error": "datos_invalidos"}
        contenido = json.dumps(datos, ensure_ascii=False).encode()
        inicio(
            f"{codigo} {HTTPStatus(codigo).phrase}",
            headers + [("Content-Length", str(len(contenido)))],
        )
        return [contenido]

    return wsgi


def dato_crudo(fila):
    primera = fila["id"] == "OP-1043"
    return {
        "OPP_ID": " " + fila["id"].lower() + " ",
        "ACCOUNT": "  " + fila["cliente"].upper().replace(" ", "   ") + " ",
        "NEXT_STEP": " " + fila["seguimiento"] + " ",
        "REV": str(fila["version"]).zfill(3),
        "FECHA": "08/12/2026" if primera else "2026-12-08",
        "IMPORTE": "1.234,50" if primera else "850,00",
        "ETAPA": "  ProPUEsta " if primera else " PILOTO ",
        "CONTACTO": " N/D " if primera else None,
    }


class LegacyAPI:
    def __init__(self, db: Path, claves: dict):
        self.crm, self.claves = CRM(db), claves
        with self.crm.conexion() as con:
            con.execute(
                "CREATE TABLE IF NOT EXISTS oauth_tokens (digest TEXT PRIMARY KEY, scope TEXT NOT NULL, vence INTEGER NOT NULL)"
            )
        self.app = aplicacion(self.rutas)

    def token(self, env):
        auth = env.get("HTTP_AUTHORIZATION", "")
        try:
            if not auth.startswith("Basic "):
                raise ValueError()
            usuario, secreto = (
                base64.b64decode(auth[6:], validate=True).decode().split(":", 1)
            )
        except (ValueError, binascii.Error):
            raise FalloHTTP(401, "invalid_client") from None
        if usuario not in CLIENTES or not hmac.compare_digest(
            secreto.encode(), self.claves[usuario].encode()
        ):
            raise FalloHTTP(401, "invalid_client")
        if (
            env.get("CONTENT_TYPE", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            raise FalloHTTP(415, "formulario_requerido")
        p = parse_qs(cuerpo(env).decode())
        if p.get("grant_type") != ["client_credentials"]:
            raise FalloHTTP(400, "unsupported_grant_type")
        scope = CLIENTES[usuario]
        if p.get("scope") != [scope]:
            raise FalloHTTP(400, "invalid_scope")
        token = secrets.token_urlsafe(32)
        ahora = int(time.time())
        with self.crm.conexion() as con:
            con.execute("DELETE FROM oauth_tokens WHERE vence<=?", (ahora,))
            con.execute(
                "INSERT INTO oauth_tokens VALUES(?,?,?)",
                (hashlib.sha256(token.encode()).hexdigest(), scope, ahora + TOKEN_TTL),
            )
        return {
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": TOKEN_TTL,
            "scope": scope,
        }

    def exigir(self, env, scope):
        auth = env.get("HTTP_AUTHORIZATION", "")
        if not auth.startswith("Bearer "):
            raise FalloHTTP(401, "invalid_token")
        with self.crm.conexion() as con:
            t = con.execute(
                "SELECT scope FROM oauth_tokens WHERE digest=? AND vence>?",
                (hashlib.sha256(auth[7:].encode()).hexdigest(), int(time.time())),
            ).fetchone()
        if t is None:
            raise FalloHTTP(401, "invalid_token")
        if t["scope"] != scope:
            raise FalloHTTP(403, "insufficient_scope")

    def rutas(self, env):
        path, metodo = env["PATH_INFO"], env["REQUEST_METHOD"]
        if path == "/token" and metodo == "POST":
            return self.token(env)
        m = re.fullmatch(r"/legacy/oportunidades/(OP-[0-9]{4})(/seguimiento)?", path)
        if not m:
            raise FalloHTTP(404, "ruta_desconocida")
        if not m[2] and metodo == "GET":
            self.exigir(env, "lectura")
            try:
                return dato_crudo(self.crm.leer(Lectura(oportunidad=m[1])))
            except ValueError:
                raise FalloHTTP(404, "oportunidad_inexistente") from None
        if m[2] and metodo == "PUT":
            self.exigir(env, "escritura")
            datos = json.loads(cuerpo(env))
            p = Escritura.model_validate(datos["propuesta"])
            if p.oportunidad != m[1]:
                raise FalloHTTP(400, "oportunidad_inconsistente")
            try:
                return self.crm.registrar(p, datos["usuario"])
            except ValueError as exc:
                raise FalloHTTP(
                    403 if "aprobación" in str(exc) else 409, str(exc)
                ) from None
        raise FalloHTTP(405, "metodo_no_permitido")
