#!/usr/bin/env python3
"""Empaqueta el skill en un .zip para el alumno, con el gate de similitud como puerta (W13).

Uso: python3 setup/empaquetar_zip.py [salida.zip] [--sin-similitud-air] [--ref DIR ...]
Corre pipeline/qa_similitud.py primero; si FALLA no se crea el zip. Deja fuera carpetas de trabajo, validaciones,
secretos y la referencia ajena (_calco_ref). Nunca incluye qa_similitud.json con rutas del corpus ajeno.
"""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
# Lista blanca: solo esto llega al alumno (más, dentro, lo que no excluyan las reglas de abajo).
RAIZ_PERMITIDA = {"SKILL.md", ".gitignore", ".gitattributes", "blender", "docs", "ejemplos", "formatos", "pipeline",
                  "recursos", "setup", "tests"}
FUERA = {".git", "__pycache__", ".pytest_cache", "_calco_ref", "shorts", "pruebas-nube", "wt", ".venv", "node_modules"}
# Trabajo interno, calcos de material ajeno y archivos con datos personales (voz propia).
FUERA_RUTAS = ("docs/fragmentos/", "ejemplos/calco-fijacion/", "ejemplos/calco-vasos/", "ejemplos/miniatura-calco/",
               "ejemplos/azucar/", "ejemplos/cafeina/", "ejemplos/poblacion/", "ejemplos/roblox-escuela/",   # formato viejo, no corren
               "recursos/archivo-w23/", "recursos/licencias.d/W23.json", "blender/dev_", "blender/escena_largo.py.bak", "pipeline/cloud_w25")
# Pruebas que solo corren con ese material interno.
FUERA_TESTS = ("tests/test_w70_entrega.py", "tests/test_cartoon_v1.py", "tests/test_cloud.py", "tests/test_doc_escenas.py", "tests/test_documental_v2.py")
SECRETOS = {"config.local.json", "qa_similitud.json"}


def versionados(raiz):
    """Rutas en git (deja fuera descargas y cachés locales). None si la carpeta no es un repo (p. ej. un zip abierto)."""
    if not (Path(raiz) / ".git").exists():
        return None
    r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z"], capture_output=True)
    return None if r.returncode else set(r.stdout.decode("utf-8").split("\0"))


def archivos(raiz=SKILL):
    en_git = versionados(raiz)
    for p in sorted(Path(raiz).rglob("*")):
        rel = p.relative_to(raiz)
        ruta = rel.as_posix()
        if (not p.is_file() or p.is_symlink() or rel.parts[0] not in RAIZ_PERMITIDA or set(rel.parts) & FUERA
                or ruta.startswith(FUERA_RUTAS) or ruta in FUERA_TESTS
                or any(x.startswith(".") and x.endswith("-validation") for x in rel.parts)
                or p.name in SECRETOS or p.name.startswith(".env")
                or p.suffix in {".pem", ".key", ".pyc", ".zip", ".tar", ".bak"}
                or (en_git is not None and ruta not in en_git)):
            continue
        yield p, rel


def gates_empaquetar():
    """Gates de la etapa `empaquetar` declarados en los JSON de formato (sin repetidos). El de similitud
    es obligatorio aunque ningún JSON lo declare."""
    sys.path.insert(0, str(SKILL / "pipeline"))
    import registro
    specs = {}
    for fmt in registro.load_formats().values():
        for g in registro.gate_specs(fmt, "empaquetar"):
            specs.setdefault(g["id"], g)
    specs.setdefault("qa_similitud", {"id": "qa_similitud", "script": "qa_similitud.py", "args": []})
    return list(specs.values())


def comandos_gates(a):
    out = []
    for spec in gates_empaquetar():
        script = (SKILL / "pipeline" / spec["script"]).resolve()
        if not script.is_relative_to(SKILL / "pipeline") or not script.is_file():
            sys.exit(f"FALLA: script de gate inexistente: {spec['script']}")
        cmd = [sys.executable, str(script), *map(str, spec.get("args", []))]
        if spec["id"] == "qa_similitud":
            cmd += ["--salida", str(SKILL.parent / "qa_similitud.json")]
            for r in a.ref:
                cmd += ["--ref", r]
            if a.sin_air:
                cmd += ["--sin-air"]
        out.append((spec, cmd))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("salida", nargs="?", type=Path, default=SKILL.parent / "canal-faceless-skill.zip")
    ap.add_argument("--ref", action="append", default=[])
    ap.add_argument("--sin-air", action="store_true")
    a = ap.parse_args(argv)
    for spec, cmd in comandos_gates(a):
        if subprocess.run(cmd).returncode:
            sys.exit(f"FALLA: el gate {spec['id']} no pasa; no se crea el zip"
                     + (" (revisa qa_similitud.json)" if spec["id"] == "qa_similitud" else ""))
    if a.salida.exists():
        sys.exit(f"FALLA: ya existe {a.salida}; elige otro nombre")
    with zipfile.ZipFile(a.salida, "w", zipfile.ZIP_DEFLATED) as z:
        n = 0
        for p, rel in archivos():
            z.write(p, Path("canal-faceless") / rel)
            n += 1
    print(f"OK {a.salida} ({n} archivos)")


if __name__ == "__main__":
    main()
