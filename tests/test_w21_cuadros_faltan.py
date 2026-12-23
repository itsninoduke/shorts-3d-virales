"""W21: `recibir` detecta los cuadros que faltan contra el rango del plan y falla con la lista exacta; nunca rellena."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_w53_gates import PNG, hacer_tar, sello, studio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class CuadrosQueFaltan(unittest.TestCase):
    def proyecto(self, d):
        self.assertEqual(studio(d, "new", "tt", "low-poly").returncode, 0)
        corto = Path(d) / "shorts" / "tt"
        planos = [{"id": 1, "start_frame": 1, "end_frame": 4}, {"id": 2, "start_frame": 5, "end_frame": 8}]
        (corto / "shots.json").write_text(json.dumps(planos), encoding="utf-8")
        return corto

    def test_falta_un_cuadro_falla_con_la_lista_exacta(self):
        with tempfile.TemporaryDirectory() as d:
            corto = self.proyecto(d)
            miembros = {f"frames/frame_{i:04d}.png": PNG for i in range(1, 9) if i != 6}
            miembros["frames/render.json"] = sello([1, 2])
            hacer_tar(Path(d) / "tt_frames.tar", miembros)
            r = studio(d, "recibir", "tt", "tt_frames.tar")
            self.assertNotEqual(r.returncode, 0)
            salida = r.stdout + r.stderr
            self.assertIn("faltan 1 cuadro(s)", salida)
            self.assertIn("plano 2: 6", salida)
            self.assertIn("--cuadros 6", salida)
            self.assertFalse((corto / "frames" / "frame_0006.png").exists())   # no se rellena con el vecino

    def test_completo_pasa_y_un_plano_sin_rango_no_se_comprueba(self):
        with tempfile.TemporaryDirectory() as d:
            self.proyecto(d)
            miembros = {f"frames/frame_{i:04d}.png": PNG for i in range(1, 9)}
            miembros["frames/render.json"] = sello([1, 2])
            hacer_tar(Path(d) / "tt_frames.tar", miembros)
            r = studio(d, "recibir", "tt", "tt_frames.tar")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_solo_cuenta_los_planos_sellados(self):
        with tempfile.TemporaryDirectory() as d:
            self.proyecto(d)
            miembros = {f"frames/frame_{i:04d}.png": PNG for i in range(1, 5)}   # plano 2 aún en otra caja
            miembros["frames/render.json"] = sello([1])
            hacer_tar(Path(d) / "tt_frames.tar", miembros)
            r = studio(d, "recibir", "tt", "tt_frames.tar")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_cuadros_se_pasan_de_la_caja_a_blender(self):
        caja = (ROOT / "pipeline" / "cloud_box.sh").read_text(encoding="utf-8")
        self.assertIn("--cuadros", caja)
        self.assertIn("--cuadros", (ROOT / "pipeline" / "cmds" / "render.py").read_text(encoding="utf-8"))
        self.assertIn("--cuadros", (ROOT / "pipeline" / "render.py").read_text(encoding="utf-8"))
        self.assertIn("--cuadros", (ROOT / "blender" / "build_shots.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
