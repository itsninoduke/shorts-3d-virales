#!/usr/bin/env python3
"""Acabado PSX: niveles y texto a 270x480, NEAREST x4 y audio AAC.

El master usa H.264 RGB sin pérdida: la compresión no altera los bloques 4x4.
Solo requiere Pillow, ffmpeg y ffprobe. No llama a servicios externos.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# También funciona bajo python -I, como lo ejecuta studio.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import registro
    import subtitulos
else:
    from . import registro, subtitulos


def perfil_formato(formato, base=None, estilo=None):
    """Perfil del registro. Sin formato explícito, usa el de meta.json del proyecto `base`."""
    if formato is None and base is not None and (Path(base) / "meta.json").exists():
        meta = registro.project_meta(base)
        formato, estilo = meta.get("formato"), estilo or meta.get("estilo")
    return registro.format_settings(formato, registro.load_config(), estilo=estilo)


FORMATO = "low-poly"
_PSX = perfil_formato(FORMATO, estilo="psx")
SIZE = tuple(_PSX["resolution"])                 # cuadro renderizado (270x480)
OUTPUT_SIZE = tuple(registro.get_format(FORMATO)["subs"]["resolution"])   # salida tras NEAREST (1080x1920)
GREEN = (134, 226, 44)
LEVELS = [round(255 * min(1, max(0, (i / 255 - 0.13) / 0.84))) for i in range(256)]


TOPE_BLANCOS = 0.955   # W56: tope de blancos del armado; qa_look pide luma_p99 <= 0,97 y el grade lineal deja cielos a 0,976
CAP_LEVELS = [round(i * TOPE_BLANCOS) for i in range(256)]


def cap_blancos(image):
    """Comprime linealmente el rango para que ningún canal pase de TOPE_BLANCOS*255; corrige luma_p99 sin re-render."""
    return image.convert("RGB").point(CAP_LEVELS * 3)


def grade_image(image):
    """Transformación lineal de niveles sobre RGB normalizado; sin curva gamma."""
    return image.convert("RGB").point(LEVELS * 3)


@lru_cache(maxsize=8)
def font(size):
    root = Path(__file__).resolve().parents[1]
    candidates = [
        root / "recursos/fonts/Verdana-Bold.ttf",
        Path("/System/Library/Fonts/Supplemental/Verdana Bold.ttf"),
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/verdanab.ttf",
        "Verdana Bold.ttf", "verdanab.ttf",
        root / "recursos/fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(str(candidate), size=size)
        except OSError:
            continue
    raise ValueError("Falta Verdana Bold o DejaVu Sans Bold; coloca la fuente en recursos/fonts/")


def read_list(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list) or any(not isinstance(x, dict) for x in value):
        raise ValueError(f"{path}: se esperaba una lista de objetos")
    return value


def interval(item, a, b):
    start, end = float(item[a]), float(item[b])
    if not math.isfinite(start) or not math.isfinite(end) or not 0 <= start < end:
        raise ValueError(f"Intervalo inválido: {a}={start}, {b}={end}")
    return start, end


DEBILES = {"de", "del", "a", "al", "la", "el", "lo", "los", "las", "un", "una", "unos", "unas", "que", "y", "o", "e", "con",
           "por", "en", "su", "tu", "mi", "sus", "tus", "como", "si", "se", "te", "me", "para", "sin", "sobre", "ni",
           "pero", "porque", "cuando", "es", "son", "no"}


def _cerrar(current, groups):
    groups.append({"t0": current[0]["t0"], "t1": current[-1]["t1"], "text": " ".join(w["text"] for w in current)})


def subtitle_groups(words):
    """1–5 palabras, 10 px, ancho máximo 135 px incluyendo el contorno.

    v2: corta por frase y pausa de whisper (coma, punto o hueco > 0,18 s) y no deja un grupo terminando en
    artículo, preposición o conjunción: esas palabras pasan al grupo siguiente."""
    face = font(10)
    groups, current = [], []
    previous_start = -1
    for word in words:
        start, end = interval(word, "start", "end")
        if start < previous_start:
            raise ValueError("words.json debe estar ordenado por start")
        previous_start = start
        text = " ".join(str(word["word"]).lower().split())
        if not text:
            continue
        if len(text.split()) != 1:
            raise ValueError("Cada entrada de words.json debe contener una palabra")
        if face.getbbox(text)[2] - face.getbbox(text)[0] + 2 > 135:
            raise ValueError(f"Palabra demasiado ancha a 10 px: {text}")
        candidate = " ".join([w["text"] for w in current] + [text])
        bbox = face.getbbox(candidate)
        pausa = current and (start - current[-1]["t1"] > 0.18
                             or current[-1]["text"].endswith((".", "?", "!", ";", ",", ":")))
        lleno = current and (len(current) == 5 or bbox[2] - bbox[0] + 2 > 135)
        if pausa or lleno:
            llevar = []
            if not pausa:                               # corte forzado: las palabras débiles viajan al grupo siguiente
                while len(current) > 1 and current[-1]["text"].strip(".,;:?!").lower() in DEBILES:
                    llevar.insert(0, current.pop())
            _cerrar(current, groups)
            current = llevar
        current.append({"t0": start, "t1": end, "text": text})
    if current:
        _cerrar(current, groups)
    return groups


def validate_labels(labels):
    for label in labels:
        interval(label, "t0", "t1")
        if label["style"] not in ("cap", "top", "label", "dato", "velo"):
            raise ValueError(f"Estilo de texto desconocido: {label['style']}")
        if label["style"] == "label" and not all(k in label for k in ("x", "y")):
            raise ValueError("El estilo label necesita x e y entre 0 y 1")
        for key in ("x", "y"):
            if key in label and not 0 <= float(label[key]) <= 1:
                raise ValueError(f"{key} debe estar entre 0 y 1")
        if not isinstance(label["text"], str) or not label["text"].strip():
            raise ValueError("El rótulo necesita text no vacío")
    return labels


OUTLINE = (24, 44, 12)


def _pop(dt):
    """Entrada del rótulo: nace al 55 %, pasa de largo (115 %) a los 0,10 s y asienta al 100 % a los 0,20 s."""
    if dt >= .20:
        return 1.0
    if dt < .10:
        return .55 + .60 * (dt / .10)
    return 1.15 - .15 * ((dt - .10) / .10)


def _rotulo_grande(result, label, dt):
    """Rótulo de dato como capa 2D: verde con contorno oscuro y entrada con rebote. y/x opcionales (fracciones)."""
    size = int(label.get("size", 20))
    text = label["text"]
    fnt = font(size)
    while size > 10 and fnt.getlength(text) > 250:
        size -= 1
        fnt = font(size)
    pad = 4
    w, h = int(fnt.getlength(text)) + 2 * pad, int(size * 1.35) + 2 * pad
    capa = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    d.text((w / 2, pad), text, font=fnt, fill=label.get("color", GREEN) if label["style"] != "top" else "white",
           anchor="mt", stroke_width=2 if label["style"] != "top" else 1, stroke_fill=OUTLINE)
    k = _pop(dt)
    if k != 1.0:
        capa = capa.resize((max(1, round(w * k)), max(1, round(h * k))), Image.Resampling.NEAREST)
    cx = 270 * float(label.get("x", .5))
    top = 480 * float(label.get("y", .165 if label["style"] == "dato" else .085))
    cy = top + h / 2
    result = result.convert("RGBA")
    result.alpha_composite(capa, (int(cx - capa.width / 2), int(cy - capa.height / 2)))
    return result.convert("RGB")


def _velocimetro(result, label, time_s):
    """Velocímetro como capa 2D (plano 41): esfera gris oscura, marcas, números 0-160 y aguja naranja que sube a `vmax`."""
    import math as _m
    S = 4
    cx, cy, r = float(label["cx"]), float(label["cy"]), float(label["r"])
    t0, t1 = float(label["t0"]), float(label["t1"])
    u = min(1.0, max(0.0, (time_s - t0) / max(1e-6, (t1 - t0) * .8)))
    val = float(label.get("vmax", 120)) * (1 - (1 - u) ** 3)
    W, H = 270 * S, 480 * S
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    C = (cx * S, cy * S); R = r * S

    def pt(rad, v):
        a = _m.radians(225 - v / 160 * 270)
        return (C[0] + rad * _m.cos(a), C[1] - rad * _m.sin(a))
    d.ellipse([C[0] - R, C[1] - R, C[0] + R, C[1] + R], fill=(38, 40, 42, 255))
    d.ellipse([C[0] - R * .94, C[1] - R * .94, C[0] + R * .94, C[1] + R * .94], fill=(78, 80, 83, 255))
    d.ellipse([C[0] - R * .90, C[1] - R * .90, C[0] + R * .90, C[1] + R * .90], fill=(70, 72, 75, 255))
    for v in range(0, 161, 10):
        mayor = v % 40 == 0
        d.line([pt(R * (.76 if mayor else .82), v), pt(R * .88, v)], fill=(235, 235, 235, 255) if mayor else (190, 190, 190, 255),
               width=int(S * (1.6 if mayor else 1)))
    fnt = font(int(max(9, r * .17)) * S)
    for v in range(0, 161, 40):
        x, y = pt(R * .62, v)
        d.text((x, y), str(v), font=fnt, fill=(240, 240, 240, 255), anchor="mm")
    tip = pt(R * .80, val); tail = pt(-R * .12, val)
    d.line([tail, tip], fill=(236, 128, 40, 255), width=int(S * 2.4))
    d.ellipse([C[0] - 4 * S, C[1] - 4 * S, C[0] + 4 * S, C[1] + 4 * S], fill=(48, 50, 52, 255))
    capa = capa.resize((270, 480), Image.Resampling.BOX)
    result = result.convert("RGBA")
    result.alpha_composite(capa)
    return result.convert("RGB")


def draw_text(image, time_s, subtitles=(), labels=()):
    result = image.convert("RGB").copy()
    draw = ImageDraw.Draw(result)
    for label in labels:
        if not float(label["t0"]) <= time_s < float(label["t1"]):
            continue
        style = label["style"]
        if style == "velo":
            result = _velocimetro(result, label, time_s)
            draw = ImageDraw.Draw(result)
            continue
        if style in ("dato", "top") and label.get("grande"):
            result = _rotulo_grande(result, label, time_s - float(label["t0"]))
            draw = ImageDraw.Draw(result)
            continue
        if style == "cap":
            pos, size, color, anchor = (270 * .078, 480 * .139), 13.5, GREEN, "lt"
        elif style == "top":
            pos, size, color, anchor = (135, 480 * .085), 12, "white", "mt"
        elif style == "dato":
            # ref_23 PSX: borde superior del dato a ~16,5%, centrado sobre el objeto.
            pos, size, color, anchor = (135, 480 * .165), 19, GREEN, "mt"
            while size > 10 and font(size).getlength(label["text"]) > 248:
                size -= 1
        else:
            pos = (270 * float(label["x"]), 480 * float(label["y"]))
            size, color, anchor = 19, GREEN, "lt"
        content = label["text"] if style == "dato" else label["text"].upper()
        draw.text(pos, content, font=font(size), fill=color, anchor=anchor)
    for sub in subtitles:
        if sub["t0"] <= time_s < sub["t1"]:
            capa = subtitulos.capa(SIZE, sub["text"], {"anchor_y": .70}, fill="#E6F000", stroke_fill=(25, 28, 12),
                                   stroke_px=1, face=font(10), anchor="ms")
            result = result.convert("RGBA")
            result.alpha_composite(capa)
            result = result.convert("RGB")
            break
    return result


def finish_frame(image, time_s, subtitles=(), labels=(), grade=True, upscale=True):
    if image.size != SIZE:
        raise ValueError(f"PSX exige cuadros 270x480, recibido {image.size}")
    image = cap_blancos(grade_image(image)) if grade else image.convert("RGB")
    image = draw_text(image, time_s, subtitles, labels)
    return image.resize(OUTPUT_SIZE, Image.Resampling.NEAREST) if upscale else image


def frame_sequence(directory):
    parsed = []
    for path in Path(directory).glob("*.png"):
        match = re.fullmatch(r"(.*?)(\d+)", path.stem)
        if not match:
            raise ValueError(f"Nombre de cuadro sin número: {path.name}")
        parsed.append((int(match[2]), match[1], path))
    parsed.sort()
    if not parsed:
        raise ValueError(f"Sin cuadros PNG en {directory}")
    first, prefix, _ = parsed[0]
    for i, (number, name, _) in enumerate(parsed):
        if name != prefix or number != first + i:
            raise ValueError("La secuencia debe ser contigua, con un único prefijo y sin duplicados")
    return [p for _, _, p in parsed], first


def shot_ranges(shots, fps):
    ranges = []
    for shot in shots:
        if "start_frame" in shot and "end_frame" in shot:
            start, end = (int(shot["start_frame"]) - 1) / fps, int(shot["end_frame"]) / fps
        else:
            start, end = interval(shot, "start_s", "end_s")
        if not 0 <= start < end or (ranges and abs(start - ranges[-1][1]) > 1e-6):
            raise ValueError("shots.json debe contener intervalos ordenados y contiguos")
        if not isinstance(shot.get("grade", True), bool):
            raise ValueError("grade debe ser true o false")
        ranges.append((start, end, shot.get("grade", True)))
    return ranges


def grade_at(time_s, ranges):
    if not ranges:
        return True
    for start, end, grade in ranges:
        if start <= time_s < end:
            return grade
    raise ValueError(f"shots.json no cubre el cuadro en {time_s:.3f}s")


def audio_duration(path):
    proc = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                           "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError(f"ffprobe: {proc.stderr[-500:]}")
    data = json.loads(proc.stdout)
    if not any(s.get("codec_type") == "audio" for s in data.get("streams", [])):
        raise ValueError(f"No hay audio en {path}")
    duration = float(data["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Duración de audio inválida")
    return duration


def write_srt(subtitles, path):
    def stamp(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    path.write_text("\n".join(f"{i}\n{stamp(s['t0'])} --> {stamp(s['t1'])}\n{s['text']}\n"
                              for i, s in enumerate(subtitles, 1)), encoding="utf-8")


FINAL_ESCALA = 6   # entrega: x6 = 1620x2880 (revisión x4). Nunca escala no entera.


def tamano_salida(final=False):
    return (SIZE[0] * FINAL_ESCALA, SIZE[1] * FINAL_ESCALA) if final else OUTPUT_SIZE


def encode(frames_dir, audio, out, fps=None, words=(), labels=(), shots=(), final=False):
    """final=True: 1620x2880, H.264 yuv420p CRF 15 preset slow (entrega); si no, revisión x4 sin pérdida."""
    OUT = tamano_salida(final)
    fps = _PSX["fps"] if fps is None else fps
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps debe ser positivo")
    frames, first = frame_sequence(frames_dir)
    if shots and first != 1:
        raise ValueError("Con shots.json la secuencia global debe empezar en el cuadro 1")
    subtitles = subtitle_groups(words) if words else []
    validate_labels(labels)
    ranges = shot_ranges(shots, fps)
    # Valida todos los cuadros antes de abrir el codificador.
    grades = [grade_at(i / fps, ranges) for i in range(len(frames))]
    total = max(len(frames), math.ceil(audio_duration(audio) * fps))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".psx-", suffix=".mp4", dir=out.parent)
    os.close(fd)
    try:
        with tempfile.TemporaryFile(dir=out.parent) as errors:
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
                   "-video_size", f"{SIZE[0]}x{SIZE[1]}", "-framerate", str(fps), "-i", "pipe:0", "-i", str(audio),
                   "-map", "0:v:0", "-map", "1:a:0", "-vf", f"scale={OUT[0]}:{OUT[1]}:flags=neighbor,setsar=1",
                   *(("-c:v", "libx264", "-crf", "15", "-preset", "slow", "-pix_fmt", "yuv420p") if final else
                     ("-c:v", "libx264rgb", "-crf", "0", "-preset", "fast", "-pix_fmt", "rgb24")),
                   "-c:a", "aac", "-b:a", "192k", "-t", str(total / fps), "-movflags", "+faststart", temporary]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errors)
            try:
                last = None
                for i in range(total):
                    if i < len(frames):
                        with Image.open(frames[i]) as source:
                            last = source.convert("RGB")
                    image = finish_frame(last, i / fps, subtitles, labels,
                                         grade=grades[min(i, len(frames) - 1)], upscale=False)
                    proc.stdin.write(image.tobytes())
                proc.stdin.close()
                code = proc.wait()
            except BrokenPipeError:
                proc.wait()
                errors.seek(0)
                raise ValueError(f"ffmpeg: {errors.read().decode(errors='replace')[-1500:]}") from None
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
                raise ValueError(f"ffmpeg: {errors.read().decode(errors='replace')[-1500:]}")
        os.replace(temporary, out)
    finally:
        Path(temporary).unlink(missing_ok=True)
    write_srt(subtitles, out.parent / "subs.srt")
    return {"frames": total, "fps": fps, "duration": total / fps, "output": str(out)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames_dir", type=Path)
    parser.add_argument("audio", type=Path)
    parser.add_argument("-o", "--out", type=Path)
    parser.add_argument("--estilo", choices=["psx"], default="psx")
    parser.add_argument("--fps", type=float, default=None, help="por defecto, el fps del JSON del formato")
    parser.add_argument("--words", type=Path)
    parser.add_argument("--text", type=Path)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--final", action="store_true", help="1620x2880 (x6), CRF 15, preset slow")
    args = parser.parse_args()
    base = args.frames_dir.parent
    def optional_list(explicit, name):
        path = explicit or base / name
        return read_list(path) if explicit or path.exists() else []
    try:
        result = encode(args.frames_dir, args.audio, args.out or base / f"{base.name}_final.mp4",
                        args.fps, optional_list(args.words, "words.json"),
                        optional_list(args.text, "text.json"), optional_list(args.shots, "shots.json"), final=args.final)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"FALLA: {exc}\n")
    print(f"PSX: {result['frames']} cuadros, {tamano_salida(args.final)[0]}x{tamano_salida(args.final)[1]}, {result['duration']:.3f}s → {result['output']}")


if __name__ == "__main__":
    main()
