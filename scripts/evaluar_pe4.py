"""Cinco conversaciones en procesos nuevos, con dos decisiones ingresadas por la persona que ejecuta."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for numero in (1043, 2091):
        p.add_argument(f"--decision-{numero}", choices=["aprobar", "rechazar"])
    args = p.parse_args()
    evid = ROOT / "evidencia"
    evid.mkdir(exist_ok=True)
    carpeta = Path(tempfile.mkdtemp(prefix="pe4-", dir=evid))
    base = carpeta / "crm.sqlite"

    def proceso(script, *args):
        with subprocess.Popen(
            [sys.executable, str(ROOT / "src" / script), *map(str, args)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            text=True,
        ) as hijo:
            salida, _ = hijo.communicate()
            if hijo.returncode:
                raise RuntimeError(f"{script} terminó con código {hijo.returncode}.")
            return hijo.pid, salida

    def cli(*op):
        pid, s = proceso("agente.py", "--datos", carpeta, *op)
        return {"pid": pid, **json.loads(s)}

    def filas():
        with sqlite3.connect(base) as db:
            return {
                i: {"seguimiento": t, "version": v}
                for i, t, v in db.execute(
                    "SELECT id,seguimiento,version FROM oportunidades ORDER BY id"
                )
            }

    _, salida_mcp = proceso("cliente_mcp.py", "--db", base)
    _, mermaid = proceso("agente.py", "--datos", carpeta, "mermaid")
    escenarios = [
        ("doc-01", "¿Qué significa el código ZK-4821 del catálogo comercial?", 3),
        ("crm-02", "¿Cuál es el seguimiento de OP-1043?", 3),
        ("alta-03", "Registrá seguimiento en OP-1043: Enviar checklist del sandbox", 3),
        ("alta-04", "Registrá seguimiento en OP-2091: Agendar firma de contrato", 3),
        ("tope-05", "Consultá OP-1043, OP-2091 y OP-3012", 2),
    ]
    casos = []
    for hilo, consulta, maximo in escenarios:
        print(hilo, consulta, file=sys.stderr, flush=True)
        antes = filas()
        inicio = cli(
            "consultar",
            "--thread-id",
            hilo,
            "--consulta",
            consulta,
            "--max-pasos",
            maximo,
        )
        caso = {
            "thread_id": hilo,
            "consulta": consulta,
            "antes": antes,
            "inicio": inicio,
        }
        fin = inicio
        if hilo in ("alta-03", "alta-04"):
            pausa = inicio["pendiente_aprobacion"]
            assert pausa is not None and filas() == antes
            print(json.dumps(pausa, ensure_ascii=False), file=sys.stderr)
            leido = cli("ver", "--thread-id", hilo)
            assert leido["pendiente_aprobacion"] == pausa
            decision = args.decision_1043 if hilo == "alta-03" else args.decision_2091
            if decision is None:
                decision = input("Decisión humana (aprobar/rechazar): ").strip()
            if decision not in {"aprobar", "rechazar"}:
                raise ValueError("Decisión inválida.")
            fin = cli("retomar", "--thread-id", hilo, "--decision", decision)
            caso.update(decision=decision, recuperado=leido, durante=antes)
            assert (
                fin["thread_id"] == inicio["thread_id"]
                and fin["pendiente_aprobacion"] is None
            )
            op = pausa["parametros"]["oportunidad"]
            esperado = antes.copy()
            if decision == "aprobar":
                esperado[op] = {
                    "seguimiento": pausa["parametros"]["seguimiento"],
                    "version": antes[op]["version"] + 1,
                }
            assert filas() == esperado
        else:
            assert filas() == antes and fin["pendiente_aprobacion"] is None
        caso.update(fin=fin, despues=filas())
        casos.append(caso)
    assert "transferencias:01:01" in casos[0]["fin"]["respuesta"]
    assert "Preparar piloto" in casos[1]["fin"]["respuesta"]
    assert casos[4]["fin"]["pasos"] == 2 and "límite" in casos[4]["fin"]["respuesta"]
    if {casos[2]["decision"], casos[3]["decision"]} != {"aprobar", "rechazar"}:
        raise ValueError(
            "Para el informe se necesita un ejemplo de cada camino. Las decisiones de esta ejecución quedaron en su base aislada."
        )
    with sqlite3.connect(base) as db:
        auditoria = db.execute(
            "SELECT usuario, aprobada, resultado IS NOT NULL FROM decisiones ORDER BY rowid"
        ).fetchall()
    r = {
        "mcp": json.loads(salida_mcp),
        "casos": casos,
        "auditoria": auditoria,
        "mermaid": mermaid,
        "directorio": carpeta.name,
    }
    transcript = json.dumps(r, ensure_ascii=False, indent=2)
    (carpeta / "trazas.json").write_text(transcript)
    (ROOT / "docs/agente_pe4.mmd").write_text(mermaid)
    temporal = carpeta / "ultimo.tmp"
    temporal.write_text(transcript)
    os.replace(temporal, evid / "pe4.json")
    print("Cinco conversaciones verificadas. Evidencia en", carpeta)


if __name__ == "__main__":
    main()
