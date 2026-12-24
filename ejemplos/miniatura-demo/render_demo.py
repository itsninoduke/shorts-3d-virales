#!/usr/bin/env python3
"""Render de seis miniaturas y montaje de comprobación de 18 s, sin voz de pago."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from escenas import PLANOS
from pipeline import thumbnail, qa_thumb
from pipeline.thumb_plan import validate_plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"_thumb_validation/demo")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--solo-plan", action="store_true")
    args = parser.parse_args(argv)
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output/"stills").mkdir(exist_ok=True)
    shots, failures, failures_crash = [], [], []
    for i, build in PLANOS.items():
        directory = output/f"plano_{i:02}"
        directory.mkdir(exist_ok=True)
        plan_path = directory/"thumb_plan.json"
        if not plan_path.exists():
            plan = validate_plan(build())
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        shots.append({"id": i, "start_s": (i-1)*3, "end_s": i*3})
        if args.solo_plan:
            continue
        try:
            image_path = directory/("thumbnail_preview.png" if args.preview else "thumbnail.png")
            report = thumbnail.render_thumbnail(plan_path, image_path, args.blender, args.preview)
            shutil.copyfile(image_path, output/"stills"/f"shot_{i:02}.png")
            print(f"Plano {i}: {report['status']}")
            if not report["passed"]:
                failures.append(i)
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            print(f"Plano {i}: FALLA — {exc}", file=sys.stderr)
            failures.append(i)
            failures_crash.append(i)
    summary = {"fallan": failures, "renderizados": [s["id"] for s in shots if s["id"] not in failures_crash]}
    (output/"resumen.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")
    if args.solo_plan:
        (output/"shots.json").write_text(json.dumps(shots, indent=2)+"\n", encoding="utf-8")
        print(f"Seis planes editables: {output}")
        return 0
    # Un plano que falla no tira abajo el resto: el montaje usa los stills que sí existen.
    available = [s for s in shots if (output/"stills"/f"shot_{s['id']:02}.png").exists()]
    (output/"shots.json").write_text(json.dumps(shots, indent=2)+"\n", encoding="utf-8")
    code = 1 if failures else 0
    if failures:
        print(f"Corrige los planos {failures}; sus imágenes y gates quedan en {output}")
    if not available:
        return 1
    seq = output/"montaje"
    shutil.rmtree(seq, ignore_errors=True)
    seq.mkdir()
    montage_shots = []
    for n, s in enumerate(available, 1):
        shutil.copyfile(output/"stills"/f"shot_{s['id']:02}.png", seq/f"shot_{n:02}.png")
        montage_shots.append({"id": s["id"], "start_s": (n-1)*3, "end_s": n*3})
    (seq/"shots.json").write_text(json.dumps(montage_shots, indent=2)+"\n", encoding="utf-8")
    video = output/"miniatura-demo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "1/3", "-start_number", "1",
                    "-i", str(seq/"shot_%02d.png"), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", str(3*len(available)), "-r", "24", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(video)], check=True)
    result = qa_thumb.check_media(video, shots=seq/"shots.json")
    (output/"demo.qa.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(result["status"]+f" — {video}")
    return 0 if (result["passed"] and not code) else 1


if __name__ == "__main__":
    sys.exit(main())
