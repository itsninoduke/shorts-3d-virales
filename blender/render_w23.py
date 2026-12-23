"""Render de escenas documentales W23 (stills o secuencias) con Cycles (OptiX en la caja GPU) o EEVEE.
blender -b -P render_w23.py -- ESCENA SALIDA_DIR [--w 1920] [--h 1080] [--spp 64] [--dur 4.4] [--fps 30]
        [--still U]            (un solo cuadro en la fracción U del plano; salida SALIDA_DIR/ESCENA.png)
        [--paso N]             (secuencia: 1 de cada N cuadros; por defecto todos)
        [--clay]               (muebles grises, figuras con su color semántico)
        [--eevee] [--motor-cpu]
Los GLB de humanos se buscan en HUMANOS_DIR o recursos/humanos-w23. Props de Poly Haven: POLYHAVEN_CACHE."""
import sys, os, argparse
from pathlib import Path
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here)); sys.path.insert(0, str(here.parent / 'pipeline'))
ap = argparse.ArgumentParser()
ap.add_argument('escena'); ap.add_argument('out')
ap.add_argument('--w', type=int, default=1920); ap.add_argument('--h', type=int, default=1080)
ap.add_argument('--spp', type=int, default=64); ap.add_argument('--dur', type=float, default=4.0); ap.add_argument('--fps', type=int, default=30)
ap.add_argument('--still', type=float, default=None); ap.add_argument('--paso', type=int, default=1)
ap.add_argument('--clay', action='store_true'); ap.add_argument('--eevee', action='store_true')
ap.add_argument('--exposicion', type=float, default=None); ap.add_argument('--vista', default=None)
ap.add_argument('--nombre', default=None); ap.add_argument('--desfase', type=int, default=0); ap.add_argument('--m', type=int, default=None); ap.add_argument('--base', type=int, default=None)
ap.add_argument('--desde', type=int, default=None); ap.add_argument('--hasta', type=int, default=None)
a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])
if a.clay:
    os.environ['DOC_CLAY'] = '1'
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
cam = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera')); bpy.context.scene.collection.objects.link(cam); bpy.context.scene.camera = cam
import kit_doc as K
n = max(2, int(round(a.dur * a.fps)))
K.iniciar({'start_frame': 1, 'end_frame': n, 'id': 1}, a.fps)
K.ajustes_doc((1920, 1080), a.fps, a.spp)
import escenas_doc as E
E.construir(a.escena)
s = bpy.context.scene
s.render.resolution_x, s.render.resolution_y = a.w, a.h
s.frame_start, s.frame_end = 1, n
if not a.eevee:
    s.render.engine = 'CYCLES'
    cy = s.cycles
    cy.samples = a.spp; cy.use_denoising = True
    try:
        cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 3; cy.transmission_bounces = 4
    cy.use_adaptive_sampling = True
    prefs = bpy.context.preferences.addons['cycles'].preferences
    dev = 'NONE'
    for t in ('OPTIX', 'CUDA', 'METAL'):
        try:
            prefs.compute_device_type = t; prefs.get_devices()
            if any(d.type == t for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == t or d.type == 'CPU' and False
                dev = t; break
        except Exception:
            continue
    cy.device = 'GPU' if dev != 'NONE' else 'CPU'
    print('CYCLES_DEVICE', dev, cy.device, flush=True)
g = E.GRADO.get(a.escena, ('Standard', 0.0))
s.view_settings.view_transform = a.vista or g[0]
s.view_settings.look = 'None'
s.view_settings.exposure = a.exposicion if a.exposicion is not None else g[1]
s.render.image_settings.file_format = 'PNG'
if K.FALTAN:
    print('FALTAN', K.FALTAN)
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
if a.still is not None:
    m = a.m or (n - a.desfase)
    s.frame_set(int(round(1 + a.desfase + a.still * (m - 1))))
    s.render.filepath = str(out / f'{a.nombre or a.escena}.png')
    bpy.ops.render.render(write_still=True)
    print('PLANO_OK', a.escena, flush=True)
else:
    f0, f1 = a.desde or 1 + a.desfase, a.hasta or (min(n, a.desfase + a.m) if a.m else n)
    for fr in range(f0, f1 + 1, a.paso):
        s.frame_set(fr)
        # --base N: cuadro global del plan (frame_NNNN.png, como pide el montaje); sin él, <escena>_NNNN.png
        s.render.filepath = str(out / (f'frame_{a.base + fr - a.desfase - 1:04d}.png' if a.base else f'{a.escena}_{fr:04d}.png'))
        bpy.ops.render.render(write_still=True)
    print('SECUENCIA_OK', a.escena, f0, f1, flush=True)
