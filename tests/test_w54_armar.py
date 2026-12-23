"""W54: `armar` de low-poly/psx entrega a la resolución que declara el perfil (`final` del JSON), p. ej. «largo» = x6."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "pipeline" / "cmds"))

import armar  # noqa: E402
import registro  # noqa: E402


def armar_con(meta):
    llamadas = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        studio = SimpleNamespace(
            slug_dir=lambda s: d,
            check_prereqs=lambda *a: None,
            exigir_aprobacion=lambda *a: None,
            load_config=lambda: {},
            render_config=lambda fmt, cfg, estilo=None: registro.get_format(fmt, estilo=estilo)["subs"] | {"fps": 30, "subs": {"renderer": "finish_psx"}},
            mark_time=lambda *a: None,
            final_video=lambda dd: d / "x_final.mp4",
            project_format=lambda dd: registro.project_format(dd),
            run_script=lambda script, args: llamadas.append((script, args)) or 0,
        )
        with self_exit():
            armar.run(SimpleNamespace(slug="x", sin_aprobacion=False), studio)
    return llamadas


class self_exit:
    def __enter__(self):
        return self

    def __exit__(self, tipo, valor, tb):
        return tipo is SystemExit


class ArmarEntregaDelPerfil(unittest.TestCase):
    def test_largo_pasa_final_x6(self):
        llamadas = armar_con({"formato": "low-poly", "estilo": "psx", "perfil": "largo"})
        script, args = llamadas[0]
        self.assertEqual(script, "finish_psx.py")
        self.assertIn("--final", args)

    def test_corto_sigue_en_x4(self):
        llamadas = armar_con({"formato": "low-poly", "estilo": "psx"})
        script, args = llamadas[0]
        self.assertEqual(script, "finish_psx.py")
        self.assertNotIn("--final", args)


if __name__ == "__main__":
    unittest.main()
