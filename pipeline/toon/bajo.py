#!/usr/bin/env python3
"""Cama musical propia del cartoon: contrabajo caminante en re menor, chasquidos, escobillas, pizzicato y vibráfono.

Todo se sintetiza aquí: sin muestras, sin licencias. La pieza dura exactamente lo que dura el short y se escribe en
un buffer circular, así que el último cuadro empalma con el primero.

    python3 pipeline/toon/bajo.py 57.567 musica.wav [--compases 24] [--semilla 7]

La forma es de 8 compases y se repite con variaciones: A (planteo), B (enredo), C (noche, a media marcha).
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from foley import SR, filtro, ruido  # noqa: E402

SWING = .63                       # dónde cae el segundo corcheo dentro del pulso

# línea del bajo por compás: (pulso, nota MIDI, duración en pulsos, fuerza)
A = [
    [(0, 38, .92, 1.0), (1, 41, .9, .8), (2, 45, .9, .9), (3, 47, .85, .8)],
    [(0, 48, .92, .95), (1, 47, .9, .8), (2, 45, .9, .85), (3, 41, .55, .8), (3 + SWING, 42, .3, .6)],
    [(0, 43, .92, 1.0), (1, 46, .9, .8), (2, 50, .9, .9), (3, 46, .85, .75)],
    [(0, 45, .92, .95), (1, 49, .9, .8), (2, 52, .9, .9), (3, 49, .85, .8)],
    [(0, 50, .92, 1.0), (1, 48, .9, .8), (2, 45, .9, .85), (3, 41, .85, .75)],
    [(0, 46, .92, .95), (1, 50, .9, .8), (2, 53, .9, .85), (3, 44, .85, .8)],
    [(0, 40, .92, .95), (1, 46, .9, .85), (2, 45, .9, .9), (3, 37, .85, .8)],
    [(0, 38, 1.4, 1.0), (2, 45, .9, .85), (3, 38, .5, .7), (3 + SWING, 37, .3, .6)],
]
B = [
    [(0, 38, .55, 1.0), (SWING, 38, .3, .6), (1, 41, .9, .85), (2, 38, .9, .85), (3, 42, .85, .85)],
    [(0, 43, .92, 1.0), (1, 42, .9, .8), (2, 41, .9, .85), (3, 40, .85, .8)],
    [(0, 43, .92, .95), (1, 45, .9, .8), (2, 46, .9, .85), (3, 50, .85, .85)],
    [(0, 45, .92, .95), (1, 43, .9, .8), (2, 40, .9, .85), (3, 37, .85, .8)],
    [(0, 38, .55, 1.0), (SWING, 38, .3, .6), (1, 40, .9, .8), (2, 41, .9, .85), (3, 44, .85, .85)],
    [(0, 45, .92, .95), (1, 44, .9, .8), (2, 43, .9, .85), (3, 40, .85, .8)],
    [(0, 46, .92, 1.0), (1, 41, .9, .8), (2, 45, .9, .9), (3, 40, .85, .8)],
    [(0, 38, 1.4, 1.0), (2, 45, .55, .85), (2 + SWING, 50, .3, .65), (3, 49, .85, .75)],
]
C = [
    [(0, 38, 1.8, 1.0), (2, 44, .9, .75), (3, 45, .85, .8)],
    [(0, 38, 1.8, .95), (2, 41, .9, .75), (3, 40, .85, .75)],
    [(0, 43, 1.8, 1.0), (2, 46, .9, .75), (3, 45, .85, .75)],
    [(0, 43, 1.8, .95), (2, 42, .9, .75), (3, 41, .85, .75)],
    [(0, 34, 1.8, 1.0), (2, 41, .9, .75), (3, 40, .85, .75)],
    [(0, 45, .92, .95), (1, 44, .9, .75), (2, 43, .9, .8), (3, 41, .85, .75)],
    [(0, 40, .92, .95), (1, 46, .9, .8), (2, 45, .9, .85), (3, 49, .85, .8)],
    [(0, 45, .92, .95), (1, 47, .9, .8), (2, 49, .55, .85), (2 + SWING, 45, .3, .6), (3, 37, .85, .85)],
]
ACORDES = {"A": [(65, 69, 71), (64, 69, 72), (65, 70, 74), (61, 67, 70), (65, 69, 74), (62, 68, 74), (64, 67, 70), (65, 69, 74)],
           "B": [(65, 69, 74), (65, 70, 74), (67, 70, 74), (61, 67, 70), (65, 69, 72), (61, 67, 73), (62, 68, 74), (65, 69, 74)],
           "C": [(65, 69, 74), (64, 69, 72), (65, 70, 74), (63, 69, 72), (62, 65, 70), (61, 67, 70), (64, 67, 70), (61, 67, 70)]}
# golpes del pizzicato en cada compás (pulso, fuerza); se alternan
COMPAS_PIZZ = {"A": [[(1 + SWING, .8), (3, .6)], [(1, .6), (2 + SWING, .8)]], "B": [[(SWING, .7), (1 + SWING, .8), (3, .7)], [(1, .7), (2 + SWING, .85), (3 + SWING, .6)]], "C": [[(3, .55)], [(1 + SWING, .5)]]}
# respuesta melódica en los dos compases finales de cada frase (compás, pulso, nota, fuerza)
FRASE = {"A": [(6, 0, 74, .8), (6, SWING, 70, .6), (6, 1, 67, .7), (6, 2, 69, .8), (6, 2 + SWING, 73, .6), (7, 0, 74, .9), (7, 1 + SWING, 81, .55)],
         "B": [(1, 2, 79, .7), (1, 2 + SWING, 78, .55), (1, 3, 77, .7), (3, 2, 76, .7), (3, 2 + SWING, 73, .55), (3, 3, 69, .7), (6, 0, 74, .8), (6, 1, 77, .7), (6, 2, 73, .8), (6, 2 + SWING, 76, .55), (7, 0, 74, .9)],
         "C": []}
# vibráfono de la noche: arpegio lento (compás, pulso, nota, fuerza)
VIBRA = [(0, 0, 69, .8), (0, 1 + SWING, 74, .6), (0, 3, 77, .7), (1, 1, 76, .6), (2, 0, 70, .8), (2, 1 + SWING, 74, .6), (2, 3, 79, .7), (3, 1, 78, .55),
         (4, 0, 65, .8), (4, 1 + SWING, 70, .6), (4, 3, 74, .7), (5, 0, 73, .7), (5, 2, 70, .6), (6, 0, 74, .7), (6, 2, 73, .7), (7, 0, 76, .7), (7, 1 + SWING, 73, .55)]


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def cuerda(f, seg, tau, golpe=.2, brillo=1.15, armonicos=28, inarmonia=0.0, rng=None):
    """Cuerda pulsada por suma de armónicos: los altos mueren antes; `golpe` = punto donde se pulsa."""
    t = np.arange(int(seg * SR)) / SR
    x = np.zeros_like(t)
    for k in range(1, armonicos + 1):
        fk = f * k * math.sqrt(1 + inarmonia * k * k)
        if fk > 9000:
            break
        a = math.sin(math.pi * k * golpe) / k ** brillo
        fase = rng.uniform(0, 2 * math.pi) if rng is not None else 0.0
        x += a * np.exp(-t / (tau / (1 + .16 * (k - 1) ** 1.25))) * np.sin(2 * math.pi * fk * t + fase * .15)
    return x * np.minimum(1, t / .0025)


def contrabajo(m, seg, fuerza, rng):
    f = hz(m)
    n = seg + .16
    x = cuerda(f, n, .62, golpe=.17, brillo=1.02 + .25 * (1 - fuerza), armonicos=30, inarmonia=.00012, rng=rng)
    t = np.arange(len(x)) / SR
    dedo = filtro(ruido(.05, rng), 250, 2600) * np.exp(-np.arange(int(.05 * SR)) / SR / .010)
    x[:len(dedo)] += dedo * .16 * fuerza
    caja = filtro(x, 85, 135, 2) * .55 + filtro(x, 190, 320, 2) * .45 + filtro(x, 600, 1300, 2) * .55   # caja y gruñido: se oye en el teléfono
    x = x * .7 + caja
    corte = np.clip((seg - t) / .05 + 1, 0, 1)                         # la mano apaga la cuerda
    return np.tanh(x * 1.15 * fuerza * corte) * .8


def pizz(m, fuerza, rng, seg=.42):
    x = cuerda(hz(m), seg, .115, golpe=.31, brillo=1.25, armonicos=16, rng=rng)
    d = filtro(ruido(.02, rng), 900, 5000) * np.exp(-np.arange(int(.02 * SR)) / SR / .004)
    x[:len(d)] += d * .10
    return filtro(x, 240, 6500, 2) * fuerza


def vibra(m, fuerza, rng, seg=2.6):
    f = hz(m)
    t = np.arange(int(seg * SR)) / SR
    trem = 1 - .32 * (1 + np.sin(2 * math.pi * 5.2 * t + rng.uniform(0, 6))) / 2
    x = np.sin(2 * math.pi * f * t) * np.exp(-t / .95) + .20 * np.sin(2 * math.pi * f * 3.98 * t) * np.exp(-t / .16) + .06 * np.sin(2 * math.pi * f * 9.2 * t) * np.exp(-t / .05)
    return x * trem * np.minimum(1, t / .003) * np.clip((seg - t) / .3, 0, 1) * fuerza


def chasquido(rng):
    seg = .16
    t = np.arange(int(seg * SR)) / SR
    x = filtro(ruido(seg, rng), 1300, 4200, 3) * (np.exp(-t / .011) + .22 * np.exp(-np.maximum(t - .012, 0) / .030) * (t > .012))
    return x + .5 * np.sin(2 * math.pi * 1850 * t) * np.exp(-t / .009)


def escobilla(rng, largo=False):
    seg = .30 if largo else .09
    t = np.arange(int(seg * SR)) / SR
    e = np.exp(-((t - .10) / .07) ** 2) if largo else np.exp(-t / .020)
    return filtro(ruido(seg, rng), 2600, 9500, 2) * e


def sala(x, rng, seg=.42, mezcla=.16):
    """Sala pequeña de madera; `x` mono -> cola estéreo estrecha."""
    n = int(seg * SR)
    t = np.arange(n) / SR
    out = []
    for lado in range(2):
        h = filtro(rng.standard_normal(n), 220, 4200, 2) * np.exp(-t / .085)
        for ms, g in ((11 + 3 * lado, .9), (19 + 2 * lado, -.6), (31 - 3 * lado, .5)):
            h[int(ms * SR / 1000)] += g * 6
        h[:int(.006 * SR)] = 0
        h /= np.sqrt((h ** 2).sum())
        m = len(x)
        out.append(np.fft.irfft(np.fft.rfft(x) * np.fft.rfft(h, m), m))     # circular: respeta el bucle
    a, b = out
    medio, lado = (a + b) / 2, (a - b) / 2 * .5
    return np.stack([medio + lado, medio - lado]) * mezcla


def componer(dur, compases=24, semilla=7):
    """Estéreo (2, n) con la pieza completa, en bucle."""
    rng = np.random.default_rng(semilla)
    n = int(round(dur * SR))
    pulso = dur / (compases * 4)
    pistas = {k: np.zeros(n) for k in ("bajo", "pizz", "vibra", "chas", "esc")}

    def pon(pista, seg, x, g=1.0):
        i = int(round(seg * SR)) % n
        idx = (i + np.arange(len(x))) % n
        np.add.at(pistas[pista], idx, x * g)

    for c in range(compases):
        sec = "ABC"[min(c // 8, 2)] if compases <= 24 else "ABCAB"[(c // 8) % 5]
        k = c % 8
        t0 = c * 4 * pulso
        for q, m, d, v in {"A": A, "B": B, "C": C}[sec][k]:
            pon("bajo", t0 + q * pulso + rng.normal(0, .004), contrabajo(m, d * pulso, v * (1 + rng.normal(0, .04)), rng))
        if c >= 1:
            for q, v in COMPAS_PIZZ[sec][k % 2]:
                if any(j == k for j, *_ in FRASE[sec]):
                    break
                for z, m in enumerate(ACORDES[sec][k]):
                    pon("pizz", t0 + q * pulso + z * .007 + rng.normal(0, .003), pizz(m, v * (.9 if z else 1), rng), .5)
        for j, q, m, v in FRASE[sec]:
            if j == k:
                pon("pizz", t0 + q * pulso + rng.normal(0, .003), pizz(m, v, rng, .5), .85)
        if sec == "C":
            for j, q, m, v in VIBRA:
                if j == k:
                    pon("vibra", t0 + q * pulso, vibra(m, v, rng), .42)
        for q in (1, 3):
            if c >= 2 and not (sec == "C" and q == 1):
                pon("chas", t0 + q * pulso + rng.normal(0, .003), chasquido(rng), .8 + rng.normal(0, .06))
            pon("esc", t0 + q * pulso - .06, escobilla(rng, True), .5)
        for q in range(4):
            pon("esc", t0 + q * pulso, escobilla(rng), .34)
            if sec != "C" or q == 3:
                pon("esc", t0 + (q + SWING) * pulso, escobilla(rng), .22)
    niveles = {"bajo": 1.0, "pizz": .62, "vibra": .60, "chas": .135, "esc": .085}
    for k, x in pistas.items():
        r = math.sqrt((x ** 2).mean()) + 1e-12
        pistas[k] = x * (niveles[k] * .1 / r if k in ("bajo",) else niveles[k])
    r0 = math.sqrt((pistas["bajo"] ** 2).mean())
    rel = {"pizz": -7.5, "vibra": -9.5, "chas": -17.5, "esc": -20.5}
    for k, d in rel.items():
        r = math.sqrt((pistas[k] ** 2).mean()) + 1e-12
        pistas[k] *= r0 * 10 ** (d / 20) / r
    pan = {"bajo": 0.0, "pizz": .16, "vibra": -.14, "chas": .05, "esc": -.06}
    out = np.zeros((2, n))
    seco = np.zeros(n)
    for k, x in pistas.items():
        a = (pan[k] + 1) * math.pi / 4
        out += np.stack([x * math.cos(a), x * math.sin(a)]) * math.sqrt(2)
        seco += x * (.35 if k == "bajo" else 1.2)
    out += sala(seco, rng)
    out = np.stack([hueco_voz(c) for c in out])
    return out / np.abs(out).max() * .5


def hueco_voz(x, f0=2500., db=-3.0, q=.9):
    """Baja fija de 3 dB en la zona donde vive la voz (circular, sin mover el bucle)."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.log2(np.maximum(f, 1.0) / f0)
    g = 10 ** (db * np.exp(-(o / (1.1 / q)) ** 2) / 20)
    g *= 1 / np.sqrt(1 + (38 / np.maximum(f, 1e-6)) ** 6)
    return np.fft.irfft(np.fft.rfft(x) * g, n)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("segundos", type=float)
    p.add_argument("salida")
    p.add_argument("--compases", type=int, default=0, help="0 = el número que deja el tempo cerca de 100")
    p.add_argument("--semilla", type=int, default=7)
    a = p.parse_args()
    c = a.compases or max(8, round(a.segundos * 100 / 60 / 4))
    x = componer(a.segundos, c, a.semilla)
    import wave
    with wave.open(a.salida, "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR)
        i = np.clip(np.round(x.T.ravel() * (2 ** 23 - 1)), -2 ** 23, 2 ** 23 - 1).astype("<i4")
        w.writeframes(i.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    print(f"{a.salida}: {a.segundos:.3f} s, {c} compases a {c * 4 * 60 / a.segundos:.1f} pulsos por minuto")


if __name__ == "__main__":
    main()
