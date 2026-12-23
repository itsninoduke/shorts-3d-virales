"""Imagen de tarjeta, hojas de candidatos, elecciones y sus chequeos."""
import io
import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

from .caza import candidatos
from .comun import CAJA_H, CAJA_W, SKILL, escribir, leer

ANTON = SKILL / "recursos" / "fonts" / "Anton-400.ttf"


def fuente(px):
    return ImageFont.truetype(str(ANTON), px)


def tarjeta_tiempo(texto):
    """«23 años después» con nuestra tipografía."""
    im = Image.new("RGB", (1200, 850), (255, 204, 51))
    d = ImageDraw.Draw(im)
    partes = texto.upper().split()
    lineas = [" ".join(partes[:len(partes) // 2 or 1]), " ".join(partes[len(partes) // 2 or 1:])]
    lineas = [x for x in lineas if x]
    for i, linea in enumerate(lineas):
        px = 330
        while fuente(px).getlength(linea) > 1080:
            px -= 10
        d.text((600, 425 + (i - (len(lineas) - 1) / 2) * 330), linea, font=fuente(px), fill=(20, 24, 40), anchor="mm")
    return im


def cuadro_de(path, ss=0.0):
    """Primera imagen de un candidato (imagen o clip)."""
    path = Path(path)
    if path.suffix.lower() in (".jpg", ".png", ".webp"):
        return ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(ss), "-i", str(path), "-frames:v", "1", "-f", "image2pipe",
                        "-vcodec", "png", "-"], capture_output=True)
    if not r.stdout:
        raise ValueError(f"no pude leer un cuadro de {path.name}")
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def recorte_foco(im, foco):
    if not foco:
        return im
    x0, y0, x1, y1 = foco
    w, h = im.size
    if all(v <= 1 for v in foco):
        x0, y0, x1, y1 = x0 * w, y0 * h, x1 * w, y1 * h
    return im.crop((int(x0), int(y0), int(x1), int(y1)))


def medida(w, h):
    """Cabe entera en la caja, en medidas pares."""
    k = min(CAJA_W / w, CAJA_H / h)
    return max(2, int(w * k) // 2 * 2), max(2, int(h * k) // 2 * 2)


def leer_elecciones(base):
    out = {}
    path = Path(base) / "elecciones.txt"
    if not path.is_file():
        raise ValueError("Falta elecciones.txt: una línea por tarjeta, «3 h1/c3_a.jpg [segundo] [foco=x0,y0,x1,y1]»")
    for linea in path.read_text(encoding="utf-8").splitlines():
        partes = linea.split("#")[0].split()
        if len(partes) < 2 or partes[1] == "?":
            continue
        e = {"ref": partes[1], "ss": 0.0, "foco": None}
        for extra in partes[2:]:
            if extra.startswith("foco="):
                e["foco"] = None if extra == "foco=no" else [float(v) for v in extra[5:].split(",")]
            else:
                e["ss"] = float(extra)
        out[int(partes[0])] = e
    return out


def dhash(im):
    g = im.convert("L").resize((9, 8), Image.LANCZOS)
    px = g.tobytes()
    return sum(1 << (y * 8 + x) for y in range(8) for x in range(8) if px[y * 9 + x] > px[y * 9 + x + 1])


def luz(im):
    """(media, desviación, fracción > 150, bordes, color)."""
    t = im.convert("RGB").resize(medida(*im.size))
    g = t.convert("L")
    st = ImageStat.Stat(g)
    hist = g.histogram()
    claro = sum(hist[151:]) / (g.width * g.height)
    bordes = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).mean[0]
    r, gg, b = (c.resize((100, 100)).tobytes() for c in t.split())
    rg = [a - b_ for a, b_ in zip(r, gg)]
    yb = [(a + b_) / 2 - c for a, b_, c in zip(r, gg, b)]

    def md(v):
        m = sum(v) / len(v)
        return m, (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5

    (m1, s1), (m2, s2) = md(rg), md(yb)
    color = (s1 ** 2 + s2 ** 2) ** 0.5 + 0.3 * (m1 ** 2 + m2 ** 2) ** 0.5
    return st.mean[0], st.stddev[0], claro, bordes, color


def calidad(im, clase):
    fallos = []
    media, desv, claro, bordes, color = luz(im)
    perdonada = bordes >= 15 or color >= 60
    if not perdonada:
        if media < 55 and desv < 50:
            fallos.append(f"oscura (brillo {media:.0f})")
        elif desv < 30 and media < 100:
            fallos.append("plana")
        elif media < 90 and claro < 0.12:
            fallos.append("turbia")
    minimo = 400 if clase == "meme" else 640
    if max(im.size) < minimo:
        fallos.append(f"baja resolución ({max(im.size)} px)")
    return fallos


def chequear(base):
    """(fallos duros, avisos) sobre elecciones.txt contra tarjetas.json."""
    base = Path(base)
    ts = leer(base / "tarjetas.json")
    guion = leer(base / "guion.json")
    elec = leer_elecciones(base)
    fichas = candidatos(base)
    fallos, avisos, usados = [], [], []
    for t in ts:
        n = t["n"]
        e = elec.get(n)
        if not e:
            fallos.append(f"tarjeta {n}: sin elección")
            continue
        f = fichas.get(e["ref"])
        path = base / "medios" / e["ref"]
        if not f or not path.is_file():
            fallos.append(f"tarjeta {n}: {e['ref']} no está o no tiene ficha")
            continue
        falta = [k for k in ("licencia", "autor", "url_fuente", "url_licencia", "tema", "verificado") if not f.get(k)]
        if falta:
            fallos.append(f"tarjeta {n}: ficha sin {', '.join(falta)}")
        im = recorte_foco(cuadro_de(path, e["ss"]), e["foco"])
        for x in calidad(im, f["clase"]):
            fallos.append(f"VUELVE A ELEGIR tarjeta {n}: {x}")
        usados.append((n, t, e, f, dhash(im)))
        if guion["clausulas"][t["clausula"] - 1].get("meme") and f["clase"] != "meme" and \
                not any(u[3]["clase"] == "meme" and u[1]["clausula"] == t["clausula"] for u in usados):
            avisos.append(f"tarjeta {n}: la cláusula pide reacción")
    for i, (n, t, e, f, h) in enumerate(usados):
        for m, t2, e2, f2, h2 in usados[:i]:
            dist, sep = bin(h ^ h2).count("1"), n - m
            if e["ref"] == e2["ref"] and f["tipo"] == "imagen":
                fallos.append(f"tarjetas {m} y {n}: el mismo archivo dos veces")
            elif sep <= 5 and f["sha1"] == f2["sha1"] and e["ss"] == e2["ss"]:
                fallos.append(f"tarjetas {m} y {n}: la misma imagen dentro de 5 tarjetas")
            elif e["ref"] != e2["ref"] and dist <= (8 if sep == 1 else 12 if sep <= 5 else 10):
                fallos.append(f"VUELVE A ELEGIR tarjeta {n}: casi duplicada de la {m}")
            if sep == 1 and f["tema"].lower() == f2["tema"].lower():
                fallos.append(f"VUELVE A ELEGIR tarjeta {n}: mismo tema que la vecina ({f['tema']})")
    for tema in {u[3]["tema"].lower() for u in usados}:
        k = sum(u[3]["tema"].lower() == tema for u in usados)
        if k > 4:
            fallos.append(f"«{tema}» sale en {k} tarjetas (máximo 4)")
    graf = [u[0] for u in usados if u[3]["clase"] == "grafico"]
    if len(graf) > 2 or any(b - a == 1 for a, b in zip(graf, graf[1:])):
        fallos.append(f"gráficos: máximo 2 y nunca seguidos (hay {graf})")
    reac = [u for u in usados if u[3]["clase"] == "meme" and u[3].get("verificado") != "tarjeta de tiempo propia"]
    if not 2 <= len(reac) <= 5:
        avisos.append(f"{len(reac)} tarjetas de reacción (lo normal: 2-4)")
    citas = [u for u in usados if u[3]["licencia"] == "cita"]
    if len(citas) > 3:
        fallos.append(f"{len(citas)} citas (máximo 3)")
    return fallos, avisos


def hoja(celdas, salida, cols=4, lado=360):
    """celdas: [(imagen, etiqueta)]."""
    filas = -(-len(celdas) // cols)
    out = Image.new("RGB", (cols * lado, max(1, filas) * (lado * 3 // 4 + 56)), (24, 24, 24))
    d = ImageDraw.Draw(out)
    f = fuente(22)
    for i, (im, etiqueta) in enumerate(celdas):
        x, y = (i % cols) * lado, (i // cols) * (lado * 3 // 4 + 56)
        t = ImageOps.contain(im, (lado - 8, lado * 3 // 4 - 8))
        out.paste(t, (x + (lado - t.width) // 2, y + 4))
        for j, linea in enumerate(etiqueta.split("\n")[:2]):
            d.text((x + 6, y + lado * 3 // 4 + j * 26), linea[:40], font=f, fill="white")
    salida.parent.mkdir(parents=True, exist_ok=True)
    out.save(salida, quality=86)
    return salida


def hojas(base):
    base = Path(base)
    guion = leer(base / "guion.json")
    fichas = candidatos(base)
    rutas = []
    bloque = []
    for c in range(1, len(guion["clausulas"]) + 1):
        for ref, f in fichas.items():
            if f["clausula"] == c:
                bloque.append((cuadro_de(base / "medios" / ref), f"c{c} {ref}\n{f['tema']} · {f['licencia']}"))
    for k in range(0, len(bloque), 16):
        rutas.append(hoja(bloque[k:k + 16], base / "hojas" / f"candidatos_{k // 16 + 1}.jpg"))
    return rutas
