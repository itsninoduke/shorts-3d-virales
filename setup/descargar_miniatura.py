#!/usr/bin/env python3
"""Busca y descarga modelos públicos CC0 de Poly Haven, sin cuenta ni claves.

python3 setup/descargar_miniatura.py buscar mesa
python3 setup/descargar_miniatura.py descargar <id> --res 1k
La descarga incluye texturas, comprobación de integridad y licencia por asset.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import time
import unicodedata
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT/"recursos/assets-3d/thumb"
API = "https://api.polyhaven.com"
USER_AGENT = "MaquinaIA-LaFabrica-Thumb/1.0 (CC0 model browser)"
ALIASES = {"cajero": ["atm", "cash machine"], "maletin": ["briefcase", "suitcase", "case"],
           "billetes": ["money", "cash", "banknote"], "mesa": ["table", "desk"],
           "silla": ["chair"], "caja": ["box", "crate"], "ordenador": ["computer"],
           "computadora": ["computer"], "jarron": ["vase"], "telefono": ["phone"]}


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def public_url(url):
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443)
            or not any(host == d or host.endswith("."+d) for d in ("polyhaven.com", "polyhaven.org"))):
        raise ValueError("URL fuera de las fuentes públicas de Poly Haven")
    return url


def fetch_json(url):
    request = Request(public_url(url), headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30, context=_tls()) as response:
        public_url(response.geturl())
        data = response.read(12*1024*1024+1)
    if len(data) > 12*1024*1024:
        raise ValueError("Respuesta del catálogo demasiado grande")
    return json.loads(data)


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(c) != "Mn")


def search(word, offline=False, destination=DESTINATION):
    query = normalize(word).strip()
    if not query:
        raise ValueError("Escribe una palabra para buscar")
    if offline:
        catalogue = {}
        for path in Path(destination).glob("*/asset.json"):
            item = json.loads(path.read_text(encoding="utf-8"))
            catalogue[item["id"]] = item
    else:
        catalogue = fetch_json(API+"/assets?type=models")
    terms = [query]+ALIASES.get(query, [])
    found = []
    for identifier, item in catalogue.items():
        if item.get("type", 2) != 2 or item.get("date_published", 0) > time.time():
            continue
        haystack = normalize(" ".join(str(item.get(k, "")) for k in ("name", "description", "tags", "categories", "category")))
        if any(term in normalize(identifier)+" "+haystack for term in terms):
            found.append({"id": identifier, "name": item.get("name", identifier), "provider": "Poly Haven",
                          "license": "CC0-1.0", "url": f"https://polyhaven.com/a/{identifier}",
                          "path": item.get("model")})
    return sorted(found, key=lambda item: item["id"])


def safe_relative(value):
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise ValueError("Ruta de dependencia inválida")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Dependencia fuera de la carpeta del asset")
    return path


def file_list(files, resolution):
    for extension in ("gltf", "blend"):
        entry = files.get(extension, {}).get(resolution, {}).get(extension)
        if entry:
            name = unquote(urlparse(public_url(entry["url"])).path).rsplit("/", 1)[-1]
            safe_relative(name)
            if not name.lower().endswith("."+extension):
                raise ValueError("La extensión del modelo no coincide con el catálogo")
            result = [(name, entry)]
            result.extend((str(safe_relative(path)), details) for path, details in entry.get("include", {}).items())
            if len({name for name, _ in result}) != len(result):
                raise ValueError("Dependencias duplicadas")
            return name, result
    raise ValueError(f"El modelo no ofrece glTF ni blend a {resolution}; prueba otra resolución")


def download_file(details, target, limit):
    expected_size = int(details["size"])
    if not 0 < expected_size <= limit:
        raise ValueError("El archivo excede el límite de descarga")
    request = Request(public_url(details["url"]), headers={"User-Agent": USER_AGENT})
    md5, sha256, count = hashlib.md5(), hashlib.sha256(), 0
    target.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(request, timeout=60, context=_tls()) as response, target.open("xb") as output:
        public_url(response.geturl())
        while chunk := response.read(1024*1024):
            count += len(chunk)
            if count > expected_size or count > limit:
                raise ValueError("La descarga supera el tamaño declarado")
            output.write(chunk)
            md5.update(chunk)
            sha256.update(chunk)
    if count != expected_size or (details.get("md5") and md5.hexdigest() != details["md5"].lower()):
        raise ValueError("Integridad del asset incorrecta; vuelve a descargar")
    return {"bytes": count, "sha256": sha256.hexdigest(), "url": details["url"]}


def download(identifier, destination=DESTINATION, resolution="1k", max_mb=512):
    if not re.fullmatch(r"[a-z0-9_\-]+", identifier):
        raise ValueError("ID inválido; copia un id de props buscar")
    if max_mb <= 0:
        raise ValueError("--max-mb debe ser positivo")
    destination = Path(destination).resolve()
    output = destination/identifier
    if output.exists():
        raise ValueError(f"Ya existe {output}; se conserva sin sobrescribir")
    info = fetch_json(API+"/info/"+identifier)
    if info.get("type") != 2 or info.get("date_published", 0) > time.time():
        raise ValueError("Solo se descargan modelos públicos, sin acceso anticipado")
    model, files = file_list(fetch_json(API+"/files/"+identifier), resolution)
    limit = max_mb*1024*1024
    if sum(int(details["size"]) for _, details in files) > limit:
        raise ValueError("El modelo y sus texturas exceden --max-mb")
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".descarga-", dir=destination) as tmp:
        package = Path(tmp)/identifier
        package.mkdir()
        manifest = {"id": identifier, "name": info.get("name", identifier), "provider": "Poly Haven",
                    "license": "CC0-1.0", "license_url": "https://polyhaven.com/license",
                    "url": f"https://polyhaven.com/a/{identifier}", "authors": info.get("authors", {}),
                    "model": str(output/model), "resolution": resolution, "files": {}}
        for name, details in files:
            manifest["files"][name] = download_file(details, package/name, limit)
        (package/"asset.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        (package/"LICENSE.txt").write_text(
            "Poly Haven — CC0 1.0 Universal\nhttps://creativecommons.org/publicdomain/zero/1.0/\n"
            f"Fuente: https://polyhaven.com/a/{identifier}\n"
            "Licencia: https://polyhaven.com/license\nPowered by Poly Haven — https://polyhaven.com\n",
            encoding="utf-8")
        package.rename(output)
    return manifest


HUMANO_URL = "https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/3dobjs/base.obj"
HUMANO_DESTINO = ROOT/"recursos/assets-3d/cache/makehuman"


def descargar_humano(destino=HUMANO_DESTINO, max_mb=8):
    """Baja la malla humana base de MakeHuman (CC0). Es la base de las personas de las miniaturas."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    request = Request(HUMANO_URL, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=60, context=_tls()) as response:
        datos = response.read(max_mb*1024*1024+1)
    if len(datos) > max_mb*1024*1024:
        raise ValueError("base.obj mayor de lo esperado")
    if b"g body" not in datos or datos.count(b"\nv ") < 10000:
        raise ValueError("base.obj no parece la malla humana de MakeHuman")
    (destino/"base.obj").write_bytes(datos)
    ficha = {"id": "mh-base", "fuente": "MakeHuman hm08 base.obj", "url": HUMANO_URL, "licencia": "CC0-1.0",
             "sha256": hashlib.sha256(datos).hexdigest(), "bytes": len(datos)}
    (destino/"asset.json").write_text(json.dumps(ficha, indent=2)+"\n", encoding="utf-8")
    return ficha


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("humano", help="Descarga la malla humana base CC0 (MakeHuman) para las personas de la miniatura")
    find = sub.add_parser("buscar")
    find.add_argument("palabra")
    find.add_argument("--offline", action="store_true", help="Busca solo en los modelos ya descargados")
    find.add_argument("--json", action="store_true")
    get = sub.add_parser("descargar")
    get.add_argument("id")
    get.add_argument("--res", choices=["1k", "2k", "4k"], default="1k")
    get.add_argument("--dest", type=Path, default=DESTINATION)
    get.add_argument("--max-mb", type=int, default=512)
    args = parser.parse_args(argv)
    try:
        if args.command == "humano":
            ficha = descargar_humano()
            print(f"MakeHuman base.obj · CC0 → {HUMANO_DESTINO/'base.obj'} ({ficha['bytes']//1024} KiB, sha256 {ficha['sha256'][:12]})")
            return 0
        if args.command == "buscar":
            result = search(args.palabra, args.offline)
            if args.json:
                print(json.dumps({"provider": "Poly Haven", "results": result}, ensure_ascii=False, indent=2))
            else:
                print("Powered by Poly Haven — modelos CC0 (https://polyhaven.com)")
                for item in result[:40]:
                    print(f"  {item['id']} — {item['name']} — {item['license']} — {item['url']}")
                if not result:
                    print("Sin coincidencias. Prueba un sinónimo; no todos los props están en este catálogo.")
        else:
            result = download(args.id, args.dest, args.res, args.max_mb)
            print(f"Poly Haven · CC0 → {result['model']}")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"FALLA — catálogo/descarga Poly Haven: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
