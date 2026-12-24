#!/usr/bin/env python3
"""W03: catálogo y descargas con licencia. Solo biblioteca estándar, sin servicios de pago.

--pack roblox --dry-run             inventario local, sin red ni escrituras
--pack roblox --dry-run --search    resolver URLs/tamaños actuales, sin bajar binarios
--id ph-wall_clock --max-mb 50      descargar y sellar SHA256
--pack miniatura --search 'persona'   buscar candidatos en el catálogo local (Poly Haven, Kenney, Quaternius...)
"""
import argparse
from contextlib import contextmanager
from functools import lru_cache
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin, urlsplit, unquote
from urllib.request import Request, HTTPRedirectHandler, HTTPSHandler, build_opener
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from pipeline.assets import PACKS, cargar_catalogo, cache_dir, obtener, buscar
from pipeline.qa_licencias import (LicenseError, contained, safe_relative, validar_ficha,
                                  validar_instalado, escanear, sha256, zip_members)
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

USER_AGENT = 'MaquinaIA-LaFabrica-W03/1.0 (licensed asset library; Powered by Poly Haven)'
HOSTS = ('polyhaven.com', 'polyhaven.org', 'ambientcg.com', 'kenney.nl', 'quaternius.com',
         'makehumancommunity.org', 'raw.githubusercontent.com', 'github.com',
         'dbarchive.biosciencedbc.jp', 'nasa.gov',
         'drive.google.com', 'drive.usercontent.google.com', 'downloads.ambientcg.com',
         'download-d5.ambientcg.com', 'acg-download.struffelproductions.com')
MODEL_EXTS = ('.glb', '.gltf', '.blend', '.obj', '.fbx', '.ply', '.stl')


def public_url(url):
    p = urlsplit(url)
    if (p.scheme != 'https' or p.username or p.password or p.port not in (None, 443)
            or not any(p.hostname == h or (p.hostname or '').endswith('.' + h) for h in HOSTS)):
        raise ValueError('URL fuera de las fuentes públicas permitidas')
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected and urlsplit(newurl).netloc != urlsplit(req.full_url).netloc:
            redirected.remove_header('Authorization')
        return redirected


@lru_cache(maxsize=1)
def contexto_tls():
    """Verificación TLS siempre activa. Suma raíces extra (certifi o llavero de macOS) porque algunos
    Python no traen raíces nuevas (p. ej. GlobalSign R46, que usa BodyParts3D)."""
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except Exception:
        if sys.platform == 'darwin':
            try:
                pem = subprocess.run(['security', 'find-certificate', '-a', '-p',
                                      '/System/Library/Keychains/SystemRootCertificates.keychain'],
                                     capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace").stdout
                if pem:
                    context.load_verify_locations(cadata=pem)
            except Exception:
                pass
    return context


class Network:
    def __init__(self, retries=3, timeout=30):
        if not 1 <= retries <= 6 or not 0 < timeout <= 120:
            raise ValueError('Reintentos 1–6 y timeout 1–120 s')
        self.retries, self.timeout = retries, timeout
        self.opener = build_opener(SafeRedirect(), HTTPSHandler(context=contexto_tls()))

    @contextmanager
    def open(self, url, *, method='GET', headers_extra=None):
        public_url(url)
        headers = {'User-Agent': USER_AGENT}
        headers.update(headers_extra or {})
        response = self.opener.open(Request(url, headers=headers, method=method), timeout=self.timeout)
        try:
            public_url(response.geturl())
            yield response
        finally:
            response.close()

    def retry(self, operation):
        for attempt in range(self.retries):
            try:
                return operation()
            except (OSError, URLError) as exc:
                if isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
                    raise RuntimeError(f'HTTP {exc.code}; no se descargó el asset') from None
                if attempt + 1 == self.retries:
                    # No imprimir URLs firmadas, cabeceras ni mensajes que contengan secretos.
                    raise RuntimeError('Red no disponible o respuesta interrumpida; descarga incompleta') from None
                time.sleep(min(2 ** attempt, 8))

    def text(self, url, *, headers_extra=None):
        def read():
            with self.open(url, headers_extra=headers_extra) as response:
                data = response.read(16 * 1024**2 + 1)
                if len(data) > 16 * 1024**2:
                    raise ValueError('Metadatos demasiado grandes')
                return data.decode('utf-8')
        return self.retry(read)

    def json(self, url, *, headers_extra=None):
        return json.loads(self.text(url, headers_extra=headers_extra))

    def size(self, url):
        def head():
            with self.open(url, method='HEAD') as response:
                value = response.headers.get('Content-Length')
                return int(value) if value and value.isdigit() else None
        try:
            return self.retry(head)
        except RuntimeError:
            return None  # Algunos hosts no aceptan HEAD; se mide al bajar.


def file_spec(url, name=None, size=None, alternas=None, **checksums):
    name = name or unquote(Path(urlsplit(url).path).name)
    safe_relative(name)
    public_url(url)
    result = {'url': url, 'ruta': name, 'bytes': int(size) if size is not None else None}
    if alternas:
        result['alternas'] = [public_url(u) for u in alternas]
    for key in ('sha256', 'md5'):
        if checksums.get(key):
            result[key] = checksums[key]
    return result


def polyhaven_files(data, categoria, resolution):
    if categoria == 'hdri':
        node = data['hdri'][resolution]
        details = node.get('hdr') or node.get('exr')
        return [file_spec(details['url'], size=details['size'], md5=details.get('md5'))]
    if categoria == 'textura':
        result = []
        alias = {'diff': ('diff', 'Diffuse'), 'nor_gl': ('nor_gl',), 'rough': ('rough', 'Rough'), 'metal': ('metal', 'Metal'),
                 'disp': ('disp', 'Displacement'), 'ao': ('ao', 'AO')}   # Poly Haven cambia mayúsculas según el asset
        for channel in ('diff', 'nor_gl', 'rough', 'metal', 'disp', 'ao'):
            clave = next((k for k in alias[channel] if k in data), channel)
            options = data.get(clave, {}).get(resolution, {})
            details = options.get('png') or options.get('jpg') or options.get('exr')
            if details:
                result.append(file_spec(details['url'], size=details['size'], md5=details.get('md5')))
        if not result:
            raise ValueError('No hay mapas PBR a la resolución solicitada')
        return result
    # glTF conserva materiales y evita código embebido. BLEND es alternativa vigilada.
    for fmt in ('gltf', 'blend'):
        node = data.get(fmt, {}).get(resolution, {})
        details = node.get(fmt)
        if not details:
            continue
        result = [file_spec(details['url'], size=details['size'], md5=details.get('md5'))]
        for name, dependency in details.get('include', {}).items():
            result.append(file_spec(dependency['url'], name, dependency['size'], md5=dependency.get('md5')))
        return result
    raise ValueError('No hay glTF/BLEND con texturas para la resolución solicitada')


def ambient_files(data, resolution):
    """v2 documentada; no se inventa la URL de un ZIP por su nombre."""
    candidates = []
    def visit(node):
        if isinstance(node, dict):
            if 'downloadLink' in node and 'fileName' in node:
                candidates.append(node)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)
    visit(data)
    name = resolution.upper() + '-JPG.zip'
    matches = [x for x in candidates if x['fileName'].endswith(name)]
    if len(matches) != 1:
        raise ValueError('ambientCG no devolvió exactamente un ZIP JPG a esa resolución')
    x = matches[0]
    return [file_spec(x['downloadLink'], x['fileName'], x.get('size'),
                      md5=x.get('md5'), sha256=x.get('sha256'))]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            value = dict(attrs).get('href')
            if value:
                self.urls.append(value)


def page_zip(url, network):
    parser = Links()
    parser.feed(network.text(url))
    links = [urljoin(url, x) for x in parser.urls]
    candidates = sorted(set(x for x in links if urlsplit(x).path.lower().endswith('.zip')))
    if len(candidates) == 1:
        return [file_spec(candidates[0])]
    raise ValueError('La fuente no ofrece un único ZIP público directo; revisión manual requerida: ' + urlsplit(url).hostname)


def kenney_zip(url, network):
    """La página enlaza el ZIP vía el botón «Continue without donating»: no hay login ni pago.
    El botón pide un enlace firmado y de corta vida a /download-link/<id> (necesita Referer)."""
    html = network.text(url)
    found = re.search(r"data-download-id=['\"]([0-9a-f]+)['\"]", html)
    if not found:
        raise ValueError('Kenney: la página no expone el identificador de descarga')
    data = network.json('https://kenney.nl/download-link/' + found.group(1), headers_extra={'Referer': url})
    link = data.get('url')
    if not link:
        raise ValueError('Kenney: no devolvió enlace de descarga')
    return [file_spec(link, Path(urlsplit(url).path).name + '.zip')]


def drive_entries(folder_id, network):
    """Lista (id, nombre) de una carpeta pública de Drive vía la vista incrustada (sin login ni API)."""
    html = network.text('https://drive.google.com/embeddedfolderview?id=' + quote(folder_id, safe=''))
    ids = re.findall(r'id="entry-([A-Za-z0-9_-]+)"', html)
    names = re.findall(r'flip-entry-title">([^<]+)<', html)
    if not ids or len(ids) != len(names):
        raise ValueError('Drive: no se pudo leer la carpeta pública')
    return list(zip(ids, (unquote(n).replace('&amp;', '&').strip() for n in names)))


def drive_folder_files(folder_id, network, prefix='', suffixes=None):
    files = []
    for ident, name in drive_entries(folder_id, network):
        if suffixes is not None and Path(name).suffix.lower() not in suffixes:
            continue
        url = 'https://drive.usercontent.google.com/download?' + urlencode({'id': ident, 'export': 'download', 'confirm': 't'})
        files.append(file_spec(url, prefix + name))
    return files


def quaternius_drive(url, network, formato):
    """quaternius.com enlaza una carpeta pública de Drive (CC0) con subcarpetas FBX/OBJ/Blends."""
    html = network.text(url)
    found = re.search(r'drive\.google\.com/drive/folders/([A-Za-z0-9_-]+)', html)
    if not found:
        raise ValueError('Quaternius: la página no enlaza una carpeta pública')
    root = found.group(1)
    page = network.text('https://drive.google.com/drive/folders/' + root)
    sub = {}
    for match in re.finditer(r'data-id="([A-Za-z0-9_-]+)"', page):
        label = re.search(r'data-tooltip="([^"]+)"', page[match.end():match.end() + 3000])
        if label and label.group(1).endswith(' Shared folder'):
            sub[label.group(1)[:-len(' Shared folder')].strip()] = match.group(1)
    if formato not in sub:
        raise ValueError('Quaternius: no hay subcarpeta ' + formato)
    files = drive_folder_files(sub[formato], network, prefix=formato + '/')
    # La licencia viaja con el paquete (License.txt en la raíz de la carpeta).
    files += drive_folder_files(root, network, suffixes={'.txt'})
    return files


def resolver(asset, network, resolution='1k'):
    validar_ficha(asset)
    spec = asset['descarga']
    kind = spec['tipo']
    if kind == 'polyhaven':
        files = polyhaven_files(network.json('https://api.polyhaven.com/files/' + quote(spec['id'], safe='')),
                                asset['categoria'], resolution)
    elif kind == 'ambientcg':
        url = 'https://ambientcg.com/api/v2/full_json?' + urlencode({'id':spec['id'], 'include':'downloadData'})
        files = ambient_files(network.json(url), resolution)
    elif kind == 'pagina_zip':
        files = page_zip(spec['url'], network)
    elif kind == 'kenney':
        files = kenney_zip(spec['url'], network)
    elif kind == 'quaternius_drive':
        files = quaternius_drive(spec['url'], network, spec.get('formato', 'FBX'))
    elif kind == 'directa':
        files = [file_spec(f['url'], f.get('ruta'), f.get('bytes'), f.get('alternas'), sha256=f.get('sha256'))
                 for f in spec['archivos']]
    else:
        raise ValueError('Fuente sin resolutor autorizado')
    seen = set()
    for f in files:
        key = f['ruta'].casefold()
        if key in seen or key in ('asset.json', 'atribucion_w03.txt'):
            raise ValueError('Rutas duplicadas o reservadas en manifest remoto')
        seen.add(key)
        if f['bytes'] is None and urlsplit(f['url']).hostname != 'drive.usercontent.google.com':
            f['bytes'] = network.size(f['url'])
    return files


def descargar_archivo(spec, target, network, max_bytes):
    target = Path(target)
    expected = spec.get('bytes')
    if expected is not None and (expected <= 0 or expected > max_bytes):
        raise ValueError('Archivo excede el límite de descarga')
    def transfer(url):
        digest, md5, count, started = hashlib.sha256(), hashlib.md5(), 0, time.monotonic()
        target.parent.mkdir(parents=True, exist_ok=True)
        with network.open(url) as response, target.open('wb') as output:
            content_type = response.headers.get('Content-Type', '').lower()
            if 'text/html' in content_type:
                raise ValueError('La URL devolvió HTML en vez del asset')
            for chunk in iter(lambda: response.read(1024 * 1024), b''):
                count += len(chunk)
                if count > max_bytes or (expected is not None and count > expected):
                    raise ValueError('La descarga supera el tamaño permitido')
                digest.update(chunk)
                md5.update(chunk)
                output.write(chunk)
                elapsed = time.monotonic() - started
                if elapsed > 45 and count / elapsed < 30 * 1024 and (expected or 0) > 5 * 1024**2:
                    raise OSError('Servidor demasiado lento')  # reintenta o pasa al espejo
        if not count or (expected is not None and count != expected):
            raise OSError('Descarga truncada')
        for key, actual in (('sha256', digest.hexdigest()), ('md5', md5.hexdigest())):
            if spec.get(key) and spec[key].lower() != actual:
                raise ValueError('Suma del proveedor incorrecta: ' + key)
        return {'ruta': target.name, 'bytes':count, 'sha256':digest.hexdigest(),
                'integridad_origen': 'proveedor' if spec.get('sha256') or spec.get('md5') else 'primera_descarga_sin_suma_publicada'}
    last = None
    for url in [spec['url'], *spec.get('alternas', [])]:
        try:
            return network.retry(lambda: transfer(url))
        except RuntimeError as exc:
            last = exc  # Se prueba el siguiente espejo oficial, si lo hay.
    raise last


def extraer(archive_path, destination, max_bytes):
    """Extrae solo datos permitidos; formatos no listados (.usdc, .mtlx, .tres…) se omiten, no fallan."""
    with zipfile.ZipFile(archive_path) as archive:
        members = zip_members(archive, max_bytes, omitir_no_datos=True)
        for info in members:
            target = contained(destination, info.filename)
            if target.exists() or info.filename in ('asset.json', 'ATRIBUCION_W03.txt'):
                raise ValueError('ZIP sobrescribe un archivo existente/reservado')
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)


def entrada_de(asset, folder):
    files = sorted(p for p in folder.rglob('*') if p.is_file())
    preferred = asset['descarga'].get('entrada')
    if preferred:
        path = contained(folder, preferred)
        if not path.is_file():
            raise ValueError('La entrada declarada no está en el paquete')
        return preferred
    if asset['categoria'] in ('modelo', 'coleccion', 'personaje', 'anatomia'):
        models = [p for ext in MODEL_EXTS for p in files if p.suffix.lower() == ext]
        if models:
            return models[0].relative_to(folder).as_posix()
        # Packs MPFB se instalan con el complemento; no simular una malla importada.
        if asset.get('requiere_mpfb') and files:
            return files[0].relative_to(folder).as_posix()
        raise ValueError('El paquete no contiene un modelo importable')
    images = [p for p in files if p.suffix.lower() in ('.hdr','.exr','.jpg','.png','.jpeg','.tif','.tiff')]
    if not images:
        raise ValueError('No hay imagen/HDRI importable')
    return images[0].relative_to(folder).as_posix()


def instalar(asset, files, destination, network, max_bytes=250*1024**2, fichas=None, resolution='1k'):
    ficha = validar_ficha(asset, fichas)
    destination = Path(destination).resolve()
    output = contained(destination, asset['id'])
    if output.exists():
        receipt = validar_instalado(asset, output, fichas)
        if receipt.get('resolucion') != resolution:
            raise ValueError('Asset instalado a otra resolución; usa otra caché para conservarlo')
        return receipt, True
    destination.mkdir(parents=True, exist_ok=True)
    # mkdir exclusivo impide dos instalaciones concurrentes del mismo ID.
    lock = contained(destination, '.lock-' + asset['id'])
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError('Descarga en curso o bloqueo abandonado: ' + asset['id']) from None
    try:
        with tempfile.TemporaryDirectory(prefix='.w03-', dir=destination) as temporary:
            stage = Path(temporary) / 'asset'
            stage.mkdir()
            downloads, consumed = [], 0
            for spec in files:
                target = contained(stage, spec['ruta'])
                if target.exists():
                    raise ValueError('Ruta duplicada de descarga')
                record = descargar_archivo(spec, target, network, max_bytes - consumed)
                consumed += record['bytes']
                record['ruta'] = spec['ruta']
                downloads.append(record)
                if target.suffix.lower() == '.zip':
                    extraer(target, stage, min(4*1024**3, max_bytes * 20))
                    target.unlink()  # Solo el temporal creado por esta descarga.
            escanear(stage)
            entry = entrada_de(asset, stage)
            credit = '\n'.join((asset['nombre'], asset['url'], ficha['licencia'], ficha['licencia_url'],
                                 ficha.get('atribucion', ''), ficha.get('compartir_igual', ''),
                                 'Cambios: sin modificaciones al descargar. Anota aquí tus modificaciones posteriores.'))
            (stage / 'ATRIBUCION_W03.txt').write_text(credit + '\n', encoding='utf-8')
            installed = [{'ruta':p.relative_to(stage).as_posix(), 'bytes':p.stat().st_size, 'sha256':sha256(p)}
                         for p in sorted(stage.rglob('*')) if p.is_file()]
            receipt = {'id':asset['id'], 'licencia':asset['licencia'], 'fuente':asset['url'],
                       'entrada':entry, 'resolucion':resolution, 'descargas':downloads, 'archivos':installed}
            (stage/'asset.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            validar_instalado(asset, stage, fichas)
            if output.exists():
                raise ValueError('El destino apareció durante la descarga; se conserva')
            stage.rename(output)
            return receipt, False
    finally:
        lock.rmdir()


def estimar(files, mbps):
    if mbps <= 0 or not math.isfinite(mbps):
        raise ValueError('La velocidad estimada debe ser positiva y finita')
    known = sum(f['bytes'] or 0 for f in files)
    unknown = sum(f['bytes'] is None for f in files)
    return {'bytes_conocidos':known, 'archivos_sin_tamano':unknown,
            'segundos_estimados':round(known*8/(mbps*1_000_000), 2) if not unknown else None,
            'supuesto_mbps':mbps}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    selection = ap.add_mutually_exclusive_group(required=True)
    selection.add_argument('--pack', choices=PACKS)
    selection.add_argument('--id', action='append', help='Repetible para 2–3 descargas de prueba')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--search', nargs='?', const='', help='Resolver APIs; con texto busca candidatos en el catálogo local')
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--res', choices=('1k','2k','4k'), default='1k')
    ap.add_argument('--max-mb', type=float, default=250)
    ap.add_argument('--mbps', type=float, default=20, help='Supuesto para el tiempo; no mide la conexión')
    ap.add_argument('--reintentos', type=int, default=3)
    ap.add_argument('--timeout', type=float, default=30)
    args = ap.parse_args(argv)
    try:
        if not math.isfinite(args.max_mb) or args.max_mb <= 0:
            raise ValueError('--max-mb debe ser positivo y finito')
        data, network = cargar_catalogo(), Network(args.reintentos, args.timeout)
        entries = ([obtener(i, data) for i in dict.fromkeys(args.id)] if args.id else
                   [a for a in data['assets'] if args.pack in a['packs']])
        if args.search:
            entries = buscar(args.search, pack=args.pack, limite=30, catalogo=data)
        plans, all_files, errors = [], [], []
        for asset in entries:
            validar_ficha(asset)
            folder = contained(cache_dir(args.cache), asset['id'])
            installed = folder.exists()
            if installed:
                receipt = validar_instalado(asset, folder)
                if receipt.get('resolucion') != args.res:
                    raise ValueError('Asset instalado a otra resolución: ' + asset['id'])
                files = []
            elif args.dry_run and args.search is None:
                files = [dict(f) for f in asset['descarga'].get('archivos', [])]
                if not files:
                    files = [{'bytes':asset.get('tamano_bytes')}]
            else:
                try:
                    files = resolver(asset, network, args.res)
                except (ValueError, RuntimeError, KeyError, TypeError) as exc:
                    errors.append({'id':asset['id'], 'error':str(exc) if isinstance(exc, (ValueError, RuntimeError)) else 'Esquema remoto no reconocido'})
                    files = [{'bytes':None}]
            all_files.extend(files)
            plans.append((asset, files, installed))
        report = {'pack':args.pack, 'atribucion_fuente':'Powered by Poly Haven; fuentes y licencias en cada ficha',
                  'assets':[{'id':a['id'],'nombre':a['nombre'],'licencia':a['licencia'],'url':a['url'],
                             'cache':'verificada' if cached else 'pendiente', **estimar(files,args.mbps)}
                            for a,files,cached in plans],
                  'total':estimar(all_files,args.mbps), 'errores':errors}
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        if errors:
            return 1
        if args.dry_run:
            return 0
        limit = int(args.max_mb*1024**2)
        if report['total']['bytes_conocidos'] > limit:
            raise ValueError('El lote excede --max-mb; selecciona IDs o cambia el límite tras revisar el estimado')
        fallos = []
        for asset, files, cached in plans:
            try:
                if files and asset['descarga']['tipo'] == 'kenney':
                    files = resolver(asset, network, args.res)  # el enlace firmado caduca en minutos
                receipt, reused = instalar(asset, files, cache_dir(args.cache), network, limit, resolution=args.res)
            except (ValueError, OSError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile) as exc:
                # Un asset roto no aborta el pack: se anota y se sigue con el resto.
                motivo = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
                fallos.append({'id': asset['id'], 'error': motivo})
                print('FALLÓ ' + asset['id'] + ': ' + motivo, file=sys.stderr)
                continue
            if not reused:
                limit -= sum(f['bytes'] for f in receipt['descargas'])
            print(('CACHÉ ' if reused else 'DESCARGADO ') + asset['id'])
        if fallos:
            print(json.dumps({'fallos': fallos}, ensure_ascii=False), file=sys.stderr)
            return 1
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        # Los errores de red ya están saneados; no propagar URLs de descarga firmadas.
        message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
        print('FALLA: ' + message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
