"""Regla de la especificación low-poly-shorts §4.3: máximo 4 rondas por plano; si no se arregla, queda KEPT con su motivo."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import critic  # noqa: E402
import finish_gate  # noqa: E402


def _res(*pares):
    return {"shots": [{"id": i, "promedio": p, "fixes": [f"arreglar {i}"]} for i, p in pares]}


class RondasKept(unittest.TestCase):
    def test_plano_con_cuatro_rondas_queda_kept_y_permite(self):
        res = _res((1, 8.0), (2, 5.5))
        ok, errs = critic.evaluate_result(res, [1, 2], {2: 4})
        self.assertTrue(ok, errs)
        kept = critic.kept_shots(res, {2: 4})
        self.assertEqual([k["id"] for k in kept], [2])
        self.assertIn("arreglar 2", kept[0]["motivo"])

    def test_plano_con_menos_rondas_bajo_7_bloquea(self):
        ok, errs = critic.evaluate_result(_res((1, 8.0), (2, 5.5)), [1, 2], {2: 3})
        self.assertFalse(ok)
        self.assertIn("Plano #2", errs[0])

    def test_sin_rondas_bloquea(self):
        ok, _ = critic.evaluate_result(_res((2, 6.9)), [2])
        self.assertFalse(ok)

    def test_cuenta_solo_planos_revisados_y_bajo_umbral(self):
        res = _res((1, 8.0), (2, 5.5), (3, 6.0))
        r = critic.count_rondas(res, [1, 2], {2: 1, 3: 3})
        self.assertEqual(r, {2: 2, 3: 3})

    def test_cuarta_ronda_agota_y_pasa(self):
        res = _res((2, 5.5))
        r = {2: 3}
        r = critic.count_rondas(res, [2], r)
        ok, _ = critic.evaluate_result(res, [2], r)
        self.assertTrue(ok)

    def test_sello_finish_registra_kept_solo_con_critic_auto_vigente(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / ".gates").mkdir()
            kept = [{"id": 2, "promedio": 5.5, "rondas": 4, "motivo": "x"}]
            g = d / ".gates" / "critic.json"
            g.write_text(json.dumps({"modo": "auto", "passed": True, "kept": kept}))
            self.assertEqual(finish_gate.read_kept(d), kept)
            g.write_text(json.dumps({"modo": "manual", "passed": True, "kept": kept}))
            self.assertEqual(finish_gate.read_kept(d), [])
            g.write_text(json.dumps({"modo": "auto", "passed": False, "kept": kept}))
            self.assertEqual(finish_gate.read_kept(d), [])


if __name__ == "__main__":
    unittest.main()
