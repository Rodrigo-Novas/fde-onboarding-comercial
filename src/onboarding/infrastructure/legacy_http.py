import os
import time
from contextlib import contextmanager

import httpx
from pydantic import ValidationError

from ..domain.agente import Escritura, Lectura
from ..domain.legacy import OportunidadLimpia
from .legacy_api import CLIENTES, LegacyAPI, claves_locales


class LegacyHTTP:
    def __init__(self, http, claves):
        self.http, self.claves = http, claves
        self.tokens = {}

    def solicitar(self, scope, metodo, ruta, **kw):
        for intento in range(3):
            try:
                token, vence = self.tokens.get(scope, ("", 0))
                if vence <= time.monotonic():
                    cid = next(c for c, s in CLIENTES.items() if s == scope)
                    t = self.http.post(
                        "/token",
                        auth=(cid, self.claves[cid]),
                        data={"grant_type": "client_credentials", "scope": scope},
                    )
                    t.raise_for_status()
                    d = t.json()
                    token = d["access_token"]
                    self.tokens[scope] = token, time.monotonic() + d["expires_in"] - 2
                r = self.http.request(
                    metodo, ruta, headers={"Authorization": "Bearer " + token}, **kw
                )
                r.raise_for_status()
                return r.json()
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status == 401:
                    self.tokens.pop(scope, None)
                elif status not in {502, 503, 504}:
                    try:
                        detalle = exc.response.json().get(
                            "error", "solicitud rechazada"
                        )
                    except ValueError:
                        detalle = "solicitud rechazada"
                    raise ValueError(f"CRM HTTP {status}: {detalle}") from None
                if status == 401 and intento > 0:
                    raise ValueError(
                        "CRM HTTP 401: credenciales no aceptadas."
                    ) from None
            except httpx.TransportError:
                pass
            if intento < 2:
                time.sleep(0.05 * (2**intento))
        raise ValueError(
            "El CRM no respondió tras 3 intentos. No se pudo confirmar la operación."
        )

    def leer(self, p: Lectura):
        raw = self.solicitar("lectura", "GET", f"/legacy/oportunidades/{p.oportunidad}")
        try:
            limpio = OportunidadLimpia.model_validate(raw)
        except ValidationError:
            raise ValueError(
                "El CRM devolvió una oportunidad con formato inválido."
            ) from None
        if limpio.id != p.oportunidad:
            raise ValueError("El identificador devuelto por el CRM no coincide.")
        return limpio.model_dump(include={"id", "cliente", "seguimiento", "version"})

    def registrar(self, p: Escritura, usuario: str):
        return self.solicitar(
            "escritura",
            "PUT",
            f"/legacy/oportunidades/{p.oportunidad}/seguimiento",
            json={"propuesta": p.model_dump(), "usuario": usuario},
        )


@contextmanager
def conectar_legacy(db):
    claves = claves_locales(db.parent)
    url = os.getenv("PE5_LEGACY_URL")
    transport = None if url else httpx.WSGITransport(app=LegacyAPI(db, claves).app)
    with httpx.Client(
        base_url=url or "http://crm.local",
        transport=transport,
        timeout=2,
        trust_env=False,
    ) as http:
        yield LegacyHTTP(http, claves)
