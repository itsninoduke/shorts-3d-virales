"""Prepara un personaje PSX desde una foto local: atlas de cara, 6 expresiones y ropa.

No envía la foto a ningún servicio. La foto se proyecta de frente sobre la cabeza
MakeHuman (puntos de referencia: ojos y boca) y las demás expresiones salen de
deformar esa misma foto; puedes sustituirlas por seis fotografías propias.

Comandos (vía studio.py):  character new <nombre> --foto retrato.jpg
                           character ropa <nombre> "traje negro"
                           character registrar <carpeta> [--nombre n]   (personaje ya preparado: otra máquina, equipo o caja)
                           character asignar <slug> prota=nino piloto1=anciano pulga=-   (qué personaje registrado es cada
                                                                      nombre del plan; «-» = sin cara: animal u objeto)
"""
import argparse
import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageStat
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

EXPRESSIONS = ("neutra", "susto", "dolor", "llanto", "sonrisa", "ojos_x")
ROOT = Path(__file__).resolve().parents[1]
ATLAS = 512

# Cabeza base MakeHuman (metros, Z arriba, frente -Y), medida sobre base.obj:
# ojos a x=±0,033 / z=1,632; nariz z=1,592; boca z=1,563; mentón z=1,512.
LM3D = {"ojo_i": (-.033, 1.632), "ojo_d": (.033, 1.632), "boca": (0., 1.563)}
X0, X1 = -.11, .11          # rango horizontal del atlas (m)
Z0, Z1 = 1.47, 1.77         # rango vertical del atlas (m)
EYE_L = ((LM3D["ojo_i"][0] - X0) / (X1 - X0) * ATLAS, (Z1 - LM3D["ojo_i"][1]) / (Z1 - Z0) * ATLAS)
EYE_R = ((LM3D["ojo_d"][0] - X0) / (X1 - X0) * ATLAS, (Z1 - LM3D["ojo_d"][1]) / (Z1 - Z0) * ATLAS)
MOUTH = ((LM3D["boca"][0] - X0) / (X1 - X0) * ATLAS, (Z1 - LM3D["boca"][1]) / (Z1 - Z0) * ATLAS)
CHIN_Y = (Z1 - 1.512) / (Z1 - Z0) * ATLAS

# ---------------------------------------------------------------- ropa
COLORS = {
    "negro": "#17181B", "negra": "#17181B", "blanco": "#E7E5DC", "blanca": "#E7E5DC",
    "rojo": "#B4262A", "roja": "#B4262A", "azul": "#2D5FA8", "celeste": "#6FA8D6",
    "verde": "#2F7D3D", "gris": "#6F7378", "amarillo": "#D6B038", "naranja": "#D9782B",
    "morado": "#6A3D8F", "rosa": "#D98BA6", "cafe": "#6B4A32", "café": "#6B4A32",
    "marron": "#6B4A32", "marrón": "#6B4A32", "beige": "#BFAE8A", "vino": "#6D1C2C",
}
GARMENTS = {  # palabra -> (tipo de prenda superior, pantalón igual al saco)
    "traje": ("traje", True), "saco": ("traje", True), "smoking": ("traje", True),
    "camisa": ("camisa", False), "playera": ("playera", False), "camiseta": ("playera", False),
    "remera": ("playera", False), "bata": ("bata", False), "sudadera": ("sudadera", False),
    "hoodie": ("sudadera", False), "overol": ("overol", True), "chamarra": ("chamarra", False),
}
SKIN_FALLBACK = "#BB8966"


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def parse_ropa(text):
    """'traje negro' -> {'prenda': 'traje', 'color': '#17181B', 'pantalon': '#17181B'}."""
    words = re.findall(r"[a-záéíóúñ]+", text.lower())
    garment = next((GARMENTS[w] for w in words if w in GARMENTS), None)
    color = next((COLORS[w] for w in words if w in COLORS), None)
    if garment is None and color is None:
        raise ValueError("Ropa: di la prenda y el color, p. ej. «traje negro» o «camisa roja»")
    kind, same = garment or ("camisa", False)
    color = color or "#6F7378"
    pants = color if same else "#1D1F25"
    if not same and kind in ("camisa", "playera", "sudadera") and color == "#17181B":
        pants = "#3A3D44"
    return {"prenda": kind, "color": color, "pantalon": pants, "texto": text.strip()}


def _shade(rgb, k):
    return tuple(max(0, min(255, round(c * k))) for c in rgb)


def fold_texture(base, kind="camisa", size=256, seed=7, pants=False):
    """Textura periódica en u con pliegues pintados (líneas claras y oscuras en diagonal).

    u = ángulo alrededor del cuerpo (u=.5 es el frente), v = altura (1 arriba)."""
    rng = np.random.default_rng(seed)
    base = np.array(hex_rgb(base), float)
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    u, v = xx / size, 1 - yy / size
    shade = np.zeros((size, size))
    for _ in range(6 if not pants else 5):
        freq = rng.integers(2, 6)          # entero: periódico en u
        phase = rng.uniform(0, 2 * math.pi)
        slope = rng.uniform(-1.8, 1.8) if not pants else rng.uniform(-.25, .25)
        width = rng.uniform(.02, .05)
        wave = np.sin(2 * math.pi * (freq * u + slope * v) + phase)
        shade -= np.exp(-((wave - .93) / (width * 6)) ** 2) * rng.uniform(.10, .20)
        shade += np.exp(-((wave + .93) / (width * 8)) ** 2) * rng.uniform(.03, .07)
    # pliegues alrededor del abdomen y bajo el pecho (horizontales suaves)
    shade -= np.exp(-((v - .45) / .025) ** 2) * .16 * (.6 + .4 * np.sin(2 * math.pi * 3 * u))
    shade -= np.exp(-((v - .72) / .02) ** 2) * .12 * (.6 + .4 * np.sin(2 * math.pi * 5 * u + 1))
    img = np.clip(base[None, None, :] * (1 + shade[..., None]), 0, 255)
    image = Image.fromarray(img.astype(np.uint8))
    if pants:
        return image
    draw = ImageDraw.Draw(image)
    cx = size // 2
    top = int(size * .02)
    dark = _shade(tuple(base), .55)
    if kind in ("camisa", "bata", "chamarra", "traje"):
        # botonadura y cuello
        for y in range(int(size * .12), int(size * .86), int(size * .1)):
            draw.ellipse((cx - 2, y - 2, cx + 2, y + 2), fill=_shade(tuple(base), .5))
        draw.line((cx, top + 18, cx, int(size * .9)), fill=_shade(tuple(base), .62), width=1)
    if kind == "traje":
        white = (232, 230, 222)
        draw.polygon([(cx - 22, top), (cx + 22, top), (cx, top + 74)], fill=white)
        draw.polygon([(cx - 22, top), (cx - 4, top + 70), (cx - 34, top + 74), (cx - 38, top + 8)], fill=dark)
        draw.polygon([(cx + 22, top), (cx + 4, top + 70), (cx + 34, top + 74), (cx + 38, top + 8)], fill=dark)
        draw.polygon([(cx - 4, top + 24), (cx + 4, top + 24), (cx + 7, top + 130), (cx, top + 142), (cx - 7, top + 130)],
                     fill=(120, 26, 36))
    elif kind in ("camisa", "bata"):
        skin = hex_rgb(SKIN_FALLBACK)
        draw.polygon([(cx - 16, top), (cx + 16, top), (cx, top + 34)], fill=skin)
        light = _shade(tuple(base), 1.15)
        draw.polygon([(cx - 22, top), (cx - 14, top), (cx, top + 40), (cx - 6, top + 40)], fill=light)
        draw.polygon([(cx + 22, top), (cx + 14, top), (cx, top + 40), (cx + 6, top + 40)], fill=light)
    elif kind in ("playera", "sudadera"):
        draw.ellipse((cx - 22, top - 20, cx + 22, top + 30), fill=hex_rgb(SKIN_FALLBACK))
        draw.arc((cx - 22, top - 20, cx + 22, top + 30), 0, 180, fill=dark, width=3)
    elif kind == "overol":
        draw.rectangle((cx - 30, int(size * .5), cx + 30, int(size * .66)), outline=dark, width=2)
    return image.filter(ImageFilter.GaussianBlur(.5))


def skin_color(image):
    """Piel media de la zona de mejillas (el atlas ya está proyectado)."""
    w = image.width
    boxes = [(int(w * .27), int(w * .60), int(w * .38), int(w * .66)),
             (int(w * .62), int(w * .60), int(w * .73), int(w * .66))]
    values = [ImageStat.Stat(image.crop(b)).mean for b in boxes]
    return tuple(round(sum(v[i] for v in values) / 2) for i in range(3))


def hair_color(image):
    """Color de la gorra o del pelo: mediana del cuarto más oscuro de la frente (zona alta central del atlas)."""
    w = image.width
    area = np.asarray(image.crop((int(w * .30), int(w * .10), int(w * .70), int(w * .34))).convert("RGB"), float)
    luma = area.mean(2)
    keep = area[luma <= np.percentile(luma, 25)]
    return tuple(int(c) for c in np.median(keep, axis=0))


def color_medio(image, mask=None):
    """Color medio (RGB) de una imagen; con máscara, solo de los píxeles activos."""
    array = np.asarray(image.convert("RGB"), float)
    if mask is not None:
        keep = np.asarray(mask.convert("L")) > 127
        array = array[keep]
    else:
        array = array.reshape(-1, 3)
    return tuple(float(c) for c in array.mean(0))


def write_ropa(dest, ropa):
    dest = Path(dest)
    shirt = fold_texture(ropa["color"], ropa["prenda"])
    trousers = fold_texture(ropa["pantalon"], "pantalon", seed=19, pants=True)
    shirt.save(dest / "camisa.png")
    trousers.save(dest / "pantalon.png")
    meta_path = dest / "character.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["ropa"] = ropa
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def ropa(name, text, root=None):
    """Cambia la ropa de un personaje ya creado. Falla si no existe."""
    root = Path(root) if root else ROOT / "recursos/psx/personajes"
    dest = root / name
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name) or not (dest / "character.json").is_file():
        raise ValueError(f"El personaje {name} no existe; créalo con: character new {name} --foto retrato.jpg")
    spec = parse_ropa(text)
    write_ropa(dest, spec)
    return dest, spec


# ---------------------------------------------------------------- foto -> atlas
def crop_face(image, crop=None):
    """Recorte vertical 2:3 centrado en el rostro (se mantiene para fotos ya recortadas)."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    if crop is not None:
        x, y, w, h = crop
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1 or y + h > 1:
            raise ValueError("Recorte: x,y,ancho,alto normalizados dentro de la imagen")
        image = image.crop((round(x * image.width), round(y * image.height),
                            round((x + w) * image.width), round((y + h) * image.height)))
    return ImageOps.fit(image, (256, 384), Image.Resampling.LANCZOS, centering=(.5, .45))


def detect_landmarks(image):
    """((ojo_i),(ojo_d),(boca)) en píxeles de la foto. Detector Haar si hay OpenCV; si no,
    proporciones de un retrato de frente. Un punto mal puesto solo desalinea la cara en el
    atlas: pasa `puntos=` para fijarlos a mano."""
    w, h = image.size
    rect = None
    try:
        import cv2
        gray = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        found = cascade.detectMultiScale(gray, 1.1, 5, minSize=(max(40, min(w, h) // 8),) * 2)
        if len(found):
            rect = tuple(int(v) for v in max(found, key=lambda r: r[2] * r[3]))
    except Exception:  # sin OpenCV o sin cascadas: se usan proporciones
        rect = None
    if rect is None:
        side = min(w, h) * .62
        rect = (int(w / 2 - side / 2), int(h * .26), int(side), int(side))
    x, y, rw, rh = rect
    return ((x + rw * .29, y + rh * .35), (x + rw * .71, y + rh * .35), (x + rw * .50, y + rh * .75))


def _projection(landmarks):
    """Coeficientes AFFINE de PIL (atlas -> foto) a partir de ojos y boca de la foto."""
    (lx, ly), (rx, ry), (mx, my) = landmarks
    roll = math.atan2(ry - ly, rx - lx)
    cos, sin = math.cos(-roll), math.sin(-roll)
    eye_dist = math.hypot(rx - lx, ry - ly)
    mid = ((lx + rx) / 2, (ly + ry) / 2)
    drop = (mx - mid[0]) * sin + (my - mid[1]) * cos          # boca bajo el eje de los ojos, sin giro
    if eye_dist < 8 or drop < 4:
        raise ValueError("Foto: no se encuentran ojos y boca; usa --puntos o recorta la cara")
    px_per_m_x = eye_dist / (LM3D["ojo_d"][0] - LM3D["ojo_i"][0])
    px_per_m_y = drop / (LM3D["ojo_i"][1] - LM3D["boca"][1])
    px_per_m_y = max(px_per_m_x * .78, min(px_per_m_x * 1.18, px_per_m_y))  # la cara no se estira de más
    sx, sz = (X1 - X0) / ATLAS, (Z1 - Z0) / ATLAS
    # (x,z) metros -> offset en foto sin giro; luego se gira de vuelta
    def to_photo(x, z):
        ox = x * px_per_m_x
        oy = (LM3D["ojo_i"][1] - z) * px_per_m_y
        return (mid[0] + ox * math.cos(roll) - oy * math.sin(roll),
                mid[1] + ox * math.sin(roll) + oy * math.cos(roll))
    p00, p10, p01 = to_photo(X0, Z1), to_photo(X0 + sx, Z1), to_photo(X0, Z1 - sz)
    return (p10[0] - p00[0], p01[0] - p00[0], p00[0], p10[1] - p00[1], p01[1] - p00[1], p00[1])


def project_photo(image, landmarks=None):
    """Proyecta la foto al plano frontal de la cabeza: atlas 512x512 y máscara oval."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    landmarks = landmarks or detect_landmarks(image)
    coeffs = _projection(landmarks)
    flat = image.transform((ATLAS, ATLAS), Image.Transform.AFFINE, coeffs, Image.Resampling.BICUBIC,
                           fillcolor=(0, 0, 0))
    return flat


def face_mask():
    """Óvalo de cara (blanco = foto). Se usa para mezclar con piel y como mascara.png."""
    cx = ATLAS / 2
    mask = Image.new("L", (ATLAS * 2, ATLAS * 2), 0)
    ImageDraw.Draw(mask).ellipse(((cx - 198) * 2, (ATLAS * .09) * 2, (cx + 198) * 2, (ATLAS * .98) * 2), fill=255)
    return mask.resize((ATLAS, ATLAS), Image.Resampling.LANCZOS)


def _sample(array, xs, ys):
    h, w = array.shape[:2]
    xs, ys = np.clip(xs, 0, w - 1.001), np.clip(ys, 0, h - 1.001)
    x0, y0 = xs.astype(int), ys.astype(int)
    fx, fy = (xs - x0)[..., None], (ys - y0)[..., None]
    top = array[y0, x0] * (1 - fx) + array[y0, x0 + 1] * fx
    bottom = array[y0 + 1, x0] * (1 - fx) + array[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + bottom * fy


def warp(image, handles):
    """Deformación local suave. handles = [((x,y),(dx,dy),radio)]: lo que está en (x,y) se mueve (dx,dy)."""
    array = np.asarray(image.convert("RGB"), float)
    yy, xx = np.mgrid[0:array.shape[0], 0:array.shape[1]].astype(float)
    dx = np.zeros_like(xx)
    dy = np.zeros_like(yy)
    for (cx, cy), (mx, my), radius in handles:
        weight = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * radius ** 2))
        dx += mx * weight
        dy += my * weight
    out = _sample(array, xx - dx, yy - dy)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _aa(size, painter, scale=3):
    """Dibuja con suavizado en una capa RGBA y devuelve la capa a tamaño real."""
    layer = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    painter(ImageDraw.Draw(layer), scale)
    return layer.resize((size, size), Image.Resampling.LANCZOS)


def _pegar(img, layer, dibujar):
    if dibujar:
        img.paste(layer, (0, 0), layer)


def expression(atlas_face, name, dibujar=True):
    """Deformaciones de la misma foto en coordenadas fijas del atlas. Con dibujar=False no se pinta nada encima
    (solo cambia la forma de la cara); con True se añaden los dibujos del estilo caricatura."""
    mx, my = MOUTH
    ex_l, ey = EYE_L
    ex_r, _ = EYE_R
    mw = 58          # media anchura de la boca (px)
    img = atlas_face.copy()
    if name == "neutra":
        return img
    if name == "sonrisa":
        img = warp(img, [((mx - mw, my), (-12, -26), 30), ((mx + mw, my), (12, -26), 30),
                         ((mx - 82, my - 34), (-8, -12), 38), ((mx + 82, my - 34), (8, -12), 38),
                         ((mx, my + 18), (0, 8), 26)])

        def paint(d, s):
            pts = [(mx + k * mw * 1.12, my - 4 - 20 * (1 - k * k)) for k in np.linspace(-1, 1, 15)]
            low = [(mx + k * mw * .92, my + 8 + 22 * (1 - k * k)) for k in np.linspace(1, -1, 15)]
            d.polygon([(x * s, y * s) for x, y in pts + low], fill=(54, 22, 22, 255))
            tp = [(mx + k * mw * 1.0, my - 3 - 17 * (1 - k * k)) for k in np.linspace(-1, 1, 15)]
            tl = [(mx + k * mw * .95, my + 4 + 9 * (1 - k * k)) for k in np.linspace(1, -1, 15)]
            d.polygon([(x * s, y * s) for x, y in tp + tl], fill=(236, 230, 218, 255))
        layer = _aa(ATLAS, paint)
        _pegar(img, layer, dibujar)
    elif name == "susto":
        img = warp(img, [((mx, CHIN_Y), (0, 34), 70), ((ex_l, ey - 52), (0, -26), 36), ((ex_r, ey - 52), (0, -26), 36),
                         ((mx, my + 20), (0, 18), 40)])

        def paint(d, s):
            d.ellipse(((mx - 36) * s, (my + 4) * s, (mx + 36) * s, (my + 64) * s), fill=(36, 10, 12, 255))
            d.rectangle(((mx - 26) * s, (my + 5) * s, (mx + 26) * s, (my + 17) * s), fill=(232, 226, 214, 255))
            d.ellipse(((mx - 17) * s, (my + 42) * s, (mx + 17) * s, (my + 66) * s), fill=(150, 58, 62, 255))
            # cejas altas, sobre la montura
            for ex in (ex_l, ex_r):
                d.arc(((ex - 44) * s, (ey - 78) * s, (ex + 44) * s, (ey - 30) * s), 200, 340, fill=(30, 22, 18, 255), width=7 * s)
        layer = _aa(ATLAS, paint)
        _pegar(img, layer, dibujar)
    elif name in ("dolor", "llanto"):
        if name == "llanto":
            img = warp(img, [((mx - mw, my), (-6, 24), 28), ((mx + mw, my), (6, 24), 28), ((mx, my - 8), (0, -10), 34)])
        else:
            img = warp(img, [((mx, my + 10), (0, 10), 36)])

        def paint(d, s):
            ink = (30, 20, 16, 255)
            for sign, ex in ((1, ex_l), (-1, ex_r)):
                # ojos apretados > <
                d.line([((ex - sign * 34) * s, (ey - 24) * s), ((ex + sign * 30) * s, ey * s), ((ex - sign * 34) * s, (ey + 24) * s)],
                       fill=ink, width=9 * s, joint="curve")
            if name == "dolor":
                d.rounded_rectangle(((mx - 56) * s, (my - 4) * s, (mx + 56) * s, (my + 30) * s), radius=10 * s, fill=(34, 14, 14, 255))
                d.rounded_rectangle(((mx - 50) * s, (my - 1) * s, (mx + 50) * s, (my + 24) * s), radius=8 * s, fill=(232, 226, 214, 255))
                d.line(((mx - 50) * s, (my + 11) * s, (mx + 50) * s, (my + 11) * s), fill=(110, 90, 80, 255), width=3 * s)
                for k in range(-4, 5):
                    d.line(((mx + k * 11) * s, (my - 1) * s, (mx + k * 11) * s, (my + 24) * s), fill=(120, 100, 90, 255), width=2 * s)
            else:
                d.ellipse(((mx - 40) * s, (my - 2) * s, (mx + 40) * s, (my + 40) * s), fill=(40, 14, 16, 255))
                d.ellipse(((mx - 22) * s, (my + 26) * s, (mx + 22) * s, (my + 46) * s), fill=(150, 58, 62, 255))
                for ex in (ex_l, ex_r):
                    d.polygon([((ex - 9) * s, (ey + 34) * s), ((ex + 9) * s, (ey + 34) * s), ((ex + 14) * s, (ey + 150) * s),
                               ((ex - 14) * s, (ey + 150) * s)], fill=(118, 184, 226, 205))
                    d.ellipse(((ex - 16) * s, (ey + 140) * s, (ex + 16) * s, (ey + 172) * s), fill=(118, 184, 226, 215))
                    d.line(((ex - 3) * s, (ey + 40) * s, (ex - 3) * s, (ey + 130) * s), fill=(220, 240, 252, 190), width=3 * s)
        layer = _aa(ATLAS, paint)
        _pegar(img, layer, dibujar)
    elif name == "ojos_x":
        img = warp(img, [((mx, CHIN_Y), (0, 22), 60), ((mx, my + 8), (0, 12), 34)])      # mandíbula floja

        def paint(d, s):
            ink = (22, 16, 12, 255)
            for ex in (ex_l, ex_r):
                d.line(((ex - 30) * s, (ey - 30) * s, (ex + 30) * s, (ey + 30) * s), fill=ink, width=12 * s)
                d.line(((ex + 30) * s, (ey - 30) * s, (ex - 30) * s, (ey + 30) * s), fill=ink, width=12 * s)
            d.ellipse(((mx - 22) * s, (my + 2) * s, (mx + 22) * s, (my + 34) * s), fill=(40, 14, 16, 255))
            d.ellipse(((mx - 12) * s, (my + 20) * s, (mx + 12) * s, (my + 40) * s), fill=(160, 70, 74, 255))
        layer = _aa(ATLAS, paint)
        _pegar(img, layer, dibujar)
    return img


def atlas(photo, landmarks=None):
    """Atlas final: foto proyectada dentro del óvalo, piel alrededor. Devuelve (imagen RGB, máscara)."""
    flat = project_photo(photo, landmarks)
    skin = skin_color(flat)
    canvas = Image.new("RGB", flat.size, skin)
    mask = face_mask()
    feather = mask.filter(ImageFilter.GaussianBlur(7))
    canvas.paste(flat, (0, 0), feather)
    return canvas, mask


def parse_points(points, size):
    if points is None:
        return None
    if len(points) != 6 or not all(0 <= v <= 1 for v in points):
        raise ValueError("Puntos: ojo izq x y, ojo der x y, boca x y, normalizados 0-1")
    return tuple((points[i] * size[0], points[i + 1] * size[1]) for i in (0, 2, 4))


# Peticiones para un generador de imágenes con edición (misma persona, misma luz, mismo encuadre).
EXPRESSION_PROMPTS = {
    "susto": "real terrified scream of shock: eyebrows raised high, eyes wide open, mouth wide open",
    "dolor": "real physical pain: eyes squeezed shut, brow deeply furrowed, teeth clenched and bared in a grimace",
    "llanto": "real crying: eyebrows pulled up and together, mouth open and trembling, wet reddened skin and real tears",
    "sonrisa": "genuine broad smile showing teeth, cheeks raised, happy eyes",
    "ojos_x": "knocked-out dazed look: eyes closed, slack jaw, mouth slightly open, head limp",
}


def edit_prompt(expression_name):
    """Texto para editar el retrato neutro y obtener la foto real de esa expresión."""
    return ("Edit this exact photo: keep the same person, same glasses and accessories, same lighting, same camera "
            "framing and crop. Change ONLY the facial expression to a " + EXPRESSION_PROMPTS[expression_name] +
            ". Photographic, no drawings, no overlays.")


def create_character(name, photo, root=None, crop=None, expressions_dir=None, points=None, ropa_text=None,
                     estilo="foto"):
    if estilo not in ("foto", "caricatura"):
        raise ValueError("estilo: foto o caricatura")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Nombre: usa letras sin espacios, números, guion o guion bajo")
    root = Path(root) if root else ROOT / "recursos/psx/personajes"
    dest = root / name
    if dest.exists():
        raise ValueError(f"El personaje {name} ya existe; usa otro nombre")
    with Image.open(photo) as source:
        source = ImageOps.exif_transpose(source).convert("RGB")
        if crop is not None:
            source = Image.fromarray(np.asarray(crop_face(source, crop)))
        base_points = parse_points(points, source.size)
        neutral, mask = atlas(source, base_points)
    prepared = {}
    for name_expr in EXPRESSIONS:
        if expressions_dir:
            candidates = [Path(expressions_dir) / (name_expr + ext) for ext in (".jpg", ".png", ".jpeg")]
            path = next((p for p in candidates if p.is_file()), None)
            if path is None and name_expr == "neutra":
                prepared[name_expr] = neutral
                continue
            if path is None:
                raise ValueError(f"Falta foto para la expresión {name_expr}")
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                variant, _ = atlas(im, parse_points(points, im.size))
        else:
            variant = expression(neutral, name_expr, dibujar=(estilo == "caricatura"))
        prepared[name_expr] = variant
    skin, hair = skin_color(neutral), hair_color(neutral)
    spec = parse_ropa(ropa_text) if ropa_text else {"prenda": "camisa", "color": "#AD2225", "pantalon": "#18191D",
                                                      "texto": "camisa roja"}
    dest.mkdir(parents=True)
    for name_expr, texture in prepared.items():
        texture.save(dest / f"{name_expr}.png")
    mask.save(dest / "mascara.png")
    metadata = {"name": name, "estilo": "psx", "role": "protagonista",
                "face_source": "foto local del alumno",
                "expressions_source": ("seis fotos" if expressions_dir else
                                       ("dibujos de caricatura sobre una foto" if estilo == "caricatura"
                                        else "una foto con deformaciones, sin dibujos")),
                "estilo": "fotos reales" if expressions_dir else estilo,
                "texture_size": ATLAS, "expressions": {e: f"{e}.png" for e in EXPRESSIONS},
                "projection": "frontal plana sobre la cabeza MakeHuman; atlas x ±0,11 m, z 1,47-1,77 m",
                "piel": "#%02X%02X%02X" % skin, "pelo": "#%02X%02X%02X" % hair}
    (dest / "character.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    write_ropa(dest, spec)
    return dest


def registrar(origen, nombre=None, root=None, forzar=False):
    """Registra una carpeta de personaje ya preparada (character.json + 6 expresiones + mascara.png) en
    recursos/psx/personajes/<nombre>. Valida que sea de foto real con la misma regla que el gate `final`."""
    origen = Path(origen)
    if not (origen / "character.json").is_file():
        raise ValueError(f"{origen} no tiene character.json: no es un personaje preparado (créalo con `character new`)")
    nombre = nombre or origen.name
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", nombre):
        raise ValueError("Nombre: usa letras sin espacios, números, guion o guion bajo")
    root = Path(root) if root else ROOT / "recursos/psx/personajes"
    falta = [n for n in (*(f"{e}.png" for e in EXPRESSIONS), "mascara.png") if not (origen / n).is_file()]
    if falta:
        raise ValueError(f"A {origen.name} le faltan: {', '.join(falta)}")
    dest = root / nombre
    if dest.exists():
        if not forzar:
            raise ValueError(f"El personaje {nombre} ya está registrado; usa --forzar para reemplazarlo")
        shutil.rmtree(dest)
    shutil.copytree(origen, dest, ignore=shutil.ignore_patterns("__pycache__", ".*"))
    meta = json.loads((dest / "character.json").read_text(encoding="utf-8"))
    meta["name"] = nombre
    (dest / "character.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    info = face_info(nombre, root)
    if not info["foto"]:
        shutil.rmtree(dest)
        raise ValueError(f"{origen.name} no es cara de foto real ({info['motivo'] or 'face_source no es foto'}); no se registró")
    return dest


def asignar(short_dir, pares):
    """Anota en meta.json «caras»: qué personaje registrado hace cada nombre del plan (`-` = sin cara).
    El gate `final` mira esa tabla; un nombre sin entrada se busca tal cual entre los personajes registrados."""
    short_dir = Path(short_dir)
    meta_path = short_dir / "meta.json"
    if not meta_path.is_file():
        raise ValueError(f"No existe {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    caras = dict(meta.get("caras") or {})
    for par in pares:
        if "=" not in par:
            raise ValueError(f"«{par}»: usa nombre_del_plan=personaje (o nombre_del_plan=- si no lleva cara)")
        quien, personaje = (x.strip() for x in par.split("=", 1))
        if not quien:
            raise ValueError(f"«{par}»: falta el nombre del plan")
        if personaje in ("-", "ninguno", ""):
            caras[quien] = None
            continue
        info = face_info(personaje)
        if not info["foto"]:
            raise ValueError(f"{personaje}: {info['motivo'] or 'no es cara de foto'}; regístralo con "
                             f"`studio.py character registrar <carpeta>` o `character new {personaje} --foto retrato.jpg`")
        caras[quien] = personaje
    meta["caras"] = caras
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return caras


def nombres_con_cara(nombres, caras=None):
    """Aplica la tabla `caras` de meta.json: devuelve los personajes registrados que hay que comprobar."""
    caras = caras or {}
    salida = []
    for nombre in nombres:
        destino = caras.get(nombre, nombre) if nombre in caras else nombre
        if destino and destino not in salida:
            salida.append(destino)
    return salida


# ---------------------------------------------------------------- gate
def face_info(name, root=None):
    """¿Este personaje tiene cara de foto? Lee character.json y las 6 texturas."""
    root = Path(root) if root else ROOT / "recursos/psx/personajes"
    meta = root / name / "character.json"
    if not meta.is_file():
        return {"nombre": name, "foto": False, "motivo": "sin personaje creado"}
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except ValueError:
        return {"nombre": name, "foto": False, "motivo": "character.json ilegible"}
    missing = [e for e in EXPRESSIONS if not (root / name / f"{e}.png").is_file()]
    if missing:
        return {"nombre": name, "foto": False, "motivo": "faltan expresiones: " + ", ".join(missing)}
    if "caricatura" in str(data.get("expressions_source", "")):
        return {"nombre": name, "foto": False, "motivo": "expresiones dibujadas (estilo caricatura)"}
    return {"nombre": name, "foto": "foto" in str(data.get("face_source", "")), "motivo": ""}


def gate_cara(nombres, root=None):
    """Errores del gate de un calco: los personajes de primer plano deben tener cara de foto."""
    errors = []
    for nombre in nombres:
        info = face_info(nombre, root)
        if not info["foto"]:
            errors.append(f"Personaje {nombre}: sin cara de foto ({info['motivo'] or 'face_source no es foto'}); "
                          f"créala con: studio.py character new {nombre} --foto retrato.jpg")
    return errors


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "ropa":
        q = argparse.ArgumentParser(prog="character_psx.py ropa", description="Cambia la ropa de un personaje.")
        q.add_argument("nombre")
        q.add_argument("descripcion", help="p. ej. «traje negro»")
        a = q.parse_args(argv[1:])
        try:
            dest, spec = ropa(a.nombre, a.descripcion)
        except (OSError, ValueError) as exc:
            q.exit(1, f"FALLA: {exc}\n")
        print(f"PASA — {a.nombre} ahora viste: {spec['texto']} ({spec['prenda']}, {spec['color']}) en {dest}")
        return
    if argv and argv[0] == "registrar":
        q = argparse.ArgumentParser(prog="character_psx.py registrar", description="Registra un personaje ya preparado.")
        q.add_argument("carpeta", type=Path)
        q.add_argument("--nombre")
        q.add_argument("--forzar", action="store_true")
        a = q.parse_args(argv[1:])
        try:
            dest = registrar(a.carpeta, a.nombre, forzar=a.forzar)
        except (OSError, ValueError) as exc:
            q.exit(1, f"FALLA: {exc}\n")
        print(f"PASA — personaje registrado en {dest}")
        return
    if argv and argv[0] == "asignar":
        q = argparse.ArgumentParser(prog="character_psx.py asignar", description="Qué personaje es cada nombre del plan.")
        q.add_argument("short_dir", type=Path)
        q.add_argument("pares", nargs="+", metavar="nombre=personaje")
        a = q.parse_args(argv[1:])
        try:
            caras = asignar(a.short_dir, a.pares)
        except (OSError, ValueError) as exc:
            q.exit(1, f"FALLA: {exc}\n")
        print("PASA — caras: " + ", ".join(f"{k}={v or '-'}" for k, v in caras.items()))
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--foto", type=Path, required=True)
    p.add_argument("--recorte", type=float, nargs=4, metavar=("X", "Y", "ANCHO", "ALTO"))
    p.add_argument("--expresiones", type=Path)
    p.add_argument("--puntos", type=float, nargs=6,
                   metavar=("OJO_I_X", "OJO_I_Y", "OJO_D_X", "OJO_D_Y", "BOCA_X", "BOCA_Y"))
    p.add_argument("--ropa", help="p. ej. «traje negro»")
    p.add_argument("--estilo", choices=("foto", "caricatura"), default="foto",
                   help="foto (por defecto): expresiones de fotos reales (--expresiones) o solo deformaciones; "
                        "caricatura: dibujos encima")
    a = p.parse_args(argv)
    if a.estilo == "foto" and not a.expresiones:
        print("AVISO: sin --expresiones las seis caras salen de una sola foto deformada. Para fotos reales de cada "
              "gesto edita el retrato con character_psx.edit_prompt(<expresion>) y pasa la carpeta con --expresiones.")
    try:
        dest = create_character(a.name, a.foto, crop=a.recorte, expressions_dir=a.expresiones,
                                points=a.puntos, ropa_text=a.ropa, estilo=a.estilo)
    except (OSError, ValueError) as exc:
        p.exit(1, f"FALLA: {exc}\n")
    print(f"PASA — personaje guardado en {dest}")


if __name__ == "__main__":
    main()
