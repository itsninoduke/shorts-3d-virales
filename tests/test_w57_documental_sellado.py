"""W57: el documental llega al final sellado por el camino oficial del alumno (perfil «muestra» 120-180 s, motor de
escenas Cycles, gráficos de datos reales en el catálogo de qa_doc, sello de render y paquete de nube). Sin Blender ni GPU."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'pipeline'))
import charts_doc  # noqa: E402
import cloud_pack  # noqa: E402
import doc_common  # noqa: E402
import finish_gate  # noqa: E402
import plan_doc  # noqa: E402
import qa_doc  # noqa: E402
import registro  # noqa: E402
import render_doc  # noqa: E402

BASH = (RAIZ / 'pipeline/cloud_box.sh').read_text(encoding='utf-8')


def _proyecto(tmp_path, perfil='muestra', graficos=None, dur=150.0):
    d = tmp_path / 'shorts' / 'doc'
    d.mkdir(parents=True)
    (d / 'meta.json').write_text(json.dumps({'formato': '3d-documental', 'perfil': perfil, 'resolution': [1920, 1080],
                                             'datos_reales': 'datos_reales.json', 'datos_sinteticos': False}), encoding='utf-8')
    (d / 'datos_reales.json').write_text(
        (RAIZ / 'recursos/datos_reales_ejemplo.json').read_text(encoding='utf-8'), encoding='utf-8')
    return d


# ---- perfil «muestra» ------------------------------------------------------------------------------------------
def test_perfil_muestra_acepta_120_a_180():
    base = registro.get_format('3d-documental')
    muestra = registro.get_format('3d-documental', perfil='muestra')
    assert base['qa']['duration_s']['min'] == 180          # el perfil base no cambia
    for clave in ('qa', 'plan', 'lint'):
        assert (muestra[clave]['duration_s']['min'], muestra[clave]['duration_s']['max']) == (120, 180)
    assert muestra['qa']['resolution'] == base['qa']['resolution']
    assert muestra['audio']['target_lufs'] == base['audio']['target_lufs']   # sigue −15 LUFS


def test_perfil_desconocido_falla():
    with pytest.raises(ValueError):
        registro.get_format('3d-documental', perfil='epico')


def test_duration_band_lee_el_perfil_de_meta(tmp_path):
    d = _proyecto(tmp_path)
    assert doc_common.duration_band(d) == (120, 180)
    (d / 'meta.json').write_text(json.dumps({'formato': '3d-documental'}), encoding='utf-8')
    assert doc_common.duration_band(d) == (180, 480)
    (d / 'meta.json').write_text(json.dumps({'formato': '3d-documental', 'demo': True}), encoding='utf-8')
    assert doc_common.duration_band(d) == (24, 64)


def test_finish_gate_usa_duracion_del_perfil(tmp_path):
    d = _proyecto(tmp_path)
    assert finish_gate.project_format(d)['qa']['duration_s'] == {'min': 120, 'max': 180, 'target': 165}


def test_lint_del_documental_muestra(tmp_path):
    d = _proyecto(tmp_path)
    (d / 'say.txt').write_text('palabra ' * 400, encoding='utf-8')
    (d / 'words.json').write_text(json.dumps([{'word': 'x', 'start': 0.0, 'end': 150.0}]), encoding='utf-8')
    assert 'Duración' not in ' '.join(plan_doc.lint_project(d))
    (d / 'words.json').write_text(json.dumps([{'word': 'x', 'start': 0.0, 'end': 100.0}]), encoding='utf-8')
    assert any('fuera de [120,180]' in e for e in plan_doc.lint_project(d))


# ---- catálogo de qa_doc -----------------------------------------------------------------------------------------
def test_catalogo_incluye_los_graficos_reales():
    cat = charts_doc.catalogo()
    assert set(charts_doc.CHARTS) <= cat and set(charts_doc.REAL_CHARTS) <= cat
    import charts_doc_real
    for nombre in charts_doc.REAL_CHARTS:      # cada nombre del catálogo existe de verdad
        assert callable(getattr(charts_doc_real, nombre))


def _plan(graficos):
    return [{'id': i + 1, 'start_s': i * 4, 'end_s': i * 4 + 4, 'tipo': 'grafico', 'grafico': g} for i, g in enumerate(graficos)]


def test_qa_doc_acepta_seis_tipos_reales_y_rechaza_desconocidos():
    reales = list(charts_doc.REAL_CHARTS[:6])
    res = qa_doc.evaluate([], _plan(reales), (1920, 1080), 24)
    chk = {c['check']: c for c in res['checks']}
    assert chk['tipos_grafico']['passed'] and chk['tipos_validos']['passed']
    res = qa_doc.evaluate([], _plan(reales + ['grafico_inventado']), (1920, 1080), 28)
    assert not {c['check']: c for c in res['checks']}['tipos_validos']['passed']


def test_titulo_del_ranking_mide_al_menos_4_por_ciento():
    import charts_doc_real
    im = charts_doc_real.ranking_nombres(progress=1, title='Edad mediana, 2023', note='Fuente: prueba')
    assert qa_doc.measure(im)['title_ratio'] >= .04


def test_plan_doc_exige_titulo_y_nota_en_grafico_real(tmp_path):
    d = _proyecto(tmp_path)
    plan = _plan(list(charts_doc.REAL_CHARTS[:6]))
    (d / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
    (d / 'words.json').write_text(json.dumps([{'word': 'x', 'start': 0.0, 'end': 24.0}]), encoding='utf-8')
    (d / 'say.txt').write_text('x', encoding='utf-8')
    (d / 'facts.md').write_text('- dato\n  Fuente 1: a\n  Fuente 2: b\n', encoding='utf-8')
    # perfil muestra pide ≥ 120 s: el aviso de duración y el de título/nota salen juntos
    errores = ' | '.join(plan_doc.check_project(d))
    assert 'lleva titulo y nota' in errores and 'fuera de [120,180]' in errores


def test_escenas_del_motor_y_de_build_shots_se_distinguen():
    assert doc_common.usa_motor({'tipo': 'escena', 'escena': 'comedor60'})
    assert not doc_common.usa_motor({'tipo': 'escena', 'escena': 'multitud'})            # build_shots (EEVEE)
    assert doc_common.usa_motor({'tipo': 'escena', 'escena': 'multitud', 'motor': 'escenas_doc'})
    assert not doc_common.usa_motor({'tipo': 'grafico', 'grafico': 'ranking'})
    assert {'comedor60', 'parque', 'multitud'} <= set(doc_common.ESCENAS_VALIDAS)


# ---- render: gráficos reales, archivo con tratamiento, motor Cycles -------------------------------------------------
def _shot(**kw):
    s = {'id': 1, 'start_frame': 1, 'end_frame': 30, 'start_s': 0, 'end_s': 1.0, 'tipo': 'grafico'}
    s.update(kw)
    return s


def test_render_de_grafico_real_escribe_cuadros_y_still(tmp_path, monkeypatch):
    d = _proyecto(tmp_path)
    monkeypatch.setenv('DOC_DATOS_REALES', str(d / 'datos_reales.json'))
    shot = _shot(grafico='circulo_escala', titulo='Población mundial (2024)', nota='Fuente: prueba')
    out = tmp_path / 'out'
    render_doc.render_nonblender(d, shot, out, 'stills', (640, 360), 30, [])
    assert (out / 'shot_01.png').is_file() and Image.open(out / 'shot_01.png').size == (640, 360)
    render_doc.render_nonblender(d, dict(shot, end_frame=6), out, 'frames', (640, 360), 30, [])
    assert sorted(p.name for p in out.glob('frame_*.png')) == [f'frame_{i:04d}.png' for i in range(1, 7)]


def test_plano_partido_comparte_la_animacion(tmp_path, monkeypatch):
    """La 2.ª mitad de un plano partido (`desfase_s`) arranca donde terminó la 1.ª: el gráfico no se reinicia."""
    d = _proyecto(tmp_path)
    monkeypatch.setenv('DOC_DATOS_REALES', str(d / 'datos_reales.json'))
    base = dict(grafico='area_nacimientos', titulo='Bebés nacidos', nota='Fuente: prueba', animacion_s=10.0)
    a, b = tmp_path / 'a', tmp_path / 'b'
    render_doc.render_nonblender(d, _shot(**base), a, 'frames', (320, 180), 30, [])
    render_doc.render_nonblender(d, _shot(desfase_s=5.0, **base), b, 'frames', (320, 180), 30, [])
    primero = Image.open(a / 'frame_0001.png').convert('L').tobytes()
    segundo = Image.open(b / 'frame_0001.png').convert('L').tobytes()
    assert primero != segundo      # un 2.º tramo que empieza «desde cero» sería igual al 1.º


def test_archivo_con_vf_y_bucle(tmp_path):
    d = _proyecto(tmp_path)
    (d / 'archivo').mkdir()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc=size=320x180:rate=30:duration=0.5',
                    str(d / 'archivo/clip.mp4')], check=True)
    shot = _shot(tipo='archivo', archivo='archivo/clip.mp4', end_frame=45, end_s=1.5)     # plano de 1,5 s con clip de 0,5 s
    with pytest.raises(ValueError):
        render_doc.archive_path(d, shot)               # sin bucle: el clip no cubre el plano
    shot.update(archivo_bucle=True, archivo_vf='eq=contrast=1.1')
    out = tmp_path / 'o'
    render_doc.render_nonblender(d, shot, out, 'frames', (640, 360), 30, [])
    assert len(list(out.glob('frame_*.png'))) == 45


def test_escena_del_motor_llama_a_cycles_con_su_tramo(tmp_path):
    d = _proyecto(tmp_path)
    shot = _shot(tipo='escena', escena='comedor60', start_frame=101, end_frame=130, desfase_s=2.0, animacion_s=6.0, titulo='')
    llamadas = []

    def falso(cmd, **kw):
        llamadas.append(cmd)
        return SimpleNamespace(returncode=0, stdout='CYCLES_DEVICE OPTIX GPU\n', stderr='')
    with mock.patch.object(render_doc.subprocess, 'run', falso):
        render_doc.render_motor('blender', shot, tmp_path, 'frames', (1920, 1080), 30, {})
    cmd = llamadas[0]
    assert cmd[cmd.index('-P') + 1].endswith('blender/render_w23.py')
    assert cmd[cmd.index('--') + 1] == 'comedor60'
    assert cmd[cmd.index('--dur') + 1].startswith('6.0') and cmd[cmd.index('--desfase') + 1] == '60'
    assert cmd[cmd.index('--m') + 1] == '30' and cmd[cmd.index('--base') + 1] == '101'
    assert cmd[cmd.index('--spp') + 1] == '32'       # calidad por defecto del final; 16 en stills


def test_render_w23_nombra_cuadros_globales():
    src = (RAIZ / 'blender/render_w23.py').read_text(encoding='utf-8')
    assert "f'frame_{a.base + fr - a.desfase - 1:04d}.png'" in src and "'--desfase'" in src and "'--nombre'" in src


# ---- sello de render --------------------------------------------------------------------------------------------
def test_render_doc_deja_sello_valido_para_finish_gate(tmp_path, monkeypatch):
    """`studio.py render` sella cada plano (write_render_stamp); finish_gate.check_render lo acepta sin --force."""
    import studio
    d = _proyecto(tmp_path)
    monkeypatch.setenv('DOC_DATOS_REALES', str(d / 'datos_reales.json'))
    plan = [{'id': 1, 'start_frame': 1, 'end_frame': 3, 'start_s': 0, 'end_s': .1, 'tipo': 'grafico', 'grafico': 'circulo_escala',
             'titulo': 'T', 'nota': 'n'}]
    (d / 'shots.json').write_text(json.dumps(plan), encoding='utf-8')
    (d / 'frames').mkdir()
    args = SimpleNamespace(short=str(d), outdir=str(d / 'frames'), shots='1', mode='frames', blend=str(RAIZ / 'blender/scene_3d_doc_base.blend'))
    assert render_doc.render_project(args, {}) == 0
    studio.write_render_stamp(d, '1', forzado=False)
    errores = finish_gate.check_render(d, None)
    assert not [e for e in errores if 'sello' in e or 'sin renderizar' in e or 'force' in e], errores
    sello = json.loads((d / 'frames/render.json').read_text(encoding='utf-8'))
    assert sello['shots']['1']['forzado'] is False


# ---- nube -----------------------------------------------------------------------------------------------------------
def test_pack_documental_lleva_props_del_motor_y_clips_de_archivo(tmp_path, monkeypatch):
    cache = tmp_path / 'ph'
    for pid in ('Rockingchair_01', 'desk_lamp_arm_01', 'no_la_usa_nadie'):
        (cache / pid).mkdir(parents=True)
        Image.new('RGB', (2048, 2048), 'red').save(cache / pid / 'tex.jpg')
        (cache / pid / f'{pid}.gltf').write_text('{}', encoding='utf-8')
    monkeypatch.setenv('POLYHAVEN_CACHE', str(cache))
    tmp, ids, faltan = cloud_pack.props_polyhaven_doc(max_px=512)
    assert 'Rockingchair_01' in ids and 'no_la_usa_nadie' not in ids
    assert Image.open(tmp / 'Rockingchair_01/tex.jpg').size == (512, 512)       # textura recortada para viajar ligera
    assert isinstance(faltan, list)                                            # lo que la escena pide y no se bajó, se avisa
    # el filtro conserva los clips de archivo del documental y sigue sin llevar audio ni vídeos sueltos
    mantiene = cloud_pack.filtro(cloud_pack.fuera_short('frames'))
    import tarfile
    info = lambda n: tarfile.TarInfo(n)
    assert mantiene(info('shorts/doc/archivo/clip.mp4')) is not None
    assert mantiene(info('shorts/doc/clay.mp4')) is None and mantiene(info('shorts/doc/voz.wav')) is None


def test_cloud_box_reintenta_el_put_con_el_otro_content_type():
    assert 'application/x-tar' in BASH and 'application/octet-stream' in BASH and '403' in BASH
    assert subprocess.run(['bash', '-n', str(RAIZ / 'pipeline/cloud_box.sh')]).returncode == 0


def test_datos_reales_del_proyecto_pisan_los_del_calco(tmp_path):
    codigo = "import os,sys; sys.path.insert(0,%r); import charts_doc_real as G; print(len(G.PAISES))" % str(RAIZ / 'pipeline')
    d = _proyecto(tmp_path)
    datos = json.loads((d / 'datos_reales.json').read_text(encoding='utf-8'))
    datos['paises'] = datos['paises'][:7]
    (d / 'datos_reales.json').write_text(json.dumps(datos), encoding='utf-8')
    env = dict(__import__('os').environ, DOC_DATOS_REALES=str(d / 'datos_reales.json'))
    r = subprocess.run([sys.executable, '-I', '-c', codigo], env=env, capture_output=True, encoding="utf-8", text=True)
    assert r.stdout.strip() == '7', r.stderr


# ---- gates del camino oficial ---------------------------------------------------------------------------------------
def test_aprobar_no_caduca_los_gates_por_tocar_meta(tmp_path):
    """`aprobar` anota la fecha en meta.json pero conserva su mtime: en el documental meta.json es entrada de los gates."""
    import os
    import aprobacion
    import qa_variedad
    d = tmp_path
    (d / 'meta.json').write_text(json.dumps({'formato': '3d-documental'}), encoding='utf-8')
    (d / 'shots.json').write_text('[]', encoding='utf-8')
    for n in ('storyboard.pdf', 'storyboard.jpg'):
        (d / n).write_text('x', encoding='utf-8')
    os.utime(d / 'shots.json', (1_600_000_000, 1_600_000_000))
    os.utime(d / 'meta.json', (1_700_000_000, 1_700_000_000))
    with mock.patch.object(qa_variedad, 'evaluar', return_value={'passed': True, 'errors': []}):
        aprobacion.aprobar(d, sin_clay=True, nota='')
    assert int((d / 'meta.json').stat().st_mtime) == 1_700_000_000
    assert 'storyboard' in json.loads((d / 'meta.json').read_text(encoding='utf-8'))['aprobado']


def test_critic_solo_deja_pasar_con_aceptacion_humana_vigente(tmp_path):
    import critic
    import rondas
    import studio
    from test_rondas import veredicto
    d = tmp_path
    (d / 'stills').mkdir()
    cuadro = d / 'stills/shot_01.png'
    Image.new('RGB', (90, 160), 'red').save(cuadro)
    (d / 'shots.json').write_text(json.dumps([{'id': 1}]), encoding="utf-8")
    rondas.registrar(d, 'stills', veredicto(notas={1: 5}))
    rondas.registrar(d, 'stills', veredicto(notas={1: 5}))
    critic.save_gate(d, False, {'shots': [{'id': 1, 'promedio': 5}]}, ['Plano #1: 5/10'], 'auto')
    assert not rondas.critic_aceptado(d)
    assert not studio.gate_passed(d, 'critic')
    assert not finish_gate.check_prior_gate(d, 'critic')[0]
    rondas.aceptar_bajo_barra(d, 'stills', [1], 'Acepto esta puesta en escena por su contexto')
    assert rondas.critic_aceptado(d)
    assert studio.gate_passed(d, 'critic')
    assert finish_gate.check_prior_gate(d, 'critic')[0]
    critic.save_gate(d, False, {'shots': [{'id': 1, 'promedio': 5}]}, [], 'manual')
    rondas.aceptar_bajo_barra(d, 'stills', [1], 'Acepto esta puesta en escena por su contexto')
    assert not studio.gate_passed(d, 'critic')
    assert not finish_gate.check_prior_gate(d, 'critic')[0]  # un critic manual nunca cuenta
    rondas.una_ronda_mas(d, 'stills')
    rondas.parchear(d, 'stills', [1])
    rondas.registrar(d, 'stills', veredicto())
    assert not rondas.critic_aceptado(d)  # PASA limpio no implica aceptación
    (d / 'qa_rondas.json').unlink()
    assert not rondas.critic_aceptado(d)


def test_variedad_acepta_el_plan_del_documental():
    import variedad
    shots, faltan = variedad.normalizar([
        {'tipo': 'archivo', 'lugar': 'a', 'camara': 'fija', 'end_s': 3},
        {'tipo': 'escena', 'lugar': 'b', 'camara': 'dolly', 'start_s': 3, 'end_s': 7},
        {'tipo': 'grafico', 'lugar': 'c', 'camara': 'fija', 'start_s': 7, 'end_s': 11}])
    assert not faltan and {s['tipo'] for s in shots} == {'medio', 'general', 'inserto'}
    lim = variedad.limites(registro.get_format('3d-documental'))
    h = {1: 0, 2: 0, 3: (1 << 200) - 1}
    errs, _ = variedad.comprobar_imagenes(h, lim, continuidad={2})
    assert not errs                                      # 1 y 2 son las dos mitades de un mismo plano
    errs, _ = variedad.comprobar_imagenes(h, lim, continuidad=())
    assert errs


def test_animacion_no_queda_mas_corta_que_el_tramo(tmp_path):
    """Plano partido con `animacion_s` corto: el motor renderiza hasta desfase + tramo (no deja cuadros sin hacer)."""
    d = _proyecto(tmp_path)
    shot = _shot(tipo='escena', escena='parque', start_frame=1, end_frame=244, desfase_s=7.0, animacion_s=14.61, titulo='')
    llamadas = []

    def falso(cmd, **kw):
        llamadas.append(cmd)
        return SimpleNamespace(returncode=0, stdout='CYCLES_DEVICE OPTIX GPU\n', stderr='')
    with mock.patch.object(render_doc.subprocess, 'run', falso):
        render_doc.render_motor('blender', shot, tmp_path, 'frames', (1920, 1080), 24, {})
    cmd = llamadas[0]
    assert float(cmd[cmd.index('--dur') + 1]) >= 7.0 + 244 / 24 - 1e-6
