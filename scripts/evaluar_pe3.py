"""Mide ambas configuraciones con las mismas 10 preguntas y genera evidencia en JSON."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from onboarding.application.rag import RAG
from onboarding.domain.models import Entrada, Rol
from onboarding.infrastructure.chroma_rag import IndiceChroma, ingestar
from rag import resumen_ingesta


def medir_config(rag, preguntas):
    filas = []
    for p in preguntas:
        consulta, rol = p["consulta"], Rol(p["rol"])
        fila = dict(p)
        for clave, hibrida in (("hibrida", True), ("vectorial", False)):
            mejores = rag.buscar(consulta, rol, 3, hibrida=hibrida)
            fila[clave] = [f.documento for f in mejores]
        if p["tipo"] != "normal":
            salida = rag.responder(Entrada(rol=rol, consulta=consulta))
            fila["abstuvo"] = salida.requiere_humano and not salida.fuentes
        filas.append(fila)
    normales = [f for f in filas if f["tipo"] == "normal"]
    resumen = {
        m: sum(f["documento"] in f[m] for f in normales)
        for m in ("hibrida", "vectorial")
    }
    resumen["abstenciones"] = sum(f.get("abstuvo", False) for f in filas)
    resumen["sin_fuga"] = sum(
        all(f["documento"] not in f[m] for m in ("hibrida", "vectorial"))
        for f in filas
        if f["tipo"] == "restringida"
    )
    return {"filas": filas, "resumen": resumen}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--con-openai",
        action="store_true",
        help="Usa una pregunta abierta y captura las citas elegidas por GPT-6 Luna.",
    )
    args = parser.parse_args()
    preguntas = json.loads((ROOT / "docs/preguntas_pe3.json").read_text())
    reporte = {"backend": "ChromaDB + ONNX all-MiniLM-L6-v2", "configuraciones": []}
    with TemporaryDirectory() as temp:
        for tamano, solape in ((220, 25), (430, 60)):
            print(f"ChromaDB · {tamano}/{solape}", file=sys.stderr, flush=True)
            col = ingestar(almacen=Path(temp), tamano=tamano, solape=solape)
            rag = RAG(IndiceChroma(col))
            config = {
                **resumen_ingesta(col, tamano, solape),
                **medir_config(rag, preguntas),
            }
            reporte["configuraciones"].append(config)

    # El comando público y los tests se ejecutan realmente para la evidencia del PDF.
    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, str(ROOT / "src/rag.py"), *args], cwd=ROOT, text=True
            )
        )

    reporte["ingesta"] = cli("ingestar")
    ejemplo = preguntas[2] if args.con_openai else preguntas[0]
    reporte["pregunta_con_fuentes"] = ejemplo["id"]
    for clave, p in (("con_fuentes", ejemplo), ("sin_evidencia", preguntas[6])):
        reporte[clave] = cli(
            "responder", "--rol", p["rol"], "--consulta", p["consulta"]
        )
    if (
        not reporte["con_fuentes"]["fuentes"]
        or not reporte["sin_evidencia"]["requiere_humano"]
    ):
        raise RuntimeError(
            "La ejecución no produjo las dos evidencias solicitadas; revisá las respuestas."
        )
    proceso = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "pruebas",
            "-p",
            "test_permisos_pe3.py",
            "-v",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if proceso.returncode:
        raise RuntimeError(proceso.stderr)
    reporte["tests"] = proceso.stderr
    carpeta = ROOT / "evidencia"
    carpeta.mkdir(exist_ok=True)
    temporal = carpeta / "pe3.tmp"
    temporal.write_text(json.dumps(reporte, ensure_ascii=False, indent=2))
    temporal.replace(carpeta / "pe3.json")
    print(
        json.dumps(
            [c["resumen"] for c in reporte["configuraciones"]], ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
