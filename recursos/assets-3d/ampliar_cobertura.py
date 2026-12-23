#!/usr/bin/env python3
"""W03: sube la cobertura de las filas «no encontrado» del catálogo con candidatos CC0 reales.

Idempotente: reejecutarlo no duplica nada. Consulta las APIs públicas (Poly Haven, ambientCG)
para tomar autores y existencia; Quaternius se verifica en su propia página (CC0 + carpeta pública).
Las filas procedurales quedan marcadas como `procedural` (se resuelven con el kit propio, sin descarga).
Uso: python3 recursos/assets-3d/ampliar_cobertura.py
"""
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
CATALOGO = ROOT / 'recursos/assets-3d/catalogo.json'
FICHAS = ROOT / 'recursos/licencias.d/W03.json'
FECHA = '2026-12-19'
UA = {'User-Agent': 'MaquinaIA-LaFabrica-W03/1.0'}
NOTA_PARCIAL = ('Coincidencia parcial: verificar miembro, forma, estilo, color y materiales en Blender; '
                'la licencia no acredita parecido.')

# (id, nombre ES, etiquetas ES, categoría) por fuente
PH_NUEVOS = {
    'dining_table': ('Mesa de comedor', 'mesa comedor madera', 'modelo'),
    'vintage_cabinet_01': ('Aparador vintage', 'aparador vitrina mueble antiguo', 'modelo'),
    'GothicCabinet_01': ('Aparador gótico tallado', 'aparador vitrina tallado oscuro mueble', 'modelo'),
    'dining_chair_02': ('Silla de comedor', 'silla comedor tapizada asiento', 'modelo'),
    'GreenChair_01': ('Silla tapizada', 'silla tapizada asiento', 'modelo'),
    'vintage_wooden_drawer_01': ('Cajonera de madera vintage', 'cajonera aparador bajo mueble cómoda', 'modelo'),
    'ceramic_vase_01': ('Jarrón cerámico', 'jarrón cerámica florero blanco', 'modelo'),
    'Rockingchair_01': ('Mecedora', 'mecedora silla madera', 'modelo'),
    'SchoolDesk_01': ('Pupitre escolar', 'pupitre escolar escritorio', 'modelo'),
    'SchoolChair_01': ('Silla escolar', 'silla escolar pupitre', 'modelo'),
    'standing_chalkboard_01': ('Pizarra de caballete', 'pizarra caballete cartel', 'modelo'),
    'desk_lamp_arm_01': ('Flexo de brazo articulado', 'flexo lámpara escritorio arquitecto', 'modelo'),
    'classic_laptop': ('Portátil retro beige', 'portátil laptop retro beige computadora', 'modelo'),
    'television_02': ('Televisor retro', 'televisión retro ordenador monitor vintage', 'modelo'),
    'painted_wooden_bench': ('Banco de madera pintada', 'banco madera parque', 'modelo'),
    'modular_chainlink_fence': ('Valla de alambre modular', 'valla alambre poste', 'modelo'),
    'wooden_ladder': ('Escalera de mano de madera', 'escalera mano madera', 'modelo'),
    'exterior_aircon_unit': ('Unidad exterior de aire acondicionado', 'aire acondicionado azotea aparato', 'modelo'),
    'drawer_cabinet': ('Cajonera metálica', 'archivador cajonera metálica cajones', 'modelo'),
    'carved_wooden_elephant': ('Elefante de madera tallada', 'elefante figura animal', 'modelo'),
    'ClassicConsole_01': ('Consola clásica de patas talladas', 'consola mesa auxiliar patas talladas', 'modelo'),
    'service_pistol': ('Pistola de servicio', 'pistola arma utilería', 'modelo'),
    'GothicCommode_01': ('Cómoda gótica', 'cómoda mueble vintage', 'modelo'),
    'painted_wooden_cabinet_02': ('Armario de madera pintada', 'armario cómoda mueble pintado', 'modelo'),
    'wooden_bowl_01': ('Cuenco de madera', 'cuenco plato vajilla', 'modelo'),
    'brass_pan_01': ('Sartén de latón', 'cuenco sartén metal vajilla', 'modelo'),
    'modular_airduct_circular_01': ('Conducto de ventilación circular', 'conducto raíl tubo industrial brida', 'modelo'),
    'herringbone_parquet': ('Parqué en espiga', 'parqué espiga suelo madera textura', 'textura'),
    'checkered_pavement_tiles': ('Pavimento a cuadros', 'adoquín ajedrez losas pavimento textura', 'textura'),
    'stadium_01': ('Estadio al atardecer', 'estadio campo fútbol hdri', 'hdri'),
    'orlando_stadium': ('Estadio de día', 'estadio campo fútbol hdri', 'hdri'),
}
ACG_NUEVOS = {
    'Wallpaper001A': ('Papel pintado 001 A', 'papel pintado pared'), 'Wallpaper001B': ('Papel pintado 001 B', 'papel pintado pared'),
    'Wallpaper001C': ('Papel pintado 001 C', 'papel pintado pared'), 'Wallpaper002A': ('Papel pintado 002 A', 'papel pintado pared'),
    'WoodFloor034': ('Parqué en espiga 034', 'parqué espiga suelo madera'), 'PavingStones114': ('Adoquines 114', 'adoquín losas camino pavimento'),
    'PaintedPlaster017': ('Yeso pintado 017', 'pared yeso pintado ocre'), 'Plaster001': ('Yeso 001', 'pared yeso revoco'),
    'Ground054': ('Arena 054', 'arena suelo arenero'), 'Ground111': ('Escombro y grava 111', 'escombros grava cascotes suelo'),
    'Metal032': ('Metal 032', 'metal acero chapa industrial'),
}
QUATERNIUS = {
    'quaternius-ultimate-home-interior': ('Ultimate Home Interior: interiores', 'https://quaternius.com/packs/ultimatehomeinterior.html',
                                          'interior mueble cajonera alfombra puerta cortina sofá cama librero lámpara', 'FBX'),
    'quaternius-ultimate-furniture': ('Ultimate Furniture: muebles', 'https://quaternius.com/packs/ultimatefurniture.html',
                                      'mueble silla de oficina escritorio sofá cama armario mesa', 'FBX'),
    'quaternius-ultimate-crops': ('Ultimate Crops: cultivos', 'https://quaternius.com/packs/ultimatecrops.html',
                                  'cultivo trigo maíz campo planta verdura fruta', 'FBX'),
}
# (pack, fila) -> ids candidatos nuevos
MAPA = {
    ('low-poly', 'A08'): ['kenney-furniture-kit'],
    ('low-poly', 'A13'): ['ph-drawer_cabinet', 'quaternius-ultimate-home-interior'],
    ('low-poly', 'A27'): ['ph-exterior_aircon_unit'],
    ('low-poly', 'A38'): ['ph-carved_wooden_elephant'],
    ('low-poly', 'A42'): ['acg-Wallpaper001A', 'acg-Wallpaper001B'],
    ('low-poly', 'A43'): ['acg-Wallpaper001B', 'acg-Wallpaper002A'],
    ('low-poly', 'A44'): ['acg-Wallpaper001C', 'acg-Wallpaper002A'],
    ('low-poly', 'A46'): ['ph-herringbone_parquet', 'acg-WoodFloor034'],
    ('low-poly', 'A48'): ['ph-checkered_pavement_tiles', 'acg-PavingStones114'],
    ('low-poly', 'A54'): ['acg-Ground111'],
    ('low-poly', 'A55'): ['mpfb-system-assets', 'mh-base'],
    ('roblox', '9'): ['ph-classic_laptop'],
    ('roblox', '12'): ['quaternius-ultimate-home-interior'],
    ('roblox', '13'): ['ph-herringbone_parquet', 'acg-WoodFloor034'],
    ('roblox', '14'): ['acg-PaintedPlaster017', 'acg-Plaster001'],
    ('roblox', '15'): ['kenney-city-kit-suburban'],
    ('roblox', '20'): ['ph-ClassicConsole_01'],
    ('cartoon', 'A4'): ['quaternius-ultimate-crops'],
    ('cartoon', 'A13'): ['ph-modular_chainlink_fence'],
    ('cartoon', 'A26'): ['ph-wooden_ladder'],
    ('cartoon', 'A29'): ['kenney-city-kit-commercial'],
    ('3d-documental', 'A01'): ['ph-dining_table'],
    ('3d-documental', 'A04'): ['ph-vintage_cabinet_01', 'ph-GothicCabinet_01'],
    ('3d-documental', 'A11'): ['ph-dining_chair_02', 'ph-GreenChair_01'],
    ('3d-documental', 'A12'): ['ph-vintage_wooden_drawer_01'],
    ('3d-documental', 'A13'): ['ph-ceramic_vase_01'],
    ('3d-documental', 'A18'): ['ph-Rockingchair_01'],
    ('3d-documental', 'A24'): ['ph-GothicCommode_01', 'ph-painted_wooden_cabinet_02'],
    ('3d-documental', 'A29'): ['ph-SchoolDesk_01', 'ph-SchoolChair_01'],
    ('3d-documental', 'A30'): ['ph-standing_chalkboard_01'],
    ('3d-documental', 'A33'): ['ph-desk_lamp_arm_01'],
    ('3d-documental', 'A34'): ['ph-classic_laptop', 'ph-television_02'],
    ('3d-documental', 'A35'): ['quaternius-ultimate-furniture'],
    ('3d-documental', 'A36'): ['ph-painted_wooden_bench'],
    ('3d-documental', 'A38'): ['ph-Rockingchair_01'],
    ('3d-documental', 'A42'): ['acg-Ground054'],
    ('3d-documental', 'A44'): ['acg-PavingStones114'],
    ('miniatura', 'R1'): ['mh-base'], ('miniatura', 'R4'): ['mh-base'], ('miniatura', 'R5'): ['mh-base'],
    ('miniatura', 'R7'): ['ph-service_pistol'], ('miniatura', 'R9'): ['mh-base'], ('miniatura', 'R11'): ['mh-base'],
    ('miniatura', 'R12'): ['mh-base'],
    ('3d-animado', '3'): ['ph-stadium_01', 'ph-orlando_stadium'],
    ('informacional-corte', '3'): ['ph-wooden_bowl_01', 'ph-brass_pan_01'],
    ('informacional-corte', '7'): ['ph-modular_airduct_circular_01', 'acg-Metal032'],
    ('informacional-corte', '13'): ['mh-base', 'mpfb-system-assets'],
    ('informacional-corte', '15'): ['mh-base', 'mpfb-system-assets'],
}
# Filas que se resuelven con el kit propio / shader / geometría: no hay nada que descargar.
PROCEDURALES = {
    'low-poly': ['A12', 'A15', 'A16', 'A17', 'A18', 'A35', 'A39', 'A41', 'A53'],
    'roblox': ['11', '24'],
    'cartoon': ['A9', 'A31', 'A32', 'A33', 'A34', 'A35', 'A36', 'A37', 'A38', 'A39'],
    '3d-documental': ['A50', 'A51'],
    'miniatura': ['R3', 'R14'],
    '3d-animado': ['5', '8', '11'],
    'informacional-corte': ['9', '11', '14'],
}
NOTA_PROC = ('Procedural: se resuelve con el kit propio, shader o geometría simple; no hay descarga. '
             'No se sustituye por un asset ajeno.')
NOTA_SIN = ('Sin candidato CC0 verificable sin cuenta en Poly Haven, Kenney, Quaternius, ambientCG ni NASA '
            '(revisado 19-dic-2026). Opciones: modelado propio o reusar otra fila.')


def api(url):
    with urlopen(Request(url, headers=UA), timeout=60) as response:
        return json.load(response)


def main():
    cat = json.loads(CATALOGO.read_text(encoding='utf-8'))
    lic = json.loads(FICHAS.read_text(encoding='utf-8'))
    por_id = {a['id']: a for a in cat['assets']}
    ph = {t: api('https://api.polyhaven.com/assets?t=' + t) for t in ('models', 'textures', 'hdris')}

    def base(id_, nombre, etiquetas, categoria, fuente, url, descarga, autor, licencia_url, licencia='CC0-1.0', extra=None):
        asset = {'id': id_, 'nombre': nombre, 'etiquetas': list(dict.fromkeys(etiquetas.split() + ['coleccion' if categoria == 'coleccion' else categoria])),
                 'categoria': categoria, 'fuente': fuente, 'url': url, 'licencia': licencia,
                 'ficha_licencia': 'recursos/licencias.d/W03.json#assets/' + id_,
                 'escala': {'modo': 'dimension_maxima', 'objetivo_m': 1.0, 'medida_real_verificada': False},
                 'pivote': 'base_centro', 'descarga': descarga, 'tamano_bytes': None, 'sha256': None,
                 'verificacion': {'fecha': FECHA, 'alcance': 'existencia y licencia en fuente oficial; binario pendiente',
                                  'evidencia_url': url, 'descarga_real': False, 'visual_blender': False},
                 'packs': [], **(extra or {})}
        cat['assets'].append(asset)
        por_id[id_] = asset
        lic['assets'][id_] = {'id': id_, 'fuente': fuente, 'url': url, 'licencia': licencia, 'licencia_url': licencia_url,
                              'autor': autor, 'atribucion': f'{nombre} — {autor}. {url}. {licencia}.',
                              'verificada_en': FECHA, 'evidencia_url': url, 'compartir_igual': ''}

    for key, (nombre, tags, categoria) in PH_NUEVOS.items():
        if 'ph-' + key in por_id:
            continue
        tipo = {'modelo': 'models', 'textura': 'textures', 'hdri': 'hdris'}[categoria]
        meta = ph[tipo].get(key)
        if not meta:
            raise SystemExit('Poly Haven ya no ofrece ' + key)
        base('ph-' + key, nombre, 'modelo utilería ' + tags if categoria == 'modelo' else tags, categoria, 'Poly Haven',
             'https://polyhaven.com/a/' + key, {'tipo': 'polyhaven', 'id': key},
             ', '.join(meta.get('authors', {})) or 'Poly Haven', 'https://polyhaven.com/license',
             extra={'evidencia_api': f'https://api.polyhaven.com/assets?t={tipo}'})
    for key, (nombre, tags) in ACG_NUEVOS.items():
        if 'acg-' + key in por_id:
            continue
        found = api(f'https://ambientcg.com/api/v2/full_json?id={key}').get('foundAssets', [])
        if not found:
            raise SystemExit('ambientCG ya no ofrece ' + key)
        base('acg-' + key, nombre, tags + ' textura PBR', 'textura', 'ambientCG', 'https://ambientcg.com/view?id=' + key,
             {'tipo': 'ambientcg', 'id': key}, 'Lennart Demes / ambientCG', 'https://docs.ambientcg.com/license/')
    for key, (nombre, url, tags, formato) in QUATERNIUS.items():
        if key in por_id:
            continue
        base(key, nombre, tags + ' colección estilizado low-poly', 'coleccion', 'Quaternius', url,
             {'tipo': 'quaternius_drive', 'url': url, 'formato': formato}, 'Quaternius', url,
             extra={'nota': 'CC0 declarado en la página del pack y en su License.txt. Elegir miembro tras descargar.'})

    cambios = 0
    for (pack, fila), ids in MAPA.items():
        row = next(r for r in cat['packs'][pack] if r['fila'] == fila)
        nuevos = [i for i in ids if i not in row['candidatos']]
        for i in nuevos:
            if i not in por_id:
                raise SystemExit('Candidato inexistente: ' + i)
            if pack not in por_id[i]['packs']:
                por_id[i]['packs'].append(pack)
        if nuevos or row['estado'] != 'candidato':
            row['candidatos'] += nuevos
            row['estado'] = 'candidato'
            row['nota'] = NOTA_PARCIAL
            cambios += 1
    for pack, filas in PROCEDURALES.items():
        for fila in filas:
            row = next(r for r in cat['packs'][pack] if r['fila'] == fila)
            if not row['candidatos']:
                row['estado'], row['nota'] = 'procedural', NOTA_PROC
    for rows in cat['packs'].values():
        for row in rows:
            if not row['candidatos'] and row['estado'] == 'no encontrado':
                row['nota'] = NOTA_SIN
    for asset in cat['assets']:
        asset['packs'] = [p for p in cat['packs'] if p in asset['packs']]
    CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    FICHAS.write_text(json.dumps(lic, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    total = sum(len(r) for r in cat['packs'].values())
    con = sum(1 for r in cat['packs'].values() for x in r if x['candidatos'])
    proc = sum(1 for r in cat['packs'].values() for x in r if x['estado'] == 'procedural')
    print(f'filas {total}; con candidato {con}; procedurales {proc}; sin candidato {total - con - proc}; filas tocadas {cambios}; assets {len(cat["assets"])}')


if __name__ == '__main__':
    sys.exit(main())
