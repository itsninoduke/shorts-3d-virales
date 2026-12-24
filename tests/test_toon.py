"""Pruebas W22 (cartoon): lógica pura de pipeline/toon; sin Blender, red ni créditos."""
import json
import random
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))
from PIL import Image, ImageDraw
from pipeline.toon import (actuacion, decales, director, gates, gradacion, lugares, luz, personaje, ritmo, sonido,
                           subs, tiers)
from pipeline import registro


def palabras(texto, paso=0.3):
    out = []
    for i, w in enumerate(texto.split()):
        out.append({"w": w, "s": round(i * paso, 3), "e": round(i * paso + paso * .9, 3), "f0": int(i * paso * 30) + 1,
                    "f1": int((i * paso + paso * .9) * 30) + 1})
    return out


TEXTO = ("Si cuelgas un espejo junto a una curva cerrada los coches pasarán directo sin frenar. Pero el pueblo lo usa para "
         "peinarse bien. Entonces el sheriff llega en su patrulla y también se peina. Verás, se llama compensación del riesgo "
         "y los pies se olvidan del freno enseguida")


def tablero(n=None):
    return {"semilla": 7, "lugar": "arbol/mediodia_postal", "reparto": {"gruero": {"base": "capataz"}, "sheriff": {"base": "alguacil"}},
            "beats": [
                {"en": "Si cuelgas", "receta": "presentacion", "quien": ["gruero"], "clave": "cuelgas", "gag": True, "muestra": "espejo", "pos": {"gruero": [3, -1]}},
                {"en": "los coches", "receta": "impacto", "quien": ["gruero"], "clave": "directo", "gag": True, "muestra": "choque", "efecto": "humo", "vehiculo": {"tipo": "suv"}},
                {"en": "Pero el", "receta": "detalle", "quien": [], "muestra": "peine", "gag": True},
                {"en": "Entonces el", "receta": "conducir", "quien": ["sheriff"], "lugar": "pueblo/mediodia_postal", "muestra": "patrulla", "gag": True},
                {"en": "Verás se", "receta": "pivote", "quien": ["sheriff"], "clave": "compensación", "muestra": "freno", "gag": True, "cita": False}]}


class Tiers(unittest.TestCase):
    def test_tabla_de_la_especificacion(self):
        t = tiers.TIERS
        self.assertEqual((t["best"]["muestras"], t["best"]["umbral"], t["best"]["pct"]), (48, 0.03, 100))
        self.assertEqual(t["balanced"]["rebotes"], {"max": 4, "dif": 2, "glos": 2, "trans": 3, "transp": 24})
        self.assertEqual((t["stills"]["pct"], t["stills"]["muestras"]), (30, 16))
        self.assertEqual(tiers.OBTURADOR, 0.22)
        self.assertEqual(tiers.obturador("stills"), 0.0)
        self.assertEqual(tiers.resolucion("balanced"), (1080, 1920))
        self.assertEqual(tiers.resolucion("stills"), (432, 768))
        self.assertEqual(tiers.elegir_tier(16), "best")
        self.assertEqual(tiers.elegir_tier(12), "balanced")
        self.assertEqual(tiers.elegir_tier(8), "fast")

    def test_formato_cartoon_usa_cycles_y_subs_de_la_casa(self):
        f = registro.get_format("cartoon")
        self.assertEqual(f["engine"], "CYCLES")
        self.assertEqual((f["subs"]["size_px_1080"], f["subs"]["outline_px_1080"]), (73, 7))
        self.assertAlmostEqual(f["subs"]["anchor_y"], 1376 / 1920)
        self.assertEqual(f["subs"]["font_file"], "Archivo-Black-400.ttf")
        self.assertEqual(f["plan"]["median_s"]["max"], 3.0)


class Luz(unittest.TestCase):
    def test_veinte_recetas_validas(self):
        self.assertEqual(len(luz.RECETAS), 20)
        self.assertEqual(luz.validar_recetas(), [])
        for r in luz.RECETAS:
            rr = luz.receta(r)
            self.assertAlmostEqual(rr["fill"]["energia"], rr["key"]["energia"] * 0.25)

    def test_bandas_y_paradas(self):
        self.assertEqual(luz.BANDAS["dia"], (102, 139))
        self.assertEqual(luz.BANDAS["neon"], (42, 60))
        self.assertEqual(luz.banda("noche_luna"), (58, 69))
        self.assertEqual(luz.paradas(120, "dia"), 0.0)
        self.assertGreater(luz.paradas(70, "dia"), 1.0)
        self.assertEqual(luz.veredicto(80, "dia"), "FALLA")  # > 10 % bajo 102
        self.assertEqual(luz.veredicto(95, "dia"), "AVISO")
        self.assertEqual(luz.veredicto(120, "dia"), "PASA")
        self.assertAlmostEqual(luz.suelo_cara(-2), 2.0)
        self.assertTrue(luz.necesita_rerender(0.0, 0.2))
        self.assertFalse(luz.necesita_rerender(0.0, 0.1))

    def test_palabra_de_tiempo(self):
        self.assertEqual(luz.luz_por_palabra("esa noche el sheriff salió".split()), "noche_luna")
        self.assertIsNone(luz.luz_por_palabra("segundos después el sheriff salió".split()))
        self.assertIsNone(luz.luz_por_palabra("el sheriff salió de la oficina rápido noche".split()))  # fuera de las 7 primeras
        with self.assertRaises(ValueError):
            luz.cambio_luz_en_plano("dia", "noche", 20, "atardecer")


class Subtitulos(unittest.TestCase):
    def test_cifras(self):
        p = subs.perfil(1080)
        self.assertEqual((p["tamano"], p["contorno"], p["sombra"]), (73, 7, (2, 3)))
        self.assertEqual(subs.perfil(1440)["tamano"], 97)
        self.assertAlmostEqual(subs.BASE_Y, 0.7167, places=3)
        self.assertEqual(subs.FONT.name, "Archivo-Black-400.ttf")
        self.assertTrue(subs.FONT.exists())

    def test_trozos(self):
        w = palabras("Si cuelgas un espejo, los coches pasarán directo junto al espejo. Mira la ruta")
        tr = subs.trozos(w)
        self.assertEqual(subs.validar(tr), [])
        self.assertTrue(all(len(t["texto"].split()) <= 3 for t in tr))
        for t in tr:  # nunca cruzan coma ni punto
            self.assertFalse(any(c in t["texto"][:-1] for c in ".,"))
        self.assertTrue(any(t["texto"].endswith("espejo,") for t in tr))
        self.assertTrue(all(sum(c.isalpha() for c in t["texto"]) <= 15 for t in tr))
        self.assertIn("Si cuelgas", [t["texto"] for t in tr])

    def test_capa_baseline_y_contorno(self):
        im = subs.capa((1080, 1920), "Frena ya")
        bb = im.getchannel("A").getbbox()
        self.assertTrue(1300 < bb[1] and bb[3] < 1420)
        self.assertGreaterEqual(bb[3], 1376)  # la base cae en 1376 (71,7 %)
        px = im.load()
        blanco = sum(1 for x in range(0, 1080, 3) for y in range(bb[1], bb[3], 3) if px[x, y][:3] == (255, 255, 255) and px[x, y][3] > 250)
        negro = sum(1 for x in range(0, 1080, 3) for y in range(bb[1], bb[3], 3) if px[x, y][:3] == (0, 0, 0) and px[x, y][3] > 250)
        self.assertGreater(blanco, 0)
        self.assertGreater(negro, blanco * 0.3)
        self.assertTrue(subs.cabeza_en_zona(0.7))
        self.assertFalse(subs.cabeza_en_zona(0.5))


class Actuacion(unittest.TestCase):
    def test_ventanas_de_movimientos(self):
        self.assertEqual(len(actuacion.MOVIMIENTOS), 13)
        v = actuacion.ventanas("lanzar", 100)
        c = {x["fase"]: x["c"] for x in v["claves"]}
        self.assertEqual((c["anticipacion"], c["clave"], c["sobrepaso"], c["asentado"]), (92, 100, 103, 112))
        self.assertEqual(actuacion.ventanas("golpe_herramienta", 50)["claves"][0]["c"], 38)

    def test_pose_beat_cara_giro(self):
        s = actuacion.cambio_pose(100)
        self.assertEqual(s["c1"], 100)
        self.assertTrue(8 <= s["c1"] - s["c0"] <= 10)
        self.assertEqual(actuacion.cambio_pose(100, golpe_seco=True)["tipo"], "seco")
        b = actuacion.cuadro_beat(60, random.Random(1))
        self.assertTrue(2 <= 60 - b["beat"] <= 4)
        self.assertEqual(b["beat"] - b["cara"], 2)
        g = actuacion.giro_cabeza(100, 1.0, tamano=0.2)
        self.assertEqual((g["c1"] - g["c0"], g["cuerpo"], g["grados"]), (5, 0.35, 34.0))
        self.assertFalse(actuacion.giro_cabeza(100, 1.0, tamano=0.1)["legible"])
        with self.assertRaises(ValueError):
            actuacion.giro_cabeza(100, 2.0)

    def test_parpadeo_respiracion_labios(self):
        p = actuacion.parpadeos(600)
        self.assertTrue(len(p) >= 5)
        self.assertEqual(p[0]["formas"], ["medio", "cerrado", "cerrado", "medio"])
        self.assertTrue(all(2.0 <= (b["c"] - a["c"]) / 30 <= 3.5 for a, b in zip(p, p[1:])))
        self.assertEqual(actuacion.parpadeos(600, expresion="susto"), [])
        self.assertTrue(actuacion.respiracion(90)["en_dos"])
        lab = actuacion.labios([{"w": "hola", "s": 1.0, "e": 1.4, "f0": 31, "f1": 43}, {"w": "mamá", "s": 2.0, "e": 2.4, "f0": 61, "f1": 73}])
        self.assertEqual(lab[0]["c"], 30)  # 1 cuadro antes del sonido
        self.assertTrue(any(x["boca"] == "cerrada" for x in lab))  # pausa > 0,22 s
        self.assertEqual(actuacion.fonema("foca"), "dientes")
        self.assertEqual(actuacion.aire_citado(5.0, 6.0), (4.7, 6.3))
        self.assertEqual(actuacion.cambios_cara_validos([(0, "a"), (30, "b")]) != [], True)


class Director(unittest.TestCase):
    def setUp(self):
        self.w = palabras(TEXTO)
        self.plan = director.construir(tablero(), self.w, "t")

    def test_planos_cubren_y_encadenan(self):
        ck = director.check(self.plan)
        self.assertEqual(ck["errores"], [], ck)
        ps = self.plan["planos"]
        self.assertEqual(ps[0]["a"], 1)
        self.assertGreaterEqual(ps[-1]["b"], self.w[-1]["f1"])
        for p, q in zip(ps, ps[1:]):
            n = q["entrada"]["fundido"]
            self.assertEqual(q["a"], p["b"] - n + 1 if n else p["b"] + 1)

    def test_corte_en_primera_palabra_de_la_frase(self):
        ps = self.plan["planos"]
        idx = [i for i, w in enumerate(self.w) if w["w"] == "Pero"][0]
        # el plano 3 (Pero el) arranca (sin fundido seco) en el cuadro de «Pero» ± medio fundido
        self.assertLessEqual(abs(ps[2]["a"] - self.w[idx]["f0"]), 6)

    def test_semilla_determinista(self):
        otra = director.construir(tablero(), self.w, "t")
        self.assertEqual(json.dumps(self.plan, sort_keys=True), json.dumps(otra, sort_keys=True))

    def test_presentacion_ancha_y_escalera(self):
        ps = self.plan["planos"]
        self.assertEqual(ps[0]["camara"]["clase"], "ancho")
        self.assertLessEqual(ps[0]["camara"]["tamano"], 0.09)
        self.assertEqual(director.ESCALERA["extra_cerrado"], (0.40, 50, 3.5, 0.38, 6))
        self.assertEqual(director.ESCALERA["medio"], (0.15, 35, 5.6, 0.42, 15))
        self.assertTrue(ps[3]["presentacion"])  # pueblo = lugar nuevo
        self.assertLessEqual(ps[3]["camara"]["tamano"], 0.09)

    def test_camara_dos_velocidades_y_posa_en_la_clave(self):
        p = self.plan["planos"][1]
        m = p["camara"]["mover"]
        self.assertEqual(m["nombre"], "empuje_grande")
        self.assertEqual(m["c1"], p["hit"])
        self.assertLessEqual(m["c1"] - m["c0"], 22)
        self.assertTrue(1.02 <= p["camara"]["deriva"] <= 1.04)
        self.assertIsNone([x for x in self.plan["planos"] if x["receta"] == "decir"][0]["camara"]["mover"] if any(x["receta"] == "decir" for x in self.plan["planos"]) else None)

    def test_fundidos_por_conector_y_lugar(self):
        e = self.plan["planos"]
        self.assertEqual(e[3]["entrada"]["fundido"], 8)   # lugar nuevo (Entonces + pueblo)
        self.assertEqual(e[4]["entrada"]["fundido"], 10)  # pivote
        self.assertEqual(e[1]["entrada"]["fundido"], 0)   # impacto = corte seco

    def test_recetas_y_errores(self):
        self.assertGreaterEqual(len(director.RECETAS), 28)
        t = tablero()
        t["beats"][0]["receta"] = "inventada"
        with self.assertRaises(ValueError):
            director.construir(t, self.w)
        t = tablero()
        t["beats"][1]["en"] = "no existe esta frase"
        with self.assertRaises(ValueError):
            director.construir(t, self.w)

    def test_viaje_limites(self):
        t = tablero()
        t["beats"][0]["receta"] = "viaje"
        t["beats"][0]["paradas"] = [{"tamano": .05}]
        with self.assertRaises(ValueError):
            director.construir(t, self.w)

    def test_encuadre_largo_recibe_segundo_encuadre(self):
        w = palabras(TEXTO, paso=0.6)
        plan = director.construir(tablero(), w)
        self.assertTrue(any(p["encuadres_extra"] for p in plan["planos"]))


def plan_bueno(duracion_s=60):
    """Plan sintético que cumple la barra (para probar que el gate PASA)."""
    cuadros = duracion_s * 30
    n = 28
    ps, a = [], 1
    lugares_ = [("huerto", "a"), ("huerto", "b"), ("casa", "a"), ("casa", "b"), ("granero", "a")]
    luces = ["mediodia_postal", "atardecer_dorado", "noche_luna"]
    vistos = set()
    for i in range(n):
        b = min(cuadros, a + cuadros // n - 1)
        lug, rin = lugares_[(i // 2) % len(lugares_)]
        nuevo = lug not in vistos
        vistos.add(lug)
        luzid = luces[(i // 8) % 3]
        pres = nuevo
        ps.append({"id": f"S{i + 1:02d}", "a": a, "b": b, "receta": "presentacion" if pres else ("detalle" if i % 6 == 5 else "caminar"),
                   "set": {"lugar": lug, "rincon": rin, "luz": luzid, "receta_luz": luzid, "vista_nueva": i % 2 == 0 or pres},
                   "actores": [] if pres or i % 6 == 5 else [{"id": "gruero", "beats": []}],
                   "camara": {"clase": "ancho", "tamano": 0.055 if pres or i % 3 == 0 else 0.15, "giro": 22 * (-1) ** i,
                              "mover": {"nombre": "empuje"} if i % 9 else None, "viaje": i in (7, 20), "paradas": [1, 2, 3] if i in (7, 20) else []},
                   "entrada": {"fundido": 0}, "accion_real": i % 5 != 4, "gag": i % 5 != 0, "muestra": "x", "encuadres_extra": [{}] if i % 2 else [],
                   "primer_plano_objeto": i % 6 == 5, "desplaza_m": 1.0, "efectos": [], "sfx": [],
                   "cambio_luz": {"por_palabra": True}})
        a = b + 1
    ps[-1]["b"] = cuadros
    return {"fps": 30, "cuadros": cuadros, "planos": ps, "reparto": {"gruero": {}}}


class Ritmo(unittest.TestCase):
    def test_plan_bueno_pasa(self):
        r = ritmo.gate_plan(plan_bueno())
        self.assertTrue(r["pasa"], r["fallos"])
        self.assertGreaterEqual(r["metricas"]["imagenes_min"], 26)

    def test_falla_en_cada_regla(self):
        p = plan_bueno()
        for q in p["planos"]:
            q["camara"]["mover"] = None
            q["camara"]["viaje"] = False
        r = ritmo.gate_plan(p)
        self.assertTrue(any("fija" in x for x in r["fallos"]))
        self.assertTrue(any("viajero" in x for x in r["fallos"]))
        p = plan_bueno()
        p["planos"][3]["set"]["lugar"] = "carretera"
        self.assertTrue(any("stock" in x for x in ritmo.gate_plan(p)["fallos"]))
        p = plan_bueno()
        p["planos"][0]["camara"]["tamano"] = 0.2
        p["planos"][0]["actores"] = [{"id": "gruero", "beats": []}]
        self.assertTrue(any("presenta" in x for x in ritmo.gate_plan(p)["fallos"]))
        p = plan_bueno()
        p["reparto"] = {"gruero": {"nombre": "Paco"}}
        p["planos"][5]["cartel"] = "Taller de Paco"
        p["planos"][6]["cartel"] = "x"
        p["planos"][8]["cartel"] = "y"
        fallos = ritmo.gate_plan(p)["fallos"]
        self.assertTrue(any("carteles" in x for x in fallos) or any("nombra" in x for x in fallos))
        p = plan_bueno()
        p["planos"][2]["b"] = p["planos"][2]["a"] + 5 * 30
        p["planos"][2]["encuadres_extra"] = []
        self.assertTrue(any("encuadre dura" in x for x in ritmo.gate_plan(p)["fallos"]))

    def test_cifras_de_la_barra(self):
        self.assertEqual(ritmo.BARRA["imagenes_min"], (26, 38))
        self.assertEqual(ritmo.BARRA["montajes_luz_min"], (8, 9))
        self.assertEqual(ritmo.VISTA_MAX_PCT, 40)
        self.assertEqual(ritmo.ENCUADRE_MAX_S, 4.0)

    def test_plan_del_director_se_mide(self):
        m = ritmo.medir(director.construir(tablero(), palabras(TEXTO), "t"))
        self.assertGreater(m["planos"], 3)
        self.assertIn("golpes_encuadre_s", m)


class Sonido(unittest.TestCase):
    def test_niveles_pan_distancia(self):
        self.assertEqual(sonido.pan(0.0), -0.3)
        self.assertEqual(sonido.pan(1.0), 0.3)
        self.assertEqual(sonido.pan(fuera=True, lado=-1), -0.5)
        l, r = sonido.ganancias_pan(0.0)
        self.assertAlmostEqual(l * l + r * r, 1.0)
        self.assertEqual(sonido.distancia(1)[0], 2)
        self.assertEqual(sonido.distancia(5)[1:], (-4.5, 7000))
        self.assertEqual(sonido.distancia(20)[1:], (-10.5, 5000))
        self.assertEqual(sonido.nivel_efecto(-3, "explosion"), 0.0)
        self.assertEqual(sonido.nivel_efecto(0, "whoosh"), -5)
        self.assertEqual(sonido.MUSICA_DB, -18.0)
        self.assertEqual((sonido.MASTER_LUFS, sonido.MASTER_TP), (-15.0, -1.0))
        self.assertEqual(sonido.baja_por_voz(True, 3.0, False, "foley"), 3.0)
        self.assertEqual(sonido.baja_por_voz(True, -1.0, False, "foley"), 5.0)
        self.assertEqual(sonido.baja_por_voz(True, 3.0, True, "impacto"), 0.0)
        self.assertEqual(sonido.rescate_telefono(10), 4.0)

    def test_plan_sin_ducking_y_efectos_en_su_cuadro(self):
        plan = director.construir(tablero(), palabras(TEXTO), "t")
        s = sonido.plan_sonido(plan)
        self.assertFalse(s["ducking"])
        self.assertEqual(s["musica_db"], -18.0)
        self.assertEqual(s["amb_lu"], -14.0)
        self.assertTrue(s["efectos"])
        golpes = [e for e in s["efectos"] if e["categoria"] == "impacto"]
        self.assertTrue(golpes)
        p2 = plan["planos"][1]
        self.assertTrue(any(e["c"] == p2["hit"] for e in s["efectos"]))
        self.assertTrue(1 <= sum(e["heroe"] for e in s["efectos"]) <= 3)
        self.assertTrue(all("riser" not in e["nombre"] and "boing" not in e["nombre"] for e in s["efectos"]))
        self.assertGreaterEqual(len(s["ambiente"]), 2)  # un ambiente por lugar
        errs = sonido.validar(s, plan["cuadros"] / 30)
        self.assertTrue(any("efectos/min" in e or "héroe" in e for e in errs) or errs == [])
        s["ducking"] = True
        self.assertTrue(any("ducking" in e for e in sonido.validar(s, 60)))

    def test_qa_audio(self):
        self.assertTrue(sonido.qa_audio(1.0, [12] * 90 + [5] * 10)["pasa"])
        self.assertFalse(sonido.qa_audio(2.0, [12] * 100)["pasa"])
        self.assertFalse(sonido.qa_audio(1.0, [12] * 50 + [5] * 50)["pasa"])


class Lugares(unittest.TestCase):
    def lugar(self):
        l = lugares.lugar_minimo("huerto del tío")
        l.update({"paleta": ["#5fa03c", "#6d4a32", "#e8c030", "#2f86e0"], "protagonista": "el espantapájaros",
                  "luces": ["mediodia_postal", "atardecer_dorado"], "capas": {"delante": "hierba", "medio": "camino", "fondo": "granero"},
                  "rincones": [{"nombre": "puerta", "pos": [0, 0, 0]}, {"nombre": "pozo", "pos": [4, 0, 0]}, {"nombre": "era", "pos": [0, 5, 0]}],
                  "hierba": {"m2": 25}})
        return l

    def test_lugar_valido_y_errores(self):
        l = self.lugar()
        self.assertEqual(lugares.validar(l), [])
        l["rincones"][1]["pos"] = [1, 0, 0]
        self.assertTrue(any("2.5" in e for e in lugares.validar(l)))
        l = self.lugar()
        l["luces"] = ["mediodia_postal"]
        self.assertTrue(any("2+ luces" in e for e in lugares.validar(l)))
        l = self.lugar()
        l["nombre"] = "carretera"
        self.assertTrue(any("stock" in e for e in lugares.validar(l)))
        l = self.lugar()
        l["hierba"] = {"m2": 5}
        self.assertTrue(any("hierba" in e for e in lugares.validar(l)))
        l = self.lugar()
        l["hierba"] = {"m2": 25, "tinta": True}
        self.assertTrue(any("tinta" in e for e in lugares.validar(l)))

    def test_vista_previa_4_camaras_y_look_viejo(self):
        l = self.lugar()
        self.assertEqual(len(lugares.camaras_vista_previa(l)), 4)
        self.assertEqual(lugares.PRESENTACION, {"giro": -38, "inclinacion": 22, "tamano": 0.03})
        with tempfile.TemporaryDirectory() as t:
            c, j = Path(t) / "construir.py", Path(t) / "look.jpg"
            c.write_text("x", encoding="utf-8")
            self.assertTrue(any("sin vista previa" in e for e in lugares.validar(l, c, j)))
            j.write_text("x", encoding="utf-8")
            import os
            os.utime(j, (1, 1))
            self.assertTrue(any("más viejo" in e for e in lugares.validar(l, c, j)))
        self.assertEqual(lugares.lugares_necesarios(60), (2, 4))
        self.assertEqual(lugares.lugares_necesarios(30), (1, 2))


class Personaje(unittest.TestCase):
    def test_reparto_y_vestuario(self):
        self.assertEqual(len(personaje.REPARTO), 8)
        self.assertEqual(len(personaje.POSES), 28)
        self.assertEqual(sum(len(v) for v in personaje.EXPRESIONES.values()), 21)
        self.assertEqual(len(personaje.PEINADOS), 7)
        self.assertEqual(len(personaje.TAMANOS), 6)
        v = personaje.vestir("capataz", sombrero="chistera", tamano="nino", peinado="rizado")
        self.assertEqual(v["escala"], 0.6)
        with self.assertRaises(ValueError):
            personaje.vestir("capataz", sombrero="fez")

    def test_contorno_desigual(self):
        self.assertTrue(personaje.contorno_valido(7.0, 2.6, 7.0, 100))
        self.assertFalse(personaje.contorno_valido(4.5, 4.5, 4.5, 100))  # uniforme: no es el look
        self.assertGreater(personaje.contorno("grueso", 100), personaje.contorno("fino", 100) * 1.8)
        self.assertEqual(personaje.TINTA["base_pct"], 4.5)
        self.assertEqual(personaje.brillo_figura(0.9), 0.72)
        self.assertEqual(personaje.brillo_figura(0.3), 0.62)
        self.assertTrue(personaje.validar_figura({"brillo": 0.9}))
        self.assertEqual(personaje.CALCOMANIA_PX, 3200)

    def test_calcomanias(self):
        self.assertEqual(len(decales.NOMBRES), 21)
        a = decales.atlas(64)
        self.assertEqual(a.size, (64 * 7, 64 * 3))
        self.assertTrue(a.getchannel("A").getbbox())
        u0, v0, u1, v1 = decales.celda_uv(decales.NOMBRES[0])
        self.assertAlmostEqual(u1 - u0, 1 / 7)

    def test_nada_de_sus_assets(self):
        nombres = " ".join(personaje.REPARTO) + " ".join(personaje.EXPRESIONES["calidas"])
        for prohibido in ("sheriff_" + "om" + "i", "mr_" + "om" + "i"):   # nombres ajenos, partidos a propósito
            self.assertNotIn(prohibido, nombres)


class Gates(unittest.TestCase):
    def img(self, d, nombre, gris=120, ruido=True, seed=0):
        rng = random.Random(seed)
        im = Image.new("L", (216, 384), gris)
        dr = ImageDraw.Draw(im)
        if ruido:
            for _ in range(500):
                x, y = rng.randrange(216), rng.randrange(384)
                dr.rectangle([x, y, x + rng.randrange(2, 20), y + rng.randrange(2, 20)], fill=rng.randrange(256))
        im.convert("RGB").save(d / nombre)

    def planos(self, n=3):
        return [{"id": f"S{i + 1:02d}", "set": {"luz": "dia", "receta_luz": "mediodia_postal"}, "actores": [{"id": "a"}],
                 "camara": {"tamano": 0.15}} for i in range(n)]

    @unittest.skipUnless(find_spec("scipy"), "scipy solo hace falta aquí")
    def test_stills_pasan_y_fallan(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for i in range(3):
                self.img(d, f"shot_{i + 1:02d}.png", seed=i)
            r = gates.gate_stills(self.planos(), d)
            self.assertFalse(any("banda" in f for f in r["fallos"]), r["fallos"])
            self.img(d, "shot_01.png", gris=30, ruido=False)
            r = gates.gate_stills(self.planos(), d)
            self.assertTrue(any("S01" in f and ("banda" in f or "área muerta" in f) for f in r["fallos"]), r["fallos"])
            (d / "shot_03.png").unlink()
            self.assertTrue(any("falta el still" in f for f in gates.gate_stills(self.planos(), d)["fallos"]))

    def test_variedad_detecta_pares_iguales(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for i in range(4):
                self.img(d, f"{i}.png", seed=1)  # 4 imágenes idénticas
            v = gates.variedad([d / f"{i}.png" for i in range(4)])
            self.assertTrue(v["falla"])

    def test_piso_y_estimado(self):
        self.assertEqual(gates.piso_trabajo_min(60), 180)
        self.assertEqual(gates.piso_trabajo_min(30), 120)
        self.assertEqual(gates.piso_trabajo_min(10), 40)
        self.assertEqual(gates.piso_trabajo_min(2), 20)
        self.assertEqual(gates.estimado_agente_min(35, 3, 2, 60), max(180, 40 + 3.5 * 35 + 75 + 16))
        self.assertEqual(gates.minutos_contados([{"min": 30, "cambio": True}, {"min": 50, "cambio": False}]), 12)
        self.assertEqual(gates.topes_de_rondas(60), {"stills": 4, "rerender": 2})
        self.assertEqual(gates.topes_de_rondas(95)["rerender"], 3)

    def test_revisor_y_revision(self):
        ps = self.planos(2)
        v = {"planos": {"S01": {"nota": 8}, "S02": {"nota": 6}}, "film": {"nota": 8}, "indicaciones": {}}
        self.assertTrue(any("S02" in f for f in gates.veredicto_fresco(v, 7, ["S01", "S02"])))
        self.assertEqual(gates.tope_duro(9, cartel_nombra=True), 4)
        self.assertEqual(gates.tope_duro(9, set_ajeno=True), 5)
        self.assertEqual(gates.tope_duro(9, quieto=True), 6)
        v["planos"]["S02"]["nota"] = 9
        rev = "S01 r1 pass\nS02 r1 FAIL cara bajo los subtítulos\nS02 r2 pass\n"
        self.assertTrue(gates.gate_revision(ps, rev, v, minutos=200, piso=180)["pasa"])
        self.assertFalse(gates.gate_revision(ps, rev, v, minutos=26, piso=180)["pasa"])
        self.assertFalse(gates.gate_revision(ps, "S01 r1 pass\n", v)["pasa"])

    def test_huella(self):
        self.assertEqual(gates.huella({"a": 1}), gates.huella({"a": 1}))
        self.assertNotEqual(gates.huella({"a": 1}), gates.huella({"a": 2}))


class Gradacion(unittest.TestCase):
    @unittest.skipUnless(find_spec("scipy"), "scipy solo hace falta aquí")
    def test_viñeta_negros_lila(self):
        im = Image.new("RGB", (216, 384), (0, 0, 0))
        out = gradacion.aplicar(im, vineta=0.3, bloom=0)
        r, g, b = out.getpixel((108, 192))
        self.assertTrue(r >= 3 and b > r)  # 4 % hacia gris lila (0,36; 0,33; 0,45)
        blanco = Image.new("RGB", (216, 384), (255, 255, 255))
        o = gradacion.aplicar(blanco, vineta=0.3, bloom=0, verde=False)
        self.assertLess(sum(o.getpixel((2, 2))), sum(o.getpixel((108, 192))) * 0.85)  # esquinas más oscuras
        self.assertTrue(0.6 <= (sum(o.getpixel((2, 2))) / sum(o.getpixel((108, 192)))) <= 0.8)


if __name__ == "__main__":
    unittest.main()


class Voz(unittest.TestCase):
    def test_toma_unica_y_citas(self):
        from pipeline.toon import voz
        self.assertTrue(voz.validar_toma({"llamadas": 3}))
        self.assertTrue(voz.validar_toma({"llamadas": 1, "tonos": ["calm", "grave"]}))
        self.assertEqual(voz.validar_toma({"llamadas": 1, "tono": "calm"}), [])
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "say.txt"
            p.write_text("Narro esto.\n[sheriff] ¡Alto ahí!\nY sigo.\n", encoding="utf-8")
            self.assertEqual(voz.citas(p), [{"rol": "sheriff", "texto": "¡Alto ahí!"}])
            self.assertEqual(voz.una_toma(p).count("\n"), 2)

    def test_procesar_a_menos_16_lufs(self):
        import shutil, subprocess
        from pipeline.toon import voz
        if not shutil.which("ffmpeg"):
            self.skipTest("sin ffmpeg")
        with tempfile.TemporaryDirectory() as t:
            src, dst = Path(t) / "a.wav", Path(t) / "b.wav"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                            "sine=f=300:d=1.5,volume=0.2", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                            "-filter_complex", "[0][1]concat=n=2:v=0:a=1,atrim=0:1.5[a];[a]apad=pad_dur=0.8[b];[b]asplit[c][d];[c][d]concat=n=2:v=0:a=1",
                            str(src)], check=True)
            lufs = voz.procesar(src, dst)
            self.assertTrue(-17.0 <= lufs <= -15.0, lufs)


class ArmarShort(unittest.TestCase):
    def test_calco_fijacion_arma_y_audita(self):
        from pipeline.toon import armar_short
        fuente = ROOT / "ejemplos" / "calco-fijacion"
        if not fuente.is_dir():
            self.skipTest("ejemplo interno: no viaja en el zip")
        with tempfile.TemporaryDirectory() as t:
            # voz.wav no está en git: el armado funciona sin ella
            plan, g = armar_short.armar(fuente, Path(t) / "s")
            self.assertEqual(len(plan["planos"]), 24)
            for n in ("short.json", "shots.json", "escenas.py", "sonido.json", "gate_plan.json"):
                self.assertTrue((Path(t) / "s" / n).exists(), n)
            self.assertEqual(len(json.loads((Path(t) / "s" / "shots.json").read_text(encoding="utf-8"))), 24)
            self.assertEqual(plan["planos"][-1]["b"], plan["cuadros"])
