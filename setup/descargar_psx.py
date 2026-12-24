#!/usr/bin/env python3
"""Descarga assets públicos PSX en la máquina del alumno, sin cuentas ni claves.

Ejemplos:
  python3 setup/descargar_psx.py --makehuman
  python3 setup/descargar_psx.py --polyhaven wood_floor_deck --tile madera
  python3 setup/descargar_psx.py --ambientcg Grass001 --tile cesped
  python3 setup/descargar_psx.py --kenney
"""
import argparse
import io
import json
import re
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from PIL import Image
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT=Path(__file__).resolve().parents[1]/"recursos/psx"
UA="LaFabrica-PSX/2.0 (student asset downloader)"
MAX_BYTES=150*1024*1024
HOSTS={"raw.githubusercontent.com","api.polyhaven.com","dl.polyhaven.org","cdn.polyhaven.com",
       "ambientcg.com","www.ambientcg.com","acg-download.struffelproductions.com",
       "kenney.nl","www.kenney.nl"}


def checked_url(url):
    parsed=urllib.parse.urlparse(url)
    if parsed.scheme!="https" or parsed.hostname not in HOSTS or parsed.username or parsed.password:
        raise ValueError("El descargador solo admite HTTPS de las fuentes públicas autorizadas")
    if parsed.hostname=="raw.githubusercontent.com" and not parsed.path.startswith("/makehumancommunity/"):
        raise ValueError("Solo se admiten assets del repositorio oficial MakeHuman")
    return url


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parent)
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        checked_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url):
    checked_url(url)
    req=urllib.request.Request(url,headers={"User-Agent":UA})
    with urllib.request.build_opener(SafeRedirect(), urllib.request.HTTPSHandler(context=_tls())).open(req,timeout=60) as response:
        checked_url(response.url)
        if int(response.headers.get("Content-Length",0))>MAX_BYTES:
            raise ValueError("Asset mayor de 150 MB; elige una variante pequeña")
        data=response.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("Asset mayor de 150 MB")
    return data


def write_new(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def tile(data,path):
    with Image.open(io.BytesIO(data)) as source:
        im=source.convert("RGB")
        im.thumbnail((512,512),Image.Resampling.LANCZOS)
        output=io.BytesIO(); im.save(output,format="PNG")
    write_new(path,output.getvalue())


def safe_members(archive):
    total=0
    for info in archive.infolist():
        path=PurePosixPath(info.filename)
        if path.is_absolute() or ".." in path.parts or "\\" in info.filename or ":" in info.filename:
            raise ValueError("Ruta insegura dentro del ZIP")
        if (info.external_attr>>16)&0o170000==0o120000:
            raise ValueError("No se extraen enlaces simbólicos")
        total+=info.file_size
        if total>MAX_BYTES*3:
            raise ValueError("ZIP descomprimido demasiado grande")
        if not info.is_dir():
            yield info


def urls(value):
    if isinstance(value,dict):
        for item in value.values():
            yield from urls(item)
    elif isinstance(value,list):
        for item in value:
            yield from urls(item)
    elif isinstance(value,str) and value.startswith("https://"):
        yield value


def download_makehuman(root):
    url="https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/3dobjs/base.obj"
    data=fetch(url)
    if b"\nv " not in data or b"\nf " not in data:
        raise ValueError("La respuesta no es una malla OBJ")
    target=root/"makehuman/base.obj"
    write_new(target,data)
    return {"source":"MakeHuman Community","asset":"base.obj","url":url,
            "license":"CC0-1.0 (assets; no código)","files":[target.relative_to(root).as_posix()]}


def download_polyhaven(root,asset,name):
    api=f"https://api.polyhaven.com/files/{asset}"
    data=json.loads(fetch(api))
    diffuse=data.get("diff") or data.get("Diffuse") or data.get("albedo")
    if not diffuse:
        raise ValueError("Poly Haven: no hay mapa diffuse en este asset")
    options=sorted(set(urls(diffuse)))
    candidates=[u for u in options if re.search(r"(?:_1k|_512).*\.(?:jpg|png)$",u,re.I)]
    if not candidates:
        raise ValueError("Poly Haven: no hay diffuse de 1k/512 disponible")
    url=candidates[0]; target=root/"texturas"/(name+".png")
    tile(fetch(url),target)
    print("Textura de Poly Haven — CC0 — https://polyhaven.com")
    return {"source":"Poly Haven","asset":asset,"url":url,"license":"CC0-1.0",
            "files":[target.relative_to(root).as_posix()]}


def download_ambientcg(root,asset,name):
    api="https://ambientcg.com/api/v3/assets?"+urllib.parse.urlencode({"id":asset,"include":"downloads"})
    data=json.loads(fetch(api))
    candidates=[u for u in urls(data) if "1K-JPG" in urllib.parse.unquote(u)]
    if not candidates:
        raise ValueError("ambientCG: la API no ofrece un ZIP 1K-JPG para ese ID")
    url=sorted(candidates)[0]
    with zipfile.ZipFile(io.BytesIO(fetch(url))) as archive:
        files=list(safe_members(archive))
        color=next((i for i in files if re.search(r"_Color\.(jpg|png)$",i.filename,re.I)),None)
        if color is None:
            raise ValueError("ambientCG: falta el mapa Color en el ZIP")
        target=root/"texturas"/(name+".png")
        tile(archive.read(color),target)
    return {"source":"ambientCG / Lennart Demes","asset":asset,"url":url,
            "license":"CC0-1.0","files":[target.relative_to(root).as_posix()]}


def download_kenney(root):
    page="https://kenney.nl/assets/furniture-kit"
    html=fetch(page).decode("utf-8")
    links=re.findall(r'href=["\']([^"\']+\.zip)["\']',html)
    if not links:
        raise ValueError("Kenney cambió la página: no se encontró el ZIP público")
    url=urllib.parse.urljoin(page,links[0]); written=[]
    with zipfile.ZipFile(io.BytesIO(fetch(url))) as archive:
        members=list(safe_members(archive))
        accepted=[i for i in members if Path(i.filename).suffix.lower() in
                  (".glb",".gltf",".bin",".obj",".mtl",".png",".jpg",".txt")]
        # Comprueba antes que no se sobrescribirá ningún archivo local.
        if any((root/"kenney"/i.filename).exists() for i in accepted):
            raise ValueError("El paquete Kenney ya tiene archivos locales; no se sobrescribe")
        for info in accepted:
            target=root/"kenney"/info.filename
            write_new(target,archive.read(info)); written.append(target.relative_to(root).as_posix())
    return {"source":"Kenney","asset":"Furniture Kit","url":url,"license":"CC0-1.0","files":written}


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--makehuman",action="store_true")
    source.add_argument("--polyhaven",metavar="ASSET_ID")
    source.add_argument("--ambientcg",metavar="ASSET_ID")
    source.add_argument("--kenney",action="store_true")
    p.add_argument("--tile",choices=["madera","cesped","cemento","papel","ajedrez","nubes"],default="madera")
    a=p.parse_args()
    try:
        asset=a.polyhaven or a.ambientcg
        if asset and not re.fullmatch(r"[A-Za-z0-9_-]+",asset):
            raise ValueError("ID de asset inválido")
        if a.makehuman:
            result=download_makehuman(ROOT)
        elif a.polyhaven:
            result=download_polyhaven(ROOT,a.polyhaven,a.tile)
        elif a.ambientcg:
            result=download_ambientcg(ROOT,a.ambientcg,a.tile)
        else:
            result=download_kenney(ROOT)
        manifest=ROOT/"descargas.json"
        entries=json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []
        entries.append(result)
        manifest.write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding="utf-8")
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
        p.exit(1,f"FALLA: {exc}\n")
    print(f"PASA — {result['source']}: {len(result['files'])} archivos; licencia en {ROOT/'descargas.json'}")


if __name__=="__main__":
    main()
