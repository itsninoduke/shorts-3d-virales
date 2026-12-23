"""W23 v1: gráficos con datos reales, qa_sync, fichas de licencia de archivo."""
import unittest
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / 'pipeline'))
import charts_doc_real as G, qa_sync, qa_licencias


def test_datos_reales_no_son_plantilla():
    nombres = {p['pais'] for p in G.PAISES}
    assert {'Japón', 'Níger', 'Corea del Sur', 'Nigeria', 'India', 'China'} <= nombres
    assert not any(n.startswith('País 0') for n in nombres)
    jp = G.pais('Japón'); assert round(jp['edad'], 1) == 49.0 and round(jp['tfr'], 2) == 1.21
    assert round(G.pais('Níger')['edad'], 1) == 15.2 or round(G.pais('Níger')['edad'], 2) == 15.25
    assert round(G.NAC['Mundo']['2012'] / 1e6, 1) == 146.1


def test_los_ocho_graficos_renderizan_y_cambian_con_los_datos():
    for nombre, fn in G.GRAFICOS.items():
        im = fn(note='Fuente de prueba'); assert im.size == (1920, 1080), nombre
        assert fn(progress=.2, note='Fuente de prueba').tobytes() != im.tobytes(), nombre


def test_franjas_cuenta_real():
    items = [p for p in G.PAISES if p['gni'] and p['tfr'] is not None]
    assert 190 <= len(items) <= 215 and sum(p['tfr'] < 2.1 for p in items) / len(items) > .5


def test_qa_sync_pasa_y_falla():
    words = [{'word': w, 'start': i * .3, 'end': i * .3 + .25} for i, w in enumerate('uno dos tres cuatro cinco seis'.split())]
    plan = [{'n': 1, 'ini': 0, 'voz': 'uno dos tres'}, {'n': 2, 'ini': .9, 'voz': 'cuatro cinco seis'}]
    assert qa_sync.revisar(plan, words) == []
    plan[1]['ini'] = 1.1
    assert 'plano 2' in qa_sync.revisar(plan, words)[0]


@unittest.skipUnless((Path(__file__).resolve().parents[1] / "recursos/archivo-w23").exists(), "material interno: no viaja en el zip")
def test_fichas_archivo_validas():
    f = json.loads((R / 'recursos/licencias.d/W23.json').read_text(encoding='utf-8'))['assets']
    assert len(f) == 2
    for a in f.values():
        assert qa_licencias.validar_ficha(a, f)
        assert (R / a['archivo']).exists()
