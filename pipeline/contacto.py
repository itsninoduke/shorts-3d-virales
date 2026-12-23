"""Hoja de contacto numerada con borde verde (ok) o naranja (revisar). Solo Pillow."""
from pathlib import Path

VERDE, NARANJA, GRIS = (46, 160, 67), (235, 130, 20), (30, 30, 30)
FUENTE = Path(__file__).resolve().parents[1] / "recursos" / "fonts" / "DM-Sans-700.ttf"


def fuente(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(str(FUENTE), size)
    except OSError:
        return ImageFont.load_default()


def hoja(items, out, cols=6, celda=(180, 320), borde=6):
    """items: lista de dicts {imagen: ruta|None, etiqueta: str, ok: bool}. Escribe un jpg y lo devuelve."""
    from PIL import Image, ImageDraw
    w, h = celda
    rows = max(1, (len(items) + cols - 1) // cols)
    pad = 8
    sheet = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + pad + 24) + pad), GRIS)
    d = ImageDraw.Draw(sheet)
    f, f2 = fuente(20), fuente(15)
    for i, it in enumerate(items):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + pad + 24)
        color = VERDE if it.get("ok") else NARANJA
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=(55, 55, 55))
        if it.get("imagen") and Path(it["imagen"]).is_file():
            with Image.open(it["imagen"]) as src:
                src = src.convert("RGB")
            src.thumbnail((w - 2 * borde, h - 2 * borde))
            sheet.paste(src, (x + (w - src.width) // 2, y + (h - src.height) // 2))
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=color, width=borde)
        d.rectangle([x + borde, y + borde, x + 44, y + 30], fill=color)
        d.text((x + borde + 6, y + borde + 2), str(i + 1), fill=(255, 255, 255), font=f)
        d.text((x + 2, y + h + 3), str(it.get("etiqueta", ""))[:30], fill=(230, 230, 230), font=f2)
    out = Path(out)
    sheet.save(out, quality=85)
    return out
