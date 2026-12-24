#!/usr/bin/env python3
"""Mezcla voz + música (auto-ducked) + SFX en mix.wav.

Música: cama 16 dB bajo la voz (ganancia relativa, medida en LUFS).
SFX: se colocan en timestamps definidos en sfx_hits.json.
Final: cola de silencio de voz (--cola, 0.5 s) con fundido de música y SFX (--fade, 1.2 s):
  el short no se corta en seco con la música sonando.
Master: ganancia + limitador con sobremuestreo x4 a -2 dBFS (true peak <= -1 dBTP también tras
  el AAC del mp4; un limitador a 48 kHz solo ve picos de muestra y deja pasar -0.1 dBTP), iterando hasta quedar dentro de la diana del formato
  (audio.target_lufs ± qa.lufs.tol, registro.loudness; sin --perfil, config.json -10.4 ± 0.5). La misma diana y tolerancia
  que miden qa_short.py y finish_gate.py.

Stems (--stems DIR): voice.wav, music.wav y sfx/NN_nombre.wav, todos con la ganancia final del
master aplicada y la misma duración; sumados dan mix.wav ± 0,5 dB.
Perfil (--perfil <formato>): música y diana de loudness por formato (recursos/sfx-reglas.json);
--lufs -14 baja la diana al estándar de plataforma. --crujiente: voz de micro barato (recorta sobre 3,4 kHz).
Los SFX se limitan para que su pico quede >= 6 dB bajo el pico de la voz.

sfx_hits.json format:
[
  {"file": "transiciones/whoosh_01.wav", "time": 2.5, "gain": 0},
  {"file": "ui/pop_01.wav", "time": 5.0, "gain": -3}
]
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # studio.py lo lanza con python -I: sin esto no encuentra sfx_plan
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def silencio_final(wav: Path, ruido="-45dB", d=0.05) -> float:
    """Segundos de silencio al final del archivo (0 si no termina en silencio)."""
    import re
    dur = get_duration(wav)
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(wav), "-af", f"silencedetect=noise={ruido}:d={d}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    inicios = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", r.stderr)]
    fines = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", r.stderr)]
    # el último silencio llega hasta el final del archivo: sin silence_end, o con uno pegado a la duración
    if inicios and (len(inicios) > len(fines) or fines[-1] >= dur - 0.06):
        return max(0.0, dur - max(0.0, inicios[-1]))
    return 0.0


def recortar_silencio_final(voice: Path, destino: Path, maximo: float = 0.3) -> Path:
    """Si la voz trae más de `maximo` s de silencio al final, la recorta a speech + `maximo` (la cola la fija --cola).
    Así qa_short (cola <= 1,5 s) no choca con la duración mínima cuando el TTS entrega aire de sobra."""
    sobra = silencio_final(voice) - maximo
    if sobra <= 0.02:
        return voice
    nuevo = get_duration(voice) - sobra
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-t", f"{nuevo:.3f}", str(destino)], check=True)
    print(f"Voz: silencio final recortado {sobra:.2f}s (queda {maximo:.2f}s)", file=sys.stderr)
    return destino


def get_duration(wav: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(wav)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        sys.exit(f"ffprobe falló en {wav}")
    return float(r.stdout.strip())


def measure_true_peak(wav: Path) -> float | None:
    """True peak (dBTP) según loudnorm (sobremuestrea x4, como la norma EBU R128)."""
    r = subprocess.run(
        ["ffmpeg", "-i", str(wav), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        return float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_tp"])
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


def measure_lufs(wav: Path) -> float:
    r = subprocess.run(
        ["ffmpeg", "-i", str(wav), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    for line in r.stderr.split("\n"):
        if '"input_i"' in line:
            val = line.split(":")[1].strip().strip('",')
            try:
                return float(val)
            except ValueError:
                pass
    return -23.0


def _render_stems(carpeta, inputs, src_parts, stem_tags, gain, total):
    parts = list(src_parts)
    maps = []
    for tag, rel in stem_tags:
        parts.append(f"[{tag}]apad=whole_dur={total:.3f},atrim=0:{total:.3f},volume={gain:.2f}dB[o_{tag}]")
        maps += ["-map", f"[o_{tag}]", "-ar", "48000", "-c:a", "pcm_f32le", str(carpeta / f"{rel}.wav")]
    r = subprocess.run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), *maps],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló en stems:\n{r.stderr[-800:]}")


def suma_lufs(carpeta, stem_tags):
    ins, n = [], 0
    for _, rel in stem_tags:
        ins += ["-i", str(carpeta / f"{rel}.wav")]
        n += 1
    r = subprocess.run(["ffmpeg", "-y", *ins, "-filter_complex", f"amix=inputs={n}:normalize=0:duration=longest",
                        "-c:a", "pcm_f32le", str(carpeta / "_suma.wav")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló sumando stems:\n{r.stderr[-400:]}")
    v = measure_lufs(carpeta / "_suma.wav")
    (carpeta / "_suma.wav").unlink()
    return v


DIST = {"near": (0.0, None), "mid": (-4.5, 7000), "far": (-10.5, 5000)}   # la mitad de la caída real


def forma_sfx(hit, prof):
    """Filtros por evento del perfil low-poly (W20, §2.13): whoosh +4 dB con ventana de 0,22 s y paso bajo 9 kHz;
    resto con paso bajo 8 kHz, máx. 0,25 s (o `dur` si el gag la permite), fundido 0,08 s; recorte global -3,5 dB;
    bus retro a 22,05 kHz y envío mínimo a una reverb de sala corta. Devuelve (cadena_de_filtros, ganancia_extra_db)."""
    if not prof or "sfx_recorte_db" not in prof:
        return "", 0.0
    es_whoosh = "whoosh" in str(hit.get("file", "")).lower()
    fade = float(prof.get("evento_fade_s", 0.08))
    if es_whoosh:
        dur, lp, extra = float(prof["whoosh_ventana_s"]), prof["whoosh_lp_hz"], float(prof["whoosh_db"])
    else:
        dur = float(hit.get("dur") or prof["evento_max_s"])
        lp, extra = prof["evento_lp_hz"], 0.0
    f = (f"lowpass=f={int(lp)},atrim=0:{dur:.3f},afade=t=out:st={max(0.0, dur - fade):.3f}:d={fade:.3f},"
         f"aresample={int(prof['bus_hz'])},aresample=48000,")
    return f, extra + float(prof["sfx_recorte_db"])


def reverb_corta(prof):
    """Cadena de reverb corta con envío 0,03 y retorno -5 dB, como ramas de ffmpeg (None si el perfil no la pide)."""
    if not prof or not prof.get("reverb_envio"):
        return None
    wet = float(prof["reverb_envio"]) * 10 ** (float(prof.get("reverb_retorno_db", -5)) / 20)
    return f"aecho=0.8:0.7:25|45:0.4|0.25,volume={wet:.4f}"


def colocacion(hit):
    """Panorama de potencia constante (tope ±0,6, para móviles) y distancia (near/mid/far) de un SFX."""
    pan = max(-0.6, min(0.6, float(hit.get("pan", 0.0))))
    th = (pan + 1) * math.pi / 4
    db, lp = DIST.get(hit.get("dist") or "near", DIST["near"])
    f = f"aformat=channel_layouts=mono,pan=stereo|c0={math.cos(th):.4f}*c0|c1={math.sin(th):.4f}*c0,"
    if lp:
        f += f"lowpass=f={lp},volume={db}dB,"
    return f


def escribir_stems(carpeta, inputs, src_parts, stem_tags, gain, total, objetivo_lufs):
    """Cada fuente con la ganancia del master, misma duración que mix.wav.

    El limitador del master no se puede repartir por pista; por eso la ganancia de los stems se ajusta
    hasta que su suma mide lo mismo que mix.wav (± 0,5 dB de loudness). Los stems van en float (pueden
    pasar de 0 dBFS); no se usan para entregar, solo para remezclar o para CapCut.
    """
    carpeta = Path(carpeta)
    (carpeta / "sfx").mkdir(parents=True, exist_ok=True)
    for viejo in (carpeta / "sfx").glob("*.wav"):      # stems de una corrida anterior no deben colarse
        viejo.unlink()
    g = gain
    for _ in range(3):
        _render_stems(carpeta, inputs, src_parts, stem_tags, g, total)
        suma = suma_lufs(carpeta, stem_tags)
        if abs(suma - objetivo_lufs) <= 0.1:
            break
        g += objetivo_lufs - suma
    print(f"stems: {len(stem_tags)} pistas en {carpeta} (suma {suma:.1f} LUFS, mix {objetivo_lufs:.1f})", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description="Mezcla voz + música + SFX")
    p.add_argument("voice", help="archivo de voz (voz_cut.wav)")
    p.add_argument("--music", help="archivo de música (se repite en bucle si es más corto)")
    p.add_argument("--sfx", help="sfx_hits.json con lista de SFX a colocar")
    p.add_argument("--music-gain", type=float, default=-16,
                   help="música en dB RELATIVOS a la voz (default -16: cama 16 dB bajo la voz)")
    p.add_argument("--target-lufs", type=float, default=None, help="LUFS master (default: config.json)")
    p.add_argument("--cola", type=float, default=None,
                   help="segundos después de la última palabra (default config.json tail_s, 0.5)")
    p.add_argument("--fade", type=float, default=None,
                   help="fundido de salida de música y SFX en segundos (default config.json fade_out_s, 1.2)")
    p.add_argument("--perfil", help="formato (low-poly, roblox...): fija música y LUFS según recursos/sfx-reglas.json")
    p.add_argument("--silencio-final", type=float, default=0.3,
                   help="máximo de silencio de la voz tras la última palabra, en s (default 0.3); el resto se recorta antes de medir la cola")
    p.add_argument("--estilo", help="estilo del formato (p. ej. psx): su `audio` manda sobre el del formato")
    p.add_argument("--variante", help="perfil de duración del formato (p. ej. largo): su `audio` manda")
    p.add_argument("--lufs", type=float, default=None, help="alias de --target-lufs (p. ej. -14)")
    p.add_argument("--stems", help="carpeta donde escribir voice.wav, music.wav y sfx/NN_nombre.wav")
    p.add_argument("--crujiente", action="store_true", help="filtro de voz crujiente (corta sobre 3,4 kHz)")
    p.add_argument("--sin-limitar-sfx", action="store_true", help="no bajar los SFX que tapan la voz")
    p.add_argument("-o", "--out", help="salida (default: mix.wav en mismo dir)")
    args = p.parse_args()

    cfg = load_config()
    voice = Path(args.voice)
    if not voice.exists():
        sys.exit(f"No existe: {voice}")

    reglas = prof = None
    if args.perfil:
        import sfx_plan
        reglas = sfx_plan.cargar_reglas()
        prof = sfx_plan.perfil(args.perfil, reglas, estilo=args.estilo, variante=args.variante)
        if args.music_gain == -16 and "--music-gain" not in sys.argv:
            args.music_gain = prof["musica_db"]
        if args.crujiente is False and prof.get("crujiente"):
            args.crujiente = True
    target_lufs = args.lufs or args.target_lufs or (prof or {}).get("target_lufs") or cfg.get("target_lufs", -10.4)
    mono_final = bool((prof or {}).get("mono"))
    bus_retro = bool((prof or {}).get("bus_retro"))
    if (prof or {}).get("sin_musica"):
        args.music = None
    tol = float(cfg.get("lufs_tolerance", 0.5))
    if args.perfil:   # la tolerancia también sale del formato (qa.lufs.tol), igual que en qa_short y finish_gate
        try:
            import registro
            tol = registro.loudness(registro.get_format(args.perfil, estilo=args.estilo, perfil=args.variante),
                                    target_lufs, tol)["tol"]
        except ValueError:
            pass
    out = Path(args.out) if args.out else voice.parent / "mix.wav"
    voice = recortar_silencio_final(voice, out.parent / "_voz_sin_silencio_final.wav", args.silencio_final)
    voice_dur = get_duration(voice)
    cola = args.cola if args.cola is not None else float(cfg.get("tail_s", 0.5))
    fade = args.fade if args.fade is not None else float((prof or {}).get("fade_s", cfg.get("fade_out_s", 1.2)))
    total = voice_dur + cola
    fade_st = max(0.0, total - fade)
    print(f"Voz: {voice_dur:.1f}s + cola {cola:.2f}s = {total:.2f}s (fundido desde {fade_st:.2f}s)",
          file=sys.stderr)

    inputs = ["-i", str(voice)]
    filter_parts = []
    input_idx = 1
    mix_inputs = ["[voice]"]
    sin_reverb = {}   # cadena sin el envío a reverb, para los stems

    # La voz se alarga con silencio hasta el final de la cola (amix usa su duración).
    efecto = (prof or {}).get("efecto_voz")
    voice_fx = ""
    if efecto:
        import guion_dialogo
        voice_fx = guion_dialogo.cadena_voz(efecto)
    crunch = (",highpass=f=250," + ",".join(["lowpass=f=3300:poles=2"] * 6)) if args.crujiente else ""
    if voice_fx:
        filter_parts.append(f"[0:a]aresample=48000,{voice_fx}[vfx]")
        filter_parts.append(f"[vfx]aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[voice]")
    else:
        filter_parts.append(f"[0:a]aresample=48000{crunch},aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[voice]")
    stem_tags = [("voice", "voice")]
    fade_f = f"afade=t=out:st={fade_st:.3f}:d={fade:.3f}"

    # Music (auto-ducked)
    if args.music:
        music = Path(args.music)
        if not music.exists():
            sys.exit(f"No existe música: {music}")
        music_dur = get_duration(music)
        inputs.extend(["-i", str(music)])

        if music_dur < total:
            loop_count = int(total / music_dur) + 1
            music_filter = f"[{input_idx}:a]aloop=loop={loop_count}:size=2e+09,atrim=0:{total:.3f},aresample=48000"
        else:
            music_filter = f"[{input_idx}:a]atrim=0:{total:.3f},aresample=48000"

        # Ganancia relativa: cada pista viene a un volumen distinto; se iguala a la voz.
        music_db = (measure_lufs(voice) + args.music_gain) - measure_lufs(music)
        music_filter += f",aformat=channel_layouts=stereo,volume={music_db:.1f}dB,{fade_f}[music]"
        filter_parts.append(music_filter)
        mix_inputs.append("[music]")
        stem_tags.append(("music", "music"))
        input_idx += 1
        print(f"Música: {music.name} ({music_dur:.1f}s), {args.music_gain} dB bajo la voz "
              f"(ganancia aplicada {music_db:+.1f} dB)", file=sys.stderr)

    # SFX hits
    if args.sfx:
        sfx_path = Path(args.sfx)
        if not sfx_path.exists():
            sys.exit(f"No existe: {sfx_path}")
        sfx_hits = json.loads(sfx_path.read_text(encoding="utf-8"))
        sfx_base = Path(cfg.get("sfx_dir", "../recursos/sfx-cc0"))
        if not sfx_base.is_absolute():
            sfx_base = Path(__file__).resolve().parent / sfx_base

        if not args.sin_limitar_sfx:
            try:
                import sfx_plan
                sfx_plan.limitar_a_voz(sfx_hits, voice, sfx_base)
            except ImportError:
                pass
        for j, hit in enumerate(sfx_hits):
            sfx_file = sfx_base / hit["file"]
            if not sfx_file.exists():
                print(f"AVISO: SFX no encontrado: {sfx_file}", file=sys.stderr)
                continue
            inputs.extend(["-i", str(sfx_file)])
            gain = hit.get("gain", 0)
            delay_ms = int(hit["time"] * 1000)
            tag = f"sfx{j}"
            colocar = colocacion(hit)
            retro = "acrusher=bits=10:mode=log:aa=0.6:mix=0.4," if bus_retro else ""
            recorte = f"atrim=0:{float(hit['dur']):.3f},afade=t=out:st={max(0.0, float(hit['dur']) - 0.08):.3f}:d=0.08," if hit.get("dur") else ""
            forma, extra_db = forma_sfx(hit, prof)
            if forma:
                recorte, gain = forma, gain + extra_db
            filter_parts.append(
                f"[{input_idx}:a]aresample=48000,{recorte}{retro}{colocar}adelay={delay_ms}|{delay_ms},volume={gain}dB,"
                f"apad=whole_dur={total:.3f},atrim=0:{total:.3f},{fade_f}[{tag}]"
            )
            rev = reverb_corta(prof) if forma else None
            sin_reverb[len(filter_parts) - 1] = filter_parts[-1]
            if rev:   # envío a la reverb de sala corta (W20)
                filter_parts[-1] = filter_parts[-1][:-len(f"[{tag}]")] + f",asplit=2[{tag}][{tag}r];[{tag}r]{rev}[{tag}w]"
                mix_inputs.append(f"[{tag}w]")
            mix_inputs.append(f"[{tag}]")
            stem_tags.append((tag, "sfx/%02d_%s" % (j + 1, Path(hit["file"]).stem)))
            input_idx += 1
            print(f"  SFX: {hit['file']} @ {hit['time']:.2f}s, gain={gain}dB", file=sys.stderr)

    # Ambiente grave (informacional-corte: rumble de la máquina bajo la voz). `ambiente_db` = dB relativos a la voz.
    if (prof or {}).get("ambiente_db") is not None:
        amb = out.parent / "_ambiente.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={total:.3f}:c=brown:r=48000:seed=7",
                        "-af", "lowpass=f=140:poles=2,highpass=f=28,tremolo=f=2.2:d=.25", "-ar", "48000", str(amb)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
        if amb.exists():
            amb_db = (measure_lufs(voice) + float(prof["ambiente_db"])) - measure_lufs(amb)
            inputs.extend(["-i", str(amb)])
            filter_parts.append(f"[{input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={amb_db:.1f}dB,"
                                f"atrim=0:{total:.3f},{fade_f}[amb]")
            mix_inputs.append("[amb]")
            stem_tags.append(("amb", "ambiente"))
            input_idx += 1
            print(f"Ambiente: rumble grave, {prof['ambiente_db']} dB bajo la voz", file=sys.stderr)

    src_parts = [sin_reverb.get(i, f) for i, f in enumerate(filter_parts)]
    # Mix all
    n_mix = len(mix_inputs)
    if n_mix == 1:
        final_tag = "voice"
    else:
        mix_concat = "".join(mix_inputs)
        filter_parts.append(f"{mix_concat}amix=inputs={n_mix}:duration=first:dropout_transition=0[premix]")
        final_tag = "premix"

    # 1) Premezcla sin normalizar (amix=normalize=0 para no hundir la voz).
    filter_parts = [p.replace("dropout_transition=0[premix]", "dropout_transition=0:normalize=0[premix]")
                    for p in filter_parts]
    filter_complex = ";".join(filter_parts)
    premix = out.with_name(out.stem + "_premix.wav")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", filter_complex,
           "-map", f"[{final_tag}]", "-ar", "48000", str(premix)]
    print(f"Mezclando ({n_mix} fuentes, target {target_lufs} LUFS)...", file=sys.stderr)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló:\n{r.stderr[-800:]}")

    # 2) Loudness: ganancia sobre la premezcla + limitador (true peak <= -1 dBTP). El limitador come
    #    volumen, así que se mide el resultado y se corrige la ganancia (hasta 8 pasadas, con la
    #    pendiente medida entre las dos últimas: el limitador hace que cada dB rinda menos) hasta quedar a menos de la mitad de la tolerancia del objetivo (margen para el AAC). Un micro-fundido final evita el clic.
    gain = target_lufs - measure_lufs(premix)
    out_lufs = None
    prev = None
    for intento in range(8):
        cmd = ["ffmpeg", "-y", "-i", str(premix), "-af",
               f"volume={gain:.2f}dB,aresample=192000,"
               f"alimiter=limit=0.79:level=disabled:attack=5:release=50,aresample=48000,"
               f"afade=t=out:st={max(0.0, total - 0.08):.3f}:d=0.08" + (",pan=mono|c0=0.5*c0+0.5*c1" if mono_final else ""),
               "-ar", "48000", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit(f"ffmpeg falló:\n{r.stderr[-800:]}")
        out_lufs = measure_lufs(out)
        print(f"  pasada {intento + 1}: ganancia {gain:+.2f} dB -> {out_lufs:.2f} LUFS", file=sys.stderr)
        if abs(out_lufs - target_lufs) <= tol / 2:
            break
        pendiente = 1 / 1.3                      # el limitador frena: se empuja un poco más
        if prev and gain != prev[0] and out_lufs != prev[1]:
            pendiente = min(1.0, max(0.1, (out_lufs - prev[1]) / (gain - prev[0])))
        prev = (gain, out_lufs)
        gain += (target_lufs - out_lufs) / pendiente
    if args.stems:
        escribir_stems(args.stems, inputs, src_parts, stem_tags, gain, total, measure_lufs(out))
    if premix.exists():
        premix.unlink()
    if out_lufs is not None and abs(out_lufs - target_lufs) > tol:
        print(f"AVISO: loudness {out_lufs:.1f} LUFS, fuera de {target_lufs} ± {tol}", file=sys.stderr)

    out_dur = get_duration(out)
    out_lufs = measure_lufs(out)
    tp = measure_true_peak(out)
    size_kb = out.stat().st_size / 1024
    tp_txt = f"{tp:.1f} dBTP" if tp is not None else "true peak sin medir"
    print(f"mix.wav: {out_dur:.1f}s, {out_lufs:.1f} LUFS, {tp_txt}, {size_kb:.0f} KB -> {out}",
          file=sys.stderr)
    if tp is not None and tp > -1.0:
        print(f"AVISO: true peak {tp:.1f} dBTP, por encima de -1 dBTP", file=sys.stderr)


if __name__ == "__main__":
    main()
