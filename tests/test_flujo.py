"""W08a: ideas sin repetir, tema, estados y aprobaciones por etapa (render sale != 0 sin ellas)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "pipeline" / "studio.py"
sys.path.insert(0, str(ROOT / "pipeline"))
import aprobaciones  # noqa: E402


class Flujo(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.base = Path(self._t.name)

    def tearDown(self):
        self._t.cleanup()

    def studio(self, *a):
        return subprocess.run([sys.executable, str(STUDIO), *a], cwd=self.base, capture_output=True, encoding="utf-8", text=True)

    def meta(self, slug):
        return json.loads((self.base / "shorts" / slug / "meta.json").read_text(encoding="utf-8"))

    def test_dos_shorts_existentes_no_se_repiten(self):
        for slug, titulo in (("sueno", "Por qué te da sueño después de comer"), ("bostezo", "")):
            d = self.base / "shorts" / slug
            d.mkdir(parents=True)
            (d / "meta.json").write_text(json.dumps({"slug": slug, "titulo": titulo, "formato": "low-poly"}), encoding="utf-8")
        r = self.studio("ideas", "--formato", "low-poly")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((self.base / "ideas.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["propuestas"]), 4)
        for t in data["propuestas"]:
            self.assertFalse(aprobaciones.repetido(t, ["Por qué te da sueño después de comer", "bostezo"]), t)
        self.assertNotIn("Por qué te da sueño después de comer", data["propuestas"])
        self.assertFalse(any("bostez" in t for t in data["propuestas"]))

    def test_elegir_y_new_tema_auto(self):
        self.studio("ideas", "--formato", "low-poly")
        first = json.loads((self.base / "ideas.json").read_text(encoding="utf-8"))["propuestas"][1]
        self.assertEqual(self.studio("ideas", "--elegir", "2").returncode, 0)
        r = self.studio("new", "uno", "low-poly", "--tema", "auto")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = self.meta("uno")
        self.assertEqual((m["tema"], m["estado"]), (first, "ideas"))

    def test_tengo_un_tema_y_guion_tema(self):
        self.assertEqual(self.studio("ideas", "--tengo", "Cómo vuelan las abejas").returncode, 0)
        self.assertEqual(self.studio("new", "abejas", "low-poly", "--tema", "auto").returncode, 0)
        self.assertEqual(self.meta("abejas")["tema"], "Cómo vuelan las abejas")
        r = self.studio("guion", "abejas", "--tema", "Cómo vuela una abeja con la lluvia")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.meta("abejas")["tema"], self.meta("abejas")["estado"]),
                         ("Cómo vuela una abeja con la lluvia", "guion"))

    def test_tema_documental(self):
        self.assertEqual(self.studio("new", "doc", "3d-documental").returncode, 0)
        r = self.studio("tema", "doc", "El", "mundo", "envejece")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.meta("doc")["tema"], "El mundo envejece")

    def test_render_sale_distinto_de_cero_sin_aprobaciones(self):
        self.studio("new", "uno", "low-poly", "--tema", "Cómo vuelan las abejas")
        r = self.studio("render", "uno")
        self.assertNotEqual(r.returncode, 0)
        d = self.base / "shorts" / "uno"
        with self.assertRaises(ValueError):
            aprobaciones.requerir(d)
        self.assertEqual(aprobaciones.pendientes(d), ["guion", "plan", "voz"])

    def test_etapas_en_orden_y_fichas(self):
        self.studio("new", "uno", "low-poly", "--tema", "Cómo vuelan las abejas")
        d = self.base / "shorts" / "uno"
        (d / "say.txt").write_text("# nota\nLas abejas baten las alas.\nPor eso zumban.\n", encoding="utf-8")
        r = self.studio("ficha", "uno", "guion")
        self.assertIn("Aprobar guion", r.stdout)
        self.assertEqual(aprobaciones.ficha_guion(d)["frases"], 2)
        self.assertNotEqual(self.studio("visto", "uno", "plan").returncode, 0)  # falta guion
        for etapa in ("guion", "plan", "voz"):
            self.assertEqual(self.studio("visto", "uno", etapa).returncode, 0)
        self.assertEqual(aprobaciones.pendientes(d), [])
        self.assertEqual(self.meta("uno")["estado"], "personaje")
        self.assertIn("Crear el plan", " ".join(aprobaciones.ficha_plan(d)["opciones"]))

    def test_proyecto_sin_flujo_no_cambia(self):
        self.studio("new", "viejo", "low-poly")
        self.assertEqual(aprobaciones.pendientes(self.base / "shorts" / "viejo"), [])


if __name__ == "__main__":
    unittest.main()
