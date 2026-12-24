#!/usr/bin/env python3
"""Monta clips locales con ffmpeg; no genera voz ni consulta APIs."""
import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline import ffmpeg_ruta
from pipeline.ia_video import aprobacion, variedad_ia
from pipeline.ia_video.common import (FADE, FPS, ROOT, clip_name, load_project, local_path, loudness, lufs_objetivo,
                                      probe, run, timeline, write_json)
from pipeline.ia_video.guion import check_sync
from pipeline.ia_video.musica import ensure_track
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

FONT = ROOT / "recursos/fonts/Montserrat-700.ttf"
# Estilos de subtítulo: la micro-historia lleva el título-pie en Montserrat bold; el micro-drama, el diálogo en
# serif blanca pequeña SIN caja (ni fondo opaco ni borde grueso), solo una sombra suave para leerse sobre cualquier fondo.
ESTILOS = {
    "historia": {"fuente": ROOT / "recursos/fonts/Lato-700.ttf", "familia": "Lato", "tam": 62, "negrita": -1, "borde": 4, "sombra": 3},
    "drama": {"fuente": ROOT / "recursos/fonts/Source-Serif-4-400.ttf", "familia": "Source Serif 4", "tam": 52,
              "negrita": 0, "borde": 0, "sombra": 1},
}


def estilo_de(plan):
    return "drama" if plan["formato"] == "micro-drama-cine" else "historia"


def subtitle_events(plan):
    ranges = timeline(plan)
    if plan["formato"] == "micro-historia-3d":
        return [{"inicio": 0, "fin": ranges[-1]["fin"], "texto": plan["titulo_pie"]}]
    events = []
    for shot, span in zip(plan["planos"], ranges):
        for cue in shot.get("dialogos", []):
            events.append({"inicio": span["inicio"] + cue["inicio"],
                           "fin": span["inicio"] + cue["fin"], "texto": cue["texto"][1:-1]})
        if shot.get("narracion"):   # voz en off: se subtitula igual, pero ninguna boca la dice (qa_lipsync)
            cue = shot["narracion"]
            events.append({"inicio": span["inicio"] + cue["inicio"],
                           "fin": span["inicio"] + cue["fin"], "texto": cue["texto"]})
    events.sort(key=lambda e: e["inicio"])
    if any(a["fin"] > b["inicio"] for a, b in zip(events, events[1:])):
        raise ValueError("Los subtítulos se solapan; ajusta los diálogos y los fundidos")
    return events


def wrap_text(text, estilo="historia"):
    from PIL import ImageFont
    font = ImageFont.truetype(str(ESTILOS[estilo]["fuente"]), ESTILOS[estilo]["tam"])
    lines, current = [], ""
    for word in text.split():
        if font.getlength(word) > 880:
            raise ValueError("Palabra demasiado ancha para el subtítulo")
        candidate = f"{current} {word}".strip()
        if current and font.getlength(candidate) > 880:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    if len(lines) > 3:
        raise ValueError("Subtítulo demasiado largo: abrevia el pie o divide el diálogo")
    # El texto del alumno no puede inyectar etiquetas ASS.
    return r"\N".join(lines).replace("{", "(").replace("}", ")")


def write_subtitles(events, directory, estilo="historia"):
    st = ESTILOS[estilo]
    def stamp(t, ass=False):
        ticks = round(t * (100 if ass else 1000))
        scale = 100 if ass else 1000
        h, m, s, rest = ticks // (3600 * scale), ticks // (60 * scale) % 60, ticks // scale % 60, ticks % scale
        return f"{h}:{m:02d}:{s:02d}.{rest:02d}" if ass else f"{h:02d}:{m:02d}:{s:02d},{rest:03d}"
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Historia,{familia},{tam},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,{negrita},0,0,0,100,100,0,0,1,{borde},{sombra},5,100,100,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""".format(**st)
    ass, srt = [], []
    for i, event in enumerate(events, 1):
        clean = event["texto"].replace("\\", "／").replace("\n", " ")
        line = wrap_text(clean, estilo)
        ass.append(f"Dialogue: 0,{stamp(event['inicio'], True)},{stamp(event['fin'], True)},Historia,,0,0,0,,"
                   + r"{\pos(540,1300)\blur0.6}" + line)
        srt.append(f"{i}\n{stamp(event['inicio'])} --> {stamp(event['fin'])}\n{event['texto']}\n")
    (directory / "subs.ass").write_text(header + "\n".join(ass) + "\n", encoding="utf-8")
    (directory / "subs.srt").write_text("\n".join(srt), encoding="utf-8")


def video_graph(plan):
    """Transiciones de entrada: fundido de seis frames solapa 0,2 s; corte no solapa."""
    graph = [f"[{i}:v]settb=1/{FPS},setpts=PTS-STARTPTS[v{i}]" for i in range(len(plan["planos"]))]
    current, elapsed = "v0", plan["planos"][0]["duracion"]
    for i, shot in enumerate(plan["planos"][1:], 1):
        tag = f"join{i}"
        if shot.get("transicion", "corte") == "fundido":
            graph.append(f"[{current}][v{i}]xfade=transition=fade:duration={FADE}:offset={elapsed - FADE:.6f}[{tag}]")
            elapsed -= FADE
        else:
            graph.append(f"[{current}][v{i}]concat=n=2:v=1:a=0[{tag}]")
        # concat cambia el timebase; xfade exige timebase idéntico.
        graph.append(f"[{tag}]settb=1/{FPS},setpts=PTS-STARTPTS[tb{i}]")
        current = f"tb{i}"
        elapsed += shot["duracion"]
    return graph, current


def audio_mix(plan, base, work, music):
    ranges = timeline(plan)
    total = ranges[-1]["fin"]
    inputs = ["-stream_loop", "-1", "-i", str(music)]
    graph = [f"[0:a]aresample=48000,aformat=channel_layouts=stereo,atrim=duration={total},asetpts=PTS-STARTPTS[music]"]
    voices = []
    for shot, span in zip(plan["planos"], ranges):
        if not shot.get("voz"):
            continue
        voice = local_path(base, shot["voz"])
        data = probe(voice)
        if not any(s["codec_type"] == "audio" for s in data["streams"]):
            raise ValueError(f"Plano {shot['plano']}: el archivo de voz no tiene audio")
        duration = float(data["format"]["duration"])
        if not math.isfinite(duration) or duration > shot["duracion"] + 1 / FPS:
            raise ValueError(f"Plano {shot['plano']}: la voz no cabe; alinéala dentro del plano")
        voice_lufs = float(loudness(voice)["input_i"])
        if not math.isfinite(voice_lufs):
            raise ValueError(f"Plano {shot['plano']}: el archivo de voz está en silencio")
        voice_gain = -18 - voice_lufs + shot.get("voz_offset_db", 0)
        n = len(voices) + 1
        inputs += ["-i", str(voice)]
        delay = round(span["inicio"] * 1000)
        graph.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,"
                     f"atrim=duration={shot['duracion']},asetpts=PTS-STARTPTS,volume={voice_gain:.4f}dB,adelay={delay}:all=1,"
                     f"apad=whole_dur={total},atrim=duration={total}[voice{n}]")
        voices.append(f"[voice{n}]")
    if voices:
        graph.append("".join(voices) + f"amix=inputs={len(voices)}:normalize=0:duration=longest[voices]")
        graph.append("[voices]asplit=2[spoken][side]")
        graph.append("[music]volume=0.22[bed]")
        graph.append("[bed][side]sidechaincompress=threshold=0.015:ratio=8:attack=15:release=300[ducked]")
        graph.append("[ducked][spoken]amix=inputs=2:normalize=0:duration=longest[mix]")
    else:
        # El diálogo sin WAV sigue siendo visible; también baja la música en sus intervalos.
        ranges_dialogue = [(span["inicio"] + cue["inicio"], span["inicio"] + cue["fin"])
                           for shot, span in zip(plan["planos"], ranges) for cue in shot.get("dialogos", [])]
        enable = "+".join(f"between(t,{a:.6f},{b:.6f})" for a, b in ranges_dialogue)
        graph.append(f"[music]volume=0.25:enable='{enable}'[mix]" if enable else "[music]anull[mix]")
    graph.append(f"[mix]atrim=duration={total},afade=t=in:d=0.1,afade=t=out:st={total - .5}:d=0.5[out]")
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex_threads", "1", "-filter_complex", ";".join(graph),
         "-map", "[out]", "-ar", "48000", work / "premix.wav"])
    measured = loudness(work / "premix.wav")
    if not math.isfinite(float(measured["input_i"])):
        raise ValueError("La mezcla está en silencio; no se puede normalizar")
    norm = ("loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:"
            f"measured_I={measured['input_i']}:measured_TP={measured['input_tp']}:"
            f"measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}:"
            f"offset={measured['target_offset']}")
    run(["ffmpeg", "-v", "error", "-y", "-i", work / "premix.wav", "-af", norm, "-ar", "48000", work / "mix.wav"])
    return work / "mix.wav"


def assemble(base, out=None, music_directory=None, sin_aprobacion=False):
    base = Path(base).resolve()
    plan, _ = load_project(base)
    check_sync(base, plan)
    # Puerta de aprobación (escena de prueba → sí → lote) y variedad de fotogramas iniciales ya generados.
    aprobacion.requerir(base, sin_aprobacion)
    repeated, _ = variedad_ia.check_imagenes(base, variedad_ia.normalizar_planos(plan))
    if repeated:
        raise ValueError("Variedad de fotogramas: " + "; ".join(repeated))
    events = subtitle_events(plan)
    estilo = estilo_de(plan)
    if not ESTILOS[estilo]["fuente"].is_file():
        raise ValueError(f"Falta la fuente de subtítulos: {ESTILOS[estilo]['fuente'].name}")
    total = timeline(plan)[-1]["fin"]
    out = Path(out).resolve() if out else base / f"{base.name}_final.mp4"
    if not out.is_relative_to(base):
        raise ValueError("La salida debe estar dentro del short")
    if out.suffix.lower() != ".mp4" or out.parent == base / "clips":
        raise ValueError("Usa una salida MP4 fuera de clips/")
    clips = []
    for shot in plan["planos"]:
        clip = local_path(base, clip_name(shot))
        data = probe(clip)
        video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
        if not video:
            raise ValueError(f"Sin video: {clip.name}")
        available = float(video.get("duration", data["format"]["duration"]))
        needed = shot.get("recorte_inicio", 0) + shot["duracion"]
        if shot.get("clip_override"):
            # Plano regenerado aparte: su cola se congela (la cara ya cerró la boca) hasta cubrir la duración del plan.
            needed = shot.get("clip_recorte", 0) + min(shot["duracion"], available - shot.get("clip_recorte", 0))
        if not math.isfinite(available) or available + 1 / FPS < needed:
            raise ValueError(f"Clip {clip.name} demasiado corto: {available:g} s; se necesitan {needed:g} s")
        clips.append(clip)
    music = ensure_track(music_directory or ROOT / "recursos/musica-cc0/ia-video", plan.get("musica_emocion", plan["planos"][0]["emocion"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    if not ffmpeg_ruta.preparar():
        raise ValueError(ffmpeg_ruta.SIN_SUBTITULOS)
    warnings = [f"Plano {s['plano']}: diálogo subtitulado sin voz local" for s in plan["planos"] if s.get("dialogos") and not s.get("voz")]
    with tempfile.TemporaryDirectory(prefix=".montaje-", dir=base) as tmp:
        work = Path(tmp)
        (work / "fonts").mkdir()
        shutil.copyfile(ESTILOS[estilo]["fuente"], work / "fonts/font.ttf")
        write_subtitles(events, work, estilo)
        normalized = []
        for shot, clip in zip(plan["planos"], clips):
            target = work / f"clip-{shot['plano']:02d}.mp4"
            run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-an", "-vf",
                 f"trim=start={shot.get('clip_recorte', shot.get('recorte_inicio', 0))}:duration={shot['duracion']},setpts=PTS-STARTPTS,"
                 + ("tpad=stop_mode=clone:stop_duration=2,trim=duration=" + f"{shot['duracion']}" + ",setpts=PTS-STARTPTS,"
                    if shot.get("clip_override") else "") +
                 "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p",
                 "-frames:v", round(shot["duracion"] * FPS), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-threads", "2", target])
            normalized += ["-i", str(target)]
        graph, tag = video_graph(plan)
        graph.append(f"[{tag}]ass=filename=subs.ass:fontsdir=fonts[out]")
        audio = audio_mix(plan, base, work, music)
        run(["ffmpeg", "-v", "error", "-y", *normalized, "-i", audio, "-filter_complex_threads", "1",
             "-filter_complex", ";".join(graph), "-map", "[out]", "-map", f"{len(clips)}:a:0", "-t", total,
             "-r", FPS, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-threads", "2", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", work / "final.mp4"], cwd=work)
        final_lufs = float(loudness(work / "final.mp4")["input_i"])
        diana = lufs_objetivo(plan)
        if not math.isfinite(final_lufs) or abs(final_lufs - diana["target"]) > diana["tol"]:
            raise ValueError(f"Audio final {final_lufs} LUFS fuera de {diana['target']:g} ±{diana['tol']:g}")
        (work / "final.mp4").replace(out)
        for name in ("subs.ass", "subs.srt", "mix.wav"):
            shutil.copyfile(work / name, base / name)
    result = {"salida": str(out), "duracion": total, "fps": FPS, "resolucion": [1080, 1920],
              "lufs": final_lufs, "musica": str(music), "planos": timeline(plan), "avisos": warnings}
    write_json(base / "montaje.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("short", type=Path)
    parser.add_argument("-o", "--out", type=Path)
    parser.add_argument("--sin-aprobacion", action="store_true",
                        help="solo para corridas automáticas explícitas; queda registrado en .gates/sin_aprobacion.json")
    args = parser.parse_args()
    try:
        result = assemble(args.short, args.out, sin_aprobacion=args.sin_aprobacion)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"FALLA: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
