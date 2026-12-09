import json
import re
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from ..domain.agente import Autorizaciones, Escritura, Herramientas, Plan
from ..domain.models import Entrada, Rol
from ..domain.ports import ErrorProveedor, ModeloLenguaje

IDS = re.compile(r"\bOP-[0-9]{4}\b", re.IGNORECASE)
PLANTILLA = Path(__file__).with_name("plan_agente.txt").read_text()
Destino = Literal["ejecutar_herramienta", "pedir_aprobacion", "responder"]


class EstadoAgente(TypedDict):
    mensajes: list[dict]
    usuario: dict
    pasos: int
    max_pasos: int
    turno: str
    plan: dict | None
    lecturas: list[dict]
    pendiente_aprobacion: dict | None
    herramienta: str
    parametros: dict
    destino: Destino
    conclusion: str
    traza: list[str]


def interpretar(
    mensajes: list[dict], modelo: ModeloLenguaje | None, mcp: Herramientas
) -> Plan:
    consulta = mensajes[-1]["contenido"]
    ids = list(dict.fromkeys(i.upper() for i in IDS.findall(consulta)))
    # Los pedidos operativos explícitos son reproducibles incluso sin conexión.
    registro = re.fullmatch(
        r"(?:registrá|registrar|registra|guardá|guarda|guardar)\s+(?:el\s+)?seguimiento\s+(?:en|para|de)\s+(OP-[0-9]{4})\s*:\s*(.+)",
        consulta,
        re.IGNORECASE,
    )
    if registro:
        return Plan(
            accion="registrar",
            oportunidades=[registro[1].upper()],
            seguimiento=registro[2],
        )
    if ids and re.fullmatch(
        r"(?:consultá|consulta|consultar|mostrá|mostrar)\s+(?:la[s]?\s+oportunidad(?:es)?\s+)?OP-[0-9]{4}(?:(?:\s*,\s*|\s+y\s+)OP-[0-9]{4})*\s*[.?!]?",
        consulta,
        re.IGNORECASE,
    ):
        return Plan(accion="consultar", oportunidades=ids, seguimiento=None)
    if ids and re.fullmatch(
        r"¿?cuál es el (?:estado|seguimiento) de OP-[0-9]{4}\??",
        consulta,
        re.IGNORECASE,
    ):
        return Plan(accion="consultar", oportunidades=ids, seguimiento=None)
    if not ids and re.match(
        r"^¿?\s*(qué|cómo|cuál|cuándo|quién|dónde)\b", consulta, re.IGNORECASE
    ):
        return Plan(accion="documentos", oportunidades=[], seguimiento=None)
    if modelo:
        catalogo = [
            {
                "name": "buscar_documentos",
                "description": "Consulta fuentes internas con los permisos del rol.",
            }
        ]
        catalogo.extend(
            {"name": h["name"], "description": h["description"]} for h in mcp.listar()
        )
        r = modelo.responder(
            PLANTILLA,
            json.dumps(
                {"mensajes": mensajes[-8:], "herramientas": catalogo},
                ensure_ascii=False,
            ),
        )
        if not r.rechazo:
            return Plan.model_validate_json(r.texto)
    return Plan(accion="aclarar", oportunidades=[], seguimiento=None)


def construir(
    checkpointer,
    mcp: Herramientas,
    autorizaciones: Autorizaciones,
    buscar_documentos,
    modelo=None,
):
    def decidir(e: EstadoAgente):
        def salida(destino, detalle, **datos):
            return {
                "destino": destino,
                "traza": [*e["traza"], "decidir · " + detalle],
                **datos,
            }

        if e["conclusion"]:
            return salida("responder", "cerrar")
        try:
            plan = (
                Plan.model_validate(e["plan"])
                if e["plan"]
                else interpretar(e["mensajes"], modelo, mcp)
            )
        except (ValidationError, ErrorProveedor) as exc:
            return salida("responder", "interpretación fallida", conclusion=str(exc))
        accion, ids = plan.accion, plan.oportunidades
        consulta = e["mensajes"][-1]["contenido"]
        if accion == "aclarar" or (
            accion in {"consultar", "registrar"}
            and (not ids or not set(ids) <= {i.upper() for i in IDS.findall(consulta)})
        ):
            return salida(
                "responder",
                "aclarar",
                conclusion="Indicá la consulta, o la operación y su ID OP-0000.",
            )
        if accion != "documentos" and e["usuario"]["rol"] != "sales":
            return salida(
                "responder",
                "acceso restringido",
                conclusion="El acceso al CRM está reservado a Sales.",
            )
        if accion == "registrar" and (
            len(ids) != 1 or not plan.seguimiento or plan.seguimiento not in consulta
        ):
            return salida(
                "responder",
                "faltan parámetros",
                conclusion="Indicá una oportunidad y el texto exacto del seguimiento.",
            )
        leidos = {r["id"] for r in e["lecturas"]}
        faltan = [i for i in ids if i not in leidos]
        if accion == "consultar" and not faltan:
            detalle = " · ".join(
                f"{r['id']} ({r['cliente']}): {r['seguimiento']}" for r in e["lecturas"]
            )
            return salida("responder", "lecturas completas", conclusion=detalle)
        if e["pasos"] >= e["max_pasos"]:
            return salida(
                "responder",
                "límite",
                conclusion=f"Alcancé el límite de {e['max_pasos']} pasos. Lecturas completadas: {', '.join(sorted(leidos)) or 'ninguna'}. La solicitud quedó incompleta.",
            )
        datos = {"plan": plan.model_dump()}
        if accion == "documentos":
            return salida(
                "ejecutar_herramienta",
                "buscar_documentos",
                herramienta="buscar_documentos",
                parametros={},
                **datos,
            )
        if faltan:
            return salida(
                "ejecutar_herramienta",
                "consultar_oportunidad",
                herramienta="consultar_oportunidad",
                parametros={"oportunidad": faltan[0]},
                **datos,
            )
        try:
            propuesta = Escritura(
                oportunidad=ids[0],
                seguimiento=plan.seguimiento,
                version=e["lecturas"][0]["version"],
                operacion=e["turno"],
            )
        except ValidationError:
            return salida(
                "responder",
                "texto inválido",
                conclusion="El seguimiento debe tener entre 5 y 300 caracteres.",
            )
        return salida(
            "pedir_aprobacion",
            "solicitar decisión",
            pendiente_aprobacion=propuesta.model_dump(),
            **datos,
        )

    def pedir_aprobacion(e: EstadoAgente):
        propuesta = Escritura.model_validate(e["pendiente_aprobacion"])
        decision = interrupt(
            {
                "herramienta": "registrar_seguimiento",
                "parametros": propuesta.model_dump(),
                "usuario": e["usuario"]["id"],
                "seguimiento_anterior": e["lecturas"][0]["seguimiento"],
            }
        )
        if type(decision) is not bool:
            raise ValueError("La decisión humana debe ser un booleano.")
        autorizaciones.decidir(propuesta, e["usuario"]["id"], decision)
        if not decision:
            return {
                "destino": "responder",
                "pendiente_aprobacion": None,
                "conclusion": f"Rechazaste la propuesta para {propuesta.oportunidad}. El seguimiento se conservó.",
                "traza": [*e["traza"], "pedir_aprobacion · rechazada"],
            }
        return {
            "destino": "ejecutar_herramienta",
            "herramienta": "registrar_seguimiento",
            "parametros": propuesta.model_dump(),
            "traza": [*e["traza"], "pedir_aprobacion · aprobada"],
        }

    def ejecutar_herramienta(e: EstadoAgente):
        nombre = e["herramienta"]
        datos = {
            "pasos": e["pasos"] + 1,
            "traza": [*e["traza"], f"ejecutar · {nombre}"],
            "pendiente_aprobacion": None,
        }
        try:
            if nombre == "buscar_documentos":
                r = buscar_documentos(
                    Entrada(
                        rol=Rol(e["usuario"]["rol"]),
                        consulta=e["mensajes"][-1]["contenido"],
                    )
                )
                citas = ", ".join(f.fragmento_id for f in r.fuentes)
                datos["conclusion"] = r.respuesta + (f" [{citas}]" if citas else "")
            elif nombre == "consultar_oportunidad":
                datos["lecturas"] = [
                    *e["lecturas"],
                    mcp.llamar(nombre, e["parametros"]),
                ]
            elif nombre == "registrar_seguimiento":
                r = mcp.llamar(nombre, e["parametros"])
                datos["conclusion"] = (
                    f"Registré «{r['seguimiento']}» en {r['oportunidad']} (versión {r['version']})."
                )
            else:
                raise ValueError("Herramienta desconocida.")
        except (ErrorProveedor, ValueError, FileNotFoundError) as exc:
            datos["conclusion"] = f"No pude completar {nombre}. {exc}"
        return datos

    def responder(e: EstadoAgente):
        return {
            "mensajes": [
                *e["mensajes"],
                {"rol": "asistente", "contenido": e["conclusion"]},
            ],
            "traza": [*e["traza"], "responder"],
        }

    g = StateGraph(EstadoAgente)
    for nodo in (decidir, ejecutar_herramienta, pedir_aprobacion, responder):
        g.add_node(nodo.__name__, nodo)
    g.add_edge(START, "decidir")
    g.add_conditional_edges(
        "decidir",
        lambda e: e["destino"],
        ["ejecutar_herramienta", "pedir_aprobacion", "responder"],
    )
    g.add_edge("ejecutar_herramienta", "decidir")
    g.add_conditional_edges(
        "pedir_aprobacion",
        lambda e: e["destino"],
        ["ejecutar_herramienta", "responder"],
    )
    g.add_edge("responder", END)
    return g.compile(checkpointer=checkpointer)
