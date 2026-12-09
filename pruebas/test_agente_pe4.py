import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from onboarding.domain.agente import Escritura
from onboarding.infrastructure.cliente_mcp import sesion
from onboarding.infrastructure.crm_sqlite import CRM
from servidor_mcp import Servidor


class AprobacionCRM(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "crm.sqlite"
        self.crm = CRM(self.db)
        self.p = Escritura(
            oportunidad="OP-1043",
            seguimiento="Enviar una demo",
            version=0,
            operacion="a" * 32,
        )
        self.usuario = "bd-prueba"

    def test_deniega_escritura_directa_y_cambio_de_parametros(self):
        with sesion(self.db, self.usuario, "sales") as cliente:
            with self.assertRaisesRegex(ValueError, "Falta aprobación"):
                cliente.llamar("registrar_seguimiento", self.p.model_dump())
            self.crm.decidir(self.p, self.usuario, True)
            with self.assertRaisesRegex(ValueError, "Falta aprobación"):
                cliente.llamar(
                    "registrar_seguimiento",
                    {**self.p.model_dump(), "seguimiento": "Un texto diferente"},
                )
            self.assertEqual(
                cliente.llamar("consultar_oportunidad", {"oportunidad": "OP-1043"})[
                    "version"
                ],
                0,
            )

    def test_replay_no_duplica_y_detecta_version_obsoleta(self):
        otro = self.p.model_copy(update={"operacion": "b" * 32})
        self.crm.decidir(self.p, self.usuario, True)
        self.crm.decidir(otro, self.usuario, True)
        with sesion(self.db, self.usuario, "sales") as cliente:
            primero = cliente.llamar("registrar_seguimiento", self.p.model_dump())
            self.assertEqual(
                primero, cliente.llamar("registrar_seguimiento", self.p.model_dump())
            )
            with self.assertRaisesRegex(ValueError, "registro cambió"):
                cliente.llamar("registrar_seguimiento", otro.model_dump())
            self.assertEqual(
                cliente.llamar("consultar_oportunidad", {"oportunidad": "OP-1043"})[
                    "version"
                ],
                1,
            )

    def test_rechazo_es_inmutable(self):
        self.crm.decidir(self.p, self.usuario, False)
        with self.assertRaises(ValueError):
            self.crm.decidir(self.p, self.usuario, True)
        with (
            sesion(self.db, self.usuario, "sales") as cliente,
            self.assertRaisesRegex(ValueError, "Falta aprobación"),
        ):
            cliente.llamar("registrar_seguimiento", self.p.model_dump())

    def test_rol_sin_acceso_no_ve_herramientas_crm(self):
        with sesion(self.db, "leg-demo", "legales") as cliente:
            self.assertEqual(cliente.listar(), [])
            with self.assertRaisesRegex(ValueError, "no disponible"):
                cliente.llamar("consultar_oportunidad", {"oportunidad": "OP-1043"})

    def test_mcp_rechaza_id_nulo_antes_de_consultar(self):
        s = Servidor(self.crm, self.usuario, "sales")
        s.ejecutar("initialize", {"protocolVersion": "2025-06-18"})
        s.ejecutar("notifications/initialized", {})
        res = s.procesar(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "method": "tools/call",
                    "params": {
                        "name": "consultar_oportunidad",
                        "arguments": {"oportunidad": "OP-1043"},
                    },
                }
            )
        )
        self.assertEqual(res["error"]["code"], -32600)
        self.assertNotIn("result", res)
