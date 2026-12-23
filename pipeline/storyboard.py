"""Storyboard entregable: PDF A4 apaisado (6 viñetas por página) + JPG vertical para el móvil.

Cada viñeta: nº, tiempos, voz, texto en pantalla, lugar, tipo, cámara, acción y sfx. Si existe `ref/pNN.jpg`
(calco) la viñeta lleva al lado el cuadro del original. Portada con duración, planos, lugares, resultado de
`qa_variedad` y estimado. Solo Pillow.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import json
import textwrap
from pathlib import Path

import contacto
import qa_variedad
import variedad

A4 = (1754, 1240)  # A4 apaisado a 150 ppp
POR_PAGINA = 6
FONDO, TINTA, SUAVE = (250, 248, 242), (25, 25, 25), (110, 110, 110)


def _leer(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).is_file() else None


def vinetas(base):
    """Lista de dicts homogéneos a partir de planos.json / plan.json / plan_calco.json y shots.json."""
    base = Path(base)
    plan = None
    for name in ("planos.json", "plan.json", "plan_calco.json", "shots.json"):
        plan = _leer(base / name)
        if plan is not None and (isinstance(plan, list) or "planos" in plan):
            break
    if plan is None:
        raise ValueError(f"{base}: no hay planos.json, plan.json ni shots.json")
    shots = plan["planos"] if isinstance(plan, dict) else plan
    norm, _ = variedad.normalizar(plan)
    por_n = {}
    for s in norm:
        por_n.setdefault(s["n"], s)
    out, t = [], 0.0
    for i, raw in enumerate(shots, 1):
        n = raw.get("n", raw.get("plano", raw.get("id", i)))
        s = por_n.get(n) or {"dur": 1.0, "lugar": None, "tipo": None, "camara": "fija"}
        if "ini" in raw:
            ini, fin = float(raw["ini"]), float(raw["fin"])
        elif "start_s" in raw:
            ini, fin = float(raw["start_s"]), float(raw["end_s"])
        else:
            ini, fin = t, t + s["dur"]
        t = fin
        out.append({"n": n, "ini": ini, "fin": fin,
                    "voz": raw.get("voz") or raw.get("texto_voz") or raw.get("description") or "",
                    "pantalla": raw.get("texto") or raw.get("texto_pantalla") or "",
                    "lugar": s["lugar"] or "—", "tipo": s["tipo"] or "—", "camara": s["camara"],
                    "accion": raw.get("accion") or raw.get("ve") or "",
                    "personajes": raw.get("personajes") or ([raw["character"]] if raw.get("character") else []),
                    "sfx": raw.get("sfx") or []})
    return out


def _still(base, n, idx):
    base = Path(base)
    for folder in ("stills", "imagenes"):
        for pat in (f"shot_{n:02d}.png", f"{n:02d}.png") if isinstance(n, int) else ():
            if (base / folder / pat).is_file():
                return base / folder / pat
    pngs = sorted((base / "stills").glob("*.png")) if (base / "stills").is_dir() else []
    return pngs[idx] if idx < len(pngs) else None


def _ref(base, n, ref_dir=None):
    folder = Path(ref_dir) if ref_dir else Path(base) / "ref"
    if isinstance(n, int):
        for name in (f"p{n:02d}.jpg", f"p{n:02d}.png"):
            if (folder / name).is_file():
                return folder / name
    return None


def _wrap(d, text, font, width):
    lines = []
    for para in str(text).split("\n"):
        avg = max(1, int(width / (font.size * 0.52)))
        lines += textwrap.wrap(para, avg) or [""]
    return lines


def _fit(path, box):
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
    im.thumbnail(box)
    return im


def pagina_portada(titulo, resumen, estimado):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", A4, FONDO)
    d = ImageDraw.Draw(img)
    d.text((90, 90), "STORYBOARD", fill=SUAVE, font=contacto.fuente(34))
    d.text((90, 150), titulo, fill=TINTA, font=contacto.fuente(78))
    y = 330
    for k, v in resumen:
        d.text((90, y), k, fill=SUAVE, font=contacto.fuente(30))
        d.text((520, y), str(v), fill=TINTA, font=contacto.fuente(30))
        y += 56
    y += 30
    d.text((90, y), "Estimado de render", fill=SUAVE, font=contacto.fuente(30))
    for line in textwrap.wrap(estimado, 70) or [""]:
        y += 48
        d.text((520, y), line, fill=TINTA, font=contacto.fuente(30))
    return img


def pagina_vinetas(items, base, con_ref, ref_dir, primera):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", A4, FONDO)
    d = ImageDraw.Draw(img)
    cw, ch = A4[0] // 3, A4[1] // 2
    f_h, f_t = contacto.fuente(24), contacto.fuente(17)
    for k, v in enumerate(items):
        x0, y0 = (k % 3) * cw + 14, (k // 3) * ch + 12
        d.rectangle([x0 - 4, y0 - 4, x0 + cw - 24, y0 + ch - 20], outline=(205, 200, 190), width=2)
        st = _still(base, v["n"], primera + k)
        thumb_h = 385
        box = (cw // 2 - 30 if con_ref else cw - 60, thumb_h)
        if st:
            im = _fit(st, box)
            img.paste(im, (x0 + 6, y0 + 36))
        else:
            d.rectangle([x0 + 6, y0 + 36, x0 + 6 + box[0] // 2, y0 + 36 + thumb_h], fill=(225, 225, 225))
            d.text((x0 + 20, y0 + 200), "sin still", fill=SUAVE, font=f_t)
        if con_ref:
            rf = _ref(base, v["n"], ref_dir)
            rx = x0 + cw // 2 - 20
            if rf:
                img.paste(_fit(rf, box), (rx, y0 + 36))
                d.text((rx, y0 + 36 + thumb_h + 2), "original", fill=SUAVE, font=f_t)
            else:
                d.text((rx, y0 + 200), "sin ref", fill=SUAVE, font=f_t)
        d.text((x0 + 6, y0 + 2), f"#{v['n']}  {v['ini']:.1f}-{v['fin']:.1f} s  ({v['fin'] - v['ini']:.1f} s)", fill=TINTA, font=f_h)
        y = y0 + 36 + thumb_h + 22
        meta = f"{v['lugar']} · {v['tipo']} · {v['camara']}"
        rows = [("voz", v["voz"]), ("pantalla", v["pantalla"]), ("", meta), ("acción", v["accion"]),
                ("sfx", ", ".join(map(str, v["sfx"])))]
        for label, text in rows:
            if not text:
                continue
            for j, line in enumerate(_wrap(d, text, f_t, cw - 120)[:2]):
                d.text((x0 + 6, y), (f"{label}: " if label and j == 0 else "") + line, fill=TINTA if label != "" else SUAVE, font=f_t)
                y += 21
    return img


def mosaico_movil(items, base, out):
    """JPG vertical para el móvil: viñetas 9:16 con nº, lugar y voz encima del still."""
    from PIL import Image, ImageDraw
    cols, w, h = 3, 360, 640
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    f, f2 = contacto.fuente(26), contacto.fuente(20)
    for i, v in enumerate(items):
        x, y = (i % cols) * w, (i // cols) * h
        st = _still(base, v["n"], i)
        d.rectangle([x + 4, y + 4, x + w - 5, y + h - 5], fill=(50, 50, 50))
        if st:
            im = _fit(st, (w - 8, h - 8))
            sheet.paste(im, (x + (w - im.width) // 2, y + (h - im.height) // 2))
        d.rectangle([x + 4, y + 4, x + w - 5, y + 40], fill=(0, 0, 0))
        d.text((x + 10, y + 8), f"#{v['n']}  {v['ini']:.1f}s  {v['lugar']}"[:28], fill=(255, 255, 255), font=f)
        if v["voz"]:
            d.rectangle([x + 4, y + h - 74, x + w - 5, y + h - 5], fill=(0, 0, 0))
            for j, line in enumerate(textwrap.wrap(v["voz"], 34)[:2]):
                d.text((x + 10, y + h - 68 + j * 26), line, fill=(255, 235, 120), font=f2)
    sheet.save(out, quality=88)


def construir(base, titulo=None, ref_dir=None):
    """Escribe storyboard.pdf y storyboard.jpg en `base` y devuelve un resumen."""
    base = Path(base)
    items = vinetas(base)
    meta = _leer(base / "meta.json") or {}
    formato = meta.get("formato")
    var = qa_variedad.evaluar(base, formato, escribir=False)
    estimado = "sin estimar (studio.py estimar)"
    est = _leer(base / "estimado.json")
    if est:
        estimado = ", ".join(f"{k}: {v}" for k, v in est.items() if not isinstance(v, (dict, list)))[:300] or estimado
    dur = items[-1]["fin"] - items[0]["ini"] if items else 0
    lugares = len({v["lugar"] for v in items})
    resumen = [("Formato", formato or "—"), ("Duración", f"{dur:.1f} s"), ("Planos", len(items)), ("Lugares", lugares),
               ("qa_variedad", ("PASA" if var["passed"] else "FALLA") + ("" if var["passed"] else " — " + "; ".join(var["errors"][:2])))]
    con_ref = any(_ref(base, v["n"], ref_dir) for v in items)
    paginas = [pagina_portada(titulo or meta.get("titulo") or base.name, resumen, estimado)]
    for i in range(0, len(items), POR_PAGINA):
        paginas.append(pagina_vinetas(items[i:i + POR_PAGINA], base, con_ref, ref_dir, i))
    pdf = base / "storyboard.pdf"
    paginas[0].save(pdf, "PDF", resolution=150, save_all=True, append_images=paginas[1:])
    mosaico_movil(items, base, base / "storyboard.jpg")
    hoja = [{"imagen": _still(base, v["n"], i), "etiqueta": f"{v['lugar']} {v['tipo']}",
             "ok": bool(_still(base, v["n"], i))} for i, v in enumerate(items)]
    contacto.hoja(hoja, base / "contacto.jpg")
    return {"planos": len(items), "paginas": len(paginas), "vinetas": len(items), "con_ref": con_ref,
            "qa_variedad": var["passed"], "pdf": str(pdf), "jpg": str(base / "storyboard.jpg")}
