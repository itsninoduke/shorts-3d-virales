#!/usr/bin/env python3
"""Mezcla del cartoon pro: voz al centro, bajo propio por debajo y efectos por capas en el cuadro exacto.

    python3 pipeline/mezcla_pro.py <carpeta del short> [--banco carpeta] [--plan sonido_pro.json]

Lee `voz.wav`, `words.json` y `sonido_pro.json`. Escribe `mix.wav`, `mix_stems/{voice,music}.wav`,
`mix_stems/sfx/*.wav`, `sfx_hits.json` y `mezcla.json` (niveles). `qa_audio.py` mide ese mismo juego.

Un efecto del plan:
    {"t": 3.78, "nombre": "choque_arbol", "cat": "impacto", "x": 0.55, "dist": "cerca", "espacio": "abierto",
     "heroe": true, "db": 0, "capas": [{"s": "choque", "semilla": 3}, {"f": "metal.wav", "golpe": 0.16, "g": -4}]}
`s` = receta de `toon/foley.py`; `f` = archivo del banco con el segundo de su golpe; `g` dB respecto a la primera capa;
`d` retraso; `st` semitonos; `k` parámetros de la receta; `corta` segundos después del golpe; `antes` segundos que se oyen
antes de él; `sin_antes` quita el arranque. En el efecto, `hueco` (0 a 1) dice cuánto cede su franja media ante la voz.
Un ambiente: {"t0": 42.2, "t1": 56.3, "db": -14, "espacio": "coche", "capas": [...]} (se repite hasta llenar el tramo).
"""
import argparse
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI / "toon")]
import bajo  # noqa: E402
import foley  # noqa: E402
from foley import SR, filtro  # noqa: E402
from toon import sonido as receta  # noqa: E402

ESPACIO = {  # segundos de cola, brillo, nivel dB de la cola, primeras reflexiones (ms)
    "abierto": (.55, 3200, -21, (38, 71)), "calle": (.60, 4200, -17, (27, 46, 83)), "coche": (.10, 5200, -13, (3, 5, 8)),
    "garaje": (.85, 4200, -12, (17, 29, 47)), "noche": (.95, 2600, -18, (43, 92)), "sala": (.35, 4200, -15, (9, 15, 24)),
}
HUECO_HZ, HUECO_DB, HUECO_MAX = (750, 5200), 13, 16      # sitio para la voz: franja, margen que busca y tope
HUECO_LIBRE = {True: (.28, -3), False: (.12, -6)}        # segundos que un golpe se oye casi entero y dB que cede: héroe, los demás
VOZ_BAJO_HZ, VOZ_EQ = 88, ((240, -2.5), (2900, 3.0))     # menos caja y más presencia: se tiene que entender en el teléfono
ESES_HZ, ESES_DB, ESES_MAX = (4800, 9800), -11, 5        # las eses se frenan cuando su franja pasa de este nivel respecto a la voz
AMPLIO = .55                      # apertura de la cola: estrecha para que no se pierda en mono
CIERRE_S = .45                    # el final se apaga en curva; `cierre` en el plan lo cambia


def leer(ruta, canales=1):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(ruta), "-ar", str(SR), "-ac", str(canales), "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        raise SystemExit(f"no pude leer {ruta}: {r.stderr.decode()[-200:]}")
    x = np.frombuffer(r.stdout, np.float32).astype(np.float64)
    return x if canales == 1 else x.reshape(-1, canales).T


def escribir(ruta, x):
    x = np.atleast_2d(x)
    if len(x) == 1:
        x = np.repeat(x, 2, 0)
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR)
        i = np.clip(np.round(x.T.ravel() * (2 ** 23 - 1)), -2 ** 23, 2 ** 23 - 1).astype("<i4")
        w.writeframes(i.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())


def db(v):
    return 20 * math.log10(max(float(v), 1e-9))


def gan(d):
    return 10 ** (d / 20)


# ---------------------------------------------------------------- medidas

def _peso_k(n):
    """Respuesta del filtro K (BS.1770) sobre las frecuencias de rfft."""
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / SR) / SR
    z = np.exp(-1j * w)
    b1, a1 = (1.53512485958697, -2.69169618940638, 1.19839281085285), (1, -1.69065929318241, .73248077421585)
    b2, a2 = (1, -2, 1), (1, -1.99004745483398, .99007225036621)
    def h(b, a): return (b[0] + b[1] * z + b[2] * z ** 2) / (a[0] + a[1] * z + a[2] * z ** 2)
    return np.abs(h(b1, a1) * h(b2, a2))


def lufs(x):
    x = np.atleast_2d(x)
    n = x.shape[1]
    y = np.fft.irfft(np.fft.rfft(x) * _peso_k(n), n)
    b, s = int(.4 * SR), int(.1 * SR)
    if n < b:
        return db(math.sqrt((y ** 2).mean() * len(x))) - .691
    c = np.concatenate([np.zeros((len(x), 1)), np.cumsum(y ** 2, 1)], 1)
    k = np.arange(0, n - b + 1, s)
    p = ((c[:, k + b] - c[:, k]) / b).sum(0)
    if len(x) == 1:
        p = p * 2
    l = -.691 + 10 * np.log10(np.maximum(p, 1e-12))
    m = l > -70
    if not m.any():
        return -70.0
    r = -.691 + 10 * np.log10(p[m].mean()) - 10
    m &= l > r
    return float(-.691 + 10 * np.log10(p[m].mean()))


def pico50(x):
    """RMS de los 50 ms más fuertes y dónde caen (muestra central)."""
    w = int(.05 * SR)
    c = np.concatenate([[0], np.cumsum(x ** 2)])
    if len(x) <= w:
        return math.sqrt(c[-1] / max(len(x), 1)), len(x) // 2
    p = c[w:] - c[:-w]
    i = int(p.argmax())
    return math.sqrt(p[i] / w), i + w // 2


def pico_real(x):
    n = x.shape[1]
    X = np.fft.rfft(x)
    Y = np.zeros((x.shape[0], 2 * n + 1), complex)
    Y[:, :X.shape[1]] = X
    return np.abs(np.fft.irfft(Y, 4 * n) * 4).reshape(x.shape[0], n, 4).max((0, 2))


def limitar(x, techo_db=-1.2):
    """Limitador de pico real con anticipación: nunca pasa del techo y suelta en 90 ms."""
    paso = 48
    p = pico_real(x)
    n = len(p) // paso + 1
    p = np.pad(p, (0, n * paso - len(p))).reshape(n, paso).max(1)
    g = np.minimum(1, gan(techo_db) / np.maximum(p, 1e-9))
    q = np.pad(g, 5, mode="edge")
    m = np.min(np.stack([q[i:i + n] for i in range(11)]), 0)
    k = math.exp(-1 / 90)
    for i in range(1, n):
        m[i] = min(m[i], 1 - (1 - m[i - 1]) * k)
    v = np.hanning(7)[1:-1]
    m = np.minimum(np.convolve(np.pad(m, 2, mode="edge"), v / v.sum(), "valid"), 1)
    return x * np.interp(np.arange(x.shape[1]), np.arange(n) * paso + paso / 2, m), float(20 * math.log10(m.min()))


# ---------------------------------------------------------------- efectos

def afina(x, st):
    if abs(st) < .01:
        return x
    r = 2 ** (st / 12)
    return np.interp(np.arange(0, len(x) - 1, r), np.arange(len(x)), x)


def capa(c, banco, semilla):
    """Devuelve (señal, muestra del golpe) con el pico de 50 ms a 0 dB."""
    if "s" in c:
        x = foley.hacer(c["s"], c.get("semilla", semilla), **c.get("k", {}))
        g = c.get("golpe", foley.GOLPE.get(c["s"], 0.0))
    else:
        x = leer(Path(banco) / c["f"]); g = c.get("golpe", 0.0)
    if "desde" in c:
        x = x[int(c["desde"] * SR):]; g -= c["desde"]
    if c.get("st"):
        x = afina(x, c["st"]); g /= 2 ** (c["st"] / 12)
    an = c.get("antes", .012 if c.get("sin_antes") else None)
    if an is not None:                                    # cuánto se oye antes del golpe (frenada, crujido…)
        i = max(int((g - an) * SR), 0); x = x[i:].copy(); g -= i / SR
        e = min(int(max(.006, an * .35) * SR), len(x)); x[:e] *= np.linspace(0, 1, e)
    if c.get("corta"):
        f = int((g + c["corta"]) * SR); x = x[:f].copy(); e = min(int(min(.12, c["corta"] * .5) * SR), len(x))
        x[len(x) - e:] *= np.linspace(1, 0, e) ** 1.5
    if c.get("bajo") or c.get("alto"):
        x = filtro(x, c.get("bajo"), c.get("alto"), 2)
    r, _ = pico50(x)
    return x / max(r, 1e-9), int(round(g * SR))


def armar(ev, banco, semilla):
    """Suma las capas en una sola pista mono; devuelve (señal, muestra del golpe)."""
    ls = [(capa(c, banco, semilla + 13 * i), gan(c.get("g", 0)), int(c.get("d", 0) * SR)) for i, c in enumerate(ev["capas"])]
    antes = max(max(g - d, 0) for (_, g), _, d in ls)
    n = max(antes - g + d + len(x) for (x, g), _, d in ls)
    y = np.zeros(n)
    for (x, g), v, d in ls:
        i = antes - g + d; y[i:i + len(x)] += x * v
    return y, antes


def cola(x, espacio, semilla):
    """Reflexiones y cola del lugar: (2, n) sin la señal directa."""
    seg, brillo, nivel, refl = ESPACIO[espacio]
    n = int(seg * SR); t = np.arange(n) / SR; rng = np.random.default_rng(97 + semilla)
    m = 1 << (len(x) + n).bit_length()
    X = np.fft.rfft(x, m); L = []
    for lado in range(2):
        h = filtro(rng.standard_normal(n), 180, brillo, 2) * np.exp(-t / (seg / 4.6))
        h /= math.sqrt((h ** 2).sum()) + 1e-12
        for j, ms in enumerate(refl):
            h[int((ms * (1 + .06 * lado)) * SR / 1000)] += .55 * (-.8) ** j
        L.append(np.fft.irfft(X * np.fft.rfft(h, m), m)[:len(x) + n])
    me, la = (L[0] + L[1]) / 2, (L[0] - L[1]) / 2 * AMPLIO
    return np.stack([me + la, me - la]) * gan(nivel)


def telefono(x):
    """Capa saturada de medios: hace que un golpe grave exista en el altavoz del teléfono."""
    y = filtro(x, 500, 3000, 3)
    r, _ = pico50(y)
    return np.tanh(y / max(r, 1e-9) * 1.6)


def realza(x, f0, db_, ancho=.9):
    """Campana suave en octavas alrededor de f0 (fase lineal)."""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    o = np.log2(np.maximum(f, 1) / f0) / ancho
    return np.fft.irfft(np.fft.rfft(x) * 10 ** (db_ / 20 * np.exp(-.5 * o ** 2)), len(x))


def franja(x, f0=HUECO_HZ[0], f1=HUECO_HZ[1]):
    """Solo la franja donde se entienden las palabras, con bordes de un tercio de octava."""
    n = x.shape[-1]; f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1)
    b = np.clip(np.log2(f / f0) * 1.5 + .5, 0, 1) * np.clip(np.log2(f1 / f) * 1.5 + .5, 0, 1)
    return np.fft.irfft(np.fft.rfft(x) * np.sin(b * np.pi / 2) ** 2, n)


def frena_eses(x, paso=240):
    """Baja solo la franja de las eses y solo mientras se disparan."""
    e, v = _rms(franja(x, *ESES_HZ), .012, paso), _rms(x, .25, paso)
    g = np.clip(gan(ESES_DB) * v / np.maximum(e, 1e-9), gan(-ESES_MAX), 1)
    g = np.where(v > v.max() * gan(-30), g, 1)
    w = np.hanning(7)[1:-1]; g = np.convolve(np.pad(g, 2, mode="edge"), w / w.sum(), "valid")
    return x + franja(x, *ESES_HZ) * (np.interp(np.arange(len(x)), np.arange(len(g)) * paso, g) - 1)


def _rms(x, ventana, paso=480):
    c = np.concatenate([[0], np.cumsum(x ** 2)]); i = np.arange(0, len(x) + paso, paso); m = int(ventana * SR / 2)
    a, b = np.clip(i - m, 0, len(x)), np.clip(i + m, 0, len(x))
    return np.sqrt((c[b] - c[a]) / np.maximum(b - a, 1))


def hueco(voz_m, medios, paso=480):
    """Ganancia de la franja media de lo que suena bajo la voz."""
    v, e = _rms(voz_m, .30), np.maximum(_rms(medios, .12), 1e-9)
    habla = v > v.max() * gan(-30)
    g = np.where(habla, np.clip(v / (e * gan(HUECO_DB)), gan(-HUECO_MAX), 1), 1)
    def suave(g):
        q = np.pad(g, 4, mode="edge"); g = np.min(np.stack([q[i:i + len(g)] for i in range(9)]), 0)
        k = math.exp(-paso / SR / .11)
        for i in range(1, len(g)):
            g[i] = min(g[i], 1 - (1 - g[i - 1]) * k)
        w = np.hanning(9)[1:-1]; g = np.convolve(np.pad(g, 3, mode="edge"), w / w.sum(), "valid")
        return np.interp(np.arange(len(voz_m)), np.arange(len(g)) * paso, g)
    return suave(g)


def libera(curva, t, heroe):
    """El golpe se oye casi entero en su arranque; después cede el sitio a la voz."""
    seg, cede = HUECO_LIBRE[bool(heroe)]
    x = np.arange(len(curva)) / SR
    return np.maximum(curva, np.interp(x, [t - .06, t - .02, t + seg, t + seg + .16], [0, gan(cede), gan(cede), 0]))


def cierra(x, seg):
    """Apaga el final: un efecto o un ambiente que llega vivo al último cuadro no corta en seco."""
    c = int(min(seg * SR, x.shape[-1]))
    if c <= 0:
        return x
    x = x.copy(); x[..., -c:] *= np.cos(np.linspace(0, np.pi / 2, c)) ** 2
    return x


def mezclar(d, banco, plan):
    d = Path(d)
    voz = leer(d / "voz.wav")
    voz = filtro(voz, VOZ_BAJO_HZ, None, 2)
    for f0, g_ in plan.get("voz_eq", VOZ_EQ):
        voz = realza(voz, f0, g_)
    voz = frena_eses(voz)
    n = int(round(plan.get("duracion", len(voz) / SR) * SR))
    voz = np.pad(voz, (0, max(0, n - len(voz))))[:n]
    voz *= gan(receta.VOZ_LUFS - lufs(voz))
    palabras = json.loads((d / "words.json").read_text(encoding="utf-8"))
    palabras = palabras.get("words", palabras) if isinstance(palabras, dict) else palabras
    w50 = int(.05 * SR); k = n // w50
    rv = np.sqrt((voz[:k * w50].reshape(k, w50) ** 2).mean(1))
    pico_voz = db(np.percentile(rv[rv > rv.max() * .05], 95))
    voz_m = filtro(voz, 1000, 4000, 3)
    mu = plan.get("musica", {})
    if mu.get("archivo"):
        mus = leer(Path(banco) / mu["archivo"], 2)[:, :n]
    else:
        mus = bajo.componer(n / SR, mu.get("compases") or max(8, round(n / SR * 100 / 240)), mu.get("semilla", 7))[:, :n]
    mus *= gan(receta.VOZ_LUFS + mu.get("db", -18) - lufs(mus))

    pistas, hits, fichas, usados = [], [], [], {}
    rng = np.random.default_rng(plan.get("semilla", 5))
    for i, ev in enumerate(sorted(plan["efectos"], key=lambda e: e["t"])):
        ev = json.loads(json.dumps(ev))
        previos = [q for q in usados.get(ev["nombre"], []) if ev["t"] - q < 10]
        va = receta.variacion(len(previos), rng) if not ev.get("fijo") else {"semitonos": 0, "db": 0}
        usados.setdefault(ev["nombre"], []).append(ev["t"])
        for c in ev["capas"]:
            c["st"] = c.get("st", 0) + va["semitonos"]
        x, g = armar(ev, banco, 100 + 7 * i)
        if ev["cat"] == "foley":
            x = filtro(x, 80, None, 2)
        _, ddb, corte = receta.DISTANCIA[ev.get("dist", "cerca")]
        if corte:
            x = filtro(x, None, corte, 2)
        x /= max(pico50(x)[0], 1e-9)
        if ev.get("heroe") or ev["cat"] in ("impacto", "explosion"):
            x = x + telefono(x) * gan(ev.get("telefono", plan.get("telefono", receta.CAPA_TELEFONO_DB)))
            x /= max(pico50(x)[0], 1e-9)
        nivel = receta.nivel_efecto(pico_voz, ev["cat"], ev.get("db", 0) + ddb + va["db"])
        t0 = int(round(ev["t"] * SR)) - g
        # la voz manda: baja lo que cae encima de una palabra
        c = t0 + pico50(x)[1]; a, b = max(c - int(.2 * SR), 0), min(c + int(.2 * SR), n)
        en_palabra = any(p["start"] - .03 <= c / SR <= p["end"] + .03 for p in palabras)
        em = np.zeros(b - a)
        ia, ib = max(a - t0, 0), min(b - t0, len(x))
        if ib > ia:
            y = filtro(x * gan(nivel), 1000, 4000, 3)[ia:ib]; em[ia + t0 - a:ia + t0 - a + len(y)] = y
        margen = db(math.sqrt((voz_m[a:b] ** 2).mean())) - db(math.sqrt((em ** 2).mean()))
        baja = receta.baja_por_voz(en_palabra, margen, ev.get("heroe"), ev["cat"])
        nivel -= baja
        x = x * gan(nivel)
        p = receta.pan(ev.get("x"), ev.get("fuera") is not None, ev.get("fuera") or 1)
        gi, gd = receta.ganancias_pan(p)
        esp = ev.get("espacio", plan.get("espacio", "abierto"))
        co = cola(x, esp, i) * gan(ev.get("cola", 0))
        y = np.zeros((2, max(co.shape[1], len(x))))
        y[:, :co.shape[1]] += co
        y[0, :len(x)] += x * gi; y[1, :len(x)] += x * gd
        s = np.zeros((2, n))
        q0, q1 = max(t0, 0), min(t0 + y.shape[1], n)
        s[:, q0:q1] = y[:, q0 - t0:q1 - t0]
        f = min(int(.08 * SR), n); s[:, n - f:] *= np.linspace(1, 0, f)
        pistas.append((f"{i + 1:02d}_{ev['nombre']}", s))
        hits.append({"file": ev["nombre"], "time": round(ev["t"], 3), "hero": bool(ev.get("heroe")), "cat": ev["cat"], "hueco": ev.get("hueco", 1),
                     "golpes": ([ev["t"] + q for q in ev.get("golpes", [0])] if ev["cat"] in ("impacto", "explosion", "herramienta") else [])})
        fichas.append({"t": ev["t"], "nombre": ev["nombre"], "nivel": round(nivel - pico_voz, 1), "baja_por_voz": baja, "margen_1_4k": round(margen, 1), "pan": p, "semitonos": va["semitonos"]})
    camas = []
    for j, am in enumerate(plan.get("ambientes", [])):
        a, b = max(am["t0"] - (0 if am.get("seco") else receta.AMB_ENTRA_ANTES_S), 0), min(am["t1"] + receta.AMB_SALE_S, n / SR)
        m = int((b - a) * SR); y = np.zeros(m)
        for q, c in enumerate(am["capas"]):
            x, _ = capa(c, banco, 40 + j * 5 + q)
            f = int(min(1.0, len(x) / SR / 4) * SR); paso = len(x) - f
            rampa = np.sqrt(np.linspace(0, 1, f)); x = x.copy(); x[:f] *= rampa; x[-f:] *= rampa[::-1]
            z = np.zeros(m + 2 * len(x)); u = -f if len(x) < m else 0
            while u < m:
                z[u + f:u + f + len(x)] += x; u += paso
            z = z[f:f + m] if len(x) < m else np.concatenate([x[:m], np.zeros(max(0, m - len(x)))])
            z /= math.sqrt((z ** 2).mean()) + 1e-12
            y += z * gan(c.get("g", 0))
        y *= gan(receta.VOZ_LUFS + am.get("db", -14) - lufs(y))
        e = max(int(am.get("entra", receta.AMB_ENTRA_ANTES_S) * SR), 1); s_ = max(int(am.get("sale", receta.AMB_SALE_S) * SR), 1)
        y[:e] *= np.linspace(0, 1, e) ** 1.4; y[-s_:] *= np.linspace(1, 0, s_)
        co = cola(y, am.get("espacio", "abierto"), 60 + j)[:, :m]
        i0 = int(a * SR); s = np.zeros((2, n)); fin = min(i0 + m, n)
        s[:, i0:fin] = (y * .7071 + co)[:, :fin - i0]
        camas.append((f"amb{j + 1}_{am['nombre']}", s))
    vz = np.stack([voz, voz]) * .7071
    # la voz abre su hueco en la franja media de todo lo demás (la música ya va muy por debajo)
    suma = sum(s for _, s in pistas) + sum(s for _, s in camas)
    normal = hueco(filtro(vz.mean(0), 1000, 4000, 3), filtro(suma.mean(0), 1000, 4000, 3))
    def curva(h):
        g = normal ** h["hueco"]
        for q in h["golpes"]:
            g = libera(g, q, h["hero"])
        return g
    pistas = [(q, s + franja(s) * (curva(h) - 1)) for (q, s), h in zip(pistas, hits)]
    camas = [(q, s + franja(s) * (normal - 1)) for q, s in camas]
    seg = CIERRE_S if plan.get("cierre") is None else plan["cierre"]
    mus, pistas, camas = cierra(mus, seg), [(q, cierra(s, seg)) for q, s in pistas], [(q, cierra(s, seg)) for q, s in camas]
    todo = vz + mus * .7071 + sum(s for _, s in pistas) + sum(s for _, s in camas)
    g = gan(receta.MASTER_LUFS - lufs(todo)); red = 0.0
    for _ in range(3):
        sale, red = limitar(todo * g, receta.MASTER_TP - .2)
        dif = receta.MASTER_LUFS - lufs(sale)
        if abs(dif) < .1:
            break
        g *= gan(dif)
    st = d / "mix_stems"
    for v in list((st / "sfx").glob("*.wav")) if (st / "sfx").exists() else []:
        v.unlink()
    escribir(d / "mix.wav", sale)
    escribir(st / "voice.wav", vz * g); escribir(st / "music.wav", mus * .7071 * g)
    for nom, s in pistas:
        escribir(st / "sfx" / f"{nom}.wav", s * g)
    for nom, s in camas:
        escribir(st / "sfx" / f"z_{nom}.wav", s * g)
    (d / "sfx_hits.json").write_text(json.dumps(hits, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    inf = {"master_lufs": round(lufs(sale), 2), "limitador_db": round(red, 2), "pico_voz_db": round(pico_voz, 1), "efectos": len(pistas),
           "por_minuto": round(len(pistas) / (n / SR) * 60, 1), "fichas": fichas}
    (d / "mezcla.json").write_text(json.dumps(inf, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return inf


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("carpeta")
    p.add_argument("--banco", default=None, help="carpeta con los archivos que nombra el plan (por defecto <carpeta>/banco)")
    p.add_argument("--plan", default="sonido_pro.json")
    a = p.parse_args()
    d = Path(a.carpeta)
    plan = json.loads((d / a.plan).read_text(encoding="utf-8"))
    r = mezclar(d, a.banco or d / "banco", plan)
    print(f"mezcla: {r['efectos']} efectos ({r['por_minuto']}/min) · máster {r['master_lufs']} LUFS · limitador {r['limitador_db']} dB")


if __name__ == "__main__":
    main()
