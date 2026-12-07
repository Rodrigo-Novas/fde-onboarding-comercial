import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from onboarding.application.rag import RAG
from onboarding.domain.models import Entrada, Rol
from onboarding.domain.ports import Consumo, RespuestaLLM
from onboarding.domain.rag import Fragmento


class RespuestaConFuentes(unittest.TestCase):
    def test_seleccion_valida_despues_de_cita_inventada(self):
        f = Fragmento(
            "bitacora", "Acuerdos", "bitacora:01:01", "El BD confirma los acuerdos."
        )
        indice = Mock()
        indice.autorizados.return_value = indice.vectorial.return_value = [f]
        modelo = Mock()
        entradas = []

        def proveedor(_, datos):
            entradas.append(json.loads(datos))
            cita = "Inventada" if len(entradas) == 1 else f.texto
            texto = json.dumps(
                {"citas": [{"fragmento_id": f.fragmento_id, "cita": cita}]}
            )
            return RespuestaLLM(texto, Consumo(0, 0, Decimal(0)))

        modelo.responder.side_effect = proveedor
        salida = RAG(indice, modelo).responder(
            Entrada(consulta="¿Quién confirma los acuerdos?", rol=Rol.sales)
        )
        self.assertEqual(salida.respuesta, f.texto)
        self.assertEqual(salida.fuentes[0].documento, "bitacora")
        self.assertEqual(salida.fuentes[0].fragmento_id, f.fragmento_id)
        self.assertFalse(salida.requiere_humano)
        self.assertEqual(len(entradas), 2)
