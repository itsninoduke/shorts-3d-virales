#!/usr/bin/env python3
"""Descarga opcional de assets públicos CC0; sin cuenta ni servicios de pago.

Ejemplo: python3 setup/descargar_cartoon.py --kenney car-kit --polyhaven pine_tree_01
Consulta los identificadores de árboles con --listar-arboles. No descarga binarios
sin seleccionar un pack o un identificador. Registra procedencia y licencia.
"""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
import zipfile
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
AGENT = "LaFabrica-Cartoon/1.0 (recursos educativos Blender)"
PACKS = ("car-kit", "city-kit-suburban", "nature-kit")
ALLOWED = {"api.polyhaven.com", "dl.polyhaven.org", "cdn.polyhaven.com", "kenney.nl", "www.kenney.nl"}


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def validate_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED or parsed.username or parsed.password:
        raise ValueError("La descarga debe proceder de un dominio público autorizado por HTTPS")
    return url


def read_url(url):
    with urlopen(Request(validate_url(url), headers={"User-Agent": AGENT}), timeout=60, context=_tls()) as response:
        validate_url(response.url)
        return response.read()


def json_url(url):
    return json.loads(read_url(url))


def safe_path(root, relative):
    relative = PurePosixPath(relative.replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts or any(":" in p for p in relative.parts):
        raise ValueError("Ruta no segura en el recurso")
    result = (Path(root)/str(relative)).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError("El recurso intenta salir de la carpeta de destino")
    return result


def download(url, path, expected_size=None):
    path = Path(path)
    if path.exists():
        if expected_size and path.stat().st_size != expected_size:
            raise ValueError(f"{path.name}: tamaño distinto; conserva el archivo y revisa la descarga")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp)/"descarga"
        with urlopen(Request(validate_url(url), headers={"User-Agent": AGENT}), timeout=120, context=_tls()) as response:
            validate_url(response.url)
            with part.open("wb") as out:
                shutil.copyfileobj(response, out)
        if expected_size and part.stat().st_size != expected_size:
            raise ValueError(f"Descarga incompleta: {path.name}")
        part.replace(path)


def extract_zip(archive, destination):
    with zipfile.ZipFile(archive) as z:
        # Valida TODOS los miembros antes de escribir el primero.
        items = [(member, safe_path(destination, member.filename)) for member in z.infolist()]
        if sum(m.file_size for m, _ in items) > 2_000_000_000:
            raise ValueError("El pack supera el límite de extracción de 2 GB")
        if any(stat.S_ISLNK(m.external_attr >> 16) for m, _ in items):
            raise ValueError("No se admiten enlaces simbólicos en el pack")
        for member, path in items:
            if member.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            elif not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(member) as src, path.open("wb") as out:
                    shutil.copyfileobj(src, out)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for key, value in attrs if key == "href" and value)


def kenney(pack, destination):
    if pack not in PACKS:
        raise ValueError("Pack Kenney no incluido en el catálogo")
    page = "https://kenney.nl/assets/"+pack
    html = read_url(page).decode("utf-8")
    if "CC0" not in html:
        raise ValueError("La página ya no declara CC0; revisa su licencia")
    links = Links()
    links.feed(html)
    urls = [urljoin(page, x) for x in links.links if urlparse(x).path.endswith(".zip")]
    if not urls:
        raise ValueError("No se encontró el ZIP público de Kenney; revisa su página")
    url = validate_url(urls[0])
    folder = destination/"kenney"/pack
    archive = folder/(pack+".zip")
    download(url, archive)
    extract_zip(archive, folder/"modelos")
    return {"id": pack, "provider": "Kenney", "source": page, "license": "CC0-1.0",
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "download": url,
            "path": folder.relative_to(destination).as_posix(), "author": "Kenney"}


def candidates(tree, path=()):
    if isinstance(tree, dict):
        if "url" in tree:
            yield path, tree
        for key, value in tree.items():
            if key != "include":
                yield from candidates(value, path+(key,))


def choose_blend(files, resolution="1k"):
    entries = [(path, entry) for path, entry in candidates(files)
               if urlparse(entry["url"]).path.endswith(".blend") and resolution in path]
    if not entries:
        raise ValueError(f"El asset no ofrece .blend {resolution}; consulta su API")
    return sorted(entries, key=lambda x: x[0])[0][1]


def polyhaven(asset, destination, resolution="1k"):
    if not asset or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in asset):
        raise ValueError("Identificador de Poly Haven inválido")
    info = json_url("https://api.polyhaven.com/info/"+asset)
    files = json_url("https://api.polyhaven.com/files/"+asset)
    entry = choose_blend(files, resolution)
    folder = destination/"polyhaven"/asset
    filename = Path(urlparse(entry["url"]).path).name
    download(entry["url"], safe_path(folder, filename), entry.get("size"))
    for relative, dependency in entry.get("include", {}).items():
        download(dependency["url"], safe_path(folder, relative), dependency.get("size"))
    return {"id": asset, "provider": "Poly Haven", "source": "https://polyhaven.com/a/"+asset,
            "license": "CC0-1.0", "license_url": "https://polyhaven.com/license",
            "author": info.get("authors", {}), "download": entry["url"],
            "path": (folder/filename).relative_to(destination).as_posix()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT/"recursos/cartoon-cc0")
    p.add_argument("--kenney", choices=PACKS, nargs="*", default=[])
    p.add_argument("--polyhaven", nargs="*", default=[])
    p.add_argument("--res", choices=["1k", "2k"], default="1k")
    p.add_argument("--listar-arboles", action="store_true")
    a = p.parse_args()
    try:
        if a.listar_arboles:
            assets = json_url("https://api.polyhaven.com/assets?type=models")
            for slug, info in assets.items():
                if "trees" in info.get("categories", []):
                    print(slug+" — "+info["name"]+" — https://polyhaven.com/a/"+slug)
        if not a.kenney and not a.polyhaven:
            if not a.listar_arboles:
                p.print_help()
            return
        a.out.mkdir(parents=True, exist_ok=True)
        manifest = a.out/"manifest.json"
        previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []
        for provider, names, fn in (("Kenney", a.kenney, kenney), ("Poly Haven", a.polyhaven,
                                    lambda name, out: polyhaven(name, out, a.res))):
            for name in names:
                record = fn(name, a.out)
                previous = [r for r in previous if (r["provider"], r["id"]) != (provider, name)] + [record]
                manifest.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"PASA — {provider}: {name}; CC0; {record['path']}")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        p.exit(1, f"FALLA — {exc}\n")


if __name__ == "__main__":
    main()
