#!/usr/bin/env python3
"""Plan editable desde referencia, render Blender y etiquetas Pillow para miniaturas."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.thumb_plan import default_plan, text_blocks, validate_plan, lift_edge
from pipeline import thumb_vision as vision, qa_thumb


def analyze_reference(path, crop=None):
    with Image.open(path) as original:
        original_size = list(original.size)
        image, bounds = vision.crop_image(original, crop if crop is not None else vision.auto_crop(original))
    metrics = vision.measure(image)
    colors = vision.panel_colors(image)
    plan = default_plan(len(colors))
    quantized = image.resize((160, 90)).quantize(colors=6)
    palette = quantized.getpalette()
    dominant = [{"color": "#"+"".join(f"{v:02X}" for v in palette[i*3:i*3+3]),
                 "fraction": count/(160*90)} for count, i in sorted(quantized.getcolors(), reverse=True)]
    if colors:
        for index, (panel, color) in enumerate(zip(plan["panels"], colors)):
            panel["color"] = color
            panel["figures"] = []
            panel["title"] = f"PANEL {index+1}"
            for i, figure in enumerate(metrics["figures"]):
                x, y, fw, fh = figure["bbox"]
                if int((x+fw/2)*len(colors)) == index:
                    left, right = max(0, x*len(colors)-index), min(1, (x+fw)*len(colors)-index)
                    panel["figures"].append({"id": f"figura_{i+1}", "model": "lowpoly", "color": figure["color"],
                                             "pose": "mirando", "rotation": 0, "bbox": [left, y, right-left, fh]})
    else:
        w, h = image.size
        plan["background"] = {"type": "radial",
            "center": vision.median_color(image.crop((int(w*.05), int(h*.45), int(w*.25), int(h*.75)))),
            "edge": lift_edge(vision.median_color(image.crop((0, 0, max(1, w//10), max(1, h//10)))))}
        if ImageStat.Stat(image.resize((80, 45))).stddev[0] < 12:
            plan["background"] = {"type": "flat", "color": vision.median_color(image)}
        detected = metrics["figures"]
        if detected:
            plan["figures"] = [{"id": f"figura_{i+1}", "model": "lowpoly", "color": r["color"],
                                "pose": "mirando", "rotation": 0, "bbox": r["bbox"]}
                               for i, r in enumerate(detected)]
        else:
            plan["figures"] = []
        # No se adivina si un contorno es un cajero, un maletín u otro objeto.
        plan["props"] = []
        labels = metrics["labels"][:3]
        if labels:
            plan["labels"] = [{"text": f"TEXTO {i+1}", "bbox": r["bbox"],
                               "background": r["background"], "color": r["color"],
                               "target": [min(.98, r["bbox"][0]+r["bbox"][2]/2),
                                          min(.98, r["bbox"][1]+r["bbox"][3]+.12)]}
                              for i, r in enumerate(labels)]
        else:
            plan["labels"] = []
    plan["reference"] = {"path": str(Path(path).resolve()), "original_size": original_size,
                         "crop": bounds, "dominant_colors": dominant, "measurements": metrics,
                         "figure_count_estimate": len(metrics["figures"]), "needs_review": True}
    plan["notes"] = [
        "Estimación local por color y contornos. Revisa número de figuras, cajas y fondo.",
        "TEXTO N es un marcador: escribe el texto de la referencia; no se realiza OCR.",
        "Revisa las poses y añade los props. No se deduce su identidad desde píxeles.",
        "Si hay escritorio, comprueba reference.crop o repite con --crop X0 Y0 X1 Y1.",
        "Una zona tapada de la referencia no se puede recuperar.",
    ]
    return plan


def font_path(plan, base):
    value = Path(plan.get("font", "recursos/fonts/Anton-400.ttf"))
    candidates = [value] if value.is_absolute() else [base/value, ROOT/value]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise ValueError("Falta la fuente del plan. Usa recursos/fonts/Anton-400.ttf o una sans condensada bold OFL")


def _fit_font(draw, face, text, width, height, max_w=.87, max_h=.76):
    size = max(8, height)
    while size >= 8:
        font = ImageFont.truetype(str(face), size)
        bounds = draw.textbbox((0, 0), text, font=font)
        tw, th = bounds[2]-bounds[0], bounds[3]-bounds[1]
        if tw <= width*max_w and th <= height*max_h:
            return font, bounds, tw, th
        size -= 1
    raise ValueError(f"El texto no cabe en su caja: {text}")


def _oscurecer(hex_color, k=.72):
    r, g, b = (int(hex_color[i:i+2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % (round(r*k), round(g*k), round(b*k))


def _etiqueta(draw, bbox, size, block):
    x0, y0, x1, y1 = vision.pixels(bbox, size)
    width, height = x1-x0, y1-y0
    fill = block["background"]
    estilo = block.get("estilo", "pico")
    if "target" in block and estilo == "pico":
        tx, ty = (block["target"][i]*size[i] for i in range(2))
        cx, cy = (x0+x1)/2, (y0+y1)/2
        tail = min(width, height)*.12  # cola compacta: apunta al objetivo sin tapar la escena
        if abs(tx-cx)/width > abs(ty-cy)/height:
            edge = x1 if tx > cx else x0
            reach = edge+(tx-edge)*.0
            tip = (edge+(tail*2.2 if tx > cx else -tail*2.2), min(max(ty, y0+tail*1.5), y1-tail*1.5))
            points = [(edge, tip[1]-tail), (edge, tip[1]+tail), tip]
        else:
            edge = y1 if ty > cy else y0
            tipx = min(max(tx, x0+tail*2), x1-tail*2)
            tip = (tipx, edge+(tail*2.4 if ty > cy else -tail*2.4))
            points = [(tipx-tail, edge), (tipx+tail, edge), tip]
        draw.polygon(points, fill=fill)
    draw.rectangle((x0, y0, x1-1, y1-1), fill=fill)
    if estilo == "cinta":
        fold = _oscurecer(fill)
        d = height*.34
        draw.polygon([(x1-1, y0+height*.58), (x1-1+d*.5, y1-1), (x1-1, y1-1)], fill=fold)
    return x0, y0, x1, y1, width, height


def overlay_labels(image, plan, base=ROOT):
    """Texto vectorial rasterizado al tamaño de salida. Etiquetas compactas (pico o cinta) y,
    en la variante de paneles, títulos SIN caja con sombra suave."""
    result = image.convert("RGB").copy()
    draw = ImageDraw.Draw(result)
    face = font_path(plan, Path(base))
    paneles = plan["variant"] == "paneles"
    if paneles:
        titulo_face = font_path({"font": plan.get("font_titulos", plan.get("font"))}, Path(base))
        sombra = Image.new("L", result.size, 0)
        sdraw = ImageDraw.Draw(sombra)
        mem = []
        for block in text_blocks(plan):
            x0, y0, x1, y1 = vision.pixels(block["bbox"], result.size)
            width, height = x1-x0, y1-y0
            text = block["text"]
            font, bounds, tw, th = _fit_font(sdraw, titulo_face, text, width, height, .92, .8)
            pos = ((x0+x1-tw)/2-bounds[0], (y0+y1-th)/2-bounds[1])
            sdraw.text((pos[0]+height*.03, pos[1]+height*.07), text, font=font, fill=255)
            mem.append((pos, text, font, block["color"]))
        blur = sombra.filter(ImageFilter.GaussianBlur(max(3, result.size[1]//150)))
        negro = Image.new("RGB", result.size, (0, 0, 0))
        result.paste(negro, (0, 0), blur.point(lambda v: int(v*.38)))
        draw = ImageDraw.Draw(result)
        for pos, text, font, col in mem:
            draw.text(pos, text, font=font, fill=col)
        return result
    for block in text_blocks(plan):
        fill = block.get("background")
        if fill:
            x0, y0, x1, y1, width, height = _etiqueta(draw, block["bbox"], result.size, block)
        else:
            x0, y0, x1, y1 = vision.pixels(block["bbox"], result.size)
            width, height = x1-x0, y1-y0
        text = block["text"].upper()
        font, bounds, tw, th = _fit_font(draw, face, text, width, height)
        draw.text(((x0+x1-tw)/2-bounds[0], (y0+y1-th)/2-bounds[1]), text, font=font, fill=block["color"])
    return result


def postproceso(image, post=None, semilla=71):
    """Viñeta suave + grano fino sobre el render (antes de las etiquetas, que quedan nítidas).

    post = {"vineta": 0-1 (oscurece las esquinas), "grano": desviación en niveles de 8 bits, "techo": luz máxima del render (p. ej. 228), "vineta_radio": 0.6-1.2}."""
    post = post or {}
    import numpy as np
    arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    t = float(post.get("techo", 0))
    if 0 < t < 255:   # compresión de altas luces (rodilla en 200): las zonas blancas del render no compiten con el texto
        k = 200.0
        arr = np.where(arr > k, k+(arr-k)*(t-k)/(255-k), arr)
    v = float(post.get("vineta", 0))
    if v > 0:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((xx-w/2)/(w/2))**2+((yy-h/2)/(h/2))**2)/1.414
        r = float(post.get("vineta_radio", .85))
        m = 1-v*np.clip((d-.35*r)/(1-.35*r), 0, 1)**2.0
        arr *= m[..., None]
    g = float(post.get("grano", 0))
    if g > 0:
        rng = np.random.default_rng(semilla)
        fino = rng.normal(0, g, (h, w, 1)).astype(np.float32)
        grueso = np.asarray(Image.fromarray(rng.normal(128, 40, (h//2, w//2)).clip(0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.float32)[..., None]
        arr += fino+(grueso-128)/40*g*.35
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def prepare_plan(directory, reference=None, explicit_plan=None, panel_count=0, crop=None, regenerate=False):
    target = Path(explicit_plan).resolve() if explicit_plan else directory/"thumb_plan.json"
    if explicit_plan and (reference or panel_count or regenerate):
        raise ValueError("--plan carga un plan; no lo combines con --ref, --paneles o --regenerar-plan")
    if target.exists() and not regenerate:
        # Nunca perder los cambios manuales por repetir el comando con --ref.
        saved = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or saved.get("version") != 1:
            raise ValueError("thumb_plan.json debe ser un objeto con version: 1")
        return target, saved, False
    if explicit_plan:
        raise ValueError(f"No existe el plan: {target}")
    if crop is not None and reference is None:
        raise ValueError("--crop requiere --ref")
    if reference and panel_count:
        raise ValueError("Elige --ref o --paneles; puedes modificar la variante en el plan después")
    plan = analyze_reference(reference, crop) if reference else default_plan(panel_count)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(plan, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return target, plan, True


def render_blender(plan_path, work, executable, preview=False, etapa="final", extra=()):
    """Corre kit_thumb.py en Blender y devuelve (lienzo PIL, manifiesto) con las columnas ya unidas."""
    cmd = [executable, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
           "-P", str(ROOT/"blender/kit_thumb.py"), "--", "--plan", str(plan_path), "--out", str(work),
           "--etapa", etapa, *map(str, extra)]
    if preview:
        cmd.append("--preview")
    subprocess.run(cmd, check=True)
    manifest = json.loads((Path(work)/"render_manifest.json").read_text(encoding="utf-8"))
    canvas = Image.new("RGB", tuple(manifest["size"]))
    x = 0
    for name in manifest["images"]:
        with Image.open(Path(work)/name) as raw:
            canvas.paste(raw.convert("RGB"), (x, 0))
            x += raw.width
    if x != canvas.width:
        raise ValueError("Los renders no cubren el ancho de la miniatura")
    return canvas, manifest


def render_thumbnail(plan_path, output, blender="blender", preview=False, etapa="final", extra=()):
    plan_path, output = Path(plan_path).resolve(), Path(output).resolve()
    plan = validate_plan(json.loads(plan_path.read_text(encoding="utf-8")))
    font_path(plan, plan_path.parent)  # Falla antes de gastar tiempo en Blender.
    from pipeline.render import find_blender
    executable = find_blender(blender)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".thumb-render-", dir=output.parent) as tmp:
        work = Path(tmp)
        canvas, manifest = render_blender(plan_path, work, executable, preview, etapa, extra)
        # arcilla y color van sin etiquetas (como en el proceso del original); solo la final lleva texto
        canvas = postproceso(canvas, plan.get("post")) if plan.get("post") and etapa != "arcilla" else canvas
        final = overlay_labels(canvas, plan, plan_path.parent) if etapa == "final" else canvas
        final.save(work/"thumbnail.png")
        report = qa_thumb.check_image(final) if etapa == "final" else {"passed": True, "status": "PASA", "reasons": [], "checks": [], "metrics": {}}
        os.replace(work/"thumbnail.png", output)
        (output.with_suffix(".cajas.json")).write_text(json.dumps(manifest.get("cajas", {}), indent=1), encoding="utf-8")
    gate = {"gate": "qa_thumb", "output": str(output), "preview": preview, "etapa": etapa, **report}
    output.with_suffix(".qa.json").write_text(json.dumps(gate, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return gate


def _flujo_etapas(directory, path, plan, args, executable):
    """Camino W24: etapas, verificación visual y recolor. Devuelve el código de salida."""
    from pipeline import thumb_etapas as E
    if args.recolor:
        res = E.recolor(path, args.recolor[0], args.recolor[1])
        print(f"Recolor {args.recolor[0]} -> {args.recolor[1]}: {len(res['cambios'])} cambio(s) en el plan")
        for c in res["cambios"]:
            print(f"  {c['ruta']}: {c['antes']} -> {c['despues']}")
        plan = json.loads(Path(path).read_text(encoding="utf-8"))
    etapas = tuple(args.etapas.split(",")) if args.etapas else (("final",) if args.recolor else E.ETAPAS)
    bad = [e for e in etapas if e not in E.ETAPAS]
    if bad:
        raise ValueError("etapas válidas: arcilla, color, final")
    resultados = E.producir(directory, path, args.blender, etapas, args.escala, args.muestras, args.preview)
    slug = E.slug_de(plan, directory)
    rc = 0
    for etapa, gate in resultados.items():
        print(f"{etapa}: {gate['status']} — {E.nombre_etapa(slug, etapa)}")
        for reason in gate.get("reasons", []):
            print("  "+reason)
        rc = rc or (0 if gate["passed"] else 1)
    if args.verificar or args.cortinilla:
        render = directory/E.nombre_etapa(slug, "final" if "final" in resultados else list(resultados)[-1])
        cajas_path = render.with_suffix(".cajas.json")
        if args.verificar and cajas_path.exists():
            v = E.verificar_cajas(render, plan, json.loads(cajas_path.read_text(encoding="utf-8")), directory/f"{slug}_cajas.png")
            print("cajas verdes:", "OK" if v["ok"] else "HAY OBJETOS FUERA", "—", v["salida"])
            (directory/f"{slug}_cajas.json").write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
            rc = rc or (0 if v["ok"] else 1)
        if args.cortinilla:
            c = E.cortinilla(args.cortinilla, render, directory/f"{slug}_cortinilla.png")
            print(f"cortinilla: {c['salida']} (dHash contra la referencia: {c['dhash_distancia']})")
    return rc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--ref", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--paneles", type=int, choices=[2, 3], default=0)
    parser.add_argument("--crop", type=int, nargs=4)
    parser.add_argument("--regenerar-plan", action="store_true")
    parser.add_argument("--solo-plan", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--instruccion", help="Describe la miniatura en lenguaje natural")
    parser.add_argument("--observaciones", type=Path, help="JSON con lo que ves en la referencia (tipo, bbox, color)")
    parser.add_argument("--preset", choices=["documental"], help="Estilo prefijado (documental)")
    parser.add_argument("--etapas", help="arcilla,color,final (por defecto, las tres)")
    parser.add_argument("--escala", type=float, default=1.0, help="Resolución relativa (pruebas)")
    parser.add_argument("--muestras", type=int, default=0)
    parser.add_argument("--verificar", action="store_true", help="Cajas verdes con el nombre de cada objeto")
    parser.add_argument("--cortinilla", type=Path, help="Imagen de referencia para la cortinilla 50/50")
    parser.add_argument("--recolor", nargs=2, metavar=("OBJETO", "COLOR"), help="Cambia solo el color de una figura")
    parser.add_argument("--referencia-prompt", help="Prepara el encargo de una referencia desde un texto (no gasta)")
    parser.add_argument("--imagen-3d", nargs="+", help="Estimado de convertir imágenes en modelos 3D (no gasta)")
    args = parser.parse_args(argv)
    try:
        directory = args.directory.resolve()
        if not directory.is_dir():
            raise ValueError(f"No existe la carpeta: {directory}")
        if args.referencia_prompt:
            from pipeline import thumb_instruccion
            print(json.dumps(thumb_instruccion.referencia_desde_prompt(args.referencia_prompt), ensure_ascii=False, indent=2))
            return 0
        if args.imagen_3d:
            from pipeline import thumb_instruccion
            print(json.dumps(thumb_instruccion.imagen_a_3d_estimado(args.imagen_3d), ensure_ascii=False, indent=2))
            return 0
        if args.instruccion:
            from pipeline import thumb_instruccion
            target = directory/"thumb_plan.json"
            if target.exists() and not args.regenerar_plan:
                raise ValueError("Ya hay thumb_plan.json; usa --regenerar-plan para reemplazarlo")
            obs = json.loads(args.observaciones.read_text(encoding="utf-8")) if args.observaciones else None
            plan = thumb_instruccion.plan_desde_instruccion(args.instruccion, obs, args.ref)
            if args.preset:
                plan = thumb_instruccion.aplicar_preset(plan, args.preset)
            target.write_text(json.dumps(plan, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
            args.regenerar_plan = False
        path, plan, created = prepare_plan(directory, None if args.instruccion else args.ref, args.plan, args.paneles,
                                           args.crop, args.regenerar_plan)
        if args.preset and not args.instruccion:
            from pipeline import thumb_instruccion
            plan = thumb_instruccion.aplicar_preset(plan, args.preset)
            Path(path).write_text(json.dumps(plan, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print(f"Plan {'creado' if created or args.instruccion else 'conservado'}: {path}")
        if plan.get("reference", {}).get("needs_review"):
            print("Estimación de referencia: revisa textos, props, figuras y recorte en el plan.")
        if args.solo_plan:
            return 0
        if args.etapas or args.verificar or args.cortinilla or args.recolor:
            from pipeline.render import find_blender
            return _flujo_etapas(directory, path, plan, args, find_blender(args.blender))
        output = directory/("thumbnail_preview.png" if args.preview else "thumbnail.png")
        result = render_thumbnail(path, output, args.blender, args.preview)
        print(result["status"]+f" — {output}")
        for reason in result["reasons"]:
            print("  "+reason)
        return 0 if result["passed"] else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print(f"FALLA — {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
