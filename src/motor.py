"""CLI y punto de composición del motor de onboarding."""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError

from onboarding.application.medicion import medir
from onboarding.application.motor import campos_invalidos, motor
from onboarding.domain.models import Entrada
from onboarding.infrastructure.openai_llm import MODELO, ModeloOpenAI

SRC = Path(__file__).resolve().parent


def avisar_inicio(numero: int, total: int) -> None:
    print(f"Consulta {numero}/{total} · Esperando respuesta de OpenAI…", file=sys.stderr, flush=True)


def ejecutar() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rol", default="sales")
    parser.add_argument(
        "--consulta", default="¿Cómo organizo una bitácora de reuniones comerciales?"
    )
    parser.add_argument("--id-oportunidad")
    parser.add_argument(
        "--nota-autorizada", help="Extracto autorizado de una reunión de Sales"
    )
    parser.add_argument(
        "--medir", action="store_true", help="Corre las cinco consultas de PE2"
    )
    args = parser.parse_args()
    try:
        entrada = Entrada.model_validate_json(
            json.dumps(
                {
                    "consulta": args.consulta,
                    "rol": args.rol,
                    "id_oportunidad": args.id_oportunidad,
                    "nota_autorizada": args.nota_autorizada,
                }
            )
        )
    except ValidationError as exc:
        return {
            "error": {"codigo": "entrada_invalida", "campos": campos_invalidos(exc)},
            "intentos": 0,
        }

    load_dotenv(SRC.parent / ".env")
    clave = os.getenv("OPENAI_API_KEY", "").strip()
    if not clave:
        return {
            "error": {"codigo": "configuracion", "mensaje": "Falta OPENAI_API_KEY."},
            "intentos": 0,
        }

    plantilla = (SRC / "onboarding/application/sistema.txt").read_text(encoding="utf-8")
    with OpenAI(
        api_key=clave, base_url="https://api.openai.com/v1", timeout=30, max_retries=0
    ) as cliente:
        proveedor = ModeloOpenAI(cliente)
        if args.medir:
            return {"modelo": MODELO, **medir(proveedor, plantilla, avisar_inicio)}
        avisar_inicio(1, 1)
        return {"modelo": MODELO, **motor(entrada, proveedor, plantilla)}


if __name__ == "__main__":
    try:
        informe = ejecutar()
    except KeyboardInterrupt:
        print("\nConsulta interrumpida con Ctrl+C.", file=sys.stderr)
        raise SystemExit(130) from None
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    raise SystemExit(
        1
        if "error" in informe
        or ("casos" in informe and informe["validadas"] < len(informe["casos"]))
        else 0
    )
