import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import asdict
from pathlib import Path

from ..domain.models import Rol
from ..domain.rag import Fragmento

RAIZ = Path(__file__).resolve().parents[3]
DOCUMENTOS = RAIZ / "docs/rag"
ALMACEN = RAIZ / ".chroma"


def pagina_pdf(ruta: Path, pagina: int) -> str:
    if sys.platform == "darwin":
        return subprocess.check_output(
            [
                "osascript",
                "-l",
                "JavaScript",
                str(RAIZ / "scripts/leer_pagina_pdf.js"),
                str(ruta),
                str(pagina),
            ],
            text=True,
        )
    from pypdf import PdfReader

    return PdfReader(ruta).pages[pagina - 1].extract_text()


def ventanas(texto: str, tamano: int, solape: int):
    """Ventanas por caracteres con límites de palabra y avance garantizado."""
    inicio = 0
    while inicio < len(texto):
        fin = min(inicio + tamano, len(texto))
        if fin < len(texto):
            corte = texto.rfind(" ", inicio, fin + 1)
            if corte > inicio:
                fin = corte
        yield texto[inicio:fin].strip()
        if fin == len(texto):
            break
        siguiente = texto.find(" ", max(inicio + 1, fin - solape), fin + 1)
        inicio = siguiente + 1 if siguiente >= 0 else fin
        while inicio < len(texto) and texto[inicio] == " ":
            inicio += 1


def cargar(carpeta: Path, tamano: int, solape: int) -> list[tuple[Fragmento, dict]]:
    if tamano < 30 or not 0 <= solape < tamano:
        raise ValueError("Se requiere tamaño ≥30 y solape entre 0 y tamaño−1.")
    registros = []
    vistos = set()
    for doc in json.loads((carpeta / "manifest.json").read_text()):
        nombre = doc["documento"]
        if nombre in vistos or not doc["roles"]:
            raise ValueError(f"Documento repetido o sin roles: {nombre}")
        vistos.add(nombre)
        roles = {Rol(r) for r in doc["roles"]}
        ruta = (carpeta / doc["archivo"]).resolve()
        if ruta.suffix == ".pdf":
            secciones = [(doc["seccion"], pagina_pdf(ruta, doc["pagina"]))]
        else:
            partes = re.split(r"^##\s+(.+?)\s*$", ruta.read_text(), flags=re.MULTILINE)
            secciones = list(zip(partes[1::2], partes[2::2]))
        if not secciones:
            raise ValueError(f"Faltan secciones en {ruta.name}")
        for n, (seccion, contenido) in enumerate(secciones, 1):
            limpio = " ".join(
                unicodedata.normalize("NFC", contenido).replace("\x00", "").split()
            )
            if not limpio:
                raise ValueError(f"Sección vacía: {nombre}/{seccion}")
            for i, texto in enumerate(ventanas(limpio, tamano, solape), 1):
                frag = Fragmento(nombre, seccion, f"{nombre}:{n:02}:{i:02}", texto)
                meta = {
                    "documento": nombre,
                    "seccion": seccion,
                    "archivo": ruta.name,
                    "roles": ",".join(sorted(r.value for r in roles)),
                    **{f"acl_{r.value}": r in roles for r in Rol},
                }
                if "pagina" in doc:
                    meta["pagina"] = doc["pagina"]
                registros.append((frag, meta))
    if not registros:
        raise ValueError("El manifiesto no contiene documentos.")
    return registros


def cliente(almacen: Path):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(
        path=str(almacen), settings=Settings(anonymized_telemetry=False)
    )


def ingestar(
    carpeta: Path = DOCUMENTOS,
    *,
    almacen: Path = ALMACEN,
    tamano: int = 430,
    solape: int = 60,
):
    """Publica una colección completa después de guardar y verificar los fragmentos."""
    registros = cargar(Path(carpeta), tamano, solape)
    # Incluye ACL, contenido y versión del índice en la identidad de la colección.
    datos = [(asdict(f), m) for f, m in registros]
    firma = hashlib.sha256(json.dumps(datos, sort_keys=True).encode()).hexdigest()[:20]
    nombre = f"onboarding-minilm-v1-{firma}"
    db = cliente(almacen)
    col = db.get_or_create_collection(
        nombre, configuration={"hnsw": {"space": "cosine"}}
    )
    if col.count() != len(registros):
        for inicio in range(0, len(registros), 64):
            lote = registros[inicio : inicio + 64]
            col.upsert(
                ids=[f.fragmento_id for f, _ in lote],
                documents=[f.texto for f, _ in lote],
                metadatas=[m for _, m in lote],
            )
    if col.count() != len(registros):
        raise RuntimeError(
            "Ingesta incompleta, se conserva la colección activa anterior."
        )
    with tempfile.NamedTemporaryFile(dir=almacen, mode="w", delete=False) as tmp:
        tmp.write(nombre)
    os.replace(tmp.name, almacen / "activa")
    return col


class IndiceChroma:
    def __init__(self, coleccion):
        self.coleccion = coleccion

    @classmethod
    def abrir(cls, almacen: Path = ALMACEN):
        nombre = (almacen / "activa").read_text()
        return cls(cliente(almacen).get_collection(nombre))

    def autorizados(self, rol: Rol) -> list[Fragmento]:
        datos = self.coleccion.get(
            where={f"acl_{rol.value}": True}, include=["documents", "metadatas"]
        )
        return [
            Fragmento(m["documento"], m["seccion"], i, t)
            for i, t, m in zip(
                datos["ids"], datos["documents"], datos["metadatas"], strict=True
            )
        ]

    def vectorial(self, consulta: str, rol: Rol, k: int) -> list[Fragmento]:
        datos = self.coleccion.query(
            query_texts=[consulta],
            n_results=k,
            where={f"acl_{rol.value}": True},
            include=["documents", "metadatas", "distances"],
        )
        return [
            Fragmento(m["documento"], m["seccion"], i, t, 1 - d)
            for i, t, m, d in zip(
                datos["ids"][0],
                datos["documents"][0],
                datos["metadatas"][0],
                datos["distances"][0],
                strict=True,
            )
        ]
