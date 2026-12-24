"""W81: modo premium de roblox (mundo 3D): formato, cámara planeada, movimientos, gate, subtítulo y cableado."""
import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in ("pipeline", "blender", "setup"):
    sys.path.insert(0, str(ROOT / p))
import camara_mundo as cm  # noqa: E402
import descargar_mundo  # noqa: E402
import finish_roblox  # noqa: E402
import movimientos_premium as mv  # noqa: E402
import musica_premium  # noqa: E402
import plan_hash  # noqa: E402
import qa_premium_roblox  # noqa: E402
import registro  # noqa: E402


class Formato(unittest.TestCase):
    def test_hereda_de_roblox_y_cambia_lo_premium(self):
        f = registro.get_format("roblox-premium")
        self.assertEqual(f["engine"], "CYCLES")
        self.assertEqual(f["resolution"], [1080, 1440])
        self.assertEqual(f["qa"]["resolution"], [[1080, 1440]])
        self.assertEqual(f["subs"]["max_words"], 1)
        self.assertEqual(f["audio"]["target_lufs"], -14)
        ids = [g["id"] for g in f["gates"]["qa"]]
        self.assertIn("qa_premium_roblox", ids)
        self.assertNotIn("qa_roblox", ids)

    def test_roblox_normal_no_cambia(self):
        f = registro.get_format("roblox")
        self.assertEqual(f["engine"], "EEVEE")
        self.assertEqual(f["resolution"], [1080, 1920])

    def test_plan_hash_vigila_el_kit_premium(self):
        self.assertIn("blender/kit_roblox_mundo.py", plan_hash.RAICES["roblox-premium"])


class Camara(unittest.TestCase):
    def test_empuje_con_freno_nunca_se_detiene(self):
        claves = cm.empuje((0, -30, 8), (0, -10, 6), (0, 0, 4), 35)
        filas, errores, movil = cm.evaluar({"1": cm.trayectoria(claves, 120)})
        self.assertEqual(errores, [], filas)
        self.assertGreaterEqual(movil, cm.FRACCION_MOVIL_MIN)

    def test_camara_quieta_falla(self):
        pose = ((0, -20, 5), (0, 0, 3), 35)
        _, errores, movil = cm.evaluar({"1": [pose] * 90})
        self.assertTrue(errores)
        self.assertLess(movil, cm.FRACCION_MOVIL_MIN)

    def test_claves_invalidas(self):
        with self.assertRaises(ValueError):
            cm.validar([dict(u=0, pos=(0, 0, 0), mira=(0, 1, 0), lente=35)])


class Movimientos(unittest.TestCase):
    def test_cientos_de_movimientos_y_todos_calculan(self):
        self.assertGreaterEqual(len(mv.NOMBRES), 300)
        claves = {"brazo_i", "brazo_d", "pierna_i", "pierna_d", "cabeza", "cuerpo", "salto", "baja"}
        for nombre in mv.NOMBRES:
            pose = mv.mover(nombre, 0.37, 0.1)
            self.assertEqual(set(pose), claves, nombre)


class Gate(unittest.TestCase):
    def _short(self, tmp, poses, heroe=None):
        d = Path(tmp)
        (d / "shots.json").write_text(json.dumps([{"id": 1}]), encoding="utf-8")
        (d / "camara.json").write_text(json.dumps({"fps": 30, "planos": {"1": poses}}), encoding="utf-8")
        if heroe is not None:
            (d / "stills").mkdir()
            (d / "stills/shot_01.check.json").write_text(json.dumps({"shot": 1, "heroe_alto": heroe, "heroe_en_cuadro": True}),
                                                         encoding="utf-8")
        return d

    def test_pasa_con_camara_en_movimiento_y_heroe_legible(self):
        poses = cm.trayectoria(cm.empuje((0, -30, 8), (0, -10, 6), (0, 0, 4), 35), 90)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(qa_premium_roblox.main([str(self._short(tmp, poses, .3))]), 0)

    def test_falla_con_heroe_diminuto_o_sin_trayectoria(self):
        poses = cm.trayectoria(cm.empuje((0, -30, 8), (0, -10, 6), (0, 0, 4), 35), 90)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(qa_premium_roblox.main([str(self._short(tmp, poses, .05))]), 1)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(qa_premium_roblox.main([tmp]), 1)

    def test_color(self):
        import numpy as np
        plano = np.full((2, 8, 8, 3), 128, np.uint8)
        self.assertTrue(qa_premium_roblox.evaluar_color(qa_premium_roblox.medir_color(plano)))


class Subtitulo(unittest.TestCase):
    def test_una_palabra_por_subtitulo(self):
        words = [{"word": w, "start": i * .3, "end": i * .3 + .25} for i, w in enumerate("En este mundo los árboles caminan".split())]
        grupos = finish_roblox.subtitle_groups(words, max_words=1)
        self.assertEqual(len(grupos), 6)
        self.assertTrue(all(len(g["text"].split()) == 1 for g in grupos))


class Nuevo(unittest.TestCase):
    def test_new_premium_y_guion_de_ejemplo_pasa_lint(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, str(ROOT / "pipeline/studio.py"), "new", "demo-prem", "roblox", "--premium"],
                               cwd=tmp, capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            d = next(Path(tmp).rglob("demo-prem/meta.json"), None) or ROOT / "shorts/demo-prem/meta.json"
            meta = json.loads(d.read_text(encoding="utf-8"))
            self.assertEqual(meta["formato"], "roblox-premium")
            self.assertTrue(meta["ficcion"])
            self.assertIn("En este mundo", (d.parent / "say.txt").read_text(encoding="utf-8"))

    def test_premium_solo_en_roblox(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, str(ROOT / "pipeline/studio.py"), "new", "x-prem", "cartoon", "--premium"],
                               cwd=tmp, capture_output=True, encoding="utf-8", text=True)
            self.assertNotEqual(r.returncode, 0)


class Activos(unittest.TestCase):
    def test_musica_propia_determinista_y_sin_recortes(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = musica_premium.escribir(Path(tmp) / "a.wav")
            b = musica_premium.escribir(Path(tmp) / "b.wav")
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with wave.open(str(a)) as w:
                self.assertGreater(w.getnframes() / w.getframerate(), 45)

    def test_lista_de_assets_cc0(self):
        self.assertEqual(len(descargar_mundo.MODELOS), 12)
        self.assertEqual(len(descargar_mundo.CIELOS), 3)


if __name__ == "__main__":
    unittest.main()


def test_armar_premium_no_usa_el_qa_del_roblox_normal():
    """El premium se mide con sus gates (qa_short + qa_premium_roblox), no con las cifras del roblox normal."""
    texto = (Path(__file__).resolve().parents[1] / "pipeline/cmds/armar.py").read_text(encoding="utf-8")
    assert texto.index('if fmt == "roblox-premium"') < texto.index('run_script("qa_roblox.py"')
    import json as _json
    gates = _json.loads((Path(__file__).resolve().parents[1] / "pipeline/formatos/roblox-premium.json").read_text(encoding="utf-8"))["gates"]["qa"]
    assert {g["script"] for g in gates} >= {"qa_short.py", "qa_premium_roblox.py"}


def test_new_premium_en_roblox_crea_roblox_premium(tmp_path):
    """Un solo --premium sirve a low-poly (W80) y a roblox (W81) sin pisarse."""
    import json as _json
    import subprocess
    studio = Path(__file__).resolve().parents[1] / "pipeline/studio.py"
    r = subprocess.run([sys.executable, str(studio), "new", "r", "roblox", "--premium"], cwd=tmp_path,
                       capture_output=True, encoding="utf-8", text=True)
    assert r.returncode == 0, r.stderr
    meta = _json.loads((tmp_path / "shorts/r/meta.json").read_text(encoding="utf-8"))
    assert meta["formato"] == "roblox-premium" and not meta.get("premium")
