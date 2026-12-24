"""qa_lipsync: reglas de boca/voz con señales sintéticas (sin mediapipe, sin red)."""
import hashlib
import io
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.ia_video import qa_lipsync as q

DT = 1 / 24


def envolvente(rangos, n, dt=DT):
    return [1.0 if any(a <= i * dt <= b for a, b in rangos) else 0.0 for i in range(n)]


def boca_sigue(rangos, n, lag=0.0, dt=DT):
    """Apertura que oscila SOLO dentro de los rangos (retrasada `lag` s) y queda en 0.01 fuera."""
    out = []
    for i in range(n):
        t = i * dt - lag
        dentro = any(a <= t <= b for a, b in rangos)
        out.append(0.06 + 0.05 * math.sin(i * 1.9) if dentro else 0.01)
    return out


class RangosTalk(unittest.TestCase):
    def test_funde_huecos_cortos_y_separa_pausas_largas(self):
        env = envolvente([(0.2, 0.6), (0.7, 1.0), (1.6, 2.0)], 60)
        talk = q.rangos_talk(env, DT)
        self.assertEqual(len(talk), 2)       # el hueco de 0,1 s se funde; el de 0,6 s separa
        self.assertAlmostEqual(talk[0][0], 0.2, delta=0.1)

    def test_descarta_ruidos_cortos(self):
        self.assertEqual(q.rangos_talk(envolvente([(0.5, 0.52)], 40), DT), [])


class EvaluarPlano(unittest.TestCase):
    N = 72
    TALK = [(0.5, 1.4)]

    def ev(self, boca, talk=None, cam=0.3, vocal=False):
        talk = self.TALK if talk is None else talk
        return q.evaluar_plano(1, boca, DT, envolvente(talk, self.N), talk, cam, vocal)

    def test_boca_que_sigue_la_voz_pasa(self):
        fallos, med = self.ev(boca_sigue(self.TALK, self.N))
        self.assertEqual(fallos, [], med)

    def test_boca_quieta_con_voz_falla(self):
        fallos, _ = self.ev([0.01] * self.N)
        self.assertTrue(any("boca quieta" in f for f in fallos))

    def test_boca_viva_en_narracion_falla(self):
        fallos, _ = self.ev(boca_sigue([(0.2, 2.5)], self.N), talk=[])
        self.assertTrue(any("fuera de un rango talk" in f for f in fallos))

    def test_boca_quieta_en_narracion_pasa(self):
        fallos, _ = self.ev([0.01] * self.N, talk=[])
        self.assertEqual(fallos, [])

    def test_desfase_mayor_que_dos_cuadros_falla(self):
        fallos, med = self.ev(boca_sigue(self.TALK, self.N, lag=0.25))
        self.assertTrue(any("desfase" in f for f in fallos), med)

    def test_boca_abierta_en_pausa_falla(self):
        talk = [(0.3, 0.9), (1.5, 2.2)]
        boca = boca_sigue(talk, self.N)
        for i in range(int(1.0 / DT), int(1.4 / DT)):   # pausa de 0,6 s con la boca abierta
            boca[i] = 0.09
        fallos, _ = q.evaluar_plano(1, boca, DT, envolvente(talk, self.N), talk, 0.3)
        self.assertTrue(any("pausa" in f for f in fallos))

    def test_camara_en_movimiento_con_habla_falla(self):
        fallos, _ = self.ev(boca_sigue(self.TALK, self.N), cam=2.4)
        self.assertTrue(any("cámara" in f for f in fallos))

    def test_habla_sin_cara_visible_falla(self):
        fallos, _ = self.ev([None] * self.N)
        self.assertTrue(any("cara" in f for f in fallos))

    def test_risa_no_exige_fonemas_pero_si_boca_donde_suena(self):
        fallos, _ = self.ev(boca_sigue(self.TALK, self.N, lag=0.1), vocal=True)
        self.assertEqual(fallos, [])
        fallos, _ = self.ev([0.01] * self.N, vocal=True)
        self.assertTrue(fallos)


class Bordes(unittest.TestCase):
    def test_rangos_boca_y_desfase(self):
        boca = [0.0] * 6 + [0.08] * 12 + [0.0] * 12          # boca abierta de 0,25 s a 0,75 s
        ab = q.rangos_boca(boca, DT)
        self.assertEqual(len(ab), 1)
        self.assertAlmostEqual(q.desfase_bordes([(0.25, 0.75)], ab), 0.0, delta=0.05)
        self.assertGreater(q.desfase_bordes([(0.0, 0.5)], ab), 0.2)       # la boca llega tarde
        self.assertIsNone(q.desfase_bordes([(3.0, 3.5)], ab))             # voz sin boca cerca


class Motor(unittest.TestCase):
    def test_sin_mediapipe_dice_como_instalarlo(self):
        with patch.object(q.importlib.util, "find_spec", return_value=None), patch.dict(q.os.environ), \
                patch.object(q.subprocess, "run") as otro:
            q.os.environ.pop("QA_LIPSYNC_PY", None)
            self.assertIn("setup/check.py", q.falta_motor())
            q.os.environ["QA_LIPSYNC_PY"] = sys.executable
            otro.return_value.returncode = 0        # ese otro Python sí lo tiene
            self.assertIsNone(q.falta_motor())
            otro.return_value.returncode = 1        # la ruta existe, pero ahí tampoco está
            self.assertIn("setup/check.py", q.falta_motor())

    def test_usa_el_entorno_virtual_aunque_sea_el_mismo_python(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(q.os.environ), patch.dict(sys.modules, {"mediapipe": None}), \
                patch.object(q.subprocess, "call", return_value=7) as otro:
            venv = Path(d) / "python"
            try:
                venv.symlink_to(sys.executable)
            except OSError:
                self.skipTest("sin permiso para crear enlaces")
            q.os.environ["QA_LIPSYNC_PY"] = str(venv)
            with self.assertRaises(SystemExit) as fin:
                q.reejecutar_con_motor()
            self.assertEqual((fin.exception.code, otro.call_args.args[0][0]), (7, str(venv)))
            with self.assertRaisesRegex(SystemExit, "falta mediapipe"), patch.object(q, "falta_motor", return_value="falta mediapipe"):
                q.reejecutar_con_motor()        # el otro no recibe la variable: no hay bucle

    def test_el_modelo_se_baja_una_vez_y_solo_si_es_el_bueno(self):
        bueno = b"modelo de caras"
        with tempfile.TemporaryDirectory() as d, patch.object(q.urllib.request, "urlopen") as red, \
                patch.object(q, "MODELO_SHA256", hashlib.sha256(bueno).hexdigest()):
            ruta = Path(d) / "cache" / "caras.task"
            for malo in (b"a medias", OSError("sin red")):
                red.side_effect = [malo] if isinstance(malo, OSError) else [io.BytesIO(malo)]
                with self.assertRaisesRegex(SystemExit, "Bájalo con el navegador"):
                    q.asegurar_modelo(ruta)
                self.assertFalse(ruta.exists())
            red.side_effect = [io.BytesIO(bueno)]
            for _ in range(2):      # la segunda vez ya está en el disco: una bajada más fallaría aquí
                self.assertEqual(q.asegurar_modelo(ruta).read_bytes(), bueno)


class Utilidades(unittest.TestCase):
    def test_merge_words_une_palabras_pegadas(self):
        self.assertEqual(q.merge_words([(0, .3), (.4, .8), (1.5, 2)]), [(0, .8), (1.5, 2)])

    def test_correlacion_de_series_iguales_es_uno(self):
        a = [0, 1, 0, 2, 0, 3]
        self.assertAlmostEqual(q.correlacion(a, a), 1.0)


if __name__ == "__main__":
    unittest.main()
