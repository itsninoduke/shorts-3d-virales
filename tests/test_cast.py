"""W04: cara de foto proyectada, seis expresiones, ropa, cuerpo MakeHuman recolocado y gate de cara."""
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))
from pipeline import character_psx as cp  # noqa: E402

BASE_CANDIDATES = [Path(os.environ.get("ASSETS_3D_CACHE", "/nonexistent")) / "mh-base/base.obj",
                   ROOT / "recursos/assets-3d/cache/mh-base/base.obj",
                   ROOT.parent / "W03-assets/recursos/assets-3d/cache/mh-base/base.obj"]
BASE = next((p for p in BASE_CANDIDATES if p.is_file()), None)


def portrait(size=(600, 800), eyes=((200, 300), (400, 300)), mouth=(300, 520)):
    im = Image.new("RGB", size, (190, 150, 120))
    d = ImageDraw.Draw(im)
    for x, y in eyes:
        d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=(10, 10, 70))
    d.rectangle((mouth[0] - 40, mouth[1] - 8, mouth[0] + 40, mouth[1] + 8), fill=(160, 40, 40))
    return im


class FaceTests(unittest.TestCase):
    def test_projection_puts_photo_eyes_and_mouth_on_the_head_landmarks(self):
        eyes = ((200, 300), (400, 300)); mouth = (300, 520)
        flat = cp.project_photo(portrait(eyes=eyes, mouth=mouth), landmarks=(eyes[0], eyes[1], mouth))
        a = np.asarray(flat).astype(int)
        ys, xs = np.nonzero((a[..., 2] > 55) & (a[..., 0] < 30))
        left = xs < cp.ATLAS / 2
        self.assertAlmostEqual(xs[left].mean(), cp.EYE_L[0], delta=6)
        self.assertAlmostEqual(ys[left].mean(), cp.EYE_L[1], delta=6)
        ry, rx = np.nonzero((a[..., 0] > 140) & (a[..., 1] < 70))
        self.assertAlmostEqual(rx.mean(), cp.MOUTH[0], delta=8)
        self.assertLess(abs(ry.mean() - cp.MOUTH[1]), 40)

    def test_rolled_photo_is_leveled(self):
        im = portrait(eyes=((200, 280), (400, 320)), mouth=(310, 530))
        flat = cp.project_photo(im, landmarks=((200, 280), (400, 320), (310, 530)))
        b = np.asarray(flat).astype(int); ys, xs = np.nonzero((b[..., 2] > 55) & (b[..., 0] < 30))
        l, r = xs < 256, xs >= 256
        self.assertLess(abs(ys[l].mean() - ys[r].mean()), 5)

    def test_six_distinct_expressions_keep_the_photo(self):
        atlas, mask = cp.atlas(portrait(), ((200, 300), (400, 300), (300, 520)))
        outs = {e: cp.expression(atlas, e) for e in cp.EXPRESSIONS}
        self.assertEqual(len({o.tobytes() for o in outs.values()}), 6)
        for name, image in outs.items():
            self.assertEqual(image.size, (512, 512))
            diff = np.abs(np.asarray(image, int) - np.asarray(atlas, int)).mean(2)
            self.assertLess(diff[60:130, 150:360].mean(), 6, name)
        self.assertEqual(mask.getpixel((0, 0)), 0)
        self.assertEqual(mask.getpixel((256, 250)), 255)

    def test_create_character_writes_photo_metadata_and_gate(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp); src = root / "p.jpg"; portrait().save(src)
            dest = cp.create_character("ana", src, root, points=(1/3, .375, 2/3, .375, .5, .65))
            meta = json.loads((dest / "character.json").read_text(encoding="utf-8"))
            self.assertIn("foto", meta["face_source"])
            self.assertTrue(meta["piel"].startswith("#") and meta["pelo"].startswith("#"))
            self.assertEqual(cp.gate_cara(["ana"], root), [])
            errors = cp.gate_cara(["ana", "fantasma"], root)
            self.assertEqual(len(errors), 1)
            self.assertIn("fantasma", errors[0]); self.assertIn("character new", errors[0])
            (dest / "susto.png").unlink()
            self.assertTrue(cp.gate_cara(["ana"], root))

    def test_default_style_draws_nothing_and_caricature_does(self):
        atlas, _ = cp.atlas(portrait(), ((200, 300), (400, 300), (300, 520)))
        for name in ("susto", "dolor", "llanto", "sonrisa", "ojos_x"):
            plano = cp.expression(atlas, name, dibujar=False)
            dibujado = cp.expression(atlas, name, dibujar=True)
            self.assertNotEqual(plano.tobytes(), dibujado.tobytes(), name)
        self.assertEqual(len({cp.expression(atlas, n, dibujar=False).tobytes() for n in cp.EXPRESSIONS}), 6)

    def test_gate_rejects_cartoon_expressions_and_accepts_real_photos(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp); src = root / "p.jpg"; portrait().save(src)
            fotos = root / "fotos"; fotos.mkdir()
            for n in cp.EXPRESSIONS[1:]:
                portrait(eyes=((200, 310), (400, 300))).save(fotos / f"{n}.png")
            cp.create_character("real", src, root, expressions_dir=fotos)
            cp.create_character("dibu", src, root, estilo="caricatura")
            cp.create_character("plano", src, root)
            self.assertEqual(cp.gate_cara(["real", "plano"], root), [])
            err = cp.gate_cara(["dibu"], root)
            self.assertTrue(err and "caricatura" in err[0])
            self.assertEqual(json.loads((root / "real/character.json").read_text(encoding="utf-8"))["estilo"], "fotos reales")

    def test_edit_prompt_keeps_person_and_forbids_drawings(self):
        for n in cp.EXPRESSIONS[1:]:
            self.assertIn("no drawings", cp.edit_prompt(n))
            self.assertIn("same lighting", cp.edit_prompt(n))

    def test_points_validation(self):
        with self.assertRaises(ValueError):
            cp.parse_points((0, 0, 1, 1), (10, 10))
        with self.assertRaises(ValueError):
            cp.parse_points((0, 0, 2, 1, 0, 0), (10, 10))


class RopaTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(cp.parse_ropa("traje negro")["prenda"], "traje")
        self.assertEqual(cp.parse_ropa("camisa roja")["color"], cp.COLORS["roja"])
        self.assertEqual(cp.parse_ropa("traje negro")["pantalon"], cp.COLORS["negro"])
        with self.assertRaises(ValueError):
            cp.parse_ropa("zzz qqq")

    def test_ropa_changes_measured_mean_color(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp); src = root / "p.jpg"; portrait().save(src)
            dest = cp.create_character("ana", src, root, ropa_text="camisa roja")
            before = cp.color_medio(Image.open(dest / "camisa.png"))
            cp.ropa("ana", "traje negro", root)
            after = cp.color_medio(Image.open(dest / "camisa.png"))
            self.assertGreater(before[0] - after[0], 60)
            self.assertLess(max(after), 60)
            self.assertEqual(json.loads((dest / "character.json").read_text(encoding="utf-8"))["ropa"]["prenda"], "traje")
            with self.assertRaises(ValueError):
                cp.ropa("nadie", "traje negro", root)

    def test_fold_texture_is_periodic_horizontally(self):
        a = np.asarray(cp.fold_texture("#AD2225", "camisa", size=128), int)
        self.assertLess(np.abs(a[40:90, 0] - a[40:90, -1]).mean(), 12)


@unittest.skipIf(BASE is None, "falta base.obj de MakeHuman (W03)")
class BodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(sys.modules, {"bpy": MagicMock(), "mathutils": MagicMock()}):
            cls.cast = importlib.import_module("blender.cast_psx")
        V, faces, eyes = cls.cast.load_base_full(BASE)
        cls.faces = faces + eyes
        cls.used = sorted({i for f in cls.faces for i in f})
        cls.P0 = V[cls.used]
        cls.mapping = {v: i for i, v in enumerate(cls.used)}

    def test_repose_hangs_arms_and_closes_legs(self):
        P = self.cast.repose(self.P0)
        self.assertAlmostEqual(P[:, 2].max(), 1.76, places=2)
        self.assertGreater(self.P0[:, 0].max(), 0.5)
        self.assertLess(np.abs(P[P[:, 2] < 0.1][:, 0]).max(), 0.2)
        hands = P[(P[:, 2] < 1.0) & (P[:, 2] > 0.7) & (np.abs(P[:, 0]) > .2)]
        self.assertGreater(len(hands), 100)
        self.assertLess(np.abs(P[:, 0]).max(), 0.36)

    def test_simplified_body_budget_and_no_arm_torso_merge(self):
        sk = self.cast.fitted_bones(); P = self.cast.repose(self.P0)
        F = [tuple(self.mapping[i] for i in f) for f in self.faces]
        region = self.cast.regions(P, sk); limb = self.cast.limb_groups(self.P0, self.cast.mesh_bones())
        V, tris, inverse = self.cast.simplify_to_budget(P, F, region, 3600, limb)
        self.assertTrue(1500 <= len(tris) <= 3600, len(tris))
        for group in (1, 2, 3, 4):
            inside = np.unique(inverse[limb == group]); outside = np.unique(inverse[limb != group])
            self.assertEqual(len(np.intersect1d(inside, outside)), 0)

    def test_five_fingers_survive_in_hand_detail(self):
        P = self.cast.repose(self.P0); region = self.cast.regions(P, self.cast.fitted_bones())
        right = P[(region == 2) & (P[:, 0] < 0)]
        ring = right[right[:, 2] < right[:, 2].min() + 0.07]
        self.assertGreater(ring[:, 1].max() - ring[:, 1].min(), 0.03)

    def test_head_slots_photo_front_hair_back(self):
        c = np.array([[0, -.15, 1.62], [0, .05, 1.65], [.09, -.01, 1.6], [0, -.12, 1.72], [.07, -.1, 1.7]])
        n = np.array([[0, -1, 0], [0, 1, 0], [1, 0, 0], [0, -.3, .9], [.6, -.5, .4]], float)
        hair, ear = self.cast.head_slot_masks(c, n)
        self.assertEqual(list(map(bool, hair)), [False, True, False, True, True])
        self.assertEqual(list(map(bool, ear)), [False, False, True, False, False])

    def test_head_uv_matches_atlas_landmarks(self):
        u, v = self.cast.head_uv(np.array([[-.033, -.13, 1.632]]))
        self.assertAlmostEqual(float(u[0]) * cp.ATLAS, cp.EYE_L[0], delta=1)
        self.assertAlmostEqual((1 - float(v[0])) * cp.ATLAS, cp.EYE_L[1], delta=1)


if __name__ == "__main__":
    unittest.main()


class FinishGateFaceTests(unittest.TestCase):
    def _short(self, tmp, calco=True):
        d = Path(tmp) / "corto"; d.mkdir()
        (d / "meta.json").write_text(json.dumps({"formato": "low-poly", **({"calco": {"plan": "x"}} if calco else {})}), encoding="utf-8")
        (d / "plan.json").write_text(json.dumps({"planos": [], "personajes": ["ana", "bea"]}), encoding="utf-8")
        return d

    def test_calco_without_photo_faces_fails_and_with_photos_passes(self):
        import finish_gate
        import character_psx
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, patch.object(character_psx, "ROOT", Path(tmp)):
            d = self._short(tmp)
            errores = finish_gate.check_caras(d)
            self.assertEqual(len(errores), 2)
            src = Path(tmp) / "p.jpg"; portrait().save(src)
            for n in ("ana", "bea"):
                cp.create_character(n, src, Path(tmp) / "recursos/psx/personajes")
            self.assertEqual(finish_gate.check_caras(d), [])

    def test_non_calco_is_not_blocked(self):
        import finish_gate
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            self.assertEqual(finish_gate.check_caras(self._short(tmp, calco=False)), [])
