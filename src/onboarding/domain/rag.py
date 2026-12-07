from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from .models import Rol, Salida


@dataclass(frozen=True)
class Fragmento:
    documento: str
    seccion: str
    fragmento_id: str
    texto: str
    puntaje: float = 0.0


class Indice(Protocol):
    def autorizados(self, rol: Rol) -> list[Fragmento]: ...

    def vectorial(self, consulta: str, rol: Rol, k: int) -> list[Fragmento]: ...


class Cita(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fragmento_id: str
    cita: str


class Seleccion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citas: list[Cita] = Field(max_length=3)


class Fuente(Cita):
    documento: str
    seccion: str


class SalidaRAG(Salida):
    fuentes: list[Fuente]
