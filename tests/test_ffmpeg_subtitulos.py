"""El ffmpeg básico de Homebrew viene sin libass: se busca el completo y, si no está, se dice qué instalar."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import ffmpeg_ruta


def falso_ffmpeg(carpeta, *filtros):
    """Un ffmpeg de mentira que solo sabe listar sus filtros."""
    carpeta.mkdir(parents=True)
    f = carpeta / "ffmpeg"
    f.write_text("#!/bin/sh\ncat <<'FIN'\nFilters:\n" + "".join(f" .. {x:<17} V->V       Texto de ayuda.\n" for x in filtros) + "FIN\n", encoding="utf-8")
    f.chmod(0o755)
    return str(carpeta)


@unittest.skipIf(os.name == "nt", "usa un ffmpeg de mentira escrito en sh")
class FfmpegSinSubtitulos(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.basico = falso_ffmpeg(self.d / "basico", "scale", "bass", "asplit")      # «bass» y «asplit» no son «ass»
        self.completo = falso_ffmpeg(self.d / "completo", "scale", "ass", "subtitles")

    def con(self, path, completos):
        return mock.patch.dict(os.environ, {"PATH": path + os.pathsep + "/usr/bin:/bin"}), mock.patch.object(ffmpeg_ruta, "COMPLETOS", completos)

    def test_usa_el_completo_si_el_del_path_no_sabe(self):
        entorno, sitios = self.con(self.basico, (str(self.d / "no-existe"), self.completo))
        with entorno, sitios:
            self.assertFalse(ffmpeg_ruta.quema_subtitulos())
            self.assertTrue(ffmpeg_ruta.preparar())
            self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], self.completo)
            self.assertTrue(ffmpeg_ruta.quema_subtitulos())

    def test_no_toca_el_path_si_el_tuyo_ya_sabe(self):
        entorno, sitios = self.con(self.completo, (self.basico,))
        with entorno, sitios:
            antes = os.environ["PATH"]
            self.assertTrue(ffmpeg_ruta.preparar())
            self.assertEqual(os.environ["PATH"], antes)

    def test_sin_ninguno_el_montaje_dice_que_instalar(self):
        entorno, sitios = self.con(self.basico, ())
        with entorno, sitios:
            self.assertFalse(ffmpeg_ruta.preparar())
        frames = self.d / "frames"; frames.mkdir()
        for f in (frames / "frame_0001.png", self.d / "subs.ass", self.d / "mix.wav"):
            f.touch()
        import assemble
        with mock.patch.object(assemble, "preparar", lambda: False), mock.patch.object(assemble, "get_duration", lambda _: 1.0), \
                mock.patch.object(sys, "argv", ["assemble.py", str(frames), str(self.d / "mix.wav"), "--subs", str(self.d / "subs.ass"), "-o", str(self.d / "x.mp4")]):
            with self.assertRaises(SystemExit) as caso:
                assemble.main()
        self.assertIn("no sabe quemar subtítulos", str(caso.exception))

    def test_el_chequeo_lo_marca(self):
        sys.path.insert(0, str(ROOT / "setup"))
        import check
        entorno, sitios = self.con(self.basico, ())
        with entorno, sitios, mock.patch.object(check, "modulo_ffmpeg", lambda: ffmpeg_ruta), \
                mock.patch.object(check, "cmd_version", lambda cmd, flag="--version": f"{cmd} version 9"):
            filas = {f["nombre"]: f for f in check.comprobar(red=False)}
        self.assertEqual(filas["ffmpeg"]["estado"], "FALTA")
        self.assertIn(ffmpeg_ruta.INSTALAR, filas["ffmpeg"]["detalle"])


if __name__ == "__main__":
    unittest.main()
