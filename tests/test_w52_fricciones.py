"""W52: fricciones del alumno nuevo (voz con -I, cloud_pack, cloud_box, planos, nube en check)."""
import http.server
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "pipeline"
STUDIO = PIPE / "studio.py"
sys.path.insert(0, str(PIPE))
sys.path.insert(0, str(ROOT / "setup"))
import cloud_pack  # noqa: E402
import check  # noqa: E402

SIN_FISH = {k: v for k, v in os.environ.items() if not k.startswith("FISH_")}
GUION = ("La Tierra gira a mil seiscientos kilómetros por hora en el ecuador y nadie lo nota porque todo gira con ella. " * 5).strip()


def studio(cwd, *a):
    return subprocess.run([sys.executable, str(STUDIO), *a], cwd=cwd, capture_output=True, encoding="utf-8", text=True, env=SIN_FISH)


class VozConIsolated(unittest.TestCase):
    def test_voz_en_seco_via_studio_con_python_I(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(studio(d, "new", "tt", "low-poly").returncode, 0)
            (Path(d) / "shorts/tt/say.txt").write_text(GUION, encoding="utf-8")
            r = studio(d, "voz", "tt", "--en-seco")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("EN SECO OK", r.stdout)
            self.assertNotIn("ModuleNotFoundError", r.stderr)
            wav = Path(d) / "shorts/tt/voz.wav"   # W72: si hay voz local, queda marcada como prueba
            self.assertEqual(wav.exists(), (wav.parent / "voz_prueba.json").exists())

    def test_fish_tts_directo_con_I(self):
        with tempfile.TemporaryDirectory() as d:
            say = Path(d) / "say.txt"
            say.write_text(GUION, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", str(PIPE / "fish_tts.py"), str(say), "--en-seco"],
                               cwd=d, capture_output=True, encoding="utf-8", text=True, env=SIN_FISH)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_todos_los_scripts_arrancan_con_I(self):
        """Ningún script de pipeline/ muere por no encontrar un hermano cuando corre con `python -I`."""
        malos = []
        for f in sorted(PIPE.glob("*.py")):
            if f.name == "assets.py":  # biblioteca con import relativo, no se ejecuta suelta
                continue
            r = subprocess.run(["nice", "-n", "10", sys.executable, "-I", str(f), "--help"], cwd=tempfile.gettempdir(),
                               capture_output=True, encoding="utf-8", text=True, timeout=60, env=SIN_FISH, stdin=subprocess.DEVNULL)
            if "ModuleNotFoundError" in r.stderr or "ImportError" in r.stderr:
                malos.append(f.name)
        self.assertEqual(malos, [])


class Planos(unittest.TestCase):
    def test_planos_explica_lugar_tipo_camara(self):
        with tempfile.TemporaryDirectory() as d:
            studio(d, "new", "tt", "low-poly")
            (Path(d) / "shorts/tt/words.json").write_text('[{"word":"a","start":0,"end":1}]', encoding="utf-8")
            r = studio(d, "planos", "tt")
            self.assertEqual(r.returncode, 0, r.stderr)
            for palabra in ('"lugar"', '"tipo"', '"camara"', "qa_variedad", "lugares distintos"):
                self.assertIn(palabra, r.stdout)

    def test_shot_plan_avisa_si_falta_lugar(self):
        with tempfile.TemporaryDirectory() as d:
            studio(d, "new", "tt", "low-poly")
            short = Path(d) / "shorts/tt"
            (short / "words.json").write_text('[{"word":"a","start":0,"end":1}]', encoding="utf-8")
            (short / "plan.json").write_text('[{"start_word":0,"end_word":0,"cam_type":"medium"}]', encoding="utf-8")
            r = studio(d, "shot_plan", "tt")
            self.assertIn("no traen `lugar`", r.stdout)


class CloudPack(unittest.TestCase):
    def _short(self, d):
        s = Path(d) / "shorts/demo"
        (s / "stills").mkdir(parents=True)
        (s / "stills/shot_01.png").write_bytes(b"png")
        (s / "stills_review.ok").write_text("{}", encoding="utf-8")
        (s / "meta.json").write_text(json.dumps({"formato": "low-poly"}), encoding="utf-8")
        (s / "shots.json").write_text("[]", encoding="utf-8")
        return s

    def _pack(self, d, skill, *extra):
        out = Path(d) / "demo.tar"
        with patch.object(cloud_pack, "SKILL", skill), patch.object(cloud_pack.Path, "cwd", return_value=Path(d)), \
                patch.object(sys, "argv", ["cloud_pack.py", "demo", "-o", str(out), *extra]):
            cloud_pack.main()
        with tarfile.open(out) as t:
            return out, t.getnames()

    def test_clay_incluye_stills_y_frames_no(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sk:
            self._short(d)
            _, nombres = self._pack(d, Path(sk), "--etapa", "clay")
            self.assertTrue(any(n.endswith("stills/shot_01.png") for n in nombres), nombres)
            self.assertTrue(any(n.endswith("stills_review.ok") for n in nombres), nombres)

    def test_etapa_frames_sigue_sin_stills(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sk:
            self._short(d)
            _, nombres = self._pack(d, Path(sk))
            self.assertFalse(any("stills/shot_01.png" in n for n in nombres), nombres)

    def test_forzar_sobrescribe_y_sin_forzar_se_niega(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sk:
            self._short(d)
            out, _ = self._pack(d, Path(sk))
            with self.assertRaises(SystemExit) as cm:
                self._pack(d, Path(sk))
            self.assertIn("--forzar", str(cm.exception))
            antes = out.stat().st_mtime_ns
            self._pack(d, Path(sk), "--forzar")
            self.assertGreaterEqual(out.stat().st_mtime_ns, antes)


class _Handler(http.server.BaseHTTPRequestHandler):
    codigo = 400
    solo_ct = None  # si se fija, cualquier otro Content-Type recibe 403 (firma de la URL)
    vistos = []

    def do_PUT(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(n)
        ct = self.headers.get("Content-Type")
        type(self).vistos.append(ct)
        if type(self).solo_ct and ct != type(self).solo_ct:
            self.send_response(403)
        else:
            self.send_response(type(self).codigo)
        self.end_headers()

    def log_message(self, *a):
        pass


class CloudBoxPut(unittest.TestCase):
    def _put(self, codigo, solo_ct=None):
        _Handler.codigo = codigo
        _Handler.solo_ct = solo_ct
        _Handler.vistos = []
        srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        box = (PIPE / "cloud_box.sh").read_text(encoding="utf-8")
        func = box[box.index("subir_resultado() {"):]
        func = func[:func.index("\n}\n") + 3]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "r.tar").write_bytes(b"x" * 100)
            script = f'set -euo pipefail\n{func}\nsubir_resultado r.tar "http://127.0.0.1:{srv.server_port}/x"\necho FIN_OK\n'
            return subprocess.run(["bash", "-c", script], cwd=d, capture_output=True, encoding="utf-8", text=True)

    def test_put_400_falla_y_no_imprime_fin_ok(self):
        r = self._put(400)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("FIN_OK", r.stdout)
        self.assertIn("PUT 400", r.stdout)

    def test_put_200_pasa(self):
        r = self._put(200)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FIN_OK", r.stdout)

    def test_firma_x_tar_pasa_al_primer_intento(self):
        r = self._put(200, solo_ct="application/x-tar")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(_Handler.vistos, ["application/x-tar"])

    def test_firma_octet_stream_reintenta_y_pasa(self):
        r = self._put(200, solo_ct="application/octet-stream")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FIN_OK", r.stdout)
        self.assertEqual(_Handler.vistos, ["application/x-tar", "application/octet-stream"])

    def test_403_con_ambos_tipos_falla(self):
        r = self._put(403)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("FIN_OK", r.stdout)
        self.assertEqual(len(_Handler.vistos), 2)

    def test_fin_ok_solo_despues_de_subir(self):
        box = (PIPE / "cloud_box.sh").read_text(encoding="utf-8")
        self.assertLess(box.rindex("subir_resultado \"$NOMBRE\""), box.rindex("echo FIN_OK"))


class CheckNube(unittest.TestCase):
    def test_sin_blender_es_aviso_y_habla_de_la_nube(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pipeline").mkdir()
            (Path(d) / "pipeline" / "config.json").write_text('{"blender_bin": "no-existe-blender"}', encoding="utf-8")
            with patch.object(check, "buscar_blender", return_value=None):
                fila = [f for f in check.comprobar(Path(d), red=False) if f["nombre"].startswith("Blender")][0]
        self.assertEqual(fila["estado"], "AVISO")   # 1.2.0: no es OK si el render va a costar créditos
        self.assertIn("nube", fila["detalle"])
        self.assertIn("Higgsfield", fila["detalle"])


class Docs(unittest.TestCase):
    def test_skill_md_enlaza_nube_y_flujo_completo(self):
        txt = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("formatos/render-nube.md", txt)
        self.assertIn("Higgsfield", txt)
        self.assertIn("71", txt)
        orden = ["new ", "guion ", "voz ", "cortar ", "planos ", "shot_plan ", "stills ", "auditar", "storyboard", "clay",
                 "aprobar", "audio ", "armar", "entregar"]
        flujo = txt[txt.index("## Flujo"):]
        pos = [flujo.index(f"$S {c}") if f"$S {c}" in flujo else flujo.index(c) for c in orden]
        self.assertEqual(pos, sorted(pos), dict(zip(orden, pos)))
        self.assertIn("stills_review.ok", txt)

    def test_fps_coherente_con_el_pipeline(self):
        import registro
        fps = registro.format_settings("low-poly", None)["fps"]
        for f in ("SKILL.md", "formatos/low-poly.md"):
            txt = (ROOT / f).read_text(encoding="utf-8")
            self.assertTrue(f"{fps} fps" in txt, f"{f} no dice {fps} fps")
            self.assertFalse("24 fps" in txt, f"{f} aún dice 24 fps")


if __name__ == "__main__":
    unittest.main()
