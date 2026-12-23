#!/usr/bin/env python3
"""Genera subtítulos SRT desde words.json. Trocea para español.

Reglas de troceo ES:
- Max 2 líneas, max 42 chars por línea (zona segura 9:16).
- Cortar en stopwords ES, nunca partir una palabra.
- Mantener tildes y enie intactos.
- Subtítulos continuos mientras se habla (qa_short mide que cubran >= 90 % de la voz).
"""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import registro
import subs_frases
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

STOPWORDS_ES = {
    "a", "al", "con", "de", "del", "el", "en", "es", "la", "las", "lo",
    "los", "mi", "no", "o", "para", "pero", "por", "que", "se", "si",
    "sin", "su", "un", "una", "y", "tu", "te", "nos", "les", "me",
}

# Respaldo legado: el perfil `subs` del JSON del formato manda (registro.py).
MAX_CHARS = 24          # Anton a 88 px en 1080 de ancho: ~24 caracteres por línea
MAX_WORDS_PER_SUB = 4
MIN_DURATION = 0.3
MAX_DURATION = 3.0
ASS_DEFAULTS = {"font": "Anton", "size": 88, "margin_v": 430, "margin_h": 70, "resolution": [1080, 1920],
                "outline": 7, "shadow": 3, "bold": 0, "spacing": 1}


def subs_profile(formato=None, directory=None, estilo=None):
    """Perfil de subtítulos: el del proyecto (meta.json) o el del formato indicado."""
    if formato:
        return registro.format_settings(formato, registro.load_config(), estilo=estilo)["subs"]
    if directory and (Path(directory) / "meta.json").exists():
        meta = registro.project_meta(directory)
        return registro.format_settings(meta.get("formato"), registro.load_config(),
                                        estilo=estilo or meta.get("estilo"))["subs"]
    return registro.format_settings(None, registro.load_config(), estilo=estilo)["subs"]


def group_words(words: list[dict], profile: dict | None = None, guion: str | None = None) -> list[dict]:
    """Agrupa palabras en subtítulos respetando límites (los del perfil, si se da).
    Nunca cruza el fin de una frase: punto o signo de cierre, pausa larga o cierre según el guion (`guion`)."""
    profile = profile or {}
    max_chars = profile.get("max_chars", MAX_CHARS)
    max_words = profile.get("max_words", MAX_WORDS_PER_SUB)
    min_duration = profile.get("min_duration", MIN_DURATION)
    subs = []
    current = []
    current_chars = 0
    fines = subs_frases.fines_de_frase(words, guion)
    pausa = float(profile.get("pausa_s", subs_frases.PAUSA_S))
    idx_prev = None

    for idx, w in enumerate(words):
        word_len = len(w["word"])
        new_len = current_chars + word_len + (1 if current else 0)

        should_break = (
            len(current) >= max_words
            or new_len > max_chars
            or (len(current) >= 3 and w["word"].lower() in STOPWORDS_ES)
        )

        # Nunca mezclar dos frases en el mismo subtítulo.
        if current and subs_frases.corta_entre(current[-1], w, idx_prev, fines, pausa):
            should_break = True

        if should_break and current:
            subs.append({
                "text": " ".join(c["word"] for c in current),
                "start": current[0]["start"],
                "end": current[-1]["end"],
            })
            current = []
            current_chars = 0

        current.append(w)
        idx_prev = idx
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
        if dur < min_duration:
            s["end"] = s["start"] + min_duration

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


def to_ass(subs: list[dict], font: str | None = None, size: int | None = None, margin_v: int | None = None,
           profile: dict | None = None) -> str:
    """ASS con estilo para quemar. Argumentos explícitos > perfil del formato > respaldo legado."""
    p = {**ASS_DEFAULTS, **(profile or {})}
    font = font or p["font"]
    size = p["size"] if size is None else size
    margin_v = p["margin_v"] if margin_v is None else margin_v
    res_x, res_y = p["resolution"]
    header = f"""[Script Info]
Title: canal-faceless subs
ScriptType: v4.00+
WrapStyle: 0
PlayResX: {res_x}
PlayResY: {res_y}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,{p["bold"]},0,0,0,100,100,{p["spacing"]},0,1,{p["outline"]},{p["shadow"]},2,{p["margin_h"]},{p["margin_h"]},{margin_v},1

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
    p = argparse.ArgumentParser(description="Subtítulos ES desde words.json")
    p.add_argument("words_json", help="words.json (de cut_voice_es.py)")
    p.add_argument("--format", choices=["srt", "ass", "both"], default="both")
    p.add_argument("--font", default=None, help="fuente para ASS (por defecto, la del formato)")
    p.add_argument("--formato", help="id de formato; por defecto el de meta.json del proyecto")
    p.add_argument("--out-dir", help="directorio de salida")
    args = p.parse_args()

    wpath = Path(args.words_json)
    if not wpath.exists():
        sys.exit(f"No existe: {wpath}")

    words = json.loads(wpath.read_text(encoding="utf-8"))
    if not words:
        sys.exit("words.json vacío")

    try:
        profile = subs_profile(args.formato, wpath.parent)
    except ValueError as exc:
        sys.exit(str(exc))
    say = wpath.parent / "say.txt"
    subs = group_words(words, profile, say.read_text(encoding="utf-8") if say.is_file() else None)
    out_dir = Path(args.out_dir) if args.out_dir else wpath.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    total_dur = words[-1]["end"]
    sub_dur = sum(s["end"] - s["start"] for s in subs)
    caption_share = sub_dur / total_dur if total_dur > 0 else 0

    if args.format in ("srt", "both"):
        srt_path = out_dir / "subs.srt"
        srt_path.write_text(to_srt(subs), encoding="utf-8")
        print(f"SRT: {srt_path}")

    if args.format in ("ass", "both"):
        ass_path = out_dir / "subs.ass"
        ass_path.write_text(to_ass(subs, font=args.font, profile=profile), encoding="utf-8")
        print(f"ASS: {ass_path}")

    print(f"  {len(subs)} subtítulos, en pantalla {caption_share:.0%} del video")


if __name__ == "__main__":
    main()
