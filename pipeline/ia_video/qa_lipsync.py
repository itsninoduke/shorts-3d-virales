#!/usr/bin/env python3
"""Gate qa_lipsync (video IA): regla de boca/voz.

Regla (con nuestras palabras):
  * Una boca se mueve SOLO dentro de los rangos `talk` de ese personaje (frases citadas cortas).
  * Durante la narración (voz en off) toda cara mantiene la boca quieta.
  * Dentro de un rango talk la boca sigue a la voz: aperturas con desfase <= MAX_LAG_S (~2 cuadros) y la boca se
    cierra en cualquier pausa de la voz mayor de 0,22 s.
  * Un plano con habla lleva la cámara casi quieta (< 1 px por cuadro a 480 px de ancho).
Los rangos talk salen de `words.json` del plano si existe (tiempos por palabra) o, si no, de la envolvente de la voz.
La boca se mide con landmarks de cara (mediapipe FaceLandmarker). Sin mediapipe el gate FALLA con un mensaje claro en vez de
aprobar a ciegas; el modelo de caras se baja solo la primera vez.
"""
import argparse
import hashlib
import http.client
import importlib.util
import json
import math
import os
import subprocess
import sys
import urllib.request
import wave
from pathlib import Path

MODELO = Path.home() / ".cache/face_landmarker.task"
MODELO_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
MODELO_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"

MAX_LAG_S = 0.12           # desfase máximo entre los bordes (abrir/cerrar) de la boca y de la voz
PAUSA_S = 0.22             # la boca debe cerrarse en pausas mayores
MIN_CORR = 0.30            # correlación mínima apertura de boca vs envolvente de voz
MOV_BOCA = 0.012           # desv. típica de la apertura (relativa a la cara) que cuenta como boca en movimiento
ABIERTA = 0.035            # apertura relativa que cuenta como boca abierta
MAX_CAMARA_PX = 1.0        # px por cuadro a 480 px de ancho en un plano con habla
MIN_CARA_FRAC = 0.5        # fracción de cuadros con cara para poder juzgar la boca


# ---------------------------------------------------------------- señales puras (testeables sin mediapipe)
def rangos_talk(envolvente, dt, umbral=None, pausa=PAUSA_S, minimo=0.12):
    """Envolvente de voz -> [(ini, fin)] fusionando huecos <= pausa y descartando ruidos < minimo."""
    if not len(envolvente):
        return []
    peak = max(envolvente)
    thr = umbral if umbral is not None else max(peak * 0.08, 1e-4)
    out, start, last = [], None, None
    for i, v in enumerate(envolvente):
        t = i * dt
        if v >= thr:
            if start is None:
                start = t
            elif t - last > pausa:
                out.append((start, last + dt))
                start = t
            last = t

    if start is not None:
        out.append((start, last + dt))
    return [(a, b) for a, b in out if b - a >= minimo]


def en_rangos(t, rangos, margen=0.0):
    return any(a - margen <= t <= b + margen for a, b in rangos)


def correlacion(a, b):
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((x - mb) ** 2 for x in b)
    if va < 1e-12 or vb < 1e-12:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def mejor_desfase(boca, voz, dt, max_s=0.5):
    """Desfase (s) con mayor correlación; positivo = la boca llega DESPUÉS de la voz."""
    best, best_lag = -2.0, 0.0
    k = int(round(max_s / dt))
    for lag in range(-k, k + 1):
        if lag >= 0:
            c = correlacion(boca[lag:], voz[:len(voz) - lag] if lag else voz)
        else:
            c = correlacion(boca[:lag], voz[-lag:])
        if c > best:
            best, best_lag = c, lag * dt
    return best_lag, best


def rangos_boca(boca, dt, umbral=0.02, hueco=0.2):
    """Tramos donde la boca está abierta (> umbral); une cierres de menos de `hueco` s (consonantes, parpadeo)."""
    out, ini, ult = [], None, None
    for i, x in enumerate(boca):
        t = i * dt
        if x is not None and x > umbral:
            if ini is None:
                ini = t
            elif t - ult > hueco:
                out.append((ini, ult + dt))
                ini = t
            ult = t
    if ini is not None:
        out.append((ini, ult + dt))
    return out


def desfase_bordes(talk, abiertos, margen=0.3):
    """Peor desfase (s, con signo) entre inicio/fin de cada rango talk y los tramos de boca abierta que lo tocan
    (se toma el primer inicio y el último fin de esos tramos). None si algún talk no tiene boca abierta."""
    peor = 0.0
    for a, b in talk:
        tocan = [(x, y) for x, y in abiertos if y > a - margen and x < b + margen]
        if not tocan:
            return None
        for d in (min(x for x, _ in tocan) - a, max(y for _, y in tocan) - b):
            if abs(d) > abs(peor):
                peor = d
    return peor


def suavizar(v, n=5):
    out = []
    for i in range(len(v)):
        w = v[max(0, i - n // 2): i + n // 2 + 1]
        out.append(sum(w) / len(w))
    return out


def desv(v):
    v = [x for x in v if x is not None]
    if len(v) < 3:
        return 0.0
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def evaluar_plano(plano, boca, dt, voz_env, talk, camara_px, vocal=False):
    """boca: apertura relativa por cuadro (None = sin cara). voz_env: envolvente remuestreada al mismo dt.
    talk: rangos del plano donde ESE personaje habla. Devuelve (fallos, medidas)."""
    medidas = {"plano": plano, "talk": [(round(a, 2), round(b, 2)) for a, b in talk]}
    fallos = []
    con_cara = [x for x in boca if x is not None]
    frac = len(con_cara) / max(len(boca), 1)
    medidas["cara"] = round(frac, 2)
    medidas["camara_px"] = round(camara_px, 2)
    dentro = [x if en_rangos(i * dt, talk) else None for i, x in enumerate(boca)]
    fuera = [x if (x is not None and not en_rangos(i * dt, talk, 0.12)) else None for i, x in enumerate(boca)]
    medidas["mov_fuera"] = round(desv(fuera), 4)
    medidas["mov_dentro"] = round(desv(dentro), 4)
    if frac >= MIN_CARA_FRAC and desv(fuera) > MOV_BOCA:
        fallos.append("boca en movimiento fuera de un rango talk (narración con boca viva)")
    if talk:
        if frac < MIN_CARA_FRAC:
            if not vocal:
                fallos.append("hay habla citada pero no se ve la cara hablando")
        else:
            if desv(dentro) <= MOV_BOCA:
                fallos.append("boca quieta dentro de un rango talk (voz sin boca)")
            # Ventana = rango talk +-0,3 s: mide que la boca esté abierta cuando suena y cerrada cuando no.
            # `silabas` (solo informativa): correlación estricta dentro del habla; Seedance no sigue sílaba a sílaba.
            pad = int(0.3 / dt)
            ini = max(int(min(a for a, _ in talk) / dt) - pad, 0)
            fin = min(int(max(b for _, b in talk) / dt) + pad, len(boca))
            seg_b = [x if x is not None else 0.0 for x in boca[ini:fin]]
            seg_v = voz_env[ini:fin]
            i2, f2 = int(min(a for a, _ in talk) / dt), int(max(b for _, b in talk) / dt)
            medidas["silabas"] = round(correlacion(suavizar([x or 0.0 for x in boca[i2:f2]]), suavizar(voz_env[i2:f2])), 2)
            _, corr = mejor_desfase(suavizar(seg_b), suavizar(seg_v), dt, MAX_LAG_S)
            lag = desfase_bordes(talk, rangos_boca(boca, dt))
            medidas["corr"] = round(corr, 2)
            medidas["desfase_s"] = None if lag is None else round(lag, 3)
            if vocal:
                # Risas y sonidos vocales sin palabras: la boca debe moverse DONDE suena, sin exigir fonemas.
                pass
            elif corr < MIN_CORR:
                fallos.append(f"correlación boca-voz baja ({corr:.2f} < {MIN_CORR})")
            if not vocal and lag is not None and abs(lag) > MAX_LAG_S:
                fallos.append(f"desfase boca-voz {lag * 1000:+.0f} ms (> {MAX_LAG_S * 1000:.0f} ms)")
            # pausas > 0,22 s dentro del talk: la boca debe estar cerrada
            for (a1, b1), (a2, b2) in ([] if vocal else zip(talk, talk[1:])):
                if a2 - b1 > PAUSA_S:
                    huecos = [x for i, x in enumerate(boca) if x is not None and b1 + 0.08 <= i * dt <= a2 - 0.04]
                    if huecos and max(huecos) > ABIERTA:
                        fallos.append(f"boca abierta en una pausa de {a2 - b1:.2f} s")
                        break
            if camara_px > MAX_CAMARA_PX:
                fallos.append(f"cámara en movimiento en un plano con habla ({camara_px:.1f} px/cuadro > {MAX_CAMARA_PX})")
    return fallos, medidas


# ---------------------------------------------------------------- medición real (cv2 + mediapipe + ffmpeg)
def envolvente_wav(path, dt):
    with wave.open(str(path), "rb") as w:
        sr, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    import array
    a = array.array({1: "b", 2: "h", 4: "i"}[width], raw)
    mono = [abs(a[i]) for i in range(0, len(a), ch)]
    win = max(int(sr * dt), 1)
    peak = float(2 ** (8 * width - 1))
    return [sum(mono[i:i + win]) / (win * peak) for i in range(0, len(mono), win)]


def wav_de(audio, destino):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-ac", "1", "-ar", "16000", str(destino)], check=True)
    return destino


def medir_video(video, t0, dur, modelo, fps=24):
    """Apertura relativa de la boca y desplazamiento de cámara por cuadro. Requiere mediapipe + cv2 + numpy."""
    import cv2
    import numpy as np
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_buffer=Path(modelo).read_bytes()),  # no depende de la ruta
                                        running_mode=vision.RunningMode.IMAGE, num_faces=3,
                                        min_face_detection_confidence=0.3, min_face_presence_confidence=0.3)
    lm = vision.FaceLandmarker.create_from_options(opts)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():  # sin esto parecería que «no se ve la cara» y se regeneraría el video
        raise SystemExit(f"FALLA qa_lipsync: OpenCV no pudo abrir {video} (mira que exista; en Windows, que la ruta "
                         "no lleve acentos ni ñ)")
    src = cap.get(cv2.CAP_PROP_FPS) or fps
    ini, n = int(round(t0 * src)), int(round(dur * src))
    cap.set(cv2.CAP_PROP_POS_FRAMES, ini)
    boca, shifts, prev = [], [], None
    for _ in range(n):
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (480, int(frame.shape[0] * 480 / frame.shape[1])))
        g = np.float32(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        if prev is not None:
            (dx, dy), _r = cv2.phaseCorrelate(prev, g)
            shifts.append(math.hypot(dx, dy))
        prev = g
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB)))
        best = None
        for face in res.face_landmarks:
            p = face
            h = abs(p[152].y - p[10].y)
            w = abs(p[454].x - p[234].x)
            if h < 0.05 or w < 0.03:       # cara demasiado pequeña para juzgar la boca
                continue
            gap = abs(p[14].y - p[13].y) / h
            if best is None or h > best[1]:
                best = (gap, h)
        boca.append(best[0] if best else None)
    cap.release()
    if not boca:
        raise SystemExit(f"FALLA qa_lipsync: no pude leer ningún cuadro de {video} desde el segundo {t0}")
    cam = sorted(shifts)[int(len(shifts) * 0.9)] if shifts else 0.0
    return boca, 1.0 / src, cam


def remuestrear(env, dt_env, dt, n):
    """Envolvente (paso dt_env) -> n cuadros de paso dt, promediando los tramos para no perder energía."""
    out = []
    for i in range(n):
        a = int(i * dt / dt_env)
        b = max(int((i + 1) * dt / dt_env), a + 1)
        seg = env[a:b] or [0.0]
        out.append(sum(seg) / len(seg))
    return out


def analizar_short(base, modelo, planos_sel=None):
    base = Path(base)
    plan = json.loads((base / "planos.json").read_text(encoding="utf-8"))
    import tempfile
    resultados, fallos_total = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for shot in plan["planos"]:
            if planos_sel and shot["plano"] not in planos_sel:
                continue
            clip = base / shot.get("clip_override", f"clips/{shot['generacion']}.mp4" if shot.get("generacion") else f"clips/{shot['plano']:02d}.mp4")
            ini = shot.get("clip_recorte", shot.get("recorte_inicio", 0))
            boca, dt, cam = medir_video(clip, ini, shot["duracion"], modelo)
            talk, env = [], [0.0] * len(boca)
            tipo = shot.get("voz_tipo", "dialogo")
            dialogos = [d for d in shot.get("dialogos", []) if tipo == "dialogo"]
            if shot.get("voz") and tipo in ("dialogo", "risa") and (dialogos or tipo == "risa"):
                w = wav_de(base / shot["voz"], Path(tmp) / f"v{shot['plano']}.wav")
                e = envolvente_wav(w, 0.02)
                words = base / "words" / f"plano_{shot['plano']:02d}.json"
                if words.is_file():
                    talk = [(x["start"], x["end"]) for x in json.loads(words.read_text(encoding="utf-8"))["words"]]
                    talk = merge_words(talk)
                else:
                    talk = rangos_talk(e, 0.02, pausa=0.6 if tipo == "risa" else PAUSA_S)
                env = remuestrear(e, 0.02, dt, len(boca))
            fallos, med = evaluar_plano(shot["plano"], boca, dt, env, talk, cam, vocal=(tipo == "risa"))
            med["hablante"] = ",".join(d["personaje"] for d in dialogos) or ("risa" if tipo == "risa" else "narrador/nadie")
            med["fallos"] = fallos
            resultados.append(med)
            fallos_total += [f"plano {shot['plano']}: {f}" for f in fallos]
    return resultados, fallos_total


def merge_words(words, pausa=PAUSA_S):
    out = []
    for a, b in sorted(words):
        if out and a - out[-1][1] <= pausa:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def falta_motor():
    """Qué decirle al alumno si no hay con qué medir la boca; None si está todo."""
    if importlib.util.find_spec("mediapipe") and importlib.util.find_spec("cv2"):
        return None
    py = os.environ.get("QA_LIPSYNC_PY")
    if py and Path(py).is_file() and not subprocess.run([py, "-c", "import mediapipe, cv2"], capture_output=True).returncode:
        return None
    return ("falta mediapipe, que mide la boca de los personajes: la fila «mediapipe» de setup/check.py dice cómo instalarlo "
            "(o apunta QA_LIPSYNC_PY a un Python que lo tenga)")


def asegurar_modelo(ruta):
    """El modelo de caras (3,8 MB, de Google): si falta, lo baja y comprueba su huella antes de guardarlo."""
    ruta = Path(ruta)
    if ruta.is_file():
        return ruta
    print(f"Bajando el modelo de caras de mediapipe (3,8 MB) a {ruta}", file=sys.stderr)
    setup = str(Path(__file__).resolve().parents[2] / "setup")
    if setup not in sys.path:
        sys.path.append(setup)
    from descargar_assets import contexto_tls
    try:
        with urllib.request.urlopen(MODELO_URL, timeout=120, context=contexto_tls()) as r:
            datos = r.read()
        if hashlib.sha256(datos).hexdigest() != MODELO_SHA256:
            raise ValueError("llegó incompleto o es otro archivo")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        parcial = ruta.with_name(ruta.name + ".parcial")
        parcial.write_bytes(datos)
        parcial.replace(ruta)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise SystemExit(f"FALLA qa_lipsync: no pude bajar el modelo de caras ({e}). Bájalo con el navegador de {MODELO_URL} "
                         f"y guárdalo como {ruta}")
    return ruta


def reejecutar_con_motor():
    """Si este intérprete no tiene mediapipe, relanza con QA_LIPSYNC_PY (una sola vez: el otro ya no recibe la variable)."""
    try:
        import mediapipe  # noqa: F401
        import cv2  # noqa: F401
        return
    except ImportError:
        py = os.environ.pop("QA_LIPSYNC_PY", "")
        if py and Path(py).is_file():       # sin resolver enlaces: el Python de un entorno virtual apunta al mismo de siempre
            raise SystemExit(subprocess.call([py, *sys.argv]))
        raise SystemExit(f"FALLA qa_lipsync ({sys.executable}): {falta_motor()}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("short", type=Path)
    ap.add_argument("--modelo", default=os.environ.get("QA_LIPSYNC_MODEL", str(MODELO)))
    ap.add_argument("--planos", type=int, nargs="*")
    ap.add_argument("--reporte", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    reejecutar_con_motor()
    asegurar_modelo(args.modelo)
    res, fallos = analizar_short(args.short, args.modelo, set(args.planos) if args.planos else None)
    out = {"passed": not fallos, "fallos": fallos, "planos": res}
    if args.reporte:
        args.reporte.parent.mkdir(parents=True, exist_ok=True)
        args.reporte.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for m in res:
            print(f"plano {m['plano']:>2} {m['hablante']:<14} talk={m['talk']} mov_fuera={m['mov_fuera']} "
                  f"mov_dentro={m['mov_dentro']} corr={m.get('corr','-')} lag={m.get('desfase_s','-')} "
                  f"cam={m['camara_px']} {'OK' if not m['fallos'] else 'FALLA'}")
        print("PASA" if not fallos else "FALLA\n  " + "\n  ".join(fallos))
    return 0 if not fallos else 1


if __name__ == "__main__":
    sys.exit(main())
