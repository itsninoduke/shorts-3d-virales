"""Texto de subida: 3 títulos, descripción con un hashtag y todos los créditos."""
from urllib.parse import unquote
from pathlib import Path

try:
    from ..audiencia import CRITERIO     # importado como pipeline.resulta_que
except ImportError:
    from audiencia import CRITERIO       # con pipeline/ en sys.path (studio.py)
from .caza import candidatos
from .comun import leer, escribir
from .elegir import leer_elecciones


def creditos(base):
    fichas, out = candidatos(base), []
    for n, e in sorted(leer_elecciones(base).items()):
        f = fichas[e["ref"]]
        if f["licencia"] == "propio":
            continue
        obra = f.get('que', f['tema'])
        if "/File:" in f['url_fuente']:                    # título real del archivo, no su descripción cortada
            obra = unquote(f['url_fuente'].split("/File:", 1)[1]).rsplit(".", 1)[0].replace("_", " ")
        linea = f"- {obra}. {f['autor'].rstrip('. ')}. {f['licencia'].upper()}. {f['url_fuente']}"
        if f["licencia"] in ("cc-by", "cc-by-sa"):
            linea += f" (licencia: {f['url_licencia']}; recortada/escalada)"
        if linea not in out:
            out.append(linea)
    return out


def titulos_validos(titulos):
    fallos = []
    if len(titulos) != 3:
        fallos.append("guion.json necesita 3 «titulos»")
    for t in titulos:
        if not 5 <= len(t.split()) <= 7 or len(t) > 40:
            fallos.append(f"título «{t}»: 5-7 palabras y máximo 40 caracteres")
    return fallos


def escribir_subida(base):
    base = Path(base)
    guion = leer(base / "guion.json")
    meta = leer(base / "meta.json")
    titulos = guion.get("titulos") or [guion.get("titulo", "")]
    elegido = guion.get("titulo") or titulos[0]
    hashtag = meta.get("hashtag") or "#shorts"
    lineas = creditos(base)
    propios = "Fondo de parkour, reacciones, música y timbre: propios. Clic: CC0."
    desc = f"{elegido}\n{hashtag}\n\nCréditos:\n" + "\n".join(lineas + [f"- {propios}"])
    texto = ("TÍTULOS (elegido marcado)\n" + "".join(f"{'*' if t == elegido else ' '} {t}\n" for t in titulos)
             + f"\nDESCRIPCIÓN\n{desc}\n\nRecordatorios: es un Short; narración con voz sintética.\n{CRITERIO}\n")
    (base / "subida.txt").write_text(texto, encoding="utf-8")
    meta.update(titulo=elegido, descripcion=desc, cta=meta.get("cta", ""))
    escribir(base / "meta.json", meta)
    return base / "subida.txt"
