"""W21 Roblox: pruebas de la lógica pura (caras, cámara, grade, subtítulos, cues, escena). Blender se valida en la caja."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
import roblox_cam as RC, roblox_cues as CU, roblox_escena as ES, roblox_faces as RF, roblox_grade as GR, roblox_subs as SB


class Caras(unittest.TestCase):
    def test_28_caras_y_atlas(self):
        self.assertEqual(len(RF.NOMBRES), 28)
        with tempfile.TemporaryDirectory() as d:
            im = RF.generar_atlas('femenina', Path(d) / 'a.png')
            self.assertEqual(im.size, (3072, 2560))
            self.assertGreater(im.getchannel('A').getbbox()[2], 2500)
        self.assertEqual(RF.posicion('neutra'), (0, 0))
        self.assertEqual(RF.COLS * RF.ROWS, 30)

    def test_vida_hermanas_y_parpadeo(self):
        v = RF.vida('miedo', 60, plano=3)
        gaps = [b[0] - a[0] for a, b in zip(v, v[1:])]
        self.assertGreater(len(v), 2)
        self.assertEqual(RF.vida('miedo', 60, plano=3), v)  # determinista por plano
        self.assertEqual(RF.vida('neutra', 10), [(0, 'neutra')])
        w = RF.vida('neutra', 90, plano=5)
        self.assertIn('parpadeo', [c for _, c in w])
        i = [c for _, c in w].index('parpadeo')
        self.assertEqual(w[i + 1][0] - w[i][0], 3)
        self.assertTrue(8 <= w[i][0] <= 22)


class Camara(unittest.TestCase):
    def test_suavizado_60_40(self):
        self.assertAlmostEqual(RC.suave(.5), .5)
        self.assertAlmostEqual(RC.suave(.25), 0.6 * (0.0625 * 3 - 2 * 0.015625) + 0.1)

    def test_siempre_se_mueve_y_limites(self):
        c = RC.plan_camara(1, 20, (0, 0, 1.5), (0, 0, 1.5), (0, 3, 1.2), (0, 3, 1.2))
        self.assertNotEqual(c[0]['pos'], c[-1]['pos'])
        c = RC.plan_camara(1, 10, (9, 9, 9), (9, 9, 9), (0, 0, 1), (0, 0, 1))
        for f in c:
            self.assertLessEqual(abs(f['pos'][0]), 4.7 + 1e-9)
            self.assertLessEqual(f['pos'][2], 4.0)

    def test_barrido_grados(self):
        self.assertEqual([RC.barrido_yaw(i, 10, True, False) for i in range(4)], [-32, -13, -4, 0])
        self.assertEqual([RC.barrido_yaw(i, 10, False, True) for i in (6, 7, 8, 9)], [0, 7, 19, 36])

    def test_temblor_senos(self):
        p, o, r = RC.temblor(5, 1, 1.0)
        self.assertTrue(all(abs(x) <= .04 for x in p) and all(abs(x) <= .08 for x in o) and abs(r) <= 2.5)
        self.assertEqual(RC.temblor(5, 1, 0)[2], 0)


class Grade(unittest.TestCase):
    def test_filtro_cifras(self):
        f = GR.filtro()
        for s in ('saturation=1.3', '0.2/0.16', '0.42/0.4', '0.65/0.66', '0.85/0.87', '1/1', 'sigma=14', 'all_opacity=0.06', 'screen'):
            self.assertIn(s, f)

    def test_aplica_con_ffmpeg(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / 'a.mp4', Path(d) / 'b.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=108x192:r=30:d=1', str(src)], check=True)
            GR.aplicar(src, out)
            r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height,r_frame_rate', '-of', 'csv=p=0', str(out)],
                               capture_output=True, encoding="utf-8", text=True)
            self.assertIn('108,192,30/1', r.stdout)


class Subs(unittest.TestCase):
    def w(self, txt):
        return [dict(word=x, start=i * .3, end=i * .3 + .25, quien='NARRADOR', fuerte=False) for i, x in enumerate(txt.split())]

    def test_patron_585(self):
        s = SB.tamano_base()
        self.assertTrue(60 <= s <= 110)
        self.assertLess(abs(SB.ancho_texto(SB.PATRON, s) - 585), 12)

    def test_regla_palabra_corta_y_bro(self):
        fr = SB.frases(self.w('Bro, mi casa vale menos que un sombrero de pollo'))
        self.assertEqual(fr[0]['texto'], 'BRO!')
        for f in fr:
            self.assertLessEqual(len(f['texto'].split()), 4)
        fr = SB.frases(self.w('Al pro nunca de los'))
        self.assertEqual(len(fr[0]['texto'].split()), 3)
        fr = SB.frases(self.w('mira que de todos'))
        self.assertEqual(fr[0]['texto'], 'mira que de todos')  # 3.ª corta ('de') -> 4 palabras

    def test_grito_rojo_mayusculas_y_hablante(self):
        w = self.w('hola amigo ya vengo')
        for x in w[2:]:
            x['fuerte'] = True; x['quien'] = 'MAMÁ'
        fr = SB.frases(w)
        self.assertFalse(fr[0]['rojo'])
        self.assertTrue(fr[1]['rojo'] and fr[1]['texto'] == 'YA VENGO')
        t = SB.tiempos(fr, 5.0)
        self.assertEqual(t[0]['t0'], 0.0)
        self.assertAlmostEqual(t[1]['t0'], fr[1]['t0'] - .07, places=2)

    def test_capa_posicion_747(self):
        im = SB.capa((1080, 1920), 'HOLA', False)
        b = im.getbbox()
        self.assertAlmostEqual((b[1] + b[3]) / 2, 1920 * .747, delta=40)


class Cues(unittest.TestCase):
    def test_densidad_y_whoosh(self):
        shots = [dict(id=i, ini=i * 1.4, fin=i * 1.4 + 1.4, acciones=['correr'] if i % 3 == 0 else ['agarrar'], barrido=(i in (6, 9)),
                      cara='miedo' if i % 5 == 0 else 'neutra', remate=(i == 30)) for i in range(36)]
        c = CU.cues(shots, 50.4)
        self.assertGreaterEqual(len(c) / 50.4, 0.9)
        self.assertEqual(sum(1 for x in c if x['nombre'] == 'whoosh'), 2)
        self.assertLessEqual(sum(1 for x in c if x['nombre'] in ('jadeo', 'grito_miedo')), 3)
        self.assertTrue(all(x['t'] < 50.4 for x in c))


class Escena(unittest.TestCase):
    def test_quince_muebles_a_135(self):
        v = ES.verificar_muebles()
        self.assertEqual((v['total'], v['escala']), (15, 1.35))

    def test_uv_plantilla(self):
        u0, v0, u1, v1 = ES.uv_region('torso', 'frente')
        self.assertAlmostEqual(u1 - u0, 128 / 585)
        self.assertAlmostEqual(v1 - v0, 128 / 559)
        self.assertEqual(ES.cara_de_normal((0, -1, 0)), 'frente')
        self.assertEqual(ES.cara_de_normal((-1, 0, 0)), 'izquierda' if False else 'derecha')

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_plan_calco_completo(self):
        p = ROOT / '_calco_ref/calcos/roblox/plan_calco.json'
        plan = json.loads(p.read_text(encoding='utf-8'))
        specs = ES.specs_de_plan(plan)
        self.assertEqual(len(specs), 37)
        self.assertIn(sum(1 for s in specs if s['camara']['barrido']), (6, 7))
        for s in specs:
            c = s['camara']
            self.assertNotEqual(c['desde'], c['hasta'] if c['mira_desde'] == c['mira_hasta'] else None)
            self.assertIn(c['lente'], RC.LENTES)
        self.assertEqual(specs[4]['efecto'], 'llamarada')
        self.assertEqual(specs[19]['efecto'], 'glitch')


if __name__ == '__main__':
    unittest.main()


class AcabadoPro(unittest.TestCase):
    def test_encode_pro_grade_y_subs(self):
        import wave, struct
        from PIL import Image
        from pipeline import finish_roblox as fin
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); fr = d / 'frames'; fr.mkdir()
            for i in range(1, 31):
                Image.new('RGB', (1080, 1920), (190, 120, 60)).save(fr / f'frame_{i:04d}.png')
            wav = d / 'a.wav'
            with wave.open(str(wav), 'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
                w.writeframes(struct.pack('<h', 0) * 48000)
            words = [dict(word=x, start=i * .25, end=i * .25 + .2) for i, x in enumerate('Bro, mira esto ya'.split())]
            words[3]['fuerte'] = True
            r = fin.encode_pro(fr, wav, d / 'f.mp4', 30, words, 'roblox')
            self.assertEqual(r['frames'], 30)
            out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height,codec_name', '-of', 'csv=p=0', str(d / 'f.mp4')],
                                 capture_output=True, encoding="utf-8", text=True).stdout
            self.assertIn('1080,1920', out)
            self.assertTrue((d / 'trozos_subtitulo.json').is_file())
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(d / 'f.mp4'), '-vf', 'select=eq(n\\,0)', '-vframes', '1', str(d / 'c0.png')], check=True)
            im = Image.open(d / 'c0.png').convert('RGB')
            blancos = sum(1 for p in im.crop((0, 1380, 1080, 1500)).getdata() if min(p) > 235)
            self.assertGreater(blancos, 200)  # subtítulo en el cuadro 0 (BRO!)
            r, g, b = im.getpixel((10, 10))
            self.assertGreater(r - b, 130)  # el grade conserva el naranja (saturación sube)
