"""Dónde está el CLI de Claude Code para el revisor independiente.

La app de escritorio guarda su binario fuera del PATH y lo anuncia en CLAUDE_CODE_EXECPATH. El prompt se manda
por stdin: con la instalación de npm en Windows (claude.cmd), cmd.exe corta un argumento en el primer salto de línea."""
import os
import shutil
from pathlib import Path


def buscar_claude():
    ruta = shutil.which("claude")
    if ruta:
        return ruta
    ruta = os.environ.get("CLAUDE_CODE_EXECPATH", "")
    return ruta if ruta and Path(ruta).is_file() else None
