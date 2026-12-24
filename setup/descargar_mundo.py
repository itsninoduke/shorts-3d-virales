#!/usr/bin/env python3
"""Baja los assets reales (CC0, Poly Haven) del modo premium de roblox: modelos, texturas PBR y cielos HDRI.

Uso:  python3 setup/descargar_mundo.py [--destino DIR] [--dry-run]
Van a DIR (o $ASSETS_3D_CACHE/mundo, o recursos/assets-3d/cache/mundo); lo que ya está no se vuelve a bajar.
Todo Poly Haven es CC0 1.0 (https://polyhaven.com/license): no pide atribución y se puede usar en video monetizado."""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
API = 'https://api.polyhaven.com/files/'
MODELOS = ('jacaranda_tree', 'street_lamp_01', 'wooden_barrels_01', 'wooden_crate_01', 'painted_wooden_bench',
           'wooden_bucket_01', 'Lantern_01', 'boulder_01', 'shrub_02', 'flower_gazania', 'wooden_picnic_table',
           'tree_stump_01')
TEXTURAS = ('brick_wall_001', 'clay_roof_tiles_02', 'grey_roof_tiles', 'painted_plaster_wall', 'brown_planks_05',
            'cobblestone_floor_04', 'leafy_grass', 'bark_brown_02')
CIELOS = {'dia': 'kloofendal_48d_partly_cloudy_puresky', 'atardecer': 'qwantani_sunset_puresky',
          'noche': 'qwantani_night_puresky'}
MAPAS = (('Diffuse', 'diff'), ('nor_gl', 'nor'), ('Rough', 'rough'))


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def destino_por_defecto():
    base = os.environ.get('ASSETS_3D_CACHE') or ROOT / 'recursos/assets-3d/cache'
    return Path(base) / 'mundo'


def _leer(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'canal-faceless'})
    with urllib.request.urlopen(req, timeout=180, context=_tls()) as r:
        return r.read()


def _guardar(url, ruta):
    ruta = Path(ruta)
    if ruta.is_file() and ruta.stat().st_size:
        return 0
    ruta.parent.mkdir(parents=True, exist_ok=True)
    datos = _leer(url)
    tmp = ruta.with_suffix(ruta.suffix + '.parte')
    tmp.write_bytes(datos)
    tmp.replace(ruta)
    return len(datos)


def pedidos():
    return [('modelo', m) for m in MODELOS] + [('textura', t) for t in TEXTURAS] + [('cielo', c) for c in CIELOS.values()]


def bajar(tipo, ident, destino):
    info = json.loads(_leer(API + ident))
    n = 0
    if tipo == 'modelo':
        b = info['blend']['1k']['blend']
        carpeta = destino / 'modelos' / ident
        n += _guardar(b['url'], carpeta / f'{ident}.blend')
        for rel, f in b.get('include', {}).items():
            if '..' in Path(rel).parts or Path(rel).is_absolute():
                raise ValueError('Ruta insegura en ' + ident)
            n += _guardar(f['url'], carpeta / rel)
    elif tipo == 'textura':
        for clave, corto in MAPAS:
            if clave in info:
                n += _guardar(info[clave]['1k']['jpg']['url'], destino / 'texturas' / f'{ident}_{corto}.jpg')
    else:
        n += _guardar(info['hdri']['2k']['hdr']['url'], destino / 'cielos' / f'{ident}.hdr')
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--destino', type=Path)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    destino = a.destino or destino_por_defecto()
    if a.dry_run:
        for tipo, ident in pedidos():
            print(tipo, ident, 'https://polyhaven.com/a/' + ident, 'CC0-1.0')
        return 0
    fallos = []
    for tipo, ident in pedidos():
        try:
            n = bajar(tipo, ident, destino)
            print(f'OK {tipo} {ident} {n / 1e6:.1f} MB nuevos')
        except (OSError, ValueError, KeyError) as exc:
            fallos.append(ident)
            print(f'FALLA {tipo} {ident}: {exc}', file=sys.stderr)
    print(f'{len(pedidos()) - len(fallos)}/{len(pedidos())} assets en {destino}')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
