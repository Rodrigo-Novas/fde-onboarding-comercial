"""Ejecuta pytest y captura una conversación completa sobre servicios locales de prueba."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from wsgiref.simple_server import make_server

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from onboarding.domain.legacy import OportunidadLimpia
from onboarding.infrastructure.canal_pe5 import firma, mensaje_ejemplo, montar


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--tcp",
        action="store_true",
        help="Abre un servidor HTTP en loopback en vez del transporte WSGI local.",
    )
    args = p.parse_args()
    test = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "--tb=short",
            "--color=no",
            "pruebas/test_integracion_pe5.py",
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    print(test.stdout, flush=True)
    if test.returncode:
        raise SystemExit(test.returncode)
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        carpeta = Path(tmp)
        app, canal = montar(carpeta)
        url = "http://pe5.local"
        transporte = httpx.WSGITransport(app=app)
        if args.tcp:
            srv = make_server("127.0.0.1", 0, app)
            stack.callback(srv.server_close)
            hilo = threading.Thread(target=srv.serve_forever, daemon=True)
            hilo.start()
            stack.callback(srv.shutdown)
            url = f"http://127.0.0.1:{srv.server_port}"
            transporte = None
        h = stack.enter_context(
            httpx.Client(base_url=url, transport=transporte, timeout=4, trust_env=False)
        )
        tok = h.post(
            "/token",
            auth=("mcp-lector", canal.claves["mcp-lector"]),
            data={"grant_type": "client_credentials", "scope": "lectura"},
        )
        tok.raise_for_status()
        bearer = {"Authorization": "Bearer " + tok.json()["access_token"]}
        r = h.get("/legacy/oportunidades/OP-1043", headers=bearer)
        r.raise_for_status()
        sucio = r.json()
        limpio = OportunidadLimpia.model_validate(sucio).model_dump(mode="json")
        mensaje = mensaje_ejemplo()
        raw = json.dumps(mensaje, ensure_ascii=False).encode()
        headers = {
            "X-Hub-Signature-256": firma(canal.claves["webhook"], raw),
            "Content-Type": "application/json",
        }
        inicio = time.perf_counter()
        ack = h.post("/webhook", headers=headers, content=raw)
        duracion = round((time.perf_counter() - inicio) * 1000, 2)
        duplicado = h.post("/webhook", headers=headers, content=raw)
        assert ack.status_code == duplicado.status_code == 200
        assert ack.json()["encolados"] == 1 and duplicado.json()["duplicados"] == 1
        assert canal.procesar_uno(
            h, url if args.tcp else None
        ) and not canal.procesar_uno(h)
        with sqlite3.connect(canal.ruta) as db:
            filas = db.execute("SELECT estado,agente FROM eventos").fetchall()
            envios = db.execute(
                "SELECT evento,destinatario,texto FROM envios"
            ).fetchall()
        assert len(filas) == len(envios) == 1 and filas[0][0] == "enviado"
        agente = json.loads(filas[0][1])
        assert "Preparar piloto" in agente["respuesta"]
        assert agente["respuesta"] == envios[0][2]
        fallo = subprocess.run(
            [
                sys.executable,
                str(ROOT / "src/agente.py"),
                "--datos",
                str(carpeta),
                "consultar",
                "--thread-id",
                "demo-caida",
                "--consulta",
                "Consultá OP-1043",
            ],
            env={**os.environ, "PE5_LEGACY_URL": "http://127.0.0.1:1"},
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        salida_fallo = json.loads(fallo.stdout)["respuesta"]
        assert "3 intentos" in salida_fallo
        evidencia = {
            "transporte": "HTTP TCP en loopback"
            if args.tcp
            else "HTTP mediante transporte WSGI en proceso",
            "pytest": test.stdout,
            "sucio": sucio,
            "limpio": limpio,
            "mensaje": mensaje,
            "ack": ack.json(),
            "ack_ms": duracion,
            "duplicado": duplicado.json(),
            "agente": agente,
            "envio": {
                "event_id": envios[0][0],
                "to": envios[0][1],
                "body": envios[0][2],
            },
            "caida": salida_fallo,
        }
    dest = ROOT / "evidencia"
    dest.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest, mode="w", delete=False) as f:
        json.dump(evidencia, f, indent=2, ensure_ascii=False)
    os.replace(f.name, dest / "pe5.json")
    print("Evidencia del piloto guardada en evidencia/pe5.json")


if __name__ == "__main__":
    main()
