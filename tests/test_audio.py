"""W06: plan de SFX, densidad, límite bajo la voz, stems, diálogo con speaker, filtro crujiente, licencias."""
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import guion_dialogo  # noqa: E402
import mix_audio  # noqa: E402
import qa_audio  # noqa: E402
import sfx_plan  # noqa: E402

LIB = sfx_plan.cargar_libreria()


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def tono(ruta, freq, dur, vol=0.5):
    ff("-f", "lavfi", "-i", f"sine=f={freq}:d={dur}:r=44100", "-af", f"volume={vol}", str(ruta))


class PlanSfx(unittest.TestCase):
    def test_tres_eventos_tres_hits_en_su_tiempo(self):
        plan = [{"start_s": 0, "end_s": 10, "eventos": [{"time": 1.0, "sfx": "pop"}, {"time": 4.5, "sfx": "bonk"},
                                                      {"cuadro": 210, "sfx": "zap"}]}]
        h = sfx_plan.construir_hits(plan, [], "3d-animado", 10, fps=30, libreria=LIB)
        ev = [x for x in h if x["motivo"].startswith("evento")]
        self.assertEqual([round(x["time"], 2) for x in ev], [1.0, 4.5, 7.0])
        self.assertEqual(len(ev), 3)

    def _plan(self, n, seg):
        return [{"start_s": i * seg, "end_s": (i + 1) * seg} for i in range(n)]

    def test_densidad_roblox_y_cartoon(self):
        h = sfx_plan.construir_hits(self._plan(20, 2.5), [], "roblox", 50.0, libreria=LIB)
        self.assertGreaterEqual(len(h) / 50.0, 0.8)
        # whoosh en cada corte (19 cortes)
        self.assertGreaterEqual(sum(1 for x in h if x["tag"] == "whoosh"), 19)
        c = sfx_plan.construir_hits(self._plan(12, 5), [], "cartoon", 60.0, libreria=LIB)
        self.assertGreaterEqual(len(c), 15)   # >= 1 cada 4 s

    def test_plan_por_palabras_y_palabra_clave(self):
        pal = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(
            "mira el corazón late y el nervio manda una señal".split())]
        plan = [{"start_word": 0, "end_word": 9, "cam_type": "fija"}]
        h = sfx_plan.construir_hits(plan, pal, "low-poly", None, libreria=LIB)
        tags = {x["tag"] for x in h}
        self.assertIn("heartbeat", tags)
        self.assertIn("zap", tags)

    def test_sin_hits_repetidos_pegados(self):
        h = sfx_plan.construir_hits(self._plan(20, 2.5), [], "roblox", 50.0, libreria=LIB)
        for a, b in zip(h, h[1:]):
            self.assertGreater(b["time"] - a["time"], 0.0)
            self.assertFalse(a["file"] == b["file"] and b["time"] - a["time"] < 0.15)

    def test_sfx_no_tapa_la_voz(self):
        with tempfile.TemporaryDirectory() as t:
            voz = Path(t) / "voz.wav"
            tono(voz, 220, 2, 0.1)           # pico ~ -20 dBFS
            hits = [{"file": "musical/impact_01.wav", "time": 0.5, "gain": 0, "tag": "impact"}]
            sfx_plan.limitar_a_voz(hits, voz)
            pv = sfx_plan.pico_db(voz)
            ps = sfx_plan.pico_db(sfx_plan.SFX_DIR / hits[0]["file"]) + hits[0]["gain"]
            self.assertLessEqual(ps, pv - 6 + 0.2)

    def test_escribir_crea_hits_y_creditos_ccby(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            tono(d / "voz.wav", 200, 6, 0.3)
            (d / "plan.json").write_text(json.dumps([{"start_s": 0, "end_s": 3, "sfx": [
                "../sfx-ccby/ui/success_01.mp3"]}, {"start_s": 3, "end_s": 6}]), encoding="utf-8")
            (d / "meta.json").write_text(json.dumps({"formato": "roblox"}), encoding="utf-8")
            hits, dur = sfx_plan.escribir(d)
            self.assertTrue((d / "sfx_hits.json").exists())
            self.assertIn("success_01", (d / "sfx_creditos.txt").read_text(encoding="utf-8"))
            self.assertIn("LittleRobotSoundFactory", (d / "sfx_creditos.txt").read_text(encoding="utf-8"))

    def test_sfx_desde_texto_receta(self):
        with tempfile.TemporaryDirectory() as t:
            r = sfx_plan.sfx_desde_texto("latido de corazón", Path(t) / "x.wav", 1.0, usar_fish=False)
            self.assertEqual(r["origen"], "receta")
            self.assertEqual(r["tag"], "heartbeat")
            self.assertTrue((Path(t) / "x.wav").exists())


class Mezcla(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        # voz sintética tipo habla: tono modulado
        ff("-f", "lavfi", "-i", "sine=f=180:d=6:r=44100", "-af", "tremolo=f=4:d=0.8,volume=0.3", str(t / "voz.wav"))
        ff("-f", "lavfi", "-i", "sine=f=330:d=6:r=44100", "-af", "volume=0.2", str(t / "musica.wav"))
        (t / "hits.json").write_text(json.dumps([
            {"file": "transiciones/whoosh_01.wav", "time": 0.5, "gain": -7},
            {"file": "ui/pop_01.wav", "time": 2.0, "gain": -8},
            {"file": "foley/bonk_01.wav", "time": 3.5, "gain": -6}]), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def mezclar(self, *extra):
        t = Path(self.tmp.name)
        r = subprocess.run([sys.executable, str(ROOT / "pipeline/mix_audio.py"), str(t / "voz.wav"),
                            "--music", str(t / "musica.wav"), "--sfx", str(t / "hits.json"),
                            "-o", str(t / "mix.wav"), *extra], capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        return t / "mix.wav"

    def test_master_por_formato(self):
        self.assertAlmostEqual(mix_audio.measure_lufs(self.mezclar()), -10.4, delta=0.5)   # sin perfil: por defecto
        self.assertAlmostEqual(mix_audio.measure_lufs(self.mezclar("--perfil", "low-poly")), -15, delta=0.5)
        self.assertAlmostEqual(mix_audio.measure_lufs(self.mezclar("--perfil", "roblox")), -14, delta=0.5)
        self.assertAlmostEqual(mix_audio.measure_lufs(self.mezclar("--perfil", "cartoon")), -15, delta=0.5)
        self.assertLessEqual(mix_audio.measure_true_peak(Path(self.tmp.name) / "mix.wav"), -1.0)
        self.assertAlmostEqual(mix_audio.measure_lufs(self.mezclar("--lufs", "-14")), -14.0, delta=0.5)

    def test_informacional_mono_sin_musica(self):
        mix = self.mezclar("--perfil", "informacional-corte")
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels", "-of", "csv=p=0", str(mix)],
                           capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(r.stdout.strip(), "1")
        self.assertAlmostEqual(mix_audio.measure_lufs(mix), -14, delta=0.5)

    def test_efecto_voz_internet_viejo_en_low_poly(self):
        import guion_dialogo
        mix = self.mezclar("--perfil", "low-poly")      # perfil con efecto_voz: la mezcla corre y mide -15
        self.assertAlmostEqual(mix_audio.measure_lufs(mix), -15, delta=0.5)
        self.assertIn("equalizer=f=1000", guion_dialogo.cadena_voz("internet_viejo"))
        self.assertNotIn("lowpass=f=3400", guion_dialogo.cadena_voz("internet_viejo"))   # no es el 300-3400 de G06

    def test_stems_suman_mix(self):
        t = Path(self.tmp.name)
        mix = self.mezclar("--stems", str(t / "stems"), "--perfil", "roblox")
        archivos = [t / "stems/voice.wav", t / "stems/music.wav", *sorted((t / "stems/sfx").glob("*.wav"))]
        self.assertEqual(len(archivos), 5)            # 1 voz + 1 música + 3 SFX
        self.assertTrue((t / "stems/sfx/01_whoosh_01.wav").exists())
        suma = mix_audio.suma_lufs(t / "stems", [("x", str(a.relative_to(t / "stems"))[:-4]) for a in archivos])
        self.assertAlmostEqual(suma, mix_audio.measure_lufs(mix), delta=0.5)
        dur = mix_audio.get_duration(mix)
        for a in archivos:
            self.assertAlmostEqual(mix_audio.get_duration(a), dur, delta=0.1)

    def test_crujiente_recorta_20db(self):
        t = Path(self.tmp.name)
        ff("-f", "lavfi", "-i", "anoisesrc=d=3:c=white:a=0.5:r=44100", str(t / "ruido.wav"))
        ff("-i", str(t / "ruido.wav"), "-af", guion_dialogo.EFECTOS["crujiente"], str(t / "ruido_c.wav"))

        def banda(f):
            r = subprocess.run(["ffmpeg", "-i", str(f), "-af", "highpass=f=4500,lowpass=f=8000,volumedetect",
                                "-f", "null", "-"], capture_output=True, encoding="utf-8", text=True)
            return float(re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr).group(1))
        self.assertGreaterEqual(banda(t / "ruido.wav") - banda(t / "ruido_c.wav"), 20)


class QaAudio(unittest.TestCase):
    def _short(self, t, music_vol):
        d = Path(t)
        (d / "mix_stems/sfx").mkdir(parents=True)
        # voz con energía en 2 kHz; música en la misma banda
        ff("-f", "lavfi", "-i", "sine=f=2000:d=4:r=48000", "-af", "volume=0.3,tremolo=f=3:d=0.5,pan=stereo|c0=c0|c1=c0", str(d / "mix_stems/voice.wav"))
        ff("-f", "lavfi", "-i", "sine=f=2500:d=4:r=48000", "-af", f"volume={music_vol},pan=stereo|c0=c0|c1=c0", str(d / "mix_stems/music.wav"))
        ff("-i", str(d / "mix_stems/voice.wav"), "-i", str(d / "mix_stems/music.wav"), "-filter_complex",
           "amix=inputs=2:normalize=0", str(d / "mix.wav"))
        (d / "sfx_hits.json").write_text("[]", encoding="utf-8")
        (d / "meta.json").write_text(json.dumps({"formato": "cartoon"}), encoding="utf-8")
        return d

    def test_musica_baja_pasa_y_musica_fuerte_falla(self):
        with tempfile.TemporaryDirectory() as t:
            r = qa_audio.qa(self._short(t, 0.02))
            self.assertTrue(r["voz_1_4k"]["share_10db"] >= 0.85 and r["mono_perdida_db"] <= 1.5, r)
            self.assertEqual(r["master"]["objetivo"], -15)
            self.assertLess(r["mono_perdida_db"], 0.5)
        with tempfile.TemporaryDirectory() as t:
            r = qa_audio.qa(self._short(t, 0.3))
            self.assertFalse(r["pasa"])
            self.assertLess(r["voz_1_4k"]["share_10db"], 0.85)


class Perfiles(unittest.TestCase):
    def test_dianas_por_formato(self):
        esperado = {"low-poly": -15, "roblox": -14, "cartoon": -15, "3d-documental": -15, "3d-animado": -15,
                    "informacional-corte": -14, "formato-desconocido": -10.4}
        for f, v in esperado.items():
            self.assertEqual(sfx_plan.perfil(f)["target_lufs"], v, f)
        self.assertTrue(sfx_plan.perfil("informacional-corte")["mono"])
        self.assertEqual(sfx_plan.perfil("3d-animado")["tp_max_db"], -1.5)

    def test_3d_animado_whoosh_por_corte_y_riser(self):
        plan = [{"start_s": i * 6, "end_s": i * 6 + 6} for i in range(5)]
        h = sfx_plan.construir_hits(plan, [], "3d-animado", 30, libreria=LIB)
        self.assertGreaterEqual(sum(1 for x in h if x["tag"] == "whoosh"), 4)
        riser = [x for x in h if x["tag"] == "riser"][0]
        self.assertAlmostEqual(riser["time"], 24 - 1.45, places=2)

    def test_low_poly_33_por_minuto_con_42_por_ciento_whoosh(self):
        plan = [{"start_s": i * 3, "end_s": i * 3 + 3, "cam_type": "fija"} for i in range(20)]
        h = sfx_plan.construir_hits(plan, [], "low-poly", 60, libreria=LIB)
        self.assertGreaterEqual(len(h), 33)
        self.assertGreaterEqual(sum(1 for x in h if x["tag"] == "whoosh") / len(h), 0.35)
        self.assertTrue(all(abs(x["pan"]) == 0.1 for x in h if "pan" in x and not x.get("hero")))

    def test_roblox_densidad_del_calco(self):
        plan = [{"start_s": i * 1.0, "end_s": i * 1.0 + 1.0} for i in range(37)]
        h = sfx_plan.construir_hits(plan, [], "roblox", 37, libreria=LIB)
        self.assertGreaterEqual(len(h), 44)     # ~46 en 37 s


class Colocacion(unittest.TestCase):
    def test_pan_y_distancia(self):
        c = mix_audio.colocacion({"pan": 0.6, "dist": "far"})
        self.assertIn("lowpass=f=5000", c)
        self.assertIn("-10.5dB", c)
        self.assertNotIn("lowpass", mix_audio.colocacion({}))
        # tope +-0,6
        self.assertEqual(mix_audio.colocacion({"pan": 5}), mix_audio.colocacion({"pan": 0.6}))

    def test_x_de_pantalla_a_pan_y_heroes(self):
        plan = [{"start_s": 0, "end_s": 4, "x": 1.0, "sfx": ["impacto"]}, {"start_s": 4, "end_s": 8, "x": 0.25, "sfx": ["bonk"]}]
        h = sfx_plan.construir_hits(plan, [], "cartoon", 8, libreria=LIB)
        imp = [x for x in h if x["tag"] == "impact"][0]
        self.assertTrue(imp.get("hero"))
        self.assertEqual(imp["pan"], 0.15)      # 0,3 de pantalla, mitad por ser hero
        self.assertLessEqual(sum(1 for x in h if x.get("hero")), 3)

    def test_cartoon_sin_whoosh_por_corte_ni_documental_en_camara(self):
        plan = [{"start_s": i * 3, "end_s": i * 3 + 3, "cam_type": "fija"} for i in range(6)]
        h = sfx_plan.construir_hits(plan, [], "cartoon", 18, libreria=LIB)
        self.assertFalse(any(x["motivo"].startswith("corte") for x in h))
        plan = [{"start_s": i * 3, "end_s": i * 3 + 3, "cam_type": "dolly"} for i in range(6)]
        h = sfx_plan.construir_hits(plan, [], "3d-documental", 18, libreria=LIB)
        self.assertFalse(any(x["tag"] == "whoosh" for x in h))


class Dialogo(unittest.TestCase):
    GUION = ('>> MAMA: "Hijo a cenar ya mismo."\n>> NOOB: "Cinco minutos más por favor."\n'
             '>> HACKER: "Ya hackeé tu juego."\n')

    def test_tres_roles_tres_voces_y_speaker_100(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            segs = guion_dialogo.parsear(self.GUION)
            self.assertEqual(guion_dialogo.personajes(segs), ["MAMA", "NOOB", "HACKER"])
            (d / "voces.json").write_text(json.dumps({
                "MAMA": {"voice_id": "v1"}, "NOOB": {"voice_id": "v2"}, "HACKER": {"voice_id": "v3", "efecto": "distorsion"}}), encoding="utf-8")
            voces = guion_dialogo.cargar_voces(d, segs, "defecto")
            usadas = []

            def falso_tts(texto, voice, ruta):
                usadas.append(voice)
                tono(ruta, {"v1": 300, "v2": 500, "v3": 150}[voice], 0.4 + 0.05 * len(texto.split()))
            lista = guion_dialogo.sintetizar(segs, voces, d, falso_tts, d / "voz.wav")
            self.assertEqual(usadas, ["v1", "v2", "v3"])
            self.assertEqual(len(lista), 3)
            self.assertLess(lista[0]["end"], lista[1]["start"])
            # words.json como lo dejaría Whisper (con una palabra mal escuchada)
            pal = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.2} for i, w in enumerate(
                "hijo a cenar ya mismo cinco minutos mas por favor ya hackee tu juegos".split())]
            guion_dialogo.asignar_speakers(pal, segs)
            self.assertTrue(all(p.get("speaker") for p in pal))
            self.assertEqual(pal[0]["speaker"], "MAMA")
            self.assertEqual(pal[6]["speaker"], "NOOB")
            self.assertEqual(pal[-1]["speaker"], "HACKER")

    def test_fish_tts_modo_dialogo_y_voz_propia(self):
        import fish_tts
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "say.txt").write_text(self.GUION, encoding="utf-8")
            tono(d / "mi.wav", 200, 1.0)
            with patch.object(sys, "argv", ["fish_tts.py", str(d / "say.txt"), "--voz-propia", str(d / "mi.wav")]):
                fish_tts.main()
            self.assertTrue((d / "voz.wav").exists())

    def test_el_aviso_de_palabras_es_el_de_su_formato(self):
        """150 palabras: demasiadas para un low-poly (96), bien para un cartoon (190) y para un documental, que dura minutos."""
        import contextlib, io, fish_tts
        for formato, avisa in (("low-poly", True), ("cartoon", False), ("3d-documental", False)):
            with self.subTest(formato=formato), tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()) as salida:
                d = Path(t)
                (d / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
                (d / "say.txt").write_text("palabra " * 150, encoding="utf-8")
                with patch.object(sys, "argv", ["fish_tts.py", str(d / "say.txt"), "--en-seco"]):
                    fish_tts.main()
                self.assertEqual("máximo recomendado" in salida.getvalue(), avisa, salida.getvalue())

    def test_personaje_con_aire_y_fuerte_mas_2_db(self):
        guion = 'NARRADOR: "Todo estaba muy tranquilo en la casa hoy."\n>> MAMA: "¡A cenar ya!"\n>> NOOB: "Voy despacio mamá."\n'
        segs = guion_dialogo.parsear(guion.replace("NARRADOR:", ">> NARRADOR:"))
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            voces = guion_dialogo.cargar_voces(d, segs, "v")
            for k in voces:
                voces[k]["voice_id"] = k

            def tts(texto, voice, ruta):
                tono(ruta, 300 if voice == "NARRADOR" else 400, 1.0, 0.4 if voice == "NARRADOR" else 0.1)
            lista = guion_dialogo.sintetizar(segs, voces, d, tts, d / "voz.wav")
            self.assertEqual([x["fuerte"] for x in lista], [False, True, False])
            self.assertAlmostEqual(lista[1]["start"] - lista[0]["end"], 0.12, places=2)     # 0,12 s de aire antes
            self.assertAlmostEqual(lista[2]["start"] - lista[1]["end"], 0.24, places=2)     # después + antes del siguiente
            l = [guion_dialogo._lufs(d / "_voz_trozos" / f"{i:03d}.wav") for i in range(3)]
            self.assertAlmostEqual(l[2], l[0], delta=1.0)         # RMS igualado al narrador
            self.assertAlmostEqual(l[1] - l[2], 2.0, delta=1.0)   # +2 dB la gritada

    def test_modo_dialogo_detectado(self):
        self.assertTrue(guion_dialogo.es_dialogo(self.GUION))
        self.assertFalse(guion_dialogo.es_dialogo("Una frase normal."))


class Licencias(unittest.TestCase):
    def test_cada_sfx_tiene_ficha_y_ccby_fuera_de_cc0(self):
        reg = json.loads((ROOT / "recursos/licencias.d/W06.json").read_text(encoding="utf-8"))["assets"]
        archivos = {a["archivo"] for a in reg.values()}
        base = ROOT / "recursos"
        for ruta in list((base / "sfx-cc0").rglob("*.wav")) + list((base / "sfx-cc0").rglob("*.mp3")) + \
                list((base / "sfx-ccby").rglob("*.mp3")):
            self.assertIn(str(ruta.relative_to(ROOT)), archivos, f"SFX sin ficha de licencia: {ruta}")
            self.assertTrue(ruta.exists())
        for a in reg.values():
            if "sfx-cc0" in a["archivo"]:
                self.assertEqual(a["licencia"], "CC0-1.0")
            if a["licencia"] == "CC-BY-4.0":
                self.assertIn("sfx-ccby", a["archivo"])
                self.assertTrue(a["atribucion"] and a["requiere_credito"])
        self.assertEqual(list((base / "sfx-cc0").rglob("*.mp3")), [])

    def test_libreria_y_referencias_existen(self):
        lista = json.loads((ROOT / "recursos/sfx-cc0/sfx_list.json").read_text(encoding="utf-8"))
        for items in lista["categories"].values():
            for it in items:
                self.assertTrue((ROOT / "recursos/sfx-cc0" / it["file"]).exists(), it["file"])
        rob = json.loads((ROOT / "recursos/roblox_sfx.json").read_text(encoding="utf-8"))
        for cat in rob["categories"].values():
            for c in cat["clips"]:
                self.assertTrue((ROOT / "recursos/sfx-cc0" / c["ref"]).exists(), c["ref"])


if __name__ == "__main__":
    unittest.main()
