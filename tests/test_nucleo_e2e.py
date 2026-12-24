"""W01 punta a punta: un formato externo recorre shot_plan → render → subtítulos →
ensamblado → gate QA sin tocar el núcleo. Sin Blender: un `blender` falso en el PATH
dibuja los cuadros con los argumentos que recibe (fps, resolución, motor)."""
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from pipeline import qa_short

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "pipeline"

BLENDER_FALSO = '''#!{python}
import json, sys
from pathlib import Path
from PIL import Image
args = sys.argv[sys.argv.index("--") + 1:]
opt = {{args[i]: args[i + 1:] for i in range(len(args)) if args[i].startswith("--")}}
short, shot, out = Path(opt["--short"][0]), int(opt["--shot"][0]), Path(opt["--out"][0])
w, h = int(opt["--res"][0]), int(opt["--res"][1])
shots = json.loads((short / "shots.json").read_text(encoding="utf-8"))
item = next(s for i, s in enumerate(shots) if int(s.get("id", i + 1)) == shot)
for frame in range(item["start_frame"], item["end_frame"] + 1):
    Image.new("RGB", (w, h), (40 + frame % 50, 90, 140)).save(out / f"frame_{{frame:04d}}.png")
(out / "argumentos_blender.json").write_text(json.dumps(
    {{"fps": opt["--fps"][0], "res": [w, h], "engine": opt["--engine"][0]}}), encoding="utf-8")
print(f"PLANO_OK {{shot}}")
'''


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere ffmpeg y ffprobe")
class FormatoExternoDeExtremoAExtremoTests(unittest.TestCase):
    FPS, RES = 12, [320, 480]

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".w01-e2e-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        formatos = self.base / "formatos"
        write(formatos / "juguete.json", {
            "id": "juguete", "schema_version": 1, "extends": "low-poly",
            "fps": self.FPS, "resolution": self.RES, "engine": "CYCLES", "upscale": 1,
            "subs": {"resolution": self.RES, "size": 30, "margin_v": 90, "max_words": 2, "font": "Anton"},
            "qa": {"duration_s": {"min": 1, "max": 5, "target": 2}, "resolution": [self.RES]}})
        bin_dir = self.base / "bin"
        bin_dir.mkdir()
        blender = bin_dir / "blender"
        blender.write_text(BLENDER_FALSO.format(python=sys.executable), encoding="utf-8")
        blender.chmod(blender.stat().st_mode | stat.S_IXUSR)
        self.env = {**os.environ, "FABRICA_FORMATOS_DIR": str(formatos),
                    "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
        self.project = self.base / "demo"

    def run_cli(self, script, *args):
        result = subprocess.run([sys.executable, "-I", str(PIPELINE / script), *map(str, args)],
                                env=self.env, capture_output=True, encoding="utf-8", text=True, cwd=self.base)
        self.assertEqual(result.returncode, 0, f"{script}: {result.stdout}\n{result.stderr}")
        return result

    def test_render_subtitulos_ensamblado_y_gate_leen_el_json(self):
        d = self.project
        write(d / "meta.json", {"slug": "demo", "formato": "juguete"})
        words = [{"word": w, "start": i * .5, "end": i * .5 + .45} for i, w in enumerate(["Una", "frase", "muy", "corta"])]
        write(d / "words.json", words)
        write(d / "plan.json", [{"start_word": 0, "end_word": 3, "cam_type": "medium",
                                 "description": "prueba", "props": []}])

        # shot_plan: los cuadros salen de los 12 fps del JSON (2 s -> 24 cuadros).
        self.run_cli("shot_plan.py", d / "words.json", d / "plan.json", "-o", d / "shots.json", "--format", "juguete")
        shots = json.loads((d / "shots.json").read_text(encoding="utf-8"))
        self.assertEqual((shots[0]["start_frame"], shots[0]["end_frame"]), (1, 24))

        # render: motor, resolución y fps llegan a Blender desde el JSON.
        blend = self.base / "escena.blend"
        blend.touch()
        frames = d / "frames"
        self.run_cli("render.py", blend, frames, "--format", "juguete", "--short", d, "--mode", "frames")
        visto = json.loads((frames / "argumentos_blender.json").read_text(encoding="utf-8"))
        self.assertEqual(visto, {"fps": str(self.FPS), "res": self.RES, "engine": "CYCLES"})
        self.assertEqual(len(list(frames.glob("frame_*.png"))), 24)

        # subtítulos: perfil del JSON (resolución, tamaño, 2 palabras por subtítulo).
        audio = d / "mix.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                        str(audio)], check=True, capture_output=True)
        self.run_cli("subs_es.py", d / "words.json", "--out-dir", d, "--formato", "juguete")
        ass = (d / "subs.ass").read_text(encoding="utf-8")
        self.assertIn("PlayResX: 320", ass)
        self.assertIn("PlayResY: 480", ass)
        self.assertIn("Default,Anton,30,", ass)
        self.assertEqual(ass.count("Dialogue:"), 2)
        self.assertEqual(len((d / "subs.srt").read_text(encoding="utf-8").strip().split("\n\n")), 2)

        # ensamblado: fps del JSON, resolución intacta.
        video = d / "demo_final.mp4"
        self.run_cli("assemble.py", frames, audio, "--format", "juguete", "--subs", d / "subs.ass", "-o", video)
        stream = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=r_frame_rate,width,height", "-of", "json", str(video)],
            check=True, capture_output=True, encoding="utf-8", text=True).stdout)["streams"][0]
        self.assertEqual(stream["r_frame_rate"], f"{self.FPS}/1")
        self.assertEqual([stream["width"], stream["height"]], self.RES)

        # gate: qa_short usa fps, resolución y duración del JSON sobre el video real.
        with patch.dict(os.environ, {"FABRICA_FORMATOS_DIR": self.env["FABRICA_FORMATOS_DIR"]}), \
             patch.object(sys, "argv", ["qa_short", str(video), "--json", "--formato", "juguete"]), \
             patch.object(qa_short, "measure_loudness", return_value=(-15.0, -2)), \
             redirect_stdout(io.StringIO()) as salida:
            with self.assertRaises(SystemExit) as resultado:
                qa_short.main()
        self.assertEqual(resultado.exception.code, 0, salida.getvalue())
        informe = json.loads(salida.getvalue())
        self.assertTrue(informe["passed"], informe)
        self.assertEqual(informe["checks"]["fps"], self.FPS)
        self.assertEqual(informe["checks"]["resolucion"], "320x480")

    def test_sin_formato_registrado_los_lectores_fallan_claro(self):
        d = self.project
        write(d / "words.json", [{"word": "hola", "start": 0, "end": .5}])
        result = subprocess.run([sys.executable, "-I", str(PIPELINE / "subs_es.py"), str(d / "words.json"),
                                 "--formato", "no-existe"], env=self.env, capture_output=True, encoding="utf-8", text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Formato desconocido", result.stderr)


if __name__ == "__main__":
    unittest.main()
