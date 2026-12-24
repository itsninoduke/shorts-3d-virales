"""Ronda 5 de W92: actualizar y comprobar la versión, estimar con perfil, Blender, qa_lipsync, MARCA y encoding."""
import ast
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "setup", ROOT / "pipeline", ROOT / "pipeline" / "ia_video"):
    sys.path.insert(0, str(p))

import check
import studio

CAMBIOS = (ROOT / "CAMBIOS.md").read_text(encoding="utf-8")
CMD = r'py -3.13 "%USERPROFILE%\.claude\skills\canal-faceless\setup\check.py"'
PS = r'py -3.13 "$HOME\.claude\skills\canal-faceless\setup\check.py"'
SAFARI = "ditto ~/Downloads/canal-faceless ~/.claude/skills/canal-faceless"
PARA_WINDOWS = re.compile(r"Windows|\bCMD\b|PowerShell|%USERPROFILE%|\$HOME|\bpy ")


def sin_encoding(fuente):
    """Llamadas a read_text/write_text/open en modo texto sin encoding=."""
    fuera = []
    for n in ast.walk(ast.parse(fuente)):
        if not isinstance(n, ast.Call) or any(k.arg in ("encoding", None) for k in n.keywords):
            continue
        f = n.func
        nombre = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
        base = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
        if nombre not in ("read_text", "write_text", "open") or base in ("Image", "wave", "tarfile", "zipfile", "os"):
            continue
        if nombre == "open":
            pos = 1 if isinstance(f, ast.Name) else 0
            modo = next((k.value for k in n.keywords if k.arg == "mode"), n.args[pos] if len(n.args) > pos else None)
            if isinstance(modo, ast.Constant) and "b" in str(modo.value):
                continue
        fuera.append(n)
    return fuera


class Actualizar(unittest.TestCase):
    def test_ninguna_linea_de_windows_lleva_virgulilla(self):
        malas = [x for x in CAMBIOS.splitlines() if PARA_WINDOWS.search(x) and "~" in x]
        self.assertEqual(malas, [])

    def test_la_version_se_comprueba_con_ruta_completa(self):
        for texto in (CAMBIOS, check.ACTUALIZAR):
            for trozo in (CMD, PS, "can't open file", "no es la versión", SAFARI,
                          "Abrir archivos “seguros” después de descargarlos"):
                self.assertIn(trozo, " ".join(texto.split()) if " " in trozo else texto)

    def test_el_skill_de_un_proyecto_se_actualiza_en_su_carpeta(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp).resolve() / "proyecto" / ".claude" / "skills" / "canal-faceless"
            skill.mkdir(parents=True)
            texto = check.actualizar(skill, home=Path(tmp) / "home")
            self.assertIn(f"Tu skill está en {skill}", texto)
            self.assertIn(f'-d "{skill.parent}/"', texto)
            self.assertIn(f'ditto ~/Downloads/canal-faceless "{skill}"', texto)
            self.assertNotIn("~/.claude", texto)
            self.assertNotIn(r"%USERPROFILE%\.claude", texto)
            en_casa = check.actualizar(skill, home=skill.parents[2])
            self.assertEqual(en_casa.count("Tu skill está en"), 0)

    def test_la_carpeta_vieja_se_borra_antes_de_bajar_y_de_copiar(self):
        paso1 = " ".join(CAMBIOS.split("\n1. ", 1)[1].split("\n2. ", 1)[0].split())
        self.assertIn("las carpetas canal-faceless", paso1)
        for texto in (CAMBIOS, check.ACTUALIZAR):
            plano = " ".join(texto.split())
            self.assertIn("«canal-faceless 2»", plano)
            aviso = plano.index("borra todas las carpetas canal-faceless de Descargas")
            self.assertLess(aviso, plano.index("ditto ~/Downloads/canal-faceless"))

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("ditto"), "solo Mac")
    def test_ditto_reemplaza_el_skill_y_deja_los_datos(self):
        orden = re.search(r"`(ditto [^`]+)`", CAMBIOS).group(1)
        with tempfile.TemporaryDirectory() as home:
            nuevo = Path(home) / "Downloads" / "canal-faceless"
            viejo = Path(home) / ".claude" / "skills" / "canal-faceless"
            for d, v in ((nuevo, "1.2.0"), (viejo, "1.1.0")):
                (d / "pipeline").mkdir(parents=True)
                (d / "SKILL.md").write_text(v, encoding="utf-8")
            (viejo / ".env").write_text("dato", encoding="utf-8")
            (viejo / "pipeline" / "config.local.json").write_text("{}", encoding="utf-8")
            subprocess.run(["/bin/sh", "-c", orden], env={**os.environ, "HOME": home}, check=True)
            self.assertEqual((viejo / "SKILL.md").read_text(encoding="utf-8"), "1.2.0")
            self.assertEqual((viejo / ".env").read_text(encoding="utf-8"), "dato")
            self.assertEqual((viejo / "pipeline" / "config.local.json").read_text(encoding="utf-8"), "{}")

    def test_el_skill_no_exige_install_certificates(self):
        texto = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("sin eso no hay conexión", texto)
        self.assertRegex(texto, r"marca un error de certificado")


class Estimar(unittest.TestCase):
    def estimar(self, formato, perfil):
        import estimador
        from cmds import estimar
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "meta.json").write_text(f'{{"formato": "{formato}", "perfil": "{perfil}"}}', encoding="utf-8")
            args = types.SimpleNamespace(slug="x", medicion=None, segundos=None, modo="calidad", gpu="media", jobs=1,
                                         json=True)
            falso = types.SimpleNamespace(PIPELINE_DIR=ROOT / "pipeline", slug_dir=lambda _: d)
            real, visto = estimador.estimar, {}

            def espia(*a, **k):
                visto.update(k)
                return real(*a, **k)

            with mock.patch.object(estimador, "estimar", espia), contextlib.redirect_stdout(io.StringIO()):
                estimar.run(args, falso)
            import json
            return json.loads((d / "estimacion.json").read_text(encoding="utf-8")), visto["perfil"]

    def test_documental_de_muestra(self):
        e, _ = self.estimar("3d-documental", "muestra")
        self.assertEqual(e["segundos"], 150.0)

    def test_cartoon_pro(self):
        _, perfil = self.estimar("cartoon", "pro")
        self.assertEqual(perfil["kit"], "pro")

    def test_la_nota_de_resulta_que(self):
        from resulta_que import cli
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("El zip trae el fondo", cli.estimar(Path(tmp))["nota"])


class Windows(unittest.TestCase):
    def test_blender_por_version_entre_carpetas(self):
        import render
        with tempfile.TemporaryDirectory() as tmp:
            pf, la = Path(tmp) / "pf", Path(tmp) / "la"
            for d in (pf / "Blender Foundation" / "Blender 4.2", pf / "Blender Foundation" / "Blender 5.2",
                      la / "Programs" / "Blender Foundation" / "Blender 5.10"):
                d.mkdir(parents=True)
            env = {"PROGRAMFILES": str(pf), "LOCALAPPDATA": str(la), "PROGRAMFILES(X86)": str(Path(tmp) / "x86")}
            with mock.patch.object(render, "IS_WIN", True), mock.patch.dict(os.environ, env):
                nombres = [p.parent.name for p in render.blender_candidates()]
        self.assertEqual(nombres, ["Blender 5.10", "Blender 5.2", "Blender", "Blender 4.2"])

    def test_los_mensajes_usan_el_interprete_que_corre(self):
        for n in ("cut_voice_es", "fish_tts", "stills_check", "upscale_psx", "critic"):
            linea = next(x for x in (ROOT / "pipeline" / f"{n}.py").read_text(encoding="utf-8").splitlines()
                         if x.startswith("PY = "))
            for nombre, esperado in (("nt", f'"{sys.executable}"'), ("posix", "python3")):
                ns = {"os": types.SimpleNamespace(name=nombre), "sys": sys}
                exec(linea, ns)
                self.assertEqual(ns["PY"], esperado, n)

    def test_pep668_sirve_en_cmd_y_powershell(self):
        with mock.patch.object(check.os, "name", "nt"):
            texto = check.salida_pep668()
        self.assertIn(r'"%USERPROFILE%\.venv-canal"', texto)
        self.assertIn(r'& "$HOME\.venv-canal\Scripts\pip"', texto)

    def test_los_scripts_reconfiguran_la_salida(self):
        for n in ("acabado_pro character_psx charts_doc qa_premium qa_premium_roblox qa_sync roblox_faces "
                  "roblox_grade roblox_ropa").split():
            self.assertIn('reconfigure(encoding="utf-8"', (ROOT / "pipeline" / f"{n}.py").read_text(encoding="utf-8"), n)

    def test_las_pruebas_leen_y_escriben_en_utf8(self):
        fuera = []
        for f in sorted((ROOT / "tests").rglob("*.py")):
            fuera += [f"{f.name}:{n.lineno}" for n in sin_encoding(f.read_text(encoding="utf-8"))]
        self.assertEqual(fuera, [])


class RondaSeis(unittest.TestCase):
    def test_ninguna_orden_del_chequeo_es_relativa(self):
        salida = io.StringIO()
        with mock.patch.object(check, "py_import", return_value=False), \
                mock.patch.object(check, "contar", return_value=0), \
                mock.patch.object(check, "assets_por_pack", return_value={"low-poly": (0, 48)}), \
                contextlib.redirect_stdout(salida):
            check.imprimir(check.comprobar(red=False), color=False)
        texto = salida.getvalue() + check.INSTALAR_PYTHON + check.ACTUALIZAR
        self.assertIsNone(re.search(r"(?<![\\/\w])setup[\\/]\w+\.py", texto))
        for n in ("check.py", "descargar_assets.py", "descargar_recursos.py"):
            self.assertIn(f'"{check.SKILL_DIR / "setup" / n}"', texto)

    def test_se_avisa_del_kit_antes_de_actualizar(self):
        antes, seccion = CAMBIOS.split("\n1. ")[0], CAMBIOS.split("## 1.2.1")[1].split("\n## ")[0]
        for texto in (antes, seccion, CAMBIOS.split("## 1.2.0")[1], check.ACTUALIZAR):
            self.assertIn("termínalo antes de actualizar", " ".join(texto.split()))
        for texto in (antes, check.ACTUALIZAR):      # quien salta desde 1.1.0 trae los cambios de las dos versiones
            plano = " ".join(texto.split())
            self.assertIn("cartoon (también pro), Roblox (también premium), documental 3D y 3D animado", plano)
            self.assertNotIn("Roblox", plano.split("Low-poly")[1].split("no cambian")[0] if "Low-poly" in plano else "")
        self.assertIn("Roblox (también premium)", " ".join(seccion.split()))


class QaLipsync(unittest.TestCase):
    def medir(self, abierto):
        cap = types.SimpleNamespace(isOpened=lambda: abierto, get=lambda _: 24, set=lambda *a: None,
                                    read=lambda: (False, None), release=lambda: None)
        cv2 = types.SimpleNamespace(VideoCapture=lambda _: cap, CAP_PROP_FPS=5, CAP_PROP_POS_FRAMES=1)
        vision = mock.MagicMock()
        tasks = types.SimpleNamespace(BaseOptions=mock.MagicMock(), vision=vision)
        mods = {"cv2": cv2, "numpy": types.ModuleType("numpy"), "mediapipe": types.ModuleType("mediapipe"),
                "mediapipe.tasks": types.ModuleType("mediapipe.tasks"), "mediapipe.tasks.python": tasks}
        import qa_lipsync
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, mods):
            modelo = Path(tmp) / "modelo_ñ.task"
            modelo.write_bytes(b"x")
            qa_lipsync.medir_video(Path(tmp) / "clip_ñ.mp4", 0, 1.0, modelo)

    def test_no_se_abre(self):
        with self.assertRaisesRegex(SystemExit, "no pudo abrir"):
            self.medir(False)

    def test_sin_cuadros(self):
        with self.assertRaisesRegex(SystemExit, "ningún cuadro"):
            self.medir(True)


class Marca(unittest.TestCase):
    def test_negaciones_y_marcas(self):
        from resulta_que import jurado
        for m in ("sin MARCA visible", "no hay MARCA", "no veo MARCA", "sin logos ni MARCA", "nada de MARCA",
                  "tampoco MARCA", "limpia, ningún logo ni MARCA"):
            self.assertFalse(jurado.es_marca(8, m), m)
            self.assertFalse(jurado.es_marca(1, m), m)
        for nota, m in ((1, "MARCA"), (8, "MARCA: logo"), (7, "— MARCA de agua"), (1, "tiene MARCA de agua")):
            self.assertTrue(jurado.es_marca(nota, m), m)
        self.assertFalse(jurado.es_marca(9, "se ve bien, lejos de cualquier MARCA"))


if __name__ == "__main__":
    unittest.main()
