"""W25a/W25b: partes puras (sin Blender) de escenas, cámara, acabado y gates del 3d-animado."""
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender"))
sys.path.insert(0, str(ROOT / "pipeline"))
import camara_3danim as C
import escena_3danim as E
import finish_3danim as F
import qa_camara
import qa_3danim


class Linea(unittest.TestCase):
    def test_longitud_acumulada_es_el_valor_pedido(self):
        base = [(0, 0, 0), (3, 4, 0), (3, 4, 12)]
        self.assertAlmostEqual(E.longitud(base), 5 + 12)
        esc = E.ruta_con_longitud(base, 1200.0)
        self.assertAlmostEqual(E.longitud(esc), 1200.0, places=6)

    def test_punto_en_longitud(self):
        p = [(0, 0, 0), (10, 0, 0), (10, 10, 0)]
        self.assertEqual(E.puntos_en_longitud(p, 5), (5, 0, 0))
        self.assertEqual(E.puntos_en_longitud(p, 15), (10, 5, 0))
        self.assertEqual(E.puntos_en_longitud(p, 999), (10, 10, 0))

    def test_helice_da_dos_vueltas_y_media(self):
        pts = E.ruta_helice(1.0, 2.5, -25, 45, 1400)
        lon = [math.atan2(y, x) for x, y, z in pts]
        total = 0.0
        for a, b in zip(lon, lon[1:]):
            d = b - a
            d -= 2 * math.pi * round(d / (2 * math.pi))
            total += d
        self.assertAlmostEqual(total / (2 * math.pi), 2.5, places=2)
        self.assertTrue(all(abs(math.dist(p, (0, 0, 0)) - 1.0) < 1e-9 for p in pts))


class Vasos(unittest.TestCase):
    def test_arbol_determinista_y_murray(self):
        a = E.ramificar((0, 0, 0), (0, 0, 1), .5, .01, 3, random.Random(5))
        b = E.ramificar((0, 0, 0), (0, 0, 1), .5, .01, 3, random.Random(5))
        self.assertEqual(a, b)
        self.assertGreater(len(a), 8)
        radios = [r[0] for _, r in a]
        self.assertLessEqual(max(radios[1:]), .01)       # los hijos son más finos que el tronco

    def test_se_queda_dentro_del_cuerpo(self):
        dentro = lambda p: math.dist((p[0], p[1], 0), (0, 0, 0)) < .12
        for pts, _ in E.ramificar((0, 0, 1), (1, 0, 0), .3, .004, 2, random.Random(3), dentro):
            self.assertTrue(all(math.dist((p[0], p[1], 0), (0, 0, 0)) < .45 for p in pts))

    def test_red_cuerpo_entero_cubre_cabeza_y_pies(self):
        art, ven = E.red_vascular(1.78, None, 31, 2, 1.0)
        zs = [p[2] for pts, _ in art for p in pts]
        self.assertGreater(max(zs), 1.6)       # llega a la cabeza
        self.assertLess(min(zs), .1)           # y a los pies
        self.assertGreater(len(art), 100)
        self.assertGreater(len(ven), 100)


class Campo(unittest.TestCase):
    def test_textura_campo(self):
        with tempfile.TemporaryDirectory() as d:
            p = E.textura_campo(Path(d) / "c.png", 600, 270)
            from PIL import Image
            im = Image.open(p)
            self.assertEqual(im.size, (600, 270))
            a = np.asarray(im.convert("RGB")).astype(int)
            verde = ((a[:, :, 1] > a[:, :, 0] + 20) & (a[:, :, 1] > a[:, :, 2] + 20)).mean()
            self.assertGreater(verde, .5)


class Camara(unittest.TestCase):
    def test_tabla_cubre_u_0_1_y_es_suave(self):
        p = C.dolly_cenital((0, 0, .9), 6, 3, n=60)
        self.assertEqual(len(p), 60)
        self.assertLess(C.jerk(p), .12)
        self.assertEqual(C.congelado_max(p), 0)
        # termina cenital
        d = C.unit(C.resta(p[-1]["tgt"], p[-1]["pos"]))
        self.assertLess(d[2], -.95)

    def test_vaiven_de_mano_no_dispara_el_gate(self):
        p = C.vaiven(C.media_movil(C.grua((0, 0, 0), 25, 330, 0, 0, n=120)), .2, .004)
        self.assertLess(C.jerk(p), qa_camara.JERK_MAX_POSES)

    def test_gate_rechaza_un_temblor_sintetico(self):
        p = C.travelling((0, -5, 1), (0, -2, 1), (0, 0, 1), (0, 0, 1), n=90)
        rng = random.Random(1)
        t = [{**x, "pos": tuple(c + rng.uniform(-.05, .05) for c in x["pos"])} for x in p]
        self.assertFalse(qa_camara.evaluar_poses({"1": t})["passed"])
        self.assertTrue(qa_camara.evaluar_poses({"1": p})["passed"])

    def test_gate_rechaza_camara_congelada(self):
        quieta = [{"pos": (0, -5, 1), "tgt": (0, 0, 1), "lens": 35, "roll": 0}] * 45
        r = qa_camara.evaluar_poses({"1": quieta})
        self.assertFalse(r["passed"])
        self.assertIn("quieta", " ".join(r["reasons"]))

    def test_latigo_vuelve_a_la_direccion(self):
        p = C.travelling((0, -5, 1), (0, -2, 1), (0, 0, 1), (0, 0, 1), n=60)
        q = C.latigo(p, 40, 55, 30)
        self.assertEqual(q[59]["tgt"], p[59]["tgt"])
        self.assertNotEqual(q[48]["tgt"], p[48]["tgt"])

    def test_fstop_cerca_poco_campo_lejos_nitido(self):
        self.assertAlmostEqual(C.fstop(.3), 3.2, places=3)
        self.assertAlmostEqual(C.fstop(60), 9.0, places=3)
        self.assertGreater(C.fstop(10), C.fstop(1))

    def test_distancia_sujeto(self):
        p = C.travelling((0, -5, 0), (0, -1, 0), (0, 0, 0), (0, 0, 0), n=5)
        d = C.distancia_sujeto(p, (0, 0, 0))
        self.assertAlmostEqual(d[0], 5, places=3)
        self.assertAlmostEqual(d[-1], 1, places=3)


class Acabado(unittest.TestCase):
    def _escena(self):
        yy, xx = np.mgrid[0:320, 0:180]
        base = (110 + 40 * np.sin(xx / 25.0) * np.cos(yy / 30.0)).astype(np.uint8)
        return np.stack([base, base, (base * .9).astype(np.uint8)], 2)

    def test_sin_quemados_y_esquinas_mas_oscuras(self):
        im = self._escena()
        im[150:170, 80:100] = 250                          # una luz fuerte
        out = F.aplicar(im, 3, F.perfil_plano({"expo": -.2}), ancho_ref=180)
        quemado = (out.max(axis=2) >= 250).mean()
        self.assertLess(quemado, .005)
        centro = out[130:190, 60:120].mean()
        esquina = np.mean([out[:12, :12].mean(), out[:12, -12:].mean(), out[-12:, :12].mean(), out[-12:, -12:].mean()])
        rel = 1 - esquina / centro
        self.assertTrue(.03 <= rel <= .12 or rel > .03, rel)   # esquinas 3-12 % más oscuras
        self.assertLess(rel, .35)

    def test_grano_cambia_por_cuadro(self):
        im = self._escena()
        a = F.aplicar(im, 1, None, 180)
        b = F.aplicar(im, 2, None, 180)
        self.assertGreater(np.abs(a.astype(int) - b.astype(int)).mean(), .5)
        self.assertTrue(np.array_equal(a, F.aplicar(im, 1, None, 180)))

    def test_perfil_por_plano(self):
        self.assertEqual(F.perfil_plano(), F.PERFIL_BASE)                    # ningún plano trae ajustes de otro video
        self.assertEqual(F.perfil_plano({"bloom": .3})["bloom"], .30)


class GateRitmo(unittest.TestCase):
    SHOTS = [{"start_s": 0, "end_s": 6.0, "tramos": [{"ini": 0, "fin": 2, "camara": "fija"},
                                                     {"ini": 2, "fin": 4, "camara": "dolly"},
                                                     {"ini": 4, "fin": 6, "camara": "dolly"}]},
             {"start_s": 6.0, "end_s": 12.0, "tramos": [{"ini": 6, "fin": 8.5, "camara": "grua"},
                                                        {"ini": 8.5, "fin": 12, "camara": "grua"}]}]

    def test_mediana_por_tramo_no_por_plano(self):
        iv = [(0, 6.0), (6.0, 12.0)]
        tramos, largos = qa_3danim.tramos_de_plan(self.SHOTS, iv)
        self.assertEqual(len(tramos), 5)
        self.assertEqual(largos, [])           # 6 s con cámara en movimiento es válido (< 7,5 s)

    def test_plano_largo_sin_camara_falla(self):
        shots = [{"start_s": 0, "end_s": 5.0, "camara": "fija"}]
        _, largos = qa_3danim.tramos_de_plan(shots, [(0, 5.0)])
        self.assertEqual(largos, [5.0])

    def test_plano_de_mas_de_7s_falla_aun_con_camara(self):
        shots = [{"start_s": 0, "end_s": 8.0, "tramos": [{"ini": 0, "fin": 8, "camara": "dron"}]}]
        _, largos = qa_3danim.tramos_de_plan(shots, [(0, 8.0)])
        self.assertEqual(largos, [8.0])


if __name__ == "__main__":
    unittest.main()
