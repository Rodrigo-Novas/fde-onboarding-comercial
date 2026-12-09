from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

IdOportunidad = Annotated[str, Field(pattern=r"^OP-[0-9]{4}$")]
TextoSeguimiento = Annotated[str, Field(min_length=5, max_length=300)]


class Datos(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Lectura(Datos):
    oportunidad: IdOportunidad


class Escritura(Lectura):
    seguimiento: TextoSeguimiento
    version: int = Field(ge=0)
    operacion: str = Field(pattern=r"^[a-f0-9]{32}$")


class Plan(Datos):
    accion: Literal["documentos", "consultar", "registrar", "aclarar"]
    oportunidades: list[IdOportunidad] = Field(max_length=10)
    seguimiento: str | None


class Herramientas(Protocol):
    def listar(self) -> list[dict]: ...

    def llamar(self, nombre: str, parametros: dict) -> dict: ...


class Autorizaciones(Protocol):
    def decidir(self, propuesta: Escritura, usuario: str, aprobada: bool) -> None: ...
