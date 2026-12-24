#!/usr/bin/env python3
"""Acabado PREMIUM del low-poly: color por plano, brillo, viñeta, franja de color, nitidez, grano,
ampliación suave (lanczos) a 1620x2880 y subtítulos blancos con contorno fino al 70 % de la altura.

  python3 pipeline/finish_premium.py shorts/<slug> --audio shorts/<slug>/mix.wav -o salida.mp4
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import ffmpeg_ruta
import finish_psx
import registro
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL = Path(__file__).resolve().parent.parent
PREMIUM = registro.get_format("low-poly", estilo="premium")
SIZE = tuple(PREMIUM["resolution"])
SALIDA = tuple(PREMIUM["final"]["resolution"])
LOOK = PREMIUM["look"]
LUMA = np.array([.2126, .7152, .0722], np.float32)


def medir_grade(img):
    """Niveles de un plano a partir de su cuadro central: negro, blanco, gamma y saturación."""
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    y = a @ LUMA
    negro = min(.10, float(np.percentile(y, 2)))
    blanco = max(.45, float(np.percentile(y, 98.5)))
    ganancia = min(1.7, LOOK["blanco_p98"] / max(.05, blanco - negro))
    media = float(np.clip((y - negro) * ganancia, 0, 1).mean())
    gamma = math.log(LOOK["luma_media"]) / math.log(min(.9, max(.03, media)))
    mx, mn = a.max(2), a.min(2)
    sat = float(((mx - mn) / np.maximum(mx, 1e-4))[mx > .06].mean()) if (mx > .06).any() else 0
    return {"negro": negro, "ganancia": ganancia, "gamma": min(1.35, max(.72, gamma)),
            "saturacion": min(1.25, max(.72, LOOK["saturacion"] / max(.05, sat)))}


_vinetas = {}


def _vineta(w, h):
    if (w, h) not in _vinetas:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = ((xx / w - .5) ** 2 * 1.3 + (yy / h - .5) ** 2) / .575
        _vinetas[(w, h)] = (1 - .22 * np.clip(r, 0, 1) ** 1.4)[..., None]
    return _vinetas[(w, h)]


def acabar_cuadro(img, g):
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    a = np.clip((a - g["negro"]) * g["ganancia"], 0, 1) ** g["gamma"]
    y = (a @ LUMA)[..., None]
    a = y + (a - y) * g["saturacion"]
    a += (1 - y) ** 3 * np.array([-.010, .006, .014], np.float32)        # sombras hacia el verde azulado
    # brillo: las altas luces se desbordan suavemente
    altas = np.clip(a - .70, 0, 1)
    h, w = y.shape[:2]
    chico = Image.fromarray((np.clip(altas * 2.2, 0, 1) * 255).astype(np.uint8)).resize((w // 6, h // 6), Image.BILINEAR)
    halo = np.asarray(chico.filter(ImageFilter.GaussianBlur(4)).resize((w, h), Image.BILINEAR), np.float32) / 255
    a = 1 - (1 - np.clip(a, 0, 1)) * (1 - halo * .32)
    a *= _vineta(w, h)
    a[:, 1:, 0] = a[:, :-1, 0].copy()                                    # franja de color de 1 px
    a[:, :-1, 2] = a[:, 1:, 2].copy()
    out = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8))
    return out.filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=2))


def _t(s):
    cs = round(s * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _ass_texto(t):
    return str(t).replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def escribir_ass(path, subtitulos, rotulos):
    w, h = SALIDA
    y_sub = round(h * LOOK["subtitulos_y"])
    estilo = ("Style: {n},Archivo Black,{s},&H00FFFFFF,&H00FFFFFF,{c},&H80000000,0,0,0,0,100,100,0,0,1,{o},{sh},5,60,60,0,1")
    lineas = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0",
              "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
              "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
              "MarginR, MarginV, Encoding",
              estilo.format(n="Sub", s=116, c="&H00000000", o=12, sh=4),
              estilo.format(n="Rotulo", s=190, c="&H00000000", o=16, sh=6), "", "[Events]",
              "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for s in subtitulos:
        lineas.append(f"Dialogue: 0,{_t(s['t0'])},{_t(s['t1'])},Sub,,0,0,0,,{{\\pos({w // 2},{y_sub})}}{_ass_texto(s['text'])}")
    for r in rotulos:
        x = int(w * float(r.get("x", .5)))
        y = int(h * float(r.get("y", .17 if r["style"] == "dato" else .12)))
        color = "&H0040D8FF" if r["style"] == "dato" else "&H00FFFFFF"
        talla = 200 if r.get("grande") or r["style"] == "dato" else 128
        pop = "\\fscx60\\fscy60\\t(0,100,\\fscx112\\fscy112)\\t(100,200,\\fscx100\\fscy100)"
        lineas.append(f"Dialogue: 1,{_t(float(r['t0']))},{_t(float(r['t1']))},Rotulo,,0,0,0,,"
                      f"{{\\pos({x},{y})\\fs{talla}\\c{color}&{pop}}}{_ass_texto(r['text'])}")
    Path(path).write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _lista(path):
    return finish_psx.read_list(path) if path.is_file() else []


def armar(short, audio, out, frames_dir=None):
    short, out = Path(short), Path(out)
    frames, first = finish_psx.frame_sequence(frames_dir or short / "frames")
    shots = _lista(short / "shots.json")
    words = _lista(short / "words.json")
    rotulos = finish_psx.validate_labels(_lista(short / "text.json"))
    if not shots or first != 1:
        raise ValueError("Se necesita shots.json y una secuencia que empiece en el cuadro 1")
    fps = PREMIUM["fps"]
    with Image.open(frames[0]) as im:
        if im.size != SIZE:
            raise ValueError(f"Los cuadros miden {im.size}; premium espera {SIZE} (¿render sin «premium»?)")
    grades = []
    for s in shots:
        a, b = int(s["start_frame"]), int(s["end_frame"])
        with Image.open(frames[min(len(frames), max(1, (a + b) // 2)) - 1]) as im:
            grades.append((b, medir_grade(im)))
    total = max(len(frames), math.ceil(finish_psx.audio_duration(audio) * fps))
    subs = finish_psx.subtitle_groups(words) if words else []
    if not ffmpeg_ruta.preparar():
        raise ValueError(ffmpeg_ruta.SIN_SUBTITULOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".premium-", dir=out.parent) as tmp:
        tmp = Path(tmp)
        escribir_ass(tmp / "subs.ass", subs, rotulos)
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
               "-video_size", f"{SIZE[0]}x{SIZE[1]}", "-framerate", str(fps), "-i", "pipe:0",
               "-i", str(Path(audio).resolve()), "-map", "0:v:0", "-map", "1:a:0",
               "-vf", f"scale={SALIDA[0]}:{SALIDA[1]}:flags=lanczos,noise=c0s=4:c0f=t,ass=subs.ass:fontsdir=fuentes,setsar=1",
               "-c:v", "libx264", "-crf", str(PREMIUM["final"]["crf"]), "-preset", PREMIUM["final"]["preset"],
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(total / fps),
               "-movflags", "+faststart", "salida.mp4"]
        import shutil
        shutil.copytree(SKILL / "recursos/fonts", tmp / "fuentes")      # ruta relativa: libass no admite espacios
        with open(tmp / "ffmpeg.log", "wb") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log, cwd=tmp)
            try:
                k, ultimo = 0, None
                for i in range(total):
                    if i < len(frames):
                        while k < len(grades) - 1 and i + 1 > grades[k][0]:
                            k += 1
                        with Image.open(frames[i]) as im:
                            ultimo = acabar_cuadro(im, grades[k][1]).tobytes()
                    proc.stdin.write(ultimo)
                proc.stdin.close()
                code = proc.wait()
            except BaseException:
                proc.kill()
                proc.wait()
                raise
        if code:
            raise ValueError("ffmpeg: " + (tmp / "ffmpeg.log").read_text(errors="replace", encoding="utf-8")[-1500:])
        os.replace(tmp / "salida.mp4", out)
    finish_psx.write_srt(subs, short / "subs.srt")
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("short", type=Path)
    ap.add_argument("--audio", type=Path, required=True)
    ap.add_argument("--frames", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    a = ap.parse_args()
    try:
        n = armar(a.short, a.audio, a.out.resolve(), a.frames)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.exit(1, f"FALLA: {exc}\n")
    print(f"PREMIUM: {n} cuadros, {SALIDA[0]}x{SALIDA[1]} → {a.out}")


if __name__ == "__main__":
    main()
