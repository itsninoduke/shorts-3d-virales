#!/usr/bin/env python3
"""Baja los props CC0 de Poly Haven que usa el low-poly largo (recursos/props_largo.json). W20 v1.

Reproducible y cacheado: cada modelo va a <cache>/<id>/ (gltf 1k + bin + texturas). Si ya está, no baja nada.
No se sube al pack (la caché queda fuera de git). Licencia: CC0-1.0, https://polyhaven.com/license ;
la lista con id, url y licencia queda en <cache>/LICENCIAS.json.

  python3 setup/polyhaven_props.py                 # todos los del catálogo
  python3 setup/polyhaven_props.py --solo sofa silla
  python3 setup/polyhaven_props.py --cache DIR     # por defecto $POLYHAVEN_CACHE o ~/.cache/canal-faceless/polyhaven
"""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
CATALOGO = ROOT / "recursos" / "props_largo.json"
HOSTS = ("api.polyhaven.com", "dl.polyhaven.org")


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def cache_dir(arg=None):
    return Path(arg or os.environ.get("POLYHAVEN_CACHE") or Path.home() / ".cache/canal-faceless/polyhaven")


def _get(url):
    if urllib.request.urlparse(url).hostname not in HOSTS:
        raise ValueError(f"Host no permitido: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "canal-faceless-setup/1.0"})
    with urllib.request.urlopen(req, timeout=60, context=_tls()) as r:
        return r.read()


def bajar(id_, destino):
    """Descarga el gltf 1k y todo lo que incluye. Devuelve la ficha de licencia."""
    data = json.loads(_get(f"https://api.polyhaven.com/files/{id_}"))
    g = (data.get("gltf") or {}).get("1k", {}).get("gltf")
    if not g:
        raise ValueError(f"{id_}: sin gltf 1k")
    destino.mkdir(parents=True, exist_ok=True)
    (destino / Path(g["url"]).name).write_bytes(_get(g["url"]))
    for rel, inc in (g.get("include") or {}).items():
        t = destino / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(_get(inc["url"]))
    return {"id": id_, "url": g["url"], "licencia": "CC0-1.0", "fuente": f"https://polyhaven.com/a/{id_}"}


def asegurar(ids, cache):
    fichas, fallos = {}, []
    lic = cache / "LICENCIAS.json"
    if lic.is_file():
        fichas = json.loads(lic.read_text(encoding="utf-8"))
    for i in ids:
        d = cache / i
        if d.is_dir() and any(d.rglob("*.gltf")):
            continue
        try:
            fichas[i] = bajar(i, d)
            print(f"bajado {i}")
        except Exception as e:  # noqa: BLE001
            fallos.append((i, str(e)[:80]))
            print(f"FALLO {i}: {e}", file=sys.stderr)
    cache.mkdir(parents=True, exist_ok=True)
    lic.write_text(json.dumps(fichas, indent=1, ensure_ascii=False), encoding="utf-8")
    return fallos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", nargs="*")
    ap.add_argument("--cache")
    a = ap.parse_args()
    props = json.loads(CATALOGO.read_text(encoding="utf-8"))["props"]
    ids = sorted({v["id"] for k, v in props.items() if not a.solo or k in a.solo})
    fallos = asegurar(ids, cache_dir(a.cache))
    print(f"{len(ids) - len(fallos)}/{len(ids)} listos en {cache_dir(a.cache)}")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
