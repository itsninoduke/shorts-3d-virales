"""W92 (1.2.0): Windows (rutas, utf-8, render), chequeo honesto, créditos, audiencia y revisor por stdin."""
import ast
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for carpeta in (ROOT, ROOT / "pipeline", ROOT / "setup"):
    sys.path.insert(0, str(carpeta))
import check  # noqa: E402
import claude_cli  # noqa: E402
import creditos  # noqa: E402
import critic  # noqa: E402
import despierto  # noqa: E402
import instalar  # noqa: E402
import publicar  # noqa: E402
import registro  # noqa: E402
from ffmpeg_ruta import ruta_filtro  # noqa: E402

ASS = """[Script Info]
PlayResX: 320
PlayResY: 240
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour
Style: D,Arial,40,&H00FFFFFF
[Events]
Format: Layer, Start, End, Style, Text
Dialogue: 0,0:00:00.00,0:00:05.00,D,hola
"""
FFMPEG = shutil.which("ffmpeg")
LIBASS = bool(FFMPEG) and " ass " in subprocess.run([FFMPEG, "-hide_banner", "-filters"], capture_output=True,
                                                    text=True, encoding="utf-8", errors="replace").stdout


class RutasDeFiltro(unittest.TestCase):
    def test_ruta_de_windows_va_entre_comillas_y_con_dos_puntos_escapado(self):
        self.assertEqual(ruta_filtro("C:\\Users\\Juan Perez\\canal\\shorts\\x\\subs.ass"),
                         "'C\\:/Users/Juan Perez/canal/shorts/x/subs.ass'")

    @unittest.skipUnless(LIBASS, "ffmpeg sin libass")
    def test_ffmpeg_abre_espacio_apostrofo_y_letra_de_unidad(self):
        with tempfile.TemporaryDirectory() as tmp:
            for nombre in ("Juan Perez", "José O'Brien, [canal]; 2", "C:/Users/Juan Perez"):
                carpeta = Path(tmp) / nombre
                carpeta.mkdir(parents=True)
                (carpeta / "subs.ass").write_text(ASS, encoding="utf-8")
                for filtro in (f"ass={ruta_filtro(carpeta / 'subs.ass')}:fontsdir={ruta_filtro(carpeta)}",
                               f"subtitles={ruta_filtro(carpeta / 'subs.ass')}"):
                    r = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=320x240:d=0.1",
                                        "-vf", filtro, "-f", "null", "-"], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace")
                    self.assertEqual(r.returncode, 0, f"{filtro}\n{r.stderr}")

    def test_armar_y_clay_usan_la_ruta_entre_comillas(self):
        self.assertIn('ass={ruta_filtro(subs)}:fontsdir={ruta_filtro(fonts)}',
                      (ROOT / "pipeline" / "assemble.py").read_text(encoding="utf-8"))
        self.assertIn("subtitles={ruta_filtro(subs)}", (ROOT / "pipeline" / "clay.py").read_text(encoding="utf-8"))


def fuentes_py():
    for d in ("pipeline", "setup"):
        for p in (ROOT / d).rglob("*.py"):
            # qa_similitud.py no viaja al alumno.
            if p.name != "qa_similitud.py":
                yield p, p.read_text(encoding="utf-8")


class Utf8(unittest.TestCase):
    def test_imprimir_simbolos_con_consola_cp1252(self):
        env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
        for script in ("pipeline/finish_psx.py", "pipeline/finish_premium.py", "pipeline/cloud_pack.py",
                       "setup/descargar_miniatura.py", "pipeline/qa_look.py", "pipeline/qa_resulta_que.py"):
            codigo = ("import runpy, sys; sys.path[:0] = [sys.argv[2], sys.argv[3]]; "
                      "runpy.run_path(sys.argv[1], run_name='w92'); print('\\u2192 \\u2264 \\u2260')")
            r = subprocess.run([sys.executable, "-c", codigo, str(ROOT / script), str(ROOT / "pipeline"), str(ROOT)],
                               capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, f"{script}: {r.stderr[-400:]!r}")
            self.assertIn("\u2192".encode("utf-8"), r.stdout)

    def test_todo_script_con_simbolos_fuera_de_cp1252_reconfigura_la_consola(self):
        faltan = [p.name for p, s in fuentes_py() if "__main__" in s and "print(" in s and "reconfigure" not in s
                  and any(not c.encode("cp1252", "ignore") for c in s)]
        self.assertEqual(faltan, [])

    def test_texto_de_subprocesos_y_archivos_con_encoding(self):
        malos = []
        pruebas = [(p, p.read_text(encoding="utf-8")) for p in (ROOT / "tests").glob("*.py")]
        for p, s in [*fuentes_py(), *pruebas]:
            es_prueba = p.parent.name == "tests"
            for n in ast.walk(ast.parse(s)):
                if not isinstance(n, ast.Call):
                    continue
                kw = {k.arg for k in n.keywords}
                nombre = getattr(n.func, "attr", getattr(n.func, "id", ""))
                texto = any(k.arg == "text" and getattr(k.value, "value", None) is True for k in n.keywords)
                sin_args = (nombre == "read_text" and not n.args) or (nombre == "write_text" and len(n.args) == 1)
                if "encoding" not in kw and (texto or (not es_prueba and sin_args and isinstance(n.func, ast.Attribute))):
                    malos.append(f"{p.name}:{n.lineno}")
        self.assertEqual(malos, [])

    def test_los_scripts_hijos_arrancan_en_modo_utf8(self):
        for nombre in ("studio.py", "registro.py", "render.py", "cmds/props.py", "cmds/calco.py"):
            s = (ROOT / "pipeline" / nombre).read_text(encoding="utf-8")
            self.assertNotIn('sys.executable, "-I"', s, nombre)
            self.assertIn('sys.executable, "-EXutf8"', s, nombre)   # sin PYTHON* + -X utf8; el script sigue en [2]
        codigo = "import sys; print(sys.flags.utf8_mode, sys.flags.ignore_environment, sys.flags.no_user_site)"
        r = subprocess.run([sys.executable, "-EXutf8", "-c", codigo], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stdout.split(), ["1", "1", "0"])   # sin -s: pip --user y Microsoft Store se ven

    def test_todo_script_de_setup_reconfigura_la_consola(self):
        for p in [*(ROOT / "setup").glob("*.py"), ROOT / "pipeline" / "toon" / "armar_short.py"]:
            s = p.read_text(encoding="utf-8")
            if "__main__" in s:
                self.assertIn('sys.stdout.reconfigure(encoding="utf-8"', s, p.name)

    def test_ningun_script_escribe_bom_en_la_consola(self):
        self.assertEqual([p.name for p, s in fuentes_py() if 'reconfigure(encoding="utf-8-sig"' in s], [])


class RutasDeRecibo(unittest.TestCase):
    def test_las_rutas_que_se_guardan_van_con_barra_normal(self):
        archivos = [*(ROOT / "setup").glob("descargar_*.py"), ROOT / "pipeline" / "qa_licencias.py"]
        malos = [f"{p.name}:{n.lineno}" for p in archivos for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "str" and n.args
                 and isinstance(n.args[0], ast.Call) and getattr(n.args[0].func, "attr", "") == "relative_to"]
        self.assertEqual(malos, [])

    def test_config_y_env_con_bom_y_env_en_utf16(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "pipeline").mkdir()
            (d / "pipeline" / "config.local.json").write_text('{"fish_voice_id": "v"}', encoding="utf-8-sig")
            (d / ".env").write_text("FISH_API_KEY=abc\n", encoding="utf-8-sig")
            cfg, filas = check.leer_config(d)
            self.assertEqual((cfg["fish_voice_id"], filas), ("v", []))
            with mock.patch.dict(os.environ, {"FISH_API_KEY": ""}):
                self.assertTrue(check.clave_fish(d))
                (d / ".env").write_text("FISH_API_KEY=abc\n", encoding="utf-16")
                self.assertIsNone(check.clave_fish(d))
            (d / "config.json").write_text("{}", encoding="utf-8-sig")
            (d / "config.local.json").write_text('{"x": 1}', encoding="utf-8-sig")
            self.assertEqual(registro.load_config(d / "config.json")["x"], 1)
            with mock.patch.object(publicar, "CONFIG", d / "config.json"):
                self.assertEqual(publicar.load_config()["x"], 1)

    def test_png_en_carpeta_con_acentos(self):
        try:
            import acabado_pro
            import cv2  # noqa: F401
            import numpy as np
        except ImportError:
            self.skipTest("sin opencv")
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "José Ñ" / "a.png"
            destino.parent.mkdir()
            acabado_pro.escribir_png(destino, np.zeros((4, 4, 3), np.uint8))
            self.assertGreater(destino.stat().st_size, 0)


class Chequeo(unittest.TestCase):
    def filas(self, d, **kw):
        return {f["nombre"]: f for f in check.comprobar(Path(d), red=False, **kw)}

    def test_version_arriba_y_en_skill(self):
        self.assertEqual(check.version_skill(), "1.2.1")
        salida = io.StringIO()
        with redirect_stdout(salida):
            check.imprimir([check.fila("x", "OK")], color=False)
        self.assertTrue(salida.getvalue().strip().startswith("=== Skill canal-faceless 1.2.1 ==="))
        self.assertIn("## 1.2.1", (ROOT / "CAMBIOS.md").read_text(encoding="utf-8"))

    def test_fila_python(self):
        with mock.patch.object(check, "gestionado_por_el_sistema", return_value=False):
            self.assertEqual(check.fila_python((3, 9, 6))["estado"], "FALTA")
            self.assertIn("Python.Python.3.13", check.fila_python((3, 9, 6))["detalle"])
            self.assertEqual(check.fila_python((3, 13, 1))["estado"], "OK")
            with mock.patch.object(check, "py_import", return_value=False):
                self.assertEqual(check.fila_python((3, 15, 0))["estado"], "AVISO")
        with mock.patch.object(check, "gestionado_por_el_sistema", return_value=True), \
                mock.patch.object(check, "sin_ruedas", return_value=False), \
                mock.patch.object(check, "py_import", return_value=False), tempfile.TemporaryDirectory() as d:
            self.assertIn("PEP 668", check.fila_python((3, 13, 1))["detalle"])
            numpy = self.filas(d)["numpy"]
            self.assertIn("venv", numpy["detalle"])
            self.assertIsNone(numpy["instalar"])

    def test_python_sin_ruedas_manda_al_313_y_no_ofrece_instalar(self):
        with mock.patch.object(check, "sin_ruedas", return_value=True), \
                mock.patch.object(check, "py_import", return_value=False), tempfile.TemporaryDirectory() as d:
            filas = self.filas(d)
            for nombre in ("numpy", "faster-whisper", "opencv"):
                self.assertIn("primero instala Python 3.13", filas[nombre]["detalle"])
                self.assertIsNone(filas[nombre]["instalar"])
        self.assertNotIn(" python3 -m venv", check.salida_pep668())
        salida = io.StringIO()
        with redirect_stdout(salida):
            check.imprimir([filas["numpy"]], color=False)
        self.assertNotIn("--instalar", salida.getvalue())

    def test_blender_ausente_y_packs_son_aviso_y_no_se_instalan_solos(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(check, "buscar_blender", return_value=None):
            filas = self.filas(d)
            self.assertEqual(filas["Blender ≥5.2"]["estado"], "AVISO")
            self.assertEqual(filas["Blender ≥5.2"]["detalle"], check.SIN_BLENDER)
        filas = {f["nombre"]: f for f in check.comprobar(ROOT, red=False)}
        packs = [f for n, f in filas.items() if n.startswith("Assets ")]
        self.assertTrue(packs and all(f["estado"] != "FALTA" for f in packs))
        self.assertEqual(check.peso_packs(ROOT)["low-poly"], 594)
        falsas = [check.fila("a", "AVISO", instalar="assets:roblox"), check.fila("b", "FALTA", instalar="numpy")]
        with mock.patch.object(check, "comprobar", return_value=falsas):
            self.assertEqual(instalar.pendientes(), ["numpy"])

    def test_carpeta_vieja(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as d:
            self.assertNotIn("Instalación vieja", self.filas(d, home=home))
            vieja = Path(home) / ".claude" / "skills" / "skill-canal-faceless"
            vieja.mkdir(parents=True)
            (vieja / ".env").write_text("FISH_API_KEY=secreto\n", encoding="utf-8")
            f = self.filas(d, home=home)["Instalación vieja"]
            self.assertEqual(f["estado"], "AVISO")
            self.assertIn(".env", f["detalle"])
            self.assertNotIn("secreto", f["detalle"])

    def test_ram_de_windows(self):
        import ctypes
        visto = {}

        class Kernel:
            def GlobalMemoryStatusEx(self, ref):
                visto["bytes"] = ref._obj.l
                ref._obj.total = 16 * 2**30
                return visto.get("ok", 1)

        with mock.patch.object(ctypes, "windll", types.SimpleNamespace(kernel32=Kernel()), create=True), \
                mock.patch.object(check, "os", types.SimpleNamespace(name="nt")), \
                mock.patch.object(check.sys, "platform", "win32"):
            self.assertEqual(check.ram_gb(), 16)
            self.assertEqual(visto["bytes"], 64)
            visto["ok"] = 0
            self.assertIsNone(check.ram_gb())

    def test_gpu_de_windows(self):
        r = types.SimpleNamespace(returncode=0, stdout="Intel(R) Iris(R) Xe Graphics\n")
        with mock.patch.object(check, "os", types.SimpleNamespace(name="nt")), \
                mock.patch.object(check.subprocess, "run", return_value=r) as run:
            self.assertIn("Iris", check.gpu_windows())
            self.assertIn("Win32_VideoController", run.call_args.args[0][-1])


class Revisor(unittest.TestCase):
    def test_claude_por_path_o_por_execpath(self):
        with tempfile.NamedTemporaryFile() as f, mock.patch.object(claude_cli.shutil, "which", return_value=None):
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": f.name}):
                self.assertEqual(claude_cli.buscar_claude(), f.name)
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_EXECPATH": ""}):
                self.assertIsNone(claude_cli.buscar_claude())

    def test_el_prompt_va_por_stdin(self):
        r = types.SimpleNamespace(returncode=0, stdout='{"shots": []}', stderr="")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(critic, "buscar_claude", return_value="claude"), \
                mock.patch.object(critic, "build_prompt", return_value="línea 1\nlínea 2"), \
                mock.patch.object(critic, "calco_refs", return_value={}), \
                mock.patch.object(critic.subprocess, "run", return_value=r) as run:
            critic.run_auto(Path(d), [Path(d) / "shot_01.png"], "low-poly")
        self.assertEqual(run.call_args.kwargs["input"], "línea 1\nlínea 2")
        self.assertNotIn("línea 1\nlínea 2", run.call_args.args[0])
        rondas = (ROOT / "pipeline" / "rondas.py").read_text(encoding="utf-8")
        self.assertIn('[claude, "-p", "--tools"', rondas)
        self.assertIn("input=p,", rondas)


class Despierto(unittest.TestCase):
    def test_en_windows_pide_no_dormir_y_lo_suelta(self):
        import ctypes
        kernel = mock.MagicMock()
        with mock.patch.object(ctypes, "windll", types.SimpleNamespace(kernel32=kernel), create=True), \
                mock.patch.object(despierto, "os", types.SimpleNamespace(name="nt")):
            with self.assertRaises(RuntimeError), despierto.despierto():
                raise RuntimeError
        self.assertEqual([c.args[0] for c in kernel.SetThreadExecutionState.call_args_list], [0x80000001, 0x80000000])

    def test_en_mac_lanza_caffeinate_atado_al_proceso_y_lo_cierra(self):
        with mock.patch.object(despierto.sys, "platform", "darwin"), \
                mock.patch.object(despierto.shutil, "which", return_value="/usr/bin/caffeinate"), \
                mock.patch.object(despierto.subprocess, "Popen") as popen:
            with despierto.despierto():
                popen.return_value.terminate.assert_not_called()
        self.assertEqual(popen.call_args.args[0], ["caffeinate", "-i", "-w", str(os.getpid())])
        popen.return_value.terminate.assert_called_once()

    def _windows_simulado(self):
        import ctypes
        estados = []
        kernel = mock.MagicMock()
        kernel.SetThreadExecutionState.side_effect = estados.append
        return estados, [mock.patch.object(ctypes, "windll", types.SimpleNamespace(kernel32=kernel), create=True),
                         mock.patch.object(despierto, "os", types.SimpleNamespace(name="nt"))]

    def test_el_documental_3d_renderiza_despierto(self):
        import render
        import render_doc
        estados, parches = self._windows_simulado()
        dentro = []
        with tempfile.TemporaryDirectory() as d, parches[0], parches[1], \
                mock.patch.object(render_doc, "render_project", side_effect=lambda *a: dentro.append(list(estados)) or 0), \
                mock.patch.object(sys, "argv", ["render.py", __file__, d, "--format", "3d-documental", "--short", d]):
            with self.assertRaises(SystemExit):
                render.main()
        self.assertEqual(dentro, [[0x80000001]])
        self.assertEqual(estados, [0x80000001, 0x80000000])

    def test_el_adaptador_de_studio_renderiza_despierto(self):
        import studio
        estados, parches = self._windows_simulado()
        dentro = []
        falso = types.ModuleType("adaptador_falso")
        falso.dispatch = lambda s, args: dentro.append(list(estados)) or True
        with tempfile.TemporaryDirectory() as d, parches[0], parches[1], \
                mock.patch.dict(sys.modules, {"adaptador_falso": falso}), \
                mock.patch.object(studio, "slug_dir", return_value=Path(d)), \
                mock.patch.object(studio, "project_format", return_value={"adapter": "adaptador_falso:dispatch"}):
            (Path(d) / "meta.json").write_text("{}", encoding="utf-8")
            for orden in ("render", "stills", "clay"):
                studio.main([orden, "x"])
        self.assertEqual(dentro, [[0x80000001], [0x80000001, 0x80000000, 0x80000001],
                                  [0x80000001, 0x80000000] * 2 + [0x80000001]])


class RondaTres(unittest.TestCase):
    def test_ordenes_de_windows_usan_el_interprete_que_corre(self):
        nt = types.SimpleNamespace(name="nt")
        with mock.patch.object(check, "os", nt), mock.patch.object(check, "sin_ruedas", return_value=False):
            self.assertEqual(check.orden_python(), f'"{sys.executable}"' if sys.version_info >= (3, 10) else "py -3.13")
        with mock.patch.object(check, "os", nt), mock.patch.object(check, "sin_ruedas", return_value=True):
            self.assertEqual(check.orden_python(), "py -3.13")
        self.assertIn(f"py -3.13 {check.orden_script('check.py')}", check.INSTALAR_PYTHON)
        self.assertIn("Install Certificates.command", check.INSTALAR_PYTHON)

    def test_la_red_distingue_certificados_de_falta_de_internet(self):
        import ssl
        import urllib.error
        for causa, trozo in ((ssl.SSLCertVerificationError("x"), "Install Certificates"), (OSError("x"), "sin conexión")):
            with mock.patch.object(check.urllib.request, "urlopen", side_effect=urllib.error.URLError(causa)):
                f = check.fila_red("https://api.fish.audio")
            self.assertEqual(f["estado"], "AVISO")
            self.assertIn(trozo, f["detalle"])

    def test_fish_tts_distingue_certificados(self):
        import ssl
        import urllib.error
        import fish_tts
        error = urllib.error.URLError(ssl.SSLCertVerificationError("x"))
        with mock.patch.object(fish_tts, "api_key", return_value="k"), \
                mock.patch.object(fish_tts.urllib.request, "urlopen", side_effect=error), \
                self.assertRaises(SystemExit) as salida:
            fish_tts.fish_tts("hola", "v", Path("no.wav"), "https://api.fish.audio")
        self.assertIn("certificado", str(salida.exception))

    def test_blender_bin_con_barras_simples_se_explica(self):
        with tempfile.TemporaryDirectory() as d:
            pipe = Path(d) / "pipeline"
            pipe.mkdir()
            local = pipe / "config.local.json"
            for texto in (r'{"blender_bin": "C:\Program Files\blender.exe"}', r'{"blender_bin": "D:\blender\blender.exe"}'):
                local.write_text(texto, encoding="utf-8")
                filas = check.leer_config(Path(d))[1]
                self.assertIn("barras dobles", filas[0]["detalle"])

    def test_las_instrucciones_de_actualizar_coinciden(self):
        from resulta_que import render as rq
        with mock.patch.object(rq, "buscar_blender", return_value=None), \
                mock.patch.object(rq, "FONDO", Path("no-existe.mp4")):
            with self.assertRaises(ValueError) as sin_zip:
                rq.fondo_de(Path("."), {})
            with self.assertRaises(ValueError) as propio:
                rq.fondo_de(Path("."), {"fondo": "mio.mp4"})
        self.assertIn("Falta tu fondo mio.mp4", str(propio.exception))
        for texto in (check.ACTUALIZAR, (ROOT / "CAMBIOS.md").read_text(encoding="utf-8"), str(sin_zip.exception)):
            self.assertIn('unzip -o "$(ls -t ~/Downloads/canal-faceless-skill*.zip | head -1)" -d ~/.claude/skills/', texto)
            self.assertIn(r'tar -xf "%USERPROFILE%\Downloads\canal-faceless-skill.zip" -C "%USERPROFILE%\.claude\skills"', texto)
            self.assertIn("canal-faceless-skill*.zip", texto)
            self.assertNotIn("<zip>", texto)

    def test_la_voz_de_dialogo_aguanta_un_apostrofo_en_la_carpeta(self):
        import guion_dialogo
        if not FFMPEG:
            self.skipTest("sin ffmpeg")
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / "Juan's canal"
            carpeta.mkdir()

            def tts(texto, voz, out):
                subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=0.4", str(out)], check=True)

            segs = [{"speaker": "NARRADOR", "texto": "Hola."}, {"speaker": "ana", "texto": "Adiós."}]
            voces = {"NARRADOR": {"voice_id": "a"}, "ana": {"voice_id": "b"}}
            guion_dialogo.sintetizar(segs, voces, carpeta, tts, carpeta / "voz.wav")
            self.assertGreater((carpeta / "voz.wav").stat().st_size, 1000)

    def test_marca_negada_no_fuerza_recaza(self):
        from resulta_que import jurado
        self.assertNotRegex(jurado.NEGADA.sub("", "se entiende, sin MARCA visible"), r"MARCA")
        self.assertRegex(jurado.NEGADA.sub("", "MARCA: logo"), r"MARCA")

    def test_blender_ordena_por_numero_de_version(self):
        import render
        rutas = [Path("Blender 5.2"), Path("Blender 5.10")]
        self.assertEqual(sorted(rutas, key=render.version_carpeta, reverse=True)[0].name, "Blender 5.10")


class FondoYZip(unittest.TestCase):
    def test_resulta_que_encuentra_blender_fuera_del_path(self):
        import render
        from resulta_que import render as rq
        with tempfile.NamedTemporaryFile() as exe, mock.patch.object(render.shutil, "which", return_value=None), \
                mock.patch.object(render, "blender_candidates", return_value=[Path(exe.name)]), \
                mock.patch.object(rq, "leer", return_value={}):     # sin el blender_bin del alumno
            self.assertEqual(rq.buscar_blender(), exe.name)
        with mock.patch.object(render.shutil, "which", return_value=None), \
                mock.patch.object(render, "blender_candidates", return_value=[]), \
                mock.patch.object(rq, "leer", return_value={}):
            self.assertIsNone(rq.buscar_blender())

    def test_el_zip_lleva_el_fondo_y_los_cambios(self):
        self.assertTrue((ROOT / "recursos" / "resulta-que" / "fondo" / "parkour.mp4").is_file())
        if not (ROOT / "setup" / "empaquetar_zip.py").is_file():
            self.skipTest("dentro del zip del alumno no viaja empaquetar_zip.py")
        import empaquetar_zip
        rutas = {rel.as_posix() for _, rel in empaquetar_zip.archivos(ROOT)}
        self.assertIn("recursos/resulta-que/fondo/parkour.mp4", rutas)
        self.assertIn("CAMBIOS.md", rutas)
        self.assertNotIn("recursos/resulta-que/fondo/parkour.puntero", rutas)


class Publicar(unittest.TestCase):
    def short(self, d):
        d = Path(d)
        (d / "sfx_hits.json").write_text(json.dumps([{"file": "../sfx-ccby/ui/success_01", "time": 1}]), encoding="utf-8")
        import sfx_plan
        rel = sorted((ROOT / "recursos" / "sfx-ccby").rglob("success_01.mp3"))[0]
        (d / "sfx_hits.json").write_text(json.dumps([{"file": "sfx-ccby/" + rel.parent.name + "/" + rel.name}]),
                                         encoding="utf-8")
        self.assertTrue(sfx_plan.creditos_ccby(json.loads((d / "sfx_hits.json").read_text(encoding="utf-8"))))
        (d / "assets" / "modelos" / "cerdo").mkdir(parents=True)
        (d / "assets" / "modelos" / "cerdo" / "licencia.json").write_text(json.dumps(
            {"nombre": "Pig", "autor": "Ana", "url": "https://x", "licencia": "CC-BY-4.0"}), encoding="utf-8")
        (d / "assets" / "organos").mkdir()
        (d / "assets" / "organos" / "CREDITOS.txt").write_text("Órganos 3D: BodyParts3D, CC BY 4.0\n", encoding="utf-8")
        return d

    def test_la_descripcion_lleva_los_creditos(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = self.short(tmp)
            desc = publicar.build_description({"descripcion": "hola"}, d)
            for trozo in ("Créditos:", "LittleRobotSoundFactory", "«Pig» de Ana", "BodyParts3D"):
                self.assertIn(trozo, desc)

    def test_credito_del_catalogo_lleva_el_autor(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "escenas.py").write_text('kit.asset("bp3d-partof-4")', encoding="utf-8")
            lineas, registro_ok = creditos.creditos_del_short(tmp)
            self.assertTrue(registro_ok)
            self.assertIn("Database Center for Life Science", lineas[0])

    def test_subida_se_importa_como_paquete_sin_pipeline_en_el_path(self):
        r = subprocess.run([sys.executable, "-c", "import pipeline.resulta_que.subida"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_sin_registro_recuerda_revisarlo_y_180_s(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            video = d / "x_final.mp4"
            video.write_bytes(b"0" * 200_000)
            self.assertNotIn("Créditos", publicar.build_description({"descripcion": "hola"}, d))
            for dur, avisa in (("179.0", False), ("181.0", True)):
                r = types.SimpleNamespace(returncode=0, stdout=dur, stderr="")
                salida = io.StringIO()
                with mock.patch.object(publicar.subprocess, "run", return_value=r), redirect_stdout(salida):
                    publicar.upload_youtube(video, {"titulo": "t"}, short=d)
                self.assertEqual("AVISO: pasa de 180 s" in salida.getvalue(), avisa)
                self.assertIn(creditos.SIN_REGISTRO, salida.getvalue())
                self.assertIn("support.google.com/youtube/answer/9528076", salida.getvalue())

    def test_sin_gaming_fijo_ni_audiencia_fija(self):
        for nombre in ("subida.py", "scaffold.py"):
            s = (ROOT / "pipeline" / "resulta_que" / nombre).read_text(encoding="utf-8")
            self.assertNotIn("#gaming", s)
            self.assertNotIn("no es para niños", s)
        for guia in ("roblox.md", "cartoon.md"):
            self.assertIn("answer/9528076", (ROOT / "formatos" / guia).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
