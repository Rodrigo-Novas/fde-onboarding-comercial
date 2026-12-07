import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import httpx2
from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from onboarding.application.medicion import CASOS, REFERENCIA, evaluar_campos
from onboarding.application.motor import motor
from onboarding.domain.ports import Consumo, ErrorProveedor, RespuestaLLM
from onboarding.infrastructure.openai_llm import ModeloOpenAI


def borrador_de_prueba():
    return {
        "estado": "borrador",
        "respuesta": "Revisá estos campos antes de cargar la oportunidad.",
        "borrador": REFERENCIA["OP-1043"].copy(),
        "requiere_humano": True,
    }


def respuesta_de_prueba(datos):
    return RespuestaLLM(json.dumps(datos), Consumo(100, 20, Decimal("0.000020")))


class PruebaMotor(unittest.TestCase):
    def test_borrador_con_fuente(self):
        modelo = Mock()
        modelo.responder.return_value = respuesta_de_prueba(borrador_de_prueba())
        salida = motor(CASOS[0], modelo, "sistema")["salida"]
        self.assertEqual(salida, borrador_de_prueba())

    def test_corrige_cita_y_acumula_uso(self):
        datos = borrador_de_prueba()
        datos["borrador"]["acuerdo"] = "un acuerdo inventado"
        modelo = Mock()
        modelo.responder.side_effect = [
            respuesta_de_prueba(datos),
            respuesta_de_prueba(borrador_de_prueba()),
        ]
        res = motor(CASOS[0], modelo, "sistema")
        self.assertIn("borrador.acuerdo", modelo.responder.call_args.args[0])
        self.assertEqual(res["tokens"], {"entrada": 200, "salida": 40})
        self.assertEqual(res["costo_usd"], 0.000040)
        self.assertIn("salida", res)

    def test_agota_reintento(self):
        modelo = Mock()
        modelo.responder.return_value = respuesta_de_prueba({"estado": "inventado"})
        res = motor(CASOS[0], modelo, "sistema")
        self.assertEqual(res["intentos"], 2)
        self.assertIn({"campo": "estado", "regla": "enum"}, res["error"]["campos"])

    def test_no_pierde_uso_confirmado(self):
        modelo = Mock()
        modelo.responder.side_effect = [
            respuesta_de_prueba({}),
            ErrorProveedor("sin_conexion", "Sin red"),
        ]
        res = motor(CASOS[0], modelo, "sistema")
        self.assertIsNone(res["tokens"])
        self.assertEqual(res["uso_previo_confirmado"]["entrada"], 100)

    def test_kpi_detecta_campo_mal_asignado(self):
        datos = borrador_de_prueba()
        datos["borrador"]["proximo_paso"] = datos["borrador"]["acuerdo"]
        res = evaluar_campos([{"entrada": CASOS[0].model_dump(), "salida": datos}])
        self.assertEqual(res["exactitud_pct"], 50)
        self.assertIsNone(evaluar_campos([])["exactitud_pct"])

    def test_sdk_contabiliza_cache_y_salida(self):
        def api(request):
            self.assertEqual(request.url.path, "/v1/responses")
            formato = json.loads(request.content)["text"]["format"]
            self.assertEqual(formato["type"], "json_schema")
            self.assertTrue(formato["strict"])
            self.assertIn("borrador", formato["schema"]["required"])
            return httpx2.Response(
                200,
                json={
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": json.dumps(borrador_de_prueba()),
                                }
                            ],
                        }
                    ],
                    "usage": {
                        "input_tokens": 100,
                        "output_tokens": 20,
                        "total_tokens": 120,
                        "input_tokens_details": {
                            "cached_tokens": 20,
                            "cache_write_tokens": 10,
                        },
                        "output_tokens_details": {"reasoning_tokens": 0},
                    },
                },
            )

        with OpenAI(
            api_key="test",
            base_url="https://test.invalid/v1",
            http_client=httpx2.Client(transport=httpx2.MockTransport(api)),
        ) as cli:
            res = motor(CASOS[0], ModeloOpenAI(cli), "sistema")
        self.assertEqual(res["costo_usd"], 0.00001845)
        self.assertEqual(res["salida"]["estado"], "borrador")

    def test_api_400_conserva_el_motivo_del_proveedor(self):
        detalle = {"message": "Unsupported value for this model.", "param": "text.format"}
        transporte = httpx2.MockTransport(
            lambda req: httpx2.Response(400, json={"error": detalle})
        )
        with OpenAI(
            api_key="clave-de-prueba",
            base_url="https://test.invalid/v1",
            http_client=httpx2.Client(transport=transporte),
        ) as cli:
            res = motor(CASOS[0], ModeloOpenAI(cli), "sistema")
        self.assertEqual(res["error"]["codigo"], "solicitud_invalida")
        self.assertIn(detalle["message"], res["error"]["mensaje"])
        self.assertIn(detalle["param"], res["error"]["mensaje"])
        self.assertEqual(res["intentos"], 1)

    def test_api_429(self):
        transporte = httpx2.MockTransport(
            lambda req: httpx2.Response(429, json={"error": {"message": "quota"}})
        )
        with OpenAI(
            api_key="test",
            base_url="https://test.invalid/v1",
            max_retries=0,
            http_client=httpx2.Client(transport=transporte),
        ) as cli:
            res = motor(CASOS[0], ModeloOpenAI(cli), "sistema")
        self.assertEqual(res["error"]["codigo"], "limite_uso")
        self.assertIsNone(res["costo_usd"])


if __name__ == "__main__":
    proveedor = Mock()
    proveedor.responder.return_value = respuesta_de_prueba(borrador_de_prueba())
    resultado = motor(CASOS[0], proveedor, "sistema de prueba")
    print(json.dumps(resultado["salida"], indent=2, ensure_ascii=False))
