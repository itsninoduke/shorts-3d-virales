"""W00: arreglos de integración (un test por error)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))


def run(*args, expected=0):
    r = subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", text=True)
    if r.returncode != expected:
        raise AssertionError(r.stdout[-1500:] + r.stderr[-1500:])
    return r


class ShotPlanTailTests(unittest.TestCase):
    def test_audio_tail_does_not_stretch_last_shot_out_of_band(self):
        duration = 27.2
        words = [{"word": "prueba", "start": round(i / 3.4, 6), "end": round(min(duration, i / 3.4 + .24), 6)}
                 for i in range(int(duration * 3.4))]
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path = Path(tmp)
            (path / "words.json").write_text(json.dumps(words), encoding="utf-8")
            run(sys.executable, "-I", ROOT / "pipeline/shot_plan.py", path / "words.json", "--estilo", "psx",
                "--plan-out", path / "plan.json", "-o", path / "s0.json")
            run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "27.9",
                path / "voz_cut.wav")
            run(sys.executable, "-I", ROOT / "pipeline/shot_plan.py", path / "words.json", path / "plan.json",
                "--estilo", "psx", "-o", path / "shots.json", "--audio", path / "voz_cut.wav")
            shots = json.loads((path / "shots.json").read_text(encoding="utf-8"))
            self.assertTrue(all(.6 - 1e-6 <= s["end_s"] - s["start_s"] <= 2.5 + 1e-6 for s in shots))
            self.assertAlmostEqual(shots[-1]["end_s"], 28.4, places=2)


class DocumentalTitleTests(unittest.TestCase):
    def test_chart_and_scene_titles_are_black_and_at_least_4_percent(self):
        from PIL import Image
        import charts_doc, finish_doc, qa_doc
        rows = charts_doc.load_data(ROOT / "ejemplos/3d-documental-demo/datos.csv")
        chart = charts_doc.render_chart("barras", rows, 1.0)
        scene = finish_doc.overlay_title(Image.new("RGB", (1920, 1080), (200, 200, 205)), "Etapas de una vida · ilustración")
        for image in (chart, scene):
            self.assertGreaterEqual(qa_doc.measure(image)["title_ratio"], .04)
        self.assertEqual(charts_doc.TITLE_INK, "#000000")

    def test_gate_rejects_small_titles(self):
        import qa_doc
        plan = [{"id": 1, "start_s": 0, "end_s": 6, "tipo": "escena", "titulo": "x"}]
        sample = {"shot": 1, "time": 3, "luma_mean": .8, "title_sample": True, "title_ratio": .015}
        result = qa_doc.evaluate([sample], plan, (1920, 1080), 6)
        self.assertTrue(any(c["check"] == "titulo_min" and not c["passed"] for c in result["checks"]))


class PersonajeNamesTests(unittest.TestCase):
    def _kit(self):
        import importlib.util
        from types import SimpleNamespace
        from unittest.mock import patch
        with patch.dict(sys.modules, {"bpy": SimpleNamespace(), "mathutils": SimpleNamespace(Matrix=object, Vector=object)}):
            spec = importlib.util.spec_from_file_location("kit_lowpoly_w00", ROOT / "blender/kit_lowpoly.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        return module

    def test_repeated_cast_import_keeps_torso_key(self):
        kit = self._kit()
        self.assertEqual(kit.nombre_parte("Hero_Torso", "Hero_"), "Torso")
        self.assertEqual(kit.nombre_parte("Hero_Torso.001", "Hero_"), "Torso")
        self.assertEqual(kit.nombre_parte("Hero_ArmUp_L.012", "Hero_"), "ArmUp_L")

    def test_personaje_pelo_none_with_duplicated_parts_in_scene(self):
        """personaje('Hero', pelo=None) con partes '.001' ya no lanza KeyError: 'Torso'."""
        import importlib.util
        from types import SimpleNamespace
        from unittest.mock import patch, MagicMock
        names = ["Hero_Torso.001", "Hero_Neck.001", "Hero_Head.001"]
        objs = [MagicMock() for _ in names]
        for o, n in zip(objs, names):
            o.name = n
        class Lib:
            def __enter__(self_):
                dst = SimpleNamespace(objects=[])
                self_.dst = dst
                return SimpleNamespace(objects=["Hero_Torso", "Hero_Neck", "Hero_Head"]), dst
            def __exit__(self_, *a):
                self_.dst.objects[:] = objs
        bpy = MagicMock()
        bpy.data.libraries.load.return_value = Lib()
        stub = {"bpy": bpy, "mathutils": SimpleNamespace(Matrix=MagicMock(), Vector=MagicMock())}
        with patch.dict(sys.modules, stub):
            spec = importlib.util.spec_from_file_location("kit_lowpoly_w00b", ROOT / "blender/kit_lowpoly.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            try:
                module.personaje("Hero", pelo=None)
            except KeyError as exc:
                self.fail(f"KeyError {exc}")
            except Exception:
                pass  # el resto necesita Blender de verdad; solo importa que Torso se encuentre


def vignette(center, edge, size=(1280, 720)):
    import math
    from PIL import Image
    w, h = size
    c = tuple(int(center[i:i+2], 16) for i in (1, 3, 5))
    e = tuple(int(edge[i:i+2], 16) for i in (1, 3, 5))
    small = Image.new("RGB", (320, 180))
    px = small.load()
    for y in range(180):
        for x in range(320):
            d = math.hypot(x/320-.5, y/180-.48)
            s = min(1, max(0, (d-.06)/(.63-.06)))
            s = s*s*(3-2*s)
            px[x, y] = tuple(round(c[i]+(e[i]-c[i])*s) for i in range(3))
    return small.resize(size)


class ThumbnailGateTests(unittest.TestCase):
    def test_vignette_light_centre_is_not_text_and_gate_passes(self):
        from PIL import Image, ImageDraw
        from pipeline import qa_thumb, thumb_vision, thumbnail, thumb_plan
        base = vignette("#B8BCC6", thumb_plan.lift_edge("#080B12"))
        draw = ImageDraw.Draw(base)
        draw.rectangle((520, 250, 640, 650), fill="#ED2028")  # figura roja
        draw.ellipse((500, 150, 660, 300), fill="#ED2028")
        plan = thumb_plan.default_plan()
        image = thumbnail.overlay_labels(base, plan)
        metrics = thumb_vision.measure(image)
        self.assertLess(metrics["text_area"], .25)
        self.assertLessEqual(metrics["text_blocks"], 3)
        result = qa_thumb.check_image(image)
        self.assertTrue(result["passed"], result["reasons"])

    def test_dark_vignette_fails_corner_luma_and_threshold_is_014(self):
        from pipeline import qa_thumb
        image = vignette("#B8BCC6", "#080B12")
        result = qa_thumb.check_image(image)
        checks = {c["check"]: c for c in result["checks"]}
        self.assertFalse(checks["corner_luma"]["passed"])
        self.assertEqual(checks["corner_luma"]["min"], .15)
        self.assertEqual(checks["luma_std"]["min"], .14)

    def test_lift_edge_only_brightens_dark_edges(self):
        from pipeline import thumb_plan
        self.assertEqual(thumb_plan.lift_edge("#B8BCC6"), "#B8BCC6")
        lifted = thumb_plan.lift_edge("#000000")
        self.assertGreaterEqual(int(lifted[1:3], 16)/255, .2)
        self.assertGreaterEqual(vignette("#B8BCC6", thumb_plan.default_plan()["background"]["edge"]).getpixel((2, 2))[0]/255, .15)


class MiniaturaRunnerTests(unittest.TestCase):
    def test_one_failing_shot_does_not_abort_the_montage(self):
        import importlib.util
        from PIL import Image
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("render_demo_w00", ROOT / "ejemplos/miniatura-demo/render_demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        good = vignette("#B8BCC6", "#3A4252")

        def fake_render(plan_path, image_path, blender, preview):
            if plan_path.parent.name == "plano_04":
                raise subprocess.CalledProcessError(1, ["blender"])
            good.save(image_path)
            return {"passed": True, "status": "PASA"}

        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            with patch.object(demo.thumbnail, "render_thumbnail", side_effect=fake_render), \
                 patch.object(demo.qa_thumb, "check_media", return_value={"passed": True, "status": "PASA"}):
                rc = demo.main(["--out", str(Path(tmp) / "out"), "--blender", "blender"])
            out = Path(tmp) / "out"
            self.assertEqual(rc, 1)  # hay un fallo y se informa
            self.assertEqual(json.loads((out / "resumen.json").read_text(encoding="utf-8"))["fallan"], [4])
            self.assertTrue((out / "miniatura-demo.mp4").exists())
            self.assertEqual(len(list((out / "stills").glob("shot_*.png"))), 5)


class PsxDemoVarietyTests(unittest.TestCase):
    def test_complete_demo_does_not_repeat_scenes_in_a_cycle(self):
        import importlib.util
        import re
        spec = importlib.util.spec_from_file_location("demo_psx_w00", ROOT / "ejemplos/psx-demo/preparar_demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            out = Path(tmp) / "completo"
            count, _ = demo.build(out, True)
            plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(count, 18)
        self.assertEqual(len({s["demo_scene"] for s in plan}), 18)  # 18 composiciones, no 8 en ciclo
        self.assertEqual(len({(s["set"], s["cam_type"]) for s in plan}), 18)
        escenas = (ROOT / "ejemplos/psx-demo/escenas.py").read_text(encoding="utf-8")
        self.assertTrue(all(f"scene=={i}" in escenas for i in range(18)))

    def test_short_demo_keeps_8_scenes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("demo_psx_w00b", ROOT / "ejemplos/psx-demo/preparar_demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            count, _ = demo.build(Path(tmp) / "corto", False)
        self.assertEqual(count, 8)


class OcrToleranceTests(unittest.TestCase):
    def test_ocr_confusion_in_active_subtitle_is_tolerated_but_foreign_text_is_not(self):
        from unittest.mock import patch
        from PIL import Image
        from pipeline.ia_video import qa_historia as qa

        def tsv(text):
            row = {"level": 5, "page_num": 1, "block_num": 1, "par_num": 1, "line_num": 1, "word_num": 1,
                   "left": 300, "top": 1200, "width": 130, "height": 24, "conf": 80, "text": text}
            head = "\t".join(row)
            return (head + "\n" + "\t".join(str(v) for v in row.values()) + "\n").encode()

        class R:
            def __init__(self, text):
                self.stdout = tsv(text)
        image = Image.new("RGB", (1080, 1920))
        cues = [{"inicio": 0, "fin": 3, "texto": "Mamá comparte la galleta."}]
        with patch.object(qa, "run", return_value=R("cornparte")):
            self.assertEqual(qa.foreign_text(image, 1, cues), [])
        with patch.object(qa, "run", return_value=R("FOTOLIA")):
            self.assertEqual(len(qa.foreign_text(image, 1, cues)), 1)
        with patch.object(qa, "run", return_value=R("cornparte")):  # fuera del tiempo del subtítulo
            self.assertEqual(len(qa.foreign_text(image, 5, cues)), 1)


if __name__ == "__main__":
    unittest.main()
