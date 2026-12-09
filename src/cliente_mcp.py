import argparse
import json
from pathlib import Path

from onboarding.infrastructure.cliente_mcp import sesion

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Lista las herramientas MCP y hace una lectura real por stdio."
    )
    parser.add_argument("--db", type=Path, default=Path(".agente/crm.sqlite"))
    parser.add_argument("--oportunidad", default="OP-1043")
    args = parser.parse_args()
    with sesion(args.db, "bd-demo", "sales") as cliente:
        print(
            json.dumps(
                {
                    "tools/list": cliente.listar(),
                    "tools/call": {
                        "name": "consultar_oportunidad",
                        "arguments": {"oportunidad": args.oportunidad},
                        "result": cliente.llamar(
                            "consultar_oportunidad", {"oportunidad": args.oportunidad}
                        ),
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
