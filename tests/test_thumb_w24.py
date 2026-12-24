"""W24: etapas, cajas verdes, cortinilla, recolor, estado.json e instrucción en lenguaje natural. Sin Blender ni red."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import thumb_etapas as E, thumb_instruccion as I, thumb_plan

PLAN = ROOT/"ejemplos/miniatura-calco/m01/thumb_plan.json"


class Etapas(unittest.TestCase):
    def test_nombres(self):
        self.assertEqual(E.nombre_etapa("hacker", "final"), "hacker_2K.png")
        self.assertEqual(E.nombre_etapa("hacker", "arcilla"), "hacker_arcilla.png")

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "ejemplos/miniatura-calco").exists(), "material interno: no viaja en el zip")
    def test_planes_validos(self):
        for m in ("m01", "m02", "m03"):
            thumb_plan.validate_plan(json.loads((ROOT/f"ejemplos/miniatura-calco/{m}/thumb_plan.json").read_text(encoding="utf-8")))

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "ejemplos/miniatura-calco").exists(), "material interno: no viaja en el zip")
    def test_planes_glb_validos(self):
        for m in ("m01", "m02", "m03"):
            plan = json.loads((ROOT/f"ejemplos/miniatura-calco/{m}-glb/thumb_plan.json").read_text(encoding="utf-8"))
            thumb_plan.validate_plan(plan)
            figuras = list(plan.get("figures") or []) + [x for p in plan.get("panels") or [] for x in p["figures"]]
            self.assertTrue(figuras and all(f["model"] == "glb" and f["glb"].endswith(".glb") for f in figuras))

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "ejemplos/miniatura-calco").exists(), "material interno: no viaja en el zip")
    def test_glb_sin_ruta_falla(self):
        plan = json.loads((ROOT/"ejemplos/miniatura-calco/m01-glb/thumb_plan.json").read_text(encoding="utf-8"))
        plan["figures"][0].pop("glb")
        with self.assertRaises(ValueError):
            thumb_plan.validate_plan(plan)

    def test_ningun_glb_versionado(self):
        import subprocess
        out = subprocess.run(["git", "ls-files", "ejemplos/miniatura-calco/*.glb"], cwd=ROOT, capture_output=True, encoding="utf-8", text=True).stdout
        self.assertEqual(out.strip(), "")

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "ejemplos/miniatura-calco").exists(), "material interno: no viaja en el zip")
    def test_recolor_toca_una_linea(self):
        with tempfile.TemporaryDirectory() as t:
            copia = Path(t)/"p.json"
            copia.write_text(PLAN.read_text(encoding="utf-8"), encoding="utf-8")
            r = E.recolor(copia, "hacker", "#2753d3")
            self.assertEqual(len(r["cambios"]), 1)
            self.assertEqual(r["cambios"][0]["despues"], "#2753D3")
            with self.assertRaises(ValueError):
                E.recolor(copia, "hacker", "azul")

    def test_dhash_y_saturacion(self):
        gris = Image.new("RGB", (64, 36), (128, 128, 128))
        rojo = Image.new("RGB", (64, 36), (220, 20, 20))
        self.assertEqual(E.distancia(E.dhash(gris), E.dhash(gris)), 0)
        self.assertLess(E.saturacion_media(gris), .05)
        self.assertGreater(E.saturacion_media(rojo), .5)

    def test_cortinilla_mezcla_mitades(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            Image.new("RGB", (320, 180), (255, 0, 0)).save(t/"ref.png")
            Image.new("RGB", (320, 180), (0, 0, 255)).save(t/"mia.png")
            r = E.cortinilla(t/"ref.png", t/"mia.png", t/"c.png")
            im = Image.open(r["salida"]).convert("RGB")
            self.assertEqual(im.getpixel((10, 10)), (255, 0, 0))
            self.assertEqual(im.getpixel((310, 10)), (0, 0, 255))


class Instruccion(unittest.TestCase):
    def test_entiende(self):
        e = I.entender("Un hacker rojo de capucha junto a un cajero con billetes; etiquetas «HACKER» y «CAJERO»")
        self.assertEqual(len(e["personas"]), 1)
        self.assertEqual({p["kind"] for p in e["props"]}, {"cajero", "billetes"})
        self.assertEqual(e["etiquetas"], ["HACKER", "CAJERO"])

    def test_el_maletin_lleva_lo_que_pide_la_frase(self):
        for frase, contenido in (("Un hombre con un maletín de pistolas", "pistolas"),
                                 ("Una mujer con un maletín abierto lleno de armas y un cajero", "pistolas"),
                                 ("Las pistolas en el maletín y un hacker", "pistolas"),
                                 ("Un hombre junto a un maletín vacío", "vacio"),
                                 ("Un maletín y un cajero vacío", None), ("Un maletín y una pistola al lado", None),
                                 ("Un hacker con un maletín lleno de billetes", None)):
            with self.subTest(frase=frase):
                props = {p["kind"]: p for p in I.plan_desde_instruccion(frase + ", «PRUEBA»")["props"]}
                self.assertEqual(props["maletin"].get("contenido"), contenido)

    def test_plan_valido_y_preset(self):
        plan = I.plan_desde_instruccion("Un hacker y un cajero con billetes, etiquetas «HACKER» y «CAJERO»")
        thumb_plan.validate_plan(plan)
        self.assertEqual(I.aplicar_preset(plan, "documental")["preset"], "documental")
        with self.assertRaises(ValueError):
            I.aplicar_preset(plan, "no-existe")

    def test_estimados_no_disparan(self):
        self.assertFalse(I.referencia_desde_prompt("un banco")["dispara"])
        t = I.imagen_a_3d_estimado(["a.png", "b.png"])
        self.assertFalse(t["dispara"])
        self.assertEqual(t["figuras"], 2)


if __name__ == "__main__":
    unittest.main()


class PostprocesoFinal(unittest.TestCase):
    def test_vineta_oscurece_esquinas_y_techo_limita_luces(self):
        from PIL import Image
        from pipeline import thumbnail
        img = Image.new("RGB", (320, 180), (250, 250, 250))
        out = thumbnail.postproceso(img, {"vineta": .5, "techo": 228})
        self.assertLess(out.getpixel((0, 0))[0], out.getpixel((160, 90))[0])
        self.assertLessEqual(out.getpixel((160, 90))[0], 232)

    def test_grano_determinista(self):
        from PIL import Image
        from pipeline import thumbnail
        img = Image.new("RGB", (64, 36), (100, 100, 100))
        a = thumbnail.postproceso(img, {"grano": 2}).tobytes()
        self.assertEqual(a, thumbnail.postproceso(img, {"grano": 2}).tobytes())
        self.assertNotEqual(a, img.tobytes())
