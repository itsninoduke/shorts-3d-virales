"""Pruebas locales PSX. No requieren Blender, red ni servicios de pago.

Ejecutar: python3 -m unittest discover -s tests -v
Deja vídeos y mediciones revisables en _psx_validation/ (solo fixtures propios).
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import finish_psx as finish, qa_look as qa, render, studio, finish_gate


def run(*args):
    proc = subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", text=True)
    if proc.returncode:
        raise AssertionError(f"Comando falló ({proc.returncode}): {proc.stderr[-2000:]} {proc.stdout[-2000:]}")
    return proc


def json_file(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def synthetic_image():
    image = Image.new("RGB", (270, 480))
    draw = ImageDraw.Draw(image)
    for x in range(270):
        v = .1 + .9 * x / 269
        draw.line((x, 0, x, 479), fill=(round(v * 255), round(v * .74 * 255), round(v * .5 * 255)))
    return image


class PixelTests(unittest.TestCase):
    def test_levels_clip_and_linear(self):
        image = Image.new("RGB", (5, 1))
        image.putdata([(0, 33, 34), (100, 128, 200), (247, 248, 255), (34, 34, 34), (100, 100, 100)])
        graded = finish.grade_image(image)
        got = [graded.getpixel((x, 0)) for x in range(5)]
        self.assertEqual(got[:3], [(0, 0, 1), (80, 113, 199), (255, 255, 255)])

    def test_grade_false_and_integer_upscale(self):
        image = synthetic_image()
        result = finish.finish_frame(image, 0, grade=False)
        self.assertIsNone(ImageChops.difference(result.resize(image.size, Image.Resampling.NEAREST), image).getbbox())
        self.assertEqual(qa.block_ratio(result), 1)
        self.assertNotEqual(finish.finish_frame(image, 0).getpixel((400, 400)), result.getpixel((400, 400)))
        with self.assertRaises(ValueError):
            finish.finish_frame(Image.new("RGB", (271, 480)), 0)

    def test_subtitles_width_count_case_and_timing(self):
        words = [{"word": text, "start": i * .2, "end": (i + 1) * .2}
                 for i, text in enumerate("POR QUÉ se te DUERME el brazo cuando descansas".split())]
        groups = finish.subtitle_groups(words)
        self.assertEqual(" ".join(g["text"] for g in groups), "por qué se te duerme el brazo cuando descansas")
        for group in groups:
            bbox = finish.font(10).getbbox(group["text"])
            self.assertLessEqual(bbox[2] - bbox[0] + 2, 135)
            self.assertTrue(1 <= len(group["text"].split()) <= 5)
        image = Image.new("RGB", (270, 480))
        drawn = finish.draw_text(image, .1, groups)
        box = drawn.getbbox()
        self.assertLessEqual(box[2] - box[0], 135)
        self.assertTrue(320 <= box[1] < 336)
        self.assertLessEqual(box[3], 340)
        self.assertIn((230, 240, 0), {color for _, color in drawn.getcolors(270 * 480)})
        self.assertIsNone(finish.draw_text(image, groups[-1]["t1"], groups).getbbox())

    def test_labels_style_position_and_half_open_time(self):
        blank = Image.new("RGB", (270, 480))
        for style, x, y, color in [("cap", 21, 67, finish.GREEN), ("top", 135, 41, (255, 255, 255)),
                                    ("label", 54, 96, finish.GREEN)]:
            label = {"t0": 1, "t1": 2, "text": "abc", "style": style, "x": .2, "y": .2}
            finish.validate_labels([label])
            self.assertIsNone(finish.draw_text(blank, .99, labels=[label]).getbbox())
            image = finish.draw_text(blank, 1, labels=[label])
            box = image.getbbox()
            self.assertLessEqual(abs(box[1] - y), 2)
            self.assertLessEqual(abs(((box[0] + box[2]) / 2 if style == "top" else box[0]) - x), 3)
            self.assertIn(color, {c for _, c in image.getcolors(270 * 480)})
            self.assertIsNone(finish.draw_text(blank, 2, labels=[label]).getbbox())
        with self.assertRaises(ValueError):
            finish.validate_labels([{"t0": 0, "t1": 1, "text": "a", "style": "label"}])

    def test_qa_ignores_subtitle_band_but_detects_smoothing(self):
        image = synthetic_image()
        baseline = qa.measure(image)
        image.paste("white", (0, 264, 270, 384))
        self.assertEqual(qa.measure(image), baseline)
        # Un gradiente de <1 unidad RGB/píxel puede redondear igual tras interpolar.
        # Bordes de alto contraste hacen observable la interpolación en esta prueba.
        draw = ImageDraw.Draw(image)
        for x in range(0, 270, 2):
            draw.line((x, 0, x, 479), fill="black")
        self.assertLess(qa.block_ratio(image.resize((1080, 1920), Image.Resampling.BILINEAR)), .95)

    def test_plan_boundaries_grade_and_sampling(self):
        ranges = finish.shot_ranges([{"start_frame": 1, "end_frame": 4},
                                     {"start_frame": 5, "end_frame": 8, "grade": False}], 4)
        self.assertTrue(finish.grade_at(.75, ranges))
        self.assertFalse(finish.grade_at(1, ranges))
        with self.assertRaises(ValueError):
            finish.grade_at(2, ranges)
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".psx-test-") as directory:
            plan = Path(directory) / "shots.json"
            json_file(plan, [{"start_frame": 1, "end_frame": 4}, {"start_frame": 5, "end_frame": 8}])
            times, _ = qa.sample_times(Path(directory) / "test.mp4", {"fps": 4, "duration": 2}, plan)
            self.assertEqual(times, [.5, 1.5])
            json_file(plan, [])
            with self.assertRaises(ValueError):
                qa.sample_times(Path(directory) / "test.mp4", {"fps": 4, "duration": 2}, plan)

    def test_rejects_gaps_and_unordered_words(self):
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".psx-test-") as directory:
            for i in (1, 3):
                Image.new("RGB", (270, 480)).save(Path(directory) / f"frame_{i:04}.png")
            with self.assertRaises(ValueError):
                finish.frame_sequence(directory)
        with self.assertRaises(ValueError):
            finish.subtitle_groups([{"word": "a", "start": 1, "end": 2}, {"word": "b", "start": 0, "end": 1}])


class PipelineTests(unittest.TestCase):
    def test_render_scripts_compile_and_default_is_unchanged(self):
        actual = render.build_render_script("CYCLES", 500, 900, 24, 64, "/output")
        psx = render.build_render_script("CYCLES", 500, 900, 24, 64, "/output", "psx")
        compile(actual, "actual", "exec")
        compile(psx, "psx", "exec")
        self.assertIn("s.cycles.samples = 64", actual)
        self.assertNotIn("kit_lowpoly", actual)
        self.assertIn("kit_lowpoly.ajustes_psx()", psx)
        self.assertNotIn("s.cycles.samples", psx)

    def test_blender_modules_import_with_bpy_stub(self):
        # Solo prueba carga/sintaxis; NO sustituye el render real en Blender.
        with patch.dict(sys.modules, {"bpy": SimpleNamespace(),
                                      "mathutils": SimpleNamespace(Matrix=object, Vector=object)}):
            spec = importlib.util.spec_from_file_location("kit_lowpoly", ROOT / "blender/kit_lowpoly.py")
            kit = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(kit)
            with patch.dict(sys.modules, {"kit_lowpoly": kit}):
                spec = importlib.util.spec_from_file_location("build_shots_test", ROOT / "blender/build_shots.py")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                self.assertTrue(callable(module.main))
                self.assertTrue(callable(kit.fondo_agua))
                self.assertTrue(callable(kit.camara_psx))

    def test_studio_passes_style_and_keeps_legacy_assembly(self):
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".psx-test-") as directory:
            short = Path(directory)
            (short / "frames").mkdir()
            args = SimpleNamespace(slug="test", shots="all", force=False)
            with patch.object(studio, "slug_dir", return_value=short), \
                 patch.object(studio, "check_prereqs"), patch.object(studio, "mark_time"), \
                 patch.object(studio, "write_render_stamp"), patch.object(studio, "gate_passed", return_value=True), \
                 patch.object(studio, "exigir_aprobacion"), \
                 patch.object(studio, "load_config", return_value={"formats": {"low-poly": {"fps": 12}}}), \
                 patch.object(studio, "run_script", return_value=0) as runner:
                for style in ("actual", "psx"):
                    json_file(short / "meta.json", {"formato": "low-poly", "estilo": style})
                    runner.reset_mock()
                    with self.assertRaises(SystemExit) as exit_code:
                        studio.cmd_armar(args)
                    self.assertEqual(exit_code.exception.code, 0)
                    script, arguments = runner.call_args_list[0].args
                    self.assertEqual(script, "finish_psx.py" if style == "psx" else "assemble.py")
                    if style == "psx":
                        self.assertEqual(arguments[arguments.index("--estilo") + 1], "psx")
                        self.assertEqual(arguments[arguments.index("--fps") + 1], "12")
                    runner.reset_mock()
                    with patch.object(Path, "exists", return_value=True):
                        studio.cmd_render(args)
                    script, arguments = runner.call_args.args
                    self.assertEqual(script, "render.py")
                    self.assertEqual(arguments[arguments.index("--estilo") + 1], style)

    def test_final_gate_rechecks_psx(self):
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".psx-test-") as directory:
            short = Path(directory)
            json_file(short / "meta.json", {"estilo": "psx"})
            responses = [SimpleNamespace(stdout='{"passed": true}', stderr="", returncode=0),
                         SimpleNamespace(stdout='{"passed": false, "reasons": ["bloques"]}', stderr="", returncode=1)]
            with patch.object(finish_gate.subprocess, "run", side_effect=responses):
                passed, message = finish_gate.run_qa(short, short / "test.mp4")
                self.assertFalse(passed)
                self.assertIn("bloques", message)


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts = ROOT / "_psx_validation"
        cls.directory = cls.artifacts / "synthetic"
        cls.frames = cls.directory / "frames"
        cls.frames.mkdir(parents=True, exist_ok=True)
        cls.image = synthetic_image()
        raw = cls.image.point([round(i * .84 + .13 * 255) for i in range(256)] * 3)
        for i in range(1, 9):
            (raw if i <= 4 else cls.image).save(cls.frames / f"frame_{i:04}.png")
        cls.words = [{"word": "Por", "start": 0, "end": .25},
                     {"word": "QUÉ", "start": .25, "end": .5},
                     {"word": "pasa", "start": .5, "end": .75}]
        cls.labels = [{"t0": 0, "t1": 1, "text": "cap psx", "style": "cap"},
                      {"t0": 0, "t1": 1, "text": "prueba", "style": "top"},
                      {"t0": 1, "t1": 2, "text": "agua", "style": "label", "x": .1, "y": .4}]
        cls.shots = [{"start_frame": 1, "end_frame": 4},
                     {"start_frame": 5, "end_frame": 8, "grade": False}]
        for name, data in (("words", cls.words), ("text", cls.labels), ("shots", cls.shots)):
            json_file(cls.directory / f"{name}.json", data)
        cls.audio = cls.directory / "mix.wav"
        with wave.open(str(cls.audio), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(bytes(2 * 40000))  # 2,5 s: prueba la cola después de 2 s de frames.
        cls.video = cls.directory / "synthetic_final.mp4"
        run(sys.executable, "-I", ROOT / "pipeline/finish_psx.py", cls.frames, cls.audio,
            "--estilo", "psx", "--fps", 4, "-o", cls.video)

    def test_synthetic_video_audio_grade_text_tail_and_gate(self):
        info = qa.probe(self.video)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertAlmostEqual(info["duration"], 2.5, places=2)
        streams = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", self.video).stdout)["streams"]
        self.assertTrue(any(s["codec_name"] == "aac" for s in streams))
        for time_s, filename, grade in [(0, "frame_0001.png", True), (1.25, "frame_0006.png", False),
                                        (2.25, "frame_0008.png", False)]:
            with Image.open(self.frames / filename) as source:
                expected = finish.finish_frame(source, time_s, finish.subtitle_groups(self.words), self.labels, grade)
            decoded = qa.extract_frame(self.video, time_s)
            self.assertIsNone(ImageChops.difference(decoded, expected).getbbox())
        proc = run(sys.executable, "-I", ROOT / "pipeline/qa_look.py", self.video, "--json")
        (self.directory / "qa_look.json").write_text(proc.stdout, encoding="utf-8")
        result = json.loads(proc.stdout)
        self.assertTrue(result["passed"], result["reasons"])
        self.assertEqual(result["samples"], 2)
        self.assertTrue(all(f["blocks_equal"] == 1 for f in result["frames"]))

    def test_reference_video_passes_without_grading(self):
        refs = ROOT / "_calco_ref/psx"
        if not list(refs.glob("ref_*.png")):
            self.skipTest("Referencias visuales locales no disponibles")
        video = self.artifacts / "references.mp4"
        run("ffmpeg", "-v", "error", "-y", "-framerate", 1, "-start_number", 1,
            "-i", refs / "ref_%02d.png", "-vf", "scale=1080:1920:flags=neighbor,setsar=1",
            "-c:v", "libx264rgb", "-crf", 0, "-preset", "fast", "-pix_fmt", "rgb24", video)
        proc = run(sys.executable, "-I", ROOT / "pipeline/qa_look.py", video, "--json")
        (self.artifacts / "references.qa.json").write_text(proc.stdout, encoding="utf-8")
        result = json.loads(proc.stdout)
        self.assertTrue(result["passed"], result["reasons"])
        self.assertEqual(result["samples"], len(list(refs.glob("ref_*.png"))))
        self.assertTrue(all(f["blocks_equal"] == 1 for f in result["frames"]))

    def test_bad_scaling_and_resolution_fail_with_exit_one(self):
        for name, filter_expr, expected in [("smooth", "scale=270:480:flags=neighbor,scale=1080:1920:flags=bilinear", "integer_x4"),
                                             ("small", "scale=270:480:flags=neighbor", "resolution"),
                                             ("dark", "lutrgb=r=0:g=0:b=0", "luma_mean")]:
            video = self.artifacts / f"negative_{name}.mp4"
            run("ffmpeg", "-v", "error", "-y", "-i", self.video, "-t", 1, "-vf", filter_expr,
                "-an", "-c:v", "libx264rgb", "-crf", 0, "-preset", "fast", video)
            proc = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/qa_look.py"), str(video), "--json"],
                                  capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            result = json.loads(proc.stdout)
            self.assertFalse(result["passed"])
            self.assertTrue(any(c["check"] == expected and not c["passed"] for c in result["checks"]))

    def test_missing_video_is_json_failure(self):
        proc = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/qa_look.py"),
                               str(self.artifacts / "missing.mp4"), "--json"], capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["status"], "FALLA")


if __name__ == "__main__":
    unittest.main()
