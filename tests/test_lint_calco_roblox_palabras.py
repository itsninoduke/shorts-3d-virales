"""El lint de roblox admite 60 palabras más en un calco (ritmo hablado de la referencia)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import lint_es  # noqa: E402


def _texto(n):
    return "Mamá mira el cojín " * (n // 4)


class LintCalcoRoblox(unittest.TestCase):
    def test_tope_sube_en_calco(self):
        texto = _texto(190)
        sin, _ = lint_es.lint(texto, formato="roblox", calco=False)
        con, _ = lint_es.lint(texto, formato="roblox", calco=True)
        self.assertTrue(any("palabra" in e.lower() for e in sin))
        self.assertFalse(any("palabra" in e.lower() and "máx" in e.lower() for e in con))


if __name__ == "__main__":
    unittest.main()
