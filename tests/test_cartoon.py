"""Pruebas locales cartoon: PIL, ffmpeg y mocks; sin Blender, red ni créditos."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave
import zipfile

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blender.cartoon_atlas import EXPRESIONES, REPARTO, generar_atlas
from pipeline import finish_cartoon as finish, qa_cartoon as qa, studio, render, lint_es, plan_check, finish_gate

spec = importlib.util.spec_from_file_location("descargar_cartoon", ROOT/"setup/descargar_cartoon.py")
downloader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(downloader)


def run(*args, expected=0, **kw):
    proc = subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", text=True, **kw)
    if proc.returncode != expected:
        raise AssertionError(f"Código {proc.returncode}, esperado {expected}: {proc.stdout[-1500:]} {proc.stderr[-1500:]}")
    return proc


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def picture(size=(1080, 1920), head=True, subtitle=True):
    im = Image.new("RGB", (1080, 1920), (100, 120, 140))
    draw = ImageDraw.Draw(im)
    if head:
        draw.ellipse((350, 420, 730, 800), fill="white")
        for x in (450, 605):
            draw.ellipse((x, 550, x+25, 575), fill="black")
        draw.arc((460, 610, 620, 720), 0, 180, fill="black", width=6)
    im = im.resize(size)
    return finish.finish_frame(im, 0, [{"t0": 0, "t1": 1, "text": "Mira delante"}]) if subtitle else im


class DrawingTests(unittest.TestCase):
    def test_atlas_has_sixty_changeable_faces(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            a, b = Path(tmp)/"a.png", Path(tmp)/"b.png"
            generar_atlas(a)
            generar_atlas(b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with Image.open(a) as im:
                self.assertEqual(im.size, (1280, 768))
                self.assertEqual(len(REPARTO), 6)
                self.assertEqual(len(EXPRESIONES), 10)
                for row in range(6):
                    faces = {im.crop((col*128, row*128, (col+1)*128, (row+1)*128)).tobytes() for col in range(10)}
                    self.assertEqual(len(faces), 10)

    def test_subtitle_style_position_case_and_intervals(self):
        words = [{"word": word, "start": i*.4, "end": (i+1)*.4} for i, word in
                 enumerate("NICO MIRA EL ÁRBOL. AHORA FRENA".split())]
        groups = finish.subtitle_groups(words)
        self.assertEqual([s["text"] for s in groups], ["Nico mira", "el árbol.", "Ahora frena"])
        for size in ((1080, 1920), (1440, 2560)):
            blank = Image.new("RGB", size)
            image = finish.finish_frame(blank, .1, groups)
            box = image.getbbox()
            self.assertAlmostEqual((box[1]+box[3])/2/size[1], .71, delta=.012)
            self.assertAlmostEqual((box[0]+box[2])/2/size[0], .5, delta=.012)
            self.assertLess(box[2]-box[0], size[0]*.88)
            self.assertEqual(image.getextrema()[0][1], 255)
            self.assertIsNone(finish.finish_frame(blank, groups[-1]["t1"], groups).getbbox())

    def test_invalid_words_and_frames_are_rejected(self):
        for words in ([{"word": "hola tú", "start": 0, "end": 1}],
                      [{"word": "hola", "start": float("nan"), "end": 1}],
                      [{"word": "a", "start": 0, "end": 2}, {"word": "b", "start": 1, "end": 3}]):
            with self.assertRaises(ValueError):
                finish.subtitle_groups(words)
        with self.assertRaises(ValueError):
            finish.finish_frame(Image.new("RGB", (270, 480)), 0)

    def test_visual_detectors_accept_head_and_reject_clear_negatives(self):
        self.assertTrue(qa.head_present(picture()))
        self.assertTrue(qa.subtitles_present(picture()))
        for color in ("black", "white", "gray", "#78A8CE"):
            blank = Image.new("RGB", (1080, 1920), color)
            self.assertFalse(qa.head_present(blank), color)
            self.assertFalse(qa.subtitles_present(blank), color)
        rect = Image.new("RGB", (1080, 1920), "#607080")
        ImageDraw.Draw(rect).rectangle((200, 200, 800, 500), fill="white")
        self.assertFalse(qa.head_present(rect))
        self.assertFalse(qa.subtitles_present(picture(subtitle=False)))
        self.assertFalse(qa.head_present(picture(head=False)))

    def test_every_gate_threshold_has_a_negative(self):
        ranges = [(i*1.5, (i+1)*1.5) for i in range(40)]
        baseline = [60, ranges, .5, .75, .9]
        self.assertTrue(qa.evaluate(*baseline)["passed"])
        cases = [(0, 44), (0, 71), (1, [(i*2, (i+1)*2) for i in range(30)]),
                 (1, [(i*.7, (i+1)*.7) for i in range(40)]), (2, .2), (2, .8), (3, .49), (4, .79)]
        for index, value in cases:
            args = baseline.copy()
            args[index] = value
            self.assertFalse(qa.evaluate(*args)["passed"], args)


class IntegrationTests(unittest.TestCase):
    def test_blender_modules_import_with_stub(self):
        code = """
import sys
from types import SimpleNamespace
sys.modules['bpy'] = SimpleNamespace()
sys.modules['mathutils'] = SimpleNamespace(Matrix=object, Vector=object)
sys.path.insert(0, 'blender')
import kit_cartoon, build_shots
assert len(kit_cartoon.REPARTO) == 6
assert hasattr(kit_cartoon, 'camara')
"""
        run(sys.executable, "-c", code, cwd=ROOT)

    def test_new_selects_cartoon_and_keeps_default(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            with patch.object(studio, "shorts_dir", return_value=Path(tmp)), patch.object(studio, "load_config", return_value={}):
                with contextlib.redirect_stdout(io.StringIO()):
                    studio.cmd_new(SimpleNamespace(slug="nuevo", formato=None, format_option="cartoon", resolution="2k"))
                    studio.cmd_new(SimpleNamespace(slug="clasico", formato=None))
            meta = json.loads((Path(tmp)/"nuevo/meta.json").read_text(encoding="utf-8"))
            self.assertEqual((meta["formato"], meta["estilo"], meta["resolution"]), ("cartoon", "cartoon", "2k"))
            self.assertTrue((Path(tmp)/"nuevo/escenas.py").exists())
            self.assertIn("95–190", (Path(tmp)/"nuevo/say.txt").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((Path(tmp)/"clasico/meta.json").read_text(encoding="utf-8"))["formato"], "low-poly")

    def test_render_launches_factory_scene_and_cartoon_kit(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            write_json(Path(tmp)/"shots.json", [{"id": 1}])
            args = SimpleNamespace(short=tmp, shots="all", mode="stills", fmt="cartoon", estilo="cartoon")
            with patch.object(render.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="PLANO_OK 1", stderr="")) as proc:
                with patch.object(render.shutil, "which", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(render.render_por_planos(args, "blender", Path("unused.blend"), Path(tmp),
                                                            "EEVEE", 1440, 2560, 24, 64), 0)
            cmd = proc.call_args.args[0]
            self.assertIn("--factory-startup", cmd)
            self.assertNotIn("unused.blend", cmd)
            self.assertEqual(cmd[cmd.index("--format")+1], "cartoon")

    def test_lint_examples_and_full_cartoon_plan(self):
        for path in (ROOT/"ejemplos/cartoon-demo/guiones").glob("*.txt"):
            text = path.read_text(encoding="utf-8")
            self.assertFalse(lint_es.lint(text, formato="cartoon")[0])
            self.assertTrue(lint_es.lint(text)[0])
            self.assertTrue(lint_es.lint(text, 30, "cartoon")[0])
            self.assertTrue(lint_es.lint(text, float("nan"), "cartoon")[0])
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            d = Path(tmp)
            write_json(d/"meta.json", {"formato": "cartoon", "ficcion": True})
            write_json(d/"shots.json", [{"id": i+1, "start_s": i*1.5, "end_s": (i+1)*1.5,
                                         "description": "Ejemplo"} for i in range(40)])
            self.assertEqual(plan_check.check_shots(d, 60), [])
            (d/"facts.md").write_text("# Ficción\nHistoria inventada.", encoding="utf-8")
            self.assertEqual(plan_check.check_facts(d), [])
            (d/"facts.md").write_text("# Ficción\n- Un dato real sin fuentes.", encoding="utf-8")
            self.assertTrue(plan_check.check_facts(d))

    def test_finish_gate_runs_cartoon_in_addition_to_audio_qa(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            d = Path(tmp)
            write_json(d/"meta.json", {"formato": "cartoon"})
            responses = [SimpleNamespace(returncode=0, stdout='{"passed": true}', stderr=""),
                         SimpleNamespace(returncode=1, stdout='{"passed": false, "reasons": ["sin cabezas"]}', stderr="")]
            with patch.object(finish_gate.subprocess, "run", side_effect=responses) as proc:
                passed, reason = finish_gate.run_qa(d, d/"video.mp4")
            self.assertFalse(passed)
            self.assertIn("sin cabezas", reason)
            self.assertIn("--formato", proc.call_args_list[0].args[0])
            self.assertTrue(any("qa_cartoon.py" in str(x) for x in proc.call_args_list[1].args[0]))


class DownloadTests(unittest.TestCase):
    def test_safe_extraction_and_license_manifest(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            d = Path(tmp)
            archive = d/"pack.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../../escape.txt", "no")
            with self.assertRaises(ValueError):
                downloader.extract_zip(archive, d/"out")
            with self.assertRaises(ValueError):
                downloader.safe_path(d, "C:/escape.txt")
            with self.assertRaises(ValueError):
                downloader.validate_url("https://example.com/pack.zip")
            with patch.object(downloader, "read_url", return_value=b'<p>CC0</p><a href="/public.zip">Free</a>'), \
                 patch.object(downloader, "download") as dl, patch.object(downloader, "extract_zip"):
                record = downloader.kenney("car-kit", d)
            self.assertEqual(record["license"], "CC0-1.0")
            self.assertEqual(dl.call_args.args[0], "https://kenney.nl/public.zip")

    def test_polyhaven_dependencies_keep_relative_paths(self):
        files = {"blend": {"1k": {"blend": {"url": "https://dl.polyhaven.org/test.blend", "size": 42,
                 "include": {"textures/bark.jpg": {"url": "https://dl.polyhaven.org/bark.jpg", "size": 24}}}}}}
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            with patch.object(downloader, "json_url", side_effect=[{"authors": {"Artista": "All"}}, files]), \
                 patch.object(downloader, "download") as dl:
                record = downloader.polyhaven("tree", Path(tmp))
            self.assertEqual(record["author"], {"Artista": "All"})
            self.assertEqual(dl.call_args.args[1], Path(tmp)/"polyhaven/tree/textures/bark.jpg")


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts = ROOT/"_cartoon_validation"
        cls.artifacts.mkdir(exist_ok=True)

    def test_reference_mp4_passes_and_reports_estimation(self):
        refs = ROOT/"_calco_ref/cartoon"
        if not list(refs.glob("ref_*.png")):
            self.skipTest("Referencias no disponibles")
        video = self.artifacts/"references.mp4"
        run("ffmpeg", "-v", "error", "-y", "-framerate", 1, "-start_number", 1, "-i", refs/"ref_%02d.png",
            "-c:v", "libx264", "-crf", 18, "-pix_fmt", "yuv420p", video)
        proc = run(sys.executable, "-I", ROOT/"pipeline/qa_cartoon.py", video, "--json")
        (self.artifacts/"references.qa.json").write_text(proc.stdout, encoding="utf-8")
        result = json.loads(proc.stdout)
        self.assertTrue(result["passed"], result["reasons"])
        self.assertEqual(result["frames"], 58)
        self.assertTrue(result["low_temporal_resolution"])

    def test_synthetic_video_passes_with_plan(self):
        d = self.artifacts/"synthetic"
        d.mkdir(exist_ok=True)
        image = d/"still.png"
        picture().resize((540, 960)).save(image)
        video = d/"positive.mp4"
        run("ffmpeg", "-v", "error", "-y", "-loop", 1, "-framerate", 2, "-i", image,
            "-t", 60, "-c:v", "libx264", "-pix_fmt", "yuv420p", video)
        # El plan define 40 planos; la detección visual no puede inferir cortes de imágenes idénticas.
        plan = d/"plan.json"
        write_json(plan, [{"start_s": i*1.5, "end_s": (i+1)*1.5} for i in range(40)])
        result = qa.check_video(video, plan)
        self.assertTrue(result["passed"], result["reasons"])

    def test_clear_negative_fails_even_with_subtitle_sidecar(self):
        d = self.artifacts/"negative"
        d.mkdir(exist_ok=True)
        image = d/"still.png"
        Image.new("RGB", (540, 960), (115, 120, 125)).save(image)
        video = d/"negative.mp4"
        run("ffmpeg", "-v", "error", "-y", "-loop", 1, "-framerate", 1, "-i", image,
            "-t", 50, "-c:v", "libx264", "-pix_fmt", "yuv420p", video)
        write_json(d/"words.json", [{"word": "texto", "start": 0, "end": 50}])
        proc = run(sys.executable, "-I", ROOT/"pipeline/qa_cartoon.py", video, "--json", expected=1)
        (self.artifacts/"negative.qa.json").write_text(proc.stdout, encoding="utf-8")
        result = json.loads(proc.stdout)
        self.assertEqual(result["metrics"]["head_shots_ratio"], 0)
        self.assertEqual(result["metrics"]["subtitle_frames_ratio"], 0)

    def test_finish_mp4_contains_white_subtitles_and_audio(self):
        d = self.artifacts/"finish"
        frames = d/"frames"
        frames.mkdir(parents=True, exist_ok=True)
        for i in range(1, 5):
            picture(subtitle=False).save(frames/f"frame_{i:04d}.png")
        audio = d/"voice.wav"
        with wave.open(str(audio), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\0\0"*16000)
        words = [{"word": "MIRA", "start": 0, "end": .5}, {"word": "DELANTE", "start": .5, "end": 1}]
        video = d/"finished.mp4"
        finish.encode(frames, audio, video, fps=4, words=words)
        from pipeline.qa_look import extract_frame, probe
        decoded = extract_frame(video, .25)
        self.assertTrue(qa.subtitles_present(decoded))
        self.assertEqual(probe(video)["duration"], 1)
        self.assertIn("Mira delante", (d/"subs.srt").read_text(encoding="utf-8"))
        data = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", video).stdout)
        self.assertTrue(any(s["codec_type"] == "audio" for s in data["streams"]))

    def test_missing_video_fails_as_json(self):
        proc = run(sys.executable, "-I", ROOT/"pipeline/qa_cartoon.py", self.artifacts/"missing.mp4", "--json", expected=1)
        self.assertEqual(json.loads(proc.stdout)["status"], "FALLA")

    def test_plan_rejects_gaps_overlaps_and_missing_tail(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp)/"plan.json"
            for ranges in ([{"start_s": .5, "end_s": 60}],
                           [{"start_s": 0, "end_s": 10}, {"start_s": 11, "end_s": 60}],
                           [{"start_s": 0, "end_s": 10}, {"start_s": 9, "end_s": 60}],
                           [{"start_s": 0, "end_s": 59}],
                           [{"start_s": 0, "end_s": float("nan")}], []):
                write_json(path, ranges)
                with self.assertRaises(ValueError):
                    qa.plan_ranges(path, 60, 24)


if __name__ == "__main__":
    unittest.main()
