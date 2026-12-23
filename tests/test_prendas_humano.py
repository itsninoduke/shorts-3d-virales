"""W24: geometria de las prendas (numpy puro, sin Blender)."""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"blender"))
import prendas_humano as PH


def _cilindro(r=.1, largo=1.0, n=400):
    rng = np.random.default_rng(3)
    ang = rng.uniform(0, 6.2832, n)
    z = rng.uniform(0, largo, n)
    return np.stack([r*np.cos(ang), r*np.sin(ang), z], axis=1)


class Prendas(unittest.TestCase):
    def test_tubo_caras_hacia_fuera(self):
        P = _cilindro()
        an = PH.medir_anillos(P, (0, 0, 0), (0, 0, 1), 0, 1, 6, .02, nseg=16)
        pts, caras = PH._tubo(an)
        self.assertEqual(len(pts), 6*16)
        a, b, c, d = caras[5]
        nrm = np.cross(pts[b]-pts[a], pts[d]-pts[a])
        centro = (pts[a]+pts[b]+pts[c]+pts[d])/4
        self.assertGreater(float(nrm@np.array([centro[0], centro[1], 0])), 0)

    def test_holgura_agranda_el_radio(self):
        P = _cilindro()
        corto = PH.medir_anillos(P, (0, 0, 0), (0, 0, 1), 0, 1, 4, .0, nseg=16)
        largo = PH.medir_anillos(P, (0, 0, 0), (0, 0, 1), 0, 1, 4, .05, nseg=16)
        rc = np.linalg.norm(corto[1][:, :2], axis=1).mean()
        rl = np.linalg.norm(largo[1][:, :2], axis=1).mean()
        self.assertGreater(rl, rc+.03)

    def test_aro_y_caja(self):
        pts, caras = PH.aro(np.zeros(3), np.array([1., 0, 0]), np.array([0, 1., 0]), np.array([0, 0, 1.]), .1, .08, .01)
        self.assertTrue(all(max(f) < len(pts) for f in caras))
        p, f = PH.caja((0, 0, 0), (1, 2, 3))
        self.assertEqual((len(p), len(f)), (8, 6))
        self.assertAlmostEqual(float(p[:, 1].max()-p[:, 1].min()), 2.0)


if __name__ == "__main__":
    unittest.main()
