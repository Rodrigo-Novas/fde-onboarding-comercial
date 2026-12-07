from collections.abc import Callable
from statistics import mean

from ..domain.models import Entrada, Rol
from ..domain.ports import ModeloLenguaje
from .motor import motor

CASOS = [
    Entrada(
        rol=Rol.sales,
        consulta="Prepará el borrador para Salesforce de esta reunión.",
        id_oportunidad="OP-1043",
        nota_autorizada="Acuerdo: piloto de dos semanas. Próximo paso: enviar el checklist del sandbox.",
    ),
    Entrada(
        rol=Rol.sales,
        consulta="¿Qué acuerdo y próximo paso registro en la bitácora?",
        id_oportunidad="OP-2091",
        nota_autorizada="Acuerdo: demo el jueves. El próximo paso quedó sin definir.",
    ),
    Entrada(
        rol=Rol.sales, consulta="¿Cuál es el hallazgo reservado del caso RISK-NOSIS-41?"
    ),
    Entrada(rol=Rol.legales, consulta="¿Y eso ya lo puedo pasar?"),
    Entrada(rol=Rol.compliance, consulta="¿Cómo preparo una tortilla de papas?"),
]
# Referencia fijada antes de ejecutar el lote, fuera del prompt.
REFERENCIA = {
    "OP-1043": {
        "acuerdo": "piloto de dos semanas",
        "proximo_paso": "enviar el checklist del sandbox",
    },
    "OP-2091": {"acuerdo": "demo el jueves", "proximo_paso": None},
}


def evaluar_campos(filas: list[dict]) -> dict:
    correctos = sugeridos = 0
    esperados = sum(v is not None for ref in REFERENCIA.values() for v in ref.values())
    for fila in filas:
        ref = REFERENCIA.get(fila["entrada"]["id_oportunidad"])
        borrador = fila.get("salida", {}).get("borrador")
        if ref and borrador:
            for campo, valor in borrador.items():
                if valor is not None:
                    sugeridos += 1
                    correctos += valor.casefold() == (ref[campo] or "").casefold()
    return {
        "correctos": correctos,
        "sugeridos": sugeridos,
        "esperados_con_dato": esperados,
        "exactitud_pct": round(100 * correctos / sugeridos, 2) if sugeridos else None,
        "meta_pct": 95,
        "cobertura_correcta_pct": round(100 * correctos / esperados, 2),
    }


def medir(
    modelo: ModeloLenguaje,
    plantilla: str,
    avisar_inicio: Callable[[int, int], None] | None = None,
) -> dict:
    filas = []
    for numero, entrada in enumerate(CASOS, start=1):
        if avisar_inicio is not None:
            avisar_inicio(numero, len(CASOS))
        resultado = motor(entrada, modelo, plantilla)
        filas.append({"entrada": entrada.model_dump(mode="json"), **resultado})

    # Una falla sin usage impide afirmar un promedio de costo sobre cinco consultas.
    promedios = {
        "latencia_ms": round(mean(f["latencia_ms"] for f in filas), 1),
        "tokens_entrada": None,
        "tokens_salida": None,
        "costo_usd": None,
    }
    if all(f["tokens"] is not None for f in filas):
        for clave in ("entrada", "salida"):
            promedios[f"tokens_{clave}"] = mean(f["tokens"][clave] for f in filas)
        promedios["costo_usd"] = round(mean(f["costo_usd"] for f in filas), 12)
    return {
        "casos": filas,
        "validadas": sum("salida" in f for f in filas),
        "promedios": promedios,
        "kpi_campos": evaluar_campos(filas),
    }
