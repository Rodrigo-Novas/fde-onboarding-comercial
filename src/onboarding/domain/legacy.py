import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .agente import IdOportunidad


class OportunidadLimpia(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: IdOportunidad = Field(validation_alias="OPP_ID")
    cliente: str = Field(validation_alias="ACCOUNT", min_length=1)
    seguimiento: str = Field(validation_alias="NEXT_STEP")
    version: int = Field(validation_alias="REV", ge=0)
    fecha: date = Field(validation_alias="FECHA")
    monto: Decimal = Field(validation_alias="IMPORTE", ge=0)
    etapa: Literal["propuesta", "piloto", "negociacion"] = Field(
        validation_alias="ETAPA"
    )
    contacto: str | None = Field(validation_alias="CONTACTO")

    @field_validator("id", mode="before")
    @classmethod
    def limpiar_id(cls, valor):
        return valor.strip().upper() if isinstance(valor, str) else valor

    @field_validator("cliente", mode="before")
    @classmethod
    def limpiar_nombre(cls, valor):
        return " ".join(valor.split()).title() if isinstance(valor, str) else valor

    @field_validator("etapa", mode="before")
    @classmethod
    def limpiar_etapa(cls, valor):
        return valor.strip().lower() if isinstance(valor, str) else valor

    @field_validator("fecha", mode="before")
    @classmethod
    def limpiar_fecha(cls, valor):
        if not isinstance(valor, str):
            raise ValueError("La fecha debe llegar como texto.")
        for formato in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(valor.strip(), formato).date()
            except ValueError:
                continue
        raise ValueError("Fecha legacy desconocida.")

    @field_validator("monto", mode="before")
    @classmethod
    def limpiar_monto(cls, valor):
        if not isinstance(valor, str) or not re.fullmatch(
            r"(?:\d+|\d{1,3}(?:\.\d{3})+),\d{2}", valor.strip()
        ):
            raise ValueError("Importe legacy inválido.")
        return Decimal(valor.strip().replace(".", "").replace(",", "."))

    @field_validator("contacto", mode="before")
    @classmethod
    def limpiar_nulo(cls, valor):
        if (
            valor is None
            or isinstance(valor, str)
            and valor.strip().upper() in {"", "N/D", "NULL"}
        ):
            return None
        return valor
