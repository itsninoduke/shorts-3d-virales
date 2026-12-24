#!/usr/bin/env python3
"""Plan de miniatura desde una instrucción en lenguaje natural + lo que se ve en la referencia (W24).

La «visión» la pone quien mira la imagen (tu Claude): escribe un JSON de observaciones
`[{"nombre": "hacker", "tipo": "persona|prop|etiqueta", "bbox": [x, y, w, h], "color": "#D22726", ...}]`
y esta herramienta lo cruza con la instrucción. Sin observaciones usa las medidas locales de thumb_vision
(figuras y rótulos por color y contorno) y repartos por defecto. Nada sale del equipo.

También: referencia desde prompt (G6), imagen→3D con estimado y SIN disparar (G5) y preset documental (G18).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

COLORES = {"rojo": "#D22726", "azul": "#1D75E6", "verde": "#2E9E5B", "amarillo": "#F1ED4D", "naranja": "#F28C28",
           "morado": "#7A4FD0", "rosa": "#E58AA2", "blanco": "#F2F2F2", "negro": "#1A1A1D", "gris": "#9A9A9A"}
PERSONAS = {"hacker": {"capucha": True, "sexo": "m"}, "ladron": {"capucha": True, "sexo": "m"},
            "hombre": {"sexo": "m"}, "mujer": {"sexo": "f", "pelo": "largo"}, "niño": {"sexo": "m", "edad": "nino", "altura": 1.0},
            "niña": {"sexo": "f", "edad": "nino", "altura": 1.0, "pelo": "largo"}, "anciano": {"sexo": "m", "pelo": "canoso"},
            "bebé": {"edad": "bebe", "altura": .62}, "persona": {"sexo": "m"}, "fumón": {"sexo": "m", "pelo": "corto"},
            "fumon": {"sexo": "m", "pelo": "corto"}, "agente": {"sexo": "m"}, "testigo": {"sexo": "m"}}
PROPS = {"celular": "celular", "teléfono": "celular", "telefono": "celular", "móvil": "celular", "movil": "celular",
         "paquete": "paquete", "envío": "paquete", "cajero": "cajero", "atm": "cajero", "maletín": "maletin", "maletin": "maletin", "billetes": "billetes",
         "dinero": "billetes", "carrito": "carrito", "cochecito": "carrito", "monedas": "monedas", "cartón": "carton",
         "carton": "carton"}
ALTOS = ("cajero", "carrito", "celular")          # se ajustan por alto; el resto, por ancho
MALETIN = r"\bmalet[ií]n(?:\s+(?:abierto|negro|grande|viejo|est[aá]|y|lleno|cargado|repleto))*\s+"
CONTENIDO = (("vacio", MALETIN + r"vac[ií]o\b"),        # lo que se dice del maletín, no de lo que tiene al lado
             ("pistolas", MALETIN + r"(?:de|con|que (?:lleva|trae|tiene))\s+(?:\w+\s+){0,2}(?:pistolas?|armas?)\b"),
             ("pistolas", r"\b(?:pistolas?|armas?)\s+(?:dentro\s+de|en)\s+(?:un|el|su)\s+malet[ií]n\b"))
MODOS = {"holograma": "holograma", "translúcido": "holograma", "translucido": "holograma", "arcilla": "arcilla",
         "realista": "real", "texturado": "real"}
SLOTS = {1: [[.34, .24, .16, .66]], 2: [[.22, .24, .13, .66], [.62, .24, .13, .66]],
         3: [[.14, .26, .12, .62], [.42, .26, .12, .62], [.70, .26, .12, .62]]}


def _norm(t):
    return t.lower()


def entender(instruccion):
    """Extrae personas, props, etiquetas, modo, fondo y paneles de una instrucción en español."""
    sin_citas = re.sub(r"[«\"“][^»\"”]{1,40}[»\"”]", " ", instruccion)
    low = _norm(sin_citas)
    etiquetas = re.findall(r"[«\"“]([^»\"”]{1,40})[»\"”]", instruccion)
    etiquetas += [m for m in re.findall(r"\b([A-ZÁÉÍÓÚÑ]{3,})\b", sin_citas) if m not in etiquetas]
    personas, props = [], []
    for m in re.finditer(r"([\wáéíóúñ]+)", low):
        w = m.group(1)
        if w in PERSONAS:
            ventana = low[max(0, m.start()-18):m.end()+22]
            color = next((hx for n, hx in COLORES.items() if n in ventana), None)
            personas.append({"palabra": w, "color": color, "pos": m.start()})
        elif w in PROPS and PROPS[w] not in [p["kind"] for p in props]:
            props.append({"kind": PROPS[w], "pos": m.start()})
            contenido = next((c for c, patron in CONTENIDO if re.search(patron, low)), None) if PROPS[w] == "maletin" else None
            if contenido:
                props[-1]["contenido"] = contenido
    modo = next((v for k, v in MODOS.items() if k in low), "arcilla")
    paneles = re.search(r"(\d)\s*paneles", low)
    fondo = "concreto" if re.search(r"sala|habitaci[oó]n|esquina", low) else "radial"
    return {"personas": personas, "props": props, "etiquetas": etiquetas[:3], "modo": modo,
            "fondo": fondo, "paneles": int(paneles.group(1)) if paneles else 0}


def plan_desde_instruccion(instruccion, observaciones=None, referencia=None):
    from pipeline.thumb_plan import default_plan, validate_plan
    ent = entender(instruccion)
    if ent["paneles"]:
        plan = default_plan(ent["paneles"])
        for panel, e in zip(plan["panels"], ent["etiquetas"]):
            panel["title"] = e
        validate_plan(plan)
        return plan
    plan = default_plan(0)
    obs = observaciones or []
    obs_personas = [o for o in obs if o.get("tipo") == "persona"]
    obs_props = [o for o in obs if o.get("tipo") == "prop"]
    obs_et = [o for o in obs if o.get("tipo") == "etiqueta"]
    if not obs and referencia:
        from PIL import Image
        from pipeline import thumb_vision
        with Image.open(referencia) as im:
            med = thumb_vision.measure(im.convert("RGB"))
        obs_personas = [{"bbox": f["bbox"], "color": f["color"]} for f in sorted(med["figures"], key=lambda f: f["bbox"][0])]
        obs_et = [{"bbox": r["bbox"], "background": r["background"], "color": r["color"]} for r in med["labels"][:3]]
    n = max(len(ent["personas"]), 1)
    slots = SLOTS.get(min(n, 3), SLOTS[3])
    plan["figures"] = []
    for i, p in enumerate(ent["personas"][:3]):
        base = PERSONAS[p["palabra"]]
        o = obs_personas[i] if i < len(obs_personas) else {}
        bbox = o.get("bbox") or slots[i % len(slots)]
        color = p["color"] or o.get("color") or ("#D22726" if i == 0 else "#1D75E6")
        spec = {"modo": o.get("modo", ent["modo"]), **{k: v for k, v in base.items()}}
        spec.setdefault("altura", 1.78)
        plan["figures"].append({"id": f"{p['palabra']}_{i+1}", "model": "humano", "color": color,
                                "pose": o.get("pose", "relajado"), "rotation": o.get("rotation", 30*(i-n//2)),
                                "bbox": bbox, "spec": spec})
    plan["props"] = []
    for i, p in enumerate(ent["props"][:3]):
        o = obs_props[i] if i < len(obs_props) else {}
        defecto = [.56, .22, .22, .53] if p["kind"] in ALTOS else [.34, .62, .30, .30]
        plan["props"].append({"id": p["kind"], "kind": p["kind"], "rotation": o.get("rotation", 0),
                              "bbox": o.get("bbox") or defecto, **({"fit": "w"} if p["kind"] not in ALTOS else {}),
                              **({"contenido": p["contenido"]} if "contenido" in p else {})})
    plan["labels"] = []
    for i, texto in enumerate(ent["etiquetas"][:3]):
        o = obs_et[i] if i < len(obs_et) else {}
        bbox = o.get("bbox") or [.06+.5*i, .12, .25, .12]
        fondo = o.get("background") or ("#D60D0F" if i == 0 else "#E9E6E8")
        claro = sum(int(fondo[j:j+2], 16) for j in (1, 3, 5)) > 540
        plan["labels"].append({"text": texto, "bbox": bbox, "background": fondo,
                               "color": "#111111" if claro else "#FFFFFF",
                               "target": [bbox[0]+bbox[2]/2, min(.95, bbox[1]+bbox[3]+.12)], "estilo": "pico"})
    if ent["fondo"] == "concreto":
        plan["background"] = {"type": "concreto", "oscuro": "#1B2325", "claro": "#2F3B3E", "pared": "#0B1212"}
        plan["luz"] = {"tipo": "foco_cenital"}
        plan["camera"] = {"type": "persp", "lens": 40, "location": [-5.6, -5.6, 8.2], "target": [0, 0, .5]}
    else:
        plan["background"] = {"type": "radial", "center": "#B8BCCD", "edge": "#0D0E12", "lift": False}
        plan["camera"] = {"type": "persp", "lens": 52, "location": [5.2, -9.0, 7.2], "target": [0, 0, .8]}
    plan["font"] = "recursos/fonts/Archivo-Black-400.ttf"
    plan["instruccion"] = instruccion
    validate_plan(plan)
    return plan


# --- G6: referencia desde prompt (no genera nada: prepara el encargo y su estimado) ---
CREDITOS_IMAGEN_REF = {"nano-banana": 1.0, "gpt-image": 4.0, "soul": 2.0}  # orientativo; confirma con estimate_image_cost


def referencia_desde_prompt(prompt, modelo="nano-banana"):
    """Devuelve el encargo para generar la referencia 16:9 y su estimado. NO llama a ningún servicio."""
    if modelo not in CREDITOS_IMAGEN_REF:
        raise ValueError("modelo desconocido: "+", ".join(CREDITOS_IMAGEN_REF))
    texto = (f"Miniatura 3D de YouTube 16:9, vista en picado, personas y objetos con volumen sobre fondo limpio, "
             f"sin texto ni marcas: {prompt}")
    return {"prompt": texto, "aspect": "16:9", "modelo": modelo, "creditos_estimados": CREDITOS_IMAGEN_REF[modelo],
            "dispara": False, "nota": "Confirma el estimado con el alumno y con estimate_image_cost antes de generar."}


# --- G5: imagen -> 3D opcional, solo con estimado ---
CREDITOS_3D = {"estimado_por_modelo": 8.0, "unidad": "créditos Higgsfield por figura (orientativo)"}


def imagen_a_3d_estimado(imagenes):
    """Estimado de convertir figuras sueltas en modelos 3D. NO dispara nada: el alumno debe aprobar el gasto."""
    n = len(imagenes)
    return {"figuras": n, "creditos_estimados": round(n*CREDITOS_3D["estimado_por_modelo"], 1),
            "dispara": False, "requiere": "aprobación explícita del gasto y estimate real del proveedor",
            "alternativa_gratis": "malla humana CC0 (MakeHuman) incluida: setup/descargar_miniatura.py humano"}


# --- G18: preset documental ---
def aplicar_preset(plan, nombre):
    presets = json.loads((ROOT/"recursos/miniatura_presets.json").read_text(encoding="utf-8"))
    if nombre not in presets:
        raise ValueError("preset desconocido: "+", ".join(presets))
    p = presets[nombre]
    plan = json.loads(json.dumps(plan))
    plan["background"] = p["background"]
    plan["luz"] = p["luz"]
    plan["font"] = p["font"]
    plan["preset"] = nombre
    for et in plan.get("labels", []):
        et["background"], et["color"] = p["etiqueta"]["background"], p["etiqueta"]["color"]
    return plan
