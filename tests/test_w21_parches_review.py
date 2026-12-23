"""Parches de la ronda de review del roblox: forma de la tabla (sin bpy)."""
import re
import unittest
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / 'blender' / 'kit_roblox_pro.py').read_text(encoding='utf-8')


class Parches(unittest.TestCase):
    def test_plantillas_existen(self):
        plantillas = set(re.findall(r"^    '(\w+)': dict\(id='\1'", SRC, re.M))
        usados = set(re.findall(r"_pj\('(\w+)'", SRC))
        self.assertTrue(usados)
        self.assertLessEqual(usados, plantillas)

    def test_planos_validos(self):
        i = SRC.index('PARCHES = {'); j = SRC.index('\n}\n', i)
        claves = {int(k) for k in re.findall(r'^    (\d+): dict', SRC[i:j], re.M)}
        self.assertTrue(claves)
        self.assertTrue(all(1 <= k <= 37 for k in claves))

    def test_camaras_con_lente(self):
        self.assertIn('lente=lente', SRC)
        self.assertIn('_aplicar_parche(spec, n)', SRC)


if __name__ == '__main__':
    unittest.main()
