"""Pruebas offline: métricas reales, ffmpeg, rutas de CLI y contratos sin Blender."""
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import qa_3danim as qa
import estimate_3danim as estimate
import studio
import render
import lint_es
import plan_check
import finish_gate
import cloud_pack
import qa_short

# Solo imagen del short/render. Algunas capturas muestran únicamente un fragmento:
# se reencuadra dentro del fragmento visible, sin tomar menús ni controles.
# 01/03/04/10 no contienen un plano utilizable del short: exclusión explícita.
CROPS = {2: (292, 134, 355, 246), 5: (430, 0, 835, 720), 6: (280, 0, 685, 720),
         7: (480, 80, 795, 640), 8: (400, 0, 805, 720), 9: (610, 0, 907, 528),
         11: (472, 0, 823, 624), 12: (720, 0, 828, 192), 13: (628, 0, 736, 192)}


def write_json(path, data):
    Path(path).write_text(json.dumps(data), encoding="utf-8")


def run(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", text=True, check=True)


def synthetic():
    image = Image.new("RGB", (540, 960), (110, 170, 200))
    draw = ImageDraw.Draw(image)
    draw.ellipse((65, 140, 475, 840), fill=(194, 130, 99))
    draw.line((250, 220, 285, 750), fill=(130, 60, 48), width=5)
    for y in range(260, 750, 55):
        draw.arc((225, y, 307, y + 40), 10, 195, fill=(38, 54, 67), width=3)
    return image


def kit_module():
    with patch.dict(sys.modules, {"bpy": SimpleNamespace(), "mathutils": SimpleNamespace(Vector=object)}):
        spec = importlib.util.spec_from_file_location("kit_3danim_test", ROOT / "blender/kit_3danim.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


class MetricsTests(unittest.TestCase):
    def test_synthetic_passes_and_each_negative_fails(self):
        good = synthetic()
        info = {"width": 540, "height": 960}
        self.assertTrue(qa.evaluate([qa.measure(good)], info, [(0, 2.5)])["passed"])
        rng = np.random.default_rng(3)
        noisy = Image.fromarray(np.uint8(rng.integers(0, 256, (960, 540, 3))))
        for image, key in [(good.filter(ImageFilter.GaussianBlur(12)), "sharpness"),
                            (Image.new("RGB", good.size, "gray"), "saturation"),
                            (Image.new("RGB", good.size, "red"), "saturation"), (noisy, "noise")]:
            result = qa.evaluate([qa.measure(image)], info, [(0, 2.5)])
            self.assertFalse(next(c for c in result["checks"] if c["check"] == key)["passed"], result)
        self.assertFalse(qa.evaluate([qa.measure(good)], {"width": 960, "height": 540}, [(0, 2.5)])["passed"])
        for dur in (.5, 7):
            self.assertFalse(qa.evaluate([qa.measure(good)], info, [(0, dur)])["passed"])

    def test_timing_continuity_and_coverage(self):
        info = {"fps": 24, "duration": 5}
        shots = [{"start_frame": 1, "end_frame": 60}, {"start_frame": 61, "end_frame": 120}]
        self.assertEqual(qa.intervals_from_plan(shots, info), [(0, 2.5), (2.5, 5)])
        for invalid in ([], [{"start_s": 1, "end_s": 5}], [{"start_s": 0, "end_s": 4}],
                        [{"start_s": 0, "end_s": 3}, {"start_s": 2, "end_s": 5}],
                        [{"start_s": 0, "end_s": float("nan")}], [{"start_word": 0}]):
            with self.assertRaises(ValueError):
                qa.intervals_from_plan(invalid, info)


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = ROOT / "_3danim_validation"
        cls.out.mkdir(exist_ok=True)

    def gate(self, video, *args):
        result = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/qa_3danim.py"),
                                 str(video), "--json", *map(str, args)], capture_output=True, encoding="utf-8", text=True)
        data = json.loads(result.stdout)
        (video.with_suffix(".qa.json")).write_text(result.stdout, encoding="utf-8")
        return result.returncode, data

    def test_references_cropped_in_test_pass_as_mp4(self):
        refs = ROOT / "_calco_ref/3d-animado"
        if not (refs / "ref_02.png").exists():
            self.skipTest("No están las referencias locales")
        frames = self.out / "referencias"
        frames.mkdir(exist_ok=True)
        shots = []
        for i, (number, box) in enumerate(CROPS.items()):
            with Image.open(refs / f"ref_{number:02}.png") as image:
                crop = image.crop(box)
                self.assertEqual(crop.width * 16, crop.height * 9)
                crop.resize((540, 960), Image.Resampling.LANCZOS).save(frames / f"frame_{i+1:02}.png")
            shots.append({"start_s": i * 2, "end_s": (i + 1) * 2})
        write_json(frames / "shots.json", shots)
        write_json(frames / "recortes.json", {"crops": CROPS, "excluded": [1, 3, 4, 10],
                                               "timing": "2 s asignados por still; no mide montaje original"})
        video = frames / "referencias.mp4"
        run("ffmpeg", "-v", "error", "-y", "-framerate", "1/2", "-i", frames / "frame_%02d.png",
            "-r", 24, "-c:v", "libx264", "-crf", 18, "-pix_fmt", "yuv420p", video)
        rc, data = self.gate(video)
        self.assertEqual(rc, 0, data)
        self.assertEqual(data["samples"], len(CROPS))
        self.assertEqual(data["status"], "PASA")

    def test_synthetic_mp4_and_negative_exit_codes(self):
        source = self.out / "sintetico.png"
        synthetic().save(source)
        good = self.out / "sintetico.mp4"
        run("ffmpeg", "-v", "error", "-y", "-loop", 1, "-i", source, "-t", 2.5,
            "-r", 24, "-c:v", "libx264", "-crf", 18, "-pix_fmt", "yuv420p", good)
        rc, data = self.gate(good)
        self.assertEqual(rc, 0, data)
        for name, filt, duration in [("borroso", "gblur=sigma=14", "2.5"),
                                      ("horizontal", "scale=960:540", "2.5"),
                                      ("plano_largo", "null", "5")]:
            video = self.out / f"negativo_{name}.mp4"
            run("ffmpeg", "-v", "error", "-y", "-loop", 1, "-i", source, "-vf", filt,
                "-t", duration, "-r", 24, "-c:v", "libx264", "-crf", 18, "-pix_fmt", "yuv420p", video)
            rc, data = self.gate(video)
            self.assertEqual(rc, 1, data)
            self.assertEqual(data["status"], "FALLA")
        rc, data = self.gate(self.out / "inexistente.mp4")
        self.assertEqual(rc, 1)
        self.assertFalse(data["passed"])


class GeometryTests(unittest.TestCase):
    def test_kit_import_and_contained_deterministic_branches(self):
        kit = kit_module()
        a = kit.ramas_volumen(seed=8)
        self.assertEqual(a, kit.ramas_volumen(seed=8))
        self.assertNotEqual(a, kit.ramas_volumen(seed=9))
        self.assertEqual(len(a), 15)
        endpoints = {tuple(path[-1]) for path, _ in a}
        for i, (path, radius) in enumerate(a):
            self.assertGreater(radius, 0)
            if i:
                self.assertIn(tuple(path[0]), endpoints)
            for x, y, z in path:
                self.assertLessEqual((x*x + y*y) / .095**2 + ((z - .4) / .4)**2, 1.00001)

    def test_suture_crosses_surface_and_visemes_use_global_seconds(self):
        kit = kit_module()
        z = [p[2] for p in kit.puntos_sutura()]
        self.assertLess(min(z), .002)
        self.assertGreater(max(z), .002)
        words = [{"word": "cámara", "start": 10, "end": 11}, {"word": "m", "start": 12, "end": 12.5}]
        events = kit.visemas(words)
        self.assertEqual([e["visema"] for e in events], ["A", "A", "A", "M"])
        self.assertEqual(events[0]["start"], 10)
        self.assertEqual(events[-1]["end"], 12.5)
        with self.assertRaises(ValueError):
            kit.visemas(words[::-1])

    def test_obj_parser_excludes_helper_faces_and_normalizes_axes(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "base.obj"
            path.write_text("v 0 0 0\nv 1 2 1\nv -1 2 1\nv 0 80 0\ng body\nf 1/1 2/2 3/3\ng helper\nf 1 2 4\n", encoding="utf-8")
            verts, faces = kit_module().leer_base_obj(path)
            self.assertEqual(len(verts), 3)
            self.assertEqual(faces, [(0, 1, 2)])
            self.assertEqual(max(v[2] for v in verts), 1.75)
            self.assertLess(verts[1][1], 0)

    def test_render_device_selection_fails_closed_and_preview_is_16_samples(self):
        kit = kit_module()
        scene = SimpleNamespace(render=SimpleNamespace(image_settings=SimpleNamespace()),
                                cycles=SimpleNamespace(), view_settings=SimpleNamespace())
        gpu = SimpleNamespace(type="OPTIX", name="GPU de prueba", use=False)
        cpu = SimpleNamespace(type="CPU", name="CPU de prueba", use=True)
        prefs = SimpleNamespace(devices=[gpu, cpu], get_devices=lambda: None)
        kit.bpy = SimpleNamespace(context=SimpleNamespace(scene=scene, preferences=SimpleNamespace(
            addons={"cycles": SimpleNamespace(preferences=prefs)})), app=SimpleNamespace(version_string="stub"))
        with patch.object(kit.platform, "system", return_value="Linux"):
            hw = kit.ajustes_3danim(resolucion=1440, muestras=128)
            self.assertTrue(gpu.use)
            self.assertFalse(cpu.use)
            self.assertEqual(hw["resolution"], [1440, 2560])
            self.assertEqual(scene.cycles.denoiser, "OPTIX")
            prefs.devices = [cpu]
            with self.assertRaises(RuntimeError):
                kit.ajustes_3danim()
            hw = kit.ajustes_3danim(preview=True)
            self.assertEqual(hw["backend"], "CPU")
            self.assertEqual(hw["samples"], 16)
            self.assertEqual(hw["resolution"], [540, 960])
        with patch.object(kit.platform, "system", return_value="Darwin"):
            with self.assertRaises(RuntimeError):
                kit.ajustes_3danim()


class PipelineTests(unittest.TestCase):
    def test_download_contract_without_network(self):
        spec = importlib.util.spec_from_file_location("download_3d", ROOT / "setup/descargar_3d-animado.py")
        downloader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(downloader)
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            dest = Path(directory)
            target = dest / downloader.ASSETS["humano"]["file"]
            target.write_bytes(b"# CC0\nv 0 0 0\n")
            with patch.object(downloader.urllib.request, "urlopen") as network:
                record = downloader.download("humano", dest)
            network.assert_not_called()
            self.assertEqual(record["license"], "CC0-1.0")
            self.assertEqual(len(record["sha256"]), 64)
            target.write_bytes(b"<html>error</html>")
            with self.assertRaises(ValueError):
                downloader.validate(target, "humano")

    def test_editorial_and_audio_gate_accept_longer_3d_only(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            short = Path(directory)
            text = (ROOT / "ejemplos/3d-animado-demo/guiones/flujo.txt").read_text(encoding="utf-8")
            (short / "say.txt").write_text(text, encoding="utf-8")
            write_json(short / "meta.json", {"formato": "3d-animado"})
            write_json(short / "words.json", [{"word": "prueba", "start": 0, "end": 36}])
            self.assertEqual(plan_check.check_say(short), [])
            lines = text.splitlines()
            write_json(short / "shots.json", [{"id": i + 1, "start_s": i * 36 / len(lines),
                "end_s": (i + 1) * 36 / len(lines), "description": line} for i, line in enumerate(lines)])
            self.assertEqual(plan_check.check_shots(short, 36), [])
            video = short / "video.mp4"
            video.touch()
            probe = {"format": {"duration": "54"}, "streams": [
                {"codec_type": "video", "width": 1440, "height": 2560}, {"codec_type": "audio"}]}
            with patch.object(qa_short, "probe", return_value=probe), \
                 patch.object(qa_short, "measure_loudness", return_value=(qa_short.TARGETS["lufs"]["target"], -2)), \
                 patch.object(sys, "argv", ["qa_short.py", str(video), "--json"]):
                with self.assertRaises(SystemExit) as result:
                    qa_short.main()
                self.assertEqual(result.exception.code, 0)
                write_json(short / "meta.json", {"formato": "low-poly"})
                with self.assertRaises(SystemExit) as result:
                    qa_short.main()
                self.assertEqual(result.exception.code, 1)

    def test_estimate_requires_matching_real_gpu_measurement(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            short = Path(directory)
            write_json(short / "shots.json", [{"start_frame": 1, "end_frame": 60}, {"start_frame": 61, "end_frame": 120}])
            data = {"engine": "CYCLES", "backend": "OPTIX", "preview": False, "samples": 96,
                    "resolution": [1080, 1920], "seconds_per_frame": 30, "devices": ["fixture"],
                    "blender": "fixture", "shot": 1, "frame": 30, "input_fingerprint": estimate.fingerprint(short)}
            path = short / "medicion.json"
            write_json(path, data)
            self.assertEqual(estimate.estimate(short, path)["gpu_hours"], 1)
            for change in ({"backend": "CPU"}, {"preview": True}, {"samples": 16},
                           {"input_fingerprint": "viejo"}, {"seconds_per_frame": -1},
                           {"seconds_per_frame": float("nan")}):
                write_json(path, {**data, **change})
                with self.assertRaises(ValueError):
                    estimate.estimate(short, path)

    def test_new_format_flag_and_preview_never_write_final_stamp(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            base = Path(directory)
            with patch.object(studio, "shorts_dir", return_value=base), patch.object(studio, "load_config", return_value={}), \
                 patch.object(sys, "argv", ["studio.py", "new", "demo", "--format", "3d-animado"]):
                studio.main()
            short = base / "demo"
            meta = json.loads((short / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["render"]["motor"], "cycles")
            self.assertTrue((short / "escenas.py").exists())
            sentinel = short / "frames/existing.png"
            sentinel.write_bytes(b"preservar")
            args = SimpleNamespace(slug="demo", shots="all", force=False, preview=True)
            with patch.object(studio, "slug_dir", return_value=short), patch.object(studio, "load_config", return_value={}), \
                 patch.object(studio, "check_prereqs"), patch.object(studio, "run_script", return_value=0) as runner, \
                 patch.object(studio, "write_render_stamp") as stamp:
                studio.cmd_render(args)
            self.assertIn("--preview", runner.call_args.args[1])
            self.assertEqual(Path(runner.call_args.args[1][1]), short / "preview/frames")
            stamp.assert_not_called()
            self.assertEqual(sentinel.read_bytes(), b"preservar")

    def test_builder_arguments_and_nonexistent_shot_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            short = Path(directory)
            write_json(short / "shots.json", [{"id": 1}])
            args = SimpleNamespace(short=str(short), shots="1", mode="stills", estilo="actual",
                                   fmt="3d-animado", dispositivo="auto", preview=True, benchmark=None)
            with patch.object(render.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="PLANO_OK 1", stderr="")) as runner, \
                 patch.object(render.shutil, "which", return_value=None):
                self.assertEqual(render.render_por_planos(args, "blender", "base.blend", short, "CYCLES", 540, 960, 24, 16), 0)
            cmd = runner.call_args.args[0]
            self.assertIn("--preview", cmd)
            self.assertEqual(cmd[cmd.index("--format") + 1], "3d-animado")
            args.shots = "9"
            with self.assertRaises(ValueError):
                render.render_por_planos(args, "blender", "base", short, "CYCLES", 540, 960, 24, 16)

    def test_final_gate_rechecks_3danim(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            short = Path(directory)
            write_json(short / "meta.json", {"formato": "3d-animado"})
            responses = [SimpleNamespace(stdout='{"passed": true}', stderr="", returncode=0),
                         SimpleNamespace(stdout='{"passed": false, "reasons": ["nitidez"]}', stderr="", returncode=1)]
            with patch.object(finish_gate.subprocess, "run", side_effect=responses) as runner:
                passed, message = finish_gate.run_qa(short, short / "final.mp4")
                self.assertFalse(passed)
                self.assertIn("nitidez", message)
                self.assertTrue(any("qa_3danim.py" in str(a) for a in runner.call_args.args[0]))

    def test_cloud_motor_manifest_excludes_previews_secrets_and_references(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            base = Path(directory)
            skill = base / "skill"
            skill.mkdir()
            (skill / "kit.py").write_text("# propio", encoding="utf-8")
            (skill / "_3danim_validation").mkdir()
            (skill / "_3danim_validation/ref.png").write_bytes(b"ref")
            short = base / "shorts/demo"
            (short / "preview").mkdir(parents=True)
            (short / "preview/frame.png").write_bytes(b"preview")
            write_json(short / "meta.json", {"formato": "3d-animado"})
            target = base / "demo.tar"
            with patch.object(cloud_pack, "SKILL", skill), patch.object(cloud_pack.Path, "cwd", return_value=base), \
                 patch.object(sys, "argv", ["cloud_pack.py", "demo", "--motor", "cycles", "-o", str(target)]):
                cloud_pack.main()
            with tarfile.open(target) as archive:
                self.assertEqual(json.load(archive.extractfile("render_plan.json"))["motor"], "cycles")
                self.assertFalse(any("preview" in name or "validation" in name for name in archive.getnames()))
            for filename in ("skill/.env.private", "skill/credentials.json", "skill/secret.key"):
                self.assertIsNone(cloud_pack.filtro(set())(tarfile.TarInfo(filename)))

    def test_lint_examples_and_legacy_contract(self):
        for name in ("sutura", "flujo", "escalas"):
            text = (ROOT / f"ejemplos/3d-animado-demo/guiones/{name}.txt").read_text(encoding="utf-8")
            errors, warnings = lint_es.lint(text, 36, "3d-animado")
            self.assertEqual(errors + warnings, [], name)
            self.assertTrue(lint_es.lint(text, 36)[0], "El contrato antiguo mantiene máximo 96 palabras")
        self.assertTrue(lint_es.lint("¿Qué pasa si mirá esto?", 3, "3d-animado")[0])
        self.assertTrue(lint_es.lint("texto", float("nan"), "3d-animado")[0])


if __name__ == "__main__":
    unittest.main()
