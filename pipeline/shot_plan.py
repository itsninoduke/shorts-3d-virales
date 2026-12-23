#!/usr/bin/env python3
"""Convierte words.json + plan textual en shots.json con frame ranges.

Entrada: words.json (del cut_voice_es.py) + plan.json o plan inline.
Salida:  shots.json con start_frame, end_frame, cam_type, description, props.

Plan format (JSON list):
[
  {"start_word": 0, "end_word": 14, "cam_type": "medium", "description": "intro", "lugar": "sala", "props": []},
  {"start_word": 15, "end_word": 30, "cam_type": "close", "description": "detalle", "lugar": "laboratorio", "props": ["organ"]},
  ...
]

start_word / end_word son índices en words.json (0-based).
Alternativa: usar start_s / end_s con timestamps en segundos.
"""
import argparse
import json
import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import psx_plan
import registro
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return registro.load_config(CONFIG)


def seconds_to_frame(seconds: float, fps: int) -> int:
    return max(1, int(round(seconds * fps)))


def main():
    p = argparse.ArgumentParser(description="Genera shots.json desde words.json + plan")
    p.add_argument("words_json", help="words.json con timestamps por palabra")
    p.add_argument("plan_json", nargs="?", help="plan.json; sin él, PSX propone un plan")
    p.add_argument("-o", "--out", help="salida (default: shots.json en mismo dir)")
    p.add_argument("--format", default=None, help="formato (el fps sale de su JSON en pipeline/formatos/)")
    p.add_argument("--audio", help="voz_cut.wav: el último plano dura hasta el final del audio")
    p.add_argument("--estilo", choices=["actual", "psx"], default="actual")
    p.add_argument("--perfil", default=None, help="perfil de duración del formato (p. ej. largo)")
    p.add_argument("--plan-out", type=Path, help="guarda la propuesta PSX como plan.json")
    args = p.parse_args()

    cfg = load_config()
    words_path = Path(args.words_json)
    plan_path = Path(args.plan_json) if args.plan_json else None

    if not words_path.exists():
        sys.exit(f"No existe: {words_path}")
    if plan_path is not None and not plan_path.exists():
        sys.exit(f"No existe: {plan_path}")
    if plan_path is None and args.estilo != "psx":
        p.error("El estilo actual necesita plan_json")

    words = json.loads(words_path.read_text(encoding="utf-8"))
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path else None

    if plan_path and (not isinstance(plan, list) or not plan):
        sys.exit("plan.json debe ser una lista no vacía de shots")

    fmt = args.format or cfg.get("default_format", "low-poly")
    try:
        fps = registro.format_settings(fmt, cfg, estilo="psx" if args.estilo == "psx" else None)["fps"]
    except ValueError as exc:
        sys.exit(str(exc))

    total_duration = words[-1]["end"] if words else 0
    if args.audio:
        import subprocess
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=noprint_wrappers=1:nokey=1", args.audio],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0 and r.stdout.strip():
            # + la cola de mix_audio (tail_s): el último plano sigue animado mientras
            # la música se funde, en vez de congelar el último cuadro.
            total_duration = float(r.stdout.strip()) + float(cfg.get("tail_s", 0.0))
    print(f"words: {len(words)}, duración: {total_duration:.2f}s, fps: {fps}", file=sys.stderr)
    if args.estilo == "psx":
        try:
            psx_plan.validate_words(words)
            if plan is None:
                plan = psx_plan.propose(words, total_duration, args.perfil)
                if args.plan_out:
                    args.plan_out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        except (ValueError, KeyError, TypeError) as exc:
            p.exit(1, f"FALLA: {exc}\n")

    if args.estilo == "psx" and args.audio and plan:
        plan = psx_plan.absorb_tail(plan, words, total_duration, args.perfil)

    # 1) Inicio de cada plano = inicio de su primera palabra (corte en inicio de palabra).
    starts, word_ranges = [], []
    for i, shot in enumerate(plan):
        if "start_word" in shot:
            sw = int(shot["start_word"])
            ew = min(int(shot.get("end_word", len(words) - 1)), len(words) - 1)
            if sw < 0 or sw >= len(words) or ew < sw:
                sys.exit(f"Plano {i + 1}: start_word={sw} fuera de rango ({len(words)} palabras)")
            starts.append(0.0 if i == 0 else words[sw]["start"])
            word_ranges.append((sw, ew))
        elif "start_s" in shot:
            starts.append(0.0 if i == 0 else float(shot["start_s"]))
            word_ranges.append(None)
        else:
            sys.exit(f"Plano {i + 1} necesita start_word/end_word o start_s/end_s")

    # 2) Planos contiguos: cada uno termina donde empieza el siguiente; el último, con el audio.
    if fmt == "3d-documental" and all("start_s" in s and "end_s" in s for s in plan):
        # Conserva las proporciones del storyboard al llegar la voz real.
        planned_duration = float(plan[-1]["end_s"])
        if planned_duration <= 0 or total_duration <= 0:
            sys.exit("El documental necesita duración de plan y palabras positivas")
        starts = [float(s["start_s"]) * total_duration / planned_duration for s in plan]
    shots = []
    for i, shot in enumerate(plan):
        start_s = starts[i]
        end_s = starts[i + 1] if i + 1 < len(plan) else total_duration
        start_frame = int(round(start_s * fps)) + 1
        end_frame = (int(round(starts[i + 1] * fps)) if i + 1 < len(plan)
                     else int(math.ceil(total_duration * fps)))
        rng = word_ranges[i]
        texto = " ".join(w["word"] for w in words[rng[0]:rng[1] + 1]) if rng else ""
        extra = {k: v for k, v in shot.items() if k not in ("start_word", "end_word", "start_s", "end_s")}
        shots.append({
            "id": i + 1,
            "start_s": round(start_s, 6),
            "end_s": round(end_s, 6),
            "start_frame": start_frame,
            "end_frame": end_frame,
            "n_frames": end_frame - start_frame + 1,
            "start_word": rng[0] if rng else None,
            "end_word": rng[1] if rng else None,
            "words": texto,
            **extra,
        })

    total_frames = sum(s["n_frames"] for s in shots)
    if args.estilo == "psx":
        errors = psx_plan.validate(shots, words, total_duration, args.perfil)
        if errors:
            p.exit(1, "FALLA: " + "; ".join(errors) + "\n")
    out = Path(args.out) if args.out else words_path.parent / "shots.json"
    out.write_text(json.dumps(shots, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"shots.json: {len(shots)} shots, {total_frames} frames ({total_frames/fps:.1f}s)", file=sys.stderr)
    print(f"  guardado: {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
