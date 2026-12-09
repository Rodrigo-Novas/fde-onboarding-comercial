import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from ..domain.agente import Escritura, Lectura


class CRM:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.conexion() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS oportunidades (
                    id TEXT PRIMARY KEY, cliente TEXT NOT NULL,
                    seguimiento TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS decisiones (
                    operacion TEXT PRIMARY KEY, parametros TEXT NOT NULL, usuario TEXT NOT NULL,
                    aprobada INTEGER NOT NULL, resultado TEXT);
                INSERT OR IGNORE INTO oportunidades(id, cliente, seguimiento) VALUES
                    ('OP-1043', 'Delta Demo', 'Preparar piloto'),
                    ('OP-2091', 'Andes Demo', 'Confirmar fecha de demo'),
                    ('OP-3012', 'Sur Demo', 'Revisar propuesta');
            """)

    @contextmanager
    def conexion(self):
        with closing(sqlite3.connect(self.ruta, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def leer(self, p: Lectura) -> dict:
        with self.conexion() as db:
            fila = db.execute(
                "SELECT * FROM oportunidades WHERE id=?", (p.oportunidad,)
            ).fetchone()
            if not fila:
                raise ValueError("La oportunidad no existe.")
            return dict(fila)

    def decidir(self, propuesta: Escritura, usuario: str, aprobada: bool) -> None:
        """Puerto privado del supervisor. La decisión es inmutable y tolera replay."""
        with self.conexion() as db:
            datos = (propuesta.model_dump_json(), usuario, int(aprobada))
            db.execute(
                "INSERT OR IGNORE INTO decisiones(operacion,parametros,usuario,aprobada) VALUES(?,?,?,?)",
                (propuesta.operacion, *datos),
            )
            fila = db.execute(
                "SELECT parametros,usuario,aprobada FROM decisiones WHERE operacion=?",
                (propuesta.operacion,),
            ).fetchone()
            if tuple(fila) != datos:
                raise ValueError("La decisión ya registrada es distinta.")

    def registrar(self, p: Escritura, usuario: str) -> dict:
        import json

        with self.conexion() as db:
            db.execute("BEGIN IMMEDIATE")
            fila = db.execute(
                "SELECT * FROM decisiones WHERE operacion=?", (p.operacion,)
            ).fetchone()
            if (
                not fila
                or not fila["aprobada"]
                or fila["usuario"] != usuario
                or fila["parametros"] != p.model_dump_json()
            ):
                raise ValueError("Falta aprobación para estos parámetros y usuario.")
            if fila["resultado"]:
                return json.loads(fila["resultado"])
            cambio = db.execute(
                "UPDATE oportunidades SET seguimiento=?, version=version+1 WHERE id=? AND version=?",
                (p.seguimiento, p.oportunidad, p.version),
            )
            if cambio.rowcount != 1:
                raise ValueError(
                    "El registro cambió; consultalo y solicitá una nueva aprobación."
                )
            resultado = {
                "oportunidad": p.oportunidad,
                "seguimiento": p.seguimiento,
                "version": p.version + 1,
            }
            db.execute(
                "UPDATE decisiones SET resultado=? WHERE operacion=?",
                (json.dumps(resultado), p.operacion),
            )
            return resultado
