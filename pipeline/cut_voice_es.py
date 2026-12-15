#!/usr/bin/env python3 -I
"""Alinea palabras ES con faster-whisper y recorta silencios del wav.

Salida: words.json (timestamps por palabra) + voz_cut.wav (sin silencios largos).
NO hace time-stretch: solo quita silencios > umbral.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return json.loads(CONFIG.read_text())


def transcribe(wav: Path, model: str, lang: str) -> list[dict]:
    """Corre faster-whisper y devuelve lista de {word, start, end}."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper no instalado: pip install faster-whisper")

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


def cut_silences(wav_in: Path, wav_out: Path, words: list[dict],
                 min_silence: float = 0.4, keep_pause: float = 0.15):
    """Quita silencios > min_silence entre palabras; deja keep_pause de padding."""
    if not words:
        sys.exit("No se detectaron palabras")

    segments = []
    for i, w in enumerate(words):
        seg_start = w["start"]
        seg_end = w["end"]
        if i > 0:
            gap = w["start"] - words[i - 1]["end"]
            if gap > min_silence:
                seg_start = w["start"] - keep_pause
        if i < len(words) - 1:
            gap_next = words[i + 1]["start"] - w["end"]
            if gap_next > min_silence:
                seg_end = w["end"] + keep_pause
        segments.append((max(0, seg_start), seg_end))

    # merge overlapping
    merged = [segments[0]]
    for s, e in segments[1:]:
        if s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    # build ffmpeg filter
    parts = []
    for i, (s, e) in enumerate(merged):
        parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=N/SR/TB[a{i}]")
    concat = "".join(f"[a{i}]" for i in range(len(merged)))
    filt = ";".join(parts) + f";{concat}concat=n={len(merged)}:v=0:a=1[out]"

    cmd = [
        "ffmpeg", "-y", "-i", str(wav_in),
        "-filter_complex", filt, "-map", "[out]",
        str(wav_out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ffmpeg fallo:\n{r.stderr[-500:]}")

    # recalculate word timestamps after cutting
    offset = 0.0
    new_words = []
    word_idx = 0
    for s, e in merged:
        while word_idx < len(words) and words[word_idx]["start"] >= s and words[word_idx]["end"] <= e + 0.01:
            w = words[word_idx].copy()
            w["start"] = round(w["start"] - s + offset, 3)
            w["end"] = round(w["end"] - s + offset, 3)
            new_words.append(w)
            word_idx += 1
        offset += e - s

    return new_words


def main():
    p = argparse.ArgumentParser(description="Alinear palabras ES y quitar silencios")
    p.add_argument("wav", help="archivo de voz (voz.wav)")
    p.add_argument("--out-dir", help="directorio de salida (default: mismo que wav)")
    p.add_argument("--no-cut", action="store_true", help="solo alinear, no recortar")
    args = p.parse_args()

    cfg = load_config()
    wav = Path(args.wav)
    if not wav.exists():
        sys.exit(f"No existe: {wav}")

    out_dir = Path(args.out_dir) if args.out_dir else wav.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Transcribiendo con faster-whisper ({cfg['whisper_model']}, lang={cfg['whisper_lang']})...")
    words = transcribe(wav, cfg["whisper_model"], cfg["whisper_lang"])
    print(f"  {len(words)} palabras detectadas")

    if not args.no_cut:
        wav_cut = out_dir / "voz_cut.wav"
        print("Recortando silencios...")
        words = cut_silences(wav, wav_cut, words)
        dur_cmd = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(wav_cut)],
            capture_output=True, text=True,
        )
        dur = float(dur_cmd.stdout.strip()) if dur_cmd.returncode == 0 else 0
        print(f"  voz_cut.wav: {dur:.1f}s, {len(words)} palabras ({len(words)/max(dur,0.1):.2f} wps)")

    words_path = out_dir / "words.json"
    words_path.write_text(json.dumps(words, ensure_ascii=False, indent=2))
    print(f"  words.json: {words_path}")


if __name__ == "__main__":
    main()
