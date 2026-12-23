#!/usr/bin/env python3
"""W03: resume la caché descargada en `descargas-verificadas.json` (versionado, sin binarios).

Por asset: bytes, nº de archivos, SHA256 del recibo y entrada. El detalle por archivo vive en
cada `asset.json` de la caché. Ejecutar tras `setup/descargar_assets.py` y `pipeline/qa_licencias.py`.
Uso: python3 recursos/assets-3d/sellar_manifiesto.py [--cache DIR]
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pipeline.assets import PACKS, cache_dir, cargar_catalogo
from pipeline.qa_licencias import sha256


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cache', type=Path)
    args = ap.parse_args(argv)
    catalogo, cache = cargar_catalogo(), cache_dir(args.cache)
    assets = {}
    for asset in catalogo['assets']:
        recibo = cache / asset['id'] / 'asset.json'
        if not recibo.is_file():
            continue
        data = json.loads(recibo.read_text(encoding='utf-8'))
        assets[asset['id']] = {'fuente': asset['fuente'], 'licencia': asset['licencia'], 'resolucion': data['resolucion'],
                               'archivos': len(data['archivos']), 'bytes': sum(x['bytes'] for x in data['archivos']),
                               'entrada': data['entrada'], 'sha256_recibo': sha256(recibo), 'packs': asset['packs']}
    packs = {}
    for pack in PACKS:
        ids = [i for i, a in assets.items() if pack in a['packs']]
        packs[pack] = {'assets': len(ids), 'bytes': sum(assets[i]['bytes'] for i in ids),
                       'archivos': sum(assets[i]['archivos'] for i in ids)}
    salida = {'version': 1, 'fecha': '2026-12-19', 'total_assets': len(assets),
              'total_bytes': sum(a['bytes'] for a in assets.values()), 'packs': packs, 'assets': assets}
    (ROOT / 'recursos/assets-3d/descargas-verificadas.json').write_text(
        json.dumps(salida, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f"{len(assets)} assets, {salida['total_bytes'] / 1e6:.0f} MB")


if __name__ == '__main__':
    sys.exit(main())
