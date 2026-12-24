"""W03: contratos de licencia, integridad, importación y cobertura; sin red ni Blender."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import assets, qa_licencias as qa


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


down = load('w03_downloader', 'setup/descargar_assets.py')
blender = load('w03_importer', 'blender/importar_asset.py')


class MemoryNetwork(down.Network):
    def __init__(self, content, failures=0):
        super().__init__(retries=3)
        self.content, self.calls, self.failures = content, 0, failures

    @contextmanager
    def open(self, url, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise OSError('interrumpido')
        response = io.BytesIO(self.content[url])
        response.headers = {'Content-Type':'application/octet-stream'}
        yield response


def make_glb(data):
    payload = json.dumps(data).encode()
    payload += b' ' * (-len(payload) % 4)
    return struct.pack('<4sII', b'glTF', 2, len(payload)+20) + struct.pack('<I4s',len(payload),b'JSON') + payload


class AssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = assets.cargar_catalogo()
        cls.fichas = json.loads(qa.LICENSES.read_text(encoding="utf-8"))['assets']

    def setUp(self):
        # Toda escritura de pruebas W03 queda dentro del worktree.
        self.temp = tempfile.TemporaryDirectory(prefix='test-w03-', dir=ROOT/'recursos/assets-3d/cache')
        self.folder = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.asset = copy.deepcopy(assets.obtener('mh-base', self.catalog))

    def fixture(self):
        body = b'# CC0 test mesh\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n'
        url = 'https://raw.githubusercontent.com/example/model.obj'
        spec = down.file_spec(url, 'base.obj', len(body), sha256=hashlib.sha256(body).hexdigest())
        return spec, MemoryNetwork({url:body})

    def test_catalog_150_real_entries_and_complete_fichas(self):
        self.assertGreaterEqual(len(self.catalog['assets']),150)
        self.assertEqual(len({a['id'] for a in self.catalog['assets']}),len(self.catalog['assets']))
        for a in self.catalog['assets']:
            with self.subTest(asset=a['id']):
                qa.validar_ficha(a,self.fichas)
                self.assertTrue(a['etiquetas'])
                self.assertEqual(a['pivote'],'base_centro')
                self.assertIsNone(a['sha256'])  # No se inventan sumas sin binarios.
                self.assertFalse(a['verificacion']['descarga_real'])

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "_calco_ref").exists(), "material interno: no viaja en el zip")
    def test_coverage_matches_every_live_plan_row(self):
        for pack in assets.PACKS:
            live = assets.leer_lista_4b(pack)
            saved = self.catalog['packs'][pack]
            self.assertEqual([(r['fila'],r['consulta'],r['linea']) for r in live],
                             [(r['fila'],r['consulta'],r['linea']) for r in saved])
            for row in saved:
                candidates = assets.buscar(row['consulta'],pack=pack,limite=20,catalogo=self.catalog,fichas=self.fichas)
                self.assertEqual({c['id'] for c in candidates},set(row['candidatos']))
                if candidates:self.assertEqual(row['estado'],'candidato')
                else:self.assertIn(row['estado'],('no encontrado','procedural'))

    def test_search_spanish_accents_and_no_fake_matches(self):
        ids = {a['id'] for a in assets.buscar('sofá rojo')}
        self.assertIn('ph-sofa_02',ids)
        self.assertEqual(ids,{a['id'] for a in assets.buscar('sofa rojo')})
        self.assertEqual(assets.buscar('objeto_inexistente_xyz'),[])
        self.assertEqual(assets.buscar('rojo'),[])
        self.assertEqual(assets.buscar('rata')[0]['id'],'ph-street_rat')
        self.assertEqual({a['id'] for a in assets.buscar('rata')},{'ph-street_rat'})

    def test_missing_license_fails_before_any_use(self):
        with self.assertRaises(qa.LicenseError):
            qa.validar_ficha(self.asset,{})
        with self.assertRaises(qa.LicenseError):
            assets.ruta(self.asset['id'],cache=self.folder,catalogo=self.catalog,fichas={})
        self.assertEqual(assets.buscar('humano',catalogo={'assets':[self.asset]},fichas={}),[])

    def test_gate_cli_returns_failure_without_ficha(self):
        c,f = self.folder/'catalogo.json', self.folder/'fichas.json'
        c.write_text(json.dumps({'assets':[self.asset]}), encoding="utf-8"); f.write_text('{"assets":{}}', encoding="utf-8")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(qa.main(['--catalogo',str(c),'--fichas',str(f)]),1)

    def test_mismatched_license_and_attribution_are_rejected(self):
        a = copy.deepcopy(self.asset); a['licencia']='CC-BY-SA-3.0'
        f = copy.deepcopy(self.fichas[a['id']]); f['licencia']=a['licencia']; f['atribucion']=''
        with self.assertRaises(qa.LicenseError):qa.validar_ficha(a,{a['id']:f})
        f['atribucion']='Autor del modelo'
        with self.assertRaises(qa.LicenseError):qa.validar_ficha(a,{a['id']:f})
        f['compartir_igual']='Conservar CC BY-SA 3.0 en adaptaciones compartidas'
        qa.validar_ficha(a,{a['id']:f})
        f['url']='https://kenney.nl/otra'
        with self.assertRaises(qa.LicenseError):qa.validar_ficha(a,{a['id']:f})

    def test_install_hashes_cache_and_route(self):
        spec,net = self.fixture()
        receipt,reused = down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        self.assertFalse(reused)
        receipt2,reused = down.instalar(self.asset,[],self.folder,net,fichas=self.fichas)
        self.assertTrue(reused); self.assertEqual(receipt,receipt2);self.assertEqual(net.calls,1)
        path=assets.ruta(self.asset['id'],cache=self.folder,catalogo=self.catalog,fichas=self.fichas)
        self.assertEqual(path.name,'base.obj')
        self.assertEqual(qa.sha256(path),spec['sha256'])
        self.assertTrue((path.parent/'ATRIBUCION_W03.txt').is_file())

    def test_tampering_is_rejected_without_overwriting(self):
        spec,net=self.fixture(); down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        target=self.folder/self.asset['id']/'base.obj';target.write_bytes(b'changed')
        with self.assertRaises(qa.LicenseError):down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        self.assertEqual(target.read_bytes(),b'changed');self.assertEqual(net.calls,1)

    def test_unlisted_payload_is_rejected(self):
        spec,net=self.fixture();down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        (self.folder/self.asset['id']/'extra.txt').write_text('unlisted', encoding="utf-8")
        with self.assertRaises(qa.LicenseError):assets.ruta(self.asset['id'],cache=self.folder)

    def test_wrong_hash_leaves_no_installation(self):
        spec,net=self.fixture();spec['sha256']='0'*64
        with self.assertRaises(ValueError):down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        self.assertEqual(list(self.folder.iterdir()),[])

    def test_limits_and_truncated_transfer(self):
        spec,net=self.fixture()
        with self.assertRaises(ValueError):down.instalar(self.asset,[spec],self.folder,net,max_bytes=4,fichas=self.fichas)
        self.assertEqual(net.calls,0)
        spec['bytes']+=1
        with patch.object(down.time,'sleep'), self.assertRaises(RuntimeError):
            down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        self.assertEqual(net.calls,3)
        self.assertFalse((self.folder/self.asset['id']).exists())

    def test_transient_failure_retries_then_succeeds(self):
        spec,net=self.fixture();net.failures=2
        with patch.object(down.time,'sleep'):
            down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        self.assertEqual(net.calls,3)

    def test_http404_not_retried_and_error_sanitized(self):
        op=unittest.mock.Mock(side_effect=HTTPError('https://example.test/private',404,'bad',{},None))
        with self.assertRaisesRegex(RuntimeError,'HTTP 404') as result:down.Network().retry(op)
        self.assertNotIn('private',str(result.exception));self.assertEqual(op.call_count,1)

    def test_concurrent_lock_and_resolution_mismatch(self):
        spec,net=self.fixture();lock=self.folder/('.lock-'+self.asset['id']);lock.mkdir()
        with self.assertRaises(ValueError):down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        lock.rmdir();down.instalar(self.asset,[spec],self.folder,net,fichas=self.fichas)
        with self.assertRaises(ValueError):down.instalar(self.asset,[],self.folder,net,fichas=self.fichas,resolution='2k')

    def archive(self,members):
        path=self.folder/'modelo.zip'
        with zipfile.ZipFile(path,'w') as z:
            for name,body in members:z.writestr(name,body)
        return path

    def test_zip_extracts_model_with_material_dependencies(self):
        path=self.archive([('model.obj','mtllib model.mtl\nv 0 0 0\n'),
                           ('model.mtl','newmtl red\nmap_Kd textures/color.png\n'),
                           ('textures/color.png',b'\x89PNG\r\n\x1a\n')])
        target=self.folder/'output';target.mkdir()
        down.extraer(path,target,10000);qa.escanear(target)
        self.assertTrue((target/'textures/color.png').exists())

    def test_zip_rejects_escape_script_unknown_and_symlink(self):
        for name in ('../outside.obj','/abs.obj','C:/model.obj','dir\\file.obj','file.py','unknown.xyz'):
            with self.subTest(name=name):
                with self.assertRaises(qa.LicenseError):qa.escanear(self.archive([(name,'x')]))
        link=zipfile.ZipInfo('link.obj');link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        with self.assertRaises(qa.LicenseError):qa.escanear(self.archive([(link,'target')]))

    def test_zip_rejects_case_collision_and_size(self):
        with self.assertRaises(qa.LicenseError):qa.escanear(self.archive([('X.obj','x'),('x.obj','y')]))
        with zipfile.ZipFile(self.archive([('x.obj','1234')])) as z:
            with self.assertRaises(qa.LicenseError):qa.zip_members(z,max_bytes=3)

    def test_mtl_and_gltf_dependencies_cannot_escape_or_be_remote(self):
        for uri in ('../outside.png','https://example.org/image.png','file:///image.png','%2e%2e/outside.png'):
            for ext in ('.gltf','.glb','.mtl'):
                with self.subTest(uri=uri,ext=ext):
                    p=self.folder/('model'+ext)
                    data={'asset':{'version':'2.0'},'images':[{'uri':uri}]}
                    p.write_bytes(make_glb(data) if ext=='.glb' else
                                  (('map_Kd '+uri) if ext=='.mtl' else json.dumps(data)).encode())
                    with self.assertRaises(qa.LicenseError):qa.escanear(p)

    def test_glb_valid_and_bad_lengths(self):
        p=self.folder/'model.glb';p.write_bytes(make_glb({'asset':{'version':'2.0'}}));qa.escanear(p)
        p.write_bytes(p.read_bytes()[:-1])
        with self.assertRaises(qa.LicenseError):qa.escanear(p)

    def test_mtl_options_and_filenames_with_spaces(self):
        (self.folder/'color red.png').write_bytes(b'image')
        p=self.folder/'model.mtl';p.write_text('map_Kd -s 1 1 1 -clamp on "color red.png"\n', encoding="utf-8")
        qa.escanear(p)
        p.write_text('map_Kd -unknown 1 color.png', encoding="utf-8")
        with self.assertRaises(qa.LicenseError):qa.escanear(p)

    def test_obj_mtl_whitespace_does_not_bypass_reference_scan(self):
        for filename,text in [('model.obj','  mtllib ../../outside.mtl'),
                              ('model.obj','mtllib\t../../outside.mtl'),
                              ('model.mtl','bump\t../../outside.png'),
                              ('model.obj','csh run-command')]:
            p=self.folder/filename;p.write_text(text, encoding="utf-8")
            with self.subTest(text=text),self.assertRaises(qa.LicenseError):qa.escanear(p)

    def test_blender_external_image_is_rejected(self):
        from types import SimpleNamespace as NS
        outside=self.folder/'outside.png';outside.write_bytes(b'image')
        inside=self.folder/'asset';inside.mkdir()
        image=NS(name='texture',source='FILE',packed_file=None,packed_files=[],filepath=str(outside),library=None)
        node=NS(type='TEX_IMAGE',image=image)
        class Material:
            use_nodes=True
            name='test'
            node_tree=NS(nodes=[node])
        obj=NS(material_slots=[NS(material=Material())])
        bpy=NS(path=NS(abspath=lambda path,**kw:path))
        with patch.object(blender,'_bpy',return_value=bpy),self.assertRaisesRegex(ValueError,'fuera del asset'):
            blender.normalizar_materiales([obj],inside)

    def test_anatomical_coordinates_options_do_not_mix_transforms(self):
        with self.assertRaisesRegex(ValueError,'coordenadas'):
            blender.importar('unused',tamano_m=1.8,conservar_coordenadas=True)
        with self.assertRaisesRegex(ValueError,'factor_escala'):
            blender.importar('unused',factor_escala=0.001)

    def test_script_svg_and_blend_are_rejected(self):
        for name,body in [('active.svg',b'<svg onload="bad()"/>'),('script.blend',b'BLENDER-v300 bpy.app.handlers'),('compressed.blend',b'not readable')]:
            p=self.folder/name;p.write_bytes(body)
            with self.assertRaises(qa.LicenseError):qa.escanear(p)

    def test_symlink_cache_path_rejected(self):
        (self.folder/'real').mkdir();(self.folder/'alias').symlink_to(self.folder/'real',target_is_directory=True)
        with self.assertRaises(qa.LicenseError):qa.contained(self.folder,'alias/x.obj')

    def test_polyhaven_manifest_includes_textures_and_binary(self):
        main={'url':'https://dl.polyhaven.org/model.gltf','size':10,'md5':'a'*32,
              'include':{'textures/color.png':{'url':'https://dl.polyhaven.org/color.png','size':20},
                         'model.bin':{'url':'https://dl.polyhaven.org/model.bin','size':30}}}
        files=down.polyhaven_files({'gltf':{'1k':{'gltf':main}}},'modelo','1k')
        self.assertEqual({f['ruta'] for f in files},{'model.gltf','textures/color.png','model.bin'})
        self.assertEqual(sum(f['bytes'] for f in files),60)

    def test_polyhaven_hdri_and_pbr_channels(self):
        info={'url':'https://dl.polyhaven.org/test.hdr','size':5}
        self.assertEqual(down.polyhaven_files({'hdri':{'1k':{'hdr':info}}},'hdri','1k')[0]['bytes'],5)
        pbr={k:{'1k':{'png':dict(info,url=f'https://dl.polyhaven.org/{k}.png')}} for k in ('diff','nor_gl','rough')}
        self.assertEqual(len(down.polyhaven_files(pbr,'textura','1k')),3)
        with self.assertRaises(ValueError):down.polyhaven_files({},'modelo','1k')

    def test_ambient_api_uses_documented_id_and_selects_requested_size(self):
        node={'fileName':'Asphalt012_1K-JPG.zip','downloadLink':'https://ambientcg.com/get?file=Asphalt012_1K-JPG.zip','size':40}
        data={'foundAssets':[{'assetId':'Asphalt012','downloadFolders':{'default':{'downloadFiletypeCategories':{'zip':{'downloads':[node]}}}}}]}
        net=unittest.mock.Mock();net.json.return_value=data
        files=down.resolver(assets.obtener('acg-Asphalt012'),net)
        self.assertEqual(files[0]['bytes'],40)
        self.assertIn('id=Asphalt012&include=downloadData',net.json.call_args.args[0])
        with self.assertRaises(ValueError):down.ambient_files(data,'2k')

    def test_html_zip_resolver_and_no_direct_link(self):
        net=unittest.mock.Mock();net.text.return_value='<a href="/files/pack.zip">Descargar</a>'
        self.assertEqual(down.page_zip('https://kenney.nl/assets/furniture-kit',net)[0]['url'],'https://kenney.nl/files/pack.zip')
        net.text.return_value='<a href="https://pay.example.com/">Buy</a>'
        with self.assertRaises(ValueError):down.page_zip('https://quaternius.com/packs/ultimatenature.html',net)

    def test_kenney_signed_link_needs_referer_and_drive_listing(self):
        net=unittest.mock.Mock()
        net.text.return_value="<a id='donate-text' data-download-id='6173736574732f6361722d6b6974' onclick='x'>"
        net.json.return_value={'url':'https://kenney.nl/download/61/abc?expires=1'}
        files=down.kenney_zip('https://kenney.nl/assets/car-kit',net)
        self.assertEqual(files[0]['ruta'],'car-kit.zip')
        self.assertEqual(net.json.call_args.kwargs['headers_extra'],{'Referer':'https://kenney.nl/assets/car-kit'})
        net.text.return_value='<p>sin botón</p>'
        with self.assertRaises(ValueError):down.kenney_zip('https://kenney.nl/assets/car-kit',net)
        net.text.return_value='<tr id="entry-AAAAAAAAAAAAAAAAAAAAAAAAA"><div class="flip-entry-title">Tree_1.fbx</div>'
        self.assertEqual(down.drive_folder_files('f',net,prefix='FBX/')[0]['ruta'],'FBX/Tree_1.fbx')

    def test_zip_skips_unknown_formats_but_gate_still_rejects_them(self):
        with tempfile.TemporaryDirectory() as t:
            z=Path(t)/'a.zip'
            with zipfile.ZipFile(z,'w') as a:a.writestr('a.png',b'\x89PNG\r\n\x1a\n'+b'0'*20);a.writestr('a.usdc',b'x')
            down.extraer(z,Path(t)/'out',1000)
            self.assertEqual(sorted(p.name for p in (Path(t)/'out').iterdir()),['a.png'])
            with zipfile.ZipFile(z) as a:
                with self.assertRaises(qa.LicenseError):qa.zip_members(a)

    def test_format_check_opens_headers(self):
        with tempfile.TemporaryDirectory() as t:
            ok=Path(t)/'a.glb';ok.write_bytes(make_glb({'asset':{'version':'2.0'}}))
            qa.verificar_formato(ok)
            for name,data in (('b.png',b'GIF89a'),('c.fbx',b'nada'),('d.exr',b'xxxx'),('e.jpg',b'xx'),('f.glb',b'glTF')):
                p=Path(t)/name;p.write_bytes(data+b'0'*20)
                with self.subTest(name),self.assertRaises((qa.LicenseError,struct.error)):qa.verificar_formato(p)

    def test_url_allowlist_and_redirect_strip_auth(self):
        for u in ('http://polyhaven.com/x','https://polyhaven.com.evil.test/x','file:///x','https://user:pass@polyhaven.com/x','https://127.0.0.1/x'):
            with self.assertRaises(ValueError):down.public_url(u)
        request=Request('https://github.com/x/y/download',headers={'Authorization':'test-placeholder'})
        new=down.SafeRedirect().redirect_request(request,None,302,'',{},'https://raw.githubusercontent.com/x/file.zip')
        self.assertFalse(new.has_header('Authorization'))

    def test_sin_soporte_de_sketchfab(self):
        self.assertFalse(hasattr(down,'buscar_sketchfab'))
        txt=Path(down.__file__).read_text(encoding='utf-8').lower()
        self.assertNotIn('sketchfab',txt)
        self.assertNotIn('token',txt)

    def test_each_pack_dry_run_is_offline_and_read_only(self):
        for pack in assets.PACKS:
            target=self.folder/pack
            with patch.object(down.Network,'open',side_effect=AssertionError('No network')),redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(down.main(['--pack',pack,'--dry-run','--cache',str(target)]),0)
            report=json.loads(stdout.getvalue())
            self.assertTrue(report['assets']);self.assertEqual(report['pack'],pack)
            self.assertFalse(target.exists())
            self.assertIsNone(report['total']['segundos_estimados'])

    def test_estimates_and_unknown_size_are_honest(self):
        self.assertEqual(down.estimar([{'bytes':2_500_000}],20)['segundos_estimados'],1)
        self.assertIsNone(down.estimar([{'bytes':None}],20)['segundos_estimados'])
        for speed in (0,-1,float('nan')):
            with self.assertRaises(ValueError):down.estimar([],speed)

    def test_blender_module_imports_without_bpy(self):
        self.assertNotIn('bpy',blender.__dict__)
        compile((ROOT/'blender/importar_asset.py').read_text(encoding="utf-8"), 'importar_asset.py','exec')

    def test_blender_scale_pivot_and_assembly_preserve_proportions(self):
        scale,offset=blender.transformacion_limites((10,20,30),(12,24,36),3)
        self.assertEqual(scale,0.5);self.assertEqual(offset,(-5.5,-11,-15))
        self.assertEqual(blender.transformacion_limites((10,20,30),(12,24,36),3,'origen')[1],(0,0,0))
        for low,high,size in [((0,0,0),(0,0,0),1),((0,0,0),(1,1,1),float('nan')),((2,0,0),(1,1,1),1)]:
            with self.assertRaises(ValueError):blender.transformacion_limites(low,high,size)


if __name__=='__main__':
    unittest.main()
