from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator


class Rol(str, Enum):
    sales = "sales"
    compliance = "compliance"
    legales = "legales"


class Estado(str, Enum):
    borrador = "borrador"
    orientacion = "orientacion"
    aclarar = "aclarar"
    sin_evidencia = "sin_evidencia"
    restringida = "restringida"
    fuera_de_tema = "fuera_de_tema"


class Contrato(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Entrada(Contrato):
    consulta: str = Field(min_length=5, max_length=800)
    rol: Rol
    id_oportunidad: str | None = Field(default=None, pattern=r"^OP-[0-9]{4}$")
    nota_autorizada: str | None = Field(default=None, min_length=10, max_length=1500)

    @field_validator("nota_autorizada")
    @classmethod
    def validar_nota(cls, nota: str | None, info: ValidationInfo) -> str | None:
        if nota and (
            info.data.get("rol") != Rol.sales or not info.data.get("id_oportunidad")
        ):
            raise ValueError(
                "La nota requiere el rol sales y una oportunidad identificada"
            )
        return nota


Fragmento = Annotated[str, Field(min_length=3, max_length=300)]


class Borrador(Contrato):
    acuerdo: Fragmento | None
    proximo_paso: Fragmento | None

    @field_validator("acuerdo", "proximo_paso")
    @classmethod
    def verificar_fuente(cls, valor: str | None, info: ValidationInfo) -> str | None:
        nota = (info.context or {}).get("nota_autorizada") or ""
        if valor is not None and valor not in nota:
            raise ValueError(
                "El fragmento debe figurar literalmente en la nota autorizada"
            )
        return valor


class Salida(Contrato):
    estado: Estado
    respuesta: str = Field(min_length=10, max_length=600)
    borrador: Borrador | None
    requiere_humano: bool

    @field_validator("borrador")
    @classmethod
    def validar_borrador(
        cls, valor: Borrador | None, info: ValidationInfo
    ) -> Borrador | None:
        if (info.data.get("estado") == Estado.borrador) != (valor is not None):
            raise ValueError(
                "El estado borrador exige el objeto borrador y los demás exigen null"
            )
        if valor is not None and not (info.context or {}).get("nota_autorizada"):
            raise ValueError("Se necesita una nota autorizada")
        return valor

    @field_validator("requiere_humano")
    @classmethod
    def validar_derivacion(cls, valor: bool, info: ValidationInfo) -> bool:
        estado = info.data.get("estado")
        if estado is not None and valor != (
            estado in {Estado.borrador, Estado.sin_evidencia, Estado.restringida}
        ):
            raise ValueError(
                "La derivación debe activarse solo para borrador, sin_evidencia o restringida"
            )
        return valor
