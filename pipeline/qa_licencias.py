#!/usr/bin/env python3
"""Gate W03: ficha obligatoria, integridad y archivos de datos permitidos."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import stat
import struct
import sys
from urllib.parse import unquote, urlsplit
import zipfile
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
LICENSES = ROOT / 'recursos/licencias.d/W03.json'
ALLOWED_LICENSES = {'CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-2.1-JP', 'CC-BY-SA-3.0',
                    'CC-BY-SA-4.0', 'LicenseRef-NASA-Public-Domain', 'LicenseRef-US-Gov-Public-Domain'}
DATA_EXTENSIONS = {'.blend', '.obj', '.mtl', '.gltf', '.glb', '.bin', '.fbx', '.stl', '.ply',
                   '.png', '.jpg', '.jpeg', '.tga', '.tif', '.tiff', '.exr', '.hdr',
                   '.webp', '.bmp', '.svg', '.txt', '.md', '.pdf', '.json', '.license',
                   '.mhclo', '.mhmat', '.mhskel', '.mhpxy', '.target', '.mhm', '.bvh',
                   '.thumb', '.meta', '.csv', '.tsv'}
MAX_UNPACKED = 4 * 1024**3
MAX_MEMBERS = 30000


class LicenseError(ValueError):
    pass


def safe_relative(name):
    """Una ruta de datos, nunca absoluta ni con escapes, también en Windows."""
    if not isinstance(name, str) or not name or '\\' in name or ':' in name or '\x00' in name:
        raise LicenseError('Ruta de archivo no permitida')
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or name.startswith('/') or p == PurePosixPath('.'):
        raise LicenseError('Ruta fuera del asset')
    return p


def contained(root, name):
    root = Path(root).resolve()
    p = root.joinpath(*safe_relative(name).parts)
    # También rechazar enlaces que apuntan dentro: no son necesarios para assets.
    for candidate in (p, *p.parents):
        if candidate == root:
            break
        if candidate.is_symlink():
            raise LicenseError('Enlace simbólico no permitido')
    if not p.resolve().is_relative_to(root):
        raise LicenseError('Ruta fuera de la caché')
    return p


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def validar_ficha(asset, fichas=None):
    if fichas is None:
        fichas = json.loads(LICENSES.read_text(encoding='utf-8'))['assets']
    ficha = fichas.get(asset.get('id'))
    if not ficha or asset.get('licencia') not in ALLOWED_LICENSES:
        raise LicenseError('Asset sin ficha de licencia válida')
    for field in ('id', 'fuente', 'url', 'licencia'):
        if not asset.get(field) or ficha.get(field) != asset[field]:
            raise LicenseError('Ficha no corresponde al asset: ' + field)
    for field in ('autor', 'licencia_url', 'verificada_en', 'evidencia_url'):
        if not ficha.get(field):
            raise LicenseError('Ficha incompleta: ' + field)
    for field in ('url', 'licencia_url', 'evidencia_url'):
        parsed = urlsplit(ficha[field])
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            raise LicenseError('URL de ficha no válida')
    if ficha['licencia'] != 'CC0-1.0' and not ficha.get('atribucion'):
        raise LicenseError('Falta atribución obligatoria')
    if '-SA-' in ficha['licencia'] and not ficha.get('compartir_igual'):
        raise LicenseError('Falta obligación de compartir igual')
    return ficha


def check_extension(name):
    p = safe_relative(name)
    if p.suffix.lower() not in DATA_EXTENSIONS and p.name.lower() not in {
            'license', 'licence', 'copying', 'readme', 'authors', 'credits'}:
        raise LicenseError('Extensión no permitida: ' + p.suffix.lower())


def zip_members(archive, max_bytes=MAX_UNPACKED, omitir_no_datos=False):
    """Validar todo antes de extraer; nunca se usa extractall()."""
    members, seen, size = [], set(), 0
    for info in archive.infolist():
        p = safe_relative(info.filename.rstrip('/'))
        key = str(p).casefold()
        if key in seen:
            raise LicenseError('Ruta duplicada en ZIP')
        seen.add(key)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
            raise LicenseError('ZIP contiene enlaces o archivos especiales')
        if info.flag_bits & 1:
            raise LicenseError('ZIP cifrado no admitido')
        size += info.file_size
        if len(seen) > MAX_MEMBERS or size > max_bytes:
            raise LicenseError('ZIP excede los límites de extracción')
        if info.file_size > max(info.compress_size, 1) * 1000:
            raise LicenseError('Ratio de compresión excesivo')
        if not info.is_dir():
            try:
                check_extension(str(p))
            except LicenseError:
                if omitir_no_datos:
                    continue  # Se descarta al extraer; el gate sigue exigiendo solo datos.
                raise
            members.append(info)
    return members


def local_reference(folder, uri):
    if uri.startswith('data:'):
        if not re.match(r'^data:(image/|application/octet-stream|application/gltf-buffer)', uri):
            raise LicenseError('URI de datos no permitida')
        return
    parsed = urlsplit(uri)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise LicenseError('Referencia externa no permitida en modelo')
    p = contained(folder, unquote(uri))
    check_extension(p.name)
    if not p.is_file():
        raise LicenseError('Falta dependencia de modelo: ' + p.name)


def gltf_references(data, folder):
    for group in ('buffers', 'images'):
        for item in data.get(group, []):
            if 'uri' in item:
                local_reference(folder, item['uri'])


def glb_references(path):
    with path.open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise LicenseError('GLB truncado')
        magic, version, length = struct.unpack('<4sII', header)
        if magic != b'glTF' or version != 2 or length != path.stat().st_size:
            raise LicenseError('Cabecera GLB no válida')
        found_json = False
        while stream.tell() < length:
            chunk_header = stream.read(8)
            if len(chunk_header) != 8:
                raise LicenseError('Chunk GLB truncado')
            size, kind = struct.unpack('<I4s', chunk_header)
            if size % 4 or stream.tell() + size > length:
                raise LicenseError('Longitud de chunk GLB no válida')
            if kind == b'JSON':
                if found_json or size > 16*1024**2:
                    raise LicenseError('JSON GLB duplicado o excesivo')
                found_json = True
                gltf_references(json.loads(stream.read(size)), path.parent)
            else:
                stream.seek(size, 1)
        if not found_json:
            raise LicenseError('GLB sin JSON')


def mtl_reference(line):
    parts = shlex.split(line, comments=True)
    args = parts[1:]
    fixed = {'-blendu':1, '-blendv':1, '-boost':1, '-mm':2, '-texres':1,
             '-clamp':1, '-bm':1, '-imfchan':1, '-type':1, '-colorspace':1, '-cc':1}
    while args and args[0].startswith('-'):
        option = args.pop(0)
        if option in ('-o','-s','-t'):
            count = 0
            while args and count < 3:
                try:
                    float(args[0])
                except ValueError:
                    break
                args.pop(0)
                count += 1
            if not count:
                raise LicenseError('Opción MTL incompleta')
        elif option in fixed and len(args) > fixed[option]:
            del args[:fixed[option]]
        else:
            raise LicenseError('Opción MTL no reconocida')
    if not args:
        raise LicenseError('Textura MTL sin ruta')
    return ' '.join(args)


def escanear(path):
    path = Path(path)
    if path.is_symlink():
        raise LicenseError('Enlace simbólico no permitido')
    if path.is_dir():
        for item in sorted(path.rglob('*')):
            if item.is_symlink() or item.is_file():
                escanear(item)
        return
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as archive:
            zip_members(archive)
        return
    check_extension(path.name)
    suffix = path.suffix.lower()
    if suffix == '.gltf':
        data = json.loads(path.read_text(encoding='utf-8'))
        gltf_references(data, path.parent)
    if suffix == '.glb':
        glb_references(path)
    if suffix == '.mtl':
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            line = line.strip()
            command = line.split(None, 1)[0].lower() if line else ''
            if command.startswith('map_') or command in ('bump','disp','decal','refl'):
                local_reference(path.parent, mtl_reference(line))
    if suffix == '.obj':
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            parts = line.split(None, 1)
            if parts and parts[0].lower() in ('csh','call'):
                raise LicenseError('Comando activo o inclusión no permitida en OBJ')
            if parts and parts[0].lower() == 'mtllib':
                if len(parts) != 2:
                    raise LicenseError('OBJ sin ruta de material')
                for name in shlex.split(parts[1], comments=True):
                    local_reference(path.parent, name)
    if suffix == '.svg' and re.search(rb'<script|onload\s*=|javascript:', path.read_bytes(), re.I):
        raise LicenseError('SVG contiene código activo')
    if suffix == '.blend':
        with path.open('rb') as stream:
            if stream.read(7) != b'BLENDER':
                raise LicenseError('BLEND comprimido/no reconocible: revisa y exporta GLB en Blender aislado')
            stream.seek(0)
            tail = b''
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                data = tail + chunk
                if any(marker in data for marker in (b'bpy.app.handlers', b'os.system(', b'subprocess.',
                                                      b'__import__(', b'exec(', b'eval(')):
                    raise LicenseError('BLEND contiene indicios de scripts; revisión manual requerida')
                tail = data[-64:]


def verificar_formato(path):
    """Cabecera/estructura mínima por formato: el archivo abre, no solo existe."""
    path = Path(path)
    suffix = path.suffix.lower()
    size = path.stat().st_size
    with path.open('rb') as stream:
        head = stream.read(64)
    if size == 0:
        raise LicenseError('Archivo vacío: ' + path.name)
    if suffix == '.glb':
        magic, version, length = struct.unpack('<4sII', head[:12])
        if magic != b'glTF' or version != 2 or length != size:
            raise LicenseError('GLB inválido: ' + path.name)
    elif suffix == '.gltf':
        if 'asset' not in json.loads(path.read_text(encoding='utf-8')):
            raise LicenseError('glTF sin bloque asset: ' + path.name)
    elif suffix == '.fbx':
        if not (head.startswith(b'Kaydara FBX Binary') or head.lstrip().startswith(b';')):
            raise LicenseError('FBX inválido: ' + path.name)
    elif suffix == '.obj':
        text = path.read_text(encoding='utf-8', errors='replace')
        if not re.search(r'^v\s', text, re.M) or not re.search(r'^f\s', text, re.M):
            raise LicenseError('OBJ sin vértices/caras: ' + path.name)
    elif suffix == '.blend':
        if not head.startswith(b'BLENDER'):
            raise LicenseError('BLEND inválido: ' + path.name)
    elif suffix == '.png':
        if not head.startswith(b'\x89PNG\r\n\x1a\n'):
            raise LicenseError('PNG inválido: ' + path.name)
    elif suffix in ('.jpg', '.jpeg'):
        if not head.startswith(b'\xff\xd8\xff'):
            raise LicenseError('JPG inválido: ' + path.name)
    elif suffix == '.exr':
        if not head.startswith(b'\x76\x2f\x31\x01'):
            raise LicenseError('EXR inválido: ' + path.name)
    elif suffix == '.hdr':
        if not (head.startswith(b'#?RADIANCE') or head.startswith(b'#?RGBE')):
            raise LicenseError('HDR inválido: ' + path.name)
    elif suffix in ('.tif', '.tiff'):
        if head[:4] not in (b'II*\x00', b'MM\x00*'):
            raise LicenseError('TIFF inválido: ' + path.name)
    elif suffix == '.zip':
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise LicenseError('ZIP corrupto: ' + path.name)


def verificar_instalacion(folder):
    """Aplica verificar_formato a cada archivo del recibo; devuelve cuántos abrió."""
    folder = Path(folder)
    count = 0
    for p in sorted(folder.rglob('*')):
        if p.is_file() and p.name != 'asset.json':
            verificar_formato(p)
            count += 1
    return count


def validar_instalado(asset, folder, fichas=None):
    validar_ficha(asset, fichas)
    folder = Path(folder)
    receipt = json.loads(contained(folder, 'asset.json').read_text(encoding='utf-8'))
    if receipt.get('id') != asset['id'] or receipt.get('licencia') != asset['licencia']:
        raise LicenseError('Recibo no corresponde a la ficha')
    files = receipt.get('archivos', [])
    if not files:
        raise LicenseError('Recibo sin archivos')
    names = set()
    for item in files:
        name = item['ruta']
        if name in names or name == 'asset.json':
            raise LicenseError('Recibo con rutas duplicadas/reservadas')
        names.add(name)
        p = contained(folder, name)
        if not p.is_file() or p.stat().st_size != item['bytes'] or sha256(p) != item['sha256']:
            raise LicenseError('Integridad incorrecta: ' + name)
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}
    if actual != names | {'asset.json'}:
        raise LicenseError('Archivos fuera del recibo')
    escanear(folder)
    if receipt.get('entrada') not in names:
        raise LicenseError('Entrada ausente del recibo')
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogo', type=Path, default=ROOT / 'recursos/assets-3d/catalogo.json')
    parser.add_argument('--fichas', type=Path, default=LICENSES)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--id')
    parser.add_argument('--formatos', action='store_true',
                        help='Con --cache: además abre cada archivo (cabecera glTF/GLB/FBX/OBJ/PNG/JPG/EXR/HDR/ZIP)')
    args = parser.parse_args(argv)
    try:
        catalog = json.loads(args.catalogo.read_text(encoding='utf-8'))
        fichas = json.loads(args.fichas.read_text(encoding='utf-8'))['assets']
        entries = [a for a in catalog['assets'] if not args.id or a['id'] == args.id]
        if not entries:
            raise LicenseError('No se encontró el asset')
        installed = files_opened = 0
        for asset in entries:
            validar_ficha(asset, fichas)
            if args.cache:
                folder = contained(args.cache, asset['id'])
                if not folder.exists():
                    continue  # Catálogo ≠ caché: solo se exige lo que está descargado.
                validar_instalado(asset, folder, fichas)
                installed += 1
                if args.formatos:
                    files_opened += verificar_instalacion(folder)
        if args.cache and not installed:
            raise LicenseError('La caché no contiene ninguna instalación')
        extra = f'; {installed} instalaciones' + (f', {files_opened} archivos abiertos' if args.formatos else '') if args.cache else ' (sin validar descargas)'
        print(f'PASA: {len(entries)} fichas{extra}')
        return 0
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        print('FALLA: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
