#!/usr/bin/env python3
"""Importa assets W03 verificados. Importable sin bpy para pruebas de sintaxis.

Blender: --background --factory-startup --disable-autoexec --python
blender/importar_asset.py -- --id ph-sofa_02 --tamano 2.2
"""
import argparse
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from pipeline.assets import obtener, ruta, cache_dir
from pipeline.qa_licencias import contained, escanear


def transformacion_limites(minimo, maximo, tamano_m, pivote='base_centro'):
    """Escala uniforme y desplazamiento: conserva proporciones y piezas ensambladas."""
    if len(minimo) != 3 or len(maximo) != 3:
        raise ValueError('Límites 3D requeridos')
    if not all(math.isfinite(v) for v in (*minimo, *maximo, tamano_m)) or tamano_m <= 0:
        raise ValueError('Dimensiones y tamaño deben ser finitos y positivos')
    dimensions = [b-a for a,b in zip(minimo,maximo)]
    if any(d < 0 for d in dimensions) or max(dimensions) <= 1e-9:
        raise ValueError('Modelo vacío o límites inválidos')
    if pivote not in ('base_centro', 'centro', 'origen'):
        raise ValueError('Pivote desconocido')
    scale = tamano_m / max(dimensions)
    pivot = [(a+b)/2 for a,b in zip(minimo,maximo)]
    if pivote == 'base_centro':
        pivot[2] = minimo[2]
    if pivote == 'origen':
        pivot = [0,0,0]
    return scale, tuple(-v*scale for v in pivot)


def _bpy():
    try:
        import bpy
        return bpy
    except ImportError:
        raise RuntimeError('La importación visual requiere Blender; el catálogo funciona con Python normal') from None


def material_pbr(folder, nombre):
    bpy = _bpy()
    images = sorted(p for p in Path(folder).rglob('*') if p.suffix.lower() in ('.png','.jpg','.jpeg','.exr','.tif','.tiff'))
    definitions = [('Base Color', ('_diff_', '_color.', '_color_', 'tierra_dia'), True),
                   ('Roughness', ('_rough_', '_roughness.'), False),
                   ('Metallic', ('_metal_', '_metalness.'), False),
                   ('Normal', ('_nor_gl_', '_normalgl.'), False)]
    material = bpy.data.materials.new(nombre)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    color_found = False
    for socket, markers, color in definitions:
        choices = [p for p in images if any(m in p.name.lower() for m in markers)]
        if not choices:
            continue
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str(choices[0]), check_existing=True)
        tex.image.colorspace_settings.name = 'sRGB' if color else 'Non-Color'
        if socket == 'Normal':
            normal = nodes.new('ShaderNodeNormalMap')
            links.new(tex.outputs['Color'], normal.inputs['Color'])
            links.new(normal.outputs['Normal'], bsdf.inputs['Normal'])
        else:
            links.new(tex.outputs['Color'], bsdf.inputs[socket])
        color_found |= color
    if not color_found and len(images) == 1:
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str(images[0]), check_existing=True)
        tex.image.colorspace_settings.name = 'Linear Rec.709' if images[0].suffix.lower() == '.exr' else 'sRGB'
        links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        color_found = True
    if not color_found:
        raise ValueError('No se encontró mapa de color; no se fabrica un material sustituto')
    return material


def normalizar_materiales(objects, folder):
    """Conserva los PBR originales; detecta imágenes perdidas y marca mapas de datos."""
    bpy = _bpy()
    materials = {slot.material for obj in objects for slot in obj.material_slots if slot.material}
    for mat in materials:
        if not mat.use_nodes:
            # Blender 4/5 mantiene diffuse_color como base al crear Principled.
            original = tuple(mat.diffuse_color)
            mat.use_nodes = True
            for node in mat.node_tree.nodes:
                if node.type == 'BSDF_PRINCIPLED':
                    node.inputs['Base Color'].default_value = original
        for node in mat.node_tree.nodes:
            if node.type != 'TEX_IMAGE':
                continue
            image = node.image
            if image is None:
                raise ValueError('Material con textura ausente: ' + mat.name)
            packed = image.packed_file or getattr(image, 'packed_files', None)
            if image.source == 'FILE' and not packed:
                image_path = Path(bpy.path.abspath(image.filepath, library=image.library)).resolve()
                if not image_path.is_relative_to(Path(folder).resolve()):
                    raise ValueError('Textura fuera del asset y su recibo: ' + image.name)
                if not image_path.is_file():
                    raise ValueError('Textura no encontrada: ' + image.name)
            name = image.name.lower()
            if any(x in name for x in ('_rough','_metal','_nor_gl','_normalgl','_ao','_disp','_arm')):
                image.colorspace_settings.name = 'Non-Color'
    return materials


def importar(identifier, *, tamano_m=None, pivote=None, cache=None, miembro=None,
             conservar_coordenadas=False, factor_escala=1.0):
    if not math.isfinite(factor_escala) or factor_escala <= 0:
        raise ValueError('Factor de escala inválido')
    if conservar_coordenadas and (tamano_m is not None or pivote is not None):
        raise ValueError('Conservar coordenadas usa factor_escala compartido, sin tamaño/pivote individuales')
    if not conservar_coordenadas and factor_escala != 1.0:
        raise ValueError('factor_escala requiere conservar_coordenadas')
    asset = obtener(identifier)
    main_path = ruta(identifier, cache=cache)  # Ficha, lista de archivos y SHA256 antes de bpy.
    folder = contained(cache_dir(cache), identifier)
    if asset.get('requiere_mpfb'):
        raise ValueError('Este paquete de datos se carga desde MPFB; no es un personaje terminado')
    if asset['categoria'] in ('coleccion', 'anatomia') and not miembro:
        raise ValueError('Colección: indica miembro con su ruta relativa; no se elige un modelo arbitrario')
    path = contained(folder, miembro) if miembro else main_path
    escanear(path)
    bpy = _bpy()
    bpy.context.preferences.filepaths.use_scripts_auto_execute = False
    if asset['categoria'] == 'hdri':
        world = bpy.data.worlds.new(identifier)
        world.use_nodes = True
        env = world.node_tree.nodes.new('ShaderNodeTexEnvironment')
        env.image = bpy.data.images.load(str(path), check_existing=True)
        world.node_tree.links.new(env.outputs['Color'], world.node_tree.nodes['Background'].inputs['Color'])
        bpy.context.scene.world = world
        return world
    if asset['categoria'] == 'textura':
        return material_pbr(folder, identifier)
    before = set(bpy.data.objects)
    before_images = set(bpy.data.images)
    suffix = path.suffix.lower()
    try:
        if suffix in ('.gltf', '.glb'):
            bpy.ops.import_scene.gltf(filepath=str(path))
        elif suffix == '.fbx':
            bpy.ops.import_scene.fbx(filepath=str(path))
        elif suffix == '.obj':
            bpy.ops.wm.obj_import(filepath=str(path))
        elif suffix == '.ply':
            bpy.ops.wm.ply_import(filepath=str(path))
        elif suffix == '.stl':
            bpy.ops.wm.stl_import(filepath=str(path))
        elif suffix == '.blend':
            with bpy.data.libraries.load(str(path), link=False) as (source, target):
                if source.texts:
                    raise ValueError('BLEND contiene bloques de texto; exporta glTF tras revisión aislada')
                target.objects = source.objects
            for obj in target.objects:
                if obj:
                    bpy.context.collection.objects.link(obj)
        else:
            raise ValueError('Formato de modelo no compatible: ' + suffix)
        objects = [o for o in bpy.data.objects if o not in before]
        if not objects:
            raise ValueError('No se importó ningún objeto')
        for obj in objects:
            for data in (obj, obj.data):
                animation = getattr(data, 'animation_data', None)
                if animation and animation.drivers:
                    raise ValueError('Asset con drivers: requiere exportación segura a glTF')
        # Resuelve las rutas relativas de BLEND respecto al archivo descargado.
        for image in set(bpy.data.images) - before_images:
            if image.filepath.startswith('//'):
                # Con un .blend abierto, el importador de glTF deja las rutas relativas a ESE .blend: se resuelven con Blender.
                real = Path(bpy.path.abspath(image.filepath)).resolve()
                if real.is_file() and real.is_relative_to(Path(folder).resolve()):
                    image.filepath = str(real)
                else:
                    image.filepath = str(contained(path.parent, image.filepath[2:]))
        normalizar_materiales(objects, folder)
        from mathutils import Matrix, Vector
        bpy.context.view_layer.update()
        points = [obj.matrix_world @ Vector(v) for obj in objects
                  if obj.type in ('MESH','CURVE','SURFACE','FONT','META') for v in obj.bound_box]
        if not points:
            raise ValueError('El asset no contiene geometría visible')
        low = [min(p[i] for p in points) for i in range(3)]
        high = [max(p[i] for p in points) for i in range(3)]
        size = asset['escala']['objetivo_m'] if tamano_m is None else tamano_m
        pivot = asset['pivote'] if pivote is None else pivote
        scale, offset = ((factor_escala, (0,0,0)) if conservar_coordenadas else
                         transformacion_limites(low, high, size, pivot))
        root = bpy.data.objects.new(identifier, None)
        bpy.context.collection.objects.link(root)
        # Solo las raíces: no se rompe la jerarquía ni se escala dos veces un hijo/rig.
        for obj in objects:
            if obj.parent not in objects:
                world_matrix = obj.matrix_world.copy()
                obj.parent = root
                obj.matrix_world = world_matrix
        root.matrix_world = Matrix.Translation(Vector(offset)) @ Matrix.Scale(scale, 4)
        root['asset_id'] = identifier
        root['licencia'] = asset['licencia']
        root['fuente'] = asset['url']
        root['dimension_maxima_m'] = max(b-a for a,b in zip(low,high))*scale
        root['coordenadas_conservadas'] = conservar_coordenadas
        return root
    except Exception:
        for obj in list(bpy.data.objects):
            if obj not in before:
                bpy.data.objects.remove(obj, do_unlink=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id', required=True)
    parser.add_argument('--tamano', type=float, help='Dimensión máxima en metros; por defecto normaliza a 1 m')
    parser.add_argument('--pivote', choices=('base_centro','centro','origen'))
    parser.add_argument('--miembro')
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--conservar-coordenadas', action='store_true', help='Anatomía: origen común, sin recentrar cada órgano')
    parser.add_argument('--factor-escala', type=float, default=1.0, help='Mismo factor para todos los órganos; exige --conservar-coordenadas')
    args = parser.parse_args(argv)
    result = importar(args.id,tamano_m=args.tamano,pivote=args.pivote,cache=args.cache,miembro=args.miembro,
                      conservar_coordenadas=args.conservar_coordenadas,factor_escala=args.factor_escala)
    print('IMPORTADO: ' + result.name)


if __name__ == '__main__':
    main(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
