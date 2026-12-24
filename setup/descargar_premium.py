#!/usr/bin/env python3
"""Baja lo que necesita un short low-poly premium (todo abierto y gratis).

  python3 setup/descargar_premium.py --polyhaven Sofa_01 potted_plant_01     # modelos CC0 de Poly Haven
  python3 setup/descargar_premium.py --organos shorts/<slug> [--solo diafragma estomago]
      # órganos reales de BodyParts3D (© The Database Center for Life Science, CC BY 4.0)

Los órganos quedan en <short>/assets/organos/<nombre>.obj, en sus coordenadas originales (milímetros), y
viajan a la GPU con el short. La atribución CC BY va en CREDITOS.txt junto a ellos: cópiala en la descripción.
Para animales, comida u otros objetos: setup/buscar_modelo.py.
"""
import os
import argparse
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import polyhaven_props  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/"
ARCHIVOS = ("partof_BP3D_4.0_obj_99.zip", "partof_element_parts.txt")
ORGANOS = {"costillas": "FMA7480", "diafragma": "FMA13295", "pulmon_der": "FMA7309", "pulmon_izq": "FMA7310",
           "estomago": "FMA7148", "traquea": "FMA7394", "corazon": "FMA7088", "esofago": "FMA7131",
           "cerebro": "FMA50801"}
CREDITO = ("Órganos 3D: BodyParts3D, © The Database Center for Life Science, licencia CC BY 4.0 "
           "(https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html)\n")


def cache():
    return Path.home() / ".cache/canal-faceless/bodyparts3d"


def _contexto():
    ruta = str(Path(__file__).resolve().parent)
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def asegurar_bp3d():
    d = cache()
    d.mkdir(parents=True, exist_ok=True)
    for n in ARCHIVOS:
        f = d / n
        if f.is_file():
            continue
        print(f"Bajando {n} …")
        parcial = f.with_suffix(f.suffix + ".part")
        with urllib.request.urlopen(BASE + n, context=_contexto(), timeout=600) as r, open(parcial, "wb") as out:
            shutil.copyfileobj(r, out)
        os.replace(parcial, f)
    return d


def piezas(tabla, concepto):
    """Archivos OBJ que forman un concepto FMA según partof_element_parts.txt."""
    out = []
    for linea in Path(tabla).read_text(encoding="utf-8").splitlines():
        partes = linea.split("\t")
        if len(partes) >= 3 and partes[0] == concepto:
            out.append(partes[2].strip())
    return out


def unir_obj(textos):
    """Une varios OBJ en uno (mismas coordenadas), renumerando los índices de las caras."""
    salida, nv, nn = [], 0, 0
    for texto in textos:
        v = n = 0
        for linea in texto.splitlines():
            if linea.startswith("v "):
                salida.append(linea)
                v += 1
            elif linea.startswith("vn "):
                salida.append(linea)
                n += 1
            elif linea.startswith("f "):
                caras = []
                for c in linea.split()[1:]:
                    trozos = c.split("/")
                    a = str(int(trozos[0]) + nv)
                    caras.append(f"{a}//{int(trozos[2]) + nn}" if len(trozos) > 2 and trozos[2] else a)
                salida.append("f " + " ".join(caras))
        nv, nn = nv + v, nn + n
    return "\n".join(salida) + "\n"


def extraer_organos(short, nombres):
    d = asegurar_bp3d()
    destino = Path(short) / "assets/organos"
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(d / ARCHIVOS[0]) as z:
        miembros = {Path(n).stem: n for n in z.namelist() if n.endswith(".obj")}
        for nombre in nombres:
            ids = [i for i in piezas(d / ARCHIVOS[1], ORGANOS[nombre]) if i in miembros]
            if not ids:
                raise ValueError(f"BodyParts3D no trae piezas para {nombre}: no se inventa")
            (destino / f"{nombre}.obj").write_text(
                unir_obj(z.read(miembros[i]).decode("utf-8", "replace") for i in ids), encoding="utf-8")
            print(f"{nombre}: {len(ids)} pieza(s)")
    (destino / "CREDITOS.txt").write_text(CREDITO, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--polyhaven", nargs="+", default=[])
    ap.add_argument("--organos", metavar="SHORT")
    ap.add_argument("--solo", nargs="+", choices=sorted(ORGANOS), default=None)
    a = ap.parse_args()
    if not a.polyhaven and not a.organos:
        ap.error("Di qué bajar: --polyhaven <ids> u --organos <carpeta del short>")
    if a.polyhaven and polyhaven_props.asegurar(a.polyhaven, polyhaven_props.cache_dir()):
        sys.exit(1)
    if a.organos:
        if not (Path(a.organos) / "meta.json").is_file():
            sys.exit(f"{a.organos} no es la carpeta de un short")
        extraer_organos(a.organos, a.solo or sorted(ORGANOS))


if __name__ == "__main__":
    main()
