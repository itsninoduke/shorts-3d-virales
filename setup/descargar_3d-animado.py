#!/usr/bin/env python3
"""Descarga assets públicos para 3D animado. Sin cuentas ni servicios de pago.

No ejecuta código descargado; guarda assets, licencia y manifiesto de procedencia.
--list es offline. Las URLs pueden cambiar: un error detiene la descarga.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "hdri": {"file": "studio_small_09_1k.hdr", "license": "CC0-1.0", "author": "Poly Haven",
             "source": "https://polyhaven.com/a/studio_small_09",
             "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/studio_small_09_1k.hdr",
             "license_url": "https://polyhaven.com/license"},
    "humano": {"file": "makehuman_base.obj", "license": "CC0-1.0", "author": "MakeHuman Community",
               "source": "https://github.com/makehumancommunity/makehuman/blob/master/makehuman/data/3dobjs/base.obj",
               "url": "https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/3dobjs/base.obj",
               "license_url": "https://www.makehumancommunity.org/about/license.html"},
    "tierra": {"file": "tierra_nasa.jpg", "license": "Dominio público (NASA); consulta las condiciones de uso",
               "author": "NASA Earth Observatory / Reto Stöckli (Blue Marble Next Generation, enero 2004)",
               "source": "https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/",
               "url": "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-base/january/world.200401.3x5400x2700.jpg",
               "license_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/"},
}


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def validate(path, kind):
    with Path(path).open("rb") as stream:
        head = stream.read(4096)
    if kind == "hdri" and not head.startswith((b"#?RADIANCE", b"#?RGBE")):
        raise ValueError("La descarga no es un HDR Radiance")
    if kind == "tierra" and not head.startswith(b"\xff\xd8\xff"):
        raise ValueError("La descarga no es un JPEG")
    if kind == "humano" and (b"CC0" not in head or b"\nv " not in head):
        raise ValueError("La descarga no es la base OBJ CC0 esperada")


def download(kind, dest):
    spec = ASSETS[kind]
    target = dest / spec["file"]
    if not target.exists():
        # Temporal en destino; nunca reemplaza un asset del alumno.
        with tempfile.NamedTemporaryFile(dir=dest, suffix=".part", delete=False) as tmp:
            temporary = Path(tmp.name)
        try:
            request = urllib.request.Request(spec["url"], headers={"User-Agent": "LaFabrica-3D/1.0 (public asset downloader)"})
            with urllib.request.urlopen(request, timeout=60, context=_tls()) as response, temporary.open("wb") as output:
                shutil.copyfileobj(response, output)
            validate(temporary, kind)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    validate(target, kind)
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {**spec, "sha256": digest.hexdigest(), "bytes": target.stat().st_size}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--asset", choices=["all", *ASSETS], default="all")
    ap.add_argument("--dest", type=Path, default=ROOT / "recursos/assets-3d/3d-animado")
    ap.add_argument("--list", action="store_true", help="muestra fuentes y licencias sin red")
    args = ap.parse_args()
    kinds = list(ASSETS) if args.asset == "all" else [args.asset]
    if args.list:
        print(json.dumps({k: ASSETS[k] for k in kinds}, ensure_ascii=False, indent=2))
        return 0
    args.dest.mkdir(parents=True, exist_ok=True)
    path = args.dest / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    try:
        for kind in kinds:
            manifest[kind] = download(kind, args.dest)
            path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"OK {kind}: {manifest[kind]['file']} ({manifest[kind]['license']})")
    except (OSError, ValueError) as exc:
        print(f"FALLA: {type(exc).__name__}; no se completó la descarga. Consulta recursos/LICENCIAS.md.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
