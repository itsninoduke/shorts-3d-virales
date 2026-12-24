"""W93: los ejemplos de Roblox y cartoon se construyen de verdad (con el Blender simulado) y los gritos salen en rojo."""
import contextlib
import importlib.util
import io
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from bpy_simulado import Curva, Malla, blender_simulado  # noqa: E402
from pipeline import finish_roblox as finish, qa_roblox, roblox_textures  # noqa: E402

ROBLOX, CARTOON = ROOT / "ejemplos/roblox-demo", ROOT / "ejemplos/cartoon-demo"
# Lo que no es un mueble con el que se choca. La copa del árbol es una esfera y se mide aparte; la almohada es blanda.
LIBRES = ("Parquet", "Césped", "Camino", "Alfombra", "Mechones", "Valla", "Travesaño", "Pared", "Rodap", "Cielo", "Tronco", "Marco",
          "Árbol", "Lámpara", "Cable", "Brasa", "Llama", "Router", "Copa", "Almohada")


def cargar(ruta):
    spec = importlib.util.spec_from_file_location("escenas_w93", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def leer(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


class Escenas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        for nombre in [f"cara_{n}" for n in roblox_textures.EXPRESIONES] + [f"ropa_{n}" for n in roblox_textures.ROPAS]:
            (Path(cls.tmp.name) / f"{nombre}.png").touch()      # el simulador no abre imágenes: basta con que existan
        cls.escenas = cargar(ROBLOX / "escenas.py")

    @contextlib.contextmanager
    def plano(self, ficha=None, cuadros=36):
        with blender_simulado() as mundo:
            kit = mundo.kit("kit_roblox")
            kit.limpiar()
            kit.iniciar(dict(ficha or {}, start_frame=1, end_frame=cuadros), 30, assets=self.tmp.name)
            if ficha is not None:
                self.escenas.plano(kit, ficha)
                mundo.cuadro(1)
            yield mundo, kit

    def piezas(self, mundo, persona, *nombres):
        """Mallas que cuelgan de esas partes del cuerpo, sin lo que lleve en las manos."""
        padres = [persona["miembros"][n] for n in nombres]
        return [o for o in mundo.objetos if o.parent in padres and not o.name.startswith(("Router", "Antena"))]

    def hondo(self, a, b):
        """Cuánto se meten una en otra dos cajas, por eje: chocan si las tres son positivas."""
        return np.minimum(a.max(0), b.max(0)) - np.maximum(a.min(0), b.min(0))

    def a_la_vista(self, mundo, kit, router=False):
        """Cuántas caras quedan de frente, dentro del cuadro 9:16 y sin nada delante; con `router`, cuántos routers sueltos."""
        cam = mundo.escena.camera
        ojo, alto = np.array(cam.matrix_world.translation), 18 / cam.data.lens        # sensor vertical de 36 mm
        tapan = [(v.min(0), v.max(0)) for o in mundo.objetos if isinstance(o.data, Malla) and o.parent is None
                 and (o.name.startswith("Pared") or not o.name.startswith(LIBRES)) for v in [mundo.vertices(o)]]
        if router:
            buscados = [(o.matrix_world.translation, None) for o in mundo.nombrados("Router") if o.parent is None]
        else:
            buscados = [(c.matrix_world.translation, c.matrix_world.to_quaternion() @ (0, -1, 0)) for c in (p["cabeza"] for p in kit._cast)]
        vistas = 0
        for centro, frente in buscados:
            x, y, z = cam.matrix_world.inverted() @ centro
            hasta = np.array(centro) - ojo + 1e-9
            cortes = [((bajo - ojo) / hasta, (techo - ojo) / hasta) for bajo, techo in tapan]
            libre = not any(max(np.minimum(a, b).max(), 0) < min(np.maximum(a, b).min(), .98) for a, b in cortes)
            vistas += (0 < -z < 15 and abs(y / -z) < alto and abs(x / -z) < alto * 9 / 16 and libre
                       and (frente is None or np.dot(-hasta, frente) > .3 * np.linalg.norm(hasta)))
        return vistas


class EjemploRoblox(Escenas):
    def test_los_planos_se_dibujan_y_nadie_atraviesa_un_mueble(self):
        for archivo in ("plan-completo.json", "plan.json"):
            for n, ficha in enumerate(leer(ROBLOX / archivo), 1):
                with self.subTest(plan=archivo, plano=n), self.plano(ficha) as (mundo, kit):
                    self.assertEqual(kit.revisar_personajes(), [])
                    self.assertEqual([o.name for o in mundo.objetos if not o.enlazado], [])      # sin enlazar no sale en el render
                    self.assertTrue(18 <= mundo.escena.camera.data.lens <= 24)
                    muebles = [(o.name, mundo.vertices(o)) for o in mundo.objetos
                               if isinstance(o.data, Malla) and o.parent is None and not o.name.startswith(LIBRES)]
                    copas = [np.array(o.location) for o in mundo.nombrados("Copa")]
                    paredes = [mundo.vertices(o) for o in mundo.objetos if o.name.startswith("Pared")]
                    sueltos = [o for o in mundo.nombrados("Router") if o.parent is None]
                    self.assertEqual(len(sueltos), int("router_en" in ficha))
                    for suelto in [] if ficha.get("fuego") else sueltos:      # al fuego va sobre las llamas
                        v = mundo.vertices(suelto)
                        apoyos = [w for o in mundo.objetos if isinstance(o.data, Malla) and o is not suelto for w in [mundo.vertices(o)]
                                  if (w.min(0)[:2] < v.mean(0)[:2]).all() and (v.mean(0)[:2] < w.max(0)[:2]).all()]
                        self.assertTrue(any(abs(w[:, 2].max() - v[:, 2].min()) < .15 for w in apoyos), "el router no está apoyado en nada")
                    for u in (0, .5, 1):
                        mundo.cuadro(kit.f(u))
                        cuerpos = [mundo.vertices(q["torso"], q["cabeza"]) for q in kit._cast]
                        for i, a in enumerate(cuerpos):
                            for b in cuerpos[i + 1:] + paredes:
                                self.assertFalse((self.hondo(a, b) > .12).all(), f"cuerpo dentro de otro o de la pared en u={u}")
                        for persona in kit._cast:
                            partes = {"cuerpo": ([persona["torso"], persona["cabeza"]], .12)}
                            partes.update({m: (self.piezas(mundo, persona, m), .2) for m in persona["miembros"]})
                            for parte, (objetos, margen) in partes.items():
                                v = mundo.vertices(*objetos)
                                for nombre, w in muebles:
                                    self.assertFalse((self.hondo(v, w) > margen).all(),
                                                     f"{persona['root'].name}, {parte}, dentro de «{nombre}» en u={u}")
                                for centro in copas:
                                    self.assertGreater(np.linalg.norm(v - centro, axis=1).min(), 2.0, f"{parte} en la copa, u={u}")

    def test_el_dibujo_hace_lo_que_dice_la_ficha(self):
        for archivo in ("plan-completo.json", "plan.json"):
            for n, ficha in enumerate(leer(ROBLOX / archivo), 1):
                with self.subTest(plan=archivo, plano=n), self.plano() as (mundo, kit):
                    with patch.object(kit, "_decal", wraps=kit._decal) as caras, patch.object(kit, "router", wraps=kit.router) as routers:
                        self.escenas.plano(kit, ficha)
                    fichas = [ficha, *ficha.get("otros", [])]
                    self.assertEqual([c.args[1] for c in caras.call_args_list], [x.get("cara", "neutra") for x in fichas])
                    for c in routers.call_args_list:
                        luz = self.escenas.ROUTER[ficha.get("estado", "sano")]
                        self.assertEqual({k: c.kwargs.get(k) for k in luz}, luz)
                    self.assertEqual(bool(mundo.nombrados("Llama")), bool(ficha.get("fuego")))
                    mundo.cuadro(kit.f(1))
                    for x, p in zip(fichas, kit._cast):
                        accion = x.get("accion", "neutra")
                        if accion in ("saltar", "correr"):
                            hacia = x.get("hacia", (0, 0, 0) if accion == "saltar" else (0, -2, 0))
                            np.testing.assert_allclose(np.array(p["root"].location) - p["origen"], hacia, atol=.01)
                        elif accion != "tumbarse" and x.get("objeto") != "router":
                            for m, o in p["miembros"].items():
                                np.testing.assert_allclose(np.degrees(o.rotation_euler), kit.POSES[accion].get(m, (0, 0, 0)), atol=.5)

    def test_la_camara_ve_a_alguien(self):
        """En los dos planes, al empezar, a mitad y al final: una cara de frente (en los insertos, el router) dentro del cuadro 9:16 y sin nada delante."""
        for archivo in ("plan-completo.json", "plan.json"):
            for n, ficha in enumerate(leer(ROBLOX / archivo), 1):
                with self.subTest(plan=archivo, plano=n), self.plano(ficha) as (mundo, kit):
                    for u in (0, .5, 1):
                        mundo.cuadro(kit.f(u))
                        inserto = ficha["cam_type"] == "feet" and bool(ficha.get("router_en"))
                        self.assertGreaterEqual(self.a_la_vista(mundo, kit, router=inserto), 1, f"{ficha['description']}, u={u}")

    def test_sin_camara_en_la_ficha_tambien_se_le_ve(self):
        for lugar in ("sala", "dormitorio", "cocina", "patio"):
            for accion in ("neutra", "senalar", "saltar", "tumbarse"):
                with self.subTest(set=lugar, accion=accion), self.plano(dict(set=lugar, personaje="noob", accion=accion)) as (mundo, kit):
                    for u in (0, 1):
                        mundo.cuadro(kit.f(u))
                        self.assertEqual(self.a_la_vista(mundo, kit), 1, f"u={u}")
                        cabeza = kit._cast[0]["cabeza"].matrix_world
                        for lado in (-.6, .6):         # los dos bordes de la cara
                            borde = np.array(cabeza.translation) + np.array(cabeza.to_quaternion() @ (lado, -1.1, 0))
                            self.assertFalse(tapado(mundo, np.array(mundo.escena.camera.matrix_world.translation), borde), f"algo le tapa la cara, u={u}")

    def test_corre_hacia_donde_mira(self):
        for rot in (0, 90, 180, -45):
            with self.subTest(rot=rot), self.plano(dict(set="patio", accion="correr", rot=rot)) as (mundo, kit):
                p = kit._cast[0]
                mundo.cuadro(kit.f(1))
                frente = np.array(p["root"].matrix_world.to_quaternion() @ (0, -1, 0))
                np.testing.assert_allclose((np.array(p["root"].location) - p["origen"])[:2], 2 * frente[:2], atol=.01)

    def test_tumbado_descansa_entero_en_su_mueble(self):
        """Con mueble o sin él (el primero del set): cabeza y pies encima de algo y el torso dentro de nada."""
        for lugar, mueble in (("sala", None), ("sala", "libreria"), ("dormitorio", None), ("cocina", None), ("patio", None), ("patio", [0, 0, 0])):
            ficha = dict(set=lugar, accion="tumbarse", personaje="noob", **({"mueble": mueble} if mueble else {}))
            with self.subTest(set=lugar, mueble=mueble), self.plano(ficha) as (mundo, kit):
                muebles, p = getattr(kit, lugar)(), kit._cast[0]
                alto = (muebles[mueble] if isinstance(mueble, str) else mueble or next(iter(muebles.values())))[2]
                pies = self.piezas(mundo, p, "pierna_i", "pierna_d")
                self.assertAlmostEqual(mundo.vertices(p["torso"], *pies)[:, 2].min(), alto, delta=.06)
                cosas = [(o.name, mundo.vertices(o)) for o in mundo.objetos if isinstance(o.data, Malla) and o.parent is None]
                for x, y in (mundo.vertices(o).mean(0)[:2] for o in (p["cabeza"], *pies)):
                    debajo = [n for n, v in cosas if v[:, 0].min() < x < v[:, 0].max() and v[:, 1].min() < y < v[:, 1].max() and abs(v[:, 2].max() - alto) < .3]
                    self.assertTrue(debajo, "cabeza o pies en el aire")
                cuerpo = mundo.vertices(p["torso"], p["cabeza"], *pies)       # el brazo de dentro sí lo tapa el respaldo del sofá
                for nombre, v in cosas:
                    if not nombre.startswith(LIBRES):
                        self.assertFalse((self.hondo(cuerpo, v) > .12).all(), f"el cuerpo atraviesa «{nombre}»")

    def test_sin_mueble_vale_su_posicion_y_un_nombre_malo_lo_dice(self):
        with self.plano(dict(set="patio", accion="tumbarse", posicion=[0, -2, 0])) as (mundo, kit):
            p = kit._cast[0]
            cuerpo = mundo.vertices(p["torso"], p["cabeza"], *self.piezas(mundo, p, "pierna_i", "pierna_d"))
            np.testing.assert_allclose((cuerpo.min(0) + cuerpo.max(0))[:2] / 2, (0, -2), atol=.6)
            self.assertAlmostEqual(cuerpo[:, 2].min(), 0, delta=.06)
        with self.assertRaisesRegex(ValueError, "hornillo"), self.plano(dict(set="cocina", accion="tumbarse", mueble="cama")):
            pass

    def test_un_plan_de_antes_de_la_121_sigue_sirviendo(self):
        """`camara` era la posición, `segundo` el otro personaje, y en la sala se tumbaba a lo largo de la librería sin decirlo."""
        viejo = dict(set="sala", personaje="pro", cara="asustado", accion="tumbarse", mueble="libreria", cam_type="wide",
                     camara=[3, -1, 5.5], mira=[6, 5, 4.5], segundo="mama")
        for ficha in viejo, {k: v for k, v in viejo.items() if k != "mueble"}:
            with self.subTest(mueble=ficha.get("mueble")), self.plano(ficha) as (mundo, kit):
                self.assertEqual([p["root"].name for p in kit._cast], ["pro", "mama"])
                np.testing.assert_allclose(mundo.escena.camera.location, (3, -1, 5.5), atol=1e-6)
                estante, p = mundo.vertices(*mundo.nombrados("Estante")), kit._cast[0]
                cuerpo = mundo.vertices(p["torso"], p["cabeza"], *self.piezas(mundo, p, "pierna_i", "pierna_d"))
                self.assertAlmostEqual(cuerpo[:, 2].min(), estante[:, 2].max(), delta=.06)
                self.assertTrue(estante[:, 0].min() < cuerpo[:, 0].min() and cuerpo[:, 0].max() < estante[:, 0].max())
        self.assertEqual(viejo["camara"], [3, -1, 5.5])        # la ficha del plan no se toca
        with self.plano(dict(viejo, otros=[dict(personaje="noob", posicion=[0, -3, 0])])) as (mundo, kit):
            self.assertEqual([p["root"].name for p in kit._cast], ["pro", "noob", "mama"])
        with self.plano(dict(set="patio", accion="correr", camara=[0, -9, 3], mira=[0, 0, 3])) as (mundo, kit):
            mundo.cuadro(kit.f(1))
            np.testing.assert_allclose(kit._cast[0]["root"].location[:2], (2, 0), atol=.01)      # entonces corría siempre a la derecha


class KitRoblox(Escenas):
    def test_tumbarse_deja_boca_arriba_con_la_cabeza_en_la_almohada(self):
        for rot, hacia in ((0, (0, 1)), (90, (-1, 0)), (-90, (1, 0))):
            with self.subTest(rot=rot), self.plano() as (mundo, kit):
                p = kit.personaje("noob", rot=rot)
                kit.pose(p, "tumbarse", cuadros=0, altura_mueble=1.5)
                cabeza, torso = (mundo.vertices(p[k]).mean(0) for k in ("cabeza", "torso"))
                self.assertGreater(np.dot((cabeza - torso)[:2], hacia), 1)
                self.assertGreater(mundo.vertices(p["cara"])[:, 2].mean(), cabeza[2] + .4)      # la cara mira al techo
        with self.plano(dict(set="dormitorio", accion="tumbarse", objeto="router", personaje="mama")) as (mundo, kit):
            cabeza = mundo.vertices(kit._cast[0]["cabeza"])
            for almohada in mundo.nombrados("Almohada"):       # cama de matrimonio: se acuesta en medio, sobre las dos
                self.assertTrue((self.hondo(mundo.vertices(almohada), cabeza)[:2] > .3).all())

    def test_brazos_arriba_quedan_por_encima_de_los_hombros(self):
        with self.plano() as (mundo, kit):
            p = kit.personaje("noob")
            kit.pose(p, "brazos_arriba", cuadros=0)
            for brazo in ("brazo_i", "brazo_d"):
                manos = mundo.vertices(*self.piezas(mundo, p, brazo))
                self.assertGreater(manos[:, 2].max(), 5)
                self.assertGreater(manos[:, 2].mean(), 4)

    def test_el_router_sigue_en_las_manos(self):
        """Quieto, corriendo o saltando: entre las dos manos, fuera del torso y con las luces al frente."""
        for accion in ("sostener", "correr", "saltar"):
            ficha = dict(set="sala", personaje="hacker", accion=accion, objeto="router", posicion=[0, -2, 0], hacia=[0, -2, 0])
            with self.subTest(accion=accion), self.plano(ficha) as (mundo, kit):
                p = kit._cast[0]
                for u in (0, .25, .5, .75, 1):
                    mundo.cuadro(kit.f(u))
                    local = p["root"].matrix_world.inverted()
                    propio = lambda *o: np.array([local @ v for v in mundo.vertices(*o)])      # en los ejes del personaje
                    router, torso = propio(*mundo.nombrados("Router")), propio(p["torso"])
                    self.assertFalse((self.hondo(router, torso) > .02).all(), f"dentro del torso en u={u}")
                    for brazo in ("brazo_i", "brazo_d"):
                        self.assertTrue((self.hondo(router, propio(*self.piezas(mundo, p, brazo))) > -.06).all(), f"{brazo}, u={u}")
                    luces, caja = propio(*mundo.nombrados("LED router")).mean(0), router.mean(0)
                    self.assertGreater(caja[1] - luces[1], .4)

    def test_abrazar_deja_el_router_en_el_pecho_y_las_dos_manos_encima(self):
        with self.plano(dict(set="dormitorio", accion="tumbarse", objeto="router", personaje="mama", estado="curado")) as (mundo, kit):
            p = kit._cast[0]
            router, torso = mundo.vertices(*mundo.nombrados("Router")), mundo.vertices(p["torso"])
            self.assertGreater(router[:, 2].min(), torso[:, 2].max() - .02)
            centro = router.mean(0)[:2]
            self.assertTrue((torso.min(0)[:2] < centro).all() and (centro < torso.max(0)[:2]).all())
            manos = [mundo.vertices(*self.piezas(mundo, p, b)) for b in ("brazo_i", "brazo_d")]
            for v in manos:
                self.assertTrue((self.hondo(router, v) > -.1).all())
            self.assertAlmostEqual(manos[0][:, 2].max(), manos[1][:, 2].max(), delta=.02)

    def test_saltar_puede_caer_en_otro_punto(self):
        with self.plano() as (mundo, kit):
            p = kit.personaje("noob", loc=(-5, -1, 0))
            kit.saltar(p, altura=1.4, desplazamiento=(0, 4, 1.64))
            alturas = []
            for cuadro in range(1, 37):
                mundo.cuadro(cuadro)
                alturas.append(p["root"].location.z - 2)
            np.testing.assert_allclose(p["root"].location, (-5, 3, 3.64), atol=1e-6)
            self.assertGreater(max(alturas), 1.64 + .5)
            self.assertAlmostEqual(alturas[0], 0)

    def test_las_llamas_se_apoyan_en_su_sitio(self):
        with self.plano() as (mundo, kit):
            kit.fuego((1, 2, 3))
            llamas = mundo.nombrados("Llama")
            self.assertEqual(len(llamas), 24)
            for o in llamas:
                v = mundo.vertices(o)
                self.assertAlmostEqual(v[:, 2].min(), 3, delta=.08)
                self.assertLess(np.linalg.norm(v[:, :2] - (1, 2), axis=1).max(), 1.35)


def tapado(mundo, ojo, punto):
    """Alguna malla corta el rayo de la cámara a ese punto."""
    tri = np.concatenate([mundo.vertices(o)[[(c.vertices[0], c.vertices[i], c.vertices[i + 1]) for c in o.data.polygons for i in range(1, len(c.vertices) - 1)]]
                          for o in mundo.objetos if isinstance(o.data, Malla) and o.data.polygons])
    hacia, e1, e2 = np.array(punto) - ojo, tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(hacia, e2)
    a = (e1 * h).sum(1)
    tri, e1, e2, h, a = [x[np.abs(a) > 1e-9] for x in (tri, e1, e2, h, a)]
    s = ojo - tri[:, 0]
    q = np.cross(s, e1)
    u, v, t = (s * h).sum(1) / a, q @ hacia / a, (e2 * q).sum(1) / a
    return bool(((u >= 0) & (v >= 0) & (u + v <= 1) & (t > .01) & (t < .985)).any())


class EjemploCartoon(unittest.TestCase):
    TEXTOS = {3: "OJO\nAL OSO", 4: "CARRETERA\nCERRADA", 5: "TRAMPAS", 6: "CLIENTES HOY\n0", 7: "4", 8: "¿HAS VISTO\nAL OSO?"}

    def test_los_ocho_planos_se_construyen(self):
        escenas = cargar(CARTOON / "escenas.py")
        fichas = leer(CARTOON / "shots.json")
        self.assertEqual(sorted(escenas.PLANOS), [s["id"] for s in fichas])
        for ficha in fichas:
            with self.subTest(plano=ficha["id"]), blender_simulado() as mundo:
                kit = mundo.kit("kit_cartoon")
                kit.limpiar()
                kit.iniciar(ficha, 24)
                escenas.PLANOS[ficha["id"]](kit, ficha)
                cam = mundo.escena.camera
                for u in (0, .5, 1):
                    mundo.cuadro(kit.f(u))
                    ojo, alto = np.array(cam.matrix_world.translation), 18 / cam.data.lens
                    def se_ve(centro, frente):
                        x, y, z = cam.matrix_world.inverted() @ centro
                        return (0 < -z < 15 and abs(y / -z) < alto and abs(x / -z) < alto * 9 / 16
                                and (ojo - centro) @ frente > .3 * np.linalg.norm(ojo - centro) and not tapado(mundo, ojo, centro + .12 * frente))
                    if ficha["id"] in self.TEXTOS:
                        letras = next(o for o in mundo.objetos if isinstance(o.data, Curva) and o.data.body == self.TEXTOS[ficha["id"]])
                        self.assertTrue(se_ve(np.array(letras.matrix_world.translation), np.array(letras.matrix_world.to_quaternion() @ (0, 0, 1))), f"no se lee el letrero, u={u}")
                    if ficha["id"] not in (5, 8):       # cenital y punto de vista: no se busca la cara
                        cara = next(o for o in mundo.objetos if o.name == "Cara intercambiable")
                        self.assertTrue(se_ve(mundo.vertices(cara).mean(0), np.array(cara.matrix_world.to_quaternion() @ (0, -1, 0))), f"no se ve la cara, u={u}")

    def test_el_poste_del_cartel_no_tapa_el_texto_al_girarlo(self):
        for giro in (0, math.pi, math.pi / 2):
            with self.subTest(giro=giro), blender_simulado() as mundo:
                kit = mundo.kit("kit_cartoon")
                kit.limpiar()
                kit.iniciar(dict(start_frame=1, end_frame=24), 24)
                raiz = kit.cartel("¿HAS VISTO\nAL OSO?", (1, -3, 2.5))
                raiz.rotation_euler.z = giro
                mundo.bpy.context.view_layer.update()
                letras = next(o for o in mundo.objetos if getattr(o.data, "body", "") == "¿HAS VISTO\nAL OSO?")
                frente = raiz.matrix_world.to_quaternion() @ (0, 0, 1)      # el cartel se lee desde ahí
                poste = mundo.vertices(*mundo.nombrados("Poste")) @ frente
                self.assertLess(poste.max(), np.dot(letras.matrix_world.translation, frente))

    def test_el_poste_no_cuenta_como_cartel(self):
        """`carteles.py` mide el rótulo para apartar los subtítulos: con el poste dentro, el cartel llegaba hasta el suelo."""
        with blender_simulado() as mundo:
            kit = mundo.kit("kit_cartoon")
            kit.limpiar()
            kit.iniciar(dict(start_frame=1, end_frame=24), 24)
            kit.cartel("CARRETERA\nCERRADA", (0, 0, 2.5))
            letras = next(o for o in mundo.objetos if getattr(o.data, "body", "") == "CARRETERA\nCERRADA")
            hermanos = [letras, *(o for o in letras.parent.children if isinstance(o.data, Malla))]       # lo que suma carteles._piezas
            self.assertGreater(len(hermanos), 1)
            self.assertGreater(mundo.vertices(*hermanos[1:])[:, 2].min(), 1.2)

    def test_cada_cartel_lleva_el_texto_que_le_pides(self):
        for funcion, args, texto in (("flecha_bombillas", (), "MIRA\nAQUÍ"), ("flecha_bombillas", ((0, 0, 2), "OJO\nAL OSO"), "OJO\nAL OSO"),
                                     ("contador", (3,), "DÍAS SEGUIDOS\n3/7"), ("contador", (2, (4, 0, 2), "VASOS DE AGUA", 8), "VASOS DE AGUA\n2/8")):
            with self.subTest(texto=texto), blender_simulado() as mundo:
                kit = mundo.kit("kit_cartoon")
                kit.limpiar()
                kit.iniciar(dict(start_frame=1, end_frame=24), 24)
                getattr(kit, funcion)(*args)
                self.assertIn(texto, [getattr(o.data, "body", None) for o in mundo.objetos])
                with self.assertRaisesRegex(ValueError, "de 0 a 7"):
                    kit.contador(8)


def voz(texto, paso=.3):
    return [dict(word=p, start=i * paso, end=(i + 1) * paso) for i, p in enumerate(texto.split())]


class AcabadoRoblox(unittest.TestCase):
    GUION = "El hacker lo puso al fuego para bajarle la fiebre. «NO RESPIRA», gritó el noob. Y mamá entró."

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sin ffmpeg")
    def test_el_grito_sale_en_rojo_y_sin_comillas(self):
        palabras = voz("el hacker lo puso al fuego para bajarle la fiebre no respira grito el noob y mama entro", .1)
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "frames").mkdir()
            for i in range(1, 19):
                Image.new("RGB", finish.SIZE, "#5A7A4A").save(t / "frames" / f"f_{i:04d}.png", compress_level=1)
            with wave.open(str(t / "voz.wav"), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(bytes(2 * 8000))
            (t / "say.txt").write_text(self.GUION, encoding="utf-8")
            (t / "words.json").write_text(json.dumps(palabras), encoding="utf-8")
            (t / "meta.json").write_text('{"formato": "roblox"}', encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "pipeline/finish_roblox.py"), "--pro", str(t / "frames"), str(t / "voz.wav"),
                                "--fps", "10", "-o", str(t / "v.mp4")], capture_output=True, encoding="utf-8")      # la misma orden que `armar`
            self.assertEqual(r.returncode, 0, r.stderr)
            trozos = leer(t / "trozos_subtitulo.json")
            self.assertEqual([x[1] for x in trozos if x[2]], ["NO RESPIRA,"])
            self.assertNotRegex(" ".join(x[1] for x in trozos), "[«»]")
            self.assertIn("mamá", " ".join(x[1] for x in trozos))       # la ortografía es la del guion
            crudo = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.1", "-i", str(t / "v.mp4"), "-frames:v", "1", "-f", "rawvideo",
                                    "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        cuadro = Image.frombytes("RGB", finish.SIZE, crudo)
        banda = np.asarray(cuadro.crop((0, 1300, 1080, 1560))).astype(int)
        rojos = (banda[..., 0] > 200) & (banda[..., 1] < 90) & (banda[..., 2] < 130)
        self.assertGreater(rojos.sum(), 3000)
        self.assertTrue(qa_roblox.subtitle_present(cuadro))

    def test_whisper_puede_escribir_otra_palabra_y_avisa(self):
        guion = " ".join(f"palabra{i}" for i in range(30)) + " noventa y nueve «CORRE»"
        palabras = voz(" ".join(f"palabra{i}" for i in range(30)) + " 99 corre")
        palabras[4]["end"] = palabras[4]["start"]                       # whisper da palabras de duración cero
        aviso = io.StringIO()
        with contextlib.redirect_stderr(aviso):
            salida = finish.subtitle_entries(palabras, guion)
        self.assertEqual([e["text"] for e in salida[-2:]], ["99", "CORRE"])
        self.assertEqual([e["shout"] for e in salida[-2:]], [False, True])
        self.assertIn("noventa y nueve", aviso.getvalue())
        with self.assertRaisesRegex(ValueError, "no dicen lo mismo"):
            finish.subtitle_entries(voz("esta voz es de otro guion y no se parece en nada al que hay en el archivo"), guion)
        with self.assertRaisesRegex(ValueError, "no dicen lo mismo"):       # la voz se cortó a la mitad
            finish.subtitle_entries(voz(" ".join(guion.split()[:17])), guion)

    def test_las_cifras_cuentan_como_dichas_en_los_dos_sentidos(self):
        """«noventa y nueve» en el guion y «99» en la voz, o al revés: es la misma voz aunque haya muchas."""
        letras = "Pasaron noventa y nueve noches. El noob contó noventa y seis lobos, y el pro, noventa y nueve. Mamá vio noventa y ocho."
        cifras = "Pasaron 99 noches. El noob contó 96 lobos, y el pro, 99. Mamá vio 98."
        for guion, dicho in ((letras, cifras), (cifras, letras)):
            with self.subTest(guion=guion), contextlib.redirect_stderr(io.StringIO()) as aviso:
                self.assertEqual(" ".join(e["text"] for e in finish.subtitle_entries(voz(dicho), guion)), dicho)
                self.assertIn("noventa y seis", aviso.getvalue())
        with self.assertRaisesRegex(ValueError, "no dicen lo mismo"):
            finish.subtitle_entries(voz("El perro ladró 99 veces y en 96 días nadie abrió la puerta. Al final, el gato pagó 98 pesos."), letras)

    def test_las_siglas_no_son_gritos(self):
        guion = "El noob rompió la TV. El hacker abrió la PC y le puso un USB. Mamá llegó con el GPS del pro. ¡CORRE!"
        for texto in (None, guion):
            self.assertEqual([e["text"] for e in finish.subtitle_entries(voz(guion), texto) if e["shout"]], ["¡CORRE!"])
        guion = "El hacker le sacó la RAM y el SSD. Conectó el HDMI y un cable USB-C. Mamá pidió la ID del router. ¡CORRE!"
        for texto in (None, guion):
            self.assertEqual([e["text"] for e in finish.subtitle_entries(voz(guion), texto) if e["shout"]], ["¡CORRE!"])

    def test_una_letra_suelta_en_mayuscula_no_es_un_grito(self):
        for guion in (None, "Y salió. A correr, dijo. O no. CORRE."):
            entradas = finish.subtitle_entries(voz("Y salió. A correr, dijo. O no. CORRE."), guion)
            self.assertEqual([e["text"] for e in entradas if e["shout"]], ["CORRE."])

    def test_los_ejemplos_del_pack_coinciden_con_su_voz(self):
        aviso = io.StringIO()
        with contextlib.redirect_stderr(aviso):
            finish.subtitle_entries(leer(ROBLOX / "words.json"), (ROBLOX / "say.txt").read_text(encoding="utf-8"))
        self.assertEqual(aviso.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
