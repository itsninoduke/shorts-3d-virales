#!/usr/bin/env python3
"""Camas musicales originales deterministas. Audio generado dedicado a CC0 1.0."""
from array import array
import math
from pathlib import Path
import sys
import wave

EMOTIONS = {
    "humor": (261.63, (1, 1.25, 1.5), .3),
    "ternura": (220.0, (1, 1.25, 1.5), .8),
    "tension": (146.83, (1, 1.2, 1.5), .55),
    "nostalgia": (174.61, (1, 1.2, 1.5), .9),
    "alegria": (293.66, (1, 1.25, 1.5), .4),
    "calma": (196.0, (1, 1.25, 1.5), 1.0),
}


def ensure_track(directory, emotion):
    if emotion not in EMOTIONS:
        raise ValueError(f"Emoción musical desconocida: {emotion}. Opciones: {', '.join(EMOTIONS)}")
    target = Path(directory) / f"{emotion}.wav"
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    frequency, chord, beat = EMOTIONS[emotion]
    rate, seconds = 24000, 16
    samples = array("h")
    for i in range(rate * seconds):
        t = i / rate
        envelope = min(1, t / .15, (seconds - t) / .15)
        pad = sum(math.sin(2 * math.pi * frequency * n * t) for n in chord) / 3
        phase = t % beat
        note = frequency * chord[int(t / beat) % len(chord)] * 2
        pluck = math.sin(2 * math.pi * note * t) * math.exp(-phase * 12) * min(1, phase / .008)
        samples.append(round(32767 * envelope * (.15 * pad + .08 * pluck)))
    if sys.byteorder != "little":
        samples.byteswap()
    # No sobrescribe recursos existentes ni usa material externo.
    with target.open("xb") as stream, wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.tobytes())
    return target


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[2] / "recursos/musica-cc0/ia-video"
    for emotion in EMOTIONS:
        print(ensure_track(directory, emotion))
