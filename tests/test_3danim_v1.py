"""W25 v1: red vascular densa (colonización del espacio), campo con números, fachada. Partes puras, sin Blender."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
import red_vascular as R
import escena_3danim as E


def _caja(p):
    return p[0] ** 2 + 2.5 * p[1] ** 2 < .15 ** 2 and 0 < p[2] < 1.0


class Colonizacion(unittest.TestCase):
    def setUp(self):
        self.A = R.muestrear_dentro(_caja, (-.2, -.2, 0), (.2, .2, 1.0), 900)
        self.tr = [([(0, 0, z) for z in np.arange(0, 1.0, .02)], .01, .004)]

    def test_llena_el_volumen_y_es_determinista(self):
        a = R.colonizar(self.A, self.tr, paso=.02, influencia=.12, muerte=.025)
        b = R.colonizar(self.A, self.tr, paso=.02, influencia=.12, muerte=.025)
        self.assertEqual(len(a[0]), len(b[0]))
        self.assertGreater(len(a[0]), 1200)               # crece mucho más que el tronco (50 nodos)
        self.assertTrue(np.allclose(a[0], b[0]))
        x = a[0][:, 0]
        self.assertGreater(x.max() - x.min(), .15)         # se abre a los lados, no solo sigue el tronco

    def test_radios_monotonos_y_tronco_fijo(self):
        n, p, r, tr = R.colonizar(self.A, self.tr, paso=.02, influencia=.12, muerte=.025)
        for i in range(len(n)):
            if p[i] >= 0 and not tr[i]:
                self.assertLessEqual(r[i], r[p[i]] + 1e-12)
        self.assertAlmostEqual(r[0], .01)
        self.assertGreaterEqual(r.min(), .0014 - 1e-12)

    def test_ramas_conectan_con_su_padre(self):
        n, p, r, tr = R.colonizar(self.A, self.tr, paso=.02, influencia=.12, muerte=.025)
        ramas = R.ramas(n, p, r, tr)
        self.assertGreater(len(ramas), 20)
        self.assertGreater(max(d for _, _, d in ramas), 1)
        for pts, rad, d in ramas:
            self.assertEqual(len(pts), len(rad))
            seg = np.linalg.norm(np.diff(np.asarray(pts), axis=0), axis=1)
            self.assertLess(seg.max(), .021)               # ningún tramo recto largo

    def test_validador_impide_salir_del_volumen(self):
        interior = lambda q: _caja(tuple(q))
        n, p, r, tr = R.colonizar(self.A, self.tr, paso=.02, influencia=.3, muerte=.025, valido=interior)
        fuera = [q for q in n[len(self.tr[0][0]):] if not _caja(tuple(q))]
        self.assertEqual(fuera, [])


class Texturas(unittest.TestCase):
    def test_campo_tiene_numeros_y_lineas(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            ruta = E.textura_campo(Path(d) / "c.png", 1536, 683)
            im = np.asarray(Image.open(ruta).convert("RGB")).astype(int)
        blanco = (im.min(axis=2) > 200)
        self.assertGreater(blanco[:, :].sum(), 4000)       # líneas, marcas y números
        franja = blanco[int(683 * .10):int(683 * .22), :]   # banda de números superior
        self.assertGreater(franja.sum(), 1500)

    def test_fachada_tiene_ventanas(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            im = np.asarray(Image.open(E.fachada_png(Path(d) / "f.png")).convert("RGB")).astype(int)
        oscuro = (im.sum(axis=2) < 330).mean()
        self.assertTrue(.15 < oscuro < .6)


if __name__ == "__main__":
    unittest.main()
