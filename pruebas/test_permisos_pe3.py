"""Integración real. Se requiere ChromaDB con el modelo MiniLM instalado."""

import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from onboarding.application.rag import RAG
from onboarding.domain.models import Entrada, Rol
from onboarding.domain.ports import Consumo, RespuestaLLM
from onboarding.infrastructure.chroma_rag import DOCUMENTOS, IndiceChroma, ingestar


class PermisosChroma(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.col = ingestar(DOCUMENTOS, almacen=Path(cls.tmp.name))
        cls.indice = IndiceChroma(cls.col)

    def comprobar_aislamiento(self, rol, documento, secreto, consulta):
        modelo = Mock()
        modelo.responder.return_value = RespuestaLLM(
            '{"citas":[]}', Consumo(0, 0, Decimal(0))
        )
        rag = RAG(self.indice, modelo)
        # Control positivo: la referencia y el secreto sí existen en el almacén.
        reales = self.col.get(where={"documento": documento}, include=["documents"])
        self.assertIn(secreto, " ".join(reales["documents"]))
        filtro = {f"acl_{rol.value}": True}
        with patch.object(self.indice, "coleccion", wraps=self.col) as col:
            for hibrida in (False, True):
                encontrados = rag.buscar(consulta, rol, k=100, hibrida=hibrida)
                self.assertTrue(encontrados)
                self.assertNotIn(documento, {f.documento for f in encontrados})
            rag.responder(Entrada(rol=rol, consulta=consulta))
            for metodo in (col.query, col.get):
                self.assertTrue(metodo.called)
                for llamada in metodo.call_args_list:
                    self.assertEqual(llamada.kwargs["where"], filtro)
        modelo.responder.assert_called_once()
        sistema, datos = modelo.responder.call_args.args
        self.assertNotIn(secreto, sistema + datos)
        self.assertNotIn(
            documento, {f["documento"] for f in json.loads(datos)["fragmentos"]}
        )

    def test_sales_excluye_nosis(self):
        self.comprobar_aislamiento(
            Rol.sales,
            "nosis",
            "coincidencia de homónimos",
            "¿Qué contiene la bitácora de reuniones?",
        )

    def test_compliance_excluye_contrato(self):
        self.comprobar_aislamiento(
            Rol.compliance,
            "contrato",
            "anexo de garantías",
            "¿Cómo investiga Compliance una alerta en Nosis?",
        )

    def test_legales_excluye_bitacora(self):
        self.comprobar_aislamiento(
            Rol.legales,
            "bitacora",
            "demo privada el martes",
            "¿Cómo termina la revisión contractual y firma?",
        )

    def test_identificador_sin_permiso_no_llama_al_modelo(self):
        modelo = Mock()
        entrada = Entrada(rol=Rol.sales, consulta="¿Qué indica RISK-NOSIS-41?")
        salida = RAG(self.indice, modelo).responder(entrada)
        self.assertTrue(salida.requiere_humano)
        self.assertEqual(salida.fuentes, [])
        modelo.responder.assert_not_called()

    def test_rechaza_cita_ajena(self):
        modelo = Mock()
        modelo.responder.return_value = RespuestaLLM(
            '{"citas":[{"fragmento_id":"nosis:02:01","cita":"dato privado"}]}',
            Consumo(0, 0, Decimal(0)),
        )
        salida = RAG(self.indice, modelo).responder(
            Entrada(rol=Rol.sales, consulta="¿Qué incluye la bitácora de reuniones?")
        )
        self.assertTrue(salida.requiere_humano)
        self.assertFalse(salida.fuentes)
        self.assertEqual(modelo.responder.call_count, 2)
