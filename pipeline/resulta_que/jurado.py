"""Jurado ciego de las tarjetas: hoja, notas, duelo y comparación de renders."""
import random
import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw

from .caza import candidatos
from .comun import escribir, leer
from .elegir import cuadro_de, hoja, leer_elecciones, recorte_foco

ENCARGO = """Eres juez de un short vertical de datos. No lo hiciste. Abre {hoja} con la herramienta Read.
Cada celda es la tarjeta que se ve mientras se dice la frase de debajo (número. frase). La marca roja = es un clip.
Puntúa del 1 al 10 cuánto ayuda la imagen a ENTENDER esa frase en un segundo en el teléfono.
Si una imagen muestra un logo, una marca gráfica o un personaje de terceros, ponle 1 y escribe MARCA en el motivo.
Responde una línea por tarjeta: «<número> <nota> <motivo corto>». Nada más.
"""


def _celda(base, ref, ss=0.0, foco=None):
    f = candidatos(base)[ref]
    im = recorte_foco(cuadro_de(base / "medios" / ref, ss), foco).copy()
    if f["tipo"] == "video":
        ImageDraw.Draw(im).rectangle((0, 0, im.width // 8, im.height // 10), fill=(230, 0, 0))
    return im


def hoja_tarjetas(base):
    base = Path(base)
    elec = leer_elecciones(base)
    celdas = [(_celda(base, elec[t["n"]]["ref"], elec[t["n"]]["ss"], elec[t["n"]]["foco"]),
               "\n".join(textwrap.wrap(f"{t['n']}. {t['texto']}", 36))) for t in leer(base / "tarjetas.json")]
    out = hoja(celdas, base / "jurado" / "hoja.jpg", cols=4, lado=400)
    (base / "jurado" / "encargo.txt").write_text(ENCARGO.format(hoja=out.resolve()), encoding="utf-8")
    return out


def marcas_sin_cambiar(base):
    """Tarjetas con MARCA en el jurado que siguen igual en elecciones.txt."""
    marca = leer(Path(base) / "jurado" / "debiles.json", {}).get("marca") or {}
    elec = leer_elecciones(base) if marca else {}
    return sorted(int(n) for n, antes in marca.items() if antes and elec.get(int(n)) == antes)


NEGADA = re.compile(r"\b(?i:sin|no hay|no se ve|no veo|nada de|tampoco|ni|ninguna?)\s+(?:(?i:una?|la|ninguna)\s+)?MARCA\b")


def es_marca(nota, motivo):
    """El encargo pide «ponle 1 y escribe MARCA»: cuenta si el motivo empieza por MARCA o la nota es 1."""
    if re.match(r"[^\w]*MARCA\b", motivo):
        return True
    return nota <= 1 and bool(re.search(r"\bMARCA\b", NEGADA.sub("", motivo)))


def notas(base, archivos):
    """debiles.json: re-cazar (la nota más alta < 6,5; máx. 5), mirar (media < 7,5) y marca (MARCA de cualquier juez)."""
    base = Path(base)
    por = {}
    for a in archivos:
        for m in re.finditer(r"^\s*(\d+)\s+(\d+(?:[.,]\d+)?)\s*(.*)$", Path(a).read_text(encoding="utf-8"), re.M):
            por.setdefault(int(m[1]), []).append((float(m[2].replace(",", ".")), m[3]))
    res = {n: {"media": sum(x for x, _ in v) / len(v), "max": max(x for x, _ in v), "motivos": [m for _, m in v]}
           for n, v in por.items()}
    con_marca = sorted(n for n, v in por.items() if any(es_marca(x, m) for x, m in v))
    elec = leer_elecciones(base) if con_marca else {}
    bajas = sorted((n for n in res if res[n]["max"] < 6.5 and n not in con_marca), key=lambda n: res[n]["media"])
    recazar = con_marca + bajas[:5]
    out = {"media": round(sum(r["media"] for r in res.values()) / max(1, len(res)), 2), "recazar": recazar,
           "mirar": sorted(n for n in res if n not in recazar and res[n]["media"] < 7.5),
           # lo que se veía cuando el juez vio la marca: qa exige que cambie (otra imagen, segundo o recorte)
           "marca": {str(n): elec.get(n) for n in con_marca}, "tarjetas": res}
    escribir(base / "jurado" / "debiles.json", out)
    return out


def duelo(base, tarjeta, refs):
    """Una fila: anterior, actual y nuevas mezcladas (A, B…), siguiente."""
    base = Path(base)
    elec = leer_elecciones(base)
    opciones = [elec[tarjeta]["ref"], *refs]
    random.shuffle(opciones)
    celdas = []
    if tarjeta - 1 in elec:
        celdas.append((_celda(base, elec[tarjeta - 1]["ref"]), "anterior"))
    celdas += [(_celda(base, r), chr(65 + i)) for i, r in enumerate(opciones)]
    if tarjeta + 1 in elec:
        celdas.append((_celda(base, elec[tarjeta + 1]["ref"]), "siguiente"))
    escribir(base / "jurado" / f"duelo_{tarjeta}.json", {chr(65 + i): r for i, r in enumerate(opciones)})
    return hoja(celdas, base / "jurado" / f"duelo_{tarjeta}.jpg", cols=len(celdas))


def versus(base, a, b):
    """Dos hojas finales con nombres al azar; la clave queda en versus.json. Gana el 2 salvo que pierda por >= 0,1."""
    base = Path(base)
    pares = [("1", Path(a)), ("2", Path(b))]
    random.shuffle(pares)
    out = []
    for letra, (_, ruta) in zip("XY", pares):
        destino = base / "jurado" / f"version_{letra}.jpg"
        destino.parent.mkdir(exist_ok=True)
        Image.open(ruta).save(destino, quality=86)
        out.append(destino)
    escribir(base / "jurado" / "versus.json", {letra: v for letra, (v, _) in zip("XY", pares)})
    return out
