#!/usr/bin/env python3
"""Búsqueda local en español; reutiliza assets solo con ficha e integridad válidas."""
import argparse
import json
import os
from pathlib import Path
import re
import unicodedata

try:
    from .qa_licencias import ROOT, LicenseError, contained, validar_ficha, validar_instalado
except ImportError:
    from qa_licencias import ROOT, LicenseError, contained, validar_ficha, validar_instalado
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CATALOGO = ROOT / 'recursos/assets-3d/catalogo.json'
PACKS = ('low-poly', 'roblox', 'cartoon', '3d-documental', 'miniatura', '3d-animado', 'informacional-corte')
STOP = set('a al de del el en la las lo los o u un una unos unas y con para por sobre que se su sus es mismo propia propio simple todos planos plano version tipo estilo modelo modelos objeto objetos utileria decoracion'.split())
MODIFIERS = set('rojo roja azul verde blanco blanca negro negra amarillo amarilla gris grande pequeno pequena largo larga alto alta bajo baja realista realistas real detallado detallada madera metal plastico oscuro oscura claro clara naranja marron dorado dorada transparente denso densa'.split())
SYNONYMS = {'sillon':'butaca', 'sillones':'butaca', 'armchair':'butaca', 'sofa':'sofa',
            'shelves':'estanteria', 'librero':'estanteria', 'estante':'estanteria', 'bookcase':'estanteria',
            'car':'coche', 'auto':'coche', 'automovil':'coche', 'vehiculo':'coche',
            'hierba':'cesped', 'grass':'cesped', 'parque':'parque', 'hdri':'hdri',
            'parquét':'parquet', 'televisor':'television', 'tv':'television', 'ordenador':'computadora',
            'tarta':'pastel', 'cuerpo':'humano', 'personaje':'humano', 'persona':'humano'}


def normalizar(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(text).lower()) if not unicodedata.combining(c))


def tokens(text):
    result = set()
    for word in re.findall(r'[a-z0-9]+', normalizar(text)):
        if word in STOP or word.isdigit() or len(word) < 3:
            continue
        if word.endswith('es') and len(word) > 5:
            word = word[:-2] if word[-3] not in 'aeiou' else word[:-1]
        elif word.endswith('s') and len(word) > 4:
            word = word[:-1]
        result.add(SYNONYMS.get(word, word))
    return result


def cargar_catalogo(path=CATALOGO):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    ids = [a['id'] for a in data['assets']]
    if len(ids) != len(set(ids)):
        raise ValueError('IDs duplicados en catálogo')
    return data


def cache_dir(cache=None):
    # En caja: --cache /workspace/assets-3d o ASSETS_3D_CACHE=/workspace/assets-3d.
    return Path(cache or os.environ.get('ASSETS_3D_CACHE') or ROOT / 'recursos/assets-3d/cache')


def obtener(identifier, catalogo=None):
    data = catalogo if catalogo is not None else cargar_catalogo()
    for asset in data['assets']:
        if asset['id'] == identifier:
            return asset
    raise KeyError('Asset desconocido: ' + identifier)


def buscar(consulta, *, pack=None, categoria=None, limite=8, catalogo=None, fichas=None):
    """Devuelve candidatos; [] significa «no encontrado», nunca un sustituto generado."""
    if pack is not None and pack not in PACKS:
        raise ValueError('Pack desconocido')
    query = tokens(consulta)
    meaningful = query - tokens(' '.join(MODIFIERS))
    if not meaningful or limite <= 0:
        return []
    data = catalogo if catalogo is not None else cargar_catalogo()
    exact = []
    # Las listas 4b tienen correspondencias curadas y huecos explícitos.
    for p, rows in data.get('packs', {}).items():
        if pack and p != pack:
            continue
        for row in rows:
            if normalizar(row['consulta']) == normalizar(consulta):
                exact.append(row['candidatos'])
    allowed = {i for group in exact for i in group} if exact else None
    ranked = []
    for asset in data['assets']:
        if pack and pack not in asset.get('packs', []):
            continue
        if categoria and asset['categoria'] != categoria:
            continue
        if allowed is not None and asset['id'] not in allowed:
            continue
        try:
            validar_ficha(asset, fichas)
        except LicenseError:
            continue
        labels = tokens(' '.join(asset['etiquetas']) + ' ' + asset['nombre'])
        overlap = meaningful & labels
        if allowed is None and not overlap:
            continue
        score = len(overlap) * 10 + len(query & labels)
        ranked.append((score, asset['id'], asset))
    return [dict(a, coincidencia=score, ajuste_visual='pendiente')
            for score, _, a in sorted(ranked, key=lambda row: (-row[0], row[1]))[:limite]]


def ruta(identifier, *, cache=None, catalogo=None, fichas=None):
    asset = obtener(identifier, catalogo)
    folder = contained(cache_dir(cache), identifier)
    if not (folder / 'asset.json').is_file():
        validar_ficha(asset, fichas)
        raise FileNotFoundError(f'Asset no descargado: {identifier}. Usa setup/descargar_assets.py --id {identifier}')
    receipt = validar_instalado(asset, folder, fichas)
    return contained(folder, receipt['entrada'])


def leer_lista_4b(pack, root=ROOT):
    """Herramienta interna de desarrollo: lee una carpeta que no viaja en el zip del skill."""
    if pack not in PACKS:
        raise ValueError('Pack desconocido')
    path = Path(root) / '_calco_ref/calcos' / pack / 'PLAN-CALCO.md'
    text = path.read_text(encoding='utf-8')
    match = re.search(r'^## 4b\.[^\n]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if not match:
        raise ValueError('No hay lista 4b: ' + pack)
    rows = []
    offset = text[:match.start(1)].count('\n') + 1
    for n, line in enumerate(match[1].splitlines(), offset):
        if not line.startswith('|'):
            continue
        cells = [v.strip() for v in line.strip('|').split('|')]
        if cells[0].lower() in ('#', 'asset') or set(cells[0]) <= set('-: '):
            continue
        numbered = bool(re.fullmatch(r'(?:[AR])?\d+[a-z]?', cells[0]))
        rows.append({'fila': cells[0] if numbered else str(len(rows) + 1),
                     'consulta': cells[1] if numbered else cells[0],
                     'fuente_plan': path.relative_to(root).as_posix(), 'linea': n,
                     'nota_plan': cells[-1]})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('consulta', nargs='?')
    parser.add_argument('--pack', choices=PACKS)
    parser.add_argument('--cobertura', action='store_true')
    args = parser.parse_args(argv)
    if args.cobertura:
        data = cargar_catalogo()
        result = {p: data['packs'][p] for p in ([args.pack] if args.pack else PACKS)}
    else:
        result = buscar(args.consulta or '', pack=args.pack) or {'estado': 'no encontrado'}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
