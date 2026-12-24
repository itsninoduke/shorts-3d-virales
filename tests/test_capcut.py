"""W09: exportación a CapCut con un short sintético (ffmpeg real, mezcla W06 real)."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import capcut_export  # noqa: E402

FPS = 30


def ff(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)


def hacer_short(t, formato="low-poly", sin_frames=True):
    d = Path(t) / "corto"
    d.mkdir()
    ff("-f", "lavfi", "-i", "sine=f=200:d=6:r=44100", "-af", "tremolo=f=4:d=0.8,volume=0.3", str(d / "voz_cut.wav"))
    ff("-f", "lavfi", "-i", "sine=f=330:d=6:r=44100", "-af", "volume=0.2", str(d / "musica.wav"))
    (d / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
    hits = [{"file": "transiciones/whoosh_01.wav", "time": 0.5, "gain": -7, "tag": "whoosh", "motivo": "corte"},
            {"file": "ui/pop_01.wav", "time": 2.0, "gain": -8, "tag": "pop", "motivo": "x"},
            {"file": "foley/bonk_01.wav", "time": 3.5, "gain": -6, "tag": "knock", "motivo": "y"}]
    (d / "sfx_hits.json").write_text(json.dumps(hits), encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "pipeline/mix_audio.py"), str(d / "voz_cut.wav"), "--music", str(d / "musica.wav"),
                        "--sfx", str(d / "sfx_hits.json"), "--perfil", formato, "--stems", str(d / "mix_stems"), "-o", str(d / "mix.wav")],
                       capture_output=True, encoding="utf-8", text=True)
    assert r.returncode == 0, r.stderr[-400:]
    # video 270x480 a 30 fps con subtítulo quemado simulado, y los cuadros sin subtítulo
    (d / "frames").mkdir()
    ff("-f", "lavfi", "-i", f"testsrc2=s=270x480:r={FPS}:d=6.5", str(d / "frames" / "frame_%04d.png"))
    ff("-framerate", str(FPS), "-i", str(d / "frames" / "frame_%04d.png"), "-i", str(d / "mix.wav"),
       "-vf", "scale=1080:1920:flags=neighbor,drawbox=x=100:y=1500:w=240:h=80:color=white:t=fill",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(d / "corto_final.mp4"))
    return d


class CapCut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = hacer_short(cls.tmp.name)
        cls.m = capcut_export.exportar(cls.d)
        cls.cc = cls.d / "capcut"
        cls.nombre = "corto - sound layers"
        cls.info = json.loads((cls.cc / "draft" / cls.nombre / "draft_info.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_archivos_y_json_validos(self):
        for f in ("capcut_manifest.json", "sfx_timeline.csv", "LEEME.md"):
            self.assertTrue((self.cc / f).exists(), f)
        for f in ("draft_info.json", "draft_info.json.bak", "draft_meta_info.json", "draft_virtual_store.json", "timeline_layout.json"):
            json.loads((self.cc / "draft" / self.nombre / f).read_text(encoding="utf-8"))
        self.assertIn("Plan B", (self.cc / "LEEME.md").read_text(encoding="utf-8").replace("plan B", "Plan B"))
        for k in ("video_con_subs", "video_sin_subs", "voz", "musica"):
            self.assertTrue((self.cc / self.m["media"][k]).exists(), k)

    def test_cada_material_existe(self):
        for v in self.info["materials"]["videos"] + self.info["materials"]["audios"]:
            self.assertTrue(Path(v["path"]).is_file(), v["path"])
        meta = json.loads((self.cc / "draft" / self.nombre / "draft_meta_info.json").read_text(encoding="utf-8"))
        for ent in meta["draft_materials"][0]["value"]:
            self.assertTrue(Path(ent["file_Path"]).is_file())

    def test_pistas_y_clips(self):
        audio = [t for t in self.info["tracks"] if t["type"] == "audio"]
        clips = sum(len(t["segments"]) for t in audio)
        self.assertEqual(clips, 1 + 1 + 3)                    # 1 voz + 1 música + nº de SFX
        self.assertEqual(self.m["pistas"]["clips_audio"], 5)
        self.assertEqual([t["name"] for t in audio][:2], ["Voz", "Música"])
        self.assertEqual(sum(1 for t in self.info["tracks"] if t["type"] == "video"), 1)
        video_seg = [t for t in self.info["tracks"] if t["type"] == "video"][0]["segments"][0]
        self.assertEqual(video_seg["volume"], 0.0)            # imagen muda
        self.assertEqual(self.info["canvas_config"]["width"], 1080)
        self.assertEqual(self.info["fps"], 30.0)
        # cada segmento apunta a un material que existe
        ids = {m["id"] for k in ("videos", "audios") for m in self.info["materials"][k]}
        for t in self.info["tracks"]:
            for s in t["segments"]:
                self.assertIn(s["material_id"], ids)
                for ref in s["extra_material_refs"]:
                    self.assertTrue(any(ref == x["id"] for lst in self.info["materials"].values() for x in lst if isinstance(x, dict)))

    def test_tiempos_a_un_cuadro(self):
        sfx = [t for t in self.info["tracks"] if t["name"].startswith("SFX")]
        segs = sorted((s for t in sfx for s in t["segments"]), key=lambda s: s["target_timerange"]["start"])
        for s, t in zip(segs, (0.5, 2.0, 3.5)):
            self.assertLessEqual(abs(s["target_timerange"]["start"] - t * 1e6), 1e6 / FPS)
        with open(self.cc / "sfx_timeline.csv", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        self.assertEqual([float(f["tiempo_s"]) for f in filas], [0.5, 2.0, 3.5])
        self.assertEqual([int(f["cuadro"]) for f in filas], [15, 60, 105])

    def test_video_sin_subs_y_mudo(self):
        self.assertTrue(self.m["media"]["video_sin_subs_real"])
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,r_frame_rate", "-of", "csv=p=0",
                            str(self.cc / "media/video_sin_subs.mp4")], capture_output=True, encoding="utf-8", text=True)
        self.assertNotIn("audio", r.stdout)
        self.assertIn("30/1", r.stdout)

    def test_volumen_conserva_el_nivel(self):
        voz = [t for t in self.info["tracks"] if t["name"] == "Voz"][0]["segments"][0]
        self.assertGreater(voz["volume"], 0.0)                # el wav va normalizado a -3 dBFS; el volumen compensa
        self.assertLessEqual(voz["volume"], 10.0)
        pico_wav = capcut_export.pico_db(self.cc / "media/voz.wav")
        self.assertAlmostEqual(pico_wav, -3.0, delta=0.3)
        stem = capcut_export.pico_db(self.d / "mix_stems/voice.wav")
        import math
        self.assertAlmostEqual(pico_wav + 20 * math.log10(voz["volume"]), stem, delta=0.5)

    def test_instalar_con_capcut_cerrado_y_abierto(self):
        with tempfile.TemporaryDirectory() as t:
            carpeta = Path(t) / "drafts"
            (carpeta).mkdir()
            (carpeta / "root_meta_info.json").write_text(json.dumps({"all_draft_store": [], "draft_ids": 0, "root_path": str(carpeta)}), encoding="utf-8")
            with patch.object(capcut_export, "CAPCUT_DRAFTS", carpeta):
                class R:   # pgrep: 1 = CapCut cerrado
                    returncode = 1
                with patch.object(capcut_export.subprocess, "run", return_value=R()):
                    ruta = capcut_export.instalar(self.cc / "draft" / self.nombre, self.nombre, self.m["draft_id"], 6_500_000)
                idx = json.loads((carpeta / "root_meta_info.json").read_text(encoding="utf-8"))
                self.assertEqual(idx["all_draft_store"][0]["draft_name"], self.nombre)
                self.assertEqual(idx["draft_ids"], 1)
                self.assertTrue((ruta / "draft_info.json").exists())
                self.assertTrue(list(carpeta.glob("root_meta_info.json.bak-*")))
                R.returncode = 0
                with patch.object(capcut_export.subprocess, "run", return_value=R()):
                    with self.assertRaises(RuntimeError):
                        capcut_export.instalar(self.cc / "draft" / self.nombre, self.nombre, self.m["draft_id"], 6_500_000)

    def test_pistas_sin_solape(self):
        pistas = capcut_export.asignar_pistas([(0, 1_000_000, "a"), (500_000, 1_500_000, "b"), (1_000_000, 2_000_000, "c")])
        self.assertEqual(len(pistas), 2)
        for p in pistas:
            for a, b in zip(p, p[1:]):
                self.assertLessEqual(a[1] - 2000, b[0])

    def test_sin_stems_falla_claro(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "x"
            d.mkdir()
            (d / "x_final.mp4").write_bytes(b"")
            with self.assertRaises(FileNotFoundError):
                capcut_export.exportar(d)


class Semilla(unittest.TestCase):
    """setup/capcut_semilla.py y la semilla que entrega el pack."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "setup"))
        import capcut_semilla
        cls.cs = capcut_semilla
        cls.semilla = json.loads(capcut_export.SEED.read_text(encoding="utf-8"))

    def test_semilla_sin_datos_personales(self):
        self.assertEqual(list(self.cs.sospechosos(self.semilla)), [])
        txt = capcut_export.SEED.read_text(encoding="utf-8")
        for malo in ("/Users/", "/Volumes/", ".mp4"):
            self.assertNotIn(malo, txt)
        p = self.semilla["draft"]["platform"]
        self.assertEqual((p["device_id"], p["hard_disk_id"], p["mac_address"]), ("", "", ""))

    def test_semilla_vacia(self):
        d = self.semilla["draft"]
        self.assertEqual((d["tracks"], d["id"], d["name"], d["duration"]), ([], "", "", 0))
        self.assertTrue(all(v == [] for v in d["materials"].values()))
        self.assertEqual(self.semilla["plantillas"]["video_segment"]["material_id"], "")

    def test_generar_desde_borrador_ajeno(self):
        """Un borrador con rutas, ids y nombre salen vaciados; el original no se toca."""
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t)
            proy = raiz / "mi proyecto"
            proy.mkdir()
            info = json.loads(json.dumps(self.semilla))["draft"]
            pl = self.semilla["plantillas"]
            vm = {**pl["video_material"], "id": "AAAAAAAA-0000-4000-8000-000000000001", "path": "/Users/alumno/clip.mp4",
                  "material_name": "clip.mp4", "duration": 5, "width": 1080, "height": 1920}
            sg = {**pl["video_segment"], "id": "AAAAAAAA-0000-4000-8000-000000000002", "material_id": vm["id"]}
            info.update(id="AAAAAAAA-0000-4000-8000-000000000003", name="mi proyecto", duration=5,
                        tracks=[{**pl["video_track"], "segments": [sg]}])
            info["platform"]["device_id"] = "0123456789abcdef0123456789abcdef"
            info["materials"]["videos"] = [vm]
            for k, v in pl["extras"].items():
                info["materials"][k] = [{**v, "id": "AAAAAAAA-0000-4000-8000-0000000000FF"}]
            (proy / "draft_info.json").write_text(json.dumps(info), encoding="utf-8")
            meta = {**self.semilla["meta"], "draft_name": "mi proyecto", "draft_fold_path": "/Users/alumno/x",
                    "draft_id": "AAAAAAAA-0000-4000-8000-000000000004"}
            (proy / "draft_meta_info.json").write_text(json.dumps(meta), encoding="utf-8")
            (raiz / "root_meta_info.json").write_text(json.dumps({"all_draft_store": [
                {**self.semilla["entrada_root"], "draft_name": "mi proyecto", "draft_json_file": "/Users/alumno/x/draft_info.json"}]}), encoding="utf-8")
            antes = (proy / "draft_info.json").read_bytes()
            out = raiz / "semilla.json"
            r = subprocess.run([sys.executable, str(ROOT / "setup/capcut_semilla.py"), str(proy), "-o", str(out)],
                               capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((proy / "draft_info.json").read_bytes(), antes)
            gen = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(list(self.cs.sospechosos(gen)), [])
            self.assertEqual(gen["plantillas"]["video_material"]["path"], "")
            self.assertEqual(gen["draft"]["platform"]["device_id"], "")
            self.assertEqual(gen["entrada_root"]["draft_name"], "")


if __name__ == "__main__":
    unittest.main()
