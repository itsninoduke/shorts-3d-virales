"""W12: referencia, calco importar y calco comparar."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
import analisis_ref as A  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
STUDIO = SKILL / "pipeline" / "studio.py"


def video_sintetico(destino, segmentos, size="160x284", fps=30):
    """segmentos: lista de (color, segundos). Un cuadro con rayas para que el movimiento sea medible."""
    ins, partes = [], []
    for i, (color, s) in enumerate(segmentos):
        ins += ["-f", "lavfi", "-i", f"color=c={color}:s={size}:d={s}:r={fps}"]
        partes.append(f"[{i}:v]")
    cmd = ["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", "".join(partes) + f"concat=n={len(segmentos)}:v=1[v]",
           "-map", "[v]", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "12", str(destino)]
    subprocess.run(cmd, check=True)
    return destino


@unittest.skipUnless(FFMPEG, "falta ffmpeg")
class Analisis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = Path(tempfile.mkdtemp())
        cls.mp4 = video_sintetico(cls.t / "ref.mp4", [("red", 1.0), ("blue", 1.5), ("green", 0.8)])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.t, True)

    def test_cortes_y_paleta_conocidos(self):
        res = A.analizar(self.mp4, salida=self.t / "out")
        self.assertEqual(res["planos_n"], 3)
        durs = [p["dur"] for p in res["planos"]]
        for medido, esperado in zip(durs, (1.0, 1.5, 0.8)):
            self.assertAlmostEqual(medido, esperado, delta=0.1)
        # el color dominante de cada plano
        h = [p["paleta"][0]["hex"] for p in res["planos"]]
        self.assertTrue(h[0].startswith("#e") or h[0].startswith("#f") or int(h[0][1:3], 16) > 180, h)  # rojo
        self.assertTrue(int(h[1][5:7], 16) > 150, h)                                                     # azul
        self.assertTrue(int(h[2][3:5], 16) > 100, h)                                                     # verde
        for p in res["planos"]:
            self.assertEqual(p["camara"]["tipo"], "fija")
            self.assertTrue((self.t / "out" / p["ref"]).is_file())
        self.assertIsNone(res["lufs"])  # sin pista de audio
        self.assertAlmostEqual(res["duracion"], 3.3, delta=0.1)

    def test_comando_referencia_deja_archivos(self):
        out = self.t / "cmd"
        r = subprocess.run([sys.executable, str(STUDIO), "referencia", str(self.mp4), "--salida", str(out), "--formato", "low-poly"],
                           capture_output=True, encoding="utf-8", text=True, cwd=self.t)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        for f in ("referencia.md", "referencia.json", "plan_calco.json", "ref/p01.jpg", "ref/contacto.jpg"):
            self.assertTrue((out / f).exists(), f)
        plan = json.loads((out / "plan_calco.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["formato"], "low-poly")
        self.assertEqual(len(plan["planos"]), 3)
        # no pisa una referencia existente
        r2 = subprocess.run([sys.executable, str(STUDIO), "referencia", str(self.mp4), "--salida", str(out)],
                            capture_output=True, encoding="utf-8", text=True, cwd=self.t)
        self.assertNotEqual(r2.returncode, 0)

    def test_camara_paneo_detectado(self):
        import numpy as np
        rng = np.random.default_rng(1)
        base = (rng.random((60, 256, 3)) * 255).astype(np.uint8)
        cuadros = np.stack([base[:, 4 * i:4 * i + 64] for i in range(30)])
        c = A.camara(cuadros, 30.0)
        self.assertEqual(c["tipo"], "paneo")
        self.assertGreater(c["velocidad"], 0.3)

    def test_url_sin_ytdlp_da_error_claro(self):
        import unittest.mock as m
        with m.patch.object(A.shutil, "which", return_value=None):
            with self.assertRaises(ValueError):
                A.bajar("https://x", self.t / "dl")


def plan_calco(n=3, con_ref=None):
    return {"formato": "low-poly", "estilo": "psx", "duracion": 3.3, "fuente": {"mp4": None, "ini": 0, "fin": 3.3, "fps": 30},
            "lugares": [{"id": "sala", "desc": "x"}],
            "planos": [{"n": i + 1, "ini": round(1.1 * i, 3), "fin": round(1.1 * (i + 1), 3), "dur": 1.1, "voz": f"hola mundo {i}",
                        "ve": "plano", "lugar": ["sala", "calle", "azotea"][i % 3], "tipo": ["general", "medio", "primer_plano"][i % 3],
                        "camara": "fija", "angulo": "normal", "personajes": ["prota"], "texto": "", "sfx": [], "continuidad": False,
                        "ref": f"ref/p{i + 1:02d}.jpg"} for i in range(n)]}


@unittest.skipUnless(FFMPEG, "falta ffmpeg")
class Calco(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.src = self.t / "calco"
        (self.src / "ref").mkdir(parents=True)
        from PIL import Image
        for i, col in enumerate(((220, 30, 30), (30, 30, 220), (30, 200, 30))):
            Image.new("RGB", (90, 160), col).save(self.src / "ref" / f"p{i + 1:02d}.jpg", quality=95)
        (self.src / "plan_calco.json").write_text(json.dumps(plan_calco()), encoding="utf-8")
        self.work = self.t / "work"
        self.work.mkdir()

    def studio(self, *a):
        return subprocess.run([sys.executable, str(STUDIO), *a], capture_output=True, encoding="utf-8", text=True, cwd=self.work)

    def test_importar_crea_short(self):
        r = self.studio("calco", "importar", str(self.src / "plan_calco.json"), "--slug", "demo", "--sin-check")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        d = self.work / "shorts" / "demo"
        for f in ("plan.json", "shots.json", "words.json", "meta.json", "say.txt", "ref/p01.jpg"):
            self.assertTrue((d / f).exists(), f)
        shots = json.loads((d / "shots.json").read_text(encoding="utf-8"))
        words = json.loads((d / "words.json").read_text(encoding="utf-8"))
        self.assertEqual(len(shots), 3)
        # cada corte cae en el inicio de una palabra
        starts = [w["start"] for w in words]
        for s in shots[1:]:
            self.assertIn(s["start_s"], starts)
        self.assertEqual(shots[0]["cam_type"], "wide")
        # no pisa
        self.assertNotEqual(self.studio("calco", "importar", str(self.src / "plan_calco.json"), "--slug", "demo").returncode, 0)

    def test_comparar_hoja_y_distancias(self):
        self.studio("calco", "importar", str(self.src / "plan_calco.json"), "--slug", "demo", "--sin-check")
        d = self.work / "shorts" / "demo"
        # nuestro video: los mismos tres colores, duración del plan (1,1 s) menos un cuadro en el 2.º plano
        nuestro = video_sintetico(self.t / "nuestro.mp4", [("0xDC1E1E", 1.1), ("0x1E1EDC", 1.1), ("0x1EC81E", 1.1)], size="90x160")
        r = self.studio("calco", "comparar", "demo", "--video", str(nuestro))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        res = json.loads((d / "calco_comparar" / "comparacion.json").read_text(encoding="utf-8"))
        self.assertEqual(len(res["por_plano"]), 3)
        self.assertTrue((d / "calco_comparar" / "lado_a_lado.jpg").is_file())
        for f in res["por_plano"]:
            self.assertLessEqual(f["dhash"], 20)
            self.assertLess(f["paleta"], 0.2)
            self.assertLessEqual(abs(f["dif_cuadros"]), 2)
        self.assertEqual(res["fuera_de_2_cuadros"], [])

    def test_comparar_detecta_color_distinto_y_duracion(self):
        self.studio("calco", "importar", str(self.src / "plan_calco.json"), "--slug", "demo", "--sin-check")
        d = self.work / "shorts" / "demo"
        nuestro = video_sintetico(self.t / "malo.mp4", [("green", 1.1), ("0x1E1EDC", 1.5), ("red", 0.7)], size="90x160")
        r = self.studio("calco", "comparar", "demo", "--video", str(nuestro), "--estricto")
        self.assertEqual(r.returncode, 1, r.stdout)
        res = json.loads((d / "calco_comparar" / "comparacion.json").read_text(encoding="utf-8"))
        self.assertEqual(res["fuera_de_2_cuadros"], [2, 3])
        self.assertGreater(res["por_plano"][0]["paleta"], 0.8)  # verde frente a rojo


if __name__ == "__main__":
    unittest.main()
