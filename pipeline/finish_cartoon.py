#!/usr/bin/env python3
"""Acabado cartoon: subtítulos blancos de 1–2 palabras al 68 %, HD o 2K."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from functools import lru_cache

from PIL import Image, ImageFont
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from finish_psx import frame_sequence, audio_duration, write_srt, perfil_formato
    import subtitulos
    import subs_carteles
    from toon.subs import BASE_Y
else:
    from .finish_psx import frame_sequence, audio_duration, write_srt, perfil_formato
    from . import subtitulos, subs_carteles
    from .toon.subs import BASE_Y

FORMATO = "cartoon"
_PERFIL = perfil_formato(FORMATO)
# Resoluciones del JSON del formato: «1080» (resolution) y «2k» (resolution_2k).
SIZES = {"1080": tuple(_PERFIL["resolution"]), "2k": tuple(_PERFIL["resolution_2k"])}


@lru_cache(maxsize=16)
def font(size):
    root = Path(__file__).resolve().parents[1] / "recursos/fonts"
    for path in (root / "DejaVuSans-Bold.ttf", root / "Montserrat-700.ttf",
                 root / "Inter-700.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    raise ValueError("Falta una fuente bold: coloca DejaVuSans-Bold.ttf en recursos/fonts")


def subtitle_groups(words):
    groups, current = [], []
    previous_end, sentence_start = 0.0, True
    for word in words:
        start, end = float(word["start"]), float(word["end"])
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError("Cada palabra necesita 0 ≤ start < end finitos")
        if start < previous_end-1e-6:
            raise ValueError("Las palabras deben estar ordenadas y sin solapamientos")
        text = str(word["word"]).strip().lower()
        if len(text.split()) != 1 or "\n" in text:
            raise ValueError("Cada entrada debe contener una palabra")
        if sentence_start:
            for i, char in enumerate(text):
                if char.isalpha():
                    text = text[:i]+char.upper()+text[i+1:]
                    break
        if current and (len(current) == _PERFIL["subs"]["max_words"] or start-previous_end > .3 or sentence_start):
            groups.append({"t0": current[0][0], "t1": current[-1][1], "text": " ".join(x[2] for x in current)})
            current = []
        current.append((start, end, text))
        previous_end, sentence_start = end, text.endswith((".", "?", "!", "…"))
    if current:
        groups.append({"t0": current[0][0], "t1": current[-1][1], "text": " ".join(x[2] for x in current)})
    # Mantiene el subtítulo solo en pausas cortas; nunca inventa texto en silencios largos.
    for a, b in zip(groups, groups[1:]):
        if b["t0"]-a["t1"] <= .3:
            a["t1"] = b["t0"]
    return groups


def subtitle_layer(size, text):
    """Capa del subtítulo cartoon (W07): relleno blanco con contorno negro del 10 % de la letra."""
    p = subtitulos.perfil(FORMATO)
    if font_width(size, text, p) > size[0]*.88:
        raise ValueError(f"Subtítulo demasiado ancho: {text}")
    return subtitulos.capa(size, text, p)


def font_width(size, text, p):
    face = subtitulos.fuente(p, round(size[1]*p["size_fraction"]))
    while face.getlength(text) > size[0]*.84 and face.size > size[1]*.018:
        face = subtitulos.fuente(p, face.size-1)
    return face.getlength(text)


def colocar(size, subtitles, fps, carteles):
    """Desplazamiento vertical (px) de cada subtítulo para no tapar carteles. Devuelve (dys, sin_sitio)."""
    dys, sin_sitio = [], []
    for sub in subtitles:
        primero, ultimo = int(sub["t0"]*fps), int(math.ceil(sub["t1"]*fps))  # cuadros 1..N del render
        rects = subs_carteles.rects_entre(carteles, primero, ultimo)
        if not rects:
            dys.append(0)
            continue
        x0, y0, x1, y1 = subtitle_layer(size, sub["text"]).getbbox()
        caja = (x0/size[0], y0/size[1], x1/size[0], y1/size[1])
        dy, cabe = subs_carteles.elegir_dy(caja, rects, BASE_Y)
        dys.append(round(dy*size[1]))
        if not cabe:
            sin_sitio.append({"text": sub["text"], "t0": sub["t0"], "t1": sub["t1"]})
    return dys, sin_sitio


def desplazar(layer, dy):
    if not dy:
        return layer
    movida = Image.new("RGBA", layer.size)
    movida.paste(layer, (0, dy))
    return movida


def finish_frame(image, time_s, subtitles=(), layers=None):
    if image.size not in SIZES.values():
        raise ValueError("Cartoon exige 1080x1920 o 1440x2560, sin reescalado")
    out = image.convert("RGBA")
    for i, sub in enumerate(subtitles):
        if sub["t0"] <= time_s < sub["t1"]:
            out.alpha_composite(layers[i] if layers else subtitle_layer(image.size, sub["text"]))
            break
    return out.convert("RGB")


def encode(frames_dir, audio, out, fps=None, words=(), resolution="1080"):
    fps = _PERFIL["fps"] if fps is None else fps
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps debe ser positivo y finito")
    size = SIZES[resolution]
    frames, first = frame_sequence(frames_dir)
    if first != 1:
        raise ValueError("La secuencia global debe empezar en el cuadro 1")
    duration = len(frames)/fps
    if audio_duration(audio) > duration+1/fps:
        raise ValueError("El audio supera los planos: alarga el plan y vuelve a renderizar")
    subtitles = subtitle_groups(words)
    if not subtitles or subtitles[-1]["t1"] > duration+1/fps:
        raise ValueError("Faltan palabras o words.json supera los planos")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    carteles = subs_carteles.cargar(Path(frames_dir).parent / "carteles.json")
    dys, sin_sitio = colocar(size, subtitles, fps, carteles)
    fd, temporary = tempfile.mkstemp(prefix=".cartoon-", suffix=".mp4", dir=out.parent)
    os.close(fd)
    # Caché acotada: una capa por subtítulo activo, no cientos de imágenes HD.
    layer, active = None, None
    try:
        with tempfile.TemporaryFile(dir=out.parent) as errors:
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
                   "-video_size", f"{size[0]}x{size[1]}", "-framerate", str(fps), "-i", "pipe:0", "-i", str(audio),
                   "-map", "0:v:0", "-map", "1:a:0", "-af", "apad", "-c:v", "libx264", "-crf", "18",
                   "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                   "-t", str(duration), "-movflags", "+faststart", temporary]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errors)
            try:
                for i, path in enumerate(frames):
                    t = i/fps
                    sub = next((s for s in subtitles if s["t0"] <= t < s["t1"]), None)
                    if sub is not active:
                        layer = desplazar(subtitle_layer(size, sub["text"]), dys[subtitles.index(sub)]) if sub else None
                        active = sub
                    with Image.open(path) as source:
                        if source.size != size:
                            raise ValueError(f"{path.name}: resolución {source.size}, se esperaba {size}")
                        image = source.convert("RGBA")
                        if layer:
                            image.alpha_composite(layer)
                        proc.stdin.write(image.convert("RGB").tobytes())
                proc.stdin.close()
                code = proc.wait()
            except BaseException:
                proc.kill()
                proc.wait()
                raise
            finally:
                if not proc.stdin.closed:
                    try:
                        proc.stdin.close()
                    except BrokenPipeError:
                        pass
            if code:
                errors.seek(0)
                raise ValueError(errors.read().decode(errors="replace")[-800:])
        os.replace(temporary, out)
    finally:
        Path(temporary).unlink(missing_ok=True)
    write_srt(subtitles, out.parent / "subs.srt")
    (Path(frames_dir).parent / "subs_pos.json").write_text(json.dumps(
        {"carteles": bool(carteles), "movidos": [{"text": s["text"], "t0": s["t0"], "dy_px": d}
                                                for s, d in zip(subtitles, dys) if d],
         "sin_sitio": sin_sitio}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"frames": len(frames), "duration": duration, "resolution": list(size)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("frames_dir", type=Path)
    p.add_argument("audio", type=Path)
    p.add_argument("-o", "--out", type=Path)
    p.add_argument("--words", type=Path)
    p.add_argument("--fps", type=float, default=None, help="por defecto, el fps del JSON del formato")
    p.add_argument("--resolution", choices=SIZES, default="1080")
    a = p.parse_args()
    base = a.frames_dir.parent
    try:
        words = json.loads((a.words or base / "words.json").read_text(encoding="utf-8"))
        result = encode(a.frames_dir, a.audio, a.out or base / f"{base.name}_final.mp4", a.fps, words, a.resolution)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f"FALLA: {exc}\n")
    print("PASA — acabado cartoon: " + json.dumps(result))


if __name__ == "__main__":
    main()
