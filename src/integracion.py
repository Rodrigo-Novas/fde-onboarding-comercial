"""Servidor local del piloto PE5 y emisor del evento de ejemplo."""

import argparse
import json
import threading
from pathlib import Path
from wsgiref.simple_server import make_server

import httpx

from onboarding.infrastructure.canal_pe5 import firma, mensaje_ejemplo, montar
from onboarding.infrastructure.legacy_api import claves_locales


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=["servir", "ejemplo"])
    parser.add_argument("--datos", type=Path, default=Path(".agente"))
    parser.add_argument("--puerto", type=int, default=8765)
    a = parser.parse_args()
    url = f"http://127.0.0.1:{a.puerto}"
    with httpx.Client(base_url=url, timeout=4, trust_env=False) as http:
        if a.accion == "ejemplo":
            raw = json.dumps(mensaje_ejemplo(), ensure_ascii=False).encode()
            r = http.post(
                "/webhook",
                content=raw,
                headers={
                    "Content-Type": "application/json",
                    "X-Hub-Signature-256": firma(
                        claves_locales(a.datos)["webhook"], raw
                    ),
                },
            )
            print(r.status_code, r.text)
            return
        app, canal = montar(a.datos)
        stop = threading.Event()

        def trabajar():
            while not stop.is_set():
                canal.procesar_uno(http, legacy_url=url)
                stop.wait(0.2)

        with make_server("127.0.0.1", a.puerto, app) as servidor:
            worker = threading.Thread(target=trabajar, daemon=True)
            worker.start()
            print(f"Integración PE5 disponible en {url}", flush=True)
            try:
                servidor.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()


if __name__ == "__main__":
    main()
