#!/usr/bin/env python3
"""Etapas de la miniatura 3D, verificación visual, recolor sin reconstruir y estado.json (W24).

- Etapas: arcilla gris -> color/material sin texto -> final con texto. Salidas: <slug>_arcilla.png,
  <slug>_color.png y <slug>_2K.png (2560x1440).
- Verificación: una caja verde con el nombre de cada objeto del plan (con check si cae dentro del cuadro y
  coincide con la caja pedida, ±5 %) y una cortinilla 50 % referencia | nuestra.
- Recolor: cambia SOLO el color de un objeto en el plan y devuelve la diferencia; el render se rehace sin
  tocar nada más.
- estado.json: qué etapas existen, cuándo y con qué plan, para retomar una miniatura a medias.
"""
import copy
import hashlib
import json
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageStat

ETAPAS = ("arcilla", "color", "final")
SATURACION_ARCILLA_MAX = .05  # en las del original mide 0,010-0,015
TOLERANCIA_CAJA = .05


def slug_de(plan, directory):
    return plan.get("slug") or Path(directory).name


def nombre_etapa(slug, etapa):
    return f"{slug}_2K.png" if etapa == "final" else f"{slug}_{etapa}.png"


def plan_sha(plan_path):
    return hashlib.sha256(Path(plan_path).read_bytes()).hexdigest()[:12]


def leer_estado(directory):
    p = Path(directory)/"estado.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"version": 1, "etapas": {}}


def escribir_estado(directory, **cambios):
    estado = leer_estado(directory)
    for k, v in cambios.items():
        if k == "etapa":
            nombre, datos = v
            estado.setdefault("etapas", {})[nombre] = datos
        else:
            estado[k] = v
    estado["actualizado"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (Path(directory)/"estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return estado


def saturacion_media(image):
    hsv = image.convert("RGB").resize((320, 180)).convert("HSV")
    return ImageStat.Stat(hsv.getchannel("S")).mean[0]/255


def dhash(image, n=16):
    g = image.convert("L").resize((n+1, n))
    px = list(g.getdata())
    bits = 0
    for y in range(n):
        for x in range(n):
            bits = (bits << 1) | (px[y*(n+1)+x] > px[y*(n+1)+x+1])
    return bits


def distancia(a, b):
    return bin(a ^ b).count("1")


def producir(directory, plan_path, blender="blender", etapas=ETAPAS, escala=1.0, muestras=0, preview=False):
    """Renderiza las etapas pedidas en orden. Devuelve {etapa: gate}. Para al primer fallo de la final."""
    from pipeline import thumbnail
    directory = Path(directory)
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    slug = slug_de(plan, directory)
    extra = []
    if escala != 1.0:
        extra += ["--escala", str(escala)]
    if muestras:
        extra += ["--muestras", str(muestras)]
    resultados = {}
    sha = plan_sha(plan_path)
    for etapa in etapas:
        salida = directory/nombre_etapa(slug, etapa)
        gate = thumbnail.render_thumbnail(plan_path, salida, blender, preview, etapa, extra)
        if etapa == "arcilla":
            with Image.open(salida) as im:
                sat = saturacion_media(im)
            gate["saturacion_media"] = round(sat, 4)
            if sat >= SATURACION_ARCILLA_MAX:
                gate.setdefault("reasons", []).append(f"arcilla con color: saturación {sat:.3f}")
                gate["passed"], gate["status"] = False, "FALLA"
        resultados[etapa] = gate
        escribir_estado(directory, slug=slug, plan_sha=sha, etapa=(etapa, {
            "archivo": salida.name, "estado": gate["status"], "hora": time.strftime("%H:%M:%S"),
            "plan_sha": sha, "escala": escala}))
    return resultados


def componer_desde_renders(directory, plan_path, renders):
    """Arma las etapas desde renders de Blender ya hechos (p. ej. en la caja GPU).

    renders = {"arcilla": carpeta_con_scene_XX.png, "color": carpeta}. La final = color + texto.
    Escribe <slug>_arcilla.png, <slug>_color.png, <slug>_2K.png (+ .qa.json y .cajas.json) y estado.json."""
    from pipeline import thumbnail, qa_thumb
    directory = Path(directory)
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    slug = slug_de(plan, directory)
    sha = plan_sha(plan_path)
    out = {}
    for etapa, carpeta in renders.items():
        carpeta = Path(carpeta)
        manifest = json.loads((carpeta/"render_manifest.json").read_text(encoding="utf-8"))
        canvas = Image.new("RGB", tuple(manifest["size"]))
        x = 0
        for nombre in manifest["images"]:
            with Image.open(carpeta/nombre) as raw:
                canvas.paste(raw.convert("RGB"), (x, 0))
                x += raw.width
        if plan.get("post") and etapa != "arcilla":
            canvas = thumbnail.postproceso(canvas, plan["post"])
        destinos = [(etapa, canvas)]
        if etapa == "color":
            destinos.append(("final", thumbnail.overlay_labels(canvas, plan, Path(plan_path).parent)))
        for nombre_etapa_, img in destinos:
            salida = directory/nombre_etapa(slug, nombre_etapa_)
            img.save(salida)
            if nombre_etapa_ == "final":
                gate = {"gate": "qa_thumb", "etapa": "final", **qa_thumb.check_image(img)}
            elif nombre_etapa_ == "arcilla":
                sat = saturacion_media(img)
                gate = {"gate": "arcilla", "etapa": "arcilla", "saturacion_media": round(sat, 4),
                        "passed": sat < SATURACION_ARCILLA_MAX, "status": "PASA" if sat < SATURACION_ARCILLA_MAX else "FALLA",
                        "reasons": [] if sat < SATURACION_ARCILLA_MAX else [f"saturación {sat:.3f}"]}
            else:
                gate = {"gate": "color", "etapa": "color", "passed": True, "status": "PASA", "reasons": []}
            salida.with_suffix(".qa.json").write_text(json.dumps(gate, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
            if manifest.get("cajas"):
                salida.with_suffix(".cajas.json").write_text(json.dumps(manifest["cajas"], indent=1), encoding="utf-8")
            escribir_estado(directory, slug=slug, plan_sha=sha, etapa=(nombre_etapa_, {
                "archivo": salida.name, "estado": gate["status"], "hora": time.strftime("%H:%M:%S"), "plan_sha": sha,
                "origen": "render externo"}))
            out[nombre_etapa_] = gate
    return out


def cajas_globales(plan, cajas_json):
    """Convierte las cajas por escena (columna) a cuadro completo [izquierda, arriba, ancho, alto]."""
    paneles = plan["variant"] == "paneles"
    n = len(plan["panels"]) if paneles else 1
    out = {}
    for i, (escena, objetos) in enumerate(sorted(cajas_json.items())):
        for oid, (x, y, w, h) in objetos.items():
            out[oid] = [(i+x)/n, y, w/n, h] if paneles else [x, y, w, h]
    return out


def cajas_del_plan(plan):
    paneles = plan["variant"] == "paneles"
    n = len(plan["panels"]) if paneles else 1
    out = {}
    grupos = plan["panels"] if paneles else [plan]
    for i, g in enumerate(grupos):
        for item in g.get("figures", [])+g.get("props", []):
            x, y, w, h = item["bbox"]
            out[item["id"]] = [(i+x)/n, y, w/n, h] if paneles else [x, y, w, h]
    return out


def verificar_cajas(imagen, plan, cajas_json, salida):
    """Dibuja la caja verde de cada objeto con su nombre; marca ✓ si cae en el cuadro y a ±5 % de la pedida."""
    plan_cajas = cajas_del_plan(plan)
    reales = cajas_globales(plan, cajas_json)
    img = Image.open(imagen).convert("RGB")
    W, H = img.size
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(str(Path(__file__).resolve().parents[1]/"recursos/fonts/Inter-700.ttf"), max(14, H//55))
    except OSError:
        font = ImageFont.load_default()
    filas = []
    for oid, (x, y, w, h) in reales.items():
        pedido = plan_cajas.get(oid)
        dentro = x >= -.005 and y >= -.005 and x+w <= 1.005 and y+h <= 1.005
        if pedido:
            dx = max(abs(x-pedido[0]), abs(x+w-pedido[0]-pedido[2]))
            dy = max(abs(y-pedido[1]), abs(y+h-pedido[1]-pedido[3]))
            ok_pos = dx <= TOLERANCIA_CAJA and dy <= TOLERANCIA_CAJA
        else:
            dx = dy = None
            ok_pos = True
        ok = dentro and ok_pos
        filas.append({"id": oid, "caja": [round(v, 4) for v in (x, y, w, h)], "pedida": pedido, "dentro": dentro,
                      "desvio": [None if dx is None else round(dx, 4), None if dy is None else round(dy, 4)], "ok": ok})
        box = (x*W, y*H, (x+w)*W, (y+h)*H)
        d.rectangle(box, outline=(30, 220, 70), width=max(3, W//640))
        marca = "OK" if ok else "FUERA"
        d.text((box[0]+6, box[1]+4), f"{oid} {marca}", font=font, fill=(30, 255, 90) if ok else (255, 70, 60),
               stroke_width=2, stroke_fill=(0, 0, 0))
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    img.save(salida)
    return {"salida": str(salida), "ok": all(f["ok"] for f in filas), "objetos": filas}


def cortinilla(referencia, render, salida, posicion=.5):
    """Mitad izquierda la referencia, mitad derecha nuestra; línea divisoria y etiquetas."""
    mia = Image.open(render).convert("RGB")
    W, H = mia.size
    ref = Image.open(referencia).convert("RGB")
    ref = ref.resize((W, round(ref.height*W/ref.width)))
    if ref.height < H:
        ref = ref.resize((round(ref.width*H/ref.height), H))
    ref = ref.crop(((ref.width-W)//2, (ref.height-H)//2, (ref.width-W)//2+W, (ref.height-H)//2+H))
    corte = round(W*posicion)
    out = mia.copy()
    out.paste(ref.crop((0, 0, corte, H)), (0, 0))
    d = ImageDraw.Draw(out)
    d.rectangle((corte-2, 0, corte+2, H), fill=(255, 255, 255))
    try:
        font = ImageFont.truetype(str(Path(__file__).resolve().parents[1]/"recursos/fonts/Inter-700.ttf"), max(16, H//38))
    except OSError:
        font = ImageFont.load_default()
    d.text((16, H-H//14), "REFERENCIA", font=font, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((corte+16, H-H//14), "NUESTRA", font=font, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    out.save(salida)
    return {"salida": str(salida), "dhash_distancia": distancia(dhash(ref), dhash(mia))}


def _buscar(plan, oid):
    grupos = plan["panels"] if plan["variant"] == "paneles" else [plan]
    for g in grupos:
        for item in g.get("figures", []):
            if item["id"] == oid:
                return item
    raise ValueError(f"No existe la figura {oid!r} en el plan (solo se recolorean figuras)")


def recolor(plan_path, objeto, color, salida=None):
    """Cambia SOLO el color del objeto. Devuelve {cambios: [{ruta, antes, despues}], plan: ruta}."""
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError("Color inválido: usa #RRGGBB")
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    nuevo = copy.deepcopy(plan)
    item = _buscar(nuevo, objeto)
    modo = item.get("spec", {}).get("modo", "real")
    if item.get("model") == "humano" and modo == "real":
        raise ValueError("En modo real el color son varias prendas; recolorea con spec.torso/piernas en el plan")
    item["color"] = color.upper()
    cambios = diff(plan, nuevo)
    destino = Path(salida) if salida else Path(plan_path)
    destino.write_text(json.dumps(nuevo, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return {"cambios": cambios, "plan": str(destino)}


def diff(a, b, ruta=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a)|set(b)):
            out += diff(a.get(k), b.get(k), f"{ruta}.{k}" if ruta else k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += diff(x, y, f"{ruta}[{i}]")
    elif a != b:
        out.append({"ruta": ruta, "antes": a, "despues": b})
    return out
