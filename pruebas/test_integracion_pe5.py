import json
import os
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from onboarding.domain.agente import Escritura, Lectura
from onboarding.domain.legacy import OportunidadLimpia
from onboarding.infrastructure.canal_pe5 import NUMERO, firma, mensaje_ejemplo, montar
from onboarding.infrastructure.crm_sqlite import CRM
from onboarding.infrastructure.legacy_http import LegacyHTTP


@pytest.fixture
def entorno(tmp_path):
    app, canal = montar(tmp_path)
    with httpx.Client(
        base_url="http://simulado.test", transport=httpx.WSGITransport(app=app)
    ) as h:
        yield h, canal


def entregar(h, canal, m=None, sign=None):
    raw = json.dumps(mensaje_ejemplo() if m is None else m, ensure_ascii=False).encode()
    return h.post(
        "/webhook",
        content=raw,
        headers={
            "X-Hub-Signature-256": sign
            if sign is not None
            else firma(canal.claves["webhook"], raw)
        },
    )


def token(h, canal, quien="mcp-lector", scope="lectura"):
    return h.post(
        "/token",
        auth=(quien, canal.claves[quien]),
        data={"grant_type": "client_credentials", "scope": scope},
    )


def filas(canal, tabla):
    assert tabla in {"eventos", "envios"}
    with sqlite3.connect(canal.ruta) as db:
        db.row_factory = sqlite3.Row
        return [dict(f) for f in db.execute("SELECT * FROM " + tabla)]


def test_firma_invalida(entorno):
    h, c = entorno
    assert entregar(h, c, sign="sha256=" + "0" * 64).status_code == 401
    assert not filas(c, "eventos")


def test_evento_vencido(entorno):
    h, c = entorno
    assert entregar(h, c, mensaje_ejemplo(int(time.time()) - 301)).status_code == 401
    assert not filas(c, "eventos")


def test_sobre_firmado_mal_formado(entorno):
    h, canal = entorno
    assert entregar(h, canal, []).status_code == 400
    mensaje = mensaje_ejemplo()
    mensajes = mensaje["entry"][0]["changes"][0]["value"]["messages"]
    mensajes.append({**mensajes[0], "timestamp": "sin fecha"})
    assert entregar(h, canal, mensaje).status_code == 400
    assert not filas(canal, "eventos")


def test_remitente_ajeno_no_hereda_rol(entorno):
    h, c = entorno
    m = mensaje_ejemplo()
    m["entry"][0]["changes"][0]["value"]["messages"][0]["from"] = "00000000000"
    assert entregar(h, c, m).status_code == 403


def test_evento_repetido_concurrente_pasa_una_vez_por_el_agente(entorno):
    h, c = entorno
    mensaje = mensaje_ejemplo()
    with ThreadPoolExecutor(max_workers=2) as pool:
        respuestas = list(pool.map(lambda _: entregar(h, c, mensaje), [1, 2]))
    assert [r.status_code for r in respuestas] == [200, 200]
    assert sorted(r.json()["encolados"] for r in respuestas) == [0, 1]
    assert len(filas(c, "eventos")) == 1 and not filas(c, "envios")
    assert c.procesar_uno(h)
    assert not c.procesar_uno(h)
    (evento,) = filas(c, "eventos")
    (envio,) = filas(c, "envios")
    agente = json.loads(evento["agente"])
    assert evento["estado"] == "enviado" and agente["pasos"] == 1
    assert "ejecutar · consultar_oportunidad" in agente["traza"]
    assert "Preparar piloto" in envio["texto"] and envio["destinatario"] == NUMERO


@pytest.mark.parametrize(
    "campo,entrada,salida",
    [
        ("FECHA", "08/12/2026", "2026-12-08"),
        ("FECHA", "2026-12-08", "2026-12-08"),
        ("IMPORTE", "1.234,50", "1234.50"),
        ("CONTACTO", " N/D ", None),
        ("CONTACTO", None, None),
        ("ETAPA", "  ProPUEsta ", "propuesta"),
        ("ACCOUNT", "  DELTA   DEMO  ", "Delta Demo"),
        ("OPP_ID", " op-1043 ", "OP-1043"),
        ("REV", "007", 7),
        ("NEXT_STEP", " Ver propuesta  ", "Ver propuesta"),
    ],
    ids=[
        "fecha-latina",
        "fecha-iso",
        "monto",
        "nulo-texto",
        "nulo-real",
        "etapa",
        "espacios",
        "id",
        "version",
        "seguimiento",
    ],
)
def test_normalizacion_dato_sucio(entorno, campo, entrada, salida):
    h, c = entorno
    t = token(h, c).json()
    r = h.get(
        "/legacy/oportunidades/OP-1043",
        headers={"Authorization": "Bearer " + t["access_token"]},
    )
    raw = r.json()
    raw[campo] = entrada
    limpio = OportunidadLimpia.model_validate(raw).model_dump(mode="json")
    nombre = next(
        n
        for n, f in OportunidadLimpia.model_fields.items()
        if f.validation_alias == campo
    )
    assert limpio[nombre] == salida


def test_monto_ambiguo_no_se_adivina(entorno):
    h, c = entorno
    raw = h.get(
        "/legacy/oportunidades/OP-1043",
        headers={"Authorization": "Bearer " + token(h, c).json()["access_token"]},
    ).json()
    with pytest.raises(ValidationError):
        OportunidadLimpia.model_validate({**raw, "IMPORTE": "1.2.3"})


def test_scope_lectura_no_escribe(entorno):
    h, c = entorno
    with_token = {"Authorization": "Bearer " + token(h, c).json()["access_token"]}
    r = h.put("/legacy/oportunidades/OP-1043/seguimiento", headers=with_token, json={})
    assert (r.status_code, r.json()["error"]) == (403, "insufficient_scope")
    assert token(h, c, scope="escritura").status_code == 400


def test_token_invalido_o_vencido(entorno):
    h, c = entorno
    ruta = "/legacy/oportunidades/OP-1043"
    assert h.get(ruta).status_code == 401
    t = token(h, c).json()["access_token"]
    with sqlite3.connect(c.carpeta / "crm.sqlite") as db:
        db.execute("UPDATE oauth_tokens SET vence=0")
    assert h.get(ruta, headers={"Authorization": "Bearer " + t}).status_code == 401


def test_herramientas_piden_scopes_separados_y_conservan_aprobacion(entorno):
    h, c = entorno
    crm = LegacyHTTP(h, c.claves)
    p = Escritura(
        oportunidad="OP-1043",
        seguimiento="Confirmar el piloto",
        version=0,
        operacion="a" * 32,
    )
    crm.leer(Lectura(oportunidad=p.oportunidad))
    assert set(crm.tokens) == {"lectura"}
    with pytest.raises(ValueError, match="Falta aprobación"):
        crm.registrar(p, "bd-demo")
    CRM(c.carpeta / "crm.sqlite").decidir(p, "bd-demo", True)
    assert crm.registrar(p, "bd-demo") == crm.registrar(p, "bd-demo")
    assert set(crm.tokens) == {"lectura", "escritura"}
    assert crm.leer(Lectura(oportunidad=p.oportunidad))["version"] == 1


def test_caida_reintenta_tres_veces(entorno):
    _, c = entorno
    pedidos = []

    def caido(request):
        pedidos.append(request.url.path)
        raise httpx.ConnectError("servicio caído", request=request)

    with (
        httpx.Client(
            base_url="http://caido.test", transport=httpx.MockTransport(caido)
        ) as h,
        pytest.raises(ValueError, match="3 intentos"),
    ):
        LegacyHTTP(h, c.claves).leer(Lectura(oportunidad="OP-1043"))
    assert pedidos == ["/token"] * 3


def test_sistema_caido_el_agente_responde(tmp_path):
    p = subprocess.run(
        [
            sys.executable,
            str(ROOT / "src/agente.py"),
            "--datos",
            str(tmp_path),
            "consultar",
            "--thread-id",
            "caida",
            "--consulta",
            "Consultá OP-1043",
        ],
        env={**os.environ, "PE5_LEGACY_URL": "http://127.0.0.1:1"},
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    estado = json.loads(p.stdout)
    assert (
        "3 intentos" in estado["respuesta"]
        and "No pude completar" in estado["respuesta"]
    )
    assert estado["traza"][-1] == "responder"


def test_reinicio_del_envio_no_duplica_agente_ni_mensaje(entorno, monkeypatch):
    h, c = entorno
    entregar(h, c)
    real = h.post

    def entrega_sin_ack(*args, **kw):
        r = real(*args, **kw)
        raise httpx.ReadTimeout("acuse perdido", request=r.request)

    monkeypatch.setattr(h, "post", entrega_sin_ack)
    c.procesar_uno(h)
    assert filas(c, "eventos")[0]["estado"] == "enviar"
    monkeypatch.setattr(h, "post", real)
    monkeypatch.setattr(
        c, "invocar_agente", lambda *args: pytest.fail("Segunda invocación al agente")
    )
    c.procesar_uno(h)
    assert (
        len(filas(c, "envios")) == 1 and filas(c, "eventos")[0]["estado"] == "enviado"
    )
