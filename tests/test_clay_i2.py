"""I2: colores del clay, puerta de stills, rondas por plano y medida de movimiento."""
import json
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))
sys.path.insert(0, str(SKILL / "tests"))
import clay  # noqa: E402
import rondas as R  # noqa: E402
from test_rondas import short_sintetico, veredicto  # noqa: E402


def cargar_etapa_con_bpy_falso():
    """Importa etapa_clay.py con un bpy mínimo y devuelve (módulo, bpy falso)."""
    class Obj:
        def __init__(self, name, mats=()):
            self.name, self.type = name, "MESH"
            self.material_slots = [types.SimpleNamespace(material=m) for m in mats]
            self.data = types.SimpleNamespace(materials=types.SimpleNamespace(append=lambda m: self.material_slots.append(types.SimpleNamespace(material=m))))

    class Mat:
        def __init__(self, name):
            self.name, self.use_nodes = name, False
            self.node_tree = types.SimpleNamespace(nodes={"Principled BSDF": types.SimpleNamespace(inputs={"Base Color": types.SimpleNamespace(default_value=None), "Roughness": types.SimpleNamespace(default_value=None)})})

    mats = {}
    bg = types.SimpleNamespace(type="BACKGROUND", inputs={"Color": types.SimpleNamespace(default_value=None)}, mute=False)
    world = types.SimpleNamespace(use_nodes=True, node_tree=types.SimpleNamespace(nodes=[bg]))
    bpy = types.SimpleNamespace(
        data=types.SimpleNamespace(objects=[], materials=types.SimpleNamespace(
            get=lambda n: mats.get(n), new=lambda n: mats.setdefault(n, Mat(n)))),
        context=types.SimpleNamespace(scene=types.SimpleNamespace(world=world)),
        app=types.SimpleNamespace(handlers=types.SimpleNamespace(render_pre=[])))
    sys.modules["bpy"] = bpy
    src = (SKILL / "blender" / "etapa_clay.py").read_text(encoding="utf-8")
    mod = types.ModuleType("etapa_clay_falso")
    exec(compile(src, "etapa_clay.py", "exec"), mod.__dict__)
    return mod, bpy, Obj, mats, bg


class Colores(unittest.TestCase):
    def tearDown(self):
        sys.modules.pop("bpy", None)

    def test_colores_base_y_agua_aparte(self):
        mod, bpy, Obj, mats, bg = cargar_etapa_con_bpy_falso()
        self.assertEqual(mod.GRIS[:3], (0.62, 0.60, 0.57))
        self.assertEqual(mod.CIELO[:3], (0.78, 0.80, 0.83))
        self.assertGreater(mod.AGUA[2], mod.AGUA[0])  # azul-gris
        roca, lago, asiento = Obj("Roca"), Obj("Lake_surface"), Obj("Seat_01")
        bpy.data.objects[:] = [roca, lago, asiento]
        mod.a_arcilla()
        self.assertEqual(roca.material_slots[0].material.name, "_clay")
        self.assertEqual(lago.material_slots[0].material.name, "_clay_agua")
        self.assertEqual(asiento.material_slots[0].material.name, "_clay")  # "seat" no es "sea"
        mod.a_arcilla()  # idempotente por cuadro
        self.assertEqual(lago.material_slots[0].material.name, "_clay_agua")
        self.assertEqual(bg.inputs["Color"].default_value, mod.CIELO)
        self.assertEqual(mats["_clay"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value, mod.GRIS)


class Puerta(unittest.TestCase):
    def setUp(self):
        self.d = short_sintetico()
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_clay_se_niega_sin_revision(self):
        with self.assertRaisesRegex(ValueError, "sin revisión de stills"):
            clay.puerta_stills(self.d)
        with self.assertRaisesRegex(ValueError, "sin revisión de stills"):
            clay.render_clay(self.d, "low-poly", "x.blend", "blender", 30)

    def test_gate_de_stills_sella_y_abre_la_puerta(self):
        R.registrar(self.d, "stills", veredicto())
        ok, _ = R.gate(self.d, "stills")
        self.assertTrue(ok)
        self.assertTrue((self.d / clay.SELLO_STILLS).is_file())
        self.assertTrue(clay.puerta_stills(self.d))

    def test_still_cambiado_despues_de_revisar_cierra_la_puerta(self):
        R.registrar(self.d, "stills", veredicto())
        R.gate(self.d, "stills")
        from PIL import Image
        Image.new("RGB", (90, 160), (1, 2, 3)).save(self.d / "stills" / "shot_03.png")
        with self.assertRaisesRegex(ValueError, "shot_03"):
            clay.puerta_stills(self.d)

    def test_gate_fallido_no_sella(self):
        R.registrar(self.d, "stills", veredicto(notas={2: 4.0}))
        R.gate(self.d, "stills")
        self.assertFalse((self.d / clay.SELLO_STILLS).exists())


class Rondas(unittest.TestCase):
    def setUp(self):
        self.d = short_sintetico(n=3)
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_tres_rondas_por_plano_y_la_cuarta_se_niega(self):
        for _ in range(3):
            clay.anotar_rondas(self.d, [2])
        with self.assertRaisesRegex(ValueError, "3 rondas"):
            clay.anotar_rondas(self.d, [2, 3])
        self.assertEqual(clay.cargar_rondas(self.d)["3"]["rondas"] if "3" in clay.cargar_rondas(self.d) else 0, 0)  # atómico
        clay.registrar_medidas(self.d, [{"plano": 2, "pixeles_cambiados_pct": 0.1, "ok": False}])
        self.assertFalse(clay.escribir_gate(self.d)["passed"])
        clay.anotar_motivo(self.d, [2], "cámara fija a propósito")
        self.assertIn("motivo", clay.cargar_rondas(self.d)["2"])
        self.assertTrue(json.loads((self.d / ".gates" / "clay.json").read_text(encoding="utf-8"))["passed"])

    def test_medida_movimiento_primer_vs_ultimo_cuadro(self):
        from PIL import Image, ImageDraw
        fr = self.d / "clay" / "frames"
        fr.mkdir(parents=True)
        for k in range(1, 31):
            im = Image.new("RGB", (90, 160), (150, 150, 150))
            if 11 <= k <= 20:  # plano 2: un bloque se desplaza
                ImageDraw.Draw(im).rectangle([k * 2, 20, k * 2 + 30, 90], fill=(60, 60, 60))
            im.save(fr / f"frame_{k:04d}.png")
        m = {x["plano"]: x for x in clay.medir_planos(self.d)}
        self.assertFalse(m[1]["ok"])
        self.assertEqual(m[1]["pixeles_cambiados_pct"], 0.0)
        self.assertTrue(m[2]["ok"], m[2])
        self.assertGreaterEqual(m[2]["pixeles_cambiados_pct"], 3.0)


if __name__ == "__main__":
    unittest.main()
