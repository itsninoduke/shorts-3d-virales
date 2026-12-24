#!/usr/bin/env python3
"""Buscador de modelos reales para low-poly premium: primero Poly Haven (CC0), después Objaverse (espejo sin
cuenta de modelos de Sketchfab; aquí solo se aceptan CC0 y CC BY, que permiten vídeo).

  python3 setup/buscar_modelo.py buscar pig                      # lista numerada (fuente, licencia, autor)
  python3 setup/buscar_modelo.py bajar pig <uid|id> --medida 1.2 --eje largo --nombre cerdo
  python3 setup/buscar_modelo.py creditos <carpeta_short>        # líneas de atribución CC BY para la descripción

Los modelos quedan en $MODELOS_CACHE (por defecto ~/.cache/canal-faceless/modelos/<nombre>/) con licencia.json.
Antes de usar uno en un plano mira su hoja frontal y lateral (blender/hoja_modelo.py): junto a una persona de
1,75 m, apoyado en el suelo y mirando a cámara.
"""
import argparse
import gzip
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HF = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/"
PH_API = "https://api.polyhaven.com"
LICENCIAS_OK = {"cc0": "CC0-1.0", "by": "CC-BY-4.0"}   # nada de NC, ND ni SA
BASURA = re.compile(r"toy|cartoon|chibi|pack|kit|logo|balloon|bank|plush|pillow|skull|skeleton|pokemon|mario|sonic|disney|minecraft|fnaf", re.I)


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def cache():
    return Path(os.environ.get("MODELOS_CACHE") or Path.home() / ".cache/canal-faceless/modelos")


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "canal-faceless-setup/1.0"})
    with urllib.request.urlopen(req, timeout=300, context=_tls()) as r:
        return r.read()


def _json_cache(nombre, url):
    f = cache() / "_indice" / nombre
    if not f.is_file():
        f.parent.mkdir(parents=True, exist_ok=True)
        data = _get(url)
        f.write_bytes(data)
    data = f.read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return json.loads(data)


def licencia_ok(licencia):
    return str(licencia or "").lower() in LICENCIAS_OK


def buscar_polyhaven(termino):
    activos = _json_cache("polyhaven_models.json", f"{PH_API}/assets?type=models")
    palabras = termino.lower().split()
    out = []
    for i, a in activos.items():
        texto = " ".join([i, a.get("name", ""), *a.get("tags", []), *a.get("categories", [])]).lower()
        if all(p in texto for p in palabras):
            out.append({"fuente": "polyhaven", "uid": i, "nombre": a.get("name", i), "licencia": "cc0",
                        "autor": ", ".join(a.get("authors", {})) or "Poly Haven",
                        "url": f"https://polyhaven.com/a/{i}"})
    return out


def _metadatos(uids):
    """{uid: metadatos} leyendo solo los trozos del índice de Objaverse que hagan falta."""
    rutas = _json_cache("object-paths.json.gz", HF + "object-paths.json.gz")
    por_trozo = {}
    for u in uids:
        if u in rutas:
            por_trozo.setdefault(rutas[u].split("/")[1], []).append(u)
    out = {}
    for trozo, ids in por_trozo.items():
        datos = _json_cache(f"meta_{trozo}.json.gz", f"{HF}metadata/{trozo}.json.gz")
        for u in ids:
            if u in datos:
                out[u] = {**datos[u], "_ruta": rutas[u]}
    return out


def buscar_objaverse(termino, max_trozos=8, maximo=12):
    """Categorías LVIS de Objaverse que casan con el término (en inglés) y licencia que permite vídeo."""
    lvis = _json_cache("lvis.json.gz", HF + "lvis-annotations.json.gz")
    t = termino.lower().replace(" ", "_")
    cats = [c for c in lvis if c.split("_(")[0] == t] or [c for c in lvis if t in re.split(r"[_()]+", c)]
    uids = [u for c in cats for u in lvis[c]]
    if not uids:
        return []
    rutas = _json_cache("object-paths.json.gz", HF + "object-paths.json.gz")
    trozos = {}
    for u in uids:
        if u in rutas:
            trozos.setdefault(rutas[u].split("/")[1], []).append(u)
    elegidos = [u for _, ids in sorted(trozos.items(), key=lambda x: -len(x[1]))[:max_trozos] for u in ids]
    out = []
    for u, m in _metadatos(elegidos).items():
        lic = str(m.get("license", "")).lower()
        if not licencia_ok(lic) or BASURA.search(m.get("name", "")):
            continue
        out.append({"fuente": "objaverse", "uid": u, "nombre": m.get("name", u), "licencia": lic,
                    "autor": (m.get("user") or {}).get("displayName") or (m.get("user") or {}).get("username", "?"),
                    "url": m.get("viewerUrl") or f"https://sketchfab.com/3d-models/{u}",
                    "caras": m.get("faceCount", 0), "animado": bool(m.get("animationCount")),
                    "likes": m.get("likeCount", 0)})
    return sorted(out, key=lambda x: -x["likes"])[:maximo]


def bajar(item, nombre, medida, eje, giro=0.0):
    """Descarga el modelo, escribe licencia.json (con la medida real y el eje) y devuelve la carpeta."""
    if not licencia_ok(item["licencia"]):
        raise ValueError(f"Licencia {item['licencia']} no permite usarlo en el vídeo (solo CC0 o CC BY)")
    if not re.fullmatch(r"[a-z0-9_-]+", nombre):
        raise ValueError("Nombre: solo minúsculas, números, guion y guion bajo")
    d = cache() / nombre
    if d.exists():
        raise ValueError(f"Ya existe {d}: reutilízalo (un nombre no se baja dos veces)")
    if item["fuente"] == "polyhaven":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import polyhaven_props
        polyhaven_props.bajar(item["uid"], d)
    else:
        ruta = _metadatos([item["uid"]])[item["uid"]]["_ruta"]
        d.mkdir(parents=True)
        (d / f"{nombre}.glb").write_bytes(_get(HF + ruta))
    ficha = {**item, "licencia": LICENCIAS_OK[item["licencia"]], "medida_m": float(medida), "eje": eje, "giro": giro}
    (d / "licencia.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def creditos(carpeta):
    """Atribuciones CC BY de los modelos que el short copió en <short>/assets/modelos/."""
    lineas = []
    for f in sorted(Path(carpeta).glob("assets/modelos/*/licencia.json")):
        x = json.loads(f.read_text(encoding="utf-8"))
        if x.get("licencia") == "CC-BY-4.0":
            lineas.append(f"«{x['nombre']}» de {x['autor']} ({x['url']}), licencia CC BY 4.0")
    return lineas


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("buscar")
    s.add_argument("termino")
    b = sub.add_parser("bajar")
    b.add_argument("termino")
    b.add_argument("uid")
    b.add_argument("--nombre", required=True)
    b.add_argument("--medida", type=float, required=True, help="tamaño real en metros")
    b.add_argument("--eje", choices=["largo", "ancho", "alto"], default="alto")
    b.add_argument("--giro", type=float, default=0.0, help="grados para que mire a cámara")
    c = sub.add_parser("creditos")
    c.add_argument("short")
    a = ap.parse_args()
    if a.cmd == "creditos":
        print("\n".join(creditos(a.short)) or "Sin modelos CC BY en este short.")
        return
    res = buscar_polyhaven(a.termino) + buscar_objaverse(a.termino, int(os.environ.get("MODELOS_TROZOS", 8)), 30)
    if a.cmd == "buscar":
        if not res:
            sys.exit("Sin resultados: prueba otra palabra en inglés (nombre común, especie, «scan»).")
        for i, x in enumerate(res, 1):
            extra = f" · {x.get('caras', 0)} caras{' · con animación' if x.get('animado') else ''}" if x["fuente"] == "objaverse" else ""
            print(f"{i:2d}. [{x['fuente']}] {x['nombre']} · {LICENCIAS_OK[x['licencia']]} · {x['autor']} · {x['uid']}{extra}")
        return
    item = next((x for x in res if x["uid"] == a.uid), None)
    if item is None:
        sys.exit(f"{a.uid} no está entre los resultados de «{a.termino}»")
    try:
        print(bajar(item, a.nombre, a.medida, a.eje, a.giro))
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")


if __name__ == "__main__":
    main()
