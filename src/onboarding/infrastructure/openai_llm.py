from decimal import Decimal

from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError, OpenAI
from pydantic import BaseModel

from ..domain.models import Salida
from ..domain.ports import Consumo, ErrorProveedor, RespuestaLLM

MODELO = "gpt-6-luna"
# USD por millón de tokens; servicio estándar, sin herramientas ni residencia regional.
# https://developers.openai.com/api/docs/models/gpt-6-luna
ENTRADA, LECTURA_CACHE, ESCRITURA_CACHE, SALIDA = map(
    Decimal, ("0.10", "0.01", "0.125", "0.50")
)


class ModeloOpenAI:
    def __init__(self, cliente: OpenAI, contrato: type[BaseModel] = Salida):
        self.cliente = cliente
        self.contrato = contrato

    def responder(self, sistema: str, consulta_json: str) -> RespuestaLLM:
        try:
            r = self.cliente.responses.create(
                model=MODELO,
                instructions=sistema,
                input=consulta_json,
                reasoning={"effort": "none"},
                text={
                    "format": {
                        "type": "json_schema",
                        "name": self.contrato.__name__,
                        "schema": self.contrato.model_json_schema(),
                        "strict": True,
                    }
                },
                max_output_tokens=450,
                service_tier="default",
                store=False,
            )
        except APITimeoutError:
            raise ErrorProveedor(
                "tiempo_agotado", "La API no respondió a tiempo."
            ) from None
        except APIConnectionError:
            raise ErrorProveedor(
                "sin_conexion", "No se pudo conectar con OpenAI."
            ) from None
        except APIStatusError as exc:
            if exc.status_code == 400:
                cuerpo = exc.body if isinstance(exc.body, dict) else {}
                detalle = cuerpo.get("message") or "El proveedor rechazó la solicitud."
                parametro = f" ({exc.param})" if exc.param else ""
                mensaje = f"OpenAI devolvió HTTP 400{parametro}. {detalle}"
                if self.cliente.api_key:
                    mensaje = mensaje.replace(self.cliente.api_key, "[clave omitida]")
                raise ErrorProveedor("solicitud_invalida", mensaje[:1000]) from None
            codigo = {
                401: "autenticacion",
                403: "acceso_denegado",
                429: "limite_uso",
            }.get(exc.status_code, "error_api")
            raise ErrorProveedor(
                codigo, f"OpenAI devolvió HTTP {exc.status_code}."
            ) from None
        except APIError:
            raise ErrorProveedor(
                "error_api", "No se pudo procesar la respuesta de OpenAI."
            ) from None

        uso = r.usage
        if uso is None or uso.input_tokens_details is None:
            raise ErrorProveedor(
                "uso_ausente", "La API no devolvió el desglose de consumo."
            )
        lectura = uso.input_tokens_details.cached_tokens
        escritura = uso.input_tokens_details.cache_write_tokens
        if lectura is None or escritura is None:
            raise ErrorProveedor(
                "uso_incompleto", "Falta el detalle de caché para calcular el costo."
            )
        normales = uso.input_tokens - lectura - escritura
        costo = (
            normales * ENTRADA
            + lectura * LECTURA_CACHE
            + escritura * ESCRITURA_CACHE
            + uso.output_tokens * SALIDA
        ) / 1_000_000
        rechazo = any(
            parte.type == "refusal"
            for item in r.output
            if item.type == "message"
            for parte in item.content
        )
        texto = r.output_text if r.status == "completed" else ""
        return RespuestaLLM(
            texto, Consumo(uso.input_tokens, uso.output_tokens, costo), rechazo
        )
