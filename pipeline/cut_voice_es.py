#!/usr/bin/env python3
"""Alinea palabras ES con faster-whisper y recorta silencios del wav.

Salida: words.json (timestamps por palabra) + voz_cut.wav (sin silencios largos).
NO hace time-stretch: solo quita silencios > umbral.
"""
import argparse
import json
import math
import re
import subprocess
import os
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
PY = f'"{sys.executable}"' if os.name == "nt" else "python3"   # en Windows, el Python que está corriendo
PS = " (en PowerShell, pon & delante)" if os.name == "nt" else ""   # la orden empieza por una ruta entre comillas

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def transcribe(wav: Path, model: str, lang: str) -> list[dict]:
    """Corre faster-whisper y devuelve lista de {word, start, end}."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit(f"faster-whisper no instalado: {PY} -m pip install faster-whisper{PS}")

    m = WhisperModel(model, device="cpu", compute_type="int8")
    segments, _ = m.transcribe(str(wav), language=lang, word_timestamps=True)

    words = []
    for seg in segments:
        for w in seg.words:
            words.append({
                "word": w.word.strip(),
                "start": round(w.start, 3),
                "end": round(w.end, 3),
            })
    return words


def keep_intervals(words: list[dict], total: float, min_silence: float = 0.4,
                   keep_pause: float = 0.15, edge_pad: float = 0.12) -> list[tuple[float, float]]:
    """Tramos de audio a conservar. Solo se recortan los huecos > min_silence.

    Los huecos cortos entre palabras se conservan enteros (si no, el audio
    queda entrecortado). En cada hueco largo se deja keep_pause a cada lado.
    """
    if not words:
        sys.exit("No se detectaron palabras")
    intervals = []
    cur_start = max(0.0, words[0]["start"] - edge_pad)
    for prev, w in zip(words, words[1:]):
        gap = w["start"] - prev["end"]
        if gap > min_silence:
            intervals.append((cur_start, prev["end"] + keep_pause))
            cur_start = w["start"] - keep_pause
    intervals.append((cur_start, min(total, words[-1]["end"] + edge_pad)))
    return intervals


def remap(t: float, intervals: list[tuple[float, float]]) -> float:
    """Convierte un tiempo del wav original al wav recortado."""
    offset = 0.0
    for s, e in intervals:
        if t < s:
            return offset
        if t <= e:
            return offset + (t - s)
        offset += e - s
    return offset


def detect_silences(wav, total, ruido="-40dB", d="0.04"):
    """Silencio acústico real; los timestamps por sí solos no autorizan un corte."""
    result = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
                             f"silencedetect=noise={ruido}:d={d}", "-f", "null", "-"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError("No se pudo medir el silencio del audio")
    intervals, start = [], None
    for match in re.finditer(r"silence_(start|end):\s*([\d.e+-]+)", result.stderr):
        if match[1] == "start":
            start = max(0., float(match[2]))
        elif start is not None:
            intervals.append((start, min(total, float(match[2]))))
            start = None
    if start is not None:
        intervals.append((start, total))
    return intervals


def target_intervals(words, total, objective, silences, pad=.025):
    """Recorta proporcionalmente silencios fuera de palabras; conserva sus muestras."""
    if not math.isfinite(objective) or objective <= 0 or not math.isfinite(total) or total <= 0:
        raise ValueError("Objetivo y duración deben ser positivos y finitos")
    if not words:
        raise ValueError("No se detectaron palabras")
    speech, previous = [], -1.
    for word in words:
        a, b = float(word["start"]), float(word["end"])
        if not math.isfinite(a+b) or not 0 <= a < b <= total+.001 or a < previous:
            raise ValueError("Tiempos de palabra inválidos")
        previous = a
        a, b = max(0., a-pad), min(total, b+pad)
        if speech and a <= speech[-1][1]:
            speech[-1] = (speech[-1][0], max(b, speech[-1][1]))
        else:
            speech.append((a,b))
    gaps, cursor = [], 0.
    for a, b in speech + [(total,total)]:
        if a > cursor:
            gaps.append((cursor,a))
        cursor = b
    removable = []
    for a,b in gaps:
        for c,d in silences:
            lo,hi = max(a,c+pad), min(b,d-pad)
            if hi > lo:
                removable.append((lo,hi))
    removable.sort()
    # Une solapamientos para no contar dos veces una muestra.
    merged = []
    for a,b in removable:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    available = sum(b-a for a,b in merged)
    wanted = max(0.,total-len(words)/objective)
    fraction = min(1.,wanted/available) if available else 0.
    keep, cursor = [], 0.
    for a,b in merged:
        width = (b-a)*fraction
        if width <= 1e-9:
            continue
        lo,hi = (a+b-width)/2,(a+b+width)/2
        if lo > cursor:
            keep.append((cursor,lo))
        cursor = hi
    if cursor < total:
        keep.append((cursor,total))
    duration = sum(b-a for a,b in keep)
    rate = len(words)/duration
    return keep, {"objective_wps": objective, "achieved_wps": rate,
                  "target_reached": abs(rate-objective) <= .08,
                  "removed_seconds": total-duration, "duration": duration,
                  "available_silence": available, "time_stretch": False}


PAUSA_PUNTO, PAUSA_COMA, PAUSA_CLAUSULA = 0.06, 0.04, 0.04
HUECO_MIN, COLA_FINAL, COLA_SUAVE, ARRANQUE_SUAVE = 0.09, 0.35, 0.06, 0.08
LUFS_VOZ = -19.0


def pausas_intervals(words, total, silences, punto=PAUSA_PUNTO, coma=PAUSA_COMA, clausula=PAUSA_CLAUSULA,
                     hueco_min=HUECO_MIN, cola=COLA_FINAL):
    """Perfil largo del low-poly (§2.4): cada hueco >= 0,09 s entre palabras se deja en la pausa objetivo
    (0,06 tras punto, 0,04 tras coma, 0,04 dentro de la cláusula); los huecos menores no se tocan (consonantes).
    Solo se corta dentro de silencio acústico medido, sin invadir colas suaves (<= 0,06 s) ni arranques (<= 0,08 s).
    La voz empieza en 0,00 s y acaba `cola` s tras la última palabra. Devuelve (intervalos a conservar, informe)."""
    if not words:
        raise ValueError("No se detectaron palabras")
    inicio = max(0.0, float(words[0]["start"]) - ARRANQUE_SUAVE)
    fin = min(total, float(words[-1]["end"]) + cola)
    keep, cursor, pausas = [], inicio, {"punto": [], "coma": [], "clausula": []}
    for prev, nxt in zip(words, words[1:]):
        a, b = float(prev["end"]), float(nxt["start"])
        gap = b - a
        ultimo = str(prev["word"]).rstrip("\"'»)")[-1:]
        tipo = "punto" if ultimo in ".!?…" else "coma" if ultimo in ",;:" else "clausula"
        objetivo = {"punto": punto, "coma": coma, "clausula": clausula}[tipo]
        if gap < hueco_min or gap <= objetivo + 1e-6:
            pausas[tipo].append(gap)
            continue
        head, onset = min(COLA_SUAVE, objetivo / 2), min(ARRANQUE_SUAVE, objetivo / 2)
        lo, hi = a + head, b - onset
        cut = None
        for c, d in silences:                      # solo dentro de silencio medido
            x, y = max(lo, c), min(hi, d)
            if y - x > 1e-3 and (cut is None or y - x > cut[1] - cut[0]):
                cut = (x, y)
        if cut is None:
            pausas[tipo].append(gap)
            continue
        quitar = (hi - lo) - (objetivo - head - onset)
        quitar = min(quitar, cut[1] - cut[0])
        mid = (cut[0] + cut[1]) / 2
        x, y = mid - quitar / 2, mid + quitar / 2
        if x > cursor:
            keep.append((cursor, x))
        cursor = y
        pausas[tipo].append(gap - quitar)
    if fin > cursor:
        keep.append((cursor, fin))
    dur = sum(b - a for a, b in keep)
    import statistics
    med = {k: (round(statistics.median(v), 3) if v else None) for k, v in pausas.items()}
    todas = [x for v in pausas.values() for x in v]
    return keep, {"duration": dur, "achieved_wps": len(words) / dur if dur else 0, "mediana_pausa": med,
                  "pausa_max": round(max(todas), 3) if todas else 0.0, "time_stretch": False}


def normalizar_voz(wav, lufs=LUFS_VOZ):
    """-19 LUFS integrados, pico verdadero -2, mono 48 kHz (dos pasadas de loudnorm)."""
    tmp = Path(wav).with_suffix(".norm.wav")
    af = f"loudnorm=I={lufs}:TP=-2:LRA=11"
    r = subprocess.run(["ffmpeg", "-y", "-i", str(wav), "-af", af, "-ar", "48000", "-ac", "1", str(tmp)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError("loudnorm falló: " + r.stderr[-300:])
    tmp.replace(wav)


def cut_silences(wav_in: Path, wav_out: Path, words: list[dict],
                 min_silence: float = 0.4, keep_pause: float = 0.15, objetivo=None, perfil=None):
    """Quita silencios > min_silence entre palabras; deja keep_pause de padding."""
    total = audio_duration(wav_in)
    if wav_in.resolve() == wav_out.resolve():
        raise ValueError("La entrada y la salida de voz deben ser distintas")
    report = None
    if perfil == "largo":
        merged, report = pausas_intervals(words, total, detect_silences(wav_in, total, "-32dB", "0.03"))
    elif objetivo is None:
        merged = keep_intervals(words, total, min_silence, keep_pause)
    else:
        merged, report = target_intervals(words, total, objetivo, detect_silences(wav_in, total))

    parts = []
    for i, (s, e) in enumerate(merged):
        fade = ""
        if perfil == "largo" and e - s > 0.05:   # uniones en fundido de potencia constante de 12 ms
            fade = (f",afade=t=in:d=0.012:curve=qsin,afade=t=out:st={e - s - 0.012:.6f}:d=0.012:curve=qsin"
                    if i else f",afade=t=out:st={e - s - 0.012:.6f}:d=0.012:curve=qsin")
        parts.append(f"[0:a]atrim=start={s:.8f}:end={e:.8f},asetpts=N/SR/TB{fade}[a{i}]")
    concat = "".join(f"[a{i}]" for i in range(len(merged)))
    filt = ";".join(parts) + f";{concat}concat=n={len(merged)}:v=0:a=1[out]"

    cmd = [
        "ffmpeg", "-y", "-i", str(wav_in),
        "-filter_complex", filt, "-map", "[out]",
        str(wav_out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló:\n{r.stderr[-500:]}")
    if report is not None:
        report["intervals"] = merged
        (wav_out.parent / "voice_cut_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if perfil == "largo":
            normalizar_voz(wav_out)
            print(f"  largo: ritmo {report['achieved_wps']:.2f} p/s; mediana de pausas {report['mediana_pausa']}; "
                  f"pausa máxima {report['pausa_max']} s")
        elif not report["target_reached"]:
            print(f"AVISO: objetivo {objetivo:.2f} no alcanzado; resultado {report['achieved_wps']:.2f} palabras/s sin acelerar")

    new_words = []
    for w in words:
        nw = dict(w)
        nw["start"] = round(remap(w["start"], merged), 3)
        nw["end"] = round(remap(w["end"], merged), 3)
        new_words.append(nw)
    return new_words


def audio_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return float(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else 0.0


def _norm(tok: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", tok.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return "".join(c for c in t if c.isalnum())


def use_script_spelling(words: list[dict], script_text: str) -> tuple[list[dict], int]:
    """Copia la ortografía exacta del guion (tildes, ñ, ¿?) sobre los tiempos de whisper.

    Whisper a veces escribe sin tilde, con números o con otra puntuación; el
    subtítulo tiene que decir lo mismo que say.txt. Alinea por palabras con
    difflib y solo reemplaza los tramos que casan 1 a 1.
    """
    import difflib
    script = script_text.split()
    a = [_norm(w["word"]) for w in words]
    b = [_norm(t) for t in script]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    out = [dict(w) for w in words]
    replaced = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and (i2 - i1) == (j2 - j1)):
            for k in range(i2 - i1):
                if out[i1 + k]["word"] != script[j1 + k]:
                    replaced += 1
                out[i1 + k]["word"] = script[j1 + k]
    return out, replaced


def main():
    p = argparse.ArgumentParser(description="Alinear palabras ES y quitar silencios")
    p.add_argument("wav", help="archivo de voz (voz.wav)")
    p.add_argument("--out-dir", help="directorio de salida (default: mismo que wav)")
    p.add_argument("--no-cut", action="store_true", help="solo alinear, no recortar")
    p.add_argument("--objetivo", type=float, help="palabras/s mediante recorte de silencios, sin acelerar")
    p.add_argument("--perfil", choices=["largo"], help="largo = corte del low-poly original (pausas 0,06/0,04, -19 LUFS)")
    p.add_argument("--words", type=Path, help="timestamps ya alineados al WAV de entrada; evita transcribir")
    args = p.parse_args()

    if args.no_cut and args.objetivo is not None:
        p.error("--objetivo no se puede combinar con --no-cut")
    if args.objetivo is not None and (not math.isfinite(args.objetivo) or args.objetivo <= 0):
        p.error("--objetivo debe ser positivo y finito")
    cfg = {} if args.words else load_config()
    wav = Path(args.wav)
    if not wav.exists():
        sys.exit(f"No existe: {wav}")

    out_dir = Path(args.out_dir) if args.out_dir else wav.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.words:
        words = json.loads(args.words.read_text(encoding="utf-8"))
    else:
        print(f"Transcribiendo con faster-whisper ({cfg['whisper_model']}, lang={cfg['whisper_lang']})...")
        words = transcribe(wav, cfg["whisper_model"], cfg["whisper_lang"])
    print(f"  {len(words)} palabras detectadas")

    say = wav.parent / "say.txt"
    if say.exists():
        words, n_fixed = use_script_spelling(words, say.read_text(encoding="utf-8"))
        n_script = len(say.read_text(encoding="utf-8").split())
        print(f"  ortografía de say.txt aplicada ({n_fixed} palabras corregidas; "
              f"guion {n_script} palabras, whisper {len(words)})")

    if not args.no_cut:
        wav_cut = out_dir / "voz_cut.wav"
        print("Recortando silencios...")
        try:
            words = cut_silences(wav, wav_cut, words, objetivo=args.objetivo, perfil=args.perfil)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            p.exit(1, f"FALLA: {exc}\n")
        dur = audio_duration(wav_cut)
        print(f"  voz_cut.wav: {dur:.1f}s, {len(words)} palabras ({len(words)/max(dur,0.1):.2f} wps)")

    words_path = out_dir / "words.json"
    words_path.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  words.json: {words_path}")


if __name__ == "__main__":
    main()
