"""W55: el camino oficial de un alumno hasta el final sellado (qa de la salida del perfil, caras registradas,
lint de calco, critic de calco, motor Cycles de la nube y props de Poly Haven en el paquete)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
import character_psx  # noqa: E402
import cloud_pack  # noqa: E402
import critic  # noqa: E402
import finish_gate  # noqa: E402
import lint_es  # noqa: E402
import qa_look  # noqa: E402
import registro  # noqa: E402
import render  # noqa: E402


def _aleatoria(escala, ruido=0, seed=3, grano=1):
    """Imagen PSX de 270x480 con manchas de `grano` px (más parecida a un cuadro real que el ruido puro)."""
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 256, (480 // grano, 270 // grano, 3), dtype=np.uint8)
    base = np.repeat(np.repeat(base, grano, 0), grano, 1)
    img = np.repeat(np.repeat(base, escala, 0), escala, 1).astype(np.int16)
    if ruido:
        img = img + rng.integers(-ruido, ruido + 1, img.shape)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


class QaMideLaSalidaDelPerfil(unittest.TestCase):
    def test_salida_por_perfil(self):
        self.assertEqual(qa_look.salida(None), (4, (1080, 1920), 0))
        self.assertEqual(qa_look.salida("corto"), (4, (1080, 1920), 0))
        self.assertEqual(qa_look.salida("largo"), (6, (1620, 2880), qa_look.BLOQUE_TOL_LOSSY))

    def test_x6_comprimido_pasa_y_ampliacion_suave_falla(self):
        buena = _aleatoria(6, ruido=5)            # ×6 con ruido de H.264
        self.assertGreaterEqual(qa_look.block_ratio(buena, scale=6, tol=qa_look.BLOQUE_TOL_LOSSY), .95)
        suave = _aleatoria(1).resize((1620, 2880), Image.Resampling.BILINEAR)
        self.assertLess(qa_look.block_ratio(suave, scale=6, tol=qa_look.BLOQUE_TOL_LOSSY), .95)
        self.assertEqual(qa_look.block_ratio(_aleatoria(4), scale=6, tol=12), 0.0)   # tamaño que no es del perfil

    def test_x4_sin_perdida_sigue_exacto(self):
        self.assertEqual(qa_look.block_ratio(_aleatoria(4)), 1.0)
        self.assertLess(qa_look.block_ratio(_aleatoria(4, ruido=3)), .95)

    def test_evaluate_frames_exige_la_resolucion_del_perfil(self):
        frames = [{"time": 0, "luma_mean": .45, "luma_p01": .05, "luma_p99": .9, "luma_std": .2,
                   "saturation_mean": .5, "blocks_equal": 1.0}]
        largo = qa_look.evaluate_frames("v.mp4", {"width": 1620, "height": 2880}, frames, "t", salida_perfil="largo")
        self.assertTrue(largo["passed"], largo["reasons"])
        corto_en_largo = qa_look.evaluate_frames("v.mp4", {"width": 1080, "height": 1920}, frames, "t", salida_perfil="largo")
        self.assertFalse(corto_en_largo["passed"])
        self.assertIn("1620x2880", " ".join(corto_en_largo["reasons"]))
        x6_en_corto = qa_look.evaluate_frames("v.mp4", {"width": 1620, "height": 2880}, frames, "t", salida_perfil=None)
        self.assertIn("1080x1920", " ".join(x6_en_corto["reasons"]))

    def test_perfil_sale_del_meta_junto_al_video(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "meta.json").write_text(json.dumps({"perfil": "largo"}), encoding="utf-8")
            self.assertEqual(qa_look.perfil_del_proyecto(Path(d) / "x_final.mp4"), "largo")
        self.assertIsNone(qa_look.perfil_del_proyecto("/no/existe/v.mp4"))

    def test_video_x6_h264_real_pasa_el_bloque(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for i in range(3):
                _aleatoria(6, seed=i, grano=10).save(d / f"f{i}.png")
            video = d / "v.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-framerate", "3", "-i", str(d / "f%d.png"), "-c:v", "libx264",
                            "-crf", "15", "-pix_fmt", "yuv420p", "-y", str(video)], check=True)
            (d / "meta.json").write_text(json.dumps({"perfil": "largo"}), encoding="utf-8")
            r = qa_look.check_video(video)
            bloque = next(c for c in r["checks"] if c["check"].startswith("integer_x"))
            self.assertEqual(bloque["check"], "integer_x6")
            self.assertTrue(bloque["passed"], bloque)
            self.assertTrue(next(c for c in r["checks"] if c["check"] == "resolution")["passed"])

    def test_psx_gate_usa_el_perfil(self):
        import qa_lowpoly_psx
        src = (PIPE / "qa_lowpoly_psx.py").read_text(encoding="utf-8")
        self.assertIn("qa_look.salida(perfil)", src)
        self.assertEqual(qa_lowpoly_psx.registro.get_format("low-poly", estilo="psx", perfil="largo")["final"]["scale"], 6)


class LintDeCalco(unittest.TestCase):
    TEXTO = "\n".join(["Tu oído guarda los tres huesos más pequeños que tienes."] * 3 + ["Vibran juntos cada vez que suena algo."] * 5)

    def _errores(self, texto, **kw):
        errores, _ = lint_es.lint(texto, 30.0, "3d-animado", "actual", **kw)
        return errores

    def test_sin_calco_pide_la_apertura(self):
        self.assertTrue(any("¿Qué pasa si" in e for e in self._errores(self.TEXTO)))

    def test_con_calco_no_la_pide_pero_el_resto_sigue(self):
        self.assertFalse(any("¿Qué pasa si" in e for e in self._errores(self.TEXTO, calco=True)))
        con_voseo = self.TEXTO + "\nVos sabés que mirá esto."
        self.assertTrue(any("voseo" in e for e in self._errores(con_voseo, calco=True)))
        corto = "Hola mundo.\nAdiós mundo."
        self.assertTrue(any("Muy corto" in e for e in self._errores(corto, calco=True)))

    def test_cmd_lint_pasa_calco_si_meta_lo_declara(self):
        src = (PIPE / "cmds" / "lint.py").read_text(encoding="utf-8")
        self.assertIn('meta.get("calco")', src)
        self.assertIn('"--calco"', src)

    def test_flag_en_la_linea_de_comandos(self):
        with tempfile.TemporaryDirectory() as d:
            say = Path(d) / "say.txt"
            say.write_text(self.TEXTO, encoding="utf-8")
            base = [sys.executable, "-I", str(PIPE / "lint_es.py"), str(say), "--formato", "3d-animado", "--duration", "30"]
            sin = subprocess.run(base, capture_output=True, encoding="utf-8", text=True)
            con = subprocess.run(base + ["--calco"], capture_output=True, encoding="utf-8", text=True)
            self.assertIn("¿Qué pasa si", sin.stdout)
            self.assertNotIn("¿Qué pasa si", con.stdout)


def _personaje(carpeta, foto=True):
    carpeta.mkdir(parents=True)
    for nombre in (*character_psx.EXPRESSIONS, "mascara"):
        Image.new("RGB", (8, 8), "#BB8966").save(carpeta / f"{nombre}.png")
    (carpeta / "character.json").write_text(json.dumps({
        "name": carpeta.name, "face_source": "foto local del alumno" if foto else "procedural",
        "expressions_source": "seis fotos"}), encoding="utf-8")


class CarasRegistradas(unittest.TestCase):
    def test_registrar_copia_valida_y_no_pisa(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            _personaje(d / "origen" / "ana")
            dest = character_psx.registrar(d / "origen" / "ana", root=d / "reg")
            self.assertTrue((dest / "neutra.png").is_file())
            self.assertTrue(character_psx.face_info("ana", d / "reg")["foto"])
            with self.assertRaises(ValueError):
                character_psx.registrar(d / "origen" / "ana", root=d / "reg")
            character_psx.registrar(d / "origen" / "ana", nombre="ana2", root=d / "reg")
            character_psx.registrar(d / "origen" / "ana", root=d / "reg", forzar=True)

    def test_registrar_rechaza_incompleto_y_no_foto(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            _personaje(d / "malo", foto=False)
            with self.assertRaises(ValueError):
                character_psx.registrar(d / "malo", root=d / "reg")
            self.assertFalse((d / "reg" / "malo").exists())
            _personaje(d / "roto")
            (d / "roto" / "susto.png").unlink()
            with self.assertRaises(ValueError):
                character_psx.registrar(d / "roto", root=d / "reg")
            (d / "vacio").mkdir()
            with self.assertRaises(ValueError):
                character_psx.registrar(d / "vacio", root=d / "reg")

    def test_asignar_y_gate_resuelven_nombres_del_plan(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            _personaje(d / "personajes" / "nino")
            short = d / "shorts" / "s"
            short.mkdir(parents=True)
            (short / "meta.json").write_text(json.dumps({"formato": "low-poly", "calco": {"plan": "x"}}), encoding="utf-8")
            with patch.object(character_psx, "ROOT", d / "x"):
                (d / "x" / "recursos" / "psx").mkdir(parents=True)
                (d / "x" / "recursos" / "psx" / "personajes").symlink_to(d / "personajes")
                caras = character_psx.asignar(short, ["prota=nino", "pulga=-"])
                self.assertEqual(caras, {"prota": "nino", "pulga": None})
                with self.assertRaises(ValueError):
                    character_psx.asignar(short, ["jefe=fantasma"])
                with self.assertRaises(ValueError):
                    character_psx.asignar(short, ["sin_igual"])
                meta = json.loads((short / "meta.json").read_text(encoding="utf-8"))
                self.assertEqual(character_psx.nombres_con_cara(["prota", "pulga", "otro"], meta["caras"]), ["nino", "otro"])
                self.assertEqual(character_psx.gate_cara(["nino"]), [])
                self.assertEqual(len(character_psx.gate_cara(["otro"])), 1)

    def test_finish_gate_usa_la_tabla_caras(self):
        src = (PIPE / "finish_gate.py").read_text(encoding="utf-8")
        self.assertIn('nombres_con_cara(nombres, meta.get("caras"))', src)

    def test_cmd_character_documenta_registrar_y_asignar(self):
        from importlib import import_module
        import argparse
        mod = import_module("cmds.character") if (PIPE / "cmds" / "__init__.py").exists() and str(PIPE) in sys.path else None
        self.assertIsNotNone(mod)
        parser = argparse.ArgumentParser()
        mod.register(parser.add_subparsers(), type("S", (), {"cmd_character": staticmethod(lambda a: 0)}))
        a = parser.parse_args(["character", "registrar", "carpeta", "--nombre", "x"])
        self.assertEqual((a.character_command, a.nombre), ("registrar", "x"))
        a = parser.parse_args(["character", "asignar", "slug", "prota=nino", "pulga=-"])
        self.assertEqual((a.character_command, a.pares), ("asignar", ["prota=nino", "pulga=-"]))


class CriticDeCalco(unittest.TestCase):
    def _short(self, d, calco=True):
        (d / "ref").mkdir()
        Image.new("RGB", (8, 8)).save(d / "ref" / "p01.jpg")
        (d / "stills").mkdir()
        Image.new("RGB", (8, 8)).save(d / "stills" / "shot_01.png")
        (d / "meta.json").write_text(json.dumps({"formato": "low-poly", **({"calco": {"plan": "x"}} if calco else {})}), encoding="utf-8")
        (d / "shots.json").write_text(json.dumps([{"id": 1, "description": "sala", "ref": "ref/p01.jpg"},
                                                  {"id": 2, "description": "otra", "ref": "ref/no_existe.jpg"}]), encoding="utf-8")

    def test_calco_lleva_el_cuadro_original_en_el_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self._short(d)
            self.assertEqual(list(critic.calco_refs(d)), [1])
            prompt = critic.build_prompt(d, critic.find_stills(d), "low-poly")
            self.assertIn("Original (cuadro que se calca)", prompt)
            self.assertIn("ESTE SHORT ES UN CALCO", prompt)
            self.assertIn("claridad <= 5", prompt)
            self.assertIn("se añaden DESPUÉS", prompt)   # los rótulos y subtítulos no están en el still

    def test_sin_calco_el_prompt_no_cambia(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self._short(d, calco=False)
            self.assertEqual(critic.calco_refs(d), {})
            prompt = critic.build_prompt(d, critic.find_stills(d), "low-poly")
            self.assertNotIn("CALCO", prompt)
            self.assertNotIn("Original", prompt)


class NubeCycles(unittest.TestCase):
    def test_motor_psx(self):
        fmt = registro.get_format("low-poly", estilo="psx", perfil="largo")
        self.assertEqual(render.motor_psx(fmt, None), ("EEVEE", 1))
        self.assertEqual(render.motor_psx(fmt, "cycles"), ("CYCLES", 40))
        self.assertEqual(render.motor_psx({"engine": "EEVEE"}, "cycles"), ("CYCLES", 40))

    def test_cloud_pack_pide_cycles_para_psx(self):
        self.assertEqual(cloud_pack.motor_nube({"estilo": "psx"}), "cycles")
        self.assertEqual(cloud_pack.motor_nube({"estilo": "psx"}, "eevee"), "eevee")
        self.assertEqual(cloud_pack.motor_nube({"formato": "3d-animado", "render": {"motor": "cycles"}}), "cycles")
        self.assertIsNone(cloud_pack.motor_nube({"formato": "cartoon"}))

    def test_props_de_polyhaven_viajan_con_texturas_pequenas(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            props = json.loads((ROOT / "recursos" / "props_largo.json").read_text(encoding="utf-8"))["props"]
            primero = props["sofa"]["id"]          # «sofa» lo nombra escena_largo.py; el pino de 1 GB no
            self.assertNotIn("pine_tree_01", cloud_pack.props_polyhaven.__code__.co_consts)
            (d / primero / "textures").mkdir(parents=True)
            Image.new("RGB", (1024, 1024), "red").save(d / primero / "textures" / "a_diff_1k.jpg")
            (d / primero / f"{primero}_1k.gltf").write_text("{}", encoding="utf-8")
            with patch.dict("os.environ", {"POLYHAVEN_CACHE": str(d)}), \
                 patch.object(cloud_pack, "polyhaven_dirs", lambda: [d]):
                tmp, incluidos, faltan = cloud_pack.props_polyhaven()
            self.assertEqual(incluidos, [primero])
            self.assertGreater(len(faltan), 5)
            self.assertNotIn("pine_tree_01", faltan + incluidos)   # no se usa en la escena: ni se empaqueta ni se avisa
            with Image.open(tmp / primero / "textures" / "a_diff_1k.jpg") as im:
                self.assertLessEqual(max(im.size), 256)
            self.assertTrue((tmp / primero / f"{primero}_1k.gltf").is_file())

    def test_caja_exporta_polyhaven_y_el_sello_sigue_exigido(self):
        box = (PIPE / "cloud_box.sh").read_text(encoding="utf-8")
        self.assertIn('export POLYHAVEN_CACHE="$PWD/polyhaven"', box)
        self.assertIn("rm -rf skill shorts polyhaven", box)
        self.assertIn("exit 4", box)

    def test_exposicion_cycles_mantiene_el_p99(self):
        src = (ROOT / "blender" / "kit_lowpoly.py").read_text(encoding="utf-8")
        self.assertIn("s.view_settings.exposure = 0.36", src)


if __name__ == "__main__":
    unittest.main()
