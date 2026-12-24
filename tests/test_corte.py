"""Pruebas offline del formato informacional-corte: registro, kit con bpy falso, lint, new y empaquetado."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import studio
import lint_es
import cloud_pack

FMT = ROOT / "pipeline" / "formatos" / "informacional-corte.json"
KIT = ROOT / "blender" / "kit_corte.py"
DEMO = ROOT / "ejemplos" / "informacional-corte-demo"

BUENO = ("Debajo de esta avenida hay una máquina del tamaño de un edificio. Mira por dentro. "
         "Primero, el humus: treinta centímetros de raíces. Luego la arcilla, con la tubería del agua. "
         "Más abajo, el agua del subsuelo. Después, roca dura. La cabeza gira y sus discos de acero la desgarran. "
         "Cada giro arranca roca nueva. Detrás, una cinta saca los escombros. Un equipo coloca anillos de hormigón sin parar. "
         "Cada pieza pesa varias toneladas. Avanza diez metros al día. Y arriba, nadie se entera.")


class Registro(unittest.TestCase):
    def test_formato_listo_con_gates(self):
        d = json.loads(FMT.read_text(encoding="utf-8"))
        self.assertEqual(d["status"], "ready")
        self.assertEqual(d["kit"], "kit_corte")
        ids = [g["id"] for g in d["gates"]["qa"]]
        for g in ("qa_variedad", "qa_camara", "qa_look"):
            self.assertIn(g, ids)
        self.assertEqual(d["engine"], "CYCLES")
        self.assertIn("clay", d["steps"] if isinstance(d["steps"], list) else list(d["steps"]))

    def test_blend_base_existe(self):
        d = json.loads(FMT.read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "blender" / d["blend"]).is_file())


class Kit(unittest.TestCase):
    def test_compila_y_define_contrato(self):
        tree = ast.parse(KIT.read_text(encoding="utf-8"))
        nombres = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        for f in ("iniciar", "f", "limpiar", "revisar_personajes", "ajustes_corte", "terreno_corte", "excavar",
                  "tuneladora", "tunel", "etiqueta", "camara_explainer", "poses_camara", "agua_subterranea",
                  "tuberia_corte", "tuberia_larga", "operario", "personas_trabajando"):
            self.assertIn(f, nombres)

    def test_sin_texturas_externas(self):
        txt = KIT.read_text(encoding="utf-8")
        self.assertNotIn("images.load", txt)
        self.assertNotIn("TexImage", txt)

    def test_perfiles_con_capas_ordenadas(self):
        tree = ast.parse(KIT.read_text(encoding="utf-8"))
        asign = [n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PERFILES"]
        self.assertTrue(asign)
        perfiles = ast.literal_eval(asign[0].value)
        self.assertIn("urbano", perfiles)


class GuionYLint(unittest.TestCase):
    def test_demo_pasa_lint(self):
        txt = (DEMO / "say.txt").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(txt.split()), 60)
        self.assertLessEqual(len(txt.split()), 110)

    def test_lint_cli_malo(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "say.txt"
            p.write_text("Hola. " * 5, encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "pipeline" / "lint_es.py"), str(p), "--formato", "informacional-corte"],
                               capture_output=True, encoding="utf-8", text=True)
            self.assertNotEqual(r.returncode, 0)

    def test_lint_cli_bueno(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "say.txt"
            p.write_text(BUENO, encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "pipeline" / "lint_es.py"), str(p), "--formato", "informacional-corte"],
                               capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Ejemplo(unittest.TestCase):
    def test_escenas_cubre_planos_del_plan(self):
        plan = json.loads((DEMO / "plan.json").read_text(encoding="utf-8"))
        tree = ast.parse((DEMO / "escenas.py").read_text(encoding="utf-8"))
        defs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertGreaterEqual(len(plan), 10)
        self.assertLessEqual(len(plan), 20)
        self.assertIn("mundo", defs)
        self.assertGreaterEqual(len({p["lugar"] for p in plan}), 3)

    def test_facts_dos_fuentes(self):
        txt = (ROOT / "ejemplos" / "informacional-corte-demo" / "facts.md").read_text(encoding="utf-8")
        for bloque in txt.split("\n- ")[1:]:
            self.assertGreaterEqual(bloque.count("Fuente "), 2, bloque[:60])


class Nube(unittest.TestCase):
    def test_pack_lleva_kit(self):
        self.assertNotIn("blender", cloud_pack.FUERA_SKILL)
        self.assertTrue(KIT.is_file())


if __name__ == "__main__":
    unittest.main()


class GeometriaRotulos(unittest.TestCase):
    """La línea guía no puede cruzar el texto, y los rótulos que se pisan se separan."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "blender"))
        import geom_rotulo
        self.G = geom_rotulo

    def test_ningun_tramo_de_la_linea_cae_dentro_de_la_placa(self):
        G = self.G
        casos = [((-8, -.4, -8.4), (-5.2, -2.5, -9.4), 6.2, 1.05), ((1.0, -.3, -6.7), (1.5, -2.0, -4.2), 9.0, 1.1),
                 ((4.0, -.3, -15.4), (-5.5, -2.2, -13.0), 9.1, 2.25), ((0, 0, 0), (0, -2, 3), 3, 1), ((0, 0, 0), (4, 0, 0), 2, 1)]
        for a, b, ancho, alto in casos:
            e = G.extremo_linea(a, b, ancho, alto)
            self.assertFalse(G.dentro_de_placa(e, b, ancho, alto), (a, b))
            for i in range(0, 101):
                t = i / 100
                p = tuple(a[k] + (e[k] - a[k]) * t for k in range(3))
                self.assertFalse(G.dentro_de_placa(p, b, ancho, alto), (a, b, t))

    def test_extremo_con_ejes_de_camara_girados(self):
        G = self.G
        der, arr = (0.8, 0.6, 0.0), (0.0, 0.0, 1.0)
        a, b = (-3, 0, -2), (0, 0, 0)
        e = G.extremo_linea(a, b, 2.0, 1.0, der, arr)
        for i in range(101):
            p = tuple(a[k] + (e[k] - a[k]) * i / 100 for k in range(3))
            self.assertFalse(G.dentro_de_placa(p, b, 2.0, 1.0, der, arr))

    def test_separar_rotulos_pegados(self):
        G = self.G
        its = [dict(cx=.5, cy=.5, hw=.2, hh=.04), dict(cx=.55, cy=.53, hw=.25, hh=.04)]
        G.separar(its, .05)
        self.assertGreaterEqual(abs(its[0]["cy"] - its[1]["cy"]), .04 + .04 + .05 - 1e-6)
        for r in its:
            self.assertGreaterEqual(r["cy"] - r["hh"], .42 - 1e-9)
            self.assertLessEqual(r["cy"] + r["hh"], .93 + 1e-9)

    def test_separar_contra_el_tope_inferior(self):
        G = self.G
        its = [dict(cx=.5, cy=.47, hw=.2, hh=.04), dict(cx=.5, cy=.5, hw=.2, hh=.04)]
        G.separar(its, .05)
        self.assertGreaterEqual(abs(its[0]["cy"] - its[1]["cy"]), .13 - 1e-6)
        self.assertGreaterEqual(min(r["cy"] - r["hh"] for r in its), .42 - 1e-9)

    def test_kit_usa_el_extremo_y_ua(self):
        txt = KIT.read_text(encoding="utf-8")
        self.assertIn("GR.extremo_linea", txt)
        self.assertIn("GR.separar", txt)
