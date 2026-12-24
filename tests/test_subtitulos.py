"""W07: perfiles de subtítulo, reescalado, cuadros negros y sincronía."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import qa_cuadros  # noqa: E402
import subtitulos  # noqa: E402
import upscale  # noqa: E402

FF = shutil.which("ffmpeg")


class Perfiles(unittest.TestCase):
    def test_cartoon_anillo_y_posicion(self):
        from PIL import Image
        p = subtitulos.perfil("cartoon")
        self.assertLessEqual(p["max_words"], 2)
        size = (1080, 1920)
        layer = subtitulos.capa(size, "Frena ya", p)
        self.assertGreaterEqual(subtitulos.contorno_px(p, size[1]), 6)
        a = layer.getchannel("A")
        bbox = a.getbbox()
        centro = (bbox[1] + bbox[3]) / 2 / size[1]
        self.assertTrue(0.70 <= centro <= 0.72, centro)
        # anillo negro: hay píxeles opacos negros junto al relleno blanco
        px = layer.load()
        blancos = sum(1 for x in range(0, size[0], 3) for y in range(bbox[1], bbox[3], 3) if px[x, y][:3] == (255, 255, 255) and px[x, y][3] > 250)
        negros = sum(1 for x in range(0, size[0], 3) for y in range(bbox[1], bbox[3], 3) if px[x, y][:3] == (0, 0, 0) and px[x, y][3] > 250)
        self.assertGreater(blancos, 0)
        self.assertGreater(negros, 0)

    def test_corte_y_3danimado(self):
        self.assertAlmostEqual(subtitulos.perfil("informacional-corte")["anchor_y"], 0.78)
        self.assertFalse(subtitulos.perfil("informacional-corte")["karaoke"])
        self.assertEqual(subtitulos.perfil("3d-animado")["profile"], "3d-animado")

    def test_historia_respeta_lato(self):
        self.assertEqual(subtitulos.perfil("micro-historia-3d")["font"], "Lato")

    def test_agrupar_maximo_dos_palabras(self):
        words = [{"word": w, "start": i * .3, "end": i * .3 + .25} for i, w in enumerate("uno dos tres cuatro cinco".split())]
        g = subtitulos.agrupar(words, subtitulos.perfil("cartoon"))
        self.assertTrue(all(len(x["text"].split()) <= 2 for x in g))
        self.assertTrue(subtitulos.subtitulo_en_cuadro0(g))


@unittest.skipUnless(FF, "sin ffmpeg")
class Video(unittest.TestCase):
    def video(self, d, filtro, nombre, dur=3):
        out = d / nombre
        subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", filtro, "-t", str(dur), "-pix_fmt", "yuv420p", str(out)], check=True)
        return out

    def test_via_1080_da_1440x2560(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            src = self.video(d, "testsrc=size=540x960:rate=30", "a.mp4", 1)
            out = d / "b.mp4"
            subprocess.run(upscale.comando(src, out, True), check=True)
            r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "json", str(out)],
                                          capture_output=True, encoding="utf-8", text=True).stdout)["streams"][0]
            self.assertEqual((r["width"], r["height"]), (1440, 2560))

    def test_detecta_cuadro_negro(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            negro = self.video(d, "color=c=black:size=180x320:rate=30", "n.mp4", 1)
            color = self.video(d, "testsrc=size=180x320:rate=30", "c.mp4", 1)
            lst = d / "l.txt"
            lst.write_text(f"file '{color}'\nfile '{negro}'\nfile '{color}'\n", encoding="utf-8")
            full = d / "f.mp4"
            subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(full)], check=True)
            self.assertFalse(qa_cuadros.evaluar(full)["passed"])
            self.assertTrue(qa_cuadros.evaluar(color)["passed"])
            self.assertTrue(qa_cuadros.hoja(color, d / "h.jpg"))

    def test_sincronia(self):
        words = [{"word": "a", "start": 0.0, "end": 0.4}, {"word": "b", "start": 0.5, "end": 0.9}]
        self.assertEqual(qa_cuadros.sincronia(words, [(0.0, 1.0)])["palabras_sin_subtitulo"], 0)
        self.assertEqual(qa_cuadros.sincronia(words, [(2.0, 3.0)])["palabras_sin_subtitulo"], 2)
        self.assertFalse(qa_cuadros.sincronia(words, [(0.5, 1.0)])["cuadro0"])


if __name__ == "__main__":
    unittest.main()


class FinDeFraseConPalabraPartida(unittest.TestCase):
    """Whisper parte «subsuelo» en «sub» + «suelo»: el fin de frase del guion no se puede perder."""

    def test_palabra_partida_cierra_frase(self):
        sys.path.insert(0, str(ROOT / "pipeline"))
        import subs_frases
        guion = "Más abajo, el agua del subsuelo. Después, roca dura."
        ws = [{"word": w, "start": i * .2, "end": i * .2 + .15} for i, w in
              enumerate(["Más", "abajo,", "el", "agua", "del", "sub", "suelo", "Después,", "roca", "dura."])]
        fines = subs_frases.fines_de_frase(ws, guion)
        self.assertIn(6, fines)
        self.assertTrue(subs_frases.corta_entre(ws[6], ws[7], 6, fines))
