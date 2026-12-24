"""I2: qa_rondas, el gate de auditar --gate dentro del QA del formato."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
sys.path.insert(0, str(SKILL / "tests"))
import qa_rondas  # noqa: E402
import rondas as R  # noqa: E402
import registro  # noqa: E402
from test_rondas import short_sintetico, veredicto  # noqa: E402


class QaRondas(unittest.TestCase):
    def setUp(self):
        self.d = short_sintetico(frames=True)
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_sin_veredicto_falla(self):
        r = qa_rondas.evaluar(self.d)
        self.assertFalse(r["passed"])
        self.assertTrue((self.d / ".gates" / "qa_rondas.json").is_file())

    def test_pasa_con_veredicto_bueno_y_falla_con_defecto(self):
        R.registrar(self.d, "review", veredicto("review", notas={}, film=8.5))
        self.assertTrue(qa_rondas.evaluar(self.d)["passed"])
        d2 = short_sintetico(frames=True)
        self.addCleanup(shutil.rmtree, d2, True)
        R.registrar(d2, "review", veredicto("review", notas={3: 5.0}))
        r = qa_rondas.evaluar(d2)
        self.assertFalse(r["passed"])
        self.assertTrue(any("plano 3" in e for e in r["errors"]))

    def test_gate_se_ejecuta_desde_el_json_del_formato(self):
        R.registrar(self.d, "review", veredicto("review"))
        spec = next(g for g in registro.get_format("low-poly")["gates"]["qa"] if g["id"] == "qa_rondas")
        cmd = registro.gate_command(spec, self.d)
        out = subprocess.run(cmd, capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(json.loads(out.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()
