"""Subtítulos de la casa (diferencia 9): Archivo Black OFL, 73 px/1080, contorno 7 px, base al 71,7 %."""
from pathlib import Path

FONT = Path(__file__).resolve().parents[2] / "recursos" / "fonts" / "Archivo-Black-400.ttf"
ANCHO_REF = 1080
TAMANO_PX = 73
ESPACIADO_PX = 2.5
CONTORNO_PX = 7
SOMBRA = (2, 3)  # derecha, abajo (px a 1080)
BASE_Y = 1376 / 1920  # 0,7167
MAX_LETRAS = 15
ZONA_PROHIBIDA = (0.65, 0.75)
CORTA = 3  # palabras de <= 3 letras se pueden agrupar de a tres


def escala(ancho):
    return ancho / ANCHO_REF


def perfil(ancho=1080):
    e = escala(ancho)
    return {"tamano": round(TAMANO_PX * e), "espaciado": ESPACIADO_PX * e, "contorno": round(CONTORNO_PX * e),
            "sombra": (round(SOMBRA[0] * e), round(SOMBRA[1] * e)), "base_y": BASE_Y, "fuente": str(FONT)}


def _letras(t):
    return sum(c.isalpha() or c.isdigit() for c in t)


def trozos(palabras):
    """palabras: [{w, s, e, ...}] -> [{t0, t1, texto}]. 1-2 palabras (3 si son muy cortas), <= 15 letras,
    nunca cruzan un punto ni una coma. Las mayúsculas son las del guion."""
    out, cur = [], []

    def cerrar():
        if cur:
            out.append({"t0": cur[0]["s"], "t1": cur[-1]["e"], "texto": " ".join(x["w"] for x in cur)})
            cur.clear()

    for w in palabras:
        if cur:
            letras = sum(_letras(x["w"]) for x in cur) + _letras(w["w"])
            tope = 3 if all(_letras(x["w"]) <= CORTA for x in cur + [w]) else 2
            if len(cur) >= tope or letras > MAX_LETRAS:
                cerrar()
        cur.append(w)
        if w["w"].rstrip()[-1:] in ".,;:?!…":
            cerrar()
    cerrar()
    return out


def validar(tr):
    errs = []
    for i, t in enumerate(tr):
        if _letras(t["texto"]) > MAX_LETRAS:
            errs.append(f"trozo {i}: más de {MAX_LETRAS} letras")
        cuerpo = t["texto"][:-1]
        if any(p in cuerpo for p in ".,"):
            errs.append(f"trozo {i}: cruza un punto o una coma")
        if len(t["texto"].split()) > 3:
            errs.append(f"trozo {i}: más de 3 palabras")
    return errs


def capa(size, texto):
    """Capa RGBA: blanco, contorno negro, sombra negra 2/3 px, letras 2,5 px más juntas, base al 71,7 %."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    p = perfil(w)
    face = ImageFont.truetype(p["fuente"], p["tamano"])
    ancho = sum(face.getlength(c) + p["espaciado"] for c in texto) - p["espaciado"]
    while ancho > w * 0.9 and face.size > 20:
        face = ImageFont.truetype(p["fuente"], face.size - 2)
        ancho = sum(face.getlength(c) + p["espaciado"] for c in texto) - p["espaciado"]
    layer = Image.new("RGBA", size)
    d = ImageDraw.Draw(layer)
    y = h * p["base_y"]
    x0 = (w - ancho) / 2
    for dx, dy, stroke, col in ((p["sombra"][0], p["sombra"][1], p["contorno"], "black"), (0, 0, p["contorno"], "black")):
        x = x0 + dx
        for c in texto:
            d.text((x, y + dy), c, font=face, fill=col, anchor="ls", stroke_width=stroke, stroke_fill="black")
            x += face.getlength(c) + p["espaciado"]
    x = x0
    for c in texto:
        d.text((x, y), c, font=face, fill="white", anchor="ls")
        x += face.getlength(c) + p["espaciado"]
    return layer


def cabeza_en_zona(v):
    """True si la cabeza (altura relativa v) cae en la zona prohibida de los subtítulos."""
    return 0.63 <= v <= 0.77
