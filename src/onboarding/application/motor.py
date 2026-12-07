import logging
from decimal import Decimal
from time import perf_counter

from pydantic import ValidationError

from ..domain.models import Borrador, Entrada, Salida
from ..domain.ports import ErrorProveedor, ModeloLenguaje

logger = logging.getLogger(__name__)


def campos_invalidos(error: ValidationError) -> list[dict]:
    return [
        {"campo": ".".join(map(str, item["loc"])) or "$", "regla": item["type"]}
        for item in error.errors(include_input=False, include_url=False)
    ]


def motor(entrada: Entrada, modelo: ModeloLenguaje, plantilla: str) -> dict:
    inicio = perf_counter()
    tokens_entrada = tokens_salida = 0
    costo = Decimal(0)
    instrucciones = plantilla
    uso_completo = True
    rutas = set(Salida.model_fields) | {
        f"borrador.{campo}" for campo in Borrador.model_fields
    }
    for intento in (1, 2):
        try:
            resultado = modelo.responder(instrucciones, entrada.model_dump_json())
        except ErrorProveedor as exc:
            contenido = {"error": {"codigo": exc.codigo, "mensaje": str(exc)}}
            uso_completo = False
            break
        tokens_entrada += resultado.consumo.entrada
        tokens_salida += resultado.consumo.salida
        costo += resultado.consumo.costo_usd
        if resultado.rechazo:
            contenido = {
                "error": {
                    "codigo": "rechazo_modelo",
                    "mensaje": "El modelo rechazó la consulta.",
                }
            }
            break
        try:
            salida = Salida.model_validate_json(
                resultado.texto, context={"nota_autorizada": entrada.nota_autorizada}
            )
        except ValidationError as exc:
            campos = campos_invalidos(exc)
            # El registro contiene rutas y reglas, nunca el valor rechazado.
            logger.warning("Salida inválida en intento %d: %s", intento, campos)
            contenido = {"error": {"codigo": "salida_invalida", "campos": campos}}
            # Solo los nombres definidos por nuestro contrato pasan al prompt.
            reglas = [
                f"{c['campo'] if c['campo'] in rutas else '$'} ({c['regla']})"
                for c in campos
            ]
            instrucciones = (
                plantilla + "\nGenerá de nuevo el JSON. Corregí: " + ", ".join(reglas)
            )
        else:
            contenido = {"salida": salida.model_dump(mode="json")}
            break

    return {
        **contenido,
        "intentos": intento,
        "tokens": {"entrada": tokens_entrada, "salida": tokens_salida}
        if uso_completo
        else None,
        "costo_usd": float(costo) if uso_completo else None,
        "latencia_ms": round((perf_counter() - inicio) * 1000, 1),
        **(
            {
                "uso_previo_confirmado": {
                    "entrada": tokens_entrada,
                    "salida": tokens_salida,
                    "costo_usd": float(costo),
                }
            }
            if not uso_completo and intento > 1
            else {}
        ),
    }
