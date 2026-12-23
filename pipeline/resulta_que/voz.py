"""Voz con Fish (2 tomas, sin acelerar), pausas apretadas, palabras con tiempo y tarjetas."""
import difflib
import wave
from pathlib import Path

import numpy as np

from .comun import (COLA, DIANA_S, TARJETA_MAX, TARJETA_MIN, TOLERANCIA_TARJETA, correr, escribir, leer, norm,
                    normalizar, sin_etiquetas)
from . import guion as G

SR = 44100
PAUSA = {"?": 0.30, ".": 0.22, "!": 0.22, "…": 0.22, ",": 0.12, ";": 0.12, ":": 0.12}
PAUSA_RESTO, SILENCIO_MIN, COLA_PALABRA, ARRANQUE = 0.05, 0.10, 0.06, 0.02
CADENA = "highpass=f=80,acompressor=threshold=-20dB:ratio=2:attack=5:release=80:makeup=1.41"


def muestras(path):
    r = correr(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", SR, "-"])
    return np.frombuffer(r.stdout, np.float32).copy()


def guardar_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def alinear(script_tokens, whisper_words, total):
    """Un tiempo por palabra del guion; lo que whisper no casa se reparte por largo entre vecinos."""
    a = [norm(t) for t in script_tokens]
    b = [norm(w["word"]) for w in whisper_words]
    t = [None] * len(a)
    for i, j, n in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks():
        for k in range(n):
            t[i + k] = [whisper_words[j + k]["start"], whisper_words[j + k]["end"]]
    i = 0
    while i < len(a):
        if t[i] is not None:
            i += 1
            continue
        j = i
        while j < len(a) and t[j] is None:
            j += 1
        ini = t[i - 1][1] if i else (whisper_words[0]["start"] if whisper_words else 0.0)
        fin = t[j][0] if j < len(a) else (whisper_words[-1]["end"] if whisper_words else total)
        if fin - ini < 0.08 * (j - i):                 # sin hueco: se comparte el tramo de la palabra anterior
            if i:
                ini = (t[i - 1][0] + t[i - 1][1]) / 2
                t[i - 1][1] = ini
            fin = max(fin, ini + 0.08 * (j - i))
        pesos = [len(a[k]) + 1 for k in range(i, j)]
        cursor = ini
        for k, p in zip(range(i, j), pesos):
            paso = (fin - ini) * p / sum(pesos)
            t[k] = [cursor, cursor + paso]
            cursor += paso
        i = j
    return [{"w": w, "s": round(s, 3), "e": round(e, 3)} for w, (s, e) in zip(script_tokens, t)]


def apretar(x, palabras):
    """Acorta todo silencio > 0,10 s según la puntuación. Nunca corta dentro de una palabra."""
    v = int(SR * 0.01)
    n = len(x) // v
    rms = np.sqrt(np.mean(x[:n * v].reshape(n, v) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    pico = db.max()
    voz = np.flatnonzero(db > pico - 40)
    inicio = max(0.0, voz[0] * 0.01 - ARRANQUE) if len(voz) else 0.0
    mudo = db < pico - 24
    for p in palabras:                                    # protege la cola de cada palabra
        s, e = p["s"] + 0.01, p["e"] + COLA_PALABRA
        mudo[int(s / 0.01):int(e / 0.01) + 1] = False
    cortes = [(0.0, inicio)] if inicio > 0 else []
    i = 0
    while i < n:
        if not mudo[i]:
            i += 1
            continue
        j = i
        while j < n and mudo[j]:
            j += 1
        a, b = i * 0.01, j * 0.01
        i = j
        if a <= inicio or b - a <= SILENCIO_MIN:
            continue
        antes = [p for p in palabras if p["s"] < a]
        objetivo = PAUSA.get(antes[-1]["w"].rstrip("\"'»)")[-1:], PAUSA_RESTO) if antes else PAUSA_RESTO
        quitar = (b - a) - objetivo
        if quitar > 0.01:
            m = (a + b) / 2
            cortes.append((m - quitar / 2, m + quitar / 2))
    partes, cursor = [], 0.0
    for a, b in cortes:
        partes.append(x[int(cursor * SR):int(a * SR)].copy())
        cursor = b
    partes.append(x[int(cursor * SR):].copy())
    f = int(SR * 0.004)
    for p in partes:
        if len(p) > 2 * f:
            p[:f] *= np.linspace(0, 1, f)
            p[-f:] *= np.linspace(1, 0, f)

    def mapa(t):
        return max(0.0, t - sum(max(0.0, min(t, b) - a) for a, b in cortes))

    nuevas = [{"w": p["w"], "s": round(mapa(p["s"]), 3), "e": round(mapa(p["e"]), 3)} for p in palabras]
    y = np.concatenate(partes)
    fin = min(len(y), int((nuevas[-1]["e"] + 0.15) * SR))
    y = y[:fin]
    for i in range(1, len(nuevas)):                       # dos palabras empiezan a >= 0,12 s
        nuevas[i]["s"] = max(nuevas[i]["s"], round(nuevas[i - 1]["s"] + 0.12, 3))
        nuevas[i]["e"] = max(nuevas[i]["e"], nuevas[i]["s"] + 0.05)
    return y, nuevas


def tokens_protegidos(palabras, guion):
    """Índices i tales que no se puede cortar entre la palabra i-1 y la i (cifra hablada del mapa)."""
    n = [norm(p["w"]) for p in palabras]
    protegidos = set()
    for hablada, _ in guion.get("mapa_cifras", []):
        h = [norm(w) for w in hablada.split()]
        for i in range(len(n) - len(h) + 1):
            if n[i:i + len(h)] == h:
                protegidos.update(range(i + 1, i + len(h)))
    return protegidos


def tarjetas(palabras, guion, total_voz):
    """Una tarjeta por cláusula; las de más de 2,4 s se parten en dos (comparten candidatos)."""
    idx, out = 0, []
    for c, cl in enumerate(guion["clausulas"], 1):
        n = len(cl["texto"].split())
        out.append({"clausula": c, "i0": idx, "i1": idx + n})
        idx += n
    if idx != len(palabras):
        raise ValueError(f"las cláusulas suman {idx} palabras y la voz {len(palabras)}")
    fin = round(total_voz + COLA, 3)

    def t0(i):
        return 0.0 if i == 0 else (palabras[i]["s"] if i < len(palabras) else fin)

    protegidos = tokens_protegidos(palabras, guion)
    cola = list(out)
    final = []
    while cola:
        t = cola.pop(0)
        a, b = t0(t["i0"]), t0(t["i1"])
        if b - a > TARJETA_MAX + TOLERANCIA_TARJETA:
            posibles = [i for i in range(t["i0"] + 1, t["i1"]) if i not in protegidos
                        and t0(i) - a >= TARJETA_MIN and b - t0(i) >= TARJETA_MIN]
            if posibles:
                i = min(posibles, key=lambda k: abs(t0(k) - (a + b) / 2))
                cola[:0] = [dict(t, i1=i), dict(t, i0=i)]
                continue
        final.append(t)
    return [{"n": n, "clausula": t["clausula"], "i0": t["i0"], "i1": t["i1"],
             "t0": round(t0(t["i0"]), 3), "t1": round(t0(t["i1"]), 3),
             "texto": " ".join(p["w"] for p in palabras[t["i0"]:t["i1"]])} for n, t in enumerate(final, 1)]


def transcribir(wav):
    import cut_voice_es
    return cut_voice_es.transcribe(Path(wav), "small", "es")


def generar(base, tomas=2, propia=None):
    base = Path(base)
    guion = leer(base / "guion.json")
    diana = float(guion.get("diana_s", DIANA_S))
    (base / "tomas").mkdir(exist_ok=True)
    crudos = []
    if propia:
        crudos = [Path(propia)]
    else:
        import fish_tts
        cfg = fish_tts.load_config()
        falta = fish_tts.faltan_datos(cfg)
        if falta:
            raise ValueError("; ".join(falta))
        for k in range(1, tomas + 1):
            out = base / "tomas" / f"toma{k}.wav"
            if not out.is_file():                         # no se vuelve a pagar una toma que ya existe
                fish_tts.fish_tts(guion["texto"], cfg["fish_voice_id"], out, cfg["fish_api_base"],
                                  cfg.get("fish_model", ""), 1.0)
            crudos.append(out)
    res = []
    for k, crudo in enumerate(crudos, 1):
        x = muestras(crudo)
        palabras = alinear(G.say(guion).split(), transcribir(crudo), len(x) / SR)
        y, palabras = apretar(x, palabras)
        dur = len(y) / SR
        res.append((abs(dur + COLA - diana), k, y, palabras, dur))
        print(f"toma {k}: {dur + COLA:.1f} s (diana {diana:g})")
    _, k, y, palabras, dur = min(res, key=lambda r: r[0])
    tmp = base / "tomas" / "apretada.wav"
    guardar_wav(tmp, y)
    normalizar(tmp, base / "voz.wav", target=-17, tp=-1.5, lra=2, antes=CADENA, extra=("-ar", SR, "-ac", "1"))
    escribir(base / "palabras.json", palabras)
    escribir(base / "words.json", [{"word": p["w"], "start": p["s"], "end": p["e"]} for p in palabras])
    limpio = G.say(guion)
    sil = sum(G.silabas(w) for w in limpio.split())
    pausas = G.estimar_s(limpio, 1e9)
    ritmo = sil / max(1e-3, dur - pausas)
    escribir(base / "ritmo.json", {"silabas_por_s": round(ritmo, 2), "toma": k, "voz_s": round(dur, 2),
                                  "palabras_por_min": round(60 * len(palabras) / dur)})
    ts = tarjetas(palabras, guion, dur)
    escribir(base / "tarjetas.json", ts)
    largas = [t["n"] for t in ts if t["t1"] - t["t0"] > TARJETA_MAX + TOLERANCIA_TARJETA]
    print(f"elegida toma {k}: voz {dur:.2f} s, video {dur + COLA:.2f} s, {len(ts)} tarjetas, ritmo {ritmo:.2f} síl/s")
    if largas:
        print(f"AVISO: tarjetas de más de {TARJETA_MAX} s que no se pudieron partir: {largas} (reparte palabras)")
    if abs(dur + COLA - diana) > 3:
        print("AVISO: a más de 3 s de la diana: corrige el guion y haz UNA toma más (borra tomas/)")
    return ts
