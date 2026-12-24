"""Pruebas sin red, Blender ni APIs. Artefactos propios en _ia_video_validation/."""
import contextlib
import copy
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave
from array import array

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.ia_video import (aprobacion, common, desde_calco, guion, montar, musica, prompts, qa_historia as qa,
                               scaffold, storyboard_ia, variedad_ia)
from pipeline.ia_video import cli
from pipeline.ia_video.cli import current_gate


def command(*args, expected=0, cwd=None):
    p = subprocess.run([str(x) for x in args], capture_output=True, encoding="utf-8", text=True, cwd=cwd)
    if p.returncode != expected:
        raise AssertionError(f"Salida {p.returncode}, esperada {expected}: {p.stdout[-2500:]} {p.stderr[-2500:]}")
    return p


def fixture(base, fmt="micro-historia-3d"):
    base.mkdir(parents=True, exist_ok=True)
    template = ROOT / "pipeline/ia_video/plantillas" / fmt
    for name in ("biblia.json", "planos.json", "guion.md"):
        shutil.copyfile(template / name, base / name)
    common.write_json(base / "meta.json", {"formato": fmt, "slug": base.name})
    return common.load_project(base)


def save_plan(base, plan):
    common.write_json(base / "planos.json", plan)
    (base / "guion.md").write_text(guion.render(plan), encoding="utf-8")


CALCOS = ROOT / "_calco_ref" / "calcos"


def unique_images(base, plan, seed=0):
    """Un fotograma sintético DISTINTO por plano (formas aleatorias con semilla propia)."""
    import random
    (base / "imagenes").mkdir(exist_ok=True)
    for shot in plan["planos"]:
        rnd = random.Random(seed * 1000 + shot["plano"])
        image = Image.new("RGB", (270, 480), tuple(rnd.randrange(256) for _ in range(3)))
        draw = ImageDraw.Draw(image)
        for _ in range(7):
            x, y = rnd.randrange(0, 200), rnd.randrange(0, 400)
            draw.rectangle((x, y, x + rnd.randrange(30, 120), y + rnd.randrange(30, 120)), fill=tuple(rnd.randrange(256) for _ in range(3)))
        image.save(base / "imagenes" / f"{shot['plano']:02d}.png")


def synthetic(background="white", character="royalblue"):
    image = Image.new("RGB", (270, 480), background)
    draw = ImageDraw.Draw(image)
    # El recorte de continuidad queda fijo; la composición exterior cambia al cortar.
    draw.rectangle((66, 55, 205, 290), fill=character)
    draw.ellipse((95, 65, 175, 145), fill="peachpuff")
    draw.ellipse((114, 91, 120, 97), fill="black")
    draw.ellipse((149, 91, 155, 97), fill="black")
    return image


def tone(path, seconds=4):
    samples = array("h", (round(5000 * math.sin(2 * math.pi * 330 * i / 24000)) if .5 < i / 24000 < 3.5 else 0
                           for i in range(round(24000 * seconds))))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(24000)
        out.writeframes(samples.tobytes())


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".ia-unit-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.plan, self.bible = fixture(self.base)

    def drama(self):
        base = self.base / "drama"
        plan, bible = fixture(base, "micro-drama-cine")
        return base, plan, bible

    def test_templates_strict_and_six_legacy_examples(self):
        for fmt in common.FORMATS:
            base = self.base / fmt
            plan, bible = fixture(base, fmt)
            guion.check_sync(base, plan)
            self.assertGreaterEqual(len(bible["lugares"]), 4)
            self.assertTrue(all(2 <= len(p["angulos"]) <= 3 for p in bible["lugares"].values()))
        examples = list((ROOT / "ejemplos").glob("micro-*/guion.md"))
        self.assertEqual(len(examples), 6)
        for script in examples:
            # Ejemplos anteriores a W34: solo cumplen el contrato antiguo (un lugar, sin tipo ni ángulo).
            plan, _ = common.load_project(script.parent, estricto=False)
            guion.check_sync(script.parent, plan)
            with self.assertRaises(ValueError):
                common.load_project(script.parent)

    def test_linter_negative_structure_action_turn_and_duration(self):
        raw = guion.render(self.plan)
        first = self.plan["planos"][0]
        for bad in (raw.replace("[GIRO]", "tension"), raw.replace("| 3.5 s |", "| 1 s |"),
                    raw.replace(first["accion"], "Presentación de mamá y Luna."),
                    raw[:raw.index("## Plano 08")], raw.replace("Título-pie:", "Pie:")):
            self.assertTrue(guion.lint(bad)[0])
        (self.base / "guion.md").write_text(raw.replace("[GIRO]", "tension"), encoding="utf-8")
        result = command(sys.executable, "-I", ROOT / "pipeline/lint_es.py", self.base / "guion.md",
                         "--formato", "micro-historia", expected=1)
        self.assertIn("FALLA", result.stdout)
        (self.base / "guion.md").write_text(raw, encoding="utf-8")
        result = command(sys.executable, "-I", ROOT / "pipeline/lint_es.py", self.base / "guion.md",
                         "--formato", "micro-historia")
        self.assertIn("PASA", result.stdout)

    def test_voz_en_off_goes_to_subtitles_and_keeps_the_plan_valid(self):
        self.plan["formato"] = "micro-drama-cine"
        shot = self.plan["planos"][2]
        shot["narracion"] = {"texto": "Nadie contestó.", "inicio": .2, "fin": 1.2}
        save_plan(self.base, self.plan)
        self.assertIn('Narración (voz en off): "Nadie contestó."', (self.base / "guion.md").read_text(encoding="utf-8"))
        self.assertIn("Nadie contestó.", [e["texto"] for e in montar.subtitle_events(self.plan)])

    def test_missing_mediapipe_is_said_before_spending(self):
        studio = SimpleNamespace(slug_dir=lambda slug: self.base, run_script=lambda *a: 0)
        for missing, seen in ("falta mediapipe", True), (None, False):
            out = io.StringIO()
            with patch.object(cli.qa_lipsync, "falta_motor", return_value=missing), contextlib.redirect_stdout(out):
                cli.dispatch(studio, SimpleNamespace(slug="x", command="prueba"))
            self.assertEqual("antes de gastar créditos, falta mediapipe" in out.getvalue(), seen)

    def test_lint_one_point_three_seconds_and_total_25_to_60(self):
        raw = guion.render(self.plan)
        self.assertEqual(guion.lint(raw.replace("| 2 s |", "| 1.3 s |"))[0], [])
        self.assertTrue(any("1,3" in e for e in guion.lint(raw.replace("| 2 s |", "| 1.2 s |"))[0]))
        short = copy.deepcopy(self.plan)
        for shot in short["planos"]:
            shot["duracion"] = 2.4          # 10 planos × 2,4 s = 24 s
        self.assertTrue(any("25–60" in e for e in guion.lint(guion.render(short))[0]))
        for shot in short["planos"]:
            shot["duracion"] = 2.5          # 25 s justos
        self.assertEqual(guion.lint(guion.render(short))[0], [])

    def test_guion_and_plan_cannot_diverge(self):
        self.plan["planos"][0]["accion"] = "Mamá abre la ventana y Luna recoge un lazo."
        with self.assertRaisesRegex(ValueError, "difieren"):
            guion.check_sync(self.base, self.plan)

    def test_invalid_schema_and_nonfinite_values(self):
        for duration in (0, 6, 1.2, float("nan"), float("inf"), True):
            p = copy.deepcopy(self.plan)
            p["planos"][0]["duracion"] = duration
            with self.assertRaises(ValueError):
                common.validate(p, self.bible, self.base)
        for field, value in (("personajes", ["nadie"]), ("lugar", "otro"), ("plano", 8), ("transicion", "fundido")):
            p = copy.deepcopy(self.plan)
            p["planos"][0][field] = value
            with self.assertRaises(ValueError):
                common.validate(p, self.bible, self.base)

    def test_lugar_tipo_camara_angulo_are_mandatory(self):
        for field in ("tipo", "camara", "angulo", "lugar"):
            p = copy.deepcopy(self.plan)
            del p["planos"][2][field]
            with self.assertRaises(ValueError, msg=field):
                common.validate(p, self.bible, self.base)
        for field, value in (("tipo", "panoramica"), ("camara", "La cámara se acerca"), ("angulo", "alto")):
            p = copy.deepcopy(self.plan)
            p["planos"][2][field] = value
            with self.assertRaisesRegex(ValueError, field):
                common.validate(p, self.bible, self.base)

    def test_first_frame_reuse_fails_unless_continuity(self):
        p = copy.deepcopy(self.plan)
        p["planos"][2]["fotograma_inicial"] = "imagenes/01.png"
        with self.assertRaisesRegex(ValueError, "reusa el fotograma inicial"):
            common.validate(p, self.bible, self.base)
        p["planos"][2]["continuidad"] = True
        common.validate(p, self.bible, self.base)

    def test_first_frame_reuse_detected_in_generated_images(self):
        unique_images(self.base, self.plan)
        shots = variedad_ia.normalizar_planos(self.plan)
        self.assertEqual(variedad_ia.check_imagenes(self.base, shots)[0], [])
        shutil.copyfile(self.base / "imagenes/01.png", self.base / "imagenes/05.png")
        errors, _ = variedad_ia.check_imagenes(self.base, shots)
        self.assertTrue(any("byte a byte" in e for e in errors), errors)
        # Misma foto con ruido mínimo: dHash lo ve como casi idéntica.
        image = Image.open(self.base / "imagenes/01.png")
        image.putpixel((3, 3), (1, 2, 3))
        image.save(self.base / "imagenes/05.png")
        errors, _ = variedad_ia.check_imagenes(self.base, shots)
        self.assertTrue(any("gemelo" in e or "parece" in e for e in errors), errors)
        with self.assertRaisesRegex(ValueError, "fotogramas"):
            montar.assemble(self.base, sin_aprobacion=True)

    def test_bible_with_three_places_or_wrong_angle_count_fails(self):
        b = copy.deepcopy(self.bible)
        del b["lugares"]["jardin"]
        p = copy.deepcopy(self.plan)
        for shot in p["planos"]:
            if shot["lugar"] == "jardin":
                shot.update(lugar="cocina", angulo_lugar="cocina_a1")
        with self.assertRaisesRegex(ValueError, "al menos 4 lugares"):
            common.validate(p, b, self.base)
        for count in (1, 4):
            b = copy.deepcopy(self.bible)
            b["lugares"]["cocina"]["angulos"] = [{"id": f"cocina_x{i}", "desc": "ángulo", "referencia": f"referencias/cocina_x{i}.png"}
                                                for i in range(count)]
            with self.assertRaisesRegex(ValueError, "2-3 ángulos"):
                common.validate(self.plan, b, self.base)

    def test_one_place_dominates_or_one_framing_dominates_fails(self):
        p = copy.deepcopy(self.plan)
        for shot in p["planos"][:6]:
            shot.update(lugar="bano", angulo_lugar="bano_a1")
        with self.assertRaisesRegex(ValueError, "ocupa el"):
            common.validate(p, self.bible, self.base)
        p = copy.deepcopy(self.plan)
        for shot in p["planos"]:
            shot["tipo"] = "medio"
        with self.assertRaisesRegex(ValueError, "tipo"):
            common.validate(p, self.bible, self.base)
        p = copy.deepcopy(self.plan)
        for shot in p["planos"]:
            shot["camara"] = "fija"
        with self.assertRaisesRegex(ValueError, "Cámara fija"):
            common.validate(p, self.bible, self.base)

    def test_dialogue_between_two_needs_reverse_shot(self):
        base, plan, bible = self.drama()
        p = copy.deepcopy(plan)
        p["planos"][9]["tipo"] = "medio"
        p["planos"][9]["camara"] = "travelling"
        with self.assertRaisesRegex(ValueError, "contraplano"):
            common.validate(p, bible, base)

    def test_more_than_three_speakers_and_drama_without_dialogue_fail(self):
        base, plan, bible = self.drama()
        p = copy.deepcopy(plan)
        for shot in p["planos"]:
            shot["dialogos"] = []
        with self.assertRaisesRegex(ValueError, "diálogo"):
            common.validate(p, bible, base)

    def test_generation_clock_scene_test_and_clip_names(self):
        p = copy.deepcopy(self.plan)
        p["planos"][1]["recorte_inicio"] = 1
        with self.assertRaisesRegex(ValueError, "recorte_inicio"):
            common.validate(p, self.bible, self.base)
        p = copy.deepcopy(self.plan)
        p["escena_prueba"] = {"generacion": "G1"}
        with self.assertRaisesRegex(ValueError, "escena_prueba"):
            common.validate(p, self.bible, self.base)
        self.assertEqual([g["clip"] for g in common.generations(self.plan)], [f"clips/G{i}.mp4" for i in range(1, 6)])

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_calco_plans_pass_variedad_and_negatives_fail(self):
        for fmt in common.FORMATS:
            path = CALCOS / fmt / "plan_calco.json"
            errors, metrics = variedad_ia.check_plan_calco(path)
            self.assertEqual(errors, [], fmt)
            self.assertGreaterEqual(metrics["lugares"], 4)
            self.assertLessEqual(metrics["pct_lugar_mas_usado"], 40)
            command(sys.executable, "-I", ROOT / "pipeline/ia_video/variedad_ia.py", path)
        plan = common.read_json(CALCOS / "micro-drama-cine/plan_calco.json")
        # Negativo 1: el micro-drama del 16-dic, todo en el mismo lugar y con el mismo fotograma.
        bad = copy.deepcopy(plan)
        for shot in bad["planos"]:
            shot["lugar"] = "comedor"
        bad_path = self.base / "plan_calco.json"
        common.write_json(bad_path, bad)
        errors, _ = variedad_ia.check_plan_calco(bad_path)
        self.assertTrue(any("lugar" in e for e in errors), errors)
        command(sys.executable, "-I", ROOT / "pipeline/ia_video/variedad_ia.py", bad_path, expected=1)
        # Negativo 2: fotograma inicial reusado.
        bad = copy.deepcopy(plan)
        bad["planos"][4]["fotograma_inicial"]["archivo"] = bad["planos"][1]["fotograma_inicial"]["archivo"]
        common.write_json(bad_path, bad)
        self.assertTrue(any("reusa" in e for e in variedad_ia.check_plan_calco(bad_path)[0]))
        # Negativo 3: tres lugares.
        bad = copy.deepcopy(plan)
        bad["lugares"] = bad["lugares"][:3]
        common.write_json(bad_path, bad)
        self.assertTrue(any("3 lugares" in e for e in variedad_ia.check_plan_calco(bad_path)[0]))

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_calco_converts_to_valid_short_with_real_total(self):
        expected = {"micro-historia-3d": 257.5, "micro-drama-cine": 241.5}
        for fmt in common.FORMATS:
            base = desde_calco.convertir(CALCOS / fmt, self.base / f"calco-{fmt}")
            plan, _ = common.load_project(base)
            guion.check_sync(base, plan)
            result = prompts.estimate(base)
            self.assertEqual(result["estado"], "ESTIMADO", result["faltan"])
            self.assertEqual(result["total"], expected[fmt])
            self.assertEqual(result["tarifa_verificada_en"], "2026-12-19")
            self.assertEqual(round(result["piloto_con_referencias"] + result["lote_restante"], 6), result["total"])

    def test_reference_and_voice_paths_stay_local(self):
        for path in ("../fuera.png", "/tmp/fuera.png"):
            b = copy.deepcopy(self.bible)
            b["personajes"]["mama"]["referencia"] = path
            with self.assertRaises(ValueError):
                common.validate(self.plan, b, self.base)
            b = copy.deepcopy(self.bible)
            b["lugares"]["bano"]["angulos"][0]["referencia"] = path
            with self.assertRaises(ValueError):
                common.validate(self.plan, b, self.base)

    def test_dialogue_limits_and_intervals(self):
        p = copy.deepcopy(self.plan)
        p["planos"][0]["dialogos"] = [{"personaje":"mama", "texto":'"Uno. Dos. Tres."', "inicio":.5,"fin":3}]
        with self.assertRaises(ValueError):
            common.validate(p, self.bible, self.base)
        p["planos"][0]["dialogos"][0].update(texto='"Hola."', fin=5)
        with self.assertRaises(ValueError):
            common.validate(p, self.bible, self.base)

    def test_prompts_have_no_word_cap_sixteen_sections_and_multishot(self):
        base, plan, bible = self.drama()
        with patch.dict("os.environ", {"QA_PROMPT_SCRIPT": str(self.base / "no-existe.py")}):
            result = prompts.build(base)
        self.assertEqual(len(result["generaciones"]), 4)
        self.assertEqual(len(result["planos"]), 10)
        sections = ["SCENE CONTEXT", "SHOT JOB", "ACTIVE REFERENCES", "LOCATION MAP", "FIRST FRAME AND SPATIAL BLOCKING", "FORMAT MODE",
                    "OPTICS", "CAMERA", "ACTION TIMING", "PHYSICS", "LIGHTING", "AUDIO", "STYLE", "QUALITY", "POSITIVE CONSTRAINTS"]
        for gen in result["generaciones"]:
            self.assertGreater(len(gen["prompt"].split()), 300, "sin el tope de 120 palabras")
            lines = gen["prompt"].splitlines()
            positions = [lines.index(name) for name in sections]
            self.assertEqual(positions, sorted(positions))
            self.assertEqual(gen["prompt"].count("HARD CUT."), len(gen["planos"]) - 1)
            self.assertEqual(gen["qa_prompt"]["estado"], "NO_DISPONIBLE")
            self.assertIn("director-cinematico", gen["qa_prompt"]["aviso"])
            self.assertTrue((base / gen["prompt_archivo"]).is_file())
        g3 = result["generaciones"][2]
        self.assertEqual(g3["planos"], [5, 6, 7])
        self.assertIn("0.0–3.0s — SHOT 1", g3["prompt"])
        self.assertIn("6.0–9.0s — SHOT 3", g3["prompt"])
        self.assertIn('LINE — @char_leo_v1', g3["prompt"])
        self.assertIn('"Espera, Ana."', g3["prompt"])
        self.assertIn("Early-1990s studio drama", g3["prompt"])            # operador
        self.assertIn("Kodak Portra", g3["prompt"])                         # estilo_prompt
        self.assertIn("@loc_calle_a2_v1", g3["prompt"])                     # ángulo de lugar
        self.assertIn("@prop_caja_v1", g3["prompt"])                        # props
        self.assertEqual(g3["imagen_inicial"], "imagenes/05.png")
        self.assertEqual(g3["guardar_en"], "clips/G3.mp4")
        for shot in result["planos"]:
            self.assertIn("A NEW composition", shot["imagen"]["prompt"])
        # Ya no existe el límite: una descripción larga entra entera.
        bible["personajes"]["ana"]["descripcion_fija"] += " detalle" * 120
        common.write_json(base / "biblia.json", bible)
        long = prompts.build(base, qa=False)
        self.assertIn("detalle detalle", long["generaciones"][0]["prompt"])

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_prompts_read_extras_and_run_qa_prompt_when_installed(self):
        base = desde_calco.convertir(CALCOS / "micro-drama-cine", self.base / "calco-drama")
        result = prompts.build(base, qa=False)
        text = " ".join(g["prompt"] for g in result["generaciones"])
        self.assertIn("@char_SILLAS_Clara_v1", text)
        self.assertIn("@prop_SILLAS_tarta_v1", text)
        self.assertIn("@char_SILLAS_familia_v1", text)                       # extras de la biblia
        self.assertIn("Panaflex", text)                          # operador
        with patch.dict("os.environ", {"QA_PROMPT_SCRIPT": str(self.base / "no-existe.py")}):
            self.assertEqual(prompts.run_qa_prompt(base / "prompts/G1.txt", 7, 1400)["estado"], "NO_DISPONIBLE")
        if prompts.QA_PROMPT.is_file():
            real = prompts.build(base)
            self.assertEqual([g["qa_prompt"]["estado"] for g in real["generaciones"]], ["PASA"] * 5,
                             [g["qa_prompt"].get("salida") for g in real["generaciones"]])

    def test_estimator_unknown_prices_fail_closed(self):
        table = self.base / "vacio.json"
        common.write_json(table, {"imagenes": {}, "videos": {}})
        result = prompts.estimate(self.base, table)
        self.assertEqual(result["estado"], "INCOMPLETO")
        self.assertIsNone(result["total"])
        self.assertTrue(result["faltan"])

    def test_real_prices_give_total_with_date(self):
        table = common.read_json(prompts.PRICES)
        self.assertEqual(table["verificado_en"], "2026-12-19")
        self.assertEqual(table["videos"]["seedance_2_5"]["resoluciones"]["720p"], 7)
        self.assertGreater(table["videos"]["seedance_2_5"]["resoluciones"]["1080p"], 2 * 7)
        result = prompts.estimate(self.base)
        self.assertEqual(result["estado"], "ESTIMADO")
        self.assertIsInstance(result["total"], float)
        self.assertEqual(result["faltan"], [])
        # 5 generaciones: 6+8+6+7+4 s a 7 cr/s; 2 hojas a 1,5; 10 fotogramas y 14 referencias a 0,5 (4 lugares: 2+3+2+2 ángulos + 1 prop).
        self.assertEqual(result["total"], 31 * 7 + 2 * 1.5 + 10 * .5 + (9 + 1) * .5)
        hd = copy.deepcopy(self.plan)
        hd["resolucion_video"] = "1080p"
        save_plan(self.base, hd)
        self.assertEqual(prompts.estimate(self.base)["total"], 31 * 16 + 2 * 1.5 + 10 * .5 + 10 * .5)

    def test_estimator_arithmetic_rounding_and_references(self):
        table = {"fuente":"Tarifa sintética de prueba, no comercial", "verificado_en":"fixture",
                 "imagenes":{"nano-banana":{"creditos_por_imagen":2}, "seedream_5_5": {"creditos_por_hoja": 4}},
                 "videos":{"seedance":{"creditos_por_segundo":3,"minimo_segundos":5,"paso_segundos":2}}}
        prices = self.base / "fixture-precios.json"
        common.write_json(prices, table)
        result = prompts.estimate(self.base, prices)
        # Generaciones 6, 8, 6, 7→8, 4→5 s redondeadas a pasos de 2 s con mínimo 5: 6, 8, 6, 8, 6 = 34 s.
        refs = 2 * 4 + (9 + 1) * 2
        self.assertEqual(result["total"], refs + 10 * 2 + 34 * 3)
        gen2 = next(l for l in result["desglose"] if l.get("generacion") == "G2")
        self.assertTrue(gen2["piloto"])
        for ref in prompts.bible_refs(self.bible).values():
            target = self.base / ref["ficha"]["referencia"]
            target.parent.mkdir(exist_ok=True)
            Image.new("RGB", (8, 8)).save(target)
        self.assertEqual(prompts.estimate(self.base, prices)["total"], 10 * 2 + 34 * 3)

    def test_timeline_fade_and_subtitles_use_same_clock(self):
        plan, _ = fixture(self.base, "micro-drama-cine")
        plan["planos"][6]["transicion"] = "fundido"
        ranges = common.timeline(plan)
        self.assertAlmostEqual(ranges[-1]["fin"], 28.8)
        events = montar.subtitle_events(plan)
        self.assertAlmostEqual(events[1]["inicio"], ranges[5]["inicio"] + .8)
        graph, _ = montar.video_graph(plan)
        self.assertEqual(sum("xfade=" in line for line in graph), 1)
        self.assertIn("duration=0.2:offset=", ";".join(graph))

    def test_subtitle_style_and_tag_safety(self):
        events = [{"inicio":.5,"fin":3.5,"texto":r"Hola {\pos(0,0)}"}]
        montar.write_subtitles(events, self.base)
        ass = (self.base / "subs.ass").read_text(encoding="utf-8")
        self.assertIn("Lato,62,&H00FFFFFF", ass)
        self.assertIn(r"{\pos(540,1300)\blur0.6}", ass)
        self.assertNotIn(r"{\pos(0,0)}", ass)
        self.assertIn("00:00:00,500 --> 00:00:03,500", (self.base / "subs.srt").read_text(encoding="utf-8"))

    def test_drama_subtitles_are_small_white_serif_without_box(self):
        events = [{"inicio":.5,"fin":3.5,"texto":"Perdón por la tardanza."}]
        montar.write_subtitles(events, self.base, "drama")
        style = next(l for l in (self.base / "subs.ass").read_text(encoding="utf-8").splitlines() if l.startswith("Style:"))
        fields = style.split(",")
        self.assertEqual(fields[1], "Source Serif 4")
        self.assertLess(int(fields[2]), 54)
        self.assertEqual(fields[3], "&H00FFFFFF")                     # blanco
        self.assertEqual(fields[15], "1")                              # BorderStyle 1 = contorno, nunca 3 (caja opaca)
        self.assertEqual(fields[16], "0")                              # sin contorno grueso
        self.assertEqual(montar.estilo_de({"formato": "micro-drama-cine"}), "drama")
        self.assertEqual(montar.estilo_de({"formato": "micro-historia-3d"}), "historia")

    def test_storyboard_has_one_vignette_per_shot_from_first_frames(self):
        base, plan, _ = self.drama()
        unique_images(base, plan)
        result = storyboard_ia.build(base)
        self.assertEqual(result["vinetas"], len(plan["planos"]))
        self.assertEqual(result["paginas_pdf"], 1 + math.ceil(len(plan["planos"]) / 6))
        self.assertEqual(result["sin_fotograma"], [])
        self.assertTrue((base / "storyboard.pdf").read_bytes().startswith(b"%PDF"))
        sheet = Image.open(base / "storyboard.jpg")
        self.assertGreater(sheet.height, 480 * 2)
        (base / "imagenes/03.png").unlink()
        self.assertEqual(storyboard_ia.build(base)["sin_fotograma"], [3])

    def test_scene_test_approval_gate_before_batch(self):
        base, plan, _ = self.drama()
        with self.assertRaisesRegex(ValueError, "Sin aprobación"):
            aprobacion.lote(base)
        with self.assertRaisesRegex(ValueError, "Sin aprobación"):
            montar.assemble(base)
        # Aprobar exige storyboard, estimado completo, fotogramas y escena de prueba generada.
        with self.assertRaisesRegex(ValueError, "No se puede aprobar"):
            aprobacion.aprobar(base)
        unique_images(base, plan)
        prompts_result = prompts.build(base, qa=False)
        common.write_json(base / "prompts.json", prompts_result)
        common.write_json(base / "estimado.json", prompts.estimate(base))
        storyboard_ia.build(base)
        with self.assertRaisesRegex(ValueError, "escena de prueba"):
            aprobacion.aprobar(base)
        (base / "clips").mkdir(exist_ok=True)
        (base / "clips/G3.mp4").write_bytes(b"clip de prueba")
        data = aprobacion.aprobar(base)
        self.assertEqual(data["escena_prueba"], "G3")
        self.assertTrue(aprobacion.estado(base)[0])
        pending = aprobacion.lote(base)
        self.assertEqual([g["generacion"] for g in pending["generaciones_pendientes"]], ["G1", "G2", "G4"])
        # Si el plan cambia, la aprobación caduca.
        plan["planos"][0]["emocion"] = "alegria"
        save_plan(base, plan)
        self.assertFalse(aprobacion.estado(base)[0])
        with self.assertRaisesRegex(ValueError, "caducó"):
            aprobacion.lote(base)
        aprobacion.requerir(base, sin_aprobacion=True)
        self.assertTrue((base / ".gates/sin_aprobacion.json").is_file())

    def test_scaffold_refuses_overwrite_and_cli_isolation(self):
        path = self.base / "shorts/historia"
        command(sys.executable, "-I", ROOT / "pipeline/studio.py", "new", "historia", "--format", "micro-drama-cine", cwd=self.base)
        self.assertTrue((path / "guion.md").is_file())
        self.assertFalse((path / "frames").exists())
        command(sys.executable, "-I", ROOT / "pipeline/studio.py", "lint", "historia", cwd=self.base)
        command(sys.executable, "-I", ROOT / "pipeline/studio.py", "prompts", "historia", cwd=self.base)
        result = command(sys.executable, "-I", ROOT / "pipeline/studio.py", "estimar", "historia", cwd=self.base)
        self.assertEqual(json.loads((path / "estimado.json").read_text(encoding="utf-8"))["estado"], "ESTIMADO")
        self.assertIn("ESTIMADO", result.stdout)
        command(sys.executable, "-I", ROOT / "pipeline/studio.py", "voz", "historia", cwd=self.base, expected=1)
        with self.assertRaises(FileExistsError):
            scaffold.create(path, "micro-drama-cine")
        self.assertTrue(current_gate(path, "lint_historia"))
        (path / "guion.md").write_text("cambiado", encoding="utf-8")
        self.assertFalse(current_gate(path, "lint_historia"))

    def test_histogram_detects_character_outlier(self):
        samples = [({"plano":i+1,"personajes":["hero"]}, synthetic(character="red" if i == 3 else "royalblue")) for i in range(8)]
        _, odd, _ = qa.coherence(samples)
        self.assertEqual([s["plano"] for s in odd], [4])
        self.assertGreater(qa.similarity(qa.histogram(synthetic("white")), qa.histogram(synthetic("black"))), .95)

    def test_music_generation_is_deterministic_and_does_not_overwrite(self):
        a = musica.ensure_track(self.base / "a", "humor")
        b = musica.ensure_track(self.base / "b", "humor")
        self.assertEqual(a.read_bytes(), b.read_bytes())
        old_mtime = a.stat().st_mtime_ns
        musica.ensure_track(self.base / "a", "humor")
        self.assertEqual(a.stat().st_mtime_ns, old_mtime)


def synthetic_clips(base, plan, tail=1.0):
    """Un clip por generación: un segmento por plano (blanco en planos impares, negro en pares) y una cola final."""
    (base / "clips").mkdir(exist_ok=True)
    for name, color in (("a", "white"), ("b", "black")):
        synthetic(color).save(base / f"{name}.png")
    for gen in common.generations(plan):
        parts = []
        for shot in gen["planos"]:
            part = base / f"seg-{shot['plano']:02d}.mp4"
            extra = tail if shot is gen["planos"][-1] else 0
            command("ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", base / ("a.png" if shot["plano"] % 2 else "b.png"),
                    "-t", shot["duracion"] + extra, "-r", 30, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", part)
            parts.append(part)
        listing = base / f"{gen['id']}.txt"
        listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
        command("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", listing, "-c", "copy", base / gen["clip"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere ffmpeg y ffprobe")
class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts = ROOT / "_ia_video_validation"
        shutil.rmtree(cls.artifacts, ignore_errors=True)  # sin restos de corridas anteriores (clips NN.mp4 antiguos)
        cls.artifacts.mkdir(exist_ok=True)
        cls.base = cls.artifacts / "synthetic"
        cls.plan, _ = fixture(cls.base)
        # Sin «om» seguido de otra «m»: Tesseract lee «comparte» como «cornparte» y el gate lo toma por texto ajeno.
        cls.plan["titulo_pie"] = "Luna guarda una galleta."
        cls.plan["planos"][4]["transicion"] = "fundido"
        save_plan(cls.base, cls.plan)
        synthetic_clips(cls.base, cls.plan)
        cls.output = montar.assemble(cls.base, music_directory=cls.artifacts / "music", sin_aprobacion=True)
        cls.video = Path(cls.output["salida"])

    def test_full_assembly_and_gate_with_fade_and_text(self):
        result = qa.check_video(self.video)
        common.write_json(self.base / "qa_historia.json", result)
        self.assertTrue(result["passed"], result["reasons"] + [c for c in result["checks"] if not c["passed"]])
        self.assertAlmostEqual(self.output["duracion"], 28.8)
        self.assertEqual(len(result["cortes"]), 9)
        # El fundido mezcla los dos fondos durante seis cuadros; un corte seco no lo hace.
        start = sum(s["duracion"] for s in self.plan["planos"][:4])
        before = qa.frame(self.video, start - .3).getpixel((10, 100))[0]
        middle = qa.frame(self.video, start - .1).getpixel((10, 100))[0]
        after = qa.frame(self.video, start + .1).getpixel((10, 100))[0]
        self.assertLess(before, middle)
        self.assertLess(middle, after)
        info = common.probe(self.video)
        self.assertTrue(any(s["codec_name"] == "aac" for s in info["streams"]))

    def test_shots_of_one_generation_trim_the_shared_clip(self):
        self.assertTrue((self.base / "clips/G2.mp4").is_file())
        self.assertFalse((self.base / "clips/03.mp4").exists(), "un plano suelto usaría NN.mp4; aquí todos van por generación")
        starts = [s["recorte_inicio"] for s in self.plan["planos"] if s["generacion"] == "G2"]
        self.assertEqual(starts, [0, 3.0, 5.0])

    def test_assembly_refuses_without_approval_and_logs_the_override(self):
        base = self.artifacts / "sin-aprobar"
        shutil.rmtree(base, ignore_errors=True)
        plan, _ = fixture(base)
        synthetic_clips(base, plan)
        with self.assertRaisesRegex(ValueError, "Sin aprobación"):
            montar.assemble(base, music_directory=self.artifacts / "music")
        self.assertFalse((base / ".gates/sin_aprobacion.json").exists())
        montar.assemble(base, music_directory=self.artifacts / "music", sin_aprobacion=True)
        self.assertTrue((base / ".gates/sin_aprobacion.json").is_file())

    def test_realistic_format_optional_voice_and_ducking(self):
        base = self.artifacts / "drama"
        shutil.rmtree(base, ignore_errors=True)
        plan, _ = fixture(base, "micro-drama-cine")
        (base / "voces").mkdir(exist_ok=True)
        for i in (1, 3):
            path = base / "voces" / f"{i:02d}.wav"
            tone(path, plan["planos"][i-1]["duracion"])
            plan["planos"][i-1]["voz"] = f"voces/{i:02d}.wav"
        save_plan(base, plan)
        synthetic_clips(base, plan)
        result = montar.assemble(base, music_directory=self.artifacts / "music", sin_aprobacion=True)
        self.assertTrue(any("sin voz local" in w for w in result["avisos"]))
        gate = qa.check_video(Path(result["salida"]))
        common.write_json(base / "qa_historia.json", gate)
        self.assertTrue(gate["passed"], [c for c in gate["checks"] if not c["passed"]])
        # Comprueba voz presente: mezcla durante el tono y fuera de él tienen energía distinta.
        with wave.open(str(base / "mix.wav"), "rb") as wav:
            self.assertEqual(wav.getframerate(), 48000)
            self.assertEqual(wav.getnchannels(), 2)
            pcm = array("h", wav.readframes(wav.getnframes()))
            if sys.byteorder != "little":
                pcm.byteswap()
        def music_amplitude(start):
            # Proyección sobre la fundamental de la cama, separada del tono de voz (330 Hz).
            values = pcm[round(start * 48000) * 2:round((start + .5) * 48000) * 2:2]
            real = sum(v * math.cos(2 * math.pi * 174.61 * i / 48000) for i, v in enumerate(values))
            imag = sum(v * math.sin(2 * math.pi * 174.61 * i / 48000) for i, v in enumerate(values))
            return math.hypot(real, imag) / len(values)
        self.assertLess(music_amplitude(2), music_amplitude(5) * .8, "La música debe bajar bajo la voz")

    def test_too_short_clip_rejected_before_assembly(self):
        base = self.artifacts / "short-clip"
        shutil.rmtree(base, ignore_errors=True)
        plan, _ = fixture(base)
        (base / "clips").mkdir()
        synthetic(("white")).save(base / "a.png")
        command("ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", base / "a.png", "-t", 2, "-r", 30, "-c:v", "libx264",
                "-preset", "ultrafast", "-pix_fmt", "yuv420p", base / "clips/G1.mp4")
        with self.assertRaisesRegex(ValueError, "demasiado corto"):
            montar.assemble(base, sin_aprobacion=True)

    def test_negative_uncut_silent_video_fails_with_exit_one(self):
        negative = self.base / "negative.mp4"
        command("ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", self.base / "a.png", "-t", 32,
                "-vf", "scale=1080:1920", "-r", 30, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", negative)
        p = command(sys.executable, "-I", ROOT / "pipeline/ia_video/qa_historia.py", negative, "--json", expected=1)
        result = json.loads(p.stdout)
        common.write_json(self.base / "negative.qa.json", result)
        failed = {c["check"] for c in result["checks"] if not c["passed"]}
        self.assertTrue({"planos_detectados", "plano_maximo", "audio_lufs"} <= failed)

    def test_ocr_absent_is_explicit_and_missing_video_json_fails(self):
        with patch.object(qa.shutil, "which", return_value=None):
            result = qa.check_video(self.video)
        self.assertTrue(result["passed"], result["reasons"])
        self.assertTrue(any("OMITIDO" in w for w in result["avisos"]))
        p = command(sys.executable, "-I", ROOT / "pipeline/ia_video/qa_historia.py", self.base / "missing.mp4", "--json", expected=1)
        self.assertEqual(json.loads(p.stdout)["status"], "FALLA")

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract no instalado")
    def test_ocr_known_subtitles_and_foreign_text_in_same_band(self):
        image = Image.new("RGB", (1080, 1920), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(str(montar.FONT), 64)
        draw.text((140, 1250), "Hola MARCAEXTERNA", fill="black", font=font)
        hits = qa.foreign_text(image, 1, [{"inicio":0,"fin":2,"texto":"Hola"}])
        self.assertTrue(any("MARCA" in hit["texto"] for hit in hits), hits)
        self.assertFalse(any(hit["texto"] == "Hola" for hit in hits))
        self.assertTrue(any(hit["texto"] == "Hola" for hit in qa.foreign_text(image, 3, [])))

    def test_original_reference_reels_report_real_limits(self):
        # Son miniaturas de historias distintas con texto ajeno: no se maquilla un PASA completo.
        for fmt in common.FORMATS:
            refs = ROOT / "_calco_ref" / fmt
            if not list(refs.glob("ref_*.jpg")):
                self.skipTest("No hay referencias JPG locales")
            base = self.artifacts / fmt
            fixture(base, fmt)
            music = musica.ensure_track(self.artifacts / "music", "calma")
            video = base / "references.mp4"
            command("ffmpeg", "-v", "error", "-y", "-framerate", "1/4", "-start_number", 1,
                    "-i", refs / "ref_%02d.jpg", "-stream_loop", "-1", "-i", music,
                    "-vf", "scale=1080:1920,setsar=1", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-t", 32, "-r", 30, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", 48000, video)
            result = qa.check_video(video)
            common.write_json(base / "references.qa.json", result)
            self.assertFalse(result["passed"], "Las miniaturas ajenas no son una historia coherente")
            checks = {c["check"]: c for c in result["checks"]}
            self.assertTrue(checks["duracion"]["passed"])
            self.assertTrue(checks["audio_lufs"]["passed"])
            self.assertTrue(checks["resolucion_fps"]["passed"])


if __name__ == "__main__":
    unittest.main()
