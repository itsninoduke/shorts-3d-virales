#!/usr/bin/env python3
"""Assets CC0 reales para el formato cartoon: árboles, pasto, asfalto, cielos HDRI y vehículos.

Reproducible para el alumno. Descarga a recursos/cartoon-cc0/ (ignorado por git: no se redistribuye en el zip)
y anota procedencia y licencia en recursos/cartoon-cc0/manifest.json y recursos/LICENCIAS.md.
Fuentes: Poly Haven (API pública https://api.polyhaven.com, CC0) y Kenney Car Kit (CC0).
Uso: python3 setup/descargar_escena_cartoon.py [--res 1k|2k] [--solo modelos|texturas|hdri|autos]
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"setup"))
import descargar_cartoon as dc  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

MODELOS = ["tree_small_02", "jacaranda_tree", "island_tree_01", "island_tree_02", "island_tree_03", "grass_medium_02",
           "tree_stump_01"]
OPCIONALES = ["pine_tree_01", "grass_medium_01", "grass_bermuda_01", "shrub_01", "shrub_02"]  # pesados; --todo
TEXTURAS = ["asphalt_02", "leafy_grass", "grass_ground", "grass_path_2", "gravel_road", "dry_mud_field_001"]
HDRIS = {"dia": "kloofendal_38d_partly_cloudy_puresky", "atardecer": "qwantani_dusk_2_puresky",
         "noche": "qwantani_night_puresky"}
MAPAS = {"Diffuse": "diff", "nor_gl": "nor", "Rough": "rough"}


def textura(asset, out, res):
    files = dc.json_url("https://api.polyhaven.com/files/"+asset)
    for clave, corto in MAPAS.items():
        e = files[clave][res]
        fmt = "jpg" if "jpg" in e else sorted(e)[0]
        d = e[fmt]
        dc.download(d["url"], out/"texturas"/asset/f"{asset}_{corto}.{urlparse(d['url']).path.rsplit('.',1)[-1]}", d.get("size"))
    return {"id": asset, "provider": "Poly Haven", "source": "https://polyhaven.com/a/"+asset, "license": "CC0-1.0",
            "path": f"texturas/{asset}"}


def hdri(asset, out, res):
    files = dc.json_url("https://api.polyhaven.com/files/"+asset)
    d = files["hdri"][res]["hdr"]
    dest = out/"hdri"/f"{asset}_{res}.hdr"
    dc.download(d["url"], dest, d.get("size"))
    return {"id": asset, "provider": "Poly Haven", "source": "https://polyhaven.com/a/"+asset, "license": "CC0-1.0",
            "path": f"hdri/{dest.name}"}


def autos(out):
    cache = out/"cache"
    subprocess.run([sys.executable, str(ROOT/"setup/descargar_assets.py"), "--id", "kenney-car-kit",
                    "--cache", str(cache)], check=True, stdout=subprocess.DEVNULL)
    src = cache/"kenney-car-kit"
    if not src.exists():
        raise ValueError("Kenney Car Kit no quedó en la caché")
    dest = out/"kenney-car-kit"
    if not dest.exists():
        shutil.copytree(src, dest)
    return {"id": "kenney-car-kit", "provider": "Kenney", "source": "https://kenney.nl/assets/car-kit",
            "license": "CC0-1.0", "path": "kenney-car-kit/Models/GLB format"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT/"recursos/cartoon-cc0")
    p.add_argument("--res", choices=["1k", "2k"], default="1k")
    p.add_argument("--todo", action="store_true", help="incluye los modelos opcionales (pine_tree_01 pesa ~600 MB)")
    p.add_argument("--solo", choices=["modelos", "texturas", "hdri", "autos"])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    mf = a.out/"manifest.json"
    prev = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else []
    trabajos = []
    if a.solo in (None, "modelos"): trabajos += [("Poly Haven", n, lambda n=n: dc.polyhaven(n, a.out, a.res)) for n in MODELOS + (OPCIONALES if a.todo else [])]
    if a.solo in (None, "texturas"): trabajos += [("Poly Haven", n, lambda n=n: textura(n, a.out, a.res)) for n in TEXTURAS]
    if a.solo in (None, "hdri"): trabajos += [("Poly Haven", n, lambda n=n: hdri(n, a.out, "2k" if a.res == "2k" else "1k")) for n in HDRIS.values()]
    if a.solo in (None, "autos"): trabajos += [("Kenney", "kenney-car-kit", lambda: autos(a.out))]
    fallos = 0
    for prov, name, fn in trabajos:
        try:
            r = fn()
            prev = [x for x in prev if (x["provider"], x["id"]) != (prov, name)] + [r]
            mf.write_text(json.dumps(prev, ensure_ascii=False, indent=2), encoding="utf-8")
            print("PASA —", prov, name)
        except Exception as e:  # noqa: BLE001 - se informa y se sigue
            fallos += 1
            print(f"FALLA — {prov} {name}: {e}")
    (a.out/"hdri.json").write_text(json.dumps(HDRIS, indent=1), encoding="utf-8")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
