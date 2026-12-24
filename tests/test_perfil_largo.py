"""I2: perfil `largo` del formato low-poly (40-60 planos, 45-65 s) en plan_check, psx_plan y el gate PSX."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
import psx_plan  # noqa: E402
import qa_lowpoly_psx  # noqa: E402
import registro  # noqa: E402

STUDIO = SKILL / "pipeline" / "studio.py"
PLAN = SKILL / "_calco_ref" / "calcos" / "low-poly" / "plan_calco.json"


def palabras(n, paso=0.28):
    return [{"word": f"p{i}", "start": round(i * paso, 3), "end": round(i * paso + 0.2, 3)} for i in range(n)]


class PerfilLargoTest(unittest.TestCase):
    def test_registro_aplica_perfil_sobre_estilo(self):
        corto = registro.get_format("low-poly", estilo="psx")["plan"]
        largo = registro.get_format("low-poly", estilo="psx", perfil="largo")["plan"]
        self.assertEqual((corto["count"]["min"], corto["count"]["max"]), (15, 19))
        self.assertEqual((largo["count"]["min"], largo["count"]["max"]), (40, 60))
        self.assertEqual((largo["duration_s"]["min"], largo["duration_s"]["max"]), (45, 65))
        self.assertEqual(registro.get_format("low-poly", perfil="largo")["lint"]["words"]["min"], 130)

    def _plan(self, n, dur):
        w = palabras(int(dur / 0.28) + 2)
        paso = dur / n
        # cortes en inicios de palabra
        starts = [w[min(len(w) - 1, round(i * paso / 0.28))]["start"] for i in range(n)]
        shots = [{"start_s": s, "end_s": (starts[i + 1] if i + 1 < n else dur), "cam_type": psx_plan.CAMERAS[i % 5],
                  "set": psx_plan.SETS[i % 8]} for i, s in enumerate(starts)]
        return shots, w

    def test_validate_largo_acepta_y_corto_rechaza(self):
        shots, w = self._plan(44, 58.0)
        self.assertEqual(psx_plan.validate(shots, w, perfil="largo"), [])
        self.assertTrue(any("se exigen 15" in e for e in psx_plan.validate(shots, w)))

    def test_largo_rechaza_pocos_planos_y_duracion_corta(self):
        shots, w = self._plan(30, 58.0)
        self.assertTrue(any("se exigen 40" in e for e in psx_plan.validate(shots, w, perfil="largo")))
        shots, w = self._plan(42, 30.0)
        self.assertTrue(any("fuera de 45" in e for e in psx_plan.validate(shots, w, perfil="largo")))

    def test_propose_largo(self):
        w = palabras(int(58.0 / 0.28))
        plan = psx_plan.propose(w, 58.0, perfil="largo")
        self.assertTrue(40 <= len(plan) <= 60)
        self.assertEqual(psx_plan.validate(plan, w, 58.0, "largo"), [])

    def test_gate_de_video_usa_bandas_del_perfil(self):
        corte = [0.0] + [i * 1.35 for i in range(1, 43)] + [58.0]
        skin = [[True] * 3] * 43
        look = {"passed": True}
        v = qa_lowpoly_psx.verdict(58.0, corte, skin, look, "largo")
        self.assertTrue(v["passed"], v["reasons"])
        self.assertFalse(qa_lowpoly_psx.verdict(58.0, corte, skin, look)["passed"])

    @unittest.skipUnless(PLAN.is_file(), "falta el plan de calco Flea Legs")
    def test_calco_flea_legs_pasa_plan_check(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            r = subprocess.run([sys.executable, str(STUDIO), "calco", "importar", str(PLAN), "--slug", "flea"],
                               cwd=tmp, capture_output=True, encoding="utf-8", text=True)
            self.assertIn("plan_check: PASA", r.stdout, r.stdout + r.stderr)
            meta = tmp / "shorts" / "flea" / "meta.json"
            m = json.loads(meta.read_text(encoding="utf-8"))
            m.pop("perfil")
            meta.write_text(json.dumps(m), encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(SKILL / "pipeline" / "plan_check.py"), str(meta.parent), "--no-color", "--json"],
                               capture_output=True, encoding="utf-8", text=True)
            self.assertNotEqual(r.returncode, 0)  # sin perfil largo, 43 planos y 59 s no valen
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
