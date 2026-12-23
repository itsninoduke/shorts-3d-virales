"""Lint del guion largo del low-poly (W20): tres formatos con bandas medidas (§2.1/§2.2), en español con tuteo.

FALLA bloquea; AVISO se corrige o se justifica. Equivalentes en español de las listas de frases prohibidas.
"""
import math
import re
import statistics

RITMO_PAL_S = 3.58
COLA_S = 0.35

# formato -> bandas. (min, max) normales; "duro" = FALLA fuera.
FORMATOS = {
    "que-pasaria-si": {"dur": (37, 61), "pal": (131, 211), "duro": (100, 250), "frases": (5, 11), "mediana": (15, 28),
                       "maxima": (27, 66), "primera": (17, 32), "tu": (2.9, 12.3), "pero1": (3.5, 21),
                       "pero100": (0.95, 2.7), "chistes": (0, 4)},
    "historia-rara": {"dur": (29, 48), "pal": (108, 185), "duro": (85, 230), "frases": (4, 9), "mediana": (16, 31),
                      "maxima": (25, 44), "primera": (12, 42), "tu": (0, 1.4), "pero1": (2, 28),
                      "pero100": (0.8, 2.2), "chistes": (0, 2)},
    "cuerpo": {"dur": (26, 58), "pal": (92, 184), "duro": (75, 230), "frases": (4, 8), "mediana": (12, 32),
               "maxima": (25, 53), "primera": (9, 36), "tu": (0, 15.6), "pero1": (3.4, 16.6),
               "pero100": (0, 3.5), "chistes": (0, 1)},
}

PROHIBIDAS = [  # muletillas de IA y de shorts genéricos, en español
    "imagina", "imagínate", "¿sabías que", "sabías que", "suscríbete", "dale like", "no olvides", "resulta que",
    "dato curioso", "en realidad", "sin embargo", "básicamente", "en este video", "en este vídeo", "hoy vamos a",
    "hoy te voy a", "te voy a contar", "quédate hasta el final", "antes de empezar", "comparte este", "déjame un comentario",
    "es importante destacar", "cabe destacar", "en conclusión", "para resumir", "en resumen", "sorprendentemente",
    "increíblemente", "alucinante", "te sorprenderá", "no vas a creer", "lo que nadie te cuenta", "el secreto de",
    "sin duda alguna", "a continuación", "como puedes ver", "por si fuera poco", "en pocas palabras", "así es",
    "ahora bien", "es fascinante", "fascinante", "la verdad es que", "vamos a ver", "veamos",
    "mundo de hoy", "hoy en día", "en la actualidad", "no es casualidad", "y eso no es todo", "pero espera",
]
RARAS = ["secreto", "loco", "de repente", "finalmente", "increíble", "brutal", "épico", "tremendo", "terrible", "wow", "impresionante"]
TU = {"tú", "tu", "tus", "te", "ti", "contigo", "tuyo", "tuya", "usted"}
NUM_LETRA = re.compile(r"\b(uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|veinte|treinta|cuarenta|cincuenta|cien|ciento|mil|millón|millones|cero)\b", re.I)


def _palabras(t):
    return re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ'’-]+", t)


def _frases(t):
    return [f.strip() for f in re.split(r"(?<=[.!?…])\s+", t.strip()) if f.strip()]


def medir(texto, dur_s=None):
    texto = "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("#")).strip()
    pal = _palabras(texto)
    fr = _frases(texto)
    n = len(pal)
    dur = dur_s if dur_s else n / RITMO_PAL_S + COLA_S
    lens = [len(_palabras(f)) for f in fr]
    minus = [w.lower() for w in pal]
    pero_idx = [i for i, w in enumerate(minus) if w == "pero"]
    return {"texto": texto, "n": n, "dur": dur, "frases": len(fr), "lens": lens,
            "mediana": statistics.median(lens) if lens else 0, "maxima": max(lens) if lens else 0,
            "primera": lens[0] if lens else 0,
            "tu": 100 * sum(w in TU for w in minus) / n if n else 0,
            "pero": len(pero_idx), "pero100": 100 * len(pero_idx) / n if n else 0,
            "pero1_s": (pero_idx[0] / n * dur) if pero_idx else None,
            "preguntas": texto.count("?"), "comas100": 100 * texto.count(",") / n if n else 0,
            "porque": sum(w in ("porque",) for w in minus), "numeros": len(NUM_LETRA.findall(texto)),
            "cortas8": sum(l < 8 for l in lens), "cortas6": sum(l < 6 for l in lens)}


def lint(texto, formato="que-pasaria-si", dur_s=None):
    if formato not in FORMATOS:
        raise ValueError(f"Formato de guion desconocido: {formato}. Opciones: {', '.join(FORMATOS)}")
    b, m = FORMATOS[formato], medir(texto, dur_s)
    err, av = [], []
    if not b["duro"][0] <= m["n"] <= b["duro"][1]:
        err.append(f"{m['n']} palabras fuera del límite duro {b['duro'][0]}-{b['duro'][1]}")
    elif not b["pal"][0] <= m["n"] <= b["pal"][1]:
        av.append(f"{m['n']} palabras fuera de la banda {b['pal'][0]}-{b['pal'][1]}")
    if not b["dur"][0] <= m["dur"] <= b["dur"][1]:
        av.append(f"Duración {m['dur']:.0f} s fuera de {b['dur'][0]}-{b['dur'][1]} s")
    for k, et in (("frases", "frases"), ("mediana", "mediana de palabras por frase"), ("maxima", "frase más larga"),
                  ("primera", "primera frase (gancho)")):
        if not b[k][0] <= m[k] <= b[k][1]:
            av.append(f"{et}: {m[k]:g} fuera de {b[k][0]}-{b[k][1]}")
    if m["lens"] and m["lens"][-1] < 9:
        av.append("Última frase de menos de 9 palabras")
    if m["cortas8"] >= 3:
        err.append(f"{m['cortas8']} frases de menos de 8 palabras (≥ 3)")
    elif m["cortas8"] == 2:
        av.append("2 frases de menos de 8 palabras")
    if m["cortas6"]:
        av.append(f"{m['cortas6']} frases de menos de 6 palabras")
    if m["preguntas"] > 1:
        err.append(f"{m['preguntas']} preguntas (máximo 1)")
    if formato != "cuerpo" and m["pero"] == 0:
        av.append("Ningún «pero»: es el motor del guion")
    if m["pero"]:
        if not b["pero100"][0] <= m["pero100"] <= b["pero100"][1]:
            av.append(f"«pero» por 100 palabras {m['pero100']:.2f} fuera de {b['pero100'][0]}-{b['pero100'][1]}")
        if m["pero1_s"] is not None and not b["pero1"][0] <= m["pero1_s"] <= b["pero1"][1]:
            av.append(f"Primer «pero» a {m['pero1_s']:.1f} s fuera de {b['pero1'][0]}-{b['pero1'][1]} s")
    if not b["tu"][0] <= m["tu"] <= b["tu"][1]:
        av.append(f"«tú» {m['tu']:.1f} % fuera de {b['tu'][0]}-{b['tu'][1]} %")
    if m["numeros"] > (13 if formato == "cuerpo" else 7):
        av.append("Demasiados números")
    if m["comas100"] < 3:
        av.append("Menos de 3 comas por 100 palabras")
    if m["porque"] > 2:
        av.append("«porque» más de 2 veces")
    bajo = m["texto"].lower()
    for frase in PROHIBIDAS:
        if frase in bajo:
            err.append(f"Frase prohibida: «{frase}»")
    for p in RARAS:
        if re.search(rf"\b{re.escape(p)}\b", bajo):
            av.append(f"Palabra rara: «{p}»")
    if re.search(r"[\[\]()*]", m["texto"]):
        err.append("Etiquetas, corchetes, paréntesis o asteriscos")
    if re.search(r"\d", m["texto"]):
        av.append("Dígitos: escribe los números en letra")
    if re.search(r"[—–;:]", m["texto"]):
        av.append("Símbolos, rayas, dos puntos o punto y coma")
    if re.search(r"\b(vos|sos|tenés|podés|querés|hacé|mirá|vení|decime)\b", bajo):
        err.append("Voseo: usa tuteo")
    return err, av, m


def estimar_planos(dur_s):
    """Planos esperados: ~35 por 55 s (mediana 1,85 s)."""
    return round(dur_s * 35 / 55)
