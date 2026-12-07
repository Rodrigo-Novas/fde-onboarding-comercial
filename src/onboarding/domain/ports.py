from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class Consumo:
    entrada: int
    salida: int
    costo_usd: Decimal


@dataclass(frozen=True)
class RespuestaLLM:
    texto: str
    consumo: Consumo
    rechazo: bool = False


class ErrorProveedor(Exception):
    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


class ModeloLenguaje(Protocol):
    def responder(self, sistema: str, consulta_json: str) -> RespuestaLLM: ...
