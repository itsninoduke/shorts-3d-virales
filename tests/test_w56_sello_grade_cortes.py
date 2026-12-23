"""W56: huella por plano en el sello de render, tope de blancos del armado y conteo de cortes contra el plan."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import aprobacion  # noqa: E402
import finish_gate  # noqa: E402
import finish_psx  # noqa: E402
import plan_hash  # noqa: E402
import qa_lowpoly_psx  # noqa: E402


def short_con_render(tmp, cambiar_plano=False, sin_huella=False):
    d = Path(tmp) / "s"
    (d / ".gates").mkdir(parents=True)
    (d / "frames").mkdir()
    shots = [{"id": 1, "start_s": 0, "end_s": 1, "start_frame": 1, "end_frame": 30},
             {"id": 2, "start_s": 1, "end_s": 2, "start_frame": 31, "end_frame": 60}]
    (d / "meta.json").write_text(json.dumps({"formato": "low-poly", "estilo": "psx"}), encoding="utf-8")
    t0 = time.time()
    stamp = {"shots": {str(s["id"]): {"epoch": t0, "forzado": False, "modo": "calidad",
                                      **({} if sin_huella else {"plano": plan_hash.shot_hash(s)})} for s in shots}}
    (d / "frames" / "render.json").write_text(json.dumps(stamp), encoding="utf-8")
    for g in ("stills_check", "critic"):
        (d / ".gates" / f"{g}.json").write_text("{}", encoding="utf-8")
        os.utime(d / ".gates" / f"{g}.json", (t0 - 100, t0 - 100))
    (d / ".gates" / "plan_check.json").write_text("{}", encoding="utf-8")   # corrido DESPUÉS del render
    os.utime(d / ".gates" / "plan_check.json", (t0 + 50, t0 + 50))
    if cambiar_plano:
        shots[1]["end_s"] = 2.5
    (d / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    return d


class SelloPorPlano(unittest.TestCase):
    def test_plan_check_posterior_no_invalida_plano_igual(self):
        with tempfile.TemporaryDirectory() as tmp:
            errs = finish_gate.check_render(short_con_render(tmp), None)
            self.assertFalse([e for e in errs if "antes del último" in e or "cambiados" in e], errs)

    def test_plano_cambiado_invalida(self):
        with tempfile.TemporaryDirectory() as tmp:
            errs = finish_gate.check_render(short_con_render(tmp, cambiar_plano=True), None)
            self.assertTrue(any("cambiados después del render: 2" in e for e in errs), errs)

    def test_rangos_de_cuadros_no_cuentan(self):
        a = {"id": 1, "start_s": 0, "end_s": 1, "start_frame": 1, "end_frame": 30}
        self.assertEqual(plan_hash.shot_hash(a), plan_hash.shot_hash({**a, "start_frame": 2, "end_frame": 31}))

    def test_sello_sin_huella_sigue_estricto(self):
        with tempfile.TemporaryDirectory() as tmp:
            errs = finish_gate.check_render(short_con_render(tmp, sin_huella=True), None)
            self.assertTrue(any("antes del último" in e for e in errs), errs)


class AprobarYPlanCheck(unittest.TestCase):
    def test_aprobar_no_caduca_plan_check_vigente(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / ".gates").mkdir()
            for n in ("say.txt", "facts.md", "words.json", "shots.json", "meta.json"):
                (d / n).write_text("{}" if n.endswith("json") else "x", encoding="utf-8")
            gate = d / ".gates" / "plan_check.json"
            gate.write_text(json.dumps({"passed": True}), encoding="utf-8")
            os.utime(gate, (time.time() + 10, time.time() + 10))
            self.assertTrue(aprobacion._plan_check_vigente(d))
            (d / "shots.json").write_text("[1]", encoding="utf-8")
            os.utime(d / "shots.json", (time.time() + 99, time.time() + 99))
            self.assertFalse(aprobacion._plan_check_vigente(d))


class TopeBlancos(unittest.TestCase):
    def test_cielo_casi_blanco_queda_bajo_097(self):
        img = Image.new("RGB", (270, 480), (250, 252, 255))
        out = finish_psx.finish_frame(img, 0, upscale=False)
        luma = max(out.convert("L").getdata())
        self.assertLessEqual(luma / 255, 0.97)
        self.assertGreater(luma / 255, 0.90)

    def test_grade_image_sigue_lineal(self):
        img = Image.new("RGB", (1, 1), (255, 255, 255))
        self.assertEqual(finish_psx.grade_image(img).getpixel((0, 0)), (255, 255, 255))


class CortesContraPlan(unittest.TestCase):
    LOOK = {"passed": True}

    def bounds(self, plan, omitir):
        cortes = [c for c in plan if c not in omitir]
        return [0.0] + cortes + [58.0]

    def test_cuatro_cortes_invisibles_pasan_contra_el_plan(self):
        plan = [round(1.35 * i, 2) for i in range(1, 43)]   # 43 planos
        b = self.bounds(plan, plan[3:7:1][:4])
        v = qa_lowpoly_psx.verdict(58.0, b, [[True] * 3] * (len(b) - 1), self.LOOK, "largo", plan)
        sc = [c for c in v["checks"] if c["check"] == "shot_count"][0]
        self.assertTrue(sc["passed"], v["reasons"])
        self.assertEqual(sc["contra_plan"], 43)

    def test_sin_plan_sigue_fallando(self):
        plan = [round(1.35 * i, 2) for i in range(1, 43)]
        b = self.bounds(plan, plan[3:7])
        v = qa_lowpoly_psx.verdict(58.0, b, [[True] * 3] * (len(b) - 1), self.LOOK, "largo")
        self.assertIn("shot_count FALLA: 39", v["reasons"])

    def test_cortes_perdidos_de_verdad_siguen_fallando(self):
        plan = [round(1.35 * i, 2) for i in range(1, 43)]
        b = self.bounds(plan, plan[3:12])    # 9 sin detectar: más que la tolerancia
        v = qa_lowpoly_psx.verdict(58.0, b, [[True] * 3] * (len(b) - 1), self.LOOK, "largo", plan)
        self.assertFalse([c for c in v["checks"] if c["check"] == "shot_count"][0]["passed"])

    def test_corte_fuera_del_plan_falla(self):
        plan = [round(1.35 * i, 2) for i in range(1, 43)]
        b = self.bounds(plan, plan[3:8])
        b.insert(10, b[10] + .5)   # corte que el plan no tiene
        v = qa_lowpoly_psx.verdict(58.0, b, [[True] * 3] * (len(b) - 1), self.LOOK, "largo", plan)
        self.assertFalse([c for c in v["checks"] if c["check"] == "shot_count"][0]["passed"])


if __name__ == "__main__":
    unittest.main()
