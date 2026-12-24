"""Fase 2: geometría pura, tiempos, voz, rótulos y gates sobre MP4 reales."""
import copy
import importlib
import io
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image, ImageDraw, ImageOps, ImageChops

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pipeline import psx_plan, character_psx, cut_voice_es, finish_psx, qa_lowpoly_psx, qa_look, plan_check, finish_gate, studio, lint_es


def run(*args,expected=0):
    result=subprocess.run([str(a) for a in args],capture_output=True,encoding="utf-8", text=True)
    if result.returncode!=expected:
        try:
            detail=json.loads(result.stdout).get('reasons',[])
        except ValueError:
            detail=result.stdout[-1500:]
        raise AssertionError(str(detail)+result.stderr[-1500:])
    return result


def words(duration=27):
    return [{"word":"prueba","start":round(i/3.4,6),"end":round(min(duration,i/3.4+.24),6)}
            for i in range(int(duration*3.4))]


def synthetic(face=True):
    image=Image.new("RGB",(270,480)); draw=ImageDraw.Draw(image)
    colors=[(29,40,52),(75,103,121),(132,157,167),(207,214,211),(139,101,72)]
    for i,c in enumerate(colors):
        draw.rectangle((i*54,0,i*54+53,479),fill=c)
    if face:
        draw.ellipse((103,135,166,224),fill=(193,141,108))
        draw.rectangle((82,222,185,361),fill=(162,43,38))
        draw.ellipse((117,164,122,169),fill=(40,30,25))
        draw.ellipse((147,164,152,169),fill=(40,30,25))
    return image


class PlanTests(unittest.TestCase):
    def test_lint_psx_accepts_target_without_changing_default(self):
        script=' '.join(['palabra']*84)+'.'
        self.assertTrue(lint_es.lint(script,84/3.4)[0])
        self.assertEqual(lint_es.lint(script,84/3.4,estilo='psx')[0],[])
        self.assertTrue(lint_es.lint(script,20,estilo='psx')[0])

    def test_proposals_cover_voice_and_only_cut_at_words(self):
        for duration in (25,27,30):
            w=words(duration); plan=psx_plan.propose(w,duration)
            self.assertEqual(psx_plan.validate(plan,w,duration),[])
            self.assertEqual(plan[-1]["end_s"],duration)
            starts={x["start"] for x in w}
            self.assertTrue(all(p["start_s"] in starts for p in plan))

    def test_reject_impossible_and_invalid_words(self):
        for w,d in [([],27),(words(),24),(words(),float("nan")),
                    ([{"word":"a","start":0,"end":27}],27),
                    ([{"word":"a","start":2,"end":1}],27)]:
            with self.assertRaises(ValueError):
                psx_plan.propose(w,d)

    def test_bad_median_duplicate_and_unaligned_fail(self):
        w=words(); plan=psx_plan.propose(w,27)
        bad=copy.deepcopy(plan); bad[1]["cam_type"]=bad[0]["cam_type"]; bad[1]["set"]=bad[0]["set"]
        self.assertTrue(any("repite" in e for e in psx_plan.validate(bad,w)))
        bad=copy.deepcopy(plan); bad[1]["start_s"]+=.012
        self.assertTrue(any("palabra" in e for e in psx_plan.validate(bad,w)))
        bad=copy.deepcopy(plan); bad[0]["end_s"]=.5
        self.assertTrue(any("0,6" in e for e in psx_plan.validate(bad,w)))
        long=[{"start_s":i*1.8,"end_s":(i+1)*1.8,"cam_type":"medium","set":str(i)} for i in range(15)]
        self.assertTrue(any("mediana" in e for e in psx_plan.validate(long,w)))

    def test_cli_proposal_and_style_gate(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path=Path(directory); w=words(); (path/"words.json").write_text(json.dumps(w), encoding="utf-8")
            (path/"meta.json").write_text('{"estilo":"psx"}', encoding="utf-8")
            run(sys.executable,"-I",ROOT/"pipeline/shot_plan.py",path/"words.json","--estilo","psx",
                "--plan-out",path/"plan.json")
            self.assertEqual(plan_check.check_shots(path,27),[])
            shots=json.loads((path/"shots.json").read_text(encoding="utf-8"))
            self.assertTrue(all(a["end_frame"]+1==b["start_frame"] for a,b in zip(shots,shots[1:])))
            self.assertTrue(plan_check.check_shots(path,27,estilo="actual"))


class FaceAndTextTests(unittest.TestCase):
    def test_local_face_six_materials_oval_no_source_copy(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root=Path(directory); source=root/"source.jpg"; synthetic().save(source)
            dest=character_psx.create_character("prueba",source,root/root.name)
            images=[]
            for expression in character_psx.EXPRESSIONS:
                with Image.open(dest/(expression+".png")) as im:
                    self.assertEqual(im.size,(512,512)); images.append(im.tobytes())
            self.assertEqual(len(set(images)),6)
            with Image.open(dest/"mascara.png") as mask:
                self.assertEqual(mask.getpixel((0,0)),0)
                self.assertEqual(mask.getpixel((128,200)),255)
            self.assertFalse((dest/"source.jpg").exists())
            with self.assertRaises(ValueError):
                character_psx.create_character("../escape",source,root)
            with self.assertRaises(ValueError):
                character_psx.create_character("prueba",source,root/root.name)

    def test_custom_photos_and_crop_fail_before_writing(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root=Path(directory); source=root/"source.jpg"; synthetic().save(source)
            with self.assertRaises(ValueError):
                character_psx.create_character("missing",source,root,expressions_dir=root)
            self.assertFalse((root/"missing").exists())
            with self.assertRaises(ValueError):
                character_psx.crop_face(synthetic(),(0,0,2,1))

    def test_dato_position_color_timing_and_x4(self):
        label={"style":"dato","text":"8 HORAS","t0":.5,"t1":1.5}
        finish_psx.validate_labels([label])
        blank=Image.new("RGB",(270,480))
        im=finish_psx.finish_frame(blank,1,labels=[label],grade=False,upscale=False)
        box=ImageChops.difference(im,blank).getbbox()
        self.assertLessEqual(abs((box[0]+box[2])/2-135),2)
        self.assertTrue(78<=box[1]<=82,box)
        self.assertLessEqual(box[3],106)
        self.assertIn(finish_psx.GREEN,list(getattr(im,"get_flattened_data",im.getdata)()))
        self.assertEqual(finish_psx.draw_text(blank,1.5,labels=[label]).tobytes(),blank.tobytes())
        self.assertEqual(qa_look.block_ratio(finish_psx.finish_frame(blank,1,labels=[label],grade=False)),1.)


class AudioTests(unittest.TestCase):
    def test_target_preserves_all_words_and_remaps(self):
        w=[{"word":"uno","start":.3,"end":.45},{"word":"dos","start":1.,"end":1.15}]
        intervals,result=cut_voice_es.target_intervals(w,1.6,3.4,[(0,.3),(.45,1.),(1.15,1.6)])
        self.assertAlmostEqual(result["achieved_wps"],3.4)
        for word in w:
            self.assertTrue(any(a<=word["start"] and word["end"]<=b for a,b in intervals))
            self.assertAlmostEqual(cut_voice_es.remap(word["end"],intervals)-cut_voice_es.remap(word["start"],intervals),.15)

    def test_no_acoustic_silence_cannot_accelerate(self):
        w=[{"word":"hola","start":0,"end":.7}]
        intervals,result=cut_voice_es.target_intervals(w,1,3.4,[])
        self.assertEqual(intervals,[(0.,1)])
        self.assertFalse(result["target_reached"])
        self.assertFalse(result["time_stretch"])
        with self.assertRaises(ValueError):
            cut_voice_es.target_intervals(w,1,float("nan"),[])

    @unittest.skipUnless(shutil.which("ffmpeg"),"Necesita ffmpeg")
    def test_real_wav_cut_samples_and_cli(self):
        import array
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root=Path(directory); sample_rate=16000
            values=array.array('h',(round(9000*math.sin(i*math.tau*220/sample_rate))
                                    if .3<=i/sample_rate<.45 or 1<=i/sample_rate<1.15 else 0 for i in range(25600)))
            with wave.open(str(root/"voz.wav"),'wb') as wav:
                wav.setparams((1,2,sample_rate,0,'NONE','not compressed')); wav.writeframes(values.tobytes())
            w=[{"word":"uno","start":.3,"end":.45},{"word":"dos","start":1,"end":1.15}]
            (root/"input.json").write_text(json.dumps(w), encoding="utf-8")
            run(sys.executable,"-I",ROOT/"pipeline/cut_voice_es.py",root/"voz.wav","--words",root/"input.json","--objetivo","3.4")
            report=json.loads((root/"voice_cut_report.json").read_text(encoding="utf-8"))
            self.assertAlmostEqual(report["achieved_wps"],3.4,places=2)
            with wave.open(str(root/"voz_cut.wav"),'rb') as wav:
                cut=array.array('h',wav.readframes(wav.getnframes()))
                self.assertEqual(wav.getframerate(),sample_rate)
            # Cada región hablada original aparece como una subsecuencia idéntica.
            for start in (.31,1.01):
                sample=values[round(start*sample_rate):round((start+.12)*sample_rate)].tobytes()
                self.assertIn(sample,cut.tobytes())


class BlenderDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(sys.modules,{"bpy":MagicMock(),"mathutils":MagicMock()}):
            cls.cast=importlib.import_module("blender.cast_psx")
            cls.motion=importlib.import_module("blender.motion_psx")
            cls.sets=importlib.import_module("blender.sets_psx")
            cls.special=importlib.import_module("blender.special_psx")

    def test_geometry_budget_real_proportions_and_finite_mesh(self):
        for role in self.cast.ROLES:
            data=self.cast.geometry(role); vertices=data["vertices"]
            self.assertTrue(1500<=len(data["faces"])<=4000)
            self.assertTrue(all(math.isfinite(v) for p in vertices for v in p))
            self.assertEqual(len(vertices),len(data["bones"]))
            self.assertTrue(set(data["bones"])<=set(self.cast.bones()))
            self.assertTrue(all(len(set(face))==3 and max(face)<len(vertices) for face in data["faces"]))
            head=[p[2] for p,b,s in zip(vertices,data["bones"],[0]*len(vertices)) if b=="head"]
            self.assertGreater(1.76/(max(head)-min(head)),5.5)
            # Cada triángulo tiene área no nula.
            for indices in data["faces"]:
                a,b,c=[vertices[i] for i in indices]
                u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
                cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
                self.assertGreater(sum(x*x for x in cross),1e-18)

    def test_pose_library_and_cycles_cover_global_frames(self):
        self.assertEqual(len(self.motion.POSES),25)
        self.assertEqual(len(self.motion.CYCLES),12)
        names=set(self.cast.bones())
        self.assertTrue(all(set(p)<=names for p in self.motion.POSES.values()))
        for cycle in self.motion.CYCLES:
            keys=self.motion.cycle_keys(cycle,73,115,30)
            self.assertEqual(keys[0][0],73); self.assertEqual(keys[-1][0],115)
            self.assertTrue(all(73<=f<=115 for f,_ in keys))

    def test_sitting_kinematics_keeps_lower_legs_vertical(self):
        # Los muslos apuntan inicialmente a -Z; el eje Z local apunta a -Y.
        # En este convenio, flexión positiva del muslo mueve la rodilla al frente.
        p=self.motion.POSES['sentado']
        thigh=math.radians(p['thigh.L'][0]);shin=math.radians(p['shin.L'][0])
        knee_y=-.41*math.sin(thigh)
        ankle_z=-.41*math.cos(thigh+shin)
        self.assertLess(knee_y,-.40)
        self.assertLess(ankle_z,-.40)

    def test_local_mixamo_file_selection(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path=Path(directory)/'Walking.fbx';path.write_bytes(b'fixture, no FBX real')
            self.assertEqual(self.motion.find_fbx('caminar',directory),path)
            self.assertIsNone(self.motion.find_fbx('idle',directory))

    def test_periodic_tiles_and_sets(self):
        self.assertEqual(len(self.sets.SETS),8)
        for kind in self.sets.TEXTURES:
            for i in range(128):
                self.assertEqual(self.sets.texture_pixel(kind,0,i),self.sets.texture_pixel(kind,127,i))
                self.assertEqual(self.sets.texture_pixel(kind,i,0),self.sets.texture_pixel(kind,i,127))

    def test_obj_parser_excludes_helpers_and_handles_negative_indices(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path=Path(directory)/"base.obj"
            path.write_text("v 0 0 0\nv 1 0 0\nv 0 2 1\ng body\nf -3 -2 -1\ng helper-test\nf 1 2 3\n", encoding="utf-8")
            vertices,faces=self.cast.load_base(path)
            self.assertEqual(len(faces),1);self.assertAlmostEqual(max(v[2] for v in vertices),1.76)


class DownloadTests(unittest.TestCase):
    def test_archive_traversal_rejected_and_image_resized(self):
        from setup import descargar_psx as dl
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as archive:
            archive.writestr("../escape.png",b"no")
        with zipfile.ZipFile(io.BytesIO(data.getvalue())) as archive:
            with self.assertRaises(ValueError):
                list(dl.safe_members(archive))
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            image=Image.new('RGB',(1024,768)); source=io.BytesIO();image.save(source,format='PNG')
            path=Path(directory)/'texture.png';dl.tile(source.getvalue(),path)
            with Image.open(path) as result:
                self.assertEqual(result.size,(512,384))
            with self.assertRaises(FileExistsError):
                dl.tile(source.getvalue(),path)

    def test_external_urls_and_manifest_input_are_limited(self):
        from setup import descargar_psx as dl
        for url in ('file:///etc/passwd','https://example.org/a','https://raw.githubusercontent.com/other/repo/main/a'):
            with self.assertRaises(ValueError):
                dl.checked_url(url)


class GateTests(unittest.TestCase):
    def test_skin_on_synthetic_and_clear_negatives(self):
        self.assertTrue(qa_lowpoly_psx.human_skin(synthetic())["present"])
        for color in ((0,0,0),(20,80,180),(193,141,108)):
            self.assertFalse(qa_lowpoly_psx.human_skin(Image.new('RGB',(270,480),color))["present"])

    def test_thresholds_are_strict(self):
        boundaries=[0]
        for i in range(18):
            boundaries.append(boundaries[-1]+(1.3 if i<10 else 1.75))
        self.assertTrue(qa_lowpoly_psx.verdict(27,boundaries,[[True]*3]*18,{"passed":True})["passed"])
        self.assertFalse(qa_lowpoly_psx.verdict(27,boundaries,[[False]*3]*18,{"passed":True})["passed"])
        self.assertFalse(qa_lowpoly_psx.verdict(57,boundaries,[[True]*3]*18,{"passed":True})["passed"])
        self.assertFalse(qa_lowpoly_psx.verdict(27,boundaries,[[True]*3]*18,{"passed":False})["passed"])

    def test_finish_rechecks_current_video_and_default_is_unchanged(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            short=Path(directory);meta=short/'meta.json'
            for style,count in [('actual',4),('psx',4)]:
                meta.write_text(json.dumps({'estilo':style}), encoding="utf-8")
                ok=SimpleNamespace(stdout='{"passed":true}',stderr='',returncode=0)
                with patch.object(finish_gate.subprocess,'run',return_value=ok) as proc:
                    self.assertEqual(finish_gate.run_qa(short,short/'final.mp4'),(True,''))
                    self.assertEqual(proc.call_count,count)
                    if style=='psx':
                        self.assertTrue(any('qa_lowpoly_psx.py' in str(c.args[0]) for c in proc.call_args_list))

    def test_studio_character_dispatch_is_local(self):
        with patch.object(sys,'argv',['studio.py','character','new','alumna','--foto','retrato.jpg']), \
             patch.object(studio,'run_script',return_value=0) as runner:
            with self.assertRaises(SystemExit) as stopped:
                studio.main()
            self.assertEqual(stopped.exception.code,0)
            self.assertEqual(runner.call_args.args,('character_psx.py',['alumna','--foto','retrato.jpg']))

    def test_demo_timings_have_full_psx_grammar_only_in_complete_mode(self):
        path=ROOT/'ejemplos/psx-demo/preparar_demo.py'
        spec=importlib.util.spec_from_file_location('demo_psx',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            for complete in (False,True):
                out=Path(directory)/str(complete)
                count,duration=module.build(out,complete)
                plan=json.loads((out/'plan.json').read_text(encoding="utf-8"))
                w=json.loads((out/'words.json').read_text(encoding="utf-8"))
                errors=psx_plan.validate(plan,w,duration)
                self.assertEqual(bool(errors),not complete)
                self.assertEqual(count,18 if complete else 8)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Necesita ffmpeg/ffprobe')
class VideoGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=ROOT/'_psx_f2_validation';cls.directory.mkdir(exist_ok=True)

    def encode(self,images,name,durations=None,fps=20):
        # Lista de PNG con duraciones exactas en cuadros a 20 fps, sin servicios externos.
        directory=self.directory/name;directory.mkdir(exist_ok=True)
        files=[]
        for i,image in enumerate(images):
            path=directory/f'frame_{i:03d}.png'
            image.convert('RGB').resize((270,480),Image.Resampling.NEAREST).save(path)
            files.append(path)
        durations=durations or [1.3]*10+[1.75]*8
        manifest=directory/'frames.ffconcat'
        manifest.write_text('ffconcat version 1.0\n'+''.join(
            f"file '{p.name}'\nduration {duration}\n" for p,duration in zip(files,durations))+
            f"file '{files[-1].name}'\n", encoding="utf-8")
        video=directory/'final.mp4'
        run('ffmpeg','-v','error','-y','-safe','0','-f','concat','-i',manifest,'-t',sum(durations),
            '-vf',f'fps={fps},scale=1080:1920:flags=neighbor,setsar=1','-c:v','libx264rgb','-crf','0','-preset','fast',video)
        return video

    def check(self,video,expected):
        result=run(sys.executable,'-I',ROOT/'pipeline/qa_lowpoly_psx.py',video,'--json',expected=expected)
        (video.parent/'qa.json').write_text(result.stdout, encoding="utf-8")
        return json.loads(result.stdout)

    def test_synthetic_cut_detection_and_negative(self):
        im=synthetic()
        images=[im if i%2==0 else ImageOps.mirror(im) for i in range(18)]
        video=self.encode(images,'synthetic')
        result=self.check(video,0)
        self.assertEqual(len(result['shot_durations']),18)
        self.assertTrue(result['look']['passed'])
        flat=self.encode([Image.new('RGB',(270,480),'black')],'negative',[27])
        result=self.check(flat,1)
        self.assertFalse(result['passed'])
        self.assertEqual(len(result['shot_durations']),1)

    def test_original_psx_reference_sequence(self):
        refs=sorted((ROOT/'_calco_ref/psx').glob('ref_*.png'))
        if not refs:
            self.skipTest('Referencias no disponibles')
        images=[]
        for p in refs:
            with Image.open(p) as image:
                images.append(image.copy())
        video=self.encode(images,'reference_psx',[1]*len(images),fps=1)
        self.assertTrue(self.check(video,0)['passed'])

    def test_lowpoly_ref2_montage_and_full_duration_rejection(self):
        refs=ROOT/'_calco_ref/lowpoly-ref2'
        if not refs.is_dir():
            self.skipTest('Referencias no disponibles')
        # Montaje explícito de 18 planos; no se presenta como el montaje original de 57s.
        indices=[1,5,9,13,17,21,25,29,33,37,41,45,2,10,18,26,38,46]
        images=[]
        for i in indices:
            with Image.open(refs/f'ref_{i:02d}.png') as image:
                images.append(image.copy())
        video=self.encode(images,'reference_lowpoly_montage')
        self.assertTrue(self.check(video,0)['passed'])
        # La duración completa no puede cumplir un gate limitado a 30s.
        result=qa_lowpoly_psx.verdict(57,[0,57],[[True]*3],{'passed':True})
        self.assertTrue(any(c['check']=='duration' and not c['passed'] for c in result['checks']))

    def test_missing_video_returns_json_and_exit_one(self):
        result=self.check(self.directory/'missing.mp4',1)
        self.assertEqual(result['status'],'FALLA')


if __name__=='__main__':
    unittest.main()
