#!/usr/bin/env python3
"""Biblioteca del cartoon pro: vehículos, árbol, calle, taller, utilería, cielos y ropa (≈ 140 MB).

Se baja una vez, se comprueba con su huella y queda en recursos/cartoon-pro/. Las texturas de suelo (Poly Haven, CC0)
se bajan aparte a recursos/cartoon-cc0/texturas/.

Uso: python3 setup/descargar_cartoon_pro.py [--out carpeta] [--cc0 carpeta] [--archivo lib.tar] [--comprobar]
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path, PurePosixPath

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[1]
FICHA = RAIZ / "recursos" / "cartoon-pro.json"
TEXTURAS = ("asphalt_02", "leafy_grass", "grass_ground", "grass_path_2", "gravel_road", "dry_mud_field_001")


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lista(destino, ficha):
    """True si la biblioteca instalada es la de la ficha y no le falta ningún archivo."""
    try:
        v = json.loads((Path(destino) / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return v.get("sha256") == ficha["sha256"] and all((Path(destino) / a).is_file() for a in ficha["archivos"])


def bajar(url, ruta):
    if not url.startswith("https://"):
        raise ValueError("la dirección de la biblioteca debe ser https")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "canal-faceless/1.0"}), timeout=120, context=_tls()) as r, open(ruta, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)


def abrir(tar, destino):
    """Extrae solo archivos normales con rutas relativas limpias."""
    with tarfile.open(tar) as t:
        for m in t.getmembers():
            p = PurePosixPath(m.name)
            if m.isdir():
                continue
            if not m.isfile() or p.is_absolute() or ".." in p.parts or ":" in m.name or "\\" in m.name:
                raise ValueError(f"el archivo trae una entrada que no se admite: {m.name}")
            f = Path(destino) / p
            f.parent.mkdir(parents=True, exist_ok=True)
            with t.extractfile(m) as a, open(f, "wb") as b:
                shutil.copyfileobj(a, b)


def instalar(destino, ficha, archivo=None):
    destino = Path(destino)
    if lista(destino, ficha):
        print(f"[ya está] biblioteca cartoon pro {ficha['version']} en {destino}")
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
        tar = Path(archivo) if archivo else Path(tmp) / "lib.tar"
        if not archivo:
            print(f"Bajando la biblioteca cartoon pro ({ficha['bytes'] / 1e6:.0f} MB)…", flush=True)
            bajar(ficha["url"], tar)
        if huella(tar) != ficha["sha256"]:
            raise ValueError("la biblioteca no coincide con su huella: descarga incompleta o archivo cambiado. Vuelve a intentarlo")
        nuevo = Path(tmp) / "nuevo"
        nuevo.mkdir()
        abrir(tar, nuevo)
        faltan = [a for a in ficha["archivos"] if not (nuevo / a).is_file()]
        if faltan:
            raise ValueError(f"a la biblioteca le faltan archivos: {', '.join(faltan[:5])}")
        (nuevo / "version.json").write_text(json.dumps({"version": ficha["version"], "sha256": ficha["sha256"]}, indent=1), encoding="utf-8")
        if destino.exists():
            shutil.rmtree(destino)
        shutil.move(str(nuevo), str(destino))
    print(f"[OK] biblioteca cartoon pro {ficha['version']} en {destino}")


def texturas(cc0):
    cc0 = Path(cc0)
    if all((cc0 / "texturas" / t / f"{t}_{mapa}.jpg").is_file() for t in TEXTURAS for mapa in ("diff", "nor", "rough")):
        print(f"[ya están] texturas de suelo en {cc0}")
        return
    r = subprocess.run([sys.executable, str(RAIZ / "setup" / "descargar_escena_cartoon.py"), "--solo", "texturas", "--out", str(cc0)])
    if r.returncode:
        raise ValueError("no se pudieron bajar las texturas de Poly Haven")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=RAIZ / "recursos" / "cartoon-pro")
    p.add_argument("--cc0", type=Path, default=RAIZ / "recursos" / "cartoon-cc0")
    p.add_argument("--archivo", type=Path, help="usa este .tar ya bajado")
    p.add_argument("--comprobar", action="store_true", help="solo dice si está completa")
    a = p.parse_args(argv)
    ficha = json.loads(FICHA.read_text(encoding="utf-8"))
    if a.comprobar:
        ok = lista(a.out, ficha)
        if ok:
            print("PASA biblioteca completa")
        else:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from check import orden
            print(f"FALTA la biblioteca: {orden('setup/descargar_cartoon_pro.py')}")
        return 0 if ok else 1
    try:
        instalar(a.out, ficha, a.archivo)
        texturas(a.cc0)
    except (OSError, ValueError, tarfile.TarError) as exc:
        print(f"FALLA: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
