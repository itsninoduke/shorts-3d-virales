#!/usr/bin/env python3 -I
"""Genera subtitulos SRT desde words.json. Trocea para espanol.

Reglas de troceo ES:
- Max 2 lineas, max 42 chars por linea (zona segura 9:16).
- Cortar en stopwords ES, nunca partir una palabra.
- Mantener tildes y enie intactos.
- caption_share ~52% del tiempo (medido en 50 outliers).
"""
import argparse
import json
import sys
from pathlib import Path

STOPWORDS_ES = {
    "a", "al", "con", "de", "del", "el", "en", "es", "la", "las", "lo",
    "los", "mi", "no", "o", "para", "pero", "por", "que", "se", "si",
    "sin", "su", "un", "una", "y", "tu", "te", "nos", "les", "me",
}

MAX_CHARS = 42
MAX_WORDS_PER_SUB = 6
MIN_DURATION = 0.3
MAX_DURATION = 3.0


def group_words(words: list[dict]) -> list[dict]:
    """Agrupa palabras en subtitulos respetando limites."""
    subs = []
    current = []
    current_chars = 0

    for w in words:
        word_len = len(w["word"])
        new_len = current_chars + word_len + (1 if current else 0)

        should_break = (
            len(current) >= MAX_WORDS_PER_SUB
            or new_len > MAX_CHARS
            or (len(current) >= 3 and w["word"].lower() in STOPWORDS_ES)
        )

        if should_break and current:
            subs.append({
                "text": " ".join(c["word"] for c in current),
                "start": current[0]["start"],
                "end": current[-1]["end"],
            })
            current = []
            current_chars = 0

        current.append(w)
        current_chars = sum(len(c["word"]) for c in current) + len(current) - 1

    if current:
        subs.append({
            "text": " ".join(c["word"] for c in current),
            "start": current[0]["start"],
            "end": current[-1]["end"],
        })

    # enforce min/max duration
    for s in subs:
        dur = s["end"] - s["start"]
        if dur < MIN_DURATION:
            s["end"] = s["start"] + MIN_DURATION

    return subs


def format_srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(subs: list[dict]) -> str:
    lines = []
    for i, s in enumerate(subs, 1):
        lines.append(str(i))
        lines.append(f"{format_srt_time(s['start'])} --> {format_srt_time(s['end'])}")
        lines.append(s["text"])
        lines.append("")
    return "\n".join(lines)


def to_ass(subs: list[dict], font: str = "Anton", size: int = 48) -> str:
    """ASS format with styled subs for burn-in."""
    header = f"""[Script Info]
Title: canal-faceless subs
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,40,40,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for s in subs:
        start = format_ass_time(s["start"])
        end = format_ass_time(s["end"])
        text = s["text"].replace("\n", "\\N")
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")

    return header + "\n".join(events) + "\n"


def format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int((seconds % 1) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def main():
    p = argparse.ArgumentParser(description="Subtitulos ES desde words.json")
    p.add_argument("words_json", help="words.json (de cut_voice_es.py)")
    p.add_argument("--format", choices=["srt", "ass", "both"], default="both")
    p.add_argument("--font", default="Anton", help="fuente para ASS")
    p.add_argument("--out-dir", help="directorio de salida")
    args = p.parse_args()

    wpath = Path(args.words_json)
    if not wpath.exists():
        sys.exit(f"No existe: {wpath}")

    words = json.loads(wpath.read_text())
    if not words:
        sys.exit("words.json vacio")

    subs = group_words(words)
    out_dir = Path(args.out_dir) if args.out_dir else wpath.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    total_dur = words[-1]["end"]
    sub_dur = sum(s["end"] - s["start"] for s in subs)
    caption_share = sub_dur / total_dur if total_dur > 0 else 0

    if args.format in ("srt", "both"):
        srt_path = out_dir / "subs.srt"
        srt_path.write_text(to_srt(subs))
        print(f"SRT: {srt_path}")

    if args.format in ("ass", "both"):
        ass_path = out_dir / "subs.ass"
        ass_path.write_text(to_ass(subs, font=args.font))
        print(f"ASS: {ass_path}")

    print(f"  {len(subs)} subtitulos, caption_share={caption_share:.0%} (diana 52%)")


if __name__ == "__main__":
    main()
