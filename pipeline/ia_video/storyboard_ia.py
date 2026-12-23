#!/usr/bin/env python3
"""Storyboard de video IA hecho con los fotogramas iniciales (uno nuevo por plano).

Salida en la carpeta del short: `storyboard.pdf` (A4 apaisado, 6 viñetas por página, con portada) y
`storyboard.jpg` (mosaico 9:16 para el móvil). Cada viñeta lleva plano, tiempo, duración, voz, lugar, tipo,
cámara, ángulo, personajes y acción. Si falta un fotograma, la viñeta sale marcada «SIN FOTOGRAMA».
No genera imágenes ni llama a servicios.
"""
import argparse
import sys
import textwrap
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PIL import Image, ImageDraw, ImageFont

from pipeline.ia_video import variedad_ia
from pipeline.ia_video.common import ROOT, generations, load_project, read_json, timeline

FONTS = ROOT / "recursos/fonts"
PAGE = (1754, 1240)  # A4 apaisado a 150 ppp
COLS, ROWS = 3, 2


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("DM-Sans-700.ttf" if bold else "DM-Sans-400.ttf")), size)


def frame_of(base, shot):
    path = Path(base) / (shot.get("fotograma_inicial") or f"imagenes/{shot['plano']:02d}.png")
    return path if path.is_file() else None


def panel(base, shot, span, size):
    """Imagen 9:16 de la viñeta; placeholder gris si falta el fotograma."""
    width, height = size
    path = frame_of(base, shot)
    if path is None:
        image = Image.new("RGB", size, (60, 60, 64))
        ImageDraw.Draw(image).text((width // 2, height // 2), "SIN FOTOGRAMA", font=font(max(14, width // 12), True),
                                   fill=(230, 230, 230), anchor="mm")
        return image
    image = Image.open(path).convert("RGB")
    scale = max(width / image.width, height / image.height)
    image = image.resize((round(image.width * scale), round(image.height * scale)))
    left, top = (image.width - width) // 2, (image.height - height) // 2
    return image.crop((left, top, left + width, top + height))


def voice(shot):
    return " / ".join(f"{c['personaje']}: {c['texto']}" for c in shot.get("dialogos", [])) or "—"


def details(shot, span):
    return [("PLANO %02d" % shot["plano"], True),
            (f"{span['inicio']:.1f}–{span['fin']:.1f} s  ({shot['duracion']:g} s)", False),
            (f"Lugar: {shot['lugar']}", False),
            (f"Tipo: {shot['tipo']}  ·  Cámara: {shot['camara']}  ·  Ángulo: {shot['angulo']}", False),
            ("Personajes: " + (", ".join(shot["personajes"]) or "—"), False),
            ("Voz: " + voice(shot), False),
            ("Acción: " + shot["accion"], False)]


def cover(plan, bible, base):
    page = Image.new("RGB", PAGE, "white")
    draw = ImageDraw.Draw(page)
    shots = variedad_ia.normalizar_planos(plan)
    errors, metrics = variedad_ia.check_plan(shots, plan["formato"])
    estimate = Path(base) / "estimado.json"
    lines = [(plan["titulo_pie"], 54, True), (f"Formato: {plan['formato']}", 34, False),
             (f"{len(plan['planos'])} planos · {sum(s['duracion'] for s in plan['planos']):g} s · {len(bible['lugares'])} lugares · "
              f"{len(generations(plan))} generaciones", 34, False),
             ("Variedad: " + ("PASA" if not errors else "FALLA — " + "; ".join(errors)), 34, True)]
    if metrics:
        lines.append((f"Lugar más usado: {metrics['lugar_mas_usado']} {metrics['pct_lugar_mas_usado']} %  ·  tipo más usado: "
                      f"{metrics['tipo_mas_usado']} {metrics['pct_tipo_mas_usado']} %  ·  cámara fija {metrics['pct_fija']} %", 30, False))
    if estimate.is_file():
        e = read_json(estimate)
        lines.append((f"Estimado: {e['estado']} · total {e['total']} cr · escena de prueba {e['piloto_con_referencias']} cr · lote {e['lote_restante']} cr "
                      f"(tarifas del {e.get('tarifa_verificada_en')})", 30, False))
    else:
        lines.append(("Estimado: aún sin calcular (studio.py estimar)", 30, False))
    y = 160
    for text, size, bold in lines:
        for row in textwrap.wrap(text, width=int(PAGE[0] / (size * 0.52)) - 8) or [""]:
            draw.text((90, y), row, font=font(size, bold), fill="black")
            y += int(size * 1.45)
        y += 18
    return page


def build(base):
    base = Path(base)
    plan, bible = load_project(base)
    spans = timeline(plan)
    pages = [cover(plan, bible, base)]
    cell_w, cell_h = PAGE[0] // COLS, PAGE[1] // ROWS
    per_page = COLS * ROWS
    for start in range(0, len(plan["planos"]), per_page):
        page = Image.new("RGB", PAGE, "white")
        draw = ImageDraw.Draw(page)
        for k, (shot, span) in enumerate(list(zip(plan["planos"], spans))[start:start + per_page]):
            x, y = (k % COLS) * cell_w + 20, (k // COLS) * cell_h + 20
            img_h = cell_h - 40
            img = panel(base, shot, span, (round(img_h * 9 / 16), img_h))
            page.paste(img, (x, y))
            tx, ty = x + img.width + 16, y
            for text, bold in details(shot, span):
                size = 24 if bold else 18
                for row in textwrap.wrap(text, width=max(10, int((cell_w - img.width - 60) / (size * 0.5)))):
                    draw.text((tx, ty), row, font=font(size, bold), fill="black")
                    ty += int(size * 1.35)
                ty += 6
        pages.append(page)
    pages[0].save(base / "storyboard.pdf", save_all=True, append_images=pages[1:], resolution=150)
    # Mosaico para el móvil: viñetas 9:16 con pie de una línea.
    vw, vh, cols = 270, 480, 4
    rows = -(-len(plan["planos"]) // cols)
    sheet = Image.new("RGB", (cols * (vw + 10) + 10, rows * (vh + 56) + 10), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (shot, span) in enumerate(zip(plan["planos"], spans)):
        x, y = 10 + (i % cols) * (vw + 10), 10 + (i // cols) * (vh + 56)
        sheet.paste(panel(base, shot, span, (vw, vh)), (x, y))
        draw.text((x, y + vh + 4), f"{shot['plano']:02d} {span['inicio']:.1f}s {shot['lugar']}", font=font(18, True), fill="black")
        draw.text((x, y + vh + 28), f"{shot['tipo']} · {shot['camara']} · {shot['angulo']}", font=font(16), fill="black")
    sheet.save(base / "storyboard.jpg", quality=88)
    missing = [s["plano"] for s in plan["planos"] if frame_of(base, s) is None]
    return {"pdf": str(base / "storyboard.pdf"), "jpg": str(base / "storyboard.jpg"), "vinetas": len(plan["planos"]),
            "paginas_pdf": len(pages), "sin_fotograma": missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("short", type=Path)
    args = parser.parse_args()
    try:
        result = build(args.short)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"FALLA: {exc}\n")
    print(f"PASA — {result['vinetas']} viñetas, {result['paginas_pdf']} páginas"
          + (f"; sin fotograma: {result['sin_fotograma']}" if result["sin_fotograma"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
