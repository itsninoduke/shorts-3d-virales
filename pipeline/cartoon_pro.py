#!/usr/bin/env python3
"""Cartoon de acabado completo: `"formato": "cartoon"` con `"perfil": "pro"` en meta.json.

La película se escribe en shorts/<slug>/planos.py, una función por plano:

    @plano("07", 8.90, 10.35, lugar="arcén", tipo="medio", camara="dolly", que="Qué se tiene que entender en la foto")
    def p07(t): ...

y la dibuja el motor de blender/pro. Este módulo atiende a ese short dentro de studio.py con los mismos comandos,
controles y sello que los demás formatos:

    shot_plan   planos.py + words.json -> shots.json y plan_check
    stills      un cuadro de cada plano, ya revelado -> stills/shot_NN.png
    clay        la película entera en borrador, con voz -> clay.mp4, y las hojas de movimiento y cortes -> clay/hojas/
    render      todos los cuadros, con todas las GPU de la máquina -> frames/ y su sello
    audio       sonido_pro.json -> mix.wav
    armar       revelado, subtítulos y codificación -> <slug>_final.mp4 y subs.srt
    recibir     lo que devuelve la caja de la nube, con el sello comprobado
"""
import ast
import json
import os
import queue
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
MOTOR = RAIZ / "blender" / "pro"
FPS = 30
MUESTRAS = 64
ALTO = {"1080": (1080, 1920), "1440": (1440, 2560), "2k": (1440, 2560)}


# ------------------------------------------------------------------ el guion de planos
def leer_planos(archivo):
    """Planos de planos.py sin ejecutarlo: lee los valores escritos en cada decorador @plano."""
    arbol = ast.parse(Path(archivo).read_text(encoding="utf-8"), filename=str(archivo))
    out = []
    for f in ast.walk(arbol):
        if not isinstance(f, ast.FunctionDef):
            continue
        for d in f.decorator_list:
            if not (isinstance(d, ast.Call) and getattr(d.func, "id", getattr(d.func, "attr", "")) == "plano"):
                continue
            try:
                if any(k.arg is None for k in d.keywords):
                    raise ValueError("no se admite **")
                num, ini, fin = (ast.literal_eval(x) for x in d.args[:3])
                extra = {k.arg: ast.literal_eval(k.value) for k in d.keywords}
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{Path(archivo).name}:{d.lineno}: @plano solo admite valores escritos a mano ({exc})") from None
            out.append({"plano": num, "ini": float(ini), "fin": float(fin), "fuente": ast.unparse(f), **extra})
    if not out:
        raise ValueError(f"{archivo}: no hay ninguna función con @plano(número, inicio, fin, …)")
    return sorted(out, key=lambda p: (p["ini"], p["plano"]))


def tomas(planos):
    """Agrupa las franjas que comparten tramo (pantalla partida) en una sola toma del montaje."""
    out = []
    for p in planos:
        if p.get("franja") and out and out[-1][0].get("franja") and out[-1][0]["ini"] == p["ini"]:
            out[-1].append(p)
        else:
            out.append([p])
    return out


def a_shots(planos, palabras, refs=None):
    """shots.json a partir del guion de planos: tiempos, cuadros, palabras que se oyen y lo que debe verse."""
    out = []
    for i, grupo in enumerate(tomas(planos), 1):
        p = grupo[0]
        a, b = p["ini"], max(q["fin"] for q in grupo)
        dentro = [k for k, w in enumerate(palabras) if a <= (float(w["start"]) + float(w["end"])) / 2 < b]
        s = {"id": i, "plano": "+".join(q["plano"] for q in grupo), "start_s": round(a, 3), "end_s": round(b, 3),
             "start_frame": round(a * FPS) + 1, "end_frame": round(b * FPS), "n_frames": round(b * FPS) - round(a * FPS),
             "start_word": dentro[0] if dentro else None, "end_word": dentro[-1] if dentro else None,
             "description": p.get("que", ""), "lugar": p.get("lugar"), "tipo": p.get("tipo"), "camara": p.get("camara", "dolly"),
             "clima": p.get("clima", "dia")}
        for k in ("angulo", "continuidad"):
            if k in p:
                s[k] = p[k]
        if refs and refs.get(i):
            s["ref"] = refs[i]
        out.append(s)
    return out


def comprobar_guion(planos):
    """Errores de planos.py que el motor no perdona: huecos, solapes y planos sin descripción."""
    errs, t = [], 0.0
    for grupo in tomas(planos):
        p, ids = grupo[0], "+".join(q["plano"] for q in grupo)
        if abs(p["ini"] - t) > 1e-6:
            errs.append(f"plano {ids}: empieza en {p['ini']:.2f} s y el anterior acaba en {t:.2f} s")
        t = max(q["fin"] for q in grupo)
        if t <= p["ini"]:
            errs.append(f"plano {ids}: dura {t - p['ini']:.2f} s")
        fuera = [q["plano"] for q in grupo if "foto" in q and not q["ini"] <= q["foto"] < q["fin"]]
        if fuera:
            errs.append(f"plano {', '.join(fuera)}: `foto` tiene que caer dentro del plano")
        falta = [k for k in ("lugar", "tipo", "que") if not p.get(k)]
        if falta:
            errs.append(f"plano {ids}: falta {', '.join(falta)} en su @plano")
    return errs


# ------------------------------------------------------------------ render repartido
def tarjetas():
    """[(índice, GB)] de las NVIDIA de la máquina; [] si no hay."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return []
    filas = [x.split(",") for x in r.stdout.splitlines() if "," in x]
    return [(a.strip(), float(b) / 1024) for a, b in filas] if r.returncode == 0 else []


def trabajos(planos, trozo=18):
    """Parte los planos largos para que ninguna GPU se quede con el último plano entero: [(plano, 'i/n', cuadros)]."""
    out = []
    for p in planos:
        n = round(p["fin"] * FPS) - round(p["ini"] * FPS)
        k = max(1, round(n / trozo))
        out += [(p["plano"], f"{i}/{k}", len(range(i, n, k))) for i in range(k)]
    return sorted(out, key=lambda x: -x[2])


def entorno(short):
    e = {**os.environ, "PYTHONPATH": os.pathsep.join([str(short), str(MOTOR), str(AQUI)])}
    e.pop("OCIO", None)
    for var, carpeta in (("CARTOON_PRO_LIB", "cartoon-pro"), ("CARTOON_CC0", "cartoon-cc0"), ("CARTOON_FUENTES", "fonts")):
        if var not in e and (RAIZ / "recursos" / carpeta).is_dir():
            e[var] = str(RAIZ / "recursos" / carpeta)
    return e


def orden(blender, short, plano, salida, muestras, escala, *extra):
    preparar = f"import sys; sys.path[:0] = [{str(short)!r}, {str(MOTOR)!r}]"
    return [blender, "-b", "--factory-startup", "--python-expr", preparar, "-P", str(MOTOR / "render_pro.py"), "--",
            "planos", plano, str(salida), "--muestras", str(muestras), "--escala", f"{escala:.5f}", *extra]


def momento(p):
    """Opción de render_pro para la foto de un plano: el segundo `foto` de su @plano o, si no trae, el cuadro del medio."""
    return ("--cuadros", str(round(p["foto"] * FPS) - round(p["ini"] * FPS) + 1)) if "foto" in p else ("--momentos", "1")


def medio(p):
    """Opción de render_pro para el cuadro del medio de un plano: el que abre el revisor cuando la película ya está dibujada."""
    a, b = round(p["ini"] * FPS), round(p["fin"] * FPS)
    return "--cuadros", str((a + 1 + b) // 2 - a)


def dibujar(short, planos, salida, blender, muestras, escala, extra=(), partir=True, procesos=None, al_acabar=None):
    """Reparte los planos entre las GPU con reintentos. Devuelve la lista de trabajos que no salieron.
    `al_acabar(plano)` se llama cuando ya están todas las partes de un plano."""
    gpus = tarjetas() or [(None, 8)]
    por = procesos or max(1, min(5, int(min(g for _, g in gpus) // 7)))
    cola, de = queue.Queue(), {p["plano"]: p for p in planos}
    lista = trabajos(planos) if partir else [(p["plano"], "0/1", 1) for p in planos]
    for t in lista:
        cola.put(t)
    salida.mkdir(parents=True, exist_ok=True)
    total, hechos, perdidos, t0, candado = len(lista), [0], [], time.time(), threading.Lock()
    restan = {q: sum(1 for x in lista if x[0] == q) for q in de}

    def obrero(gpu, espera):
        time.sleep(espera)
        env = entorno(short)
        if gpu is not None:
            env["CUDA_VISIBLE_DEVICES"] = gpu
        while True:
            try:
                plano, parte, _ = cola.get_nowait()
            except queue.Empty:
                return
            mas = [*(extra(de[plano]) if callable(extra) else extra)] + ([] if parte == "0/1" else ["--parte", parte])
            for _ in range(3):
                r = subprocess.run(orden(blender, short, plano, salida, muestras, escala, *mas), env=env, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
                bien = any(x.startswith("FIN") and " 0 fallos" in x for x in r.stdout.splitlines())
                if bien:
                    break
            with candado:
                hechos[0] += 1
                if not bien:
                    perdidos.append(f"{plano}:{parte}")
                    (salida / f"fallo_{plano}.log").write_text((r.stdout + r.stderr)[-6000:], encoding="utf-8")
                else:
                    restan[plano] -= 1
                    if not restan[plano] and al_acabar:
                        al_acabar(plano)
                print(f"  {time.time() - t0:5.0f} s  {hechos[0]}/{total}  plano {plano} {parte}{'' if bien else '  FALLA'}", flush=True)

    hilos = [threading.Thread(target=obrero, args=(g, (k * len(gpus) + i) * 1.2)) for k in range(por) for i, (g, _) in enumerate(gpus)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return perdidos


def faltan_cuadros(planos, carpeta):
    """{plano: [cuadros globales]} que no están en la carpeta."""
    out = {}
    for p in planos:
        g0, g1 = round(p["ini"] * FPS), round(p["fin"] * FPS)
        f = [g for g in range(g0, g1) if not (carpeta / p["plano"] / f"{g:05d}.png").is_file()]
        if f:
            out[p["plano"]] = f
    return out


# ------------------------------------------------------------------ comandos
def _blender(studio):
    import render
    return render.find_blender(studio.load_config().get("blender_bin", "blender"))


def _elegidos(planos, texto):
    """Planos de los números de toma pedidos (`all` o «3,7»)."""
    if texto in (None, "all"):
        return planos
    quiero = {int(x) for x in str(texto).split(",") if x.strip()}
    return [p for i, g in enumerate(tomas(planos), 1) if i in quiero for p in g]


def _palabras(d):
    w = json.loads((d / "words.json").read_text(encoding="utf-8"))
    return w.get("words", w) if isinstance(w, dict) else w


def shot_plan(studio, args, d, meta, planos):
    errs = comprobar_guion(planos)
    if errs:
        sys.exit("FALLA planos.py:\n  - " + "\n  - ".join(errs[:20]))
    refs = {}
    if meta.get("calco") and (d / "ref").is_dir():
        for i in range(1, len(tomas(planos)) + 1):
            f = next((x for x in (d / "ref" / f"p{i:02d}.jpg", d / "ref" / f"p{i:02d}.png") if x.is_file()), None)
            if f:
                refs[i] = f.relative_to(d).as_posix()
    shots = a_shots(planos, _palabras(d), refs)
    (d / "shots.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"shots.json: {len(shots)} planos desde planos.py")
    studio.mark_time(args.slug, "planos_done")
    rc = studio.run_script("plan_check.py", [str(d)])
    studio.mark_time(args.slug, "plan_check_pass" if rc == 0 else "plan_check_fail")
    sys.exit(rc)


def stills(studio, args, d, meta, planos):
    studio.check_prereqs(args.slug, "stills")
    w, h = ALTO[str(meta.get("resolution", "1080"))]
    elegidos = _elegidos(planos, args.shots)
    fuera = d / "stills"
    fuera.mkdir(exist_ok=True)
    studio.mark_time(args.slug, "stills_start")
    # El revisor del final abre el cuadro del medio. Si `foto` enseña otro momento, ese cuadro se saca aparte para verlo antes de pagar la película.
    aparte = [p for g in tomas(planos) if any(p in elegidos and "foto" in p and momento(p) != medio(p) for p in g) for p in g]
    (fuera / "medio").mkdir(exist_ok=True)
    for i, g in enumerate(tomas(planos), 1):
        if g[0] in elegidos:
            (fuera / "medio" / f"shot_{i:02d}.png").unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        for cuales, cuadro, destino in ((elegidos, momento, fuera), (aparte, medio, fuera / "medio")):
            if not cuales:
                continue
            crudo = Path(tmp) / destino.name
            perdidos = dibujar(d, cuales, crudo, _blender(studio), getattr(args, "muestras", None) or MUESTRAS, w / 1080, cuadro, partir=False)
            if perdidos:
                for f in crudo.glob("fallo_*.log"):
                    shutil.copy2(f, d / f.name)
                sys.exit(f"FALLA: no salieron los planos {', '.join(perdidos)}; mira {d}/fallo_<plano>.log")
            _revelar_fotos(planos, cuales, crudo, destino, (w, h))
    studio.mark_time(args.slug, "stills_done")
    if aparte:
        print(f"  En {fuera / 'medio'}, el cuadro del medio de los planos cuya `foto` es otro momento: es el que puntúa el revisor del final. Míralo también")
    print(f"  {len(list(fuera.glob('*.png')))} fotos en {fuera}\n  Siguiente: mira cada foto y corre los controles: studio.py revisar {args.slug}")


def _revelar_fotos(planos, elegidos, cruda, fuera, tam):
    import acabado_pro as ap
    nums = {p["plano"] for p in elegidos}
    for i, grupo in enumerate(tomas(planos), 1):
        if grupo[0]["plano"] not in nums:
            continue
        fotos = {p["plano"]: next(iter(sorted((cruda / p["plano"]).glob("*.png"))), None) for p in grupo}
        if len(grupo) > 1:
            fr = [(p["plano"], str(fotos[p["plano"]]), p["franja"][1], p["franja"][2]) for p in sorted(grupo, key=lambda x: x["franja"][0])]
            img = ap.franjas(ap.leer(fr[0][1], *tam), 0, max(p["fin"] for p in grupo), fr, tam)
        else:
            img = ap.leer(fotos[grupo[0]["plano"]], *tam)
        img = ap.afilar(ap.revelar(img, grupo[0].get("clima", "dia"), i))
        ap.escribir_png(fuera / f"shot_{i:02d}.png", (img[..., ::-1] * 255 + .5).astype("uint8"))


def clay(studio, args, d, meta, planos):
    """Animática: la película entera con poca resolución, montada con la voz, y sus hojas de movimiento y de cortes.
    Con GPU NVIDIA salen todos los cuadros (un salto de pose dura uno solo); sin ella, uno de cada tres."""
    if getattr(args, "medir", False) or getattr(args, "motivo", None):
        return False
    crudo = d / "clay" / "pro"
    elegidos = _elegidos(planos, args.shots)
    todos = bool(tarjetas())
    salto = () if todos else ("--salto", "3")
    if getattr(args, "dry_run", False):
        for p in elegidos:
            print(shlex.join(orden(str(studio.load_config().get("blender_bin", "blender")), d, p["plano"], crudo, 8, .3, *salto)))
        return True
    if not getattr(args, "solo_ensamblar", False):
        for p in elegidos:
            shutil.rmtree(crudo / p["plano"], ignore_errors=True)
        perdidos = dibujar(d, elegidos, crudo, _blender(studio), 8, .3, salto, partir=todos)
        if perdidos:
            sys.exit(f"FALLA: no salieron los planos {', '.join(perdidos)}")
    sin_dibujar = [p["plano"] for p in planos if not any((crudo / p["plano"]).glob("*.png"))]
    if not sin_dibujar:
        voz = next((d / n for n in ("mix.wav", "voz_cut.wav", "voz.wav") if (d / n).is_file()), None)
        rc = studio.run_script("acabado_pro.py", [str(crudo), str(d / "words.json"), str(voz), "-o", str(d / "clay.mp4"),
                                                  "--ancho", "540", "--crf", "23", "--tolera"])
        (d / "clay.srt").unlink(missing_ok=True)
        if rc:
            sys.exit(rc)
    hojas = d / "clay" / "hojas"
    parcial = hojas.is_dir() and len(elegidos) < len(planos)
    rc = studio.run_script("hojas_pro.py", [str(crudo), str(hojas), *(["--planos", ",".join(p["plano"] for p in elegidos)] if parcial else [])])
    if rc:
        sys.exit(rc)
    if sin_dibujar:                          # una caja nueva con --shots: no hay con qué montar la película
        print(f"Hojas listas: {hojas}\n  Sin clay.mp4: aquí solo están {len(planos) - len(sin_dibujar)} de los {len(planos)} planos. "
              f"El video y la aprobación necesitan el borrador entero (sin --shots)")
        return True
    print(f"clay.mp4 listo: {d / 'clay.mp4'}\n  Siguiente: revisa {hojas} plano a plano (formatos/cartoon-pro.md, «Mira el movimiento») "
          f"y después studio.py aprobar {args.slug}")
    if not todos and not getattr(args, "solo_ensamblar", False):
        print("  Este borrador lleva un cuadro de cada tres: un salto de un solo cuadro no se ve. En la nube (--modo clay) salen todos")
    return True


def _sello(d):
    try:
        return json.loads((d / "frames" / "render.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"shots": {}}


def _anotar_calidad(d, toma, ancho, muestras):
    """Tamaño y muestras de la toma en su sello: mezclar planos de dos calidades no cuenta como «al día»."""
    data = _sello(d)
    data["shots"][str(toma)].update(ancho=ancho, muestras=muestras)
    (d / "frames" / "render.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def tomas_al_dia(d, planos, ancho, muestras):
    """Números de las tomas ya dibujadas con el guion, el código, el kit y la calidad de ahora."""
    import plan_hash
    sellos, kit = _sello(d).get("shots", {}), plan_hash.kit_hash(d)
    shots = json.loads((d / "shots.json").read_text(encoding="utf-8"))
    out = set()
    for i in range(1, len(tomas(planos)) + 1):
        s = sellos.get(str(i), {})
        plano = next((x for x in shots if int(x["id"]) == i), None)
        if (plano and not s.get("forzado") and s.get("kit") == kit and s.get("plano") == plan_hash.shot_hash(plano)
                and s.get("escena") == plan_hash.escena_hash(d, i) and s.get("ancho") == ancho and s.get("muestras") == muestras):
            out.add(i)
    return out


def render(studio, args, d, meta, planos):
    studio.check_prereqs(args.slug, "render")
    studio.exigir_aprobacion(d, args)
    if not args.force:
        pend = [s["id"] for s in studio.gate_specs(studio.project_format(d), "render") if not studio.gate_passed(d, s["id"])]
        if pend:
            sys.exit(f"Gates sin pasar: {', '.join(pend)}. Corre: studio.py revisar {args.slug}")
    else:
        studio.mark_time(args.slug, "render_force_sin_gates")
    w, _ = ALTO[str(meta.get("resolution", "1080"))]
    frames = d / "frames"
    frames.mkdir(exist_ok=True)
    elegidos = _elegidos(planos, args.shots)
    cuadros = [int(c) - 1 for c in (getattr(args, "cuadros", "") or "").split(",") if c.strip()]
    muestras = getattr(args, "muestras", None) or meta.get("muestras", MUESTRAS)
    grupos = dict(enumerate(tomas(planos), 1))
    numero = {p["plano"]: i for i, g in grupos.items() for p in g}
    if cuadros or getattr(args, "cambiados", False):
        al_dia = tomas_al_dia(d, planos, w, muestras)
        if cuadros:             # reparar cuadros sueltos solo vale si el resto del plano salió de este mismo código
            elegidos = [p for p in elegidos if any(round(p["ini"] * FPS) <= g < round(p["fin"] * FPS) for g in cuadros)]
            viejos = sorted({numero[p["plano"]] for p in elegidos} - al_dia)
            if viejos:
                sys.exit(f"Los planos {', '.join(map(str, viejos))} cambiaron o no están sellados: dibújalos enteros con "
                         f"--shots {','.join(map(str, viejos))}")
        else:
            completos = {numero[p["plano"]] for p in planos} - {numero[q] for q in faltan_cuadros(planos, frames)}
            elegidos = [p for p in elegidos if numero[p["plano"]] not in al_dia & completos]
            print(f"  {len({numero[p['plano']] for p in elegidos})} planos por dibujar; los demás siguen al día", flush=True)
        args.shots = ",".join(str(i) for i in sorted({numero[p["plano"]] for p in elegidos}))
        if not elegidos:
            return
    for p in elegidos:
        g0, g1 = round(p["ini"] * FPS), round(p["fin"] * FPS)
        if not cuadros:
            shutil.rmtree(frames / p["plano"], ignore_errors=True)
        for g in cuadros:
            if g0 <= g < g1:
                (frames / p["plano"] / f"{g:05d}.png").unlink(missing_ok=True)
    if args.shots == "all" and not cuadros:
        (frames / studio.RENDER_STAMP).unlink(missing_ok=True)
        for viejo in frames.glob("frame_*.png"):
            viejo.unlink()
    studio.mark_time(args.slug, "render_start")
    t0 = time.time()

    def sellar(plano):          # cada toma se sella al terminar: si la máquina se apaga, `--cambiados` sigue desde ahí
        i = numero[plano]
        if not faltan_cuadros(grupos[i], frames):
            studio.write_render_stamp(d, str(i), forzado=bool(args.force))
            _anotar_calidad(d, i, w, muestras)

    perdidos = dibujar(d, elegidos, frames, _blender(studio), muestras, w / 1080, al_acabar=sellar)
    faltan = faltan_cuadros(elegidos, frames)
    if perdidos or faltan:
        sys.exit(f"FALLA: trabajos perdidos {perdidos}; faltan {sum(map(len, faltan.values()))} cuadros de los planos {', '.join(faltan)}. "
                 "Repite el comando con --cambiados: los planos ya hechos no se tocan")
    studio.mark_time(args.slug, "render_done")
    total = sum(round(p["fin"] * FPS) - round(p["ini"] * FPS) for p in elegidos)
    minutos = (time.time() - t0) / 60
    (d / "tiempos_frames.json").write_text(json.dumps({"slug": args.slug, "cuadros": total, "segundos": round(minutos * 60), "gpus": len(tarjetas()),
                                                       "muestras": muestras, "ancho": w}, indent=1), encoding="utf-8")
    print(f"Render completo: {total} cuadros en {minutos:.1f} min con {len(tarjetas()) or 1} GPU")


def audio(studio, args, d, meta, planos):
    if not (d / "sonido_pro.json").is_file():
        sys.exit(f"Falta {d / 'sonido_pro.json'}: el plan de sonido (ver formatos/cartoon-pro.md)")
    studio.mark_time(args.slug, "audio_start")
    banco = d / "banco"
    rc = studio.run_script("mezcla_pro.py", [str(d), *(["--banco", str(banco)] if banco.is_dir() else [])])
    if rc == 0:
        studio.mark_time(args.slug, "audio_done")
        rc = studio.run_script("qa_audio.py", [str(d)])
    sys.exit(rc)


def armar(studio, args, d, meta, planos):
    studio.exigir_aprobacion(d, args)
    frames, final = d / "frames", studio.final_video(d)
    mezcla = next((d / n for n in ("mix.wav", "voz_cut.wav", "voz.wav") if (d / n).is_file()), None)
    if mezcla is None:
        sys.exit("FALLA: falta mix.wav (studio.py audio)")
    if faltan_cuadros(planos, frames):
        if final.is_file() and (frames / "nube.json").is_file():
            sys.exit(f"{final.name} ya viene montado de la nube. Para cambiar el montaje, repite el render allí")
        sys.exit("FALLA: faltan cuadros en frames/: " + ", ".join(faltan_cuadros(planos, frames)))
    w, _ = ALTO[str(meta.get("resolution", "1080"))]
    studio.mark_time(args.slug, "armar_start")
    mas = [x for f in meta.get("resalta", []) for x in ("--resalta", f)] + [x for s in meta.get("parpadeos", []) for x in ("--parpadeo", str(s))]
    for viejo in frames.glob("frame_*.png"):
        viejo.unlink()
    medios = ",".join(str((s["start_frame"] + s["end_frame"]) // 2) for s in json.loads((d / "shots.json").read_text(encoding="utf-8")))
    rc = studio.run_script("acabado_pro.py", [str(frames), str(d / "words.json"), str(mezcla), "-o", str(final), "--ancho", str(w), "--fotos", medios, *mas])
    if rc:
        sys.exit(rc)
    final.with_suffix(".srt").replace(d / "subs.srt")
    os.utime(final)
    studio.mark_time(args.slug, "armar_done")
    sys.exit(studio.run_script("qa_cartoon.py", [str(final)]))


def recibir(studio, args, d, meta, planos):
    """El .tar de la caja trae fotos o la película ya montada con su sello; aquí se comprueba y se coloca."""
    if args.modo == "clay":
        return False
    permitido = {"stills", "tiempos_stills.json"} if args.modo == "stills" else {"frames", f"{args.slug}_final.mp4", "subs.srt", "tiempos_frames.json"}
    from cmds import recibir as comun
    comun.PERMITIDO[args.modo] = permitido
    try:
        with tarfile.open(args.tar) as tf, tempfile.TemporaryDirectory(dir=d) as tmp:
            miembros = comun._miembros_seguros(tf, args.modo)
            tmp = Path(tmp)
            tf.extractall(tmp, members=miembros)
            if args.modo == "frames":
                sello = json.loads((tmp / "frames" / studio.RENDER_STAMP).read_text(encoding="utf-8"))
                ids = [str(s["id"]) for s in json.loads((d / "shots.json").read_text(encoding="utf-8"))]
                errs = comun._validar_sello(sello, ids)
                faltan = [i for i in ids if i not in sello.get("shots", {})]
                if faltan:
                    errs.append(f"planos sin sellar: {', '.join(faltan)}")
                if not (tmp / f"{args.slug}_final.mp4").is_file():
                    errs.append("no trae la película montada")
                if errs:
                    raise ValueError("; ".join(errs))
                if any((d / "frames").glob("*/*.png")) and not getattr(args, "limpiar", False):
                    raise ValueError("frames/ tiene planos dibujados en esta computadora y esto los sustituye: repite con --limpiar")
                shutil.rmtree(d / "frames", ignore_errors=True)
                shutil.copytree(tmp / "frames", d / "frames")
                (d / "frames" / "nube.json").write_text(json.dumps({"tar": Path(args.tar).name, "recibido": datetime.now(timezone.utc).isoformat()}), encoding="utf-8")
                for n in ("subs.srt", "tiempos_frames.json"):
                    if (tmp / n).is_file():
                        shutil.copy2(tmp / n, d / n)
                shutil.copy2(tmp / f"{args.slug}_final.mp4", studio.final_video(d))
                os.utime(studio.final_video(d))
            else:
                shutil.copytree(tmp / "stills", d / "stills", dirs_exist_ok=True)
    except (tarfile.TarError, ValueError, OSError) as exc:
        sys.exit(f"FALLA: {exc}")
    studio.mark_time(args.slug, f"nube_{args.modo}_recibido")
    print(f"Recibido en {d}. Siguiente: studio.py " + (f"revisar {args.slug}" if args.modo == "stills" else f"qa {args.slug} -> auditar --etapa review -> final"))
    if args.modo == "frames" and getattr(args, "final", False):
        for paso in ("qa", "final"):
            rc = studio.run_script("studio.py", [paso, args.slug], cwd=Path.cwd())
            if rc:
                sys.exit(rc)
    return True


COMANDOS = {"shot_plan": shot_plan, "stills": stills, "clay": clay, "render": render, "audio": audio, "armar": armar, "finish": armar, "recibir": recibir}


def dispatch(studio, args):
    """Entrada desde studio.py: True si este módulo atendió el comando."""
    f = COMANDOS.get(args.command)
    if f is None:
        return False
    d = studio.slug_dir(args.slug)
    if not (d / "planos.py").is_file():
        sys.exit(f"Falta {d / 'planos.py'}: el guion de planos del cartoon pro (copia el de ejemplos/cartoon-pro-demo)")
    sys.path[:0] = [p for p in (str(AQUI),) if p not in sys.path]
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return f(studio, args, d, meta, leer_planos(d / "planos.py")) is not False
