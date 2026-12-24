#!/usr/bin/env python3
"""Música propia del modo premium de roblox, sintetizada aquí mismo (ningún sample ni melodía ajena).

Tema «aldea»: 96 BPM, do mayor → la menor, colchón suave, marimba, bajo y percusión ligera.
Uso: python3 pipeline/musica_premium.py [salida.wav]   (determinista: misma salida siempre)"""
import sys
import wave
from pathlib import Path

import numpy as np
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SR = 32000
BPM = 96
PULSO = 60 / BPM
ACORDES = [(48, 52, 55), (45, 48, 52), (41, 45, 48), (43, 47, 50)]   # C, Am, F, G
MELODIA = [0, 2, 1, 2, None, 1, 0, None, 2, 1, 2, None, 0, None, 1, 2]  # grado del acorde por corchea
SALIDA = Path(__file__).resolve().parents[1] / 'recursos/musica-cc0/premium/aldea_curiosa.wav'


def hz(nota):
    return 440 * 2 ** ((nota - 69) / 12)


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def colchon(nota, dur):
    t = _t(dur)
    onda = sum(np.sin(2 * np.pi * hz(nota) * k * t * (1 + .0015 * d)) / k ** 2 for k in (1, 2, 3) for d in (-1, 1))
    return onda * np.minimum(1, t / .5) * np.minimum(1, (dur - t) / .6)


def marimba(nota):
    t = _t(.55)
    f = hz(nota)
    return (np.sin(2 * np.pi * f * t) + .35 * np.sin(2 * np.pi * f * 3.9 * t) * np.exp(-t * 18)) * np.exp(-t * 7) * np.minimum(1, t / .004)


def bajo(nota):
    t = _t(.5)
    return np.tanh(1.6 * np.sin(2 * np.pi * hz(nota - 12) * t)) * np.exp(-t * 4) * np.minimum(1, t / .01)


def bombo():
    t = _t(.28)
    return np.sin(2 * np.pi * (95 * t - 110 * t * t)) * np.exp(-t * 14)


def sacudida(rng):
    t = _t(.09)
    r = np.diff(rng.standard_normal(len(t) + 1))
    return r * np.exp(-t * 45)


def componer(compases=20, semilla=7):
    rng = np.random.default_rng(semilla)
    compas = 4 * PULSO
    mezcla = np.zeros(int((compases * compas + 2) * SR))

    def poner(sonido, cuando, vol):
        i = int(cuando * SR)
        mezcla[i:i + len(sonido)] += vol * sonido[:len(mezcla) - i]

    for c in range(compases):
        ini, acorde = c * compas, ACORDES[c % 4]
        for nota in acorde:
            poner(colchon(nota + 12, compas + .3), ini, .055)
        for k in range(8):
            grado = MELODIA[(c % 2) * 8 + k]
            if grado is not None and c >= 2:
                poner(marimba(acorde[grado] + 24), ini + k * PULSO / 2, .17 if k % 2 == 0 else .11)
        for k, salto in ((0, 0), (2.5, 7), (3, 0)):
            poner(bajo(acorde[0] + salto), ini + k * PULSO, .2)
        if c >= 4:
            for k in (0, 2):
                poner(bombo(), ini + k * PULSO, .28)
            for k in range(8):
                poner(sacudida(rng), ini + k * PULSO / 2, .05 if k % 2 else .025)
    mezcla = np.tanh(mezcla * 1.1)
    return mezcla / np.max(np.abs(mezcla)) * .8


def escribir(ruta=SALIDA):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = (componer() * 32767).astype('<i2')
    with wave.open(str(ruta), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(datos.tobytes())
    return ruta


if __name__ == '__main__':
    print(escribir(sys.argv[1] if len(sys.argv) > 1 else SALIDA))
