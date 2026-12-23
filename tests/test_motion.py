"""W10: biblioteca de movimiento, búsqueda por texto, tomas por semilla, retarget y suelo."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))
from pipeline import motion  # noqa: E402


class IndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((ROOT / "recursos/motion/indice.json").read_text(encoding="utf-8"))

    def test_index_on_disk_matches_generator(self):
        self.assertEqual(self.index, json.loads(json.dumps(motion.construir_indice())))

    def test_at_least_200_clips_with_full_cards(self):
        self.assertGreaterEqual(self.index["total"], 200)
        self.assertEqual(self.index["total"], len(self.index["clips"]))
        for clip in self.index["clips"]:
            for key in ("nombre", "categoria", "descripcion", "segundos", "cuadros", "etiquetas", "emocion",
                        "cara", "bucle", "mueve_m", "aire", "inicio_activo", "claves"):
                self.assertIn(key, clip, clip["nombre"])
            self.assertEqual(clip["cuadros"], round(clip["segundos"] * 30))
            for _, pose, *_ in clip["claves"]:
                self.assertIn(pose, motion.POSES)

    def test_twelve_categories_plus_oficios_with_the_planned_counts(self):
        expected = {"cotidiano": 28, "hablar": 20, "dolor": 18, "caminar": 18, "contento": 16, "grosero": 16,
                    "asustado": 16, "sentado": 16, "triste": 14, "caida": 14, "salto": 12, "comer": 12}
        for categoria, n in expected.items():
            self.assertEqual(self.index["categorias"][categoria], n)
        self.assertGreaterEqual(self.index["categorias"]["oficio"], 20)

    def test_oficios_cover_the_trades(self):
        etiquetas = {e for c in self.index["clips"] if c["categoria"] == "oficio" for e in c["etiquetas"]}
        for oficio in ("cavar", "palear", "soldar", "operar", "inspeccionar", "cargar", "senal"):
            self.assertIn(oficio, etiquetas)

    def test_names_are_unique(self):
        names = [c["nombre"] for c in self.index["clips"]]
        self.assertEqual(len(names), len(set(names)))


class SearchTests(unittest.TestCase):
    def test_se_agacha_maps_to_agachado(self):
        top = motion.buscar("se agacha", n=3)[0]
        self.assertIn("agachado", top["etiquetas"])
        self.assertEqual(top["base"], "agacharse")

    def test_text_selector_examples(self):
        casos = {"cava con la pala": "cavar", "corre asustado": "huir_corriendo", "llora": "llorar",
                 "suelda la pieza": "soldar", "salta": "saltar", "se sienta en la silla": "sentarse",
                 "bebe un vaso": "beber", "levanta la caja pesada": "levantar_peso", "señala con el dedo": "senalar_con_dedo"}
        for frase, esperado in casos.items():
            self.assertEqual(motion.buscar(frase, n=1)[0]["base"], esperado, frase)

    def test_no_match_returns_empty(self):
        self.assertEqual(motion.buscar("zzzz qqqq"), [])

    def test_accents_and_conjugations_do_not_matter(self):
        self.assertEqual(motion.buscar("sueldan")[0]["base"], motion.buscar("soldar")[0]["base"])
        self.assertEqual(motion.buscar("Se Agachó")[0]["base"], "agacharse")


class BakeTests(unittest.TestCase):
    def setUp(self):
        self.clip = motion.buscar("se agacha", n=1)[0]

    def test_three_takes_differ_by_seed(self):
        takes = [motion.hornear(self.clip, s) for s in (1, 2, 3)]
        self.assertEqual(len({json.dumps(t["joints"]["thigh.L"]) for t in takes}), 3)
        self.assertEqual(motion.hornear(self.clip, 1), motion.hornear(self.clip, 1))   # misma semilla, mismo resultado

    def test_every_joint_has_one_rotation_per_frame(self):
        b = motion.hornear(self.clip, 1)
        for joint in motion.JOINTS:
            self.assertEqual(len(b["joints"][joint]), b["cuadros"])
        self.assertEqual(len(b["root"]), b["cuadros"])

    def test_gesture_curve_has_anticipation_overshoot_and_settles_by_frame_12(self):
        f0, f1 = 10, 19                                  # gesto de 9 cuadros: 3 de anticipación y 6 hasta el pico
        valores = [motion.curva_gesto(f, f0, f1) for f in range(f0, f0 + 13)]
        self.assertLess(min(valores), -0.02)             # retroceso antes de arrancar
        self.assertAlmostEqual(max(valores), motion.SOBREPASO, places=2)
        self.assertAlmostEqual(valores[-1], 1.0, places=3)   # asentado
        self.assertEqual(motion.VENTANA, 12)
        self.assertAlmostEqual(motion.curva_gesto(f1 + 3, f0, f1), 1.0, places=3)

    def test_last_pose_is_held_at_the_end(self):
        b = motion.hornear(self.clip, 0)
        self.assertEqual(b["joints"]["thigh.L"][-1], b["joints"]["thigh.L"][-2])

    def test_mirror_swaps_sides(self):
        izq = motion.espejo_pose(motion.POSES["senalar"])
        self.assertIn("upper_arm.L", izq)
        self.assertNotIn("upper_arm.R", izq)
        self.assertEqual(motion.espejo_pose(izq), motion.POSES["senalar"])


class RetargetAndGroundTests(unittest.TestCase):
    def test_every_rig_maps_to_existing_bones_and_keeps_the_frames(self):
        b = motion.hornear(motion.buscar("camina", n=1)[0], 1)
        for rig in motion.RIGS:
            out = motion.retarget_clip(b, rig)
            self.assertTrue(out, rig)
            for hueso, serie in out.items():
                self.assertEqual(len(serie), b["cuadros"], (rig, hueso))

    def test_r6_merges_spine_and_chest_into_the_torso(self):
        b = motion.hornear(motion.buscar("se agacha", n=1)[0], 1)
        out = motion.retarget_clip(b, "r6")
        self.assertEqual(set(out), {"Torso", "Head", "Left Arm", "Right Arm", "Left Leg", "Right Leg"})

    def test_unknown_rig(self):
        with self.assertRaises(ValueError):
            motion.retarget_clip(motion.hornear(motion.buscar("camina", n=1)[0]), "nave")

    def test_feet_stay_on_the_ground_when_crouching_and_sitting(self):
        for frase in ("se agacha", "se sienta", "camina", "cava"):
            clip = motion.buscar(frase, n=1)[0]
            for rig in ("humano_lowpoly", "r6", "palitos", "humano_realista"):
                b = motion.anclar_al_suelo(motion.hornear(clip, 2), rig)
                for h in motion.altura_pies(b, rig):
                    self.assertAlmostEqual(h, 0.0, delta=0.002, msg=(frase, rig))

    def test_crouch_lowers_the_hips_and_standing_does_not(self):
        crouch = motion.anclar_al_suelo(motion.hornear(motion.buscar("se agacha", n=1)[0], 1))
        self.assertLess(min(z for _, _, z in crouch["root"]), -.15)
        self.assertAlmostEqual(crouch["root"][0][2], 0.0, delta=.005)

    def test_airborne_never_goes_below_the_floor_but_can_leave_it(self):
        b = motion.anclar_al_suelo(motion.hornear(motion.buscar("salta", n=1)[0], 1))
        alturas = motion.altura_pies(b)
        self.assertGreaterEqual(min(alturas), -0.002)
        self.assertGreater(max(alturas), .15)

    def test_lying_clip_is_not_snapped(self):
        clip = motion.buscar("se desmaya", n=1)[0]
        b = motion.hornear(clip, 1)
        self.assertEqual(motion.anclar_al_suelo(b)["root"], b["root"])


class FaceLifeTests(unittest.TestCase):
    def test_cartoon_blink_every_2_to_3_seconds_for_4_frames(self):
        marcas = motion.parpadeos(600, "caricatura", semilla=3)
        grupos, actual = [], [marcas[0]]
        for m in marcas[1:]:
            if m == actual[-1] + 1:
                actual.append(m)
            else:
                grupos.append(actual); actual = [m]
        grupos.append(actual)
        self.assertTrue(all(len(g) == 4 for g in grupos[:-1]))
        for a, b in zip(grupos, grupos[1:]):
            self.assertTrue(60 <= b[0] - a[-1] - 1 + 1 <= 95, (a, b))

    def test_roblox_blink_is_three_frames_first_between_8_and_22_then_40_to_70(self):
        marcas = motion.parpadeos(900, "roblox", semilla=5)
        self.assertTrue(8 <= marcas[0] <= 22)
        grupos, actual = [], [marcas[0]]
        for m in marcas[1:]:
            if m == actual[-1] + 1:
                actual.append(m)
            else:
                grupos.append(actual); actual = [m]
        grupos.append(actual)
        self.assertTrue(all(len(g) == 3 for g in grupos[:-1]))
        for a, b in zip(grupos, grupos[1:]):
            self.assertTrue(40 <= b[0] - a[-1] - 1 <= 70)

    def test_face_changes_are_spaced(self):
        cambios = motion.cambios_de_cara(600, ["neutra", "susto", "dolor", "llanto"], "caricatura", 1)
        for a, b in zip(cambios, cambios[1:]):
            self.assertGreaterEqual(b[0] - a[0], 60)
        rb = motion.cambios_de_cara(300, ["a", "b", "c", "d"], "roblox", 1)
        for a, b in zip(rb, rb[1:]):
            self.assertGreaterEqual(b[0] - a[0], 9)


class CommandTests(unittest.TestCase):
    def _studio(self, tmp):
        studio = MagicMock()
        studio.slug_dir.return_value = Path(tmp)
        return studio

    def _args(self, **kw):
        base = dict(slug="demo", descripcion="se agacha", tomas=3, rig="humano_lowpoly", listar=False,
                    categoria=None, generar=False)
        base.update(kw)
        return MagicMock(**base)

    def test_command_writes_three_takes(self):
        from pipeline.cmds import motion as cmd
        with tempfile.TemporaryDirectory() as tmp:
            cmd.run(self._args(), self._studio(tmp))
            files = sorted((Path(tmp) / "motion").glob("*.json"))
            self.assertEqual(len(files), 3)
            data = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertEqual(data["clip"], "agacharse")
            self.assertIn("retarget", data)

    def test_listar_reports_the_total(self):
        from pipeline.cmds import motion as cmd
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd.run(self._args(listar=True), self._studio("."))
        salida = buf.getvalue()
        self.assertIn("228 en la biblioteca", salida)

    def test_no_match_exits(self):
        from pipeline.cmds import motion as cmd
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit):
            cmd.run(self._args(descripcion="zzzz qqqq"), self._studio(tmp))

    def test_generador_local_warns_without_gpu(self):
        with self.assertRaises(RuntimeError) as ctx:
            motion.generador_local("se agacha")
        self.assertIn("Sin GPU local", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
