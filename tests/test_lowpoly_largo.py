"""W20: perfil largo del low-poly (planos, cámara, guion, voz, SFX, final x6, props, ausencia de tramado)."""
import json
import math
import random
import re
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import lowpoly_largo as L  # noqa: E402
import lowpoly_guion as G  # noqa: E402
import lowpoly_spec as S  # noqa: E402
import psx_plan  # noqa: E402
import registro  # noqa: E402
import guion_dialogo  # noqa: E402 (voz «internet viejo» = W06)
import cut_voice_es  # noqa: E402
import mix_audio  # noqa: E402


def palabras(n=170, dur=47.0):
    paso = (dur - .4) / n
    out = []
    for i in range(n):
        w = "pero" if i % 60 == 20 else ("de" if i % 7 == 3 else "cosa")
        out.append({"word": w + ("." if i % 17 == 16 else "," if i % 9 == 8 else ""), "start": round(i * paso, 3), "end": round(i * paso + paso * .85, 3)})
    return out


class Planos(unittest.TestCase):
    def test_proponer_mediana_y_rango(self):
        w = palabras()
        planos = L.proponer(w)
        d = [p["end_s"] - p["start_s"] for p in planos]
        self.assertTrue(1.2 <= statistics.median(d) <= 2.6, statistics.median(d))
        self.assertGreaterEqual(min(d), .5 - 1e-6)
        self.assertLessEqual(max(d), 4.4 + 1e-6)
        self.assertEqual(planos[0]["start_s"], 0.0)
        for a, b in zip(planos, planos[1:]):
            self.assertAlmostEqual(a["end_s"], b["start_s"])
        self.assertTrue(22 <= len(planos) <= 40, len(planos))

    def test_validar_contiguidad_y_avisos(self):
        w = palabras()
        planos = L.proponer(w)
        err, av, m = L.validar(planos, w)
        self.assertEqual(err, [])
        rota = [dict(p) for p in planos]
        rota[3]["start_s"] += .05
        self.assertTrue(any("anterior" in e for e in L.validar(rota, w)[0]))
        corto = [dict(p) for p in planos]
        corto[2]["end_s"] = corto[2]["start_s"] + 1 / 30
        self.assertTrue(any("2 cuadros" in e for e in L.validar(corto, w)[0]))

    def test_fijos_47_y_camara_lineal(self):
        n = 35
        fijos = L.asignar_fijos(n)
        self.assertEqual(len(fijos), round(n * .47))
        rng = random.Random(3)
        base = ((0, -3.1, 1.25), (0, 0, 1.15), 35)
        k = L.claves_camara(base, 2.0, True, rng)
        self.assertTrue(L.es_fija(k))
        zooms, pans = [], []
        for i in range(200):
            k = L.claves_camara(base, 2.0, False, random.Random(i))
            self.assertEqual([x["u"] for x in k], [0.0, 1.0])
            d0, d1 = math.dist(k[0]["pos"], k[0]["mira"]), math.dist(k[1]["pos"], k[1]["mira"])
            zooms.append(d1 < d0)
            pans.append(k[1]["mira"][0] - k[0]["mira"][0])
        self.assertTrue(.5 < sum(zooms) / 200 < .7)       # acercar/alejar ~60/40
        ancho = L._ancho_visible(math.dist(base[0], base[1]), 35)
        con_pan = [abs(p) for p in pans if p]
        self.assertAlmostEqual(statistics.mean(con_pan), L.PANEO_POR_S * 2.0 * ancho, delta=.01)

    def test_psx_plan_perfil_largo_sin_tope_15_19(self):
        w = palabras()
        planos = [{"id": i + 1, "start_s": p["start_s"], "end_s": p["end_s"], "set": ("sala", "calle", "jardin")[i % 3],
                   "cam_type": "medium"} for i, p in enumerate(L.proponer(w))]
        errs = psx_plan.validate(planos, w, perfil="largo")      # las bandas de conteo/mediana son de I2 (registro)
        self.assertFalse([e for e in errs if "15" in e and "19" in e or "cuadros" in e or "clave" in e], errs)
        self.assertTrue(psx_plan.validate(planos, w))                  # el corto sigue exigiendo 15-19

    def test_perfil_en_registro(self):
        f = registro.get_format("low-poly", estilo="psx", perfil="largo")
        self.assertEqual(f["upscale"], 6)
        self.assertEqual(f["qa"]["resolution"], [[1620, 2880]])
        self.assertEqual(f["subs"]["resolution"], [270, 480])
        self.assertEqual(registro.get_format("low-poly", estilo="psx")["upscale"], 4)


class Guion(unittest.TestCase):
    def texto(self, n_frases=8, pal=22):
        frases = []
        for i in range(n_frases):
            base = ["cuando", "saltas", "como", "una", "pulga", "tu", "cuerpo", "sufre"] + ["detalle"] * (pal - 9) + ["fin"]
            if i == 1:
                base[2] = "pero"
            if i == 4:
                base[0] = "pero"
            frases.append(", ".join([" ".join(base[:6]), " ".join(base[6:])]) + ".")
        return " ".join(frases)

    def test_pasa_formato_que_pasaria_si(self):
        err, av, m = G.lint(self.texto(), "que-pasaria-si")
        self.assertEqual(err, [], err)

    def test_falla_prohibidas_preguntas_y_cortas(self):
        t = self.texto() + " ¿Sabías que es un dato curioso? ¿Y tú? Sí. No. Va."
        err, _, _ = G.lint(t, "que-pasaria-si")
        txt = " ".join(err)
        self.assertIn("prohibida", txt)
        self.assertIn("preguntas", txt)
        self.assertIn("menos de 8", txt)

    def test_limite_duro(self):
        err, _, _ = G.lint("Hola mundo, esto es poco.", "historia-rara")
        self.assertTrue(any("límite duro" in e for e in err))

    def test_voseo(self):
        err, _, _ = G.lint(self.texto() + " Mirá lo que podés hacer, vos.", "cuerpo")
        self.assertTrue(any("Voseo" in e for e in err))

    def test_lint_cli_perfil_largo(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "say.txt"
            p.write_text(self.texto(), encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/lint_es.py"), str(p), "--formato", "low-poly",
                                "--estilo", "psx", "--perfil", "largo"], capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Sonido(unittest.TestCase):
    def test_voz_viejo_es_la_de_w06(self):
        c = guion_dialogo.cadena_voz("internet_viejo")
        for t in ("highpass=f=92", "bass=g=-6.3:f=220", "alimiter"):
            self.assertIn(t, c)

    def test_pausas_objetivo_y_voz_a_menos_19(self):
        w = [{"word": "hola,", "start": .0, "end": .3}, {"word": "mundo.", "start": .6, "end": .9},
             {"word": "otra", "start": 1.5, "end": 1.8}, {"word": "cosa", "start": 1.95, "end": 2.2}]
        sil = [(.3, .6), (.9, 1.5), (1.8, 1.95)]
        keep, rep = cut_voice_es.pausas_intervals(w, 4.0, sil)
        self.assertAlmostEqual(rep["mediana_pausa"]["coma"], .04, delta=.005)
        self.assertAlmostEqual(rep["mediana_pausa"]["punto"], .06, delta=.005)
        self.assertLessEqual(rep["pausa_max"], .25)
        self.assertAlmostEqual(keep[-1][1], 2.2 + .35, places=3)          # acaba 0,35 s tras la última palabra
        self.assertAlmostEqual(cut_voice_es.LUFS_VOZ, -19.0)
        hueco_chico = [{"word": "a", "start": 0, "end": .3}, {"word": "b", "start": .36, "end": .6}]
        k2, r2 = cut_voice_es.pausas_intervals(hueco_chico, 1.0, [(.3, .36)])
        self.assertEqual(len(k2), 1)                                         # < 0,09 s no se toca

    def test_forma_sfx_perfil_low_poly(self):
        prof = json.loads((ROOT / "recursos/sfx-reglas.json").read_text(encoding="utf-8"))["perfiles"]["low-poly"]
        f, db = mix_audio.forma_sfx({"file": "transiciones/whoosh_01.wav"}, prof)
        self.assertIn("atrim=0:0.220", f)
        self.assertIn("lowpass=f=9000", f)
        self.assertIn("aresample=22050", f)
        self.assertAlmostEqual(db, 4 - 3.5)
        f2, db2 = mix_audio.forma_sfx({"file": "impactos/thud.wav"}, prof)
        self.assertIn("lowpass=f=8000", f2)
        self.assertIn("atrim=0:0.250", f2)
        self.assertAlmostEqual(db2, -3.5)
        self.assertIn("aecho", mix_audio.reverb_corta(prof))
        self.assertEqual(mix_audio.forma_sfx({"file": "x.wav"}, {}), ("", 0.0))


class Calco(unittest.TestCase):
    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_spec_desde_plan_calco(self):
        plan = json.loads((ROOT / "_calco_ref/calcos/low-poly/plan_calco.json").read_text(encoding="utf-8"))
        shots = [{"id": p["n"], "start_s": p["ini"], "end_s": p["fin"], "set": p["lugar"]} for p in plan["planos"]]
        S.enriquecer(shots, plan)
        self.assertEqual(len(shots), 43)
        lugares = {s["spec"]["set"] for s in shots}
        self.assertTrue(3 <= len(lugares) <= 16)
        self.assertTrue(all(len(s["camara_claves"]) == 2 for s in shots))
        words = [{"word": "x", "start": s["start_s"], "end": s["start_s"] + .3} for s in shots]
        err, av, m = L.validar(shots, words)
        self.assertEqual(err, [])
        self.assertTrue(25 <= m["pct_fijos"] <= 75, m)
        self.assertGreater(m["primeros_planos"], 0)

    def test_movimientos(self):
        self.assertEqual(S.elegir_movimiento("se agacha, salta y atraviesa el techo"), "saltar")
        self.assertEqual(S.elegir_movimiento("grita de dolor, mano a la cabeza"), "dolor")
        self.assertEqual(S.elegir_movimiento("pulga quieta, respira"), "idle")
        bib = [{"nombre": "beber_01", "descripcion": "bebe agua de un vaso", "etiquetas": ["beber"]}]
        self.assertEqual(S.elegir_movimiento("el protagonista bebe agua", bib), "beber_01")


class Recursos(unittest.TestCase):
    def test_catalogo_props(self):
        c = json.loads((ROOT / "recursos/props_largo.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(c["props"]), 30)
        for k, v in c["props"].items():
            self.assertTrue(re.fullmatch(r"[A-Za-z0-9_]+", v["id"]), k)
            self.assertEqual(len(v["fallback"]), 4)
            self.assertGreater(v["alto"], 0)

    def test_sin_tramado_ni_vibracion_de_vertices(self):
        prohibido = re.compile(r"vertex.?snap|vertex.?jitter|vibraci[oó]n de v|dither_intensity\s*=\s*[1-9]|posterize|quantize|tramado|cuantiz",
                               re.I)
        for f in ("blender/escena_largo.py", "pipeline/lowpoly_largo.py", "pipeline/lowpoly_spec.py"):
            src = (ROOT / f).read_text(encoding="utf-8")
            code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith(("#",)))
            code = re.sub(r'""".*?"""', "", code, flags=re.S)
            self.assertIsNone(prohibido.search(code), f)

    def test_final_x6(self):
        import finish_psx
        self.assertEqual(finish_psx.tamano_salida(True), (1620, 2880))
        self.assertEqual(finish_psx.tamano_salida(False), (1080, 1920))
        self.assertEqual(finish_psx.FINAL_ESCALA * 270, 1620)


if __name__ == "__main__":
    unittest.main()
