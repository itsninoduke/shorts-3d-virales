"""W07c: subtitulos.capa cableada en finish_*, contorno cartoon y gate qa_cuadros."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import finish_cartoon  # noqa: E402
import finish_psx  # noqa: E402
import finish_roblox  # noqa: E402
import registro  # noqa: E402
import subtitulos  # noqa: E402
from PIL import Image  # noqa: E402


class Cableado(unittest.TestCase):
    def test_cartoon_usa_capa_con_contorno(self):
        size = tuple(registro.get_format("cartoon")["resolution"])
        layer = finish_cartoon.subtitle_layer(size, "Frena ya")
        self.assertEqual(layer.tobytes(), subtitulos.capa(size, "Frena ya", subtitulos.perfil("cartoon")).tobytes())
        px = layer.load()
        bbox = layer.getchannel("A").getbbox()
        negros = sum(1 for x in range(0, size[0], 3) for y in range(bbox[1], bbox[3], 3)
                     if px[x, y][:3] == (0, 0, 0) and px[x, y][3] > 250)
        self.assertGreater(negros, 0)
        self.assertGreaterEqual(subtitulos.contorno_px(subtitulos.perfil("cartoon"), size[1]), 5)

    def test_roblox_y_psx_dibujan_con_capa(self):
        res = tuple(registro.get_format("roblox")["resolution"])
        out = finish_roblox.finish_frame(Image.new("RGB", res, (40, 40, 40)), .1,
                                         [{"t0": 0, "t1": 1, "text": "HOLA", "shout": True}])
        self.assertNotEqual(out.getbbox(), None)
        self.assertNotEqual(out.tobytes(), Image.new("RGB", res, (40, 40, 40)).tobytes())
        base = Image.new("RGB", finish_psx.SIZE, (30, 30, 30))
        out = finish_psx.draw_text(base, .1, [{"t0": 0, "t1": 1, "text": "hola"}])
        self.assertNotEqual(out.tobytes(), base.tobytes())
        self.assertEqual(finish_psx.draw_text(base, 2, [{"t0": 0, "t1": 1, "text": "hola"}]).tobytes(), base.tobytes())

    def test_qa_cuadros_registrado(self):
        for f in ("low-poly", "cartoon", "roblox", "3d-animado"):
            ids = [g["id"] for g in registro.get_format(f)["gates"]["qa"]]
            self.assertIn("qa_cuadros", ids, f)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d) / "x"
            d.mkdir()
            (d / "meta.json").write_text('{"formato": "cartoon"}', encoding="utf-8")
            (d / "subs.srt").write_text("x", encoding="utf-8")
            spec = [g for g in registro.get_format("cartoon")["gates"]["qa"] if g["id"] == "qa_cuadros"][0]
            cmd = registro.gate_command(spec, d, d / "v.mp4")
            self.assertIn("qa_cuadros.py", cmd[2])
            self.assertIn("--srt", cmd)
            self.assertNotIn("--words", cmd)


if __name__ == "__main__":
    unittest.main()
