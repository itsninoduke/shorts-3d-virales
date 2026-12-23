#!/usr/bin/env python3
"""Gate de similitud (W13): bloquea tramos copiados de un corpus de referencia ajeno.

Uso:
  python3 pipeline/qa_similitud.py [--skill CARPETA] [--ref DIR ...] [--air] [--salida qa_similitud.json] [--json]

Compara los .py, .json y .md de nuestro skill contra los del corpus (por defecto descarga-classroom/assets/extracted/,
y las skills de la Air por ssh si responde). Los archivos se normalizan antes (sin espacios ni comentarios, los
identificadores pasan a un token genérico, números y cadenas a otro) y se buscan:
  - tramos comunes de >= 6 líneas normalizadas (con al menos 24 fichas, para no marcar relleno como `)`),
  - tramos comunes de >= 50 fichas seguidas (huellas con winnowing tipo MOSS: k=25, ventana=26 garantiza detectar >= 50),
  - cadenas literales idénticas de más de 60 caracteres.
FALLA (código 1) si hay alguna. Se escribe qa_similitud.json con archivo:línea de cada coincidencia.
Excepciones: licencias y textos de terceros CC0/CC-BY con atribución, en `recursos/similitud_permitidos.json`
({"archivos": [globs], "literales": [texto exacto], "huellas": {huella: nota}}; las huellas son tramos que un
humano revisó y son idiomas estándar de una API, p. ej. crear una spline de Blender), y las URLs sueltas.
Nunca copia nada del corpus a nuestro skill: la Air se extrae a una carpeta temporal que se borra al terminar.
"""
import argparse
import fnmatch
import hashlib
import json
import keyword
import builtins
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
import io
from collections import defaultdict
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
EXTS = {".py", ".json", ".md"}
MIN_LINEAS = 6
MIN_FICHAS_LINEAS = 24
MIN_FICHAS = 50
K, W = 25, 26                      # winnowing: garantiza detectar tramos de K + W - 1 = 50 fichas
MIN_LITERAL = 60
SKILLS_AIR = ("3d-animated-shorts", "3d-documentary", "blender-thumbnail", "cartoon-shorts", "low-poly-shorts",
              "roblox-shorts", "informational-3d-shorts")
EXCLUIR_NUESTRO = {".git", "__pycache__", "_calco_ref", "_psx_validation", "_psx_f2_validation", "_3danim_validation",
                   "_cartoon_validation", "_ia_video_validation", "_thumb_validation", "shorts", "pruebas-nube", "wt",
                   "node_modules", ".venv"}
NO_TEXTO_PROPIO = ("LICENSE", "LICENCIAS", "NOTICE", "COPYING")
RESERVADAS = set(keyword.kwlist) | set(dir(builtins))


# ------------------------------------------------------------------ normalización
def _h(s):
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big")


def _lit(s):
    return re.sub(r"\s+", " ", s).strip()


def _py(texto):
    """(fichas, lineas, literales). fichas: [(ficha, nº línea)]; lineas: [(texto normalizado, nº línea, n fichas)]."""
    fichas, lineas, lit = [], [], []
    actual, n0 = [], None
    previo, profundidad = None, 0
    try:
        toks = [t for t in tokenize.generate_tokens(io.StringIO(texto).readline)]
        for k, t in enumerate(toks):
            tt, s, (ln, _), _, _ = t
            if tt in (tokenize.COMMENT, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER):
                continue
            if tt == tokenize.NEWLINE:
                if actual:
                    lineas.append((" ".join(actual), n0, len(actual)))
                actual, n0 = [], None
                continue
            if tt == tokenize.STRING:
                ficha = "STR"
                cuerpo = s
                m = re.match(r"^[rRbBuUfF]*('''|\"\"\"|'|\")(.*)\1$", s, re.S)
                if m:
                    cuerpo = m.group(2)
                if len(_lit(cuerpo)) > MIN_LITERAL:
                    lit.append((_lit(cuerpo), ln))
            elif tt == tokenize.NUMBER:
                ficha = "NUM"
            elif tt == tokenize.NAME:
                sig = next((x[1] for x in toks[k + 1:k + 3] if x[0] not in (tokenize.NL, tokenize.COMMENT)), "")
                # los nombres de la API ajena (tras un punto) y los argumentos con nombre de una llamada se conservan:
                # lo que identifica una copia es lo que ella escribió, no el nombre de `bpy.ops.mesh.primitive_cube_add`
                api = previo == "." or (profundidad > 0 and sig == "=" and previo in ("(", ","))
                ficha = s if (s in RESERVADAS or api) else "ID"
            else:
                ficha = s
            if ficha in ("(", "[", "{"):
                profundidad += 1
            elif ficha in (")", "]", "}"):
                profundidad = max(0, profundidad - 1)
            previo = ficha if tt != tokenize.NAME else s
            fichas.append((ficha, ln))
            actual.append(ficha)
            n0 = n0 or ln
        if actual:
            lineas.append((" ".join(actual), n0, len(actual)))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return _generico(texto)
    return fichas, lineas, lit


def _generico(texto):
    """Respaldo para .md/.json (o .py roto): palabras en minúscula; una línea = una línea no vacía."""
    fichas, lineas, lit = [], [], []
    for i, l in enumerate(texto.splitlines(), 1):
        norm = _lit(l.lower())
        norm = re.sub(r"[^\w\s]", " ", norm)
        toks = norm.split()
        if not toks:
            continue
        lineas.append((" ".join(toks), i, len(toks)))
        fichas += [(t, i) for t in toks]
        crudo = _lit(l.strip(" \t-*#>|`,\""))
        if len(crudo) > MIN_LITERAL:
            lit.append((crudo, i))
    return fichas, lineas, lit


def _json(texto):
    try:
        d = json.loads(texto)
    except ValueError:
        return _generico(texto)
    fichas, lineas, lit = [], [], []
    for i, l in enumerate(json.dumps(d, ensure_ascii=False, indent=1).splitlines(), 1):
        toks = re.findall(r"\w+|[^\w\s]", l.lower())
        if not toks:
            continue
        lineas.append((" ".join(toks), i, len(toks)))
        fichas += [(t, i) for t in toks]
    def rec(x):
        if isinstance(x, str):
            if len(_lit(x)) > MIN_LITERAL:
                lit.append((_lit(x), 0))
        elif isinstance(x, dict):
            [rec(v) for v in x.values()]
        elif isinstance(x, list):
            [rec(v) for v in x]
    rec(d)
    return fichas, lineas, lit


def normalizar(path):
    texto = Path(path).read_text(encoding="utf-8", errors="replace")
    ext = Path(path).suffix.lower()
    if ext == ".py":
        return _py(texto)
    if ext == ".json":
        return _json(texto)
    return _generico(texto)


# ------------------------------------------------------------------ huellas
def winnow(hashes, w=W):
    """Huellas (valor, posición) con la ventana mínima de w hashes; garantiza al menos una por tramo de K+W-1 fichas."""
    out = {}
    if not hashes:
        return out
    if len(hashes) <= w:
        i = min(range(len(hashes)), key=lambda j: (hashes[j], -j))
        return {i: hashes[i]}
    for s in range(len(hashes) - w + 1):
        win = hashes[s:s + w]
        m = min(win)
        j = s + len(win) - 1 - win[::-1].index(m)   # el más a la derecha
        out[j] = m
    return out


def huellas_fichas(fichas):
    toks = [f for f, _ in fichas]
    if len(toks) < K:
        return {}
    kg = [_h(" ".join(toks[i:i + K])) for i in range(len(toks) - K + 1)]
    return winnow(kg)


def huellas_lineas(lineas):
    out = {}
    for i in range(len(lineas) - MIN_LINEAS + 1):
        bloque = lineas[i:i + MIN_LINEAS]
        if sum(b[2] for b in bloque) < MIN_FICHAS_LINEAS:
            continue
        out[i] = _h("\n".join(b[0] for b in bloque))
    return out


# ------------------------------------------------------------------ corpus
class Doc:
    def __init__(self, path, rel):
        self.path, self.rel = path, rel
        self.fichas, self.lineas, self.lit = normalizar(path)
        self.hf = huellas_fichas(self.fichas)
        self.hl = huellas_lineas(self.lineas)


def listar(raiz, excluir=()):
    raiz = Path(raiz)
    for p in sorted(raiz.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in EXTS:
            continue
        partes = set(p.relative_to(raiz).parts)
        if partes & set(excluir) or p.name.startswith(NO_TEXTO_PROPIO) or p.stat().st_size > 3_000_000:
            continue
        yield p


def construir_indice(raices):
    idx_f, idx_l, idx_lit, docs = defaultdict(list), defaultdict(list), defaultdict(list), []
    for etiqueta, raiz in raices:
        for p in listar(raiz):
            d = Doc(p, f"{etiqueta}/{p.relative_to(raiz)}")
            di = len(docs)
            docs.append(d)
            for pos, hv in d.hf.items():
                idx_f[hv].append((di, pos))
            for pos, hv in d.hl.items():
                idx_l[hv].append((di, pos))
            for txt, ln in d.lit:
                idx_lit[txt].append((di, ln))
    return docs, idx_f, idx_l, idx_lit


def _extender(a, i, b, j):
    """Longitud máxima del tramo de fichas común que contiene a a[i:] == b[j:], hacia los dos lados."""
    ini = 0
    while i - ini - 1 >= 0 and j - ini - 1 >= 0 and a[i - ini - 1] == b[j - ini - 1]:
        ini += 1
    fin = 0
    while i + fin < len(a) and j + fin < len(b) and a[i + fin] == b[j + fin]:
        fin += 1
    return i - ini, j - ini, ini + fin


def informativo(toks, minimo=0.75):
    """Un tramo que son tablas o llamadas repetidas (`ID = NUM ,` mil veces) no prueba copia: pide variedad real."""
    if len(set(toks)) < 12:
        return False
    g = [tuple(toks[i:i + 4]) for i in range(len(toks) - 3)]
    return bool(g) and len(set(g)) / len(g) >= minimo


def _minimo(doc):
    """Los datos (json) y la prosa repiten estructura por naturaleza; el código no."""
    return 0.75 if doc.rel.endswith(".py") else 0.4


def permitido(rel, permitidos):
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(Path(rel).name, g) for g in permitidos.get("archivos", []))


def comparar(nuestro, docs, idx_f, idx_l, idx_lit, permitidos=None):
    permitidos = permitidos or {}
    lit_ok = set(permitidos.get("literales", []))
    hallazgos = []
    ref_f = {}
    # 1) tramos de fichas
    a = [f for f, _ in nuestro.fichas]
    vistos = set()
    for pos, hv in nuestro.hf.items():
        for di, rpos in idx_f.get(hv, ()):
            b = ref_f.setdefault(di, [f for f, _ in docs[di].fichas])
            if a[pos:pos + K] != b[rpos:rpos + K]:
                continue
            i0, j0, n = _extender(a, pos, b, rpos)
            if n < MIN_FICHAS or (di, i0) in vistos or not informativo(a[i0:i0 + n], _minimo(nuestro)):
                continue
            vistos.add((di, i0))
            hallazgos.append({"tipo": "fichas", "longitud": n, "huella": f"{_h(' '.join(a[i0:i0 + n])):016x}"[:12], "nuestro": f"{nuestro.rel}:{nuestro.fichas[i0][1]}-{nuestro.fichas[i0 + n - 1][1]}",
                              "ref": f"{docs[di].rel}:{docs[di].fichas[j0][1]}-{docs[di].fichas[j0 + n - 1][1]}"})
    # 2) tramos de líneas
    for pos, hv in nuestro.hl.items():
        for di, rpos in idx_l.get(hv, ()):
            la, lb = nuestro.lineas, docs[di].lineas
            if [x[0] for x in la[pos:pos + MIN_LINEAS]] != [x[0] for x in lb[rpos:rpos + MIN_LINEAS]]:
                continue
            ini = 0
            while pos - ini - 1 >= 0 and rpos - ini - 1 >= 0 and la[pos - ini - 1][0] == lb[rpos - ini - 1][0]:
                ini += 1
            fin = MIN_LINEAS
            while pos + fin < len(la) and rpos + fin < len(lb) and la[pos + fin][0] == lb[rpos + fin][0]:
                fin += 1
            a0, b0 = pos - ini, rpos - ini
            n = ini + fin
            clave = ("l", di, a0)
            if clave in vistos or not informativo([f for x in la[a0:a0 + n] for f in x[0].split()], _minimo(nuestro)):
                continue
            vistos.add(clave)
            hallazgos.append({"tipo": "lineas", "longitud": n, "huella": f"{_h(chr(10).join(x[0] for x in la[a0:a0 + n])):016x}"[:12], "nuestro": f"{nuestro.rel}:{la[a0][1]}-{la[a0 + n - 1][1]}",
                              "ref": f"{docs[di].rel}:{lb[b0][1]}-{lb[b0 + n - 1][1]}"})
    # 3) literales largos idénticos
    for txt, ln in nuestro.lit:
        if txt in lit_ok or re.fullmatch(r"https?://\S+", txt):
            continue
        for di, rln in idx_lit.get(txt, ()):
            hallazgos.append({"tipo": "literal", "longitud": len(txt), "nuestro": f"{nuestro.rel}:{ln}",
                              "ref": f"{docs[di].rel}:{rln}", "texto": txt[:80] + ("…" if len(txt) > 80 else "")})
    revisadas = permitidos.get("huellas", {})
    return [h for h in hallazgos if h.get("huella") not in revisadas]


# ------------------------------------------------------------------ fuentes
def raiz_proyecto():
    for p in [SKILL, *SKILL.parents]:
        if (p / "descarga-classroom").is_dir():
            return p
    return None


def extraer_air(destino, skills=SKILLS_AIR, host="air"):
    """Trae solo los .py/.json/.md de las skills indicadas de la Air a `destino` (carpeta temporal). None si no responde."""
    try:
        r = subprocess.run(["ssh", "-o", "ConnectTimeout=6", "-o", "BatchMode=yes", host, "echo ok"], capture_output=True, text=True, timeout=15)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode or "ok" not in r.stdout:
        return None
    rutas = " ".join(f"'{s}'" for s in skills)
    cmd = (f"cd ~/.claude/skills 2>/dev/null && for d in {rutas}; do [ -d \"$d\" ] && find \"$d\" -type f \\( -name '*.py' -o -name '*.json' -o -name '*.md' \\) -size -3M; done "
           "| tar -cf - -T - 2>/dev/null")
    p1 = subprocess.Popen(["ssh", "-o", "BatchMode=yes", host, cmd], stdout=subprocess.PIPE)
    p2 = subprocess.run(["tar", "-xf", "-", "-C", str(destino)], stdin=p1.stdout, capture_output=True)
    p1.wait()
    return destino if any(Path(destino).rglob("*")) else None


def cargar_permitidos(skill):
    p = Path(skill) / "recursos" / "similitud_permitidos.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"archivos": [], "literales": []}


def analizar(skill, raices_ref, salida=None, excluir=EXCLUIR_NUESTRO):
    skill = Path(skill)
    permitidos = cargar_permitidos(skill)
    docs, idx_f, idx_l, idx_lit = construir_indice(raices_ref)
    hallazgos, n = [], 0
    for p in listar(skill, excluir):
        rel = str(p.relative_to(skill))
        if permitido(rel, permitidos):
            continue
        n += 1
        hallazgos += comparar(Doc(p, rel), docs, idx_f, idx_l, idx_lit, permitidos)
    res = {"pasa": not hallazgos, "archivos_nuestros": n, "archivos_referencia": len(docs),
           "umbrales": {"lineas": MIN_LINEAS, "fichas": MIN_FICHAS, "literal": MIN_LITERAL}, "coincidencias": hallazgos}
    if salida:
        Path(salida).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--skill", type=Path, default=SKILL)
    ap.add_argument("--ref", type=Path, action="append", default=[], help="carpeta de referencia (repetible)")
    ap.add_argument("--air", dest="air", action="store_true", default=None, help="incluye las skills de la Air (por defecto, si responde)")
    ap.add_argument("--sin-air", dest="air", action="store_false")
    ap.add_argument("--salida", type=Path, help="por defecto <skill>/qa_similitud.json")
    ap.add_argument("--json", action="store_true", dest="json_out")
    a = ap.parse_args(argv)
    raices, tmp = [(f"ref{i}", r) for i, r in enumerate(a.ref)], None
    if not a.ref:
        base = raiz_proyecto()
        if base and (base / "descarga-classroom" / "assets" / "extracted").is_dir():
            raices.append(("classroom", base / "descarga-classroom" / "assets" / "extracted"))
    if a.air is not False and not a.ref:
        tmp = Path(tempfile.mkdtemp(prefix="sim_air_"))
        try:
            if extraer_air(tmp):
                raices.append(("air", tmp))
            elif a.air:
                print("Aviso: la Air no responde; se compara solo con el corpus local", file=sys.stderr)
        except OSError:
            pass
    try:
        if not raices:
            sys.exit("FALLA: no hay corpus de referencia (pasa --ref DIR o ejecútalo dentro del proyecto con descarga-classroom/)")
        res = analizar(a.skill, raices, a.salida or a.skill / "qa_similitud.json")
    finally:
        if tmp:
            shutil.rmtree(tmp, True)
    if a.json_out:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"{'PASA' if res['pasa'] else 'FALLA'} — {res['archivos_nuestros']} archivos nuestros contra {res['archivos_referencia']} de referencia")
        for m in res["coincidencias"][:40]:
            print(f"  [{m['tipo']} {m['longitud']}] {m['nuestro']}  ≈  {m['ref']}")
        if len(res["coincidencias"]) > 40:
            print(f"  ... y {len(res['coincidencias']) - 40} más (ver qa_similitud.json)")
    sys.exit(0 if res["pasa"] else 1)


if __name__ == "__main__":
    main()
