"""say.txt con etiquetas «>> NOMBRE:» (guion de dialogo): no cuentan como palabras."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
import finish_roblox as FR


class EtiquetasSay(unittest.TestCase):
    def test_etiquetas_no_son_palabras(self):
        s = 'Hola mundo.\n>> MAMÁ: Diez, nueve.\n>> NARRADOR: Y corren.\n'
        self.assertEqual([t for t, _ in FR.script_tokens(s)],
                         ['Hola', 'mundo.', 'Diez,', 'nueve.', 'Y', 'corren.'])

    def test_etiquetas_de_dos_palabras_y_pegadas(self):
        s = '>> EL NOOB: "Hola."\n>>PRO:Vete ya.\n'
        self.assertEqual([t for t, _ in FR.script_tokens(s)], ['Hola.', 'Vete', 'ya.'])

    def test_mayuscula_real_sigue_siendo_grito(self):
        toks = FR.script_tokens('>> PRO: ¡NO! ahora\n')
        self.assertEqual(toks, [('¡NO!', True), ('ahora', False)])

    def test_guion_sin_etiquetas_igual(self):
        self.assertEqual(len(FR.script_tokens('uno dos «tres cuatro» cinco')), 5)


if __name__ == '__main__':
    unittest.main()


class ArmarUsaAcabadoPro(unittest.TestCase):
    def test_armar_roblox_pasa_pro(self):
        src = (Path(__file__).resolve().parents[1] / 'pipeline' / 'cmds' / 'armar.py').read_text(encoding='utf-8')
        i = src.index('renderer == "finish_roblox"')
        self.assertIn('"--pro"', src[i:i + 400])
