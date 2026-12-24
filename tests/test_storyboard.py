"""W05: storyboard N planos -> N viñetas, puerta de aprobación, clay (ffmpeg real, Blender simulado)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT))
import aprobacion  # noqa: E402
import clay  # noqa: E402
import contacto  # noqa: E402
import storyboard  # noqa: E402
import studio  # noqa: E402

LUGARES = ["sala", "calle", "jardin", "cielo", "comedor", "azotea"]
TIPOS = ["general", "medio", "primer_plano"]
CAMS = ["dolly", "fija", "travelling"]


def hacer_short(tmp, n=7, formato="low-poly", stills=True, ref=False):
    from PIL import Image, ImageDraw
    d = Path(tmp) / "corto"
    (d / "stills").mkdir(parents=True)
    plan = [{"id": i + 1, "start_s": i * 1.5, "end_s": (i + 1) * 1.5, "lugar": LUGARES[i % 6], "tipo": TIPOS[(i // 2) % 3],
             "camara": CAMS[(i // 3) % 3], "angulo": "normal" if i % 2 else "picado", "voz": f"Frase {i + 1} del plano",
             "texto": f"TITULO {i + 1}", "accion": "camina", "sfx": ["whoosh"]} for i in range(n)]
    (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (d / "say.txt").write_text("hola", encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
    if stills:
        for i in range(n):
            im = Image.new("RGB", (270, 480), (20 * i % 256, 90, 160 - 10 * i))
            ImageDraw.Draw(im).rectangle([20 + 20 * i, 100, 120 + 20 * i, 300], fill=(240, 240, 240))
            im.save(d / "stills" / f"shot_{i + 1:02d}.png")
    if ref:
        (d / "ref").mkdir()
        for i in range(n):
            Image.new("RGB", (270, 480), (200, 80 + 10 * i, 30)).save(d / "ref" / f"p{i + 1:02d}.jpg")
    return d


class Storyboard(unittest.TestCase):
    def test_n_planos_n_vinetas(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t, 7)
            r = storyboard.construir(d)
            self.assertEqual(r["vinetas"], 7)
            self.assertEqual(r["paginas"], 1 + 2)  # portada + 6 + 1
            self.assertTrue((d / "storyboard.pdf").stat().st_size > 5000)
            self.assertTrue((d / "storyboard.jpg").is_file())
            self.assertTrue((d / "contacto.jpg").is_file())
            self.assertEqual((d / "storyboard.pdf").read_bytes()[:4], b"%PDF")
            data = (d / "storyboard.pdf").read_bytes()
            self.assertEqual(data.count(b"/Type /Page") - data.count(b"/Type /Pages"), 3)

    def test_lado_a_lado_si_hay_ref(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t, 4, ref=True)
            self.assertTrue(storyboard.construir(d)["con_ref"])
            d2 = hacer_short(Path(t) / "b", 4) if (Path(t) / "b").mkdir() is None else None
            self.assertFalse(storyboard.construir(d2)["con_ref"])

    def test_contacto_bordes(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            out = contacto.hoja([{"imagen": None, "etiqueta": "a", "ok": True}, {"imagen": None, "etiqueta": "b", "ok": False}],
                                Path(t) / "c.jpg", cols=2, celda=(100, 160))
            im = Image.open(out).convert("RGB")
            self.assertGreater(im.getpixel((10 + 2, 80))[1], im.getpixel((10 + 2, 80))[0])  # verde
            r, g, b = im.getpixel((8 + 108 + 2, 80))
            self.assertGreater(r, b + 100)  # naranja


class Puerta(unittest.TestCase):
    def preparar(self, t):
        d = hacer_short(t, 7)
        storyboard.construir(d)
        (d / "clay.mp4").write_bytes(b"x")
        os.utime(d / "clay.mp4", (time.time() + 5, time.time() + 5))
        return d

    def test_sin_aprobado_bloquea(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t)
            with self.assertRaises(ValueError):
                aprobacion.requerir(d)
            with self.assertRaises(SystemExit):
                studio.exigir_aprobacion(d, SimpleNamespace())

    def test_aprobar_y_caducar(self):
        with tempfile.TemporaryDirectory() as t:
            d = self.preparar(t)
            aprobacion.aprobar(d)
            aprobacion.requerir(d)  # vigente
            plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
            plan[0]["lugar"] = "otro"
            (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                aprobacion.requerir(d)
            self.assertIn("caducó", str(ctx.exception))

    def test_sin_aprobacion_queda_registrado(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t)
            aprobacion.requerir(d, sin_aprobacion=True)
            self.assertTrue((d / ".gates" / "sin_aprobacion.json").is_file())

    def test_no_aprueba_sin_storyboard_ni_clay(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t)
            with self.assertRaises(ValueError) as ctx:
                aprobacion.aprobar(d)
            self.assertIn("storyboard.pdf", str(ctx.exception))
            storyboard.construir(d)
            with self.assertRaises(ValueError) as ctx:
                aprobacion.aprobar(d)
            self.assertIn("clay.mp4", str(ctx.exception))
            aprobacion.aprobar(d, sin_clay=True)

    def test_no_aprueba_si_variedad_falla(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t)
            plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
            for s in plan:
                s["lugar"] = "sala"
            (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            storyboard.construir(d)
            with self.assertRaises(ValueError) as ctx:
                aprobacion.aprobar(d, sin_clay=True)
            self.assertIn("qa_variedad", str(ctx.exception))

    def test_render_y_armar_exigen_aprobacion(self):
        for name, handler in (("render", studio.cmd_render), ("armar", studio.cmd_armar)):
            with self.subTest(name), tempfile.TemporaryDirectory() as t:
                d = hacer_short(t)
                args = SimpleNamespace(slug="corto", shots="all", force=False, motor=None, resolucion=None, muestras=None,
                                       preview=False, sin_aprobacion=False)
                with patch.object(studio, "slug_dir", return_value=d), patch.object(studio, "check_prereqs"):
                    with self.assertRaises(SystemExit) as ctx:
                        handler(args)
                self.assertIn("Sin aprobación", str(ctx.exception.code))


class Clay(unittest.TestCase):
    def test_comando_lleva_etapa_clay_antes_de_build_shots(self):
        cmd = clay.comando_plano("blender", "x.blend", "/s", 3, "/o", 30, "low-poly")
        self.assertLess(cmd.index(str(ROOT / "blender" / "etapa_clay.py")), cmd.index(str(ROOT / "blender" / "build_shots.py")))
        self.assertEqual(cmd[cmd.index("--res") + 1:cmd.index("--res") + 3], ["540", "960"])
        self.assertIn("EEVEE", cmd)

    @unittest.skipUnless(shutil.which("ffmpeg"), "sin ffmpeg")
    def test_ensamblar_clay_mp4(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            fr = d / "clay" / "frames"
            fr.mkdir(parents=True)
            for i in range(1, 31):
                Image.new("RGB", (540, 960), (140, 140, 140 + i)).save(fr / f"frame_{i:04d}.png")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=300:d=1", str(d / "voz.wav")], check=True)
            out, nota = clay.ensamblar(d, fr, 30)
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type", "-of", "json", str(out)],
                                   capture_output=True, encoding="utf-8", text=True).stdout
            streams = json.loads(probe)["streams"]
            v = next(s for s in streams if s["codec_type"] == "video")
            self.assertEqual((v["width"], v["height"]), (540, 960))
            self.assertTrue(any(s["codec_type"] == "audio" for s in streams))

    def test_formatos_sin_clay_avisan(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t, formato="3d-documental")
            with patch.object(studio, "slug_dir", return_value=d):
                with self.assertRaises(SystemExit) as ctx:
                    studio.cmd_clay(SimpleNamespace(slug="corto", shots="all", dry_run=True, solo_ensamblar=False))
            self.assertIn("sin-clay", str(ctx.exception.code))

    def test_etapa_clay_script_parsea(self):
        compile((ROOT / "blender" / "etapa_clay.py").read_text(encoding="utf-8"), "etapa_clay.py", "exec")


class Entregar(unittest.TestCase):
    def test_entregar_copia(self):
        with tempfile.TemporaryDirectory() as t:
            d = hacer_short(t)
            storyboard.construir(d)
            dest = Path(t) / "out"
            with patch.object(studio, "slug_dir", return_value=d):
                studio.cmd_entregar(SimpleNamespace(slug="corto", destino=str(dest)))
            carpeta = next(dest.iterdir())
            self.assertTrue((carpeta / "storyboard.pdf").is_file() and (carpeta / "storyboard.jpg").is_file())


class Comandos(unittest.TestCase):
    def test_registrados(self):
        out = subprocess.run([sys.executable, str(ROOT / "pipeline" / "studio.py"), "--help"], capture_output=True, encoding="utf-8", text=True).stdout
        for c in ("storyboard", "clay", "aprobar", "entregar"):
            self.assertIn(c, out)


if __name__ == "__main__":
    unittest.main()
