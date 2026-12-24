"""W94: bajos de la ronda 6 de W92 (PowerShell, Blender viejo, órdenes absolutas y cartoon pro)."""
import contextlib
import io
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "setup", ROOT / "pipeline"):
    sys.path.insert(0, str(p))

import check
import cloud_pack
import estimador
import registro
import render

class BlenderViejo(unittest.TestCase):
    @contextlib.contextmanager
    def solo_45(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "pf" / "Blender Foundation" / "Blender 4.5" / "blender.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            env = {"PROGRAMFILES": str(Path(tmp) / "pf"), "LOCALAPPDATA": str(Path(tmp) / "la"),
                   "PROGRAMFILES(X86)": str(Path(tmp) / "x86")}
            with mock.patch.object(render, "IS_WIN", True), mock.patch.dict(os.environ, env), \
                    mock.patch.object(render.shutil, "which", return_value=None):
                yield exe

    def test_render_dice_que_es_vieja(self):
        with self.solo_45(), self.assertRaises(SystemExit) as e:
            render.find_blender("blender")
        texto = str(e.exception)
        self.assertIn("tienes Blender 4.5", texto)
        self.assertIn("5.2 o más nuevo", texto)
        self.assertNotIn("no encuentro Blender", texto)
        self.assertNotIn("nube", texto)

    def test_el_chequeo_muestra_la_version_vieja(self):
        with self.solo_45() as exe, \
                mock.patch.object(check, "leer_config", return_value=({}, [])), \
                mock.patch.object(check, "cmd_version", lambda c: "Blender 4.5.3 LTS" if c == str(exe) else None):
            fila = next(f for f in check.comprobar(red=False) if f["nombre"].startswith("Blender"))
        self.assertEqual(fila["detalle"].split(" · ")[0],
                         "Blender 4.5.3 LTS: instala 5.2 o más nuevo desde blender.org/download")


class Ordenes(unittest.TestCase):
    AVISO = "(en PowerShell, pon & delante)"

    def test_orden_en_windows_y_en_mac(self):
        with mock.patch.object(check, "orden_python", return_value='"C:\\Python 313\\python.exe"'), \
                mock.patch.object(check.os, "name", "nt"):
            texto = check.orden("setup/check.py")
        self.assertTrue(texto.endswith(self.AVISO), texto)
        self.assertIn(f'"{check.SKILL_DIR / "setup/check.py"}"', texto)
        with mock.patch.object(check.os, "name", "posix"):
            self.assertNotIn("PowerShell", check.orden("setup/check.py"))

    def test_los_cinco_scripts_avisan_del_ampersand(self):
        for n in ("cut_voice_es", "fish_tts", "stills_check", "upscale_psx", "critic"):
            fuente = (ROOT / "pipeline" / f"{n}.py").read_text(encoding="utf-8")
            linea = next(x for x in fuente.splitlines() if x.startswith("PS = "))
            for nombre, esperado in (("nt", " " + self.AVISO), ("posix", "")):
                ns = {"os": mock.Mock()}
                ns["os"].name = nombre
                exec(linea, ns)
                self.assertEqual(ns["PS"], esperado, n)
            for usa in (x for x in fuente.splitlines() if "{PY}" in x and "-m pip" in x):
                self.assertIn("{PS}", usa, n)
            self.assertIsNone(re.search(r"\{PY\} (setup|pipeline)/", fuente), n)

    def test_sin_python3_literal_en_los_mensajes(self):
        for n in ("pipeline/resulta_que/caza.py", "pipeline/render.py", "pipeline/cloud_pack.py",
                  "pipeline/cloud_pack_miniatura.py", "pipeline/cmds/new.py", "setup/descargar_recursos.py",
                  "setup/descargar_cartoon_pro.py"):
            if n == "pipeline/cloud_pack_miniatura.py" and not (ROOT / n).is_file():
                continue          # no viaja en el zip del alumno (FUERA_RUTAS de empaquetar_zip.py)
            for x in (ROOT / n).read_text(encoding="utf-8").splitlines():
                self.assertIsNone(re.search(r"(print|sys\.exit|SystemExit|cmd =|Primera vez|Empieza).*python3 ", x), f"{n}: {x}")

    def test_el_aviso_de_props_sin_bajar_da_la_orden(self):
        salida, antes = io.StringIO(), os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            short = Path(tmp) / "shorts" / "demo"
            short.mkdir(parents=True)
            (short / "meta.json").write_text(json.dumps({"formato": "low-poly"}), encoding="utf-8")
            (short / "escenas.py").write_text("import escena_largo\n", encoding="utf-8")   # calco PSX largo
            try:
                os.chdir(tmp)
                with mock.patch.object(sys, "argv", ["cloud_pack.py", "demo", "--etapa", "stills"]), \
                        mock.patch.object(cloud_pack, "_disponibles", return_value={}), \
                        mock.patch.object(cloud_pack.tarfile, "open", side_effect=RuntimeError("corte")), \
                        contextlib.redirect_stdout(salida), self.assertRaisesRegex(RuntimeError, "corte"):
                    cloud_pack.main()
            finally:
                os.chdir(antes)
        texto = salida.getvalue()
        self.assertIn(str(check.SKILL_DIR / "setup/descargar_premium.py"), texto)
        self.assertIn("--polyhaven ", texto)
        self.assertNotIn("{", texto)

    def test_los_props_del_largo_solo_salen_si_la_escena_lo_importa(self):
        with tempfile.TemporaryDirectory() as tmp:
            short = Path(tmp).resolve()
            with mock.patch.object(cloud_pack, "_disponibles", return_value={}):
                self.assertEqual(cloud_pack.props_polyhaven(short=short), (None, [], []))     # sin escenas.py
                (short / "escenas.py").write_text("import kit_lowpoly\n", encoding="utf-8")
                self.assertEqual(cloud_pack.props_polyhaven(short=short), (None, [], []))
                (short / "escenas.py").write_text("import escena_largo\n", encoding="utf-8")
                props, incluidos, faltan = cloud_pack.props_polyhaven(short=short)
            shutil.rmtree(props, ignore_errors=True)
            self.assertIn("Sofa_01", faltan)

    def test_ninguna_cadena_sin_f_lleva_orden(self):
        for carpeta in ("pipeline", "setup", "blender"):
            for p in (ROOT / carpeta).rglob("*.py"):
                for n in ast.walk(ast.parse(p.read_text(encoding="utf-8-sig"))):
                    if isinstance(n, ast.Constant) and isinstance(n.value, str):
                        self.assertNotIn("{orden(", n.value, f"{p.relative_to(ROOT)}:{n.lineno}")

    def test_el_fondo_manual_usa_la_ruta_absoluta(self):
        fuente = (ROOT / "pipeline" / "resulta_que" / "render.py").read_text(encoding="utf-8")
        self.assertNotIn("-P blender/", fuente)
        self.assertNotIn("-P blender/", (ROOT / "formatos" / "resulta-que.md").read_text(encoding="utf-8"))


class CartoonPro(unittest.TestCase):
    def mensaje(self, perfil):
        return estimador.mensaje(estimador.estimar(None, "cartoon", perfil=registro.get_format("cartoon", perfil=perfil)))

    def test_el_pro_avisa_de_la_nube_y_del_minimo(self):
        texto = self.mensaje("pro")
        for trozo in ("conviene hacerla en la nube", "es un mínimo", "formatos/cartoon-pro.md"):
            self.assertIn(trozo, texto)
        self.assertNotIn("conviene hacerla en la nube", self.mensaje(None))

    def test_las_cifras_del_pro_son_las_de_su_guia(self):
        """RD-AB: el aviso da lo medido en formatos/cartoon-pro.md. Si alguien vuelve a medir y cambia la guía,
        esta prueba falla hasta que PRO_MEDIDO de estimador.py diga lo mismo."""
        guia = " ".join((ROOT / "formatos" / "cartoon-pro.md").read_text(encoding="utf-8").split())
        seg = estimador._n(estimador.PRO_MEDIDO["segundos"])
        creditos = estimador.PRO_MEDIDO["creditos"]
        self.assertIn(f"Short de {seg} s:", guia)
        self.assertIn(f"costó {creditos} créditos en total", guia)
        texto = " ".join(self.mensaje("pro").split())
        self.assertIn(f"en un short de {seg} s", texto)
        self.assertIn(f"costó {creditos} créditos en total", texto)


class FinalesDeLinea(unittest.TestCase):
    """M2 del README: Git para Windows (autocrlf=true) deja los .sh con CRLF y bash se cae en la caja."""
    SED = "sed -i 's/\\r$//'"

    def test_las_guias_quitan_los_crlf_antes_de_lanzar_la_caja(self):
        for guia in ("render-nube.md", "3d-animado.md"):
            texto = (ROOT / "formatos" / guia).read_text(encoding="utf-8")
            lanzar = list(re.finditer(r"bash (pipeline/)?cloud_box\.sh", texto))
            self.assertTrue(lanzar, guia)
            for m in lanzar:   # cada lanzamiento: el sed antes, en su bloque de código o, fuera de bloques, en su sección
                antes = texto[:m.start()]
                marca = "```" if antes.count("```") % 2 else "\n## "
                tramo = antes[max(antes.rfind(marca), 0):]
                self.assertIn(f"{self.SED} {m[1] or ''}cloud_box.sh", tramo, f"{guia}:{antes.count(chr(10)) + 1}")
        nube = (ROOT / "formatos" / "render-nube.md").read_text(encoding="utf-8")
        for m in re.finditer(r"tar xf \S+ (\S+cloud_box\.sh)", nube):   # el que sale del propio paquete
            self.assertIn(f"{self.SED} {m[1]}", nube[m.end():m.end() + 300])

    def test_el_paquete_lleva_los_sh_en_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skill"
            (skill / "pipeline").mkdir(parents=True)
            (skill / "pipeline" / "caja.sh").write_bytes(b"set -e\r\necho hola\r\n")
            (skill / "pipeline" / "otro.py").write_bytes(b"x = 1\r\n")
            paquete = Path(tmp) / "p.tar"
            with tarfile.open(paquete, "w") as t:
                cloud_pack.agregar_skill(t, skill)
            with tarfile.open(paquete) as t:
                self.assertEqual(t.extractfile("skill/pipeline/caja.sh").read(), b"set -e\necho hola\n")
                self.assertEqual(t.extractfile("skill/pipeline/otro.py").read(), b"x = 1\r\n")
                self.assertEqual(t.getnames().count("skill/pipeline/caja.sh"), 1)

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "necesita bash")
    def test_sin_los_crlf_bash_lee_la_caja(self):
        texto = (ROOT / "pipeline" / "cloud_box.sh").read_bytes()
        self.assertNotIn(b"\r", texto)
        with tempfile.TemporaryDirectory() as tmp:
            caja = Path(tmp) / "cloud_box.sh"
            caja.write_bytes(texto.replace(b"\n", b"\r\n"))           # lo que deja un clon de Windows
            self.assertNotEqual(subprocess.run(["bash", "-n", str(caja)], capture_output=True).returncode, 0)
            caja.write_bytes(re.sub(rb"\r$", b"", caja.read_bytes(), flags=re.M))   # lo mismo que hace el sed
            self.assertEqual(subprocess.run(["bash", "-n", str(caja)], capture_output=True).returncode, 0)


class Textos(unittest.TestCase):
    def test_el_catalogo_de_sfx_cuadra_con_los_archivos(self):
        # la lista que viaja en el zip, no la carpeta: el alumno puede sumar efectos suyos
        base = ROOT / "recursos" / "sfx-cc0"
        lista = json.loads((base / "sfx_list.json").read_text(encoding="utf-8"))["categories"].values()
        rutas = [base / c["file"] for categoria in lista for c in categoria]
        for f in rutas:
            self.assertTrue(f.is_file(), f)
        propios = [f for f in rutas if f.suffix == ".wav"]
        ajenos = [f for f in rutas if f.suffix == ".mp3"]
        catalogo = (ROOT / "recursos" / "sfx-cc0-catalogo.md").read_text(encoding="utf-8")
        self.assertIn(f"Los {len(propios) + len(ajenos)} efectos", catalogo)
        self.assertIn(f"{len(propios)} son propios", catalogo)
        for f in propios + ajenos:
            self.assertIn(f.name, catalogo)
        self.assertIn(f"{len(propios)} WAV", (ROOT / "recursos" / "LICENCIAS.md").read_text(encoding="utf-8"))

    def test_safari_con_las_dos_formas_del_espanol(self):
        for texto in ((ROOT / "CAMBIOS.md").read_text(encoding="utf-8"), check.ACTUALIZAR):
            plano = " ".join(texto.split())
            self.assertIn("En Mac (Safari):", plano)
            self.assertIn("Configuración (en España, Ajustes)", plano)
            self.assertIn("borra esa carpeta y usa la orden tar", plano)


if __name__ == "__main__":
    unittest.main()
