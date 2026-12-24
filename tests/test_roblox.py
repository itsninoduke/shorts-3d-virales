"""Verificación local Roblox: sintéticos PIL, ffmpeg real y bpy simulado."""
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import numpy as np
from PIL import Image, ImageChops, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pipeline import finish_roblox as finish, qa_roblox as qa, roblox_textures as textures
from pipeline import lint_es, studio, finish_gate, plan_check, qa_variedad


def run(*args,expected=0):
    r=subprocess.run([str(x) for x in args],capture_output=True,encoding="utf-8", text=True)
    if r.returncode!=expected:
        raise AssertionError(f'{args}: código {r.returncode}\n{r.stderr[-1800:]}\n{r.stdout[-1800:]}')
    return r


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')


def word_list(text,dt=.4):
    return [dict(word=w,start=i*dt,end=(i+1)*dt) for i,w in enumerate(text.split())]


def background():
    im=Image.new('RGB',finish.SIZE,'#C18A45')
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,220,1800),fill='#469C72')
    d.rectangle((770,0,1079,900),fill='#407CBC')
    return im


class FinishTests(unittest.TestCase):
    def test_native_pixels_and_no_text_outside_timing(self):
        im=background(); im.putpixel((100,101),(10,250,81))
        result=finish.finish_frame(im,0)
        self.assertIsNone(ImageChops.difference(im,result).getbbox())
        with self.assertRaises(ValueError): finish.finish_frame(im.resize((270,480)),0)
        groups=finish.subtitle_groups(word_list('Hola mamá'))
        self.assertIsNone(ImageChops.difference(im,finish.finish_frame(im,.8,groups)).getbbox())

    def test_quotes_uppercase_alignment_and_limit(self):
        script='Hola «mira esto ahora». Luego CORRE hacia el patio.'
        asr=word_list('hola mira esto ahora luego corre hacia el patio')
        subs=finish.subtitle_groups(asr,script)
        self.assertTrue(all(1<=len(s['text'].split())<=3 for s in subs))
        self.assertEqual([s['text'] for s in subs if s['shout']],['MIRA ESTO AHORA.','CORRE'])
        with self.assertRaises(ValueError): finish.subtitle_groups(asr,'hola otra cosa')
        bad=list(asr); bad[0]=dict(bad[0],word='adiós')
        with self.assertRaises(ValueError): finish.subtitle_groups(bad,script)
        with self.assertRaises(ValueError): finish.subtitle_groups(word_list('«hola'))
        with self.assertRaises(ValueError): finish.subtitle_groups([dict(word='hola',start=1,end=2),dict(word='sí',start=1.5,end=3)])
        with self.assertRaises(ValueError): finish.subtitle_groups([dict(word='hola',start=0,end=float('nan'))])

    def test_white_red_outline_shadow_and_band(self):
        for text,color in [('mira esto',finish.WHITE),('«MIRA ESTO»',finish.RED)]:
            subs=finish.subtitle_groups(word_list(text))
            im=background(); drawn=finish.finish_frame(im,.1,subs)
            box=ImageChops.difference(im,drawn).getbbox()
            self.assertTrue(.60*1920<box[1]<box[3]<.80*1920)
            self.assertAlmostEqual((box[0]+box[2])/2,540,delta=8)
            colors={tuple(c) for c in np.asarray(drawn.crop(box)).reshape(-1,3)}
            for c in (color,(0,0,0),(15,15,15)): self.assertIn(c,colors)
            self.assertTrue(qa.subtitle_present(drawn))

    def test_texture_assets_are_unique_and_deterministic(self):
        faces=[textures.face(name) for name in textures.EXPRESIONES]
        self.assertEqual(len(faces),12)
        self.assertEqual(len({im.tobytes() for im in faces}),12)
        self.assertTrue(all(im.mode=='RGBA' and im.size==(512,512) for im in faces))
        self.assertEqual(textures.cloth('hacker').tobytes(),textures.cloth('hacker').tobytes())
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            textures.generate(t)
            self.assertEqual(len(list(Path(t).glob('*.png'))),17)
        with self.assertRaises(ValueError): textures.face('inventada')


class GateTests(unittest.TestCase):
    def test_negative_text_shapes_and_wrong_band(self):
        for color in ('white','red','black','#C18A45'):
            self.assertFalse(qa.subtitle_present(Image.new('RGB',finish.SIZE,color)))
        im=background();d=ImageDraw.Draw(im)
        for x in range(200,800,100):
            d.rectangle((x,1300,x+60,1360),fill='white',outline='black',width=4)
        self.assertFalse(qa.subtitle_present(im))
        im=background(); ImageDraw.Draw(im).text((540,400),'HOLA MAMÁ',font=finish.font(),anchor='mm',fill='white',stroke_width=3,stroke_fill='black')
        self.assertFalse(qa.subtitle_present(im))

    def test_color_thresholds_and_coverage_boundaries(self):
        info=dict(width=1080,height=1920,duration=48,fps=24)
        frames=[dict(luma_mean=.4,saturation_mean=.35,subtitle=i<8) for i in range(10)]
        self.assertTrue(qa.evaluate(info,frames,[1.2]*40)['passed'])
        for key,value in [('luma_mean',.399),('luma_mean',.701),('saturation_mean',.349),('subtitle',False)]:
            changed=[dict(f,**{key:value}) for f in frames]
            self.assertFalse(qa.evaluate(info,changed,[1.2]*40)['passed'])
        self.assertFalse(qa.evaluate(info,frames,[6]*8)['passed'])
        self.assertFalse(qa.evaluate(dict(info,duration=44),frames,[1.1]*40)['passed'])
        self.assertFalse(qa.evaluate(dict(info,width=540,height=960),frames,[1.2]*40)['passed'])
        dark=qa.measure(Image.new('RGB',finish.SIZE,'black'))
        self.assertEqual(dark['luma_mean'],0)
        self.assertEqual(dark['saturation_mean'],0)

    def test_plan_continuity_coverage_and_frames(self):
        info=dict(fps=24,duration=2)
        self.assertEqual(qa.shot_durations([dict(start_frame=1,end_frame=24),dict(start_frame=25,end_frame=48)],info),[1,1])
        for shots in ([],[dict(start_s=1,end_s=2)],[dict(start_s=0,end_s=1)],
                      [dict(start_s=0,end_s=1),dict(start_s=.8,end_s=2)],
                      [dict(start_s=0,end_s=float('nan'))]):
            with self.assertRaises(ValueError): qa.shot_durations(shots,info)


def girar(euler,v=(0,0,-1)):
    """Euler XYZ de Blender aplicado a un vector; por defecto, un brazo que cuelga."""
    (x,y,z),(a,b,c)=v,euler
    y,z=y*math.cos(a)-z*math.sin(a),y*math.sin(a)+z*math.cos(a)
    x,z=x*math.cos(b)+z*math.sin(b),-x*math.sin(b)+z*math.cos(b)
    return x*math.cos(c)-y*math.sin(c),x*math.sin(c)+y*math.cos(c),z


class IntegrationTests(unittest.TestCase):
    def test_lint_dialogue_and_legacy_limits(self):
        text=(ROOT/'ejemplos/roblox-demo/guion-completo.txt').read_text(encoding="utf-8")
        self.assertEqual(lint_es.lint(text,48,'roblox'),([],[]))
        self.assertTrue(lint_es.lint(text)[0])
        for n in (69,141): self.assertTrue(lint_es.lint(' '.join(['¡Achís!']*n),formato='roblox')[0])
        for n in (70,140): self.assertFalse(lint_es.lint(' '.join(['¡Achís!']*n),formato='roblox')[0])
        self.assertTrue(lint_es.lint(text,30,'roblox')[0])

    def test_new_cli_alias_scaffolds_full_plan(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            for args in (['new','uno','--format','roblox'],['new','dos','roblox'],['new','tres']):
                with patch.object(studio,'shorts_dir',return_value=Path(t)),patch.object(studio,'load_config',return_value={}),patch.object(sys,'argv',['studio.py',*args]):
                    studio.main()
            for slug in ('uno','dos'):
                d=Path(t)/slug
                meta=json.loads((d/'meta.json').read_text(encoding="utf-8"));self.assertEqual(meta['formato'],'roblox')
                self.assertEqual(meta['estilo'],'roblox')
                self.assertTrue((d/'escenas.py').exists())
                plan=json.loads((d/'plan.json').read_text(encoding="utf-8"));self.assertEqual(len(plan),40)
                self.assertEqual(plan_check.check_say(d),[])
                self.assertEqual(plan_check.check_facts(d),[])
                shots=[dict(s,id=i+1) for i,s in enumerate(plan)]
                save(d/'shots.json',shots)
                self.assertEqual(plan_check.check_shots(d,48),[])
                for ritmo in (2.1,2.8,3.2):      # palabras por segundo: el plan se cuadra solo con cualquier voz
                    texto=(d/'say.txt').read_text(encoding="utf-8").split()
                    words=[dict(word=w,start=k/ritmo,end=(k+.9)/ritmo) for k,w in enumerate(texto)];save(d/'words.json',words)
                    subprocess.run([sys.executable,str(ROOT/'pipeline/shot_plan.py'),str(d/'words.json'),str(d/'plan.json'),'--format','roblox'],check=True,capture_output=True)
                    self.assertEqual(plan_check.check_shots(d,words[-1]['end']),[])
                    self.assertEqual(qa_variedad.evaluar(d,escribir=False)['errors'],[])
                save(d/'shots.json',[dict(s,start_s=s['start_s']+2,end_s=s['end_s']+2) for s in shots])
                self.assertTrue(plan_check.check_shots(d,48))
            self.assertEqual(json.loads((Path(t)/'tres/meta.json').read_text(encoding="utf-8"))['formato'],'low-poly')

    def test_demo_plan_is_varied(self):      # que cada ficha se dibuje lo comprueba test_w93_ejemplos.py
        for nombre in ('plan-completo.json','plan.json'):
            plan=json.loads((ROOT/'ejemplos/roblox-demo'/nombre).read_text(encoding="utf-8"))
            with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
                d=Path(t);save(d/'meta.json',dict(formato='roblox',estilo='roblox'))
                save(d/'shots.json',[dict(s,id=i+1) for i,s in enumerate(plan)])
                self.assertEqual(qa_variedad.evaluar(d,escribir=False)['errors'],[])

    def test_studio_routes_assembly_lint_and_qa(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            d=Path(t);save(d/'meta.json',dict(formato='roblox',estilo='roblox'))
            (d/'say.txt').write_text('Texto', encoding="utf-8")
            save(d/'shots.json',[])
            args=SimpleNamespace(slug='test')
            with patch.object(studio,'slug_dir',return_value=d),patch.object(studio,'check_prereqs'),patch.object(studio,'exigir_aprobacion'),patch.object(studio,'mark_time'),patch.object(studio,'load_config',return_value={}),patch.object(studio,'run_script',return_value=0) as runner:
                with self.assertRaises(SystemExit): studio.cmd_armar(args)
                self.assertEqual([c.args[0] for c in runner.call_args_list],['finish_roblox.py','qa_roblox.py'])
                self.assertIn('--shots',runner.call_args.args[1]);runner.reset_mock()
                with self.assertRaises(SystemExit): studio.cmd_lint(args)
                self.assertEqual(runner.call_args.args[1][-2:],['--formato','roblox']);runner.reset_mock()
                with self.assertRaises(SystemExit): studio.cmd_qa(args)
                self.assertEqual([c.args[0] for c in runner.call_args_list],['qa_short.py','qa_roblox.py','qa_variedad.py','qa_cuadros.py','qa_rondas.py'])

    def test_finish_gate_rechecks_roblox_and_propagates_failure(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            d=Path(t);save(d/'meta.json',dict(formato='roblox'));save(d/'shots.json',[])
            responses=[SimpleNamespace(stdout='{"passed":true}',stderr='',returncode=0),
                       SimpleNamespace(stdout='{"passed":false,"reasons":["subtítulos"]}',stderr='',returncode=1)]
            with patch.object(finish_gate.subprocess,'run',side_effect=responses) as runner:
                passed,msg=finish_gate.run_qa(d,d/'video.mp4')
                self.assertFalse(passed);self.assertIn('subtítulos',msg)
                self.assertIn('--formato',runner.call_args_list[0].args[0])
                self.assertIn('--shots',runner.call_args_list[1].args[0])

    def test_blender_module_import_and_transition_math(self):
        with patch.dict(sys.modules,{'bpy':SimpleNamespace(),'mathutils':SimpleNamespace(Vector=object,Matrix=object)}):
            spec=importlib.util.spec_from_file_location('kit_lowpoly',ROOT/'blender/kit_lowpoly.py')
            base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
            with patch.dict(sys.modules,{'kit_lowpoly':base}):
                spec=importlib.util.spec_from_file_location('kit_roblox',ROOT/'blender/kit_roblox.py')
                kit=importlib.util.module_from_spec(spec);spec.loader.exec_module(kit)
                self.assertEqual(kit.DIMENSIONES['torso'],(2,1,2))
                self.assertEqual(kit.EXPRESIONES,textures.EXPRESIONES)
                self.assertEqual(kit.ease_out(0),0);self.assertEqual(kit.ease_out(1),1)
                obj=SimpleNamespace(location=(0,0,0),keyframe_insert=MagicMock())
                kit._keys(obj,'location',(0,0,0),(1,2,3),10,4)
                self.assertEqual(obj.location,(1,2,3));self.assertEqual(obj.keyframe_insert.call_count,5)
                self.assertEqual(obj.keyframe_insert.call_args.kwargs['frame'],14)
                with self.assertRaises(ValueError):kit.pose({},'neutra',cuadros=2)
                with self.assertRaises(ValueError):kit.camara(lente=35)
                for name in ('sala','dormitorio','cocina','patio','personaje','saltar','correr','reaccion'):
                    self.assertTrue(callable(getattr(kit,name)))

                made = {}
                def node(name, loc=(0,0,0)):
                    n = SimpleNamespace(name=name,location=loc,rotation_euler=[0,0,0],parent=None,
                                        keyframe_insert=MagicMock(),data=SimpleNamespace(polygons=[]),
                                        modifiers=SimpleNamespace(new=lambda *a: SimpleNamespace()))
                    made[name] = n
                    return n
                def box(name,size,loc,color,parent=None,bevel=0):
                    n=node(name,loc);n.parent=parent;n.dimensions=size
                    return n
                with patch.object(kit.base,'vacio',side_effect=node), patch.object(kit,'_box',side_effect=box), \
                     patch.object(kit,'cilindro',side_effect=lambda name,r,h,loc,*a,**kw:node(name,loc)), \
                     patch.object(kit,'_cloth'),patch.object(kit,'_decal',return_value=object()),patch.object(kit,'accesorio'):
                    kit.iniciar(dict(start_frame=1,end_frame=24),24,assets=ROOT)
                    doll=kit.personaje('noob')
                    self.assertEqual(doll['root'].location,(0,0,2))
                    self.assertEqual(doll['cabeza'].location,(0,0,2.6))
                    self.assertEqual(doll['miembros']['brazo_i'].location,(-1.5,0,1.8))
                    self.assertEqual(doll['miembros']['pierna_d'].location,(.5,0,0))
                    self.assertEqual(made['Torso'].dimensions,(2,1,2))
                    for name,pivot in doll['miembros'].items():
                        self.assertEqual(made[name].dimensions,(1,1,2))
                        self.assertIs(pivot.parent,doll['root'])
                    kit.bpy.context=SimpleNamespace(scene=SimpleNamespace(frame_set=MagicMock()))
                    kit.pose(doll,'tumbarse',cuadros=0,altura_mueble=2)
                    self.assertEqual(doll['root'].location[2],2.525)
                    self.assertEqual(doll['cabeza'].location[1],-.1)
                    # Boca arriba: el frente del cuerpo (-Y) queda mirando al techo; al revés, el primer plano
                    # mete la cámara dentro del mueble y sale una mancha de color.
                    self.assertGreater(girar(doll['root'].rotation_euler,(0,-1,0))[2],.99)
                    kit.pose(doll,'tumbarse',cuadros=0,altura_mueble=2,brazos='abrazar')
                    self.assertLess(girar(doll['miembros']['brazo_i'].rotation_euler)[1],-.5)
                    kit.pose(doll,'brazos_arriba',cuadros=0)
                    for brazo,lado in (('brazo_i',-1),('brazo_d',1)):
                        mano=girar(doll['miembros'][brazo].rotation_euler)
                        self.assertGreater(mano[2],.9); self.assertGreater(mano[0]*lado,0)
                    kit.pose(doll,'senalar',cuadros=0)
                    self.assertLess(girar(doll['miembros']['brazo_d'].rotation_euler)[1],-.99)
                    kit.pose(doll,'neutra',cuadros=0)
                    self.assertEqual(doll['root'].location[2],2)
                    self.assertEqual(doll['cabeza'].location[1],0)
                    kit.saltar(doll)
                    self.assertEqual(doll['root'].location[2],2)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "sin ffmpeg")
class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts=ROOT/'.roblox-validation';cls.artifacts.mkdir(exist_ok=True)

    def test_real_encoder_audio_text_and_native_detail(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            d=Path(t);frames=d/'frames';frames.mkdir()
            im=background()
            # Detalle de un píxel: el acabado no introduce bloques PSX.
            ImageDraw.Draw(im).line((100,200,900,1200),fill='black',width=1)
            for i in range(1,5):im.save(frames/f'frame_{i:04}.png')
            with wave.open(str(d/'mix.wav'),'wb') as audio:
                audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(16000);audio.writeframes(bytes(2*16000))
            save(d/'words.json',word_list('Hola «MAMÁ»',dt=.5))
            video=d/'test.mp4'
            run(sys.executable,'-I',ROOT/'pipeline/finish_roblox.py',frames,d/'mix.wav','--fps',4,'-o',video)
            info=qa.probe(video)
            self.assertEqual((info['width'],info['height']),(1080,1920));self.assertEqual(info['duration'],1)
            from pipeline.qa_look import extract_frame
            self.assertTrue(qa.subtitle_present(extract_frame(video,.1)))
            red=np.asarray(extract_frame(video,.6))[1200:1500]
            self.assertGreater(int(((red[:,:,0]>200)&(red[:,:,1]<80)&(red[:,:,2]<80)).sum()),100)
            streams=json.loads(run('ffprobe','-v','error','-show_streams','-of','json',video).stdout)['streams']
            self.assertTrue(any(s['codec_name']=='aac' for s in streams))
            self.assertIn('MAMÁ',(d/'subs.srt').read_text(encoding="utf-8"))
            # Audio largo obliga a renderizar más, no congela la acción.
            with self.assertRaises(ValueError): finish.encode(frames,d/'mix.wav',d/'fail.mp4',fps=24,words=word_list('Hola'))

    def test_references_pass_and_dark_video_fails_exit_one(self):
        refs=ROOT/'_calco_ref/roblox'
        if not list(refs.glob('ref_*.png')):self.skipTest('No hay referencias visuales locales')
        video=self.artifacts/'references.mp4'
        run('ffmpeg','-v','error','-y','-framerate',1,'-start_number',1,'-i',refs/'ref_%02d.png',
            '-vf','scale=1080:1920,setsar=1','-c:v','libx264','-crf',18,'-preset','fast','-pix_fmt','yuv420p',video)
        r=run(sys.executable,'-I',ROOT/'pipeline/qa_roblox.py',video,'--json')
        (self.artifacts/'references.qa.json').write_text(r.stdout, encoding="utf-8")
        result=json.loads(r.stdout)
        self.assertTrue(result['passed']);self.assertEqual(result['frames_analyzed'],50)
        negative=self.artifacts/'negative_dark.mp4'
        run('ffmpeg','-v','error','-y','-f','lavfi','-i','color=black:s=1080x1920:r=1:d=50',
            '-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',negative)
        r=run(sys.executable,'-I',ROOT/'pipeline/qa_roblox.py',negative,'--json',expected=1)
        (self.artifacts/'negative_dark.qa.json').write_text(r.stdout, encoding="utf-8")
        result=json.loads(r.stdout);self.assertFalse(result['passed'])
        self.assertTrue(any(c['check']=='subtitle_ratio' and not c['passed'] for c in result['checks']))

    def test_no_subtitles_fails_with_valid_color_and_declared_rhythm(self):
        # Un negativo que solo falla por subtítulos, con 40 planos declarados.
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            d=Path(t);background().save(d/'frame.png')
            video=d/'no_subs.mp4'
            run('ffmpeg','-v','error','-y','-loop',1,'-framerate',1,'-i',d/'frame.png','-t',48,
                '-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',video)
            shots=[dict(start_s=i*1.2,end_s=(i+1)*1.2) for i in range(40)];save(d/'shots.json',shots)
            result=qa.check_video(video,d/'shots.json')
            self.assertEqual([c['check'] for c in result['checks'] if not c['passed']],['subtitle_ratio'])

    def test_synthetic_short_passes_and_all_frames_count_for_text(self):
        with tempfile.TemporaryDirectory(dir=ROOT,prefix='.roblox-test-') as t:
            d=Path(t)
            # 40 cortes reales cada 1,2 s. Cada PNG se sostiene 6 cuadros a 5 fps.
            subs=finish.subtitle_groups(word_list('corre ya',dt=30))
            for i in range(40):
                im=Image.new('RGB',finish.SIZE,'#C18A45' if i%2 else '#46AFDC')
                finish.finish_frame(im,1,subs).save(d/f'frame_{i:02}.png')
            video=d/'synthetic.mp4'
            run('ffmpeg','-v','error','-y','-framerate','5/6','-start_number',0,'-i',d/'frame_%02d.png',
                '-vf','fps=5','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',video)
            result=qa.check_video(video)
            self.assertTrue(result['passed'],result['reasons'])
            self.assertEqual(result['frames_analyzed'],240)
            self.assertEqual(result['metrics']['shots'],40)
            self.assertEqual(result['metrics']['subtitle_ratio'],1)
            # Ocultar 25% del texto falla aunque aún haya texto en cada segundo.
            bad=d/'intermittent.mp4'
            run('ffmpeg','-v','error','-y','-i',video,'-vf',
                "drawbox=x=0:y=1152:w=iw:h=384:color=0xC18A45:t=fill:enable='lt(mod(n,4),1)'",
                '-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',bad)
            result=qa.check_video(bad)
            self.assertFalse(result['passed'])
            self.assertAlmostEqual(result['metrics']['subtitle_ratio'],.75,places=2)

    def test_missing_file_returns_json_failure(self):
        r=run(sys.executable,'-I',ROOT/'pipeline/qa_roblox.py',self.artifacts/'missing.mp4','--json',expected=1)
        self.assertEqual(json.loads(r.stdout)['status'],'FALLA')


if __name__=='__main__':unittest.main()
