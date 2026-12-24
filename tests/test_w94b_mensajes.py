"""W94b: los mensajes de Windows y de Mac que se copian (PowerShell, rutas, Blender viejo y créditos)."""
import contextlib
import io
import json
import os
import plistlib
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "setup", ROOT / "pipeline"):
    sys.path.insert(0, str(p))

import check
import render
import studio
from cmds import new
from resulta_que import render as rq

PY_WIN = '"C:\\Users\\Juan Perez\\Python313\\python.exe"'


@contextlib.contextmanager
def windows():
    """os.name='nt' solo para check.py: cambiarlo en todo el proceso rompería pathlib en Mac."""
    with mock.patch.object(check, "os", types.SimpleNamespace(name="nt", environ=os.environ)), \
            mock.patch.object(check, "orden_python", return_value=PY_WIN):
        yield


def codigo(texto):
    """Lo que se copia: líneas indentadas con 4 espacios y tramos entre comillas invertidas."""
    return [x for x in texto.splitlines() if x.startswith("    ") and '.py"' in x] + re.findall(r"`([^`]+)`", texto)


class NotaFueraDelCodigo(unittest.TestCase):
    def test_orden_sin_aviso(self):
        with windows():
            self.assertIn("PowerShell", check.orden("setup/check.py"))
            self.assertNotIn("PowerShell", check.orden("setup/check.py", aviso=False))
            self.assertTrue(check.orden("x.py", "a", aviso=False).endswith(" a"))

    def leeme_pro(self):
        with tempfile.TemporaryDirectory() as tmp:
            shorts = Path(tmp) / "shorts"
            args = types.SimpleNamespace(slug="demo-pro", formato="cartoon", format_option=None, perfil="pro",
                                         estilo="actual", premium=False, resolution="2k", tema=None)
            with mock.patch.object(studio, "shorts_dir", return_value=shorts), \
                    mock.patch.object(studio, "mark_time"), contextlib.redirect_stdout(io.StringIO()):
                new.run(args, studio)
            return (shorts / "demo-pro" / "LEEME.md").read_text(encoding="utf-8")

    def test_leeme_del_cartoon_pro_en_windows(self):
        with windows():
            texto = self.leeme_pro()
        self.assertIn("En PowerShell, pon & delante:\n\n    " + PY_WIN, texto)
        ordenes = codigo(texto)
        self.assertTrue(ordenes)
        for x in ordenes:
            self.assertNotIn("PowerShell", x)

    def test_leeme_del_cartoon_pro_fuera_de_windows(self):
        with mock.patch.object(check, "pide_ampersand", return_value=False):
            self.assertNotIn("PowerShell", self.leeme_pro())


def sin_blender(es_win):
    with mock.patch.object(render, "IS_WIN", es_win), mock.patch.object(render.shutil, "which", return_value=None), \
            mock.patch.object(render, "blender_candidates", return_value=[]):
        try:
            render.find_blender(str(ROOT / "no-existe" / "blender"))
        except SystemExit as e:
            return str(e)
    raise AssertionError("tenía que salir")


class SinBlender(unittest.TestCase):
    def test_windows(self):
        with windows():
            texto = sin_blender(True)
        self.assertIn("En PowerShell, pon & delante:\n     `" + PY_WIN, texto)
        for x in codigo(texto):
            self.assertNotIn("PowerShell", x)
        self.assertIn(check.BARRAS, texto)

    def test_mac(self):
        with mock.patch.object(check, "pide_ampersand", return_value=False):
            texto = sin_blender(False)
        self.assertNotIn("PowerShell", texto)
        self.assertNotIn(check.BARRAS, texto)

    def test_creditos_como_en_la_skill(self):
        texto = sin_blender(False)
        self.assertIn("ronda 17-18 cr", texto)
        self.assertIn("studio.py estimar <slug>", texto)
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(skill, r"12 créditos entre stills y clay, y 5-6 más")


class BlenderEnMac(unittest.TestCase):
    @contextlib.contextmanager
    def apps(self, *apps):
        """apps: (carpeta, nombre.app, versión del Info.plist o None)."""
        with tempfile.TemporaryDirectory() as tmp:
            for carpeta, nombre, version in apps:
                contents = Path(tmp) / carpeta / nombre / "Contents"
                (contents / "MacOS").mkdir(parents=True)
                (contents / "MacOS" / "Blender").write_bytes(b"")
                if version:
                    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": version}))
            with mock.patch.object(render, "IS_WIN", False), \
                    mock.patch.object(render, "APPS_MAC", Path(tmp) / "sistema"), \
                    mock.patch.object(render.Path, "home", return_value=Path(tmp) / "casa"), \
                    mock.patch.object(render.shutil, "which", return_value=None):
                (Path(tmp) / "casa").mkdir(exist_ok=True)
                yield Path(tmp)

    def elegido(self, tmp):
        return Path(render.find_blender("blender")).relative_to(tmp).parts

    def test_solo_una_vieja(self):
        for nombre, version in (("Blender 4.5.app", "4.5.3"), ("Blender.app", "4.5.3"), ("Blender 4.5.app", None)):
            with self.apps(("sistema", nombre, version)), self.assertRaises(SystemExit) as e:
                render.find_blender("blender")
            self.assertIn("tienes Blender 4.5", str(e.exception))

    def test_la_nueva_gana_a_la_vieja(self):
        for vieja in (("sistema", "Blender 4.5.app", "4.5.3"), ("sistema", "Blender.app", "4.5.3"),
                      ("sistema", "Blender 4.5.app", None)):
            with self.apps(vieja, ("casa/Applications", "Blender 5.2.app", "5.2.0")) as tmp:
                self.assertEqual(self.elegido(tmp)[2], "Blender 5.2.app", vieja)

    def test_solo_la_nueva_y_sin_numero(self):
        for app in (("sistema", "Blender 5.2.app", "5.2.0"), ("sistema", "Blender.app", None),
                    ("sistema", "Blender.app", "5.2.0")):
            with self.apps(app) as tmp:
                self.assertEqual(self.elegido(tmp)[1], app[1])

    def test_el_plist_manda_sobre_el_nombre(self):
        with self.apps(("sistema", "Blender 5.2.app", "4.5.0")), self.assertRaises(SystemExit):
            render.find_blender("blender")


class BlenderBin(unittest.TestCase):
    APP = "/Users/juan/Applications/Blender.app"

    def test_mac_con_la_carpeta_app(self):
        texto = check.nota_blender_bin(self.APP + "/", "/x/Blender", windows=False)
        self.assertIn(self.APP + "/Contents/MacOS/Blender", texto)
        self.assertNotIn(check.BARRAS, texto)
        self.assertNotIn("no existe", texto)

    def test_no_dice_no_existe_si_hay_blender(self):
        self.assertNotIn("no existe", check.nota_blender_bin("/mal/blender", "/x/Blender", windows=False))
        self.assertIn("no existe", check.nota_blender_bin("/mal/blender", None, windows=False))
        self.assertIn(check.BARRAS, check.nota_blender_bin("C:/mal.exe", None, windows=True))

    def test_la_fila_del_chequeo(self):
        with mock.patch.object(check, "leer_config", return_value=({"blender_bin": self.APP}, [])), \
                mock.patch.object(check.shutil, "which", return_value=None), \
                mock.patch.object(check, "buscar_blender", return_value="/x/Blender"), \
                mock.patch.object(check, "cmd_version", lambda c: "Blender 5.2.0" if c == "/x/Blender" else None), \
                mock.patch.object(check, "gpu", return_value="GPU"), \
                mock.patch.object(check, "nota_blender_bin", wraps=check.nota_blender_bin) as nota:
            fila = next(f for f in check.comprobar(red=False) if f["nombre"].startswith("Blender"))
        nota.assert_called_once_with(self.APP, "/x/Blender")
        self.assertEqual(fila["estado"], "OK")
        self.assertNotIn("no existe", fila["detalle"])


class FondoParkour(unittest.TestCase):
    def mensaje(self, os_name, plataforma):
        with mock.patch.object(rq, "FONDO", ROOT / "no-existe.mp4"), \
                mock.patch.object(rq, "buscar_blender", return_value=None), \
                mock.patch.object(rq, "os", types.SimpleNamespace(name=os_name)), \
                mock.patch.object(rq.sys, "platform", plataforma), self.assertRaises(ValueError) as e:
            rq.fondo_de(ROOT, {})
        return str(e.exception).split("Para crearlo")[1]

    def test_mac(self):
        texto = self.mensaje("posix", "darwin")
        self.assertIn('"/Applications/Blender.app/Contents/MacOS/Blender" -b -P', texto)
        self.assertNotIn("PowerShell", texto)

    def test_windows(self):
        texto = self.mensaje("nt", "win32")
        self.assertIn('(en PowerShell, con & delante): "ruta/a/Blender" -b -P', texto)


class EquipoListo(unittest.TestCase):
    def test_la_ultima_orden_lleva_la_ruta(self):
        salida = io.StringIO()
        with windows(), contextlib.redirect_stdout(salida):
            check.imprimir([check.fila("x", "OK", "y")], color=False)
        texto = salida.getvalue()
        self.assertIn(f'    {PY_WIN} "{check.SKILL_DIR / "pipeline/studio.py"}" new <slug> low-poly\n', texto)
        self.assertNotIn("<ruta de la skill>", texto)


if __name__ == "__main__":
    unittest.main()
