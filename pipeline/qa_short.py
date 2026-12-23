#!/usr/bin/env python3
"""QA gate: mide el short final contra las dianas virales. FAIL bloquea publicación.

Dianas (50 outliers):
- Duración: la del formato y perfil (low-poly: 20-45 s; `--perfil largo`: 45-65 s; roblox: 45-60 s...).
  El perfil sale de `--perfil` o, si no, de `perfil` en meta.json.
- Loudness: `audio.target_lufs` del formato/perfil ± `qa.lufs.tol` (registro.loudness): el MISMO número
  que mezcla mix_audio.py y que mide finish_gate.py. config.json solo es el valor por defecto.
- True peak: <= -1 dBTP (más alto, la plataforma recorta y distorsiona al recodificar)
- Resolución: 1080x1920 (9:16)
Además, si le pasas words.json:
- Cola: entre 0.25 y 1.5 s de la última palabra al final (no se corta en seco).
- Fundido: los últimos 100 ms del audio por debajo de -35 dB (la música no se corta de golpe).
- Cobertura: los subtítulos cubren al menos el 90 % del tiempo en que se habla.
  (Con subtítulos continuos el «caption share» de pantalla no dice nada: se mide la voz.)

Escribe el resultado en <carpeta del video>/.gates/qa.json.
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from registro import get_format, format_ids, project_format, loudness
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CONFIG = Path(__file__).resolve().parent / "config.json"
_CFG = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}

def targets(profile):
    result = dict(profile["qa"])
    result["width"], result["height"] = result["resolution"][0]
    # Un solo número: el mismo que usa mix_audio (audio.target_lufs del formato/perfil). config.json solo
    # pone el valor por defecto de un formato que no declare el suyo.
    result["lufs"] = loudness(profile, float(_CFG.get("target_lufs", -10.4)), float(_CFG.get("lufs_tolerance", 0.5)))
    return result


TARGETS = targets(get_format())


def probe(video: Path) -> dict:
    """Extrae metadatos del video con ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=width,height,codec_type,r_frame_rate",
        "-of", "json", str(video),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffprobe falló: {r.stderr[:300]}")
    return json.loads(r.stdout)


def measure_loudness(video: Path) -> tuple[float | None, float | None]:
    """Loudness integrada (LUFS) y true peak (dBTP) con ffmpeg loudnorm."""
    cmd = ["ffmpeg", "-i", str(video), "-af", "loudnorm=print_format=json", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        data = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
        return float(data.get("input_i", 0)), float(data.get("input_tp", 0))
    except (ValueError, json.JSONDecodeError):
        return None, None


def end_level_db(video: Path, duration: float, window: float = 0.1) -> float | None:
    """RMS (dB) de los últimos `window` segundos del audio."""
    cmd = ["ffmpeg", "-v", "info", "-ss", f"{max(0.0, duration - window):.3f}", "-i", str(video),
           "-vn", "-af", "volumedetect", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"mean_volume:\s*(-?[\d.]+|-inf) dB", r.stderr)
    if not m:
        return None
    return -120.0 if m.group(1) == "-inf" else float(m.group(1))


def srt_intervals(path: Path) -> list[tuple[float, float]]:
    rx = r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})"
    out = []
    for g in re.findall(rx, path.read_text(encoding="utf-8")):
        v = [int(x) for x in g]
        out.append((v[0] * 3600 + v[1] * 60 + v[2] + v[3] / 1000,
                    v[4] * 3600 + v[5] * 60 + v[6] + v[7] / 1000))
    return out


def coverage(words: list[dict], subs: list[tuple[float, float]]) -> float:
    """Fracción del tiempo hablado que tiene subtítulo en pantalla."""
    spoken = sum(max(0.0, w["end"] - w["start"]) for w in words)
    if spoken <= 0:
        return 0.0
    covered = 0.0
    for w in words:
        for a, b in subs:
            covered += max(0.0, min(w["end"], b) - max(w["start"], a))
    return min(1.0, covered / spoken)


def main():
    p = argparse.ArgumentParser(description="QA del short final")
    p.add_argument("video", help="<slug>_final.mp4")
    p.add_argument("--formato", choices=[*format_ids(), "actual"], default=None)
    p.add_argument("--perfil", default=None,
                   help="variante de duración del formato (p. ej. largo); si no, se lee `perfil` de meta.json")
    p.add_argument("--subs", help="subs.srt")
    p.add_argument("--words", help="words.json (para medir cola, fundido y cobertura)")
    p.add_argument("--strict", action="store_true", help="los avisos también fallan")
    p.add_argument("--json", action="store_true", dest="json_out", help="salida JSON")
    args = p.parse_args()

    video = Path(args.video)
    if not video.exists():
        sys.exit(f"No existe: {video}")

    errors, warnings, checks = [], [], {}
    say = (lambda *a: None) if args.json_out else print

    say(f"\n  === QA: {video.name} ===\n")

    info = probe(video)
    duration = float(info["format"]["duration"])
    streams = info.get("streams", [])
    vs = next((s for s in streams if s.get("codec_type") == "video"), {})
    w, h = int(vs.get("width", 0)), int(vs.get("height", 0))
    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    meta_path = video.parent / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    try:
        profile = project_format(video.parent, formato=args.formato, perfil=args.perfil or None)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    limits = targets(profile)
    t = limits["duration_s"]
    ok = t["min"] <= duration <= t["max"]
    checks["duracion_s"] = round(duration, 2)
    if not ok:
        errors.append(f"Duración {duration:.1f} s fuera de [{t['min']}-{t['max']}]")
    say(f"  Duración: {duration:.1f} s (diana {t['target']} s) [{'OK' if ok else 'FALLA'}]")

    res_ok = [w, h] in limits["resolution"]
    checks["resolucion"] = f"{w}x{h}"
    if not res_ok:
        errors.append(f"Resolución {w}x{h}: necesita una de {limits['resolution']}")
    say(f"  Resolución: {w}x{h} [{'OK' if res_ok else 'FALLA'}]")

    if "r_frame_rate" in vs:
        from fractions import Fraction
        try:
            fps = float(Fraction(vs["r_frame_rate"]))
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        checks["fps"] = fps
        if abs(fps - profile["fps"]) > .01:
            errors.append(f"FPS {fps:g}: necesita {profile['fps']}")

    if not has_audio:
        errors.append("El video no tiene audio")
    lufs, tp = measure_loudness(video) if has_audio else (None, None)
    if tp is not None:
        tp_ok = tp <= limits["true_peak_max"]
        checks["true_peak_dbtp"] = round(tp, 2)
        if not tp_ok:
            errors.append(f"True peak {tp:.1f} dBTP, por encima de {limits['true_peak_max']} dBTP "
                          "(vuelve a correr audio)")
        say(f"  True peak: {tp:.1f} dBTP (máximo {limits['true_peak_max']}) [{'OK' if tp_ok else 'FALLA'}]")
    if lufs is not None:
        t = limits["lufs"]
        lufs_ok = abs(lufs - t["target"]) <= t["tol"]
        checks["lufs"] = round(lufs, 2)
        if not lufs_ok:
            errors.append(f"LUFS {lufs:.1f} fuera de {t['target']} ± {t['tol']} (vuelve a correr audio)")
        say(f"  LUFS: {lufs:.1f} (diana {t['target']} ± {t['tol']}) [{'OK' if lufs_ok else 'FALLA'}]")
    elif has_audio:
        errors.append("No se pudo medir el loudness")

    words = []
    if args.words and Path(args.words).exists():
        words = json.loads(Path(args.words).read_text(encoding="utf-8"))
    if words:
        tail = duration - float(words[-1]["end"])
        t = limits["tail_s"]
        tail_ok = t["min"] <= tail <= t["max"]
        checks["cola_s"] = round(tail, 2)
        if not tail_ok:
            errors.append(f"Cola {tail:.2f} s tras la última palabra, fuera de [{t['min']}-{t['max']}]"
                          " (mix_audio --cola)")
        say(f"  Cola tras la última palabra: {tail:.2f} s [{'OK' if tail_ok else 'FALLA'}]")
        if has_audio:
            end_db = end_level_db(video, duration)
            if end_db is not None:
                fade_ok = end_db <= limits["end_db_max"]
                checks["final_db"] = round(end_db, 1)
                if not fade_ok:
                    errors.append(f"El audio termina a {end_db:.1f} dB: se corta en seco "
                                  f"(máximo {limits['end_db_max']} dB; mix_audio --fade)")
                say(f"  Últimos 100 ms: {end_db:.1f} dB [{'OK' if fade_ok else 'FALLA'}]")

    if args.subs and Path(args.subs).exists():
        subs = srt_intervals(Path(args.subs))
        checks["subtitulos"] = len(subs)
        if not subs:
            errors.append("subs.srt sin subtítulos")
        elif words:
            cov = coverage(words, subs)
            cov_ok = cov >= limits["sub_coverage_min"]
            checks["cobertura_subtitulos"] = round(cov, 3)
            if not cov_ok:
                errors.append(f"Los subtítulos cubren {cov:.0%} de la voz (mínimo "
                              f"{limits['sub_coverage_min']:.0%})")
            say(f"  Subtítulos: {len(subs)}, cubren {cov:.0%} de la voz [{'OK' if cov_ok else 'FALLA'}]")
        else:
            say(f"  Subtítulos: {len(subs)}")
        if subs and subs[-1][1] > duration + 0.05:
            errors.append(f"El último subtítulo termina en {subs[-1][1]:.2f} s, después del video")

    passed = not errors and not (warnings and args.strict)
    gates = video.parent / ".gates"
    gates.mkdir(exist_ok=True)
    (gates / "qa.json").write_text(json.dumps({
        "gate": "qa", "passed": passed, "errors": errors, "warnings": warnings, "checks": checks,
        "video": video.name, "video_mtime": video.stat().st_mtime,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.json_out:
        print(json.dumps({"gate": "qa", "passed": passed, "errors": errors, "warnings": warnings,
                          "checks": checks}, indent=2, ensure_ascii=False))
        sys.exit(0 if passed else 1)

    print()
    for e in errors:
        print(f"  \033[31mERROR\033[0m {e}")
    for wmsg in warnings:
        print(f"  \033[33mAVISO\033[0m {wmsg}")
    if errors:
        print("\n  \033[31mFALLA\033[0m — corregir antes de publicar.\n")
    elif not passed:
        print("\n  \033[31mFALLA (strict)\033[0m\n")
    else:
        print("\n  \033[32mPASA\033[0m\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
