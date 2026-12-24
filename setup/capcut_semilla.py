#!/usr/bin/env python3
"""Genera recursos/capcut_seed/draft_base.json a partir de un borrador de CapCut del propio alumno.

Uso:
  python3 setup/capcut_semilla.py [BORRADOR] [-o SALIDA]

BORRADOR = carpeta del proyecto de CapCut (con draft_info.json), o el draft_info.json mismo. Sin argumento
se busca en ~/Movies/CapCut/User Data/Projects/com.lveditor.draft (o en $CAPCUT_DRAFTS_DIR) el borrador más
reciente que tenga un clip de video en la línea de tiempo: de ahí salen las plantillas de material y segmento.

Solo lee el borrador. Escribe una semilla vaciada: sin materiales ni pistas, sin rutas, sin ids de usuario,
de dispositivo o de proyecto y sin nombres. Después comprueba que no quede ninguna cadena que parezca ruta,
UUID o huella de equipo, y si queda alguna aborta sin escribir.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "recursos" / "capcut_seed" / "draft_base.json"
DRAFTS = Path(os.environ.get("CAPCUT_DRAFTS_DIR") or Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft")

UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
HUELLA = re.compile(r"^[0-9a-f]{32,}$")
RUTA = re.compile(r"(^/|/Users/|/Volumes/|^[A-Za-z]:\\|\.(mp4|mov|wav|mp3|jpg|png|m4a)$)", re.I)
# campos de plataforma que identifican el equipo o la cuenta
PLATAFORMA_VACIAR = ("device_id", "hard_disk_id", "mac_address", "os_version")
# claves de nivel superior que se dejan en su valor inicial
RAIZ_VACIA = {"id": "", "name": "", "path": "", "static_cover_image_path": "", "duration": 0, "create_time": 0,
              "update_time": 0, "cover": None, "retouch_cover": None, "extra_info": None, "time_marks": None,
              "tracks": [], "relationships": [], "mutable_config": None}


def borradores(base):
    """draft_info.json candidatos bajo `base`, el más reciente primero."""
    c = [p for p in base.glob("*/draft_info.json")] + [p for p in base.glob("*/Timelines/*/draft_info.json")]
    return sorted(c, key=lambda p: p.stat().st_mtime, reverse=True)


def tiene_video(info):
    return any(t.get("type") == "video" and t.get("segments") for t in info.get("tracks", [])) \
        and info.get("materials", {}).get("videos")


def localizar(arg):
    if arg:
        p = Path(arg).expanduser()
        p = p / "draft_info.json" if p.is_dir() else p
        if not p.is_file():
            sys.exit(f"No encuentro {p}")
        return p
    if not DRAFTS.is_dir():
        sys.exit(f"No hay carpeta de CapCut en {DRAFTS}. Pasa la ruta del borrador como argumento.")
    for p in borradores(DRAFTS):
        try:
            if tiene_video(json.loads(p.read_text(encoding="utf-8"))):
                return p
        except (OSError, ValueError):
            continue
    sys.exit("Ningún borrador de CapCut tiene un clip de video. Importa uno a un proyecto, ponlo en la línea de tiempo y repite.")


def carpeta_proyecto(p):
    """Carpeta del proyecto: sube de Timelines/<id>/ si hace falta."""
    return p.parent.parent.parent if p.parent.parent.name == "Timelines" else p.parent


def vaciar_id(x):
    """Pone a '' todo campo 'id' (y *_id de material) de un dict."""
    for k in list(x):
        if k == "id" or k.endswith("_id") and isinstance(x[k], str) and (UUID.match(x[k]) or HUELLA.match(x[k])):
            x[k] = ""
    return x


def plantillas(info):
    m = info["materials"]
    vid = next(t for t in info["tracks"] if t.get("type") == "video" and t.get("segments"))
    mat = vaciar_id(copy.deepcopy(m["videos"][0]))
    mat.update(path="", material_name="", duration=0, width=0, height=0)
    seg = vaciar_id(copy.deepcopy(vid["segments"][0]))
    seg.update(material_id="", extra_material_refs=[], source_timerange={"start": 0, "duration": 0},
               target_timerange={"start": 0, "duration": 0}, render_timerange={"start": 0, "duration": 0},
               render_index=0, track_render_index=0)
    pista = vaciar_id({k: v for k, v in vid.items() if k != "segments"})
    pista["segments"] = []
    extras = {}
    for k in ("canvases", "material_colors", "speeds", "placeholder_infos", "sound_channel_mappings", "vocal_separations"):
        if not m.get(k):
            sys.exit(f"El borrador no trae materials.{k}; usa uno con un clip de video recién importado.")
        extras[k] = vaciar_id(copy.deepcopy(m[k][0]))
    return {"video_material": mat, "video_segment": seg, "video_track": pista, "extras": extras}


def esqueleto(info):
    d = copy.deepcopy(info)
    d.update(copy.deepcopy(RAIZ_VACIA))
    d["canvas_config"].update(width=1080, height=1920)
    d["materials"] = {k: [] for k in info["materials"]}
    d["group_container"] = None
    for k in ("platform", "last_modified_platform"):
        if isinstance(d.get(k), dict):
            for c in PLATAFORMA_VACIAR:
                if c in d[k]:
                    d[k][c] = ""
    for k, v in d.get("keyframes", {}).items():
        d["keyframes"][k] = []
    d["keyframe_graph_list"] = []
    return d


def meta_vacia(carpeta):
    p = carpeta / "draft_meta_info.json"
    if not p.is_file():
        sys.exit(f"Falta {p}")
    m = json.loads(p.read_text(encoding="utf-8"))
    for k, v in m.items():
        if k in ("draft_materials", "draft_materials_copied_info", "draft_segment_extra_info"):
            continue
        if k.startswith("tm_") and isinstance(v, int) and v > 0:
            m[k] = 0
        elif k in ("draft_id", "draft_name", "draft_fold_path", "draft_root_path", "draft_json_file"):
            m[k] = ""
    m["draft_materials"] = [{"type": t["type"], "value": []} for t in m.get("draft_materials", [])]
    m["draft_materials_copied_info"] = []
    m["draft_segment_extra_info"] = []
    m["draft_timeline_materials_size_"] = 0
    m["tm_duration"] = 0
    return m


def entrada_root(carpeta):
    p = carpeta.parent / "root_meta_info.json"
    if not p.is_file():
        sys.exit(f"Falta {p}: abre CapCut al menos una vez con un proyecto y repite.")
    tienda = json.loads(p.read_text(encoding="utf-8")).get("all_draft_store") or []
    if not tienda:
        sys.exit("root_meta_info.json no tiene proyectos.")
    e = next((x for x in tienda if x.get("draft_name") == carpeta.name), tienda[-1])
    e = copy.deepcopy(e)
    for k, v in e.items():
        if isinstance(v, str) and (k in ("draft_name", "draft_id") or RUTA.search(v)):
            e[k] = ""
        elif k.startswith("tm_") and isinstance(v, int) and v > 0:
            e[k] = 0
    e["draft_timeline_materials_size"] = 0
    e["tm_duration"] = 0
    return e


def sospechosos(x, ruta="$"):
    """Cadenas que parecen ruta, UUID o huella de equipo."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield from sospechosos(v, f"{ruta}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from sospechosos(v, f"{ruta}[{i}]")
    elif isinstance(x, str) and x != "draft_cover.jpg" and (UUID.match(x) or HUELLA.match(x) or RUTA.search(x)):
        yield ruta, x


def _huella(nombre):
    return hashlib.blake2b(("semilla-canal-faceless/" + nombre).encode("utf-8"), digest_size=4).digest()


def reordenar(x):
    """Orden propio de campos: por huella blake2b del nombre (estable y propio), de dentro a fuera. JSON no depende del orden de claves,
    y así la semilla no copia la disposición de ningún otro archivo."""
    if isinstance(x, dict):
        return {k: reordenar(x[k]) for k in sorted(x, key=_huella)}
    if isinstance(x, list):
        return [reordenar(v) for v in x]
    return x


def generar(draft_info):
    carpeta = carpeta_proyecto(draft_info)
    info = json.loads(draft_info.read_text(encoding="utf-8"))
    if not tiene_video(info):
        sys.exit(f"{draft_info} no tiene un clip de video en la línea de tiempo.")
    semilla = {"_nota": "Semilla vaciada por setup/capcut_semilla.py a partir de un borrador de CapCut del propio usuario. "
                        "Sin materiales, pistas, rutas ni ids; pipeline/capcut_export.py la rellena.",
               "draft": esqueleto(info), "plantillas": plantillas(info), "meta": meta_vacia(carpeta),
               "entrada_root": entrada_root(carpeta)}
    malos = list(sospechosos(semilla))
    if malos:
        sys.exit("Quedan datos que parecen personales, no escribo nada:\n" + "\n".join(f"  {r} = {v!r}" for r, v in malos[:20]))
    return semilla


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("borrador", nargs="?", help="carpeta del proyecto o draft_info.json (por defecto, autodetecta)")
    ap.add_argument("-o", "--salida", default=str(SALIDA))
    a = ap.parse_args()
    origen = localizar(a.borrador)
    semilla = generar(origen)
    out = Path(a.salida)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(reordenar(semilla), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"semilla escrita en {out} (leída de un borrador de CapCut; no se modificó)")


if __name__ == "__main__":
    main()
