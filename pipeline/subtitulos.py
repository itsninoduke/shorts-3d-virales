"""Perfiles de subtítulo por formato y capa Pillow reutilizable (W07).

Los valores viven en la clave `subs` de pipeline/formatos/<id>.json; aquí se resuelven y se dibujan.
Perfiles: cartoon (1-2 palabras, redondeada gruesa, contorno 10 % de la letra, centro al 71 %), corte (humanista
negrita, 78 %, sin karaoke), 3d-animado (blanco con contorno, tercio inferior). roblox y low-poly conservan los suyos.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import registro  # noqa: E402
import subs_frases  # noqa: E402

FONTS = HERE.parent / "recursos" / "fonts"
FUENTES = {"cartoon": "Archivo-Black-400.ttf", "corte": "DM-Sans-700.ttf", "3d-animado": "DM-Sans-700.ttf"}
BASE = {"cartoon": {"max_words": 2, "size_fraction": 0.052, "outline_pct": 0.10, "anchor_y": 0.71, "karaoke": False},
        "corte": {"max_words": 3, "size_fraction": 0.034, "outline_pct": 0.08, "anchor_y": 0.78, "karaoke": False},
        "3d-animado": {"max_words": 4, "size_fraction": 0.036, "outline_pct": 0.10, "anchor_y": 0.80, "karaoke": False}}


def perfil(formato):
    subs = registro.get_format(formato)["subs"]
    key = subs.get("profile")
    out = {**BASE.get(key, {}), **{k: v for k, v in subs.items() if v is not None}}
    out["_fuente"] = FUENTES.get(key)
    return out


def fuente(p, size):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / (p.get("_fuente") or "DM-Sans-700.ttf")), size)


def contorno_px(p, alto):
    return max(1, round(alto * p["size_fraction"] * p["outline_pct"]))


def capa(size, texto, p, fill="white", stroke_fill="black", stroke_px=None, face=None, shadow=None, anchor="mm"):
    """Capa RGBA con el subtítulo: relleno y anillo (blanco/negro por defecto).

    `face` (fuente ya cargada), `stroke_px`, `shadow` (dx, dy, color) y `anchor` permiten que roblox y low-poly
    conserven su look usando la misma capa. Con `face` no se reduce el tamaño: el llamador ya lo decidió.
    """
    if p.get("profile") == "cartoon" and face is None and stroke_px is None and shadow is None:
        from toon import subs as _subs  # W22: Archivo Black 73 px/1080, contorno 7, sombra 2/3, base 71,7 %
        return _subs.capa(size, texto)
    from PIL import Image, ImageDraw
    w, h = size
    layer = Image.new("RGBA", size)
    if face is None:
        face = fuente(p, round(h * p["size_fraction"]))
        while face.getlength(texto) > w * 0.84 and face.size > h * 0.018:
            face = fuente(p, face.size - 1)
    stroke = contorno_px(p, h) if stroke_px is None else stroke_px
    pos = (w / 2, h * p["anchor_y"])
    d = ImageDraw.Draw(layer)
    if shadow:
        dx, dy, col = shadow
        d.text((pos[0] + dx, pos[1] + dy), texto, font=face, fill=col, anchor=anchor, stroke_width=3, stroke_fill=col)
    d.text(pos, texto, font=face, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)
    return layer


def agrupar(words, p, guion=None):
    """Palabras -> grupos de `max_words` (sin karaoke: el grupo entero está visible mientras se dice)."""
    out, cur = [], []
    fines = subs_frases.fines_de_frase(words, guion)
    for i, w in enumerate(words):
        if cur and (len(cur) >= p["max_words"] or subs_frases.corta_entre(cur[-1], w, i - 1, fines, p.get("pausa_s", subs_frases.PAUSA_S))):
            out.append({"text": " ".join(x["word"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"]})
            cur = []
        cur.append(w)
    if cur:
        out.append({"text": " ".join(x["word"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"]})
    return out


def subtitulo_en_cuadro0(subs, tolerancia=0.15):
    """El gancho necesita texto en pantalla desde el cuadro 0."""
    return bool(subs) and subs[0]["start"] <= tolerancia
