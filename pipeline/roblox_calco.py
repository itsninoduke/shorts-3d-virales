#!/usr/bin/env python3
"""Prepara un short Roblox PRO (W21) a partir de un plan de calco ya importado (`studio.py calco importar`).

  python3 pipeline/roblox_calco.py preparar <slug>

Escribe assets/roblox (ropa 585x559 y atlas de 28 caras), mete la `spec` de cada plano en shots.json, genera escenas.py,
el marcador roblox_pro y assets_ids.txt (lo que la caja GPU descarga con licencia antes de renderizar).
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roblox_escena as ES  # noqa: E402
import roblox_faces as RF   # noqa: E402
import roblox_ropa as RR    # noqa: E402

ESCENAS = '''"""Generado por roblox_calco.py: cada plano lo resuelve kit_roblox_pro.plano con la spec de shots.json."""


def plano(kit, shot):
    kit.plano(kit, shot)


PLANOS = {i: plano for i in range(1, 80)}
'''
IDS_EXTRA = ['ph-herringbone_parquet', 'acg-PaintedPlaster017', 'ph-kloofendal_48d_partly_cloudy_puresky',
             'kenney-city-kit-suburban', 'kenney-nature-kit']


def pantalla_candado(out):
    """Pantalla rosa de bloqueo con candado (laptop retro de mamá)."""
    from PIL import Image, ImageDraw
    S = 512
    im = Image.new('RGB', (S, int(S * .69)), (255, 96, 160))
    d = ImageDraw.Draw(im)
    for r, c in ((200, (255, 120, 178)), (140, (255, 150, 196)), (80, (255, 175, 210))):
        d.ellipse((S / 2 - r, 175 - r, S / 2 + r, 175 + r), fill=c)
    d.arc((S / 2 - 40, 70, S / 2 + 40, 170), 180, 360, fill=(255, 255, 255), width=14)
    d.rounded_rectangle((S / 2 - 62, 140, S / 2 + 62, 240), 16, fill=(255, 255, 255))
    d.ellipse((S / 2 - 12, 172, S / 2 + 12, 196), fill=(220, 40, 110)); d.rectangle((S / 2 - 6, 190, S / 2 + 6, 220), fill=(220, 40, 110))
    d.rounded_rectangle((S / 2 - 90, 275, S / 2 + 90, 315), 20, fill=(255, 255, 255))
    d.ellipse((S / 2 + 50, 281, S / 2 + 84, 309), fill=(255, 96, 160))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.save(out)


def preparar(slug_dir):
    slug_dir = Path(slug_dir)
    plan = json.loads((slug_dir / 'plan.json').read_text(encoding='utf-8'))
    shots = json.loads((slug_dir / 'shots.json').read_text(encoding='utf-8'))
    specs = ES.specs_de_plan(plan)
    por_n = {s['n']: s for s in specs}
    barridos = {s['n'] for s in specs if s['camara']['barrido']}
    for sh in shots:
        n = int(sh['id'])
        sh['spec'] = por_n[n]
        sh['salida_a_seccion'] = (n + 1) in barridos
        sh['barrido'] = n in barridos
        sh['start_frame'] = round(float(sh['start_s']) * 30) + 1
        sh['end_frame'] = round(float(sh['end_s']) * 30)
        nfr = max(4, sh['end_frame'] - sh['start_frame'] + 1)
        sh['still_u'] = round(2.5 / nfr, 3) if sh['barrido'] else 0.6   # v3: los barridos se ven con su desenfoque de movimiento
    (slug_dir / 'shots.json').write_text(json.dumps(shots, ensure_ascii=False, indent=2), encoding='utf-8')
    assets = slug_dir / 'assets/roblox'
    for v in ('masculina', 'femenina', 'brillante'):
        RF.generar_atlas(v, assets / f'caras_{v}.png')
    (assets / 'caras.json').write_text(json.dumps(RF.metadatos(), ensure_ascii=False, indent=1), encoding='utf-8')
    pantalla_candado(assets / 'pantalla_candado.png')
    for n in RR.PRENDAS:
        RR.generar(n, assets / f'ropa_{n}.png')
    (slug_dir / 'escenas.py').write_text(ESCENAS, encoding='utf-8')
    (slug_dir / 'roblox_pro').write_text('W21\n', encoding='utf-8')
    ids = sorted({m[0] for m in ES.MUEBLES} | set(IDS_EXTRA))
    (slug_dir / 'assets_ids.txt').write_text('\n'.join(ids) + '\n', encoding='utf-8')
    return {'planos': len(shots), 'barridos': sorted(barridos), 'assets': len(ids)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cmd', choices=['preparar'])
    ap.add_argument('slug_dir', type=Path)
    a = ap.parse_args()
    print(json.dumps(preparar(a.slug_dir), ensure_ascii=False))


if __name__ == '__main__':
    main()
