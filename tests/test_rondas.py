"""W11: QA por rondas con autocorrección."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
import rondas as R  # noqa: E402

STUDIO = SKILL / "pipeline" / "studio.py"


def short_sintetico(n=6, formato="low-poly", frames=False, dur=1.5):
    from PIL import Image, ImageDraw
    d = Path(tempfile.mkdtemp())
    (d / "stills").mkdir()
    shots = []
    for i in range(1, n + 1):
        im = Image.new("RGB", (90, 160), (40 * i % 255, 90, 120))
        ImageDraw.Draw(im).rectangle([10, 10 + i * 5, 50, 60 + i * 5], fill=(240, 240, 240))
        im.save(d / "stills" / f"shot_{i:02d}.png")
        shots.append({"id": i, "start_s": (i - 1) * dur, "end_s": i * dur, "description": f"plano {i}",
                      "start_frame": (i - 1) * 10 + 1, "end_frame": i * 10})
    if frames:
        (d / "frames").mkdir()
        for k in range(1, n * 10 + 1):
            Image.new("RGB", (90, 160), (k, 50, 50)).save(d / "frames" / f"frame_{k:04d}.png")
    (d / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
    return d


def veredicto(etapa="stills", notas=None, film=8.5, fixes=None, flags=None):
    notas = notas or {}
    shots = {}
    for i in range(1, 7):
        s = notas.get(i, 8.0)
        shots[f"S{i:02d}"] = {"score": s, "fix": (fixes or {}).get(i, "mueve la cámara 15 grados" if s < 7 else ""),
                              "flags": (flags or {}).get(i, [])}
    return {"stage": etapa, "by": "revisor fresco", "shots": shots, "film": {"score": film, "notes": ""}}


class Rondas(unittest.TestCase):
    def setUp(self):
        self.d = short_sintetico()
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_defecto_inyectado_ronda1_lo_marca_ronda2_lo_cierra(self):
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0}))
        ok, lineas = R.gate(self.d, "stills")
        self.assertFalse(ok)
        self.assertTrue(any(l.startswith("FALLA plano 4") for l in lineas), lineas)
        R.parchear(self.d, "stills", [4])
        R.registrar(self.d, "stills", veredicto(notas={4: 8.0}))
        ok, lineas = R.gate(self.d, "stills")
        self.assertTrue(ok, lineas)
        self.assertTrue(lineas[0].startswith("VEREDICTO stills: PASA"), lineas)

    def test_gate_sin_veredicto_falla(self):
        self.assertFalse(R.gate(self.d, "stills")[0])

    def test_plano_bajo_sin_fix_se_rechaza(self):
        with self.assertRaises(ValueError) as c:
            R.registrar(self.d, "stills", veredicto(notas={2: 4.0}, fixes={2: ""}))
        self.assertIn("fix", str(c.exception))

    def test_parche_solo_de_planos_marcados(self):
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0}))
        with self.assertRaises(ValueError) as c:
            R.parchear(self.d, "stills", [4, 2])
        self.assertIn("no toques [2]", str(c.exception))

    def test_plano_no_tocado_no_sube(self):
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0, 2: 7.5}))
        R.parchear(self.d, "stills", [4])
        v, avisos = R.registrar(self.d, "stills", veredicto(notas={4: 8.0, 2: 9.5}))
        self.assertEqual(v["shots"]["2"]["score"], 7.5)
        self.assertTrue(any("no registraste arreglo" in a for a in avisos))
        self.assertEqual(v["shots"]["4"]["score"], 8.0)

    def test_topes_duros_recortan(self):
        v, _ = R.registrar(self.d, "stills", veredicto(notas={3: 9.0}, fixes={3: "quita el cartel"}, flags={3: ["solo_cartel"]}))
        self.assertEqual(v["shots"]["3"]["score"], 4)
        self.assertEqual(R.aplicar_topes(9, ["suelo_vacio"]), 6)
        self.assertEqual(R.aplicar_topes(9, ["decorado_ajeno", "quieto"]), 5)
        self.assertEqual(R.aplicar_topes(3, ["quieto"]), 3)

    def test_tope_de_rondas_falla_y_rechaza_la_tercera(self):
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0}))
        R.parchear(self.d, "stills", [4])
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0}))
        ok, lineas = R.gate(self.d, "stills")
        self.assertFalse(ok)
        self.assertTrue(any(l.startswith("FALLA plano 4: 5 < 7") and "--rehacer 4" in l for l in lineas), lineas)
        veredictos = [l for l in lineas if l.startswith(("VEREDICTO", "PASA"))]
        self.assertEqual(len(veredictos), 1, lineas)  # un solo veredicto, no «PASA» y «bajo la barra» a la vez
        self.assertEqual(veredictos, ["VEREDICTO stills: FALLA."])
        self.assertFalse(any(l.startswith("PASA") for l in lineas), lineas)
        with self.assertRaises(ValueError):
            R.registrar(self.d, "stills", veredicto(notas={4: 9.0}))
        R.una_ronda_mas(self.d, "stills")
        R.parchear(self.d, "stills", [4])
        R.registrar(self.d, "stills", veredicto(notas={4: 7.5}))

    def test_tope_de_arreglos(self):
        R.registrar(self.d, "stills", veredicto(notas={4: 5.0}))
        R.parchear(self.d, "stills", [4])
        R.parchear(self.d, "stills", [4])
        with self.assertRaises(ValueError):
            R.parchear(self.d, "stills", [4])
        self.assertEqual(R.tope_arreglos(self.d), 2)

    def test_arreglos_3_desde_90_s(self):
        d = short_sintetico(dur=16)
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(R.tope_arreglos(d), 3)

    def test_umbral_3d_animado_en_review(self):
        d = short_sintetico(formato="3d-animado", frames=True)
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(R.umbrales(d, "review"), (8.5, 8.5))
        self.assertEqual(R.umbrales(d, "stills"), (7.0, 8.5))
        R.registrar(d, "review", veredicto("review", notas={1: 8.2, 2: 9, 3: 9, 4: 9, 5: 9, 6: 9}, film=8.6, fixes={1: "sube el prop"}))
        self.assertFalse(R.gate(d, "review")[0])
        self.assertEqual(R.umbrales(self.d, "review"), (8.0, 8.0))

    def test_review_exige_cuadros_reales(self):
        with self.assertRaises(ValueError) as c:
            R.registrar(self.d, "review", veredicto("review"))
        self.assertIn("Faltan los cuadros", str(c.exception))

    def test_pelicula_baja_falla(self):
        R.registrar(self.d, "stills", veredicto(film=6.0))
        self.assertFalse(R.gate(self.d, "stills")[0])

    def test_final_una_vez_sin_ronda_nueva(self):
        d = short_sintetico(frames=True)
        self.addCleanup(shutil.rmtree, d, True)
        R.registrar(d, "review", veredicto("review"))
        v, _ = R.registrar(d, "review", veredicto("review"), final=True)
        self.assertTrue(v["final"])
        with self.assertRaises(ValueError):
            R.registrar(d, "review", veredicto("review"), final=True)

    def test_revisor_no_puede_ser_quien_hizo_el_short(self):
        v = veredicto()
        v["by"] = "Claude principal"
        with self.assertRaises(ValueError):
            R.registrar(self.d, "stills", v)

    def test_geometria_prop_sobre_la_mano(self):
        self.assertTrue(R.defecto_geometrico((0, 0, 1.0), (0, 0, 0)))
        self.assertFalse(R.defecto_geometrico((0, 0, 0.02), (0, 0, 0)))

    def test_bucle_cierra_en_la_ronda_2(self):
        vs = {1: veredicto(notas={4: 5.0}), 2: veredicto(notas={4: 8.0})}
        parchados = []
        ok, lineas, usadas = R.bucle(self.d, "stills", 2, lambda r: vs[r], parchados.append)
        self.assertTrue(ok, lineas)
        self.assertEqual(usadas, 2)
        self.assertEqual([x["plano"] for x in parchados[0]], [4])

    def test_bucle_sin_parche_se_detiene_y_gate_falla(self):
        ok, lineas, usadas = R.bucle(self.d, "stills", 2, lambda r: veredicto(notas={4: 5.0}), None)
        self.assertFalse(ok)
        self.assertEqual(usadas, 1)

    def test_piso_de_trabajo(self):
        self.assertEqual(R.piso_minutos(60), 180)
        self.assertEqual(R.piso_minutos(30), 120)
        self.assertEqual(R.piso_minutos(5), 20)
        R.registrar(self.d, "stills", veredicto())
        ok, lineas = R.gate(self.d, "stills")
        self.assertTrue(ok)
        self.assertTrue(any(l.startswith("AVISO piso") for l in lineas), lineas)
        self.assertFalse(R.gate(self.d, "stills", exigir_piso=True)[0])

    def test_hoja_numerada_y_brief(self):
        self.assertTrue(R.hoja_numerada(self.d, "stills").is_file())
        b = R.brief(self.d, "stills", 2)
        self.assertIn("SEGUNDA ronda", b)
        self.assertIn("solo_cartel", b)

    def test_ab_ciego(self):
        from PIL import Image
        a, b = self.d / "A", self.d / "B"
        for c, col in ((a, (255, 0, 0)), (b, (0, 0, 255))):
            c.mkdir()
            for i in (1, 2, 3):
                Image.new("RGB", (60, 100), col).save(c / f"shot_{i:02d}.png")
        hoja, clave = R.ab_ciego(a, b, self.d / "ab", semilla=3)
        self.assertTrue(hoja.is_file())
        self.assertEqual(set(clave), {"1", "2", "3"})
        t = R.ab_resolver(clave, {1: "X", 2: "X", 3: "Y"})
        self.assertEqual(t["A"] + t["B"], 3)


class Cli(unittest.TestCase):
    def test_cli_veredicto_parchear_gate_y_bucle(self):
        t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        d = short_sintetico()
        self.addCleanup(shutil.rmtree, d, True)
        (t / "shorts").mkdir()
        shutil.copytree(d, t / "shorts" / "demo")
        v1, v2 = t / "v1.json", t / "v2.json"
        v1.write_text(json.dumps(veredicto(notas={4: 5.0})), encoding="utf-8")
        v2.write_text(json.dumps(veredicto(notas={4: 8.0})), encoding="utf-8")

        def s(*a):
            return subprocess.run([sys.executable, str(STUDIO), "auditar", "demo", *a], capture_output=True, encoding="utf-8", text=True, cwd=t)
        r = s("--veredicto", str(v1))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("plano 4", r.stdout)
        self.assertEqual(s("--gate").returncode, 1)
        self.assertEqual(s("--parchear", "2").returncode, 1)
        self.assertEqual(s("--parchear", "4").returncode, 0)
        self.assertEqual(s("--veredicto", str(v2)).returncode, 0)
        g = s("--gate")
        self.assertEqual(g.returncode, 0, g.stdout + g.stderr)
        (t / "shorts" / "demo" / "qa_rondas.json").unlink()
        for malo in ("echo {planos} > parche.txt", "mkdir -p sub && touch sub/x", "python3 ~/arreglar.py"):
            r = s("--rondas", "2", "--veredictos", f"{v1},{v2}", "--parche-cmd", malo)
            self.assertNotEqual(r.returncode, 0, malo)
            self.assertIn("no pasa por la shell", r.stdout + r.stderr)
        b = s("--rondas", "2", "--veredictos", f"{v1},{v2}", "--parche-cmd", "true")
        self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        self.assertIn("Rondas de revisor usadas ahora: 2", b.stdout)


if __name__ == "__main__":
    unittest.main()
