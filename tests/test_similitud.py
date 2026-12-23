"""W13: gate de similitud (qa_similitud)."""
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
import qa_similitud as S  # noqa: E402

ORIGINAL = textwrap.dedent('''
    import math

    # calcula la trayectoria de un proyectil con rozamiento
    def trayectoria(velocidad, angulo, masa, rozamiento, paso):
        puntos = []
        x, y = 0.0, 0.0
        vx = velocidad * math.cos(angulo)
        vy = velocidad * math.sin(angulo)
        while y >= 0.0:
            ax = -rozamiento * vx / masa
            ay = -9.81 - rozamiento * vy / masa
            vx += ax * paso
            vy += ay * paso
            x += vx * paso
            y += vy * paso
            puntos.append((round(x, 3), round(y, 3)))
            if len(puntos) > 10000:
                break
        return puntos

    def resumen(puntos):
        alcance = max(p[0] for p in puntos)
        altura = max(p[1] for p in puntos)
        return {"alcance": alcance, "altura": altura, "n": len(puntos)}
''')

# mismo programa con otros nombres, otros comentarios y otros espacios -> sigue siendo copia
RENOMBRADO = textwrap.dedent('''
    import math
    # otro comentario distinto
    def calcular(v0, theta, m, k, dt):
        pts = []
        px, py = 0.0, 0.0
        ux   = v0*math.cos(theta)
        uy   = v0*math.sin(theta)
        while py >= 0.0:
            fx = -k * ux / m
            fy = -9.81 - k * uy / m
            ux += fx * dt
            uy += fy * dt
            px += ux * dt
            py += uy * dt
            pts.append((round(px, 3), round(py, 3)))
            if len(pts) > 10000:
                break
        return pts
''')

DISTINTO = textwrap.dedent('''
    import json
    import sys

    def leer_configuracion(ruta):
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
        if "nombre" not in datos:
            raise ValueError("falta el nombre")
        return datos

    def principal(argv):
        cfg = leer_configuracion(argv[1])
        print(cfg["nombre"].upper())
        return 0

    if __name__ == "__main__":
        sys.exit(principal(sys.argv))
''')


class Similitud(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t, True)
        self.ref, self.skill = self.t / "ref", self.t / "skill"
        self.ref.mkdir()
        self.skill.mkdir()
        (self.ref / "a.py").write_text(ORIGINAL, encoding="utf-8")

    def correr(self):
        return S.analizar(self.skill, [("ref", self.ref)], self.skill / "qa_similitud.json")

    def test_codigo_propio_pasa(self):
        (self.skill / "x.py").write_text(DISTINTO, encoding="utf-8")
        res = self.correr()
        self.assertTrue(res["pasa"], res["coincidencias"])

    def test_copia_con_renombres_falla_con_archivo_y_linea(self):
        (self.skill / "x.py").write_text(RENOMBRADO, encoding="utf-8")
        res = self.correr()
        self.assertFalse(res["pasa"])
        m = res["coincidencias"][0]
        self.assertTrue(m["nuestro"].startswith("x.py:"))
        self.assertTrue(m["ref"].startswith("ref/a.py:"))
        self.assertTrue(any(c["tipo"] == "fichas" and c["longitud"] >= 50 for c in res["coincidencias"]))
        self.assertTrue((self.skill / "qa_similitud.json").is_file())

    def test_tramo_corto_no_cuenta(self):
        corto = "\n".join(RENOMBRADO.splitlines()[:7]) + "\n" + DISTINTO
        (self.skill / "x.py").write_text(corto, encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])

    def test_literal_largo_igual_falla_en_md(self):
        frase = "Cada plano debe mostrar exactamente lo que dice la voz en ese segundo y nada que la contradiga jamas."
        (self.ref / "r.md").write_text(f"# t\n\n{frase}\n", encoding="utf-8")
        (self.skill / "doc.md").write_text(f"# otro titulo\n\ncosas distintas\n\n{frase}\n", encoding="utf-8")
        res = self.correr()
        self.assertFalse(res["pasa"])
        self.assertTrue(any(c["tipo"] == "literal" for c in res["coincidencias"]))

    def test_literal_largo_en_py_cuenta(self):
        frase = "Cada plano debe mostrar exactamente lo que dice la voz en ese segundo y nada que la contradiga."
        (self.ref / "p.py").write_text(f'X = "{frase}"\n', encoding="utf-8")
        (self.skill / "y.py").write_text(f'def f():\n    return "{frase}"\n', encoding="utf-8")
        self.assertTrue(any(c["tipo"] == "literal" for c in self.correr()["coincidencias"]))

    def test_permitidos_licencias_y_terceros(self):
        frase = "Este recurso se distribuye bajo licencia CC0 1.0 y no exige atribucion alguna a su autor original."
        (self.ref / "l.md").write_text(frase + "\n", encoding="utf-8")
        (self.skill / "doc.md").write_text(frase + "\n", encoding="utf-8")
        self.assertFalse(self.correr()["pasa"])
        (self.skill / "recursos").mkdir()
        (self.skill / "recursos" / "similitud_permitidos.json").write_text(json.dumps({"literales": [frase]}), encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])
        (self.skill / "recursos" / "similitud_permitidos.json").write_text(json.dumps({"archivos": ["doc.md"]}), encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])

    def test_licencias_y_url_sueltas_se_ignoran(self):
        (self.ref / "LICENSE.md").write_text("texto de licencia " * 30, encoding="utf-8")
        (self.skill / "LICENSE.md").write_text("texto de licencia " * 30, encoding="utf-8")
        url = "https://example.com/" + "a" * 70
        (self.ref / "u.py").write_text(f'U = "{url}"\n', encoding="utf-8")
        (self.skill / "u.py").write_text(f'URL = "{url}"\n', encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])

    def test_tramo_de_6_lineas_en_md(self):
        frases = ["abre la herramienta de mezcla y baja el volumen de la musica", "coloca la camara detras del personaje principal",
                  "revisa que la sombra caiga hacia la izquierda del cuadro", "guarda una copia antes de tocar el material del suelo",
                  "exporta el audio de la voz con el filtro de ruido activo", "compara el resultado con la referencia en pantalla partida",
                  "anota cada diferencia en la lista de pendientes del plano", "repite el render solo de los planos que fallaron ayer"]
        bloque = "\n".join(f"paso {i}: {f}" for i, f in enumerate(frases))
        (self.ref / "r.md").write_text("intro uno\n" + bloque + "\n", encoding="utf-8")
        (self.skill / "d.md").write_text("otra intro distinta\n" + bloque + "\nfin\n", encoding="utf-8")
        res = self.correr()
        self.assertFalse(res["pasa"])
        self.assertTrue(any(c["tipo"] == "lineas" and c["longitud"] >= 6 for c in res["coincidencias"]))

    def test_json_igual_falla_y_json_con_otro_contenido_pasa(self):
        palabras = "cielo rio monte tren casa luz mar sol nube viento piedra campo".split()
        data = {"pasos": [{"id": f"s{i}", "texto": f"{palabras[i]} y {palabras[(i * 5 + 3) % 12]} sin {palabras[(i * 7 + 1) % 12]}", "peso": i * 3 + 1} for i in range(12)]}
        (self.ref / "d.json").write_text(json.dumps(data), encoding="utf-8")
        (self.skill / "d.json").write_text(json.dumps(data, indent=4), encoding="utf-8")
        self.assertFalse(self.correr()["pasa"])
        otro = {"temas": [{"clave": f"q{i}", "nota": f"{palabras[(i * 2) % 12]} contra {palabras[(i * 5) % 12]} luego {palabras[(i + 9) % 12]}", "valor": i * 11 + 4} for i in range(12)]}
        (self.skill / "d.json").write_text(json.dumps(otro), encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])

    def test_cli_codigo_de_salida(self):
        (self.skill / "x.py").write_text(RENOMBRADO, encoding="utf-8")
        r = subprocess.run([sys.executable, str(SKILL / "pipeline" / "qa_similitud.py"), "--skill", str(self.skill), "--ref", str(self.ref)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FALLA", r.stdout)
        (self.skill / "x.py").write_text(DISTINTO, encoding="utf-8")
        r = subprocess.run([sys.executable, str(SKILL / "pipeline" / "qa_similitud.py"), "--skill", str(self.skill), "--ref", str(self.ref)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_excluye_carpetas_de_trabajo(self):
        (self.skill / "wt").mkdir()
        (self.skill / "wt" / "x.py").write_text(RENOMBRADO, encoding="utf-8")
        self.assertTrue(self.correr()["pasa"])


if __name__ == "__main__":
    unittest.main()


class Zip(unittest.TestCase):
    def test_archivos_excluye_trabajo_y_secretos(self):
        sys.path.insert(0, str(SKILL / "setup"))
        import empaquetar_zip as E
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        for rel in ("a.py", "wt/b.py", "_calco_ref/c.md", ".env", "pipeline/config.local.json", "qa_similitud.json", "pipeline/x.py"):
            (t / rel).parent.mkdir(parents=True, exist_ok=True)
            (t / rel).write_text("x", encoding="utf-8")
        assert {str(r) for _, r in E.archivos(t)} == {"pipeline/x.py"}   # W70: la raíz va por lista blanca

    def test_no_crea_zip_si_el_gate_falla(self):
        sys.path.insert(0, str(SKILL / "setup"))
        import empaquetar_zip as E
        import unittest.mock as m
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        with m.patch.object(E.subprocess, "run", return_value=type("R", (), {"returncode": 1})()):
            with self.assertRaises(SystemExit):
                E.main([str(t / "x.zip"), "--sin-air"])
        self.assertFalse((t / "x.zip").exists())


class GatesEnFormatos(unittest.TestCase):
    def test_empaquetar_lee_similitud_del_json_y_pasa_ref_y_air(self):
        sys.path.insert(0, str(SKILL / "setup"))
        import empaquetar_zip as E
        import argparse
        cmds = E.comandos_gates(argparse.Namespace(ref=["/x"], sin_air=True))
        ids = [s["id"] for s, _ in cmds]
        self.assertIn("qa_similitud", ids)
        c = dict((s["id"], c) for s, c in cmds)["qa_similitud"]
        self.assertIn("--sin-air", c)
        self.assertIn("/x", c)

    def test_todos_los_formatos_con_frames_exigen_qa_rondas(self):
        sys.path.insert(0, str(SKILL / "pipeline"))
        import registro
        for n in ("low-poly", "roblox", "cartoon", "3d-animado", "3d-documental", "informacional-corte"):
            ids = [g["id"] for g in registro.get_format(n)["gates"]["qa"]]
            self.assertIn("qa_rondas", ids, n)
        self.assertIn("qa_rondas", [g["id"] for g in registro.get_format("low-poly", estilo="psx")["gates"]["qa"]])
