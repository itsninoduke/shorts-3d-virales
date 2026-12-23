"""Copia plantillas propias sin sobrescribir un short existente."""
from pathlib import Path
import re
import shutil

from .common import FORMATS, read_json, write_json


def create(directory, fmt):
    directory = Path(directory)
    if fmt not in FORMATS:
        raise ValueError("Formato IA desconocido")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", directory.name):
        raise ValueError("Usa un slug con minúsculas, números y guiones")
    directory.mkdir(parents=True, exist_ok=False)
    template = Path(__file__).parent / "plantillas" / fmt
    for name in ("guion.md", "biblia.json", "planos.json"):
        shutil.copyfile(template / name, directory / name)
    for folder in ("referencias", "imagenes", "clips", "voces"):
        (directory / folder).mkdir()
    write_json(directory / "meta.json", {"slug": directory.name, "formato": fmt,
                                         "titulo": read_json(directory / "planos.json")["titulo_pie"]})
    return directory
