"""Webhook de WhatsApp, cola durable e interfaz del receptor de desarrollo."""

import fcntl
import hashlib
import hmac
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import httpx

from .legacy_api import FalloHTTP, LegacyAPI, aplicacion, claves_locales, cuerpo

ROOT = Path(__file__).resolve().parents[3]
NUMERO = "15550001043"
TELEFONO_ID = "100051043"
# Directorio local del piloto. La identidad viene de una asociación previamente verificada.
DIRECTORIO = {NUMERO: ("bd-demo", "sales")}


def firma(clave: str, raw: bytes):
    return "sha256=" + hmac.new(clave.encode(), raw, hashlib.sha256).hexdigest()


def mensaje_ejemplo(ahora=None):
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "900001",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "15550009000",
                                "phone_number_id": TELEFONO_ID,
                            },
                            "contacts": [
                                {"profile": {"name": "BD Demo"}, "wa_id": NUMERO}
                            ],
                            "messages": [
                                {
                                    "from": NUMERO,
                                    "id": "wamid.demo.pe5.001",
                                    "timestamp": str(
                                        int(time.time()) if ahora is None else ahora
                                    ),
                                    "type": "text",
                                    "text": {
                                        "body": "¿Cuál es el seguimiento de OP-1043?"
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


class Canal:
    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self.claves = claves_locales(carpeta)
        self.ruta = carpeta / "canal.sqlite"
        with closing(self.conectar()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS eventos (
                    id TEXT PRIMARY KEY, remitente TEXT NOT NULL, texto TEXT NOT NULL,
                    estado TEXT NOT NULL DEFAULT 'pendiente', intentos INTEGER NOT NULL DEFAULT 0,
                    respuesta TEXT, agente TEXT, error TEXT);
                CREATE TABLE IF NOT EXISTS envios (
                    evento TEXT PRIMARY KEY, destinatario TEXT NOT NULL, texto TEXT NOT NULL);
            """)
        self.app = aplicacion(self.rutas)

    def conectar(self):
        db = sqlite3.connect(self.ruta, timeout=3)
        db.row_factory = sqlite3.Row
        return db

    def recibir(self, env):
        raw = cuerpo(env)
        if not hmac.compare_digest(
            firma(self.claves["webhook"], raw).encode(),
            env.get("HTTP_X_HUB_SIGNATURE_256", "").encode(),
        ):
            raise FalloHTTP(401, "firma_invalida")
        data = json.loads(raw)
        if (
            not isinstance(data, dict)
            or data.get("object") != "whatsapp_business_account"
            or not isinstance(data.get("entry"), list)
        ):
            raise FalloHTTP(400, "sobre_invalido")
        filas = []
        ahora = int(time.time())
        for entry in data["entry"]:
            for cambio in entry["changes"]:
                if cambio["field"] != "messages":
                    continue
                v = cambio["value"]
                if (
                    v["messaging_product"] != "whatsapp"
                    or v["metadata"]["phone_number_id"] != TELEFONO_ID
                ):
                    raise FalloHTTP(403, "canal_desconocido")
                for m in v.get("messages", []):
                    marca = m["timestamp"]
                    if not isinstance(marca, str) or not re.fullmatch(
                        r"[0-9]{1,12}", marca
                    ):
                        raise FalloHTTP(400, "timestamp_invalido")
                    if abs(ahora - int(marca)) > 300:
                        raise FalloHTTP(401, "evento_fuera_de_ventana")
                    if m["type"] != "text":
                        continue
                    quien, eid, texto = m["from"], m["id"], m["text"]["body"]
                    if quien not in DIRECTORIO:
                        raise FalloHTTP(403, "remitente_sin_identidad")
                    if (
                        not isinstance(eid, str)
                        or not 1 <= len(eid) <= 256
                        or not isinstance(texto, str)
                        or not 5 <= len(texto.strip()) <= 800
                    ):
                        raise FalloHTTP(400, "mensaje_invalido")
                    filas.append((eid, quien, texto.strip()))
        with closing(self.conectar()) as db, db:
            antes = db.total_changes
            db.executemany(
                "INSERT INTO eventos(id,remitente,texto) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING",
                filas,
            )
            altas = db.total_changes - antes
        return {"encolados": altas, "duplicados": len(filas) - altas}

    def recibir_envio(self, env):
        if not hmac.compare_digest(
            env.get("HTTP_AUTHORIZATION", "").encode(),
            ("Bearer " + self.claves["canal"]).encode(),
        ):
            raise FalloHTTP(401, "canal_no_autorizado")
        d = json.loads(cuerpo(env))
        eid = env.get("HTTP_IDEMPOTENCY_KEY", "")
        if (
            not eid
            or d["messaging_product"] != "whatsapp"
            or d["type"] != "text"
            or d["to"] not in DIRECTORIO
        ):
            raise FalloHTTP(400, "envio_invalido")
        with closing(self.conectar()) as db, db:
            db.execute(
                "INSERT INTO envios VALUES(?,?,?) ON CONFLICT(evento) DO NOTHING",
                (eid, d["to"], d["text"]["body"]),
            )
            previo = db.execute(
                "SELECT destinatario,texto FROM envios WHERE evento=?", (eid,)
            ).fetchone()
            if tuple(previo) != (d["to"], d["text"]["body"]):
                raise FalloHTTP(409, "clave_reutilizada")
        return {
            "messages": [
                {"id": "wamid.salida." + hashlib.sha256(eid.encode()).hexdigest()[:12]}
            ]
        }

    def rutas(self, env):
        if env["REQUEST_METHOD"] != "POST":
            raise FalloHTTP(405, "metodo_no_permitido")
        if env["PATH_INFO"] == "/webhook":
            return self.recibir(env)
        if env["PATH_INFO"] == f"/prueba/{TELEFONO_ID}/messages":
            return self.recibir_envio(env)
        raise FalloHTTP(404, "ruta_desconocida")

    def invocar_agente(self, fila, legacy_url):
        usuario, rol = DIRECTORIO[fila["remitente"]]
        hilo = "wa-" + hashlib.sha256(fila["id"].encode()).hexdigest()
        env = os.environ.copy()
        if legacy_url:
            env["PE5_LEGACY_URL"] = legacy_url
        cmd = [
            sys.executable,
            str(ROOT / "src/agente.py"),
            "--datos",
            str(self.carpeta),
            "--usuario",
            usuario,
            "--rol",
            rol,
            "consultar",
            "--thread-id",
            hilo,
            "--una-vez",
            "--consulta",
            fila["texto"],
        ]
        p = subprocess.run(
            cmd, env=env, text=True, capture_output=True, timeout=100, check=True
        )
        return json.loads(p.stdout)

    def procesar_uno(self, http, legacy_url=None):
        # Un trabajador por cola; la caída del proceso libera automáticamente este bloqueo.
        with (
            (self.carpeta / "worker.lock").open("a") as lock,
            closing(self.conectar()) as db,
        ):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fila = db.execute(
                "SELECT * FROM eventos WHERE estado IN ('pendiente','enviar') ORDER BY rowid LIMIT 1"
            ).fetchone()
            if not fila:
                return False
            try:
                texto = fila["respuesta"]
                if texto is None:
                    agente = self.invocar_agente(fila, legacy_url)
                    texto = (
                        agente["respuesta"]
                        or f"Propuesta pendiente de revisión humana. Hilo {agente['thread_id']}."
                    )
                    with db:
                        db.execute(
                            "UPDATE eventos SET respuesta=?,agente=?,estado='enviar' WHERE id=?",
                            (texto, json.dumps(agente, ensure_ascii=False), fila["id"]),
                        )
                payload = {
                    "messaging_product": "whatsapp",
                    "to": fila["remitente"],
                    "type": "text",
                    "text": {"body": texto},
                }
                r = http.post(
                    f"/prueba/{TELEFONO_ID}/messages",
                    json=payload,
                    headers={
                        "Authorization": "Bearer " + self.claves["canal"],
                        "Idempotency-Key": fila["id"],
                    },
                )
                r.raise_for_status()
                with db:
                    db.execute(
                        "UPDATE eventos SET estado='enviado',error=NULL WHERE id=?",
                        (fila["id"],),
                    )
            except (httpx.HTTPError, subprocess.SubprocessError, ValueError) as exc:
                with db:
                    db.execute(
                        """UPDATE eventos SET intentos=intentos+1,error=?,
                               estado=CASE WHEN intentos+1>=3 THEN 'fallido' ELSE estado END WHERE id=?""",
                        (type(exc).__name__, fila["id"]),
                    )
            return True


def montar(carpeta):
    canal = Canal(carpeta)
    legacy = LegacyAPI(carpeta / "crm.sqlite", canal.claves)

    def app(env, inicio):
        if env["PATH_INFO"] == "/webhook" or env["PATH_INFO"].startswith("/prueba/"):
            return canal.app(env, inicio)
        return legacy.app(env, inicio)

    return app, canal
