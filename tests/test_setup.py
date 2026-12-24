"""W08c: check.py (tabla, --json, FALTA con 0/N) e instalar.py (sin red ni pip real)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "setup"))
import check  # noqa: E402
import instalar  # noqa: E402


class Setup(unittest.TestCase):
    def test_json_da_las_filas(self):
        r = subprocess.run([sys.executable, str(ROOT / "setup" / "check.py"), "--json", "--sin-red"],
                           capture_output=True, encoding="utf-8", text=True)
        data = json.loads(r.stdout)
        nombres = {f["nombre"] for f in data["filas"]}
        for n in ("Sistema operativo", "Python 3.10-3.13", "ffmpeg", "Blender ≥5.2", "Fuentes", "GPU", "RAM", "Disco libre",
                  "Personajes", "Sonidos (SFX y música)", "Fish API key"):
            self.assertIn(n, nombres)
        self.assertTrue(all(f["estado"] in ("OK", "FALTA", "AVISO") for f in data["filas"]))
        self.assertEqual(data["resumen"]["total"], len(data["filas"]))
        self.assertNotRegex(r.stdout, r"FISH_API_KEY=\w")

    def test_recursos_vacios_son_falta_con_cero(self):
        with tempfile.TemporaryDirectory() as d:
            filas = check.comprobar(Path(d), red=False)
        por = {f["nombre"]: f for f in filas}
        self.assertEqual(por["Fuentes"]["estado"], "FALTA")
        self.assertEqual(por["Personajes"]["estado"], "FALTA")
        self.assertEqual(por["Sonidos (SFX y música)"]["estado"], "FALTA")

    def test_blender_ausente_es_aviso(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pipeline").mkdir()
            (Path(d) / "pipeline" / "config.json").write_text('{"blender_bin": "no-existe-blender"}', encoding="utf-8")
            fila = [f for f in check.comprobar(Path(d), red=False) if f["nombre"].startswith("Blender")][0]
        self.assertIn(fila["estado"], ("AVISO", "OK"))

    def test_mediapipe_se_avisa_y_se_instala_solo_si_lo_pides(self):
        with tempfile.TemporaryDirectory() as d, patch.object(check, "py_import", lambda mod: mod != "mediapipe"), \
                patch.object(check, "gestionado_por_el_sistema", lambda: False), patch.object(check, "sin_ruedas", lambda v=None: False):
            fila = [f for f in check.comprobar(Path(d), red=False) if f["nombre"] == "mediapipe"][0]
            self.assertNotIn("mediapipe", instalar.pendientes(Path(d)))      # pesa: `--instalar` a secas no lo pone
        self.assertEqual(fila["estado"], "AVISO")
        self.assertIn("pip install mediapipe", fila["detalle"])
        self.assertEqual(instalar.comando("mediapipe")[-1], "mediapipe")

    def test_assets_cuentan_n_de_n(self):
        with tempfile.TemporaryDirectory() as d:
            packs = check.assets_por_pack(ROOT)
        self.assertTrue(packs and all(t > 0 for _, t in packs.values()))
        self.assertTrue(all(0 <= n <= t for n, t in packs.values()))

    def test_instalar_dry_y_todo(self):
        run = MagicMock(return_value=MagicMock(returncode=0))
        self.assertEqual(instalar.main(["numpy", "assets:roblox", "fuentes"], ejecutar=run), 0)
        cmds = [c.args[0] for c in run.call_args_list]
        self.assertIn("pip", cmds[0])
        self.assertIn("--pack", cmds[1])
        run.reset_mock()
        instalar.main(["numpy"], dry=True, ejecutar=run)
        run.assert_not_called()
        run = MagicMock(return_value=MagicMock(returncode=1))
        self.assertEqual(instalar.main(["numpy", "assets:roblox"], ejecutar=run), 1)
        self.assertEqual(run.call_count, 2)   # un fallo no corta el resto
        self.assertEqual(instalar.main(["blender"], ejecutar=run), 1)

    def test_check_sin_falta_sale_cero(self):
        filas = [check.fila("x", "OK"), check.fila("y", "AVISO")]
        self.assertEqual(check.resumen(filas)["falta"], 0)


if __name__ == "__main__":
    unittest.main()
