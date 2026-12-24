"""Pruebas sin Blender ni red. Artefactos revisables en _thumb_validation/."""
import hashlib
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

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import thumbnail, thumb_plan, thumb_vision, qa_thumb, studio
from setup import descargar_miniatura as props


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def raw_scene(subject=True):
    image = Image.new("RGB", (640, 360))
    data = []
    for y in range(360):
        for x in range(640):
            radius = ((x/640-.5)**2+(y/360-.5)**2)**.5
            value = round(40+190*max(0, 1-radius/.66))  # esquinas con luma >= 0,15
            data.append((value, value, value))
    image.putdata(data)
    image = image.resize((1280, 720), Image.Resampling.BILINEAR)
    if subject:
        draw = ImageDraw.Draw(image)
        draw.ellipse((430, 180, 520, 290), fill="#ED2028")
        draw.rounded_rectangle((430, 270, 530, 620), radius=30, fill="#ED2028")
        draw.rectangle((740, 230, 900, 520), fill="#434E60")
    return image


def good_image():
    return thumbnail.overlay_labels(raw_scene(), thumb_plan.default_plan())


def command(*args, expected=0):
    proc = subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", text=True)
    if proc.returncode != expected:
        raise AssertionError(f"Código {proc.returncode}; esperado {expected}: {proc.stdout[-2000:]} {proc.stderr[-2000:]}")
    return proc


class PlanTests(unittest.TestCase):
    def test_defaults_and_bad_plans(self):
        for count in (0, 2, 3):
            plan = thumb_plan.default_plan(count)
            self.assertIs(thumb_plan.validate_plan(plan), plan)
            self.assertLessEqual(len(thumb_plan.text_blocks(plan)), 3)
        for change in (lambda p: p.update(size=[720, 1280]),
                       lambda p: p["figures"][0].update(bbox=[.9, 0, .3, .4]),
                       lambda p: p["figures"][0].update(rotation=float("nan")),
                       lambda p: p["figures"][0].update(color="rojo"),
                       lambda p: p["figures"][0].update(pose="desconocida"),
                       lambda p: p["labels"].extend(p["labels"]),
                       lambda p: p["props"][0].update(kind="asset")):
            plan = thumb_plan.default_plan()
            change(plan)
            with self.assertRaises(ValueError):
                thumb_plan.validate_plan(plan)

    def test_celular_paquete_y_lo_que_lleva_el_maletin(self):
        for kind, extra, vale in (("celular", {}, True), ("paquete", {}, True), ("maletin", {}, True), ("maletin", {"contenido": "vacio"}, True),
                                  ("maletin", {"contenido": "oro"}, False), ("nevera", {}, False)):
            plan = thumb_plan.default_plan()
            plan["props"][0].update(kind=kind, **extra)
            with self.subTest(kind=kind, **extra):
                if vale:
                    thumb_plan.validate_plan(plan)
                else:
                    self.assertRaises(ValueError, thumb_plan.validate_plan, plan)

    def test_reference_measures_colors_labels_and_figures(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp)/"ref.png"
            good_image().save(path)
            plan = thumbnail.analyze_reference(path)
            self.assertEqual(plan["reference"]["figure_count_estimate"], 1)
            self.assertEqual(len(plan["labels"]), 2)
            self.assertEqual(plan["props"], [])
            self.assertTrue(plan["reference"]["needs_review"])
            self.assertEqual(plan["reference"]["crop"], [0, 0, 1280, 720])
            self.assertAlmostEqual(sum(c["fraction"] for c in plan["reference"]["dominant_colors"]), 1)
            self.assertTrue(all(b["text"].startswith("TEXTO") for b in plan["labels"]))
            thumb_plan.validate_plan(plan)

    def test_panel_detection_and_big_white_titles(self):
        plan = thumb_plan.default_plan(3)
        image = Image.new("RGB", (1280, 720))
        draw = ImageDraw.Draw(image)
        for i, p in enumerate(plan["panels"]):
            x0, x1 = round(i*1280/3), round((i+1)*1280/3)
            draw.rectangle((x0, 0, x1-1, 719), fill=p["color"])
            draw.ellipse((x0+110, 210, x0+290, 630), fill="#ECEFF4")
        self.assertEqual(len(thumb_vision.panel_colors(image)), 3)
        result = thumbnail.overlay_labels(image, plan)
        metrics = thumb_vision.measure(result)
        self.assertEqual(metrics["text_blocks"], 3)
        self.assertEqual(len(metrics["figures"]), 3)
        self.assertGreater(metrics["subject_height"], .15)

    def test_preserves_edited_plan_and_explicit_regeneration(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            directory = Path(tmp)
            path, plan, created = thumbnail.prepare_plan(directory)
            self.assertTrue(created)
            plan["labels"][0]["text"] = "EDITADO"
            write_json(path, plan)
            _, saved, created = thumbnail.prepare_plan(directory, reference=directory/"missing.png")
            self.assertFalse(created)
            self.assertEqual(saved["labels"][0]["text"], "EDITADO")
            _, new, _ = thumbnail.prepare_plan(directory, panel_count=2, regenerate=True)
            self.assertEqual(new["variant"], "paneles")
            with self.assertRaises(ValueError):
                thumbnail.prepare_plan(directory, reference="ref.png", explicit_plan=path)

    def test_crop_rejects_invalid_bounds_and_uses_original_pixels(self):
        image = good_image()
        cropped, bounds = thumb_vision.crop_image(image, [20, 10, 1260, 710])
        self.assertEqual(cropped.size, (1240, 700))
        self.assertEqual(cropped.getpixel((0, 0)), image.getpixel((20, 10)))
        for box in ([0, 0, 2000, 720], [1, 1, 0, 0], [0, 0, 1.5, 2]):
            with self.assertRaises(ValueError):
                thumb_vision.crop_image(image, box)


class GateTests(unittest.TestCase):
    def test_positive_and_required_thresholds(self):
        result = qa_thumb.check_image(good_image())
        self.assertTrue(result["passed"], result["reasons"])
        self.assertEqual(result["metrics"]["text_blocks"], 2)
        self.assertGreaterEqual(result["metrics"]["text_area"], .03)
        self.assertGreaterEqual(result["metrics"]["luma_std"], .14)

    def test_resolution_contrast_and_missing_text_fail_independently(self):
        tests = [(good_image().resize((640, 360)), "resolution"),
                 (good_image().resize((720, 1280)), "resolution"),
                 (good_image().resize((1281, 720)), "resolution"),
                 (Image.new("RGB", (1280, 720), "#888888"), "luma_std"),
                 (raw_scene(), "text_area")]
        for image, check in tests:
            result = qa_thumb.check_image(image)
            self.assertFalse(next(c for c in result["checks"] if c["check"] == check)["passed"])

    def test_four_blocks_fail_and_blank_boxes_are_not_text(self):
        plan = thumb_plan.default_plan()
        plan["labels"] = [{"text": text, "bbox": [x, y, .35, .14], "color": "#FFFFFF", "background": "#C50016"}
                          for text, x, y in [("UNO", .05, .07), ("DOS", .6, .07),
                                             ("TRES", .05, .77), ("CUATRO", .6, .77)]]
        result = qa_thumb.check_image(thumbnail.overlay_labels(raw_scene(), plan))
        self.assertEqual(result["metrics"]["text_blocks"], 4)
        self.assertFalse(next(c for c in result["checks"] if c["check"] == "text_blocks")["passed"])
        blank = Image.new("RGB", (1280, 720), "#101010")
        ImageDraw.Draw(blank).rectangle((30, 30, 600, 200), fill="red")
        self.assertEqual(thumb_vision.measure(blank)["text_blocks"], 0)

    def test_too_large_text_fails(self):
        plan = thumb_plan.default_plan()
        plan["labels"] = [{"text": "TEXTO ENORME", "bbox": [.04, .05, .92, .5],
                           "color": "#FFFFFF", "background": "#C50016"}]
        result = qa_thumb.check_image(thumbnail.overlay_labels(raw_scene(), plan))
        self.assertGreater(result["metrics"]["text_area"], .25)
        self.assertFalse(next(c for c in result["checks"] if c["check"] == "text_area")["passed"])

    def test_no_subject_and_small_subject_fail(self):
        plan = thumb_plan.default_plan()
        for small_subject in (False, True):
            image = Image.new("RGB", (1280, 720), "#101010")
            if small_subject:
                ImageDraw.Draw(image).ellipse((600, 450, 640, 510), fill="#ED2028")
            for label in plan["labels"]:
                label.pop("target", None)
            result = qa_thumb.check_image(thumbnail.overlay_labels(image, plan))
            self.assertLess(result["metrics"]["subject_height"], .15)
            self.assertFalse(next(c for c in result["checks"] if c["check"] == "subject_height")["passed"])

    def test_overlay_preserves_pixels_outside_labels_and_rejects_missing_font(self):
        raw = raw_scene()
        result = thumbnail.overlay_labels(raw, thumb_plan.default_plan())
        self.assertIsNone(ImageChops.difference(raw.crop((0, 650, 1280, 720)), result.crop((0, 650, 1280, 720))).getbbox())
        plan = thumb_plan.default_plan()
        plan["font"] = "missing-font.ttf"
        with self.assertRaises(ValueError):
            thumbnail.overlay_labels(raw, plan)


class IntegrationTests(unittest.TestCase):
    def test_blender_import_with_stub(self):
        with patch.dict(sys.modules, {"bpy": SimpleNamespace(), "mathutils": SimpleNamespace(Matrix=object, Vector=object)}):
            for module_name, relative in (("kit_lowpoly", "blender/kit_lowpoly.py"), ("kit_thumb", "blender/kit_thumb.py")):
                spec = importlib.util.spec_from_file_location(module_name, ROOT/relative)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                if module_name == "kit_lowpoly":
                    with patch.dict(sys.modules, {"kit_lowpoly": module}):
                        spec = importlib.util.spec_from_file_location("thumb_stub", ROOT/"blender/kit_thumb.py")
                        kit = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(kit)
                        self.assertTrue(callable(kit.construir))
                        self.assertTrue(callable(kit.encuadrar))
                    break

    def test_real_overlay_and_qa_after_simulated_blender(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            directory = Path(tmp)
            plan_path, _, _ = thumbnail.prepare_plan(directory)
            def render(cmd, **kwargs):
                work = Path(cmd[cmd.index("--out")+1])
                raw_scene().save(work/"scene_00.png")
                write_json(work/"render_manifest.json", {"size": [1280, 720], "images": ["scene_00.png"]})
                self.assertIn("--disable-autoexec", cmd)
                self.assertIn("--preview", cmd)
                return SimpleNamespace(returncode=0)
            with patch("pipeline.render.find_blender", return_value="blender"), patch.object(thumbnail.subprocess, "run", side_effect=render):
                result = thumbnail.render_thumbnail(plan_path, directory/"thumbnail_preview.png", preview=True)
            self.assertTrue(result["passed"], result["reasons"])
            self.assertFalse((directory/"thumbnail.png").exists())
            self.assertTrue((directory/"thumbnail_preview.qa.json").exists())

    def test_failed_render_preserves_existing_output(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            directory = Path(tmp)
            path, _, _ = thumbnail.prepare_plan(directory)
            output = directory/"thumbnail.png"
            good_image().save(output)
            before = output.read_bytes()
            with patch("pipeline.render.find_blender", return_value="blender"), \
                 patch.object(thumbnail.subprocess, "run", side_effect=subprocess.CalledProcessError(1, ["blender"])):
                with self.assertRaises(subprocess.CalledProcessError):
                    thumbnail.render_thumbnail(path, output)
            self.assertEqual(before, output.read_bytes())

    def test_studio_plan_only_and_legacy_dispatch(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            d = Path(tmp)
            args = SimpleNamespace(slug="test", ref="ref.png", plan=None, solo_plan=True, preview=False,
                                   regenerar_plan=False, paneles=None, crop=[0, 0, 1280, 720], blender=None)
            write_json(d/"meta.json", {"formato": "low-poly"})
            with patch.object(studio, "slug_dir", return_value=d), patch.object(studio, "mark_time"), \
                 patch.object(studio, "run_script", return_value=0) as runner:
                with self.assertRaises(SystemExit) as exit_code:
                    studio.cmd_miniatura(args)
                self.assertEqual(exit_code.exception.code, 0)
                self.assertEqual(runner.call_args.args[0], "thumbnail.py")
                self.assertIn("--solo-plan", runner.call_args.args[1])
                runner.reset_mock()
                with self.assertRaises(SystemExit):
                    studio.cmd_miniatura(SimpleNamespace(slug="test"))
                self.assertEqual(runner.call_args.args[0], "render.py")

    def test_isolated_cli_and_bad_input_exit_codes(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            directory = Path(tmp)
            command(sys.executable, "-I", ROOT/"pipeline/thumbnail.py", directory, "--solo-plan", "--paneles", 3)
            self.assertEqual(json.loads((directory/"thumb_plan.json").read_text(encoding="utf-8"))["variant"], "paneles")
            proc = command(sys.executable, "-I", ROOT/"pipeline/qa_thumb.py", directory/"missing.png", "--json", expected=1)
            self.assertEqual(json.loads(proc.stdout)["status"], "FALLA")
            command(sys.executable, "-I", ROOT/"pipeline/studio.py", "props", "buscar", "imposible_71", "--offline", "--json")


class DownloadTests(unittest.TestCase):
    def test_search_filters_models_and_future_assets(self):
        catalogue = {"desk": {"name": "Wooden desk", "type": 2},
                     "future_desk": {"name": "desk", "type": 2, "date_published": 99999999999},
                     "desk_texture": {"name": "desk", "type": 1}}
        with patch.object(props, "fetch_json", return_value=catalogue):
            self.assertEqual([x["id"] for x in props.search("mesa")], ["desk"])

    def test_download_preserves_dependencies_license_and_integrity(self):
        binary = b"synthetic model fixture"
        texture = b"synthetic image fixture"
        url = "https://dl.polyhaven.org/file/ph-assets/Models/test.gltf"
        def details(body, path):
            return {"size": len(body), "md5": hashlib.md5(body).hexdigest(), "url": path}
        entry = details(binary, url)
        entry["include"] = {"textures/a.png": details(texture, url.replace("test.gltf", "a.png"))}
        class Response(io.BytesIO):
            def geturl(self):
                return url
        def open_url(request, **kwargs):
            return Response(texture if request.full_url.endswith("a.png") else binary)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            with patch.object(props, "fetch_json", side_effect=[{"type": 2, "name": "Test", "authors": {"Autor": "model"}},
                                                               {"gltf": {"1k": {"gltf": entry}}}]), \
                 patch.object(props, "urlopen", side_effect=open_url):
                manifest = props.download("test", Path(tmp), max_mb=1)
            output = Path(tmp)/"test"
            self.assertEqual((output/"textures/a.png").read_bytes(), texture)
            self.assertEqual(manifest["license"], "CC0-1.0")
            self.assertTrue((output/"LICENSE.txt").is_file())
            self.assertTrue((output/"asset.json").is_file())
            with self.assertRaises(ValueError):
                props.download("test", Path(tmp))
            bad = dict(entry, md5="0"*32)
            with patch.object(props, "urlopen", side_effect=open_url), self.assertRaises(ValueError):
                props.download_file(bad, Path(tmp)/"broken.gltf", 1000)

    def test_rejects_external_urls_traversal_and_size(self):
        for url in ("http://polyhaven.com/x", "https://polyhaven.com.evil.test/x", "file:///tmp/x"):
            with self.assertRaises(ValueError):
                props.public_url(url)
        for path in ("../a.png", "/a.png", "C:\\a.png", "textures/../../a.png"):
            with self.assertRaises(ValueError):
                props.safe_relative(path)
        with self.assertRaises(ValueError):
            props.download_file({"size": 1024}, ROOT/"unused.gltf", 100)


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts = ROOT/"_thumb_validation"
        cls.artifacts.mkdir(exist_ok=True)
        good_image().save(cls.artifacts/"synthetic.png")
        Image.new("RGB", (1280, 720), "#202020").save(cls.artifacts/"negative.png")

    def test_synthetic_mp4_passes_and_negative_exits_one(self):
        for name, expected in (("synthetic", 0), ("negative", 1)):
            video = self.artifacts/f"{name}.mp4"
            command("ffmpeg", "-v", "error", "-y", "-loop", 1, "-i", self.artifacts/f"{name}.png",
                    "-t", 2, "-r", 2, "-c:v", "libx264rgb", "-crf", 0, "-preset", "fast", video)
            proc = command(sys.executable, "-I", ROOT/"pipeline/qa_thumb.py", video, "--json", expected=expected)
            (self.artifacts/f"{name}.qa.json").write_text(proc.stdout, encoding="utf-8")
            self.assertEqual(json.loads(proc.stdout)["samples"], 2)

    def test_reference_video_reports_measured_mismatch_without_lowering_limits(self):
        refs = ROOT/"_calco_ref/miniatura"
        if not (refs/"ref_01.png").exists():
            self.skipTest("Las referencias visuales locales no están disponibles")
        video = self.artifacts/"references.mp4"
        command("ffmpeg", "-v", "error", "-y", "-framerate", 1, "-start_number", 1,
                "-i", refs/"ref_%02d.png", "-c:v", "libx264rgb", "-crf", 0, "-preset", "fast", video)
        proc = command(sys.executable, "-I", ROOT/"pipeline/qa_thumb.py", video, "--json", expected=1)
        (self.artifacts/"references.qa.json").write_text(proc.stdout, encoding="utf-8")
        result = json.loads(proc.stdout)
        self.assertEqual(result["samples"], 6)
        # ref_02, ref_03 y ref_06 quedan fuera de la aceptación (marco de escritorio, pastillas, solo parte
        # visible): se miden y se informan, pero no se exige que pasen ni que fallen.
        self.assertTrue(result["frames"][0]["passed"], result["frames"][0]["reasons"])
        self.assertTrue(result["frames"][3]["passed"], result["frames"][3]["reasons"])
        self.assertTrue(result["frames"][4]["passed"], result["frames"][4]["reasons"])
        for index in (1, 2, 5):
            luma = next(c for c in result["frames"][index]["checks"] if c["check"] == "luma_std")
            self.assertEqual(luma["min"], .14)

    def test_removing_desktop_does_not_fix_reference_contrast(self):
        refs = ROOT/"_calco_ref/miniatura"
        if not (refs/"ref_01.png").exists():
            self.skipTest("Las referencias visuales locales no están disponibles")
        # Encuadres observados en las imágenes; ref_06 solo permite medir la parte visible.
        bounds = {1: [0, 0, 1280, 720], 2: [40, 0, 1280, 697], 3: [156, 108, 1124, 652],
                  4: [0, 0, 1280, 720], 5: [0, 0, 1280, 720], 6: [384, 181, 741, 463]}
        results = []
        for index, crop in bounds.items():
            with Image.open(refs/f"ref_{index:02}.png") as image:
                result = qa_thumb.check_image(image, crop=crop)
            results.append({"reference": f"ref_{index:02}.png", **result})
            if index in (2, 3, 4):
                self.assertLess(result["metrics"]["luma_std"], .18)
            if index == 4:
                self.assertEqual(len(result["metrics"]["figures"]), 3)
        write_json(self.artifacts/"reference_crops.qa.json", results)


if __name__ == "__main__":
    unittest.main()
