"""Kit del cazador: encargos, búsqueda con filtro de licencia y guardado con ficha."""
import hashlib
import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
import sys

from .comun import LICENCIAS, RECURSOS, SKILL, escribir, leer

AGENTE = "canal-faceless/1.0 (herramienta educativa de video)"
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
VIDEO = (".mp4", ".webm", ".ogv", ".mov", ".gif")
CLASES = ("material", "foto", "pantalla", "meme", "grafico")


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[2] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def pedir(url, intentos=4):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    for i in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=60, context=_tls()) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == intentos - 1:
                raise ValueError(f"{url[:90]}: error {e.code}") from None
            time.sleep(8 * (i + 1))
        except (urllib.error.URLError, TimeoutError) as e:
            raise ValueError(f"{url[:90]}: {e}") from None


def licencia_de(nombre):
    n = (nombre or "").lower()
    if "cc0" in n:
        return "cc0"
    if "public domain" in n or n in ("pd", "pdm") or n.startswith("pd-"):
        return "pd"
    if re.search(r"cc[ -]?by[ -]?sa", n) or n == "by-sa":
        return "cc-by-sa"
    if (re.match(r"cc[ -]?by($|[ -]?\d)", n) or n == "by") and "nc" not in n and "nd" not in n:
        return "cc-by"
    return None


def _plano(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html or "").split())[:120]


def _commons(params):
    q = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
         "iiurlwidth": "1600", **params}
    for intento in range(5):                             # Commons avisa «too busy» con un 200
        data = json.loads(pedir(COMMONS + "?" + urllib.parse.urlencode(q)))
        if "error" not in data:
            break
        if intento == 4:
            raise ValueError("Wikimedia Commons está saturado: " + data["error"].get("code", "") + "; prueba luego")
        time.sleep(6 * (intento + 1))
    out = []
    for p in sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        info = (p.get("imageinfo") or [None])[0]
        if not info:
            continue
        meta = {k: v.get("value") for k, v in info.get("extmetadata", {}).items()}
        video = info.get("mime", "").startswith("video") or info.get("mime") == "image/gif"
        out.append({"titulo": p["title"], "w": info.get("width"), "h": info.get("height"),
                    "licencia": licencia_de(meta.get("LicenseShortName")),
                    "autor": _plano(meta.get("Artist")) or "autor no indicado",
                    "url_fuente": info.get("descriptionurl"),
                    "url_licencia": meta.get("LicenseUrl") or info.get("descriptionurl"),
                    "url": info.get("url") if video else info.get("thumburl") or info.get("url"),
                    "que": _plano(meta.get("ImageDescription")) or p["title"]})
    return out


def buscar(consulta, fuente="commons", n=8):
    """Solo devuelve material con licencia reutilizable."""
    if fuente == "commons":
        res = _commons({"generator": "search", "gsrsearch": consulta, "gsrnamespace": "6", "gsrlimit": str(n * 2)})
    else:
        q = urllib.parse.urlencode({"q": consulta, "license": "cc0,pdm,by,by-sa", "page_size": n})
        res = [{"titulo": r.get("title"), "w": r.get("width"), "h": r.get("height"),
                "licencia": licencia_de(r.get("license")), "autor": r.get("creator") or "autor no indicado",
                "url_fuente": r.get("foreign_landing_url"), "url_licencia": r.get("license_url"),
                "url": r.get("url"), "que": r.get("title")}
               for r in json.loads(pedir(OPENVERSE + "?" + q)).get("results", [])]
    return [r for r in res if r["licencia"]][:n]


def ficha_commons(titulo):
    res = _commons({"titles": titulo if titulo.startswith("File:") else "File:" + titulo})
    if not res or not res[0]["licencia"]:
        raise ValueError(f"{titulo}: no existe o su licencia no permite reutilizarlo")
    return res[0]


def candidatos(base):
    """Todas las fichas: {"grupo/archivo": ficha}."""
    out = {}
    for f in sorted((Path(base) / "medios").glob("*/candidatos.json")):
        for c in leer(f):
            out[f"{f.parent.name}/{c['archivo']}"] = c
    return out


def guardar(base, grupo, nombre, origen=None, *, commons=None, reaccion=None, tiempo=None, datos=None):
    """Copia o descarga un candidato a medios/<grupo>/ y anota su ficha. `nombre` = c<cláusula>_<letra>."""
    m = re.fullmatch(r"c(\d+)_([a-z])", nombre)
    if not m:
        raise ValueError("el nombre tiene que ser c<cláusula>_<letra>, p. ej. c3_a")
    ficha = {k: v for k, v in (datos or {}).items() if v is not None}
    carpeta = Path(base) / "medios" / grupo
    carpeta.mkdir(parents=True, exist_ok=True)
    if commons:
        info = ficha_commons(commons)
        origen = info.pop("url")
        for k in ("licencia", "autor", "url_fuente", "url_licencia", "que"):
            ficha.setdefault(k, info[k])
        ficha.setdefault("verificado", info["que"])
    elif reaccion:
        lib = leer(RECURSOS / "reacciones" / "fichas.json")
        if reaccion not in lib["reacciones"]:
            raise ValueError(f"reacción desconocida. Hay: {', '.join(lib['reacciones'])}")
        origen = str(RECURSOS / "reacciones" / f"{reaccion}.jpg")
        ficha.update(clase="meme", licencia="propio", autor=lib["autor"], tema=ficha.get("tema", f"reacción {reaccion}"),
                     que=f"mascota propia: {reaccion}", verificado="biblioteca propia", emocion=reaccion,
                     url_fuente="propio", url_licencia="propio")
    elif tiempo:
        from .elegir import tarjeta_tiempo
        origen = str(carpeta / f"{nombre}.png")
        tarjeta_tiempo(tiempo).save(origen)
        ficha.update(clase="meme", licencia="propio", autor="canal-faceless", tema=tiempo, que=tiempo,
                     verificado="tarjeta de tiempo propia", url_fuente="propio", url_licencia="propio")
    if not origen:
        raise ValueError("falta el origen: URL, archivo, --commons, --reaccion o --tiempo")
    ext = Path(urllib.parse.urlsplit(origen).path).suffix.lower() or ".jpg"
    ext = ".jpg" if ext == ".jpeg" else ext
    destino = carpeta / f"{nombre}{ext}"
    if origen.startswith("https://"):
        destino.write_bytes(pedir(origen))
    elif Path(origen).resolve() != destino.resolve():
        shutil.copyfile(origen, destino)
    for k in ("licencia", "autor", "url_fuente", "url_licencia", "tema", "verificado", "clase"):
        if not ficha.get(k):
            destino.unlink(missing_ok=True)
            raise ValueError(f"ficha incompleta: falta {k}")
    if ficha["licencia"] not in LICENCIAS or ficha["clase"] not in CLASES:
        destino.unlink(missing_ok=True)
        raise ValueError(f"licencia ({', '.join(LICENCIAS)}) o clase ({', '.join(CLASES)}) no válida")
    ficha.update(clausula=int(m[1]), archivo=destino.name, tipo="video" if ext in VIDEO else "imagen",
                 sha1=hashlib.sha1(destino.read_bytes()).hexdigest())
    lista = [c for c in leer(carpeta / "candidatos.json", []) if c["archivo"] != destino.name]
    escribir(carpeta / "candidatos.json", lista + [ficha])
    return destino


def estado(base):
    guion = leer(Path(base) / "guion.json")
    cuenta = {i: 0 for i in range(1, len(guion["clausulas"]) + 1)}
    for c in candidatos(base).values():
        cuenta[c["clausula"]] = cuenta.get(c["clausula"], 0) + 1
    return cuenta


def encargos(base, n=4):
    """Escribe caza/h1..hN.md: un encargo por cazador, con 5-6 cláusulas cada uno."""
    base = Path(base).resolve()
    cl = leer(base / "guion.json")["clausulas"]
    paso = -(-len(cl) // n)
    rutas = []
    cmd = f'"{sys.executable}" "{SKILL}/pipeline/studio.py" cazar {base.name}'
    for h in range(n):
        mias = list(enumerate(cl, 1))[h * paso:(h + 1) * paso]
        if not mias:
            continue
        lineas = "\n".join(f"- c{i}{' [reacción]' if c.get('meme') else ''}: «{c['texto']}» → mostrar: {c['mostrar']}"
                           for i, c in mias)
        texto = f"""# Cazador h{h + 1}
Trabaja desde la carpeta {base.parents[1]}. Guion completo: {base}/guion.json. Fuentes: {base}/fuentes.txt.
Busca 3 candidatos de 3 tipos distintos por cláusula (material en movimiento / foto o captura / reacción o gráfico).
Ve a lo ancho: primero uno para cada cláusula, luego el segundo, luego el tercero. Corta a los 12 minutos.

{lineas}

## Comandos
    {cmd} buscar "consulta en inglés" [--fuente openverse]
    {cmd} guardar h{h + 1} c3_a --commons "File:Nombre.jpg" --clase foto --tema "2-4 palabras" --verificado "pie que lo prueba"
    {cmd} guardar h{h + 1} c3_b URL_o_archivo --clase material --licencia pd --autor "…" --url-fuente URL --url-licencia URL --tema "…" --verificado "…"
    {cmd} guardar h{h + 1} c3_c --reaccion sorpresa      (biblioteca propia)
    {cmd} guardar h{h + 1} c3_c --tiempo "23 años después"

## Reglas
- Solo dominio público, CC0, CC BY, CC BY-SA o material propio. Sin ficha no se puede elegir.
- Cero memes, clips o gameplay de terceros. Las reacciones salen de la biblioteca propia.
- Sin logos, marcas gráficas ni personajes de terceros en la imagen: descártala o anota el recorte que los deja fuera.
- Lo real le gana a lo renderizado; el clip a la foto si son igual de buenos. Época y versión exactas.
- Nada oscuro, turbio, de menos de 640 px, con texto diminuto, ni con correos, cuentas o ubicaciones de alguien.
- Las vecinas muestran temas distintos; el protagonista, como mucho en 4 tarjetas.
"""
        p = base / "caza" / f"h{h + 1}.md"
        p.parent.mkdir(exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        rutas.append(p)
    return rutas
