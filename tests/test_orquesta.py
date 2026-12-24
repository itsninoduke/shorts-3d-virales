"""W08b: estimador, todo (audio en paralelo), cola, lote N, render --modo rapido y consumo. Sin Blender."""
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "pipeline" / "studio.py"
sys.path.insert(0, str(ROOT / "pipeline"))
import estimador  # noqa: E402
import finish_gate  # noqa: E402
import orquesta  # noqa: E402

STEPS = ["new", "guion", "lint", "voz", "cortar", "planos", "stills", "revisar", "render", "audio", "armar", "qa", "final"]


class Estimador(unittest.TestCase):
    def test_numeros_en_cada_formato(self):
        for f in ("low-poly", "roblox", "cartoon", "3d-documental", "3d-animado", "informacional-corte"):
            e = estimador.estimar(None, f, segundos=45)
            self.assertGreater(e["minutos_local"]["total"], 0, f)
            self.assertGreater(e["creditos"], 0, f)
            self.assertGreaterEqual(e["minutos_claude"], e["piso_minutos"])
        self.assertIn("Trabajo de Claude", estimador.mensaje(e))

    def test_piso(self):
        self.assertEqual(estimador.piso_minutos(45), 180)
        self.assertEqual(estimador.piso_minutos(90), 180)
        self.assertEqual(estimador.piso_minutos(30), 120)
        self.assertEqual(estimador.piso_minutos(10), 40)
        self.assertEqual(estimador.piso_minutos(2), 20)

    def test_rapido_menos_trabajo(self):
        a = estimador.estimar(None, "cartoon", segundos=60)
        b = estimador.estimar(None, "cartoon", segundos=60, modo="rapido")
        self.assertLess(b["minutos_claude"], a["minutos_claude"])
        self.assertLess(b["minutos_local"]["total"], a["minutos_local"]["total"])

    def test_estimar_cli_usa_el_plan(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            subprocess.run([sys.executable, str(STUDIO), "new", "x", "cartoon"], cwd=base, capture_output=True)
            d = base / "shorts" / "x"
            (d / "shots.json").write_text(json.dumps([{"id": i, "start_frame": i * 30 + 1, "end_frame": i * 30 + 30,
                                                       "lugar": f"l{i % 3}"} for i in range(40)]), encoding="utf-8")
            r = subprocess.run([sys.executable, str(STUDIO), "estimar", "x", "--json"], cwd=base, capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            e = json.loads(r.stdout)
            self.assertEqual((e["planos"], e["cuadros"], e["lugares"]), (40, 1200, 3))
            self.assertTrue((d / "estimacion.json").exists())


class Todo(unittest.TestCase):
    def test_audio_y_render_solapan(self):
        t0 = {}
        def ejecutar(a):
            t0[a[0]] = (time.time(), None)
            if a[0] in ("render", "audio"):
                time.sleep(0.3)
            t0[a[0]] = (t0[a[0]][0], time.time())
            return 0
        hechos = {"new", "guion", "lint", "voz", "cortar", "planos", "stills", "revisar"}
        res = orquesta.correr_todo("x", STEPS, lambda s: s in hechos, ejecutar)
        self.assertTrue(res["hecho"] and res["paralelo"])
        self.assertEqual(res["orden"], ["render", "audio", "armar"])
        (a0, a1), (b0, b1) = t0["render"], t0["audio"]
        self.assertLess(max(a0, b0), min(a1, b1))   # se pisan en el tiempo

    def test_todo_completo_orden_y_revisor(self):
        visto = []
        hechos = {"new", "guion", "lint"}
        res = orquesta.correr_todo("x", STEPS, lambda s: s in hechos | ({"revisar"} if "stills" in visto else set()),
                                   lambda a: visto.append(a[0]) or 0)
        self.assertEqual(visto[:4], ["voz", "cortar", "planos", "stills"])
        res2 = orquesta.correr_todo("x", STEPS, lambda s: s in hechos, lambda a: 0)
        self.assertEqual(res2["fallo"], "revisar")

    def test_modo_rapido_viaja_al_render(self):
        cmds = []
        orquesta.correr_todo("x", STEPS, lambda s: s not in ("render",), lambda a: cmds.append(a) or 0, modo="rapido")
        self.assertIn(["render", "x", "--modo", "rapido"], cmds)


class Cola(unittest.TestCase):
    def test_cola_de_dos_con_un_gate_roto_termina_el_otro(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            orquesta.cola_add(base, "malo")
            orquesta.cola_add(base, "bueno", "rapido")
            with self.assertRaises(ValueError):
                orquesta.cola_add(base, "bueno")
            def correr(item):
                return {"hecho": item["slug"] == "bueno", "motivo": "gate roto" if item["slug"] == "malo" else ""}
            cola = orquesta.cola_run(base, correr)
            self.assertEqual([c["estado"] for c in cola], ["fallo", "hecho"])
            self.assertEqual(cola[0]["motivo"], "gate roto")
            self.assertEqual([c["estado"] for c in orquesta.leer_cola(base)], ["fallo", "hecho"])

    def test_limite_de_lote(self):
        with tempfile.TemporaryDirectory() as t:
            for s in "abc":
                orquesta.cola_add(t, s)
            cola = orquesta.cola_run(t, lambda i: {"hecho": True}, limite=2)
            self.assertEqual([c["estado"] for c in cola], ["hecho", "hecho", "pendiente"])

    def test_cola_cli(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            run = lambda *a: subprocess.run([sys.executable, str(STUDIO), *a], cwd=base, capture_output=True, encoding="utf-8", text=True)
            run("new", "uno", "low-poly")
            self.assertEqual(run("cola", "add", "uno").returncode, 0)
            self.assertNotEqual(run("cola", "add", "no-existe").returncode, 0)
            self.assertIn("pendiente", run("cola", "ver").stdout)


class Modo(unittest.TestCase):
    def test_rapido_deja_borrador_y_final_falla(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "frames").mkdir()
            (d / "shots.json").write_text(json.dumps([{"id": 1, "start_frame": 1, "end_frame": 5}]), encoding="utf-8")
            (d / "meta.json").write_text(json.dumps({"formato": "low-poly"}), encoding="utf-8")
            (d / "frames" / "render.json").write_text(json.dumps({"shots": {"1": {"epoch": 1e12, "forzado": False, "modo": "rapido"}}}), encoding="utf-8")
            errs = finish_gate.check_render(d, None)
            self.assertTrue(any("borrador" in e for e in errs), errs)
            (d / "frames" / "render.json").write_text(json.dumps({"shots": {"1": {"epoch": 1e12, "forzado": False, "modo": "calidad"}}}), encoding="utf-8")
            self.assertFalse(any("borrador" in e for e in finish_gate.check_render(d, None)))

    def test_render_modo_opcion_existe_y_avisa(self):
        r = subprocess.run([sys.executable, str(STUDIO), "render", "--help"], capture_output=True, encoding="utf-8", text=True)
        self.assertIn("--modo", r.stdout)


if __name__ == "__main__":
    unittest.main()
