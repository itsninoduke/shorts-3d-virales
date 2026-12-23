"""Música y timbre PROPIOS, sintetizados (sin muestras de terceros). `python3 musica.py` los regenera."""
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parents[2] / "recursos" / "resulta-que"


def nota(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def tono(f, dur, caida, armonicos=(1, .35, .12)):
    t = np.arange(int(dur * SR)) / SR
    x = sum(a * np.sin(2 * np.pi * f * (k + 1) * t) for k, a in enumerate(armonicos))
    return x * np.exp(-t * caida) * np.minimum(1, t * 400)


def pista(segundos=48.0, bpm=118):
    rng = np.random.default_rng(7)
    paso = 60 / bpm / 2
    x = np.zeros(int((segundos + 2) * SR))

    def pon(t, s, g):
        i = int(t * SR)
        x[i:i + len(s)] += g * s[:max(0, len(x) - i)]

    acordes = [(48, 60, 64, 67), (45, 57, 60, 64), (41, 57, 60, 65), (43, 59, 62, 67)]   # C Am F G
    patron = [0, 1, 2, 1, 2, 0, 1, 2]
    for k in range(int(segundos / paso)):
        t = k * paso
        bajo, *voces = acordes[(k // 8) % 4]
        pon(t, tono(nota(voces[patron[k % 8]] + 12), paso * 1.6, 11), 0.16)
        if k % 2 == 0:
            pon(t, tono(nota(bajo), paso * 1.8, 5, (1, .5)), 0.30)
        if k % 4 == 0:                                   # bombo
            tt = np.arange(int(.18 * SR)) / SR
            pon(t, np.sin(2 * np.pi * (55 * tt + 40 * (1 - np.exp(-tt * 30)) / 30)) * np.exp(-tt * 22), 0.5)
        if k % 4 == 2:                                   # caja suave
            tt = np.arange(int(.12 * SR)) / SR
            pon(t, rng.standard_normal(len(tt)) * np.exp(-tt * 38), 0.10)
        ruido = np.diff(rng.standard_normal(int(.05 * SR) + 1))          # platillo
        pon(t, ruido * np.exp(-np.arange(len(ruido)) / SR * 90), 0.035)
    x = x[:int(segundos * SR)]
    return x / np.abs(x).max() * 0.8


def timbre():
    x = tono(nota(91), .7, 6, (1, 0, .4)) + 0.6 * np.concatenate([np.zeros(int(.06 * SR)), tono(nota(98), .64, 7)])[:int(.7 * SR)]
    return x / np.abs(x).max() * 0.5


def guardar(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    import subprocess
    (OUT / "musica").mkdir(parents=True, exist_ok=True)
    wav = OUT / "musica" / "alegre.wav"
    guardar(wav, pista())
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-b:a", "128k", str(wav.with_suffix(".mp3"))], check=True)
    wav.unlink()
    guardar(OUT / "musica" / "timbre.wav", timbre())
    print("música y timbre propios en", OUT / "musica")
    sys.exit(0)
