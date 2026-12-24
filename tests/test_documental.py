"""Pruebas documentales locales; fixtures propios en .doc-validation/. Sin Blender ni red."""
import importlib
import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image, ImageChops, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pipeline import charts_doc as charts, qa_doc as qa, doc_common as common
from pipeline import finish_doc as finish, template_doc as template, plan_doc, studio, finish_gate, render_doc, critic

ART=ROOT/'.doc-validation'
ART.mkdir(exist_ok=True)


def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def run(*args):
    result=subprocess.run([str(a) for a in args],cwd=ROOT,capture_output=True,encoding="utf-8", text=True)
    if result.returncode: raise AssertionError(result.stderr[-1200:]+result.stdout[-1200:])
    return result


def plan(count=6,length=4):
    return [{'id':i+1,'start_s':i*length,'end_s':(i+1)*length,'tipo':'grafico','grafico':name,
             'capitulo':'Primera parte' if i<3 else 'Segunda parte'} for i,name in enumerate(template.TYPES[:count])]


def synthetic(index=0,size=(640,360),background=224,title_size=26):
    im=Image.new('RGB',size,(background,)*3); d=ImageDraw.Draw(im)
    d.text((size[0]/2,size[1]*.07),'Población de ejemplo',font=charts.font(title_size,True),fill='#303030',anchor='mt')
    x=30+index*70
    d.rectangle((x,140,x+130,270),fill=charts.RED if index%2 else charts.BLUE)
    return im


def samples_for(images,shots):
    result=[]; previous=None
    for i,im in enumerate(images):
        entry={'shot':i+1,'time':(shots[i]['start_s']+shots[i]['end_s'])/2,'title_sample':True,**qa.measure(im)}
        if previous is not None:
            from PIL import ImageStat
            entry['difference']=sum(ImageStat.Stat(ImageChops.difference(im,previous)).mean)/765
        previous=im; result.append(entry)
    return result


class DataAndChartsTests(unittest.TestCase):
    def test_csv_json_equivalent_and_198_countries(self):
        csv=charts.load_data(ROOT/'ejemplos/3d-documental-demo/datos.csv')
        js=charts.load_data(ROOT/'ejemplos/3d-documental-demo/datos-ejemplo.json')
        self.assertEqual(csv,js); self.assertEqual(len(charts.snapshot(csv)),198)

    def test_invalid_data_rejected(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp)/'datos.json'
            for rows in ([],[{'pais':'X'}],[{**template.example_rows()[0],'valor':'NaN'}],
                         [template.example_rows()[0]]*2,[{**template.example_rows()[0],'lat':100}]):
                dump(path,rows)
                with self.assertRaises(ValueError): charts.load_data(path)

    def test_all_ten_types_enter_and_have_large_title(self):
        rows=template.example_rows()
        self.assertEqual(len(charts.CHARTS),10)
        for kind in charts.CHARTS:
            with self.subTest(kind=kind):
                params={'percentage':58.9} if kind in ('puntos_100','anillo') else {}
                initial=charts.render_chart(kind,rows,0,size=(960,540),**params)
                final=charts.render_chart(kind,rows,1,size=(960,540),**params)
                self.assertIsNotNone(ImageChops.difference(initial,final).getbbox())
                self.assertGreaterEqual(qa.measure(final)['title_ratio'],.025)
                self.assertEqual(final.size,(960,540))

    def test_interpolation_is_data_driven_and_validates_log(self):
        rows=template.example_rows()
        a=charts.snapshot(rows,1950)[0]; b=charts.snapshot(rows,2025)[0]
        middle=charts.interpolate_year(rows,1987.5)[0]
        self.assertAlmostEqual(middle['ingreso'],(a['ingreso']+b['ingreso'])/2)
        with self.assertRaises(ValueError): charts.burbujas_log([{**a,'ingreso':0}])
        with self.assertRaises(ValueError): charts.interpolate_year(rows,1800)
        with self.assertRaises(ValueError): charts.puntos_100(rows,percentage=101)
        with self.assertRaises(ValueError): charts.snapshot(rows,1900)
        with self.assertRaises(ValueError): charts.mapa_burbujas([{'pais':'X','anio':2020,'valor':3,'poblacion':10}])

    def test_actual_value_changes_pixels_and_determinism(self):
        rows=template.example_rows(); a=charts.render_chart('puntos_100',rows,1,percentage=10,size=(640,360))
        b=charts.render_chart('puntos_100',rows,1,percentage=80,size=(640,360))
        self.assertIsNotNone(ImageChops.difference(a,b).getbbox())
        self.assertIsNone(ImageChops.difference(b,charts.render_chart('puntos_100',rows,1,percentage=80,size=(640,360))).getbbox())

    def test_1440_and_long_title_validation(self):
        im=charts.render_chart('puntos_100',template.example_rows(),size=(2560,1440))
        self.assertGreaterEqual(qa.measure(im)['title_height'],36)
        with self.assertRaises(ValueError): charts.render_chart('barras',template.example_rows(),title='Texto '*100)


class GateTests(unittest.TestCase):
    def test_positive_and_every_negative_rule(self):
        shots=plan(); ims=[synthetic(i) for i in range(6)]
        good=qa.evaluate(samples_for(ims,shots),shots,(640,360),24)
        self.assertTrue(good['passed'],good['reasons'])
        for name,images,plans,size in (
            ('fondo oscuro',[synthetic(i,background=20) for i in range(6)],shots,(640,360)),
            ('fondo blanco',[Image.new('RGB',(640,360),'white') for i in range(6)],shots,(640,360)),
            ('títulos pequeños',[synthetic(i,title_size=8) for i in range(6)],shots,(640,360)),
            ('vertical',ims,shots,(360,640)),
            ('cinco tipos',ims,[{**s,'grafico':template.TYPES[min(i,4)]} for i,s in enumerate(shots)],(640,360)),
            ('cortes rápidos',ims,plan(length=2),(640,360)),
            ('congelado',[ims[0]]*6,shots,(640,360))):
            with self.subTest(name=name):
                result=qa.evaluate(samples_for(images,plans),plans,size,plans[-1]['end_s'])
                self.assertFalse(result['passed'])

    def test_archive_exclusion_and_reference_darkness_fail_closed(self):
        shots=plan()+[{'id':7,'start_s':24,'end_s':28,'tipo':'archivo'}]
        ims=[synthetic(i) for i in range(6)]+[Image.new('RGB',(640,360),'black')]
        result=qa.evaluate(samples_for(ims,shots),shots,(640,360),28)
        self.assertTrue(result['passed'],result['reasons']); self.assertEqual(result['excluded'][0]['reason'],'inserto')
        dark=[Image.new('RGB',(640,360),'black')]*6
        result=qa.evaluate(samples_for(dark,plan()),plan(),(640,360),24,reference=True)
        self.assertFalse(result['passed']); self.assertEqual(len(result['excluded']),6)

    def test_missing_empty_gapped_and_incomplete_plan(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp)/'plan.json'
            for rows in ([],[{**s,'start_s':s['start_s']+1} for s in plan()]):
                dump(path,rows)
                with self.assertRaises(ValueError): common.read_plan(path)
            dump(path,plan())
            with self.assertRaises(ValueError): common.read_plan(path,duration=30)
            self.assertEqual(common.read_plan(path)[0]['start_frame'],1)
            self.assertEqual(common.read_plan(path)[-1]['end_frame'],720)

    def test_title_is_measured_not_trusted_from_plan(self):
        shots=[{**s,'title_height':1000} for s in plan()]
        ims=[synthetic(i,title_size=8) for i in range(6)]
        self.assertFalse(qa.evaluate(samples_for(ims,shots),shots,(640,360),24)['passed'])


class BlenderAndIntegrationTests(unittest.TestCase):
    def test_kit_import_and_shared_mesh_without_blender(self):
        fake_bpy=ModuleType('bpy'); fake_math=ModuleType('mathutils'); fake_math.Matrix=MagicMock(); fake_math.Vector=MagicMock()
        with patch.dict(sys.modules,{'bpy':fake_bpy,'mathutils':fake_math}):
            with patch.object(sys,'path',[str(ROOT/'blender')]+sys.path):
                base=importlib.import_module('kit_lowpoly'); kit=importlib.import_module('kit_doc')
                self.assertEqual(kit.reparto(1000,58.9,20),(589,200,211))
                with self.assertRaises(ValueError): kit.reparto(1000,70,40)
                mesh=object(); made=[]
                def make(name,data):
                    obj=SimpleNamespace(name=name,data=data,rotation_euler=[0,0,0]); made.append(obj); return obj
                fake_bpy.data=SimpleNamespace(objects=SimpleNamespace(new=make))
                fake_bpy.context=SimpleNamespace(scene=SimpleNamespace(collection=SimpleNamespace(objects=SimpleNamespace(link=lambda obj:None))))
                with patch.object(kit,'_mesh_pose',return_value=mesh):
                    for i in range(1000): kit.maniqui(str(i),color=kit.RED if i<589 else kit.WHITE)
                self.assertEqual(len({id(o.data) for o in made}),1)
                self.assertEqual(sum(o.color==base.hexa(kit.RED) for o in made),589)
        for name in ('kit_lowpoly','kit_doc'): sys.modules.pop(name,None)

    def test_new_format_scaffold_keeps_default_and_no_network(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            with patch.object(studio,'shorts_dir',return_value=Path(tmp)),patch.object(studio,'load_config',return_value={}):
                studio.cmd_new(SimpleNamespace(slug='documental',formato='low-poly',format_opt='3d-documental',resolution='1440'))
                meta=common.project_meta(Path(tmp)/'documental')
                self.assertEqual(meta['resolution'],[2560,1440]); self.assertTrue((Path(tmp)/'documental/escenas.py').exists())
                self.assertEqual(len(common.read_plan(Path(tmp)/'documental/plan.json')),36)
                studio.cmd_new(SimpleNamespace(slug='habitual',formato='low-poly'))
                self.assertEqual(common.project_meta(Path(tmp)/'habitual')['formato'],'low-poly')
                self.assertFalse((Path(tmp)/'habitual/datos.csv').exists())

    def test_critic_horizontal_prompt_keeps_other_formats(self):
        path=ROOT/'ejemplos/3d-documental-demo'
        prompt=critic.build_prompt(path,[], '3d-documental')
        self.assertIn('horizontal 16:9',prompt)
        self.assertNotIn('short vertical',prompt)
        self.assertNotIn('low-poly PSX',prompt)
        self.assertIn('short vertical',critic.build_prompt(path,[],'low-poly'))

    def test_demo_gate_and_lint_duration_profile(self):
        self.assertEqual(plan_doc.check_project(ROOT/'ejemplos/3d-documental-demo'),[])
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); template.scaffold(path,{})
            self.assertEqual(plan_doc.lint_project(path),[])
            (path/'say.txt').write_text('Muy corto.',encoding='utf-8')
            self.assertTrue(plan_doc.lint_project(path))

    def test_qa_dispatch_and_final_use_doc_gate(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); dump(path/'meta.json',{'formato':'3d-documental'})
            (path/f'{path.name}_final.mp4').touch()
            with patch.object(studio,'slug_dir',return_value=path),patch.object(studio,'check_prereqs'),patch.object(studio,'run_script',return_value=0) as call,patch.object(studio,'mark_time'):
                with self.assertRaises(SystemExit) as ex: studio.cmd_qa(SimpleNamespace(slug=path.name))
                self.assertEqual(ex.exception.code,0); self.assertIn('qa_doc.py',[c.args[0] for c in call.call_args_list])
            with patch.object(finish_gate.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='{"passed":true}',stderr='')) as call:
                self.assertTrue(finish_gate.run_qa(path,path/'video.mp4')[0])
                self.assertTrue(any(str(ROOT/'pipeline/qa_doc.py') in c.args[0] for c in call.call_args_list))

    def test_nonblender_render_is_available_without_blender(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); template.scaffold(path,{},demo=True)
            out=path/'stills'
            run(sys.executable,'-I',ROOT/'pipeline/render.py',ROOT/'blender/scene_3d_doc_base.blend',out,
                '--short',path,'--format','3d-documental','--mode','stills','--shots','2,3,4,5,6,7')
            self.assertEqual(len(list(out.glob('shot_*.png'))),6)

    def test_shot_plan_rescales_timeline_to_voice(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); template.scaffold(path,{},demo=True)
            words=json.loads((path/'words.json').read_text(encoding="utf-8"))
            for word in words: word['start']*=1.2; word['end']*=1.2
            dump(path/'words.json',words)
            run(sys.executable,'-I',ROOT/'pipeline/shot_plan.py',path/'words.json',path/'plan.json','--format','3d-documental')
            shots=common.read_plan(path/'shots.json')
            self.assertAlmostEqual(shots[-1]['end_s'],57.6)
            self.assertEqual(shots[1]['start_frame'],217)


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=ART/'video-sintetico'; cls.path.mkdir(exist_ok=True)
        (cls.path/'frames').mkdir(exist_ok=True)
        cls.shots=plan(); dump(cls.path/'plan.json',cls.shots)
        dump(cls.path/'words.json',[{'word':'Ejemplo','start':0,'end':1},{'word':'final','start':23,'end':24}])
        for i in range(48): synthetic(i//8).save(cls.path/'frames'/f'frame_{i+1:04d}.png')
        cls.video=cls.path/'positivo.mp4'
        finish.encode(cls.path,cls.video,fps=2,silent=True)

    def test_positive_encoded_video_and_cli_return_zero(self):
        result=qa.check_video(self.video,self.path/'plan.json')
        self.assertTrue(result['passed'],result['reasons'])
        dump(self.path/'qa-positivo.json',result)
        result=run(sys.executable,'-I',ROOT/'pipeline/qa_doc.py',self.video,'--plan',self.path/'plan.json','--json')
        self.assertTrue(json.loads(result.stdout)['passed'])

    def test_negative_video_cli_returns_one(self):
        negative=self.path/'negativo.mp4'
        run('ffmpeg','-v','error','-y','-f','lavfi','-i','color=c=black:s=640x360:r=2:d=24','-c:v','libx264',negative)
        result=subprocess.run([sys.executable,'-I',str(ROOT/'pipeline/qa_doc.py'),str(negative),'--plan',str(self.path/'plan.json'),'--json'],capture_output=True,encoding="utf-8", text=True)
        self.assertEqual(result.returncode,1); data=json.loads(result.stdout); self.assertFalse(data['passed']); dump(self.path/'qa-negativo.json',data)

    def test_duration_chapters_and_subtitle_sidecar(self):
        info=json.loads(run('ffprobe','-v','error','-show_chapters','-show_entries','format=duration','-of','json',self.video).stdout)
        self.assertEqual(float(info['format']['duration']),24)
        self.assertEqual(len(info['chapters']),2)
        self.assertIn('00:00:23,000 --> 00:00:24,000',(self.path/'subs.srt').read_text(encoding="utf-8"))

    def test_archive_fade_preserves_frame_count_and_clip_validation(self):
        red=Image.new('RGB',(16,9),'red'); blue=Image.new('RGB',(16,9),'blue')
        first=finish.transition(red,blue,0,4)
        self.assertEqual(first.getpixel((0,0)),(191,0,63))
        self.assertIs(finish.transition(red,blue,4,4),blue)
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp)
            shot={'id':1,'tipo':'archivo','archivo':str(self.video),'start_s':0,'end_s':4,'start_frame':1,'end_frame':8,'archivo_inicio':2}
            render_doc.render_nonblender(path,shot,path/'frames','frames',(640,360),2,[])
            self.assertEqual(len(list((path/'frames').glob('*.png'))),8)
            with self.assertRaises(ValueError): render_doc.archive_path(path,{**shot,'archivo_inicio':30})
            with self.assertRaises(ValueError): render_doc.archive_path(path,{**shot,'archivo':'no-existe.mp4'})

    def test_audio_mux_and_real_archive_boundary(self):
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); (path/'frames').mkdir()
            shots=plan()+[{'id':7,'start_s':24,'end_s':28,'tipo':'archivo','capitulo':'Archivo'}]
            dump(path/'plan.json',shots)
            for i in range(56):
                im=synthetic(i//8) if i<48 else Image.new('RGB',(640,360),(45,45,45))
                im.save(path/'frames'/f'frame_{i+1:04d}.png')
            with wave.open(str(path/'mix.wav'),'wb') as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(8000); wav.writeframes(b'\x00\x00'*(28*8000))
            result=finish.encode(path,path/'final.mp4',fps=2,fade=.5)
            self.assertEqual(result['frames'],56)
            info=json.loads(run('ffprobe','-v','error','-show_entries','stream=codec_type:format=duration','-of','json',path/'final.mp4').stdout)
            self.assertIn('audio',{s['codec_type'] for s in info['streams']})
            self.assertAlmostEqual(float(info['format']['duration']),28,places=1)
            self.assertTrue(qa.check_video(path/'final.mp4',path/'plan.json')['passed'])

    def test_reference_sequence_passes(self):
        if not (ROOT/'_calco_ref/documental/plan_referencia.json').exists():
            self.skipTest('Las referencias visuales locales no están disponibles')
        video=ART/'referencia.mp4'
        run('ffmpeg','-v','error','-y','-framerate','1/2','-i',ROOT/'_calco_ref/documental/ref_%02d.png',
            '-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-r','2',video)
        result=qa.check_video(video,ROOT/'_calco_ref/documental/plan_referencia.json',reference=True)
        dump(ART/'qa-referencia.json',result)
        self.assertTrue(result['passed'],result['reasons'])

    def test_no_audio_requires_explicit_visual_mode(self):
        with self.assertRaises(ValueError): finish.encode(self.path,self.path/'sin-permiso.mp4',fps=2)
        with tempfile.TemporaryDirectory(dir=ART) as tmp:
            path=Path(tmp); (path/'frames').mkdir(); dump(path/'plan.json',plan())
            synthetic().save(path/'frames/frame_0001.png')
            with self.assertRaises(ValueError): finish.encode(path,silent=True,fps=2)


if __name__=='__main__': unittest.main()
