"""Estimador de tiempo y créditos para todo formato (W08b).

Mismo reparto que el flujo guiado: tiempo de trabajo de Claude (con piso) + tiempo de render en tu equipo (stills,
prueba, arreglos, acabado) + minutos y créditos en la nube. Es una estimación, no una medición: `consumo` compara
lo estimado con lo real al final. Las tarifas por cuadro se calibran con los créditos del plan maestro §5.4 (L40S, 19-dic) y se
pueden sobrescribir con la clave `estimate` del JSON del formato o con `estimar --medicion`.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import json
import math
from pathlib import Path

CREDITOS_HORA_NUBE = 71            # caja L40S, hasta 4 renders a la vez
JOBS_NUBE = 4
# segundos por cuadro en GPU de gama media (EEVEE) o Cycles, a la resolución del formato
SEG_CUADRO = {"low-poly": 1.5, "roblox": 4.0, "cartoon": 6.0, "3d-documental": 14.0, "3d-animado": 20.0,
              "informacional-corte": 38.0, "miniatura": 20.0}
FACTOR_GPU = {"alta": 0.5, "media": 1.0, "baja": 2.0, "ninguna": 15.0}
RONDAS_STILLS = {"calidad": 3, "rapido": 2}


def piso_minutos(segundos):
    """Piso del trabajo de Claude: 180 min desde 45 s; menos, proporcional; nunca menos de 20."""
    return max(20.0, 180.0 * min(float(segundos), 45.0) / 45.0)


def leer_plan(d):
    d = Path(d)
    for name in ("shots.json", "plan.json"):
        f = d / name
        if f.is_file():
            data = json.loads(f.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else data.get("planos") or data.get("shots") or []
    return []


def segundos_de(d, fps, plan):
    cuadros = [int(p["end_frame"]) for p in plan if isinstance(p, dict) and "end_frame" in p]
    if cuadros:
        return max(cuadros) / fps
    f = Path(d) / "words.json"
    if f.is_file():
        words = json.loads(f.read_text(encoding="utf-8"))
        if words:
            return float(words[-1]["end"])
    return None


def estimar(d, formato, segundos=None, modo="calidad", gpu="media", jobs=1, perfil=None):
    """Devuelve un dict con planos, cuadros, minutos locales y en nube, créditos y el piso de trabajo."""
    import registro
    perfil = perfil or registro.get_format(formato)
    fps = perfil["fps"]
    plan = leer_plan(d) if d else []
    seg = segundos or (segundos_de(d, fps, plan) if d else None)
    if not seg:
        lim = perfil.get("plan", {}).get("duration_s") or perfil.get("lint", {}).get("duration_s") or {}
        seg = lim.get("target") or ((lim.get("min", 30) + lim.get("max", 60)) / 2)
    planos = len(plan) or max(1, round(seg / 1.8))
    lugares = len({str(p.get("lugar")) for p in plan if isinstance(p, dict) and p.get("lugar")}) or max(1, round(planos / 6))
    cuadros = max(1, round(seg * fps))
    est = perfil.get("estimate", {})
    spc = est.get("seg_por_cuadro", SEG_CUADRO.get(formato, 3.0)) * FACTOR_GPU.get(gpu, 1.0)
    piso = piso_minutos(seg)
    if modo == "rapido":
        claude = 15 + 0.25 * planos
        stills, fixes = planos * 13 * RONDAS_STILLS["rapido"] / 60 / jobs, 0.0
    else:
        claude = max(piso, 40 + 3.5 * planos + 25 * lugares)
        stills, fixes = planos * 13 * RONDAS_STILLS["calidad"] / 60 / jobs, None
    prueba = cuadros * spc / 60 / jobs
    fixes = 0.4 * prueba if fixes is None else fixes
    acabado = 3 + cuadros / 600
    total = stills + prueba + fixes + acabado
    nube_render = (cuadros * SEG_CUADRO.get(formato, 3.0) * (1 if modo == "rapido" else 1.4) / 60 / JOBS_NUBE
                   + planos * 13 * RONDAS_STILLS[modo] / 60 / JOBS_NUBE)
    nube = nube_render + acabado
    return {"formato": formato, "modo": modo, "pro": perfil.get("kit") == "pro", "segundos": round(seg, 1), "planos": planos, "lugares": lugares,
            "cuadros": cuadros, "gpu": gpu, "jobs": jobs,
            "minutos_claude": round(claude), "piso_minutos": round(piso),
            "minutos_local": {"stills": round(stills, 1), "prueba": round(prueba, 1), "arreglos": round(fixes, 1),
                              "acabado": round(acabado, 1), "total": round(total, 1)},
            "minutos_nube": round(nube, 1), "creditos": math.ceil(nube / 60 * CREDITOS_HORA_NUBE),
            "nota": "Estimación con tarifas medidas el 19-dic; los reintentos y la cola van aparte."}


# Cartoon pro: la película se dibuja en una caja con varias GPU y se cobra la caja entera (arranque, montaje y esperas).
# Cifras de «Tiempo y costo» en formatos/cartoon-pro.md: tests/test_w94_bajos.py falla si dejan de coincidir.
PRO_MEDIDO = {"segundos": 57.4, "creditos": 153}


def _n(x):
    """Número con coma decimal, como se escribe en español (57,4)."""
    return f"{x:g}".replace(".", ",")


def mensaje(e):
    """Texto para el alumno (SKILL.md): trabajo de Claude con piso, render local y nube."""
    cal = e["modo"] == "calidad"
    pro = ["Cartoon pro: sin una GPU potente la película conviene hacerla en la nube (un portátil sirve para stills y "
           "pruebas), y la cifra de créditos de arriba es un mínimo: en un short de "
           f"{_n(PRO_MEDIDO['segundos'])} s, la caja que dibujó la película entera costó {PRO_MEDIDO['creditos']} créditos en total, con el "
           "arranque, el montaje y las esperas. Mira formatos/cartoon-pro.md antes de decidir."] if e.get("pro") else []
    return "\n".join([
        f"Plan: unos {e['planos']} planos y {_n(e['segundos'])} s. Verás dos tiempos distintos.",
        f"**Trabajo de Claude: mínimo {e['piso_minutos']} min, calculo unos {e['minutos_claude']}** (no tiene tope: dura lo que pida la pieza).",
        f"**Render en tu equipo: unos {_n(e['minutos_local']['total'])} min**" +
        (" (cada plano sale en calidad completa para poder revisarlo; solo se repiten los que se corrigen)."
         if cal else " (un solo render por plano, sin revisar los cuadros)."),
        f"En la nube: unos {_n(e['minutos_nube'])} min, alrededor de {e['creditos']} créditos.",
        *pro,
        f"Cálculo para tu tarjeta gráfica ({e['gpu']}); en un equipo nuevo el primer short puede desviarse. "
        "Lo que tardes en contestar se suma aparte."])
