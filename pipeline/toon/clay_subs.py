"""Pega los subtítulos Archivo Black (toon.subs) sobre los cuadros de clay y arma clay.mp4 con la voz.
Uso: python3 clay_subs.py <carpeta_frames> <words.json> <voz.wav> <salida.mp4> [fps]"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pipeline.toon import subs  # noqa: E402


def armar(frames_dir, words_json, voz, salida, fps=30):
    from PIL import Image
    pal = [{"w": w["word"], "s": w["start"], "e": w["end"]} for w in json.loads(Path(words_json).read_text(encoding="utf-8"))]
    chunks = subs.trozos(pal)
    frames = sorted(Path(frames_dir).glob("frame_*.png"))
    if not frames:
        raise SystemExit("sin cuadros")
    size = Image.open(frames[0]).size
    caps = {}
    tmp = Path(tempfile.mkdtemp())
    for i, f in enumerate(frames):
        t = i / fps
        txt = next((c["texto"] for c in chunks if c["t0"] <= t < c["t1"]), None)
        im = Image.open(f).convert("RGBA")
        if txt:
            if txt not in caps:
                caps[txt] = subs.capa(size, txt)
            im = Image.alpha_composite(im, caps[txt])
        im.convert("RGB").save(tmp / f"f_{i:05d}.png")
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-i", str(tmp / "f_%05d.png"), "-i", str(voz),
           "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(salida)]
    subprocess.run(cmd, check=True)
    for f in tmp.glob("*.png"):
        f.unlink()
    tmp.rmdir()
    return salida


if __name__ == "__main__":
    print(armar(*sys.argv[1:5], *(int(x) for x in sys.argv[5:6])))
