"""W02: qa_variedad pasa en las referencias ganadoras y falla en los negativos."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import qa_variedad  # noqa: E402
import registro  # noqa: E402
import variedad  # noqa: E402

CALCOS = ROOT / "_calco_ref" / "calcos"
FORMATOS = ["low-poly", "roblox", "cartoon", "3d-documental", "3d-animado", "informacional-corte",
            "micro-historia-3d", "micro-drama-cine"]


def planos(n, lugares, tipos=("general", "medio", "primer_plano"), camaras=("dolly", "fija", "travelling"), dur=1.5):
    return {"planos": [{"n": i + 1, "ini": i * dur, "fin": (i + 1) * dur, "lugar": lugares[i % len(lugares)],
                        "tipo": tipos[(i // 2) % len(tipos)], "camara": camaras[(i // 3) % len(camaras)],
                        "angulo": "normal" if i % 2 else "picado"} for i in range(n)]}


def correr(plan, formato="low-poly", imagenes=None):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "planos.json"
        p.write_text(json.dumps(plan), encoding="utf-8")
        return qa_variedad.evaluar(p, formato, imagenes, escribir=False)


class Referencias(unittest.TestCase):
    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_pasa_en_cada_referencia(self):
        for f in FORMATOS:
            with self.subTest(f):
                ref = CALCOS / f
                r = qa_variedad.evaluar(ref / "plan_calco.json", f, ref / "ref", escribir=False)
                self.assertTrue(r["passed"], r["errors"])

    def test_formato_miniatura_no_aplica(self):
        self.assertTrue(correr({"planos": []}, "miniatura")["passed"])


class Negativos(unittest.TestCase):
    def test_fondo_unico_falla(self):
        r = correr(planos(24, ["sala"]))
        self.assertFalse(r["passed"])
        self.assertTrue(any("lugares" in e for e in r["errors"]))

    def test_variado_pasa(self):
        lug = ["sala", "calle", "jardin", "cielo", "comedor", "azotea"]
        self.assertTrue(correr(planos(24, lug))["passed"], correr(planos(24, lug))["errors"])

    def test_camara_siempre_fija_falla(self):
        r = correr(planos(24, ["a", "b", "c", "d", "e", "f"], camaras=("fija",)))
        self.assertTrue(any("fija" in e for e in r["errors"]))

    def test_un_solo_tipo_falla(self):
        r = correr(planos(24, ["a", "b", "c", "d", "e", "f"], tipos=("medio",)))
        self.assertTrue(any("tipo" in e for e in r["errors"]))

    def test_plan_sin_campos_falla(self):
        r = correr({"planos": [{"n": 1, "ini": 0, "fin": 2}]})
        self.assertFalse(r["passed"])

    def test_dialogo_sin_contraplano_falla(self):
        plan = planos(12, ["a", "b", "c", "d", "e"], tipos=("medio", "general", "primer_plano"))
        for s in plan["planos"][:4]:
            s["lugar"] = "mesa"
        plan["planos"][0]["voz"] = ">> ana: hola"
        plan["planos"][1]["voz"] = ">> luis: hola"
        r = correr(plan, "micro-drama-cine")
        self.assertTrue(any("contraplano" in e for e in r["errors"]), r["errors"])

    def test_seguidos_identicos_sin_continuidad(self):
        plan = planos(12, ["a", "b", "c", "d", "e", "f"])
        plan["planos"][1].update({k: plan["planos"][0][k] for k in ("lugar", "tipo", "camara", "angulo")})
        self.assertTrue(any("seguidos" in e for e in correr(plan)["errors"]))
        plan["planos"][1]["continuidad"] = True
        self.assertFalse(any("seguidos" in e for e in correr(plan)["errors"]))


class Imagenes(unittest.TestCase):
    def test_demo_ciclica_ocho_pares_falla(self):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "stills").mkdir()
            lug = [f"s{i}" for i in range(8)]
            plan = planos(18, lug)
            for i in range(18):
                im = Image.new("RGB", (90, 160), (10 * (i % 8), 40, 90))
                d = ImageDraw.Draw(im)
                d.rectangle([5 + 8 * (i % 8), 20, 30 + 8 * (i % 8), 90], fill=(240, 240, 240))
                d.ellipse([60 - 5 * (i % 8), 100, 85, 150], fill=(200, 30, 30))
                im.save(tmp / "stills" / f"shot_{i + 1:02d}.png")
            (tmp / "planos.json").write_text(json.dumps(plan), encoding="utf-8")
            r = qa_variedad.evaluar(tmp, "low-poly", escribir=True)
            self.assertFalse(r["passed"])
            self.assertTrue(any("gemelo" in e or "mismo fondo" in e for e in r["errors"]), r["errors"])
            self.assertTrue((tmp / "qa_variedad.jpg").is_file())

    def test_fotograma_reusado_ia_falla(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "imagenes").mkdir()
            plan = planos(8, ["a", "b", "c", "d"], tipos=("general", "medio", "contraplano", "inserto"))
            Image.new("RGB", (64, 64), (50, 60, 70)).save(tmp / "imagenes" / "01.png")
            for s in plan["planos"]:
                s["fotograma_inicial"] = "imagenes/01.png"
            (tmp / "planos.json").write_text(json.dumps(plan), encoding="utf-8")
            r = qa_variedad.evaluar(tmp, "micro-drama-cine", escribir=False)
            self.assertFalse(r["passed"])


class Registro(unittest.TestCase):
    def test_gate_registrado_en_qa(self):
        for f in ("low-poly", "roblox", "cartoon", "3d-documental", "3d-animado", "informacional-corte"):
            ids = [g["id"] for g in registro.get_format(f)["gates"].get("qa", [])]
            self.assertIn("qa_variedad", ids, f)

    def test_umbrales_calibrados(self):
        self.assertEqual(variedad.limites(registro.get_format("low-poly"))["fija_max_pct"], 75)
        self.assertEqual(variedad.limites(registro.get_format("cartoon"))["lugar_max_pct"], 50)
        self.assertEqual(variedad.limites(registro.get_format("micro-drama-cine"))["lugar_max_pct"], 40)


if __name__ == "__main__":
    unittest.main()


class HojaContactoTest(unittest.TestCase):
    def test_hoja_usa_contacto_y_escribe_jpg(self):
        from PIL import Image
        d = Path(tempfile.mkdtemp())
        try:
            Image.new("RGB", (90, 160), (200, 50, 50)).save(d / "a.png")
            shots = [{"n": 1, "lugar": "bosque", "tipo": "plano", "camara": "fija", "tramo": None},
                     {"n": 2, "lugar": "cueva", "tipo": "plano", "camara": "fija", "tramo": None}]
            out = d / "h.jpg"
            qa_variedad.hoja(shots, {1: d / "a.png"}, out)
            self.assertTrue(out.is_file())
            self.assertGreater(Image.open(out).width, 300)
        finally:
            shutil.rmtree(d)
