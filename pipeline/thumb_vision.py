"""Mediciones locales con Pillow. Heurísticas de composición, sin modelos ni servicios.

No reconoce identidades, poses ni el significado de los props. Los rectángulos de
texto incluyen su caja de color; los títulos sin caja usan la unión de los glifos.
"""
from collections import deque

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat


MAX_LABEL_AREA = .22
MIN_WHITE_GLYPH = 230   # mediana de luma de unas letras claras sobre caja de color


def components(mask, min_pixels=8):
    w, h = mask.size
    data = bytearray(mask.tobytes())
    found = []
    for start in range(w*h):
        if not data[start]:
            continue
        data[start] = 0
        queue = deque([start])
        x0 = x1 = start % w
        y0 = y1 = start // w
        count = 0
        while queue:
            index = queue.popleft()
            x, y = index % w, index // w
            count += 1
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
            for nxt in (index-1 if x else -1, index+1 if x+1 < w else -1,
                        index-w if y else -1, index+w if y+1 < h else -1):
                if nxt >= 0 and data[nxt]:
                    data[nxt] = 0
                    queue.append(nxt)
        if count >= min_pixels:
            found.append({"box": [x0, y0, x1+1, y1+1], "pixels": count})
    return found


def mask_for(image, predicate):
    mask = Image.new("L", image.size)
    data = image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()
    mask.putdata([255 if predicate(*pixel) else 0 for pixel in data])
    return mask


def normalized(box, size):
    x0, y0, x1, y1 = box
    w, h = size
    return [x0/w, y0/h, (x1-x0)/w, (y1-y0)/h]


def pixels(box, size):
    x, y, w, h = box
    return [round(x*size[0]), round(y*size[1]), round((x+w)*size[0]), round((y+h)*size[1])]


def median_color(image, mask=None):
    return "#" + "".join(f"{round(v):02X}" for v in ImageStat.Stat(image.convert("RGB"), mask).median)


def auto_crop(image):
    """Busca un lienzo oscuro rectangular 16:9 dentro de un escritorio.

    Conservador: nunca completa partes ocultas y no recorta una escena completa.
    Devuelve píxeles originales; --crop permite corregir la estimación.
    """
    small = image.convert("RGB")
    small.thumbnail((480, 270))
    w, h = small.size
    mask = mask_for(small, lambda r, g, b: max(r, g, b) < 135 and max(r, g, b)-min(r, g, b) < 65)
    candidates = []
    for region in components(mask, 100):
        x0, y0, x1, y1 = region["box"]
        # Las sombras del escritorio pueden conectar el marco al borde de la captura.
        # Buscar los laterales oscuros sostenidos, sin incluir esa conexión estrecha.
        columns = [sum(mask.getpixel((x, y)) > 0 for y in range(y0, y1)) for x in range(x0, x1)]
        sustained = [x+x0 for x, count in enumerate(columns) if count > (y1-y0)*.72]
        if sustained:
            x0, x1 = min(sustained), max(sustained)+1
            rows = [y for y in range(y0, y1) if mask.getpixel((x0, y)) and mask.getpixel((x1-1, y))]
            if rows:
                y0, y1 = min(rows), max(rows)+1
        bw, bh = x1-x0, y1-y0
        area = bw*bh/(w*h)
        if .12 < area < .87 and 1.68 < bw/bh < 1.88 and region["pixels"]/(bw*bh) > .55:
            candidates.append({**region, "box": [x0, y0, x1, y1]})
    if not candidates:
        return [0, 0, image.width, image.height]
    region = max(candidates, key=lambda c: c["pixels"])
    return [round(v*image.size[i % 2]/small.size[i % 2]) for i, v in enumerate(region["box"])]


def crop_image(image, crop=None):
    crop = list(crop) if crop is not None else [0, 0, image.width, image.height]
    if len(crop) != 4 or any(type(v) is not int for v in crop):
        raise ValueError("El recorte requiere cuatro enteros x0 y0 x1 y1")
    x0, y0, x1, y1 = crop
    if not 0 <= x0 < x1 <= image.width or not 0 <= y0 < y1 <= image.height:
        raise ValueError("Recorte fuera de la imagen")
    return image.convert("RGB").crop(crop), crop


def rectangular_bands(mask):
    """Rectángulos con huecos de letras; una cola que toca al sujeto no los fusiona."""
    closed = mask.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11))
    w, h = closed.size
    data = closed.tobytes()
    active, finished = [], []
    for y in range(h):
        runs, x = [], 0
        while x < w:
            if not data[y*w+x]:
                x += 1
                continue
            start = x
            while x < w and data[y*w+x]:
                x += 1
            if x-start >= 24:
                runs.append((start, x))
        following = []
        for x0, x1 in runs:
            match = next((b for b in active if abs(b[0]-x0) <= 2 and abs(b[2]-x1) <= 2), None)
            if match is None:
                following.append([x0, y, x1, y+1])
            else:
                active.remove(match)
                following.append([match[0], match[1], match[2], y+1])
        finished.extend(active)
        active = following
    finished.extend(active)
    return [b for b in finished if b[3]-b[1] >= 10]


def text_regions(image):
    small = image.convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
    w, h = small.size
    predicates = [lambda r, g, b: r > 100 and r > g*1.45 and r > b*1.35,
                  lambda r, g, b: b > 100 and b > r*1.5 and b > g*1.1,
                  lambda r, g, b: min(r, g, b) > 235 and max(r, g, b)-min(r, g, b) < 40,
                  lambda r, g, b: min(r, g, b) > 182 and max(r, g, b)-min(r, g, b) < 40,
                  lambda r, g, b: min(r, g, b) > 145 and max(r, g, b)-min(r, g, b) < 30]
    # Separar una caja roja del personaje rojo al que toca su cola.
    color_masks = []
    palette_image = small.quantize(colors=12)
    palette = palette_image.getpalette()
    for count, index in sorted(palette_image.getcolors(), reverse=True):
        rgb = palette[index*3:index*3+3]
        if count/(w*h) > .004 and max(rgb)-min(rgb) > 85:
            color_masks.append(mask_for(small, lambda r, g, b, c=rgb:
                                        max(abs(v-t) for v, t in zip((r, g, b), c)) < 16))
    regions = []
    # Los grises claros (índices 3 y 4) también los produce el centro del degradado: tope de área.
    masks = [(mask_for(small, predicate), index >= 2, MAX_LABEL_AREA if index >= 3 else .75)
             for index, predicate in enumerate(predicates)]
    masks += [(mask, False, .75) for mask in color_masks]
    for mask, white_box, max_area in masks:
        candidates = rectangular_bands(mask)+[c["box"] for c in components(mask, 60)]
        for rect in sorted(candidates, key=lambda b: (b[2]-b[0])*(b[3]-b[1]), reverse=True):
            x0, y0, x1, y1 = rect
            bw, bh = x1-x0, y1-y0
            area = bw*bh/(w*h)
            # Un rótulo nunca ocupa media pantalla: el centro claro del degradado/viñeta o un panel
            # de color con letras no son texto (medido: 36-65 % de «texto» en miniaturas de escena).
            if not (.004 < area < max_area and 1.35 < bw/bh < 20 and 10 <= bh < h*.8):
                continue
            if ImageStat.Stat(mask.crop(rect)).mean[0]/255 < .40:
                continue
            patch = small.crop((x0+2, y0+2, x1-2, y1-2))
            glyphs = mask_for(patch, (lambda r, g, b: max(r, g, b) < 110) if white_box
                             else (lambda r, g, b: min(r, g, b) > 130 and max(r, g, b)-min(r, g, b) < 45))
            letters = [c for c in components(glyphs, 5)
                       if c["box"][3]-c["box"][1] >= bh*.26]
            if len(letters) < 2:
                continue  # Un rectángulo vacío no es texto.
            # Letras claras sobre color: son blancas de verdad (mediana 255). Manchas gris claro con sombreado
            # (zapatillas, monedas) sobre un suelo que la viñeta y el grano parten en franjas de color no son
            # texto: medido 192-205 contra 255 de un rótulo (W53, «5 bloques de texto» en la miniatura m03).
            if not white_box and ImageStat.Stat(patch.convert("L"), glyphs).median[0] < MIN_WHITE_GLYPH:
                continue
            if area > .10 and (x0 <= 1 or y0 <= 1 or x1 >= w-1 or y1 >= h-1):
                # Panel de color con su título dentro: el texto es la unión de los glifos, no el panel.
                lx0 = min(c["box"][0] for c in letters)+x0+2
                ly0 = min(c["box"][1] for c in letters)+y0+2
                lx1 = max(c["box"][2] for c in letters)+x0+2
                ly1 = max(c["box"][3] for c in letters)+y0+2
                rect = [max(0, lx0-6), max(0, ly0-6), min(w, lx1+6), min(h, ly1+6)]
                bw, bh = rect[2]-rect[0], rect[3]-rect[1]
                area = bw*bh/(w*h)
                if area >= .10 or bw/bh <= 1.35:
                    continue
            duplicates = [r for r in regions if overlap(normalized(rect, small.size), r["bbox"]) > .5]
            if duplicates and max(r["bbox"][2]*r["bbox"][3] for r in duplicates) >= area:
                continue
            for duplicate in duplicates:
                regions.remove(duplicate)
            regions.append({"bbox": normalized(rect, small.size),
                            "background": median_color(patch),
                            "color": "#101010" if white_box else "#FFFFFF", "method": "caja"})
    # Un borde interrumpido por una cola puede producir dos bandas de la misma caja.
    merged = []
    for region in sorted(regions, key=lambda r: r["bbox"][1]):
        x, y, bw, bh = region["bbox"]
        for previous in merged:
            px, py, pw, ph = previous["bbox"]
            same_box = (region["color"] == previous["color"] and region["background"] == previous["background"]
                        and abs(x-px) < .025 and abs(x+bw-px-pw) < .025)
            # Un rótulo cortado por su cola o por una figura sale en trozos apilados: se unen.
            stacked = (min(x+bw, px+pw)-max(x, px) >= .5*min(bw, pw) and 0 <= y-py-ph < .035)
            if (same_box and 0 <= y-py-ph < .035) or stacked:
                previous["bbox"] = [min(x, px), py, max(x+bw, px+pw)-min(x, px), y+bh-py]
                break
        else:
            merged.append(region)
    regions = merged
    # Títulos blancos sin caja: agrupar glifos por altura, fila y separación.
    bright = mask_for(small, lambda r, g, b: min(r, g, b) > 205 and max(r, g, b)-min(r, g, b) < 35)
    draw = ImageDraw.Draw(bright)
    for region in regions:
        draw.rectangle(pixels(region["bbox"], small.size), fill=0)
    letters = [c["box"] for c in components(bright, 7)
               if c["box"][1] < h*.22 and 8 <= c["box"][3]-c["box"][1] < 80
               and 1 <= c["box"][2]-c["box"][0] < 90]
    groups = []
    for b in sorted(letters, key=lambda b: b[0]):
        for group in groups:
            a = group["box"]
            intersection = min(a[3], b[3])-max(a[1], b[1])
            height = min(a[3]-a[1], b[3]-b[1])
            if intersection >= .6*height and 0 <= b[0]-a[2] <= .8*height:
                group["box"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                group["n"] += 1
                break
        else:
            groups.append({"box": b, "n": 1})
    for group in groups:
        b = group["box"]
        if group["n"] >= 2 and b[2]-b[0] > 1.4*(b[3]-b[1]):
            regions.append({"bbox": normalized(b, small.size), "background": None,
                            "color": "#FFFFFF", "method": "glifos"})
    return sorted(regions, key=lambda r: (r["bbox"][1], r["bbox"][0]))


def overlap(a, b):
    x = max(0, min(a[0]+a[2], b[0]+b[2])-max(a[0], b[0]))
    y = max(0, min(a[1]+a[3], b[1]+b[3])-max(a[1], b[1]))
    return x*y/min(a[2]*a[3], b[2]*b[3])


def union_area(regions, size=(640, 360)):
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    for region in regions:
        x0, y0, x1, y1 = pixels(region["bbox"], size)
        draw.rectangle((x0, y0, x1-1, y1-1), fill=255)
    return ImageStat.Stat(mask).mean[0]/255


def subjects(image, regions=()):
    small = image.convert("RGB").resize((480, 270), Image.Resampling.LANCZOS)
    # Las figuras sólidas rojas/azules se separan del fondo gris o de un panel plano.
    masks = [mask_for(small, lambda r, g, b: r > 85 and r > 1.4*g and r > 1.35*b and r-min(g, b) > 60),
             mask_for(small, lambda r, g, b: b > 90 and b > r*1.45 and b > g*1.06 and b-r > 60),
             mask_for(small, lambda r, g, b: min(r, g, b) > 100 and max(r, g, b)-min(r, g, b) < 35)]
    found = []
    for index, mask in enumerate(masks):
        draw = ImageDraw.Draw(mask)
        for region in regions:
            draw.rectangle(pixels(region["bbox"], small.size), fill=0)
        if index < 2:
            # Apertura: quita las colas finas de las etiquetas que unen la caja con la figura.
            mask = mask.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
        mask = mask.filter(ImageFilter.MaxFilter(3))
        for c in components(mask, 30):
            b = c["box"]
            bw, bh = b[2]-b[0], b[3]-b[1]
            if .08 < bh/270 < .96 and .08 < bw/bh < .85 and c["pixels"] < 480*270*.3:
                # Los brillos grises sobre arcilla coloreada no son figuras adicionales.
                if index == 2 and (bh/270 < .18 or bw/bh < .18 or
                                   any(overlap(normalized(b, small.size), f["bbox"]) > .65 for f in found)):
                    continue
                found.append({"bbox": normalized(b, small.size), "color": median_color(small.crop(b), mask.crop(b)),
                              "kind": "figure", "confidence": "estimada"})
    # Contornos grandes también cubren sujetos grises/props; no identifican su semántica.
    edge = ImageChops.difference(small, small.filter(ImageFilter.GaussianBlur(9))).convert("L")
    edge = edge.point(lambda v: 255 if v > 24 else 0)
    draw = ImageDraw.Draw(edge)
    for region in regions:
        x0, y0, x1, y1 = pixels(region["bbox"], small.size)
        draw.rectangle((x0-22, y0-22, x1+22, y1+22), fill=0)
    edge = edge.filter(ImageFilter.MaxFilter(7))
    contours = []
    for c in components(edge, 120):
        b = c["box"]
        bw, bh = b[2]-b[0], b[3]-b[1]
        if bh > 20 and bw > 10 and bw < 460 and bh < 260:
            contours.append({"bbox": normalized(b, small.size), "kind": "contorno",
                             "confidence": "estimada"})
    return found, contours


def panel_colors(image):
    small = image.convert("RGB").resize((240, 135))
    for count in (3, 2):
        colors, good = [], True
        for i in range(count):
            # Franja superior, antes de los títulos; exige colores planos distintos.
            patch = small.crop((round(i*240/count)+3, 1, round((i+1)*240/count)-3, 7))
            stat = ImageStat.Stat(patch)
            good &= max(stat.stddev) < 15
            colors.append(tuple(round(v) for v in stat.median))
        good &= all(sum(abs(a-b) for a, b in zip(colors[i], colors[i+1])) > 80 for i in range(count-1))
        # Las columnas se separan con un borde duro; un degradado suave (viñeta) no es un panel.
        for i in range(1, count):
            x = round(i*240/count)
            left = ImageStat.Stat(small.crop((x-3, 1, x-1, 7))).mean
            right = ImageStat.Stat(small.crop((x+1, 1, x+3, 7))).mean
            good &= sum(abs(a-b) for a, b in zip(left, right)) > 60
        if good:
            return ["#"+"".join(f"{v:02X}" for v in c) for c in colors]
    return []


def corner_luma(image, fraction=.08):
    """Luma media (0-1) de las cuatro esquinas: una viñeta casi negra la hunde."""
    gray = image.convert("L")
    w, h = gray.size
    cw, ch = max(1, round(w*fraction)), max(1, round(h*fraction))
    boxes = [(0, 0, cw, ch), (w-cw, 0, w, ch), (0, h-ch, cw, h), (w-cw, h-ch, w, h)]
    return sum(ImageStat.Stat(gray.crop(b)).mean[0] for b in boxes)/len(boxes)/255


def center_luma(image):
    gray = image.convert("L")
    w, h = gray.size
    return ImageStat.Stat(gray.crop((round(w*.3), round(h*.3), round(w*.7), round(h*.7)))).mean[0]/255


def measure(image):
    image = image.convert("RGB")
    labels = text_regions(image)
    figures, contours = subjects(image, labels)
    height = max((s["bbox"][3] for s in figures+contours), default=0)
    return {"luma_std": ImageStat.Stat(image.convert("L")).stddev[0]/255,
            "text_area": union_area(labels), "text_blocks": len(labels), "labels": labels,
            "subject_height": height, "figures": figures, "contours": contours,
            "corner_luma": corner_luma(image), "center_luma": center_luma(image), "panels": len(panel_colors(image)),
            "method": "Pillow: cajas con glifos, títulos blancos y componentes de primer plano"}
