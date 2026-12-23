"""Lint del guion (antes de gastar voz) y estimación de duración por sílabas."""
import re

from .comun import DIANA_S, norm, sin_etiquetas, leer

SILABAS_POR_S = 6.6          # voz Fish en español sin acelerar, pausas ya apretadas (ritmo.json manda si existe)
PAUSAS = {".": 0.22, "!": 0.22, "?": 0.30, ",": 0.12, ";": 0.12, ":": 0.12}
VOSEO = r"\b(vos|sos|tenés|podés|querés|sabés|hacés|mirá|andá|fijate|escribí|seguime|comentá)\b"
CTA = r"\b(suscr[ií]b|s[ií]gueme|comenta|dale like|link|enlace|gu[aá]rdalo|comp[aá]rtelo)"
MULETILLAS = r"\b(supuestamente|aproximadamente|seg[uú]n)\b"


def silabas(palabra):
    p = norm(palabra)
    if p.isdigit():
        return 2 * len(p)
    return max(1, len(re.findall(r"[aeiou]+", p.replace("y", "i"))))


def estimar_s(texto, ritmo=SILABAS_POR_S):
    limpio = sin_etiquetas(texto)
    palabras = limpio.split()
    pausas = sum(PAUSAS.get(w[-1], 0.0) for w in palabras[:-1])
    return sum(silabas(w) for w in palabras) / ritmo + pausas


def frases(texto):
    return [f for f in re.split(r"(?<=[.!?])\s+", sin_etiquetas(texto)) if f.strip()]


def revisar(guion, ritmo=SILABAS_POR_S):
    """(fallos, avisos, info)."""
    fallos, avisos = [], []
    texto = guion.get("texto", "")
    limpio = sin_etiquetas(texto)
    clausulas = guion.get("clausulas", [])
    if not limpio.lower().startswith("resulta que"):
        fallos.append("el guion tiene que empezar con «Resulta que…»")
    if not 20 <= len(clausulas) <= 23:
        fallos.append(f"{len(clausulas)} cláusulas: tienen que ser 20-23 (una por tarjeta)")
    for i, c in enumerate(clausulas, 1):
        n = len(c.get("texto", "").split())
        if not 2 <= n <= 8:
            fallos.append(f"cláusula {i}: {n} palabras (2-8)")
        mostrar = c.get("mostrar", "").lower()
        if not mostrar:
            fallos.append(f"cláusula {i}: falta «mostrar»")
        if re.search(r"\b(tabla|maqueta|p[aá]gina de datos)\b", mostrar):
            fallos.append(f"cláusula {i}: «mostrar» pide tabla o maqueta; pide material real")
    unidas = " ".join(c.get("texto", "").strip() for c in clausulas)
    if unidas.split() != limpio.split():
        fallos.append("las cláusulas unidas no son exactamente el texto hablado (sin etiquetas)")
    fr = frases(texto)
    if fr:
        gancho, final = fr[0], fr[-1]
        if not 9 <= len(gancho.split()) <= 18:
            fallos.append(f"gancho de {len(gancho.split())} palabras (9-18)")
        if "?" in gancho or "?" in final:
            fallos.append("ni el gancho ni el final pueden ser pregunta")
        if any(len(f.split()) < 7 for f in fr):
            avisos.append("hay frases de menos de 7 palabras (solo vale si es una cita real)")
    if re.search(CTA, limpio, re.I):
        fallos.append("sin CTA")
    if re.search(VOSEO, limpio, re.I):
        fallos.append("voseo: usa tuteo")
    if re.search(MULETILLAS, limpio, re.I):
        fallos.append("sin muletillas de rumor (supuestamente, aproximadamente, según)")
    cifras = len(guion.get("mapa_cifras", [])) + len(re.findall(r"\d+(?:[.,]\d+)?", limpio))
    if cifras > 4:
        fallos.append(f"{cifras} cifras (máximo 4)")
    bajo = " ".join(norm(w) for w in limpio.split())
    for hablada, _ in guion.get("mapa_cifras", []):
        if " ".join(norm(w) for w in hablada.split()) not in bajo:
            fallos.append(f"mapa_cifras: «{hablada}» no está en el texto")
    graficos = [i for i, c in enumerate(clausulas) if c.get("grafico")]
    if len(graficos) > 2 or any(b - a == 1 for a, b in zip(graficos, graficos[1:])):
        fallos.append("máximo 2 gráficos y nunca seguidos")
    memes = sum(bool(c.get("meme")) for c in clausulas)
    if not 2 <= memes <= 4:
        fallos.append(f"{memes} reacciones: marca 2-4 cláusulas con «meme»")
    material = sum(len(m.get("material", [])) for m in guion.get("momentos", []))
    if material < 8:
        fallos.append(f"puerta de material: {material} visuales reales (mínimo 8); busca más o cambia de tema")
    diana = float(guion.get("diana_s", DIANA_S))
    est = estimar_s(texto, ritmo)
    if abs(est - diana) > 1.0:
        por_palabra = est / max(1, len(limpio.split()))
        n = max(1, round(abs(est - diana) / por_palabra))
        fallos.append(f"duración estimada {est:.1f} s (diana {diana:g}): {'quita' if est > diana else 'pon'} ~{n} palabras")
    return fallos, avisos, {"palabras": len(limpio.split()), "estimado_s": round(est, 1),
                            "clausulas": len(clausulas), "cifras": cifras, "material": material}


def ritmo_de(base):
    return leer(base / "ritmo.json", {}).get("silabas_por_s", SILABAS_POR_S)


def say(guion):
    return sin_etiquetas(guion["texto"])
