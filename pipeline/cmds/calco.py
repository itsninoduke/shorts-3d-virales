"""Comando calco (W12): `calco importar` convierte un plan de calco en un short; `calco comparar` lo pone junto a la referencia."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

# tipo de plano (calco) -> cámara PSX
TIPO_CAM = {"general": "wide", "plano_general": "wide", "medio": "medium", "plano_medio": "medium", "primer_plano": "extreme_close",
            "detalle": "extreme_close", "inserto": "medium", "cenital": "top", "contrapicado": "feet", "picado": "top"}


def register(sub, studio):
    p = sub.add_parser("calco", help="Herramientas de calco: importar un plan_calco.json y comparar con la referencia")
    cs = p.add_subparsers(dest="calco_command", required=True)
    pi = cs.add_parser("importar", help="plan_calco.json -> shorts/<slug>/ (plan.json, shots.json, words.json, ref/)")
    pi.add_argument("plan", type=Path)
    pi.add_argument("--slug")
    pi.add_argument("--sin-check", action="store_true", help="no correr plan_check al terminar")
    pc = cs.add_parser("comparar", help="lado a lado por plano (y video apilado) contra la referencia")
    pc.add_argument("slug")
    pc.add_argument("--video", type=Path, help="nuestro video final (si no, usa stills/ o frames/)")
    pc.add_argument("--ref-video", type=Path, help="video de referencia (por defecto el del plan)")
    pc.add_argument("--fps", type=float)
    pc.add_argument("--estricto", action="store_true", help="código 1 si algún plano se pasa de ± 2 cuadros")
    p.set_defaults(handler=lambda args: run(args, studio))


def run(args, studio):
    try:
        if args.calco_command == "importar":
            return importar(args, studio)
        return comparar(args, studio)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")


# ---------------------------------------------------------------- importar
def _palabras_sinteticas(planos):
    """words.json a partir de la `voz` de cada plano: palabras repartidas dentro del plano, la primera en `ini`."""
    words, shots_w = [], []
    for p in planos:
        toks = (p.get("voz") or "").split()
        ini, fin = float(p["ini"]), float(p["fin"])
        a = len(words)
        if toks:
            span = (fin - ini) * 0.92
            for k, t in enumerate(toks):
                s = ini + span * k / len(toks)
                e = ini + span * (k + 0.9) / len(toks)
                words.append({"word": t, "start": round(s, 3), "end": round(e, 3), "sintetica": True})
        shots_w.append((a, len(words) - 1 if toks else None))
    return words, shots_w


def importar(args, studio):
    plan_path = Path(args.plan)
    if not plan_path.is_file():
        raise ValueError(f"No existe {plan_path}")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    planos = plan["planos"] if isinstance(plan, dict) else plan
    if not planos:
        raise ValueError("El plan de calco no tiene planos")
    formato = plan.get("formato") or "low-poly"
    slug = args.slug or f"calco-{formato}"
    d = studio.slug_dir(slug)
    if d.exists():
        raise ValueError(f"Ya existe {d}; elige otro --slug para no pisarlo")
    d.mkdir(parents=True)
    ref_src = plan_path.parent / "ref"
    if ref_src.is_dir():
        shutil.copytree(ref_src, d / "ref")
    words, spans = _palabras_sinteticas(planos)
    shots, plan_out = [], []
    for i, (p, (wa, wb)) in enumerate(zip(planos, spans), 1):
        tipo = p.get("tipo") or "medio"
        sh = {"id": int(p.get("n", i)), "start_s": float(p["ini"]), "end_s": float(p["fin"]),
              "description": p.get("ve") or p.get("accion") or "", "set": p.get("lugar") or "", "cam_type": TIPO_CAM.get(tipo, "medium"),
              "lugar": p.get("lugar"), "tipo": tipo, "camara": p.get("camara"), "angulo": p.get("angulo"),
              "continuidad": bool(p.get("continuidad")), "ref": p.get("ref", "")}
        if wa is not None and wb is not None:
            sh["start_word"], sh["end_word"] = wa, wb
        shots.append(sh)
        plan_out.append({**p, "n": sh["id"]})
    if plan.get("estilo") == "psx" and plan.get("perfil") == "largo":   # W20: spec por plano + cámara de 2 claves
        import lowpoly_spec
        lowpoly_spec.enriquecer(shots, {"planos": plan_out, "lugares": plan.get("lugares", [])})
        lowpoly_spec.escribir_escenas(d, len(shots))
    meta = {"formato": formato, "estilo": plan.get("estilo") or "actual", "perfil": plan.get("perfil"), "titulo": f"Calco {formato}",
            "calco": {"plan": str(plan_path), "perfil": plan.get("perfil"), "fuente": plan.get("fuente")},
            "descripcion": "Importado de un plan de calco; words.json es sintético hasta que exista la voz", "tags": ["calco"], "cta": ""}
    texto = [{"t0": float(p["ini"]), "t1": float(p["fin"]), "style": "dato", "text": p["texto"]} for p in planos if p.get("texto")]
    for nombre, valor in (("plan", {"planos": plan_out, "lugares": plan.get("lugares", []), "personajes": plan.get("personajes", [])}),
                          ("shots", shots), ("words", words), ("meta", meta), ("text", texto)):
        (d / f"{nombre}.json").write_text(json.dumps(valor, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "say.txt").write_text(" ".join((p.get("voz") or "").strip() for p in planos if p.get("voz")).strip() + "\n", encoding="utf-8")
    (d / "facts.md").write_text("# Calco: hechos por verificar\n\nPlan importado de una referencia. Cuando escribas tu guion propio, "
                                "anota cada dato con `- dato` y dos líneas `Fuente 1:` / `Fuente 2:`.\n", encoding="utf-8")
    print(f"Importados {len(shots)} planos de {plan.get('duracion', '?')} s en {d}")
    if args.sin_check:
        return
    r = subprocess.run([sys.executable, "-EXutf8", str(studio.PIPELINE_DIR / "plan_check.py"), str(d), "--no-color", "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        res = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError:
        res = {"passed": False, "errors": [r.stdout[-300:] or r.stderr[-300:]]}
    # el gate solo mira guion/fuentes/planos; los faltantes de voz y facts son del flujo normal, no del import
    if res["passed"]:
        print("plan_check: PASA")
    else:
        print("plan_check: FALLA")
        for e in res["errors"]:
            print("  -", e)


# ---------------------------------------------------------------- comparar
def _hist(path):
    from PIL import Image
    import numpy as np
    with Image.open(path) as im:
        a = np.asarray(im.convert("RGB").resize((48, 48)), dtype=np.int32) >> 5
    h = np.bincount((a[..., 0] * 64 + a[..., 1] * 8 + a[..., 2]).ravel(), minlength=512).astype(float)
    return h / h.sum()


def distancia_paleta(a, b):
    """0 = misma distribución de color, 1 = nada en común (L1/2 de los histogramas de 512 bins)."""
    return float(abs(_hist(a) - _hist(b)).sum() / 2)


def _nuestro_cuadro(d, n, t_mid, video, fps, salida):
    for carpeta in ("stills", "imagenes"):
        for nombre in (f"shot_{n:02d}.png", f"{n:02d}.png", f"p{n:02d}.png", f"p{n:02d}.jpg"):
            if (d / carpeta / nombre).is_file():
                return d / carpeta / nombre
    if video:
        import analisis_ref as A
        return A.extraer_cuadro(video, t_mid, salida / f"nuestro_{n:02d}.jpg")
    return None


def comparar(args, studio):
    import analisis_ref as A
    import variedad
    from PIL import Image, ImageDraw
    d = studio.slug_dir(args.slug)
    if not (d / "plan.json").is_file():
        raise ValueError(f"{d}/plan.json no existe (usa `calco importar` primero)")
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").is_file() else {}
    fuente = (meta.get("calco") or {}).get("fuente") or {}
    fps = args.fps or fuente.get("fps") or 30.0
    salida = d / "calco_comparar"
    salida.mkdir(exist_ok=True)
    cortes = None
    if args.video:
        cuadros, _ = A.leer_cuadros(args.video, fps=fps)
        c = A.detectar_cortes(cuadros)
        cortes = [0] + c + [len(cuadros)]
        if len(cortes) - 1 != len(plan["planos"]):
            print(f"Aviso: el video tiene {len(cortes) - 1} planos y el plan {len(plan['planos'])}; se usan los tiempos del plan")
            cortes = None
    filas, items = [], []
    for i, p in enumerate(plan["planos"]):
        n = p["n"]
        dur_ref = float(p["dur"]) if "dur" in p else float(p["fin"]) - float(p["ini"])
        dur_nuestra = (cortes[i + 1] - cortes[i]) / fps if cortes else None
        mid = (float(p["ini"]) + float(p["fin"])) / 2 if not cortes else (cortes[i] + cortes[i + 1]) / 2 / fps
        ref = d / p["ref"] if p.get("ref") and (d / p["ref"]).is_file() else None
        nuestro = _nuestro_cuadro(d, n, mid, args.video, fps, salida)
        fila = {"n": n, "dur_ref": round(dur_ref, 3), "dur_nuestra": round(dur_nuestra, 3) if dur_nuestra is not None else None,
                "dif_cuadros": round((dur_nuestra - dur_ref) * fps, 1) if dur_nuestra is not None else None,
                "dhash": None, "paleta": None}
        if ref and nuestro:
            fila["dhash"] = variedad.distancia(variedad.dhash(ref), variedad.dhash(nuestro))
            fila["paleta"] = round(distancia_paleta(ref, nuestro), 3)
        filas.append(fila)
        items.append((n, ref, nuestro, fila))
    hoja = _hoja(items, salida / "lado_a_lado.jpg", Image, ImageDraw)
    apilado = None
    rv = args.ref_video or (Path(fuente["mp4"]) if fuente.get("mp4") else None)
    if args.video and rv and Path(rv).is_file():
        apilado = _apilar(Path(rv), args.video, fuente, salida / "apilado.mp4", fps)
    fuera = [f["n"] for f in filas if f["dif_cuadros"] is not None and abs(f["dif_cuadros"]) > 2]
    resumen = {"planos": len(filas), "fuera_de_2_cuadros": fuera,
               "dhash_medio": _media(f["dhash"] for f in filas), "paleta_media": _media(f["paleta"] for f in filas),
               "lado_a_lado": str(hoja) if hoja else None, "apilado": str(apilado) if apilado else None, "por_plano": filas}
    (salida / "comparacion.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(filas)} pares · dHash medio {resumen['dhash_medio']} · paleta media {resumen['paleta_media']} · "
          f"duración fuera de ±2 cuadros: {fuera or 'ninguno'}")
    print(f"→ {salida}")
    if args.estricto and fuera:
        sys.exit(1)


def _media(vals):
    v = [x for x in vals if x is not None]
    return round(sum(v) / len(v), 3) if v else None


def _hoja(items, out, Image, ImageDraw, ancho=200, cols=2):
    celdas = []
    for n, ref, nuestro, fila in items:
        ims = []
        for src in (ref, nuestro):
            if src:
                im = Image.open(src).convert("RGB")
                ims.append(im.resize((ancho, round(im.height * ancho / im.width))))
            else:
                ims.append(Image.new("RGB", (ancho, ancho * 16 // 9), (60, 60, 60)))
        celdas.append((n, ims, fila))
    if not celdas:
        return None
    alto = max(im.height for _, ims, _ in celdas for im in ims) + 34
    w_celda = 2 * ancho + 18
    filas_n = (len(celdas) + cols - 1) // cols
    hoja = Image.new("RGB", (cols * w_celda + 8, filas_n * alto + 8), (30, 30, 30))
    dr = ImageDraw.Draw(hoja)
    for i, (n, ims, f) in enumerate(celdas):
        x, y = 8 + (i % cols) * w_celda, 8 + (i // cols) * alto
        dr.text((x, y), f"{n}  ref | nuestro  dHash {f['dhash']}  paleta {f['paleta']}  Δ{f['dif_cuadros']}f", fill=(235, 235, 235))
        for j, im in enumerate(ims):
            hoja.paste(im, (x + j * (ancho + 4), y + 16))
    hoja.save(out, quality=85)
    return out


def _apilar(ref_video, nuestro, fuente, out, fps):
    """Video apilado: referencia arriba, el nuestro abajo, 540 de ancho cada uno, con el tramo y el recorte de la referencia."""
    import analisis_ref as A
    ini, fin, crop = fuente.get("ini"), fuente.get("fin"), fuente.get("crop")
    pre = []
    if ini is not None:
        pre += ["-ss", str(ini)]
    if fin is not None:
        pre += ["-t", str(fin - (ini or 0))]
    vf_ref = (f"crop={crop}," if crop else "") + f"fps={fps},scale=540:-2,setsar=1[a]"
    cmd = [A._bin("ffmpeg"), "-v", "error", "-y", *pre, "-i", str(ref_video), "-i", str(nuestro),
           "-filter_complex", f"[0:v]{vf_ref};[1:v]fps={fps},scale=540:-2,setsar=1[b];[a][b]vstack=inputs=2:shortest=1[v]",
           "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "26", "-pix_fmt", "yuv420p", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        print("Aviso: no pude apilar el video: " + r.stderr[-200:])
        return None
    return out
