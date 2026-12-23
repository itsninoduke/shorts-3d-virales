"""build_shots.py — arma y renderiza UN plano de un short dentro de Blender.

Lo llama pipeline/render.py (no hace falta correrlo a mano):

  blender -b scene_lowpoly_base.blend -P build_shots.py -- \\
      --short shorts/brazo-dormido --shot 3 --mode still \\
      --out shorts/brazo-dormido/stills --res 270 480 --fps 30 --samples 8

- Lee shorts/<slug>/shots.json (tiempos) y shorts/<slug>/escenas.py (qué se ve).
- escenas.py define una función por plano: plano_1(kit, shot), plano_2(kit, shot)...
  (o un dict PLANOS = {1: funcion, ...}).
- mode still  -> un PNG por plano (stills/shot_03.png) en la fracción shot["still_u"] (0.6 por defecto)
- mode frames -> todos los frames del plano con numeración GLOBAL (frames/frame_0001.png ...)
- mode carteles -> sin render: solo proyecta los carteles con texto a carteles.json (cartoon; frames ya lo hace)
"""
import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_lowpoly as kit  # noqa: E402


def args_blender():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--short", required=True)
    ap.add_argument("--shot", type=int, required=True)
    ap.add_argument("--mode", choices=["still", "frames", "carteles"], default="still")
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", type=int, nargs=2, required=True, metavar=("ANCHO", "ALTO"))
    ap.add_argument("--fps", type=int, required=True, help="sale del JSON del formato (lo pasa render.py)")
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--engine", required=True, choices=["EEVEE", "CYCLES", "eevee", "cycles"])
    ap.add_argument("--format", default="low-poly", dest="fmt")
    ap.add_argument("--estilo", choices=["actual", "psx", "cartoon", "corte", "premium"], default="actual")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--dispositivo", choices=["auto", "optix", "metal", "cpu"], default="auto")
    ap.add_argument("--benchmark", help="JSON de medición de un solo cuadro")
    ap.add_argument("--cuadros", default="", help="frames: renderiza solo estos números de cuadro (1081,1212), uno por archivo")
    ap.add_argument("--cada", type=int, default=1, help="render de 1 de cada N cuadros (vista previa 1 fps = 30)")
    return ap.parse_args(argv)


def cargar_escenas(short_dir: Path):
    path = short_dir / "escenas.py"
    if not path.exists():
        sys.exit(f"Falta {path}: escribe una función plano_N(kit, shot) por plano.")
    spec = importlib.util.spec_from_file_location("escenas", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ajustes_render(a):
    s = bpy.context.scene
    if a.fmt == "cartoon":
        motor = (a.engine,) if kit.__name__ == "kit_toon" else ()   # el kit simple es siempre EEVEE
        print("AJUSTES", kit.ajustes_cartoon(tuple(a.res), a.samples, *motor))
        s.render.fps = a.fps
        return
    if a.fmt in ("roblox", "roblox-premium"):
        s.render.fps = a.fps
        return
    if a.estilo == "psx":
        s.render.fps = a.fps
        return  # El preset se aplica después de crear luces y materiales del plano.
    if a.estilo == "premium":   # luz, lente y motor los pone kit_premium.acabado tras la función del plano
        s.render.fps = a.fps
        s.render.resolution_x, s.render.resolution_y = a.res
        s.render.resolution_percentage = 100
        s.render.image_settings.file_format = "PNG"
        s.render.image_settings.color_mode = "RGB"
        return
    s.render.engine = "BLENDER_EEVEE" if a.engine.upper() == "EEVEE" else "CYCLES"
    s.render.resolution_x, s.render.resolution_y = a.res
    s.render.resolution_percentage = 100
    s.render.fps = a.fps
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.film_transparent = False
    s.render.filter_size = 0.75
    if s.render.engine == "BLENDER_EEVEE":
        s.eevee.taa_render_samples = a.samples
        if hasattr(s.eevee, "use_raytracing"):
            s.eevee.use_raytracing = False
    else:
        s.cycles.samples = a.samples
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"


def main():
    global kit
    a = args_blender()
    if a.fmt == "roblox":
        if a.estilo == "psx":
            raise ValueError("Roblox se renderiza nativo; no admite estilo psx")
        if (Path(a.short).resolve() / "roblox_pro").exists():
            import kit_roblox_pro as kit_roblox   # W21: sala real, R6 con ropa 585x559, caras con vida
        else:
            import kit_roblox
        kit = kit_roblox
    if a.fmt == "roblox-premium":
        import kit_roblox_mundo
        kit = kit_roblox_mundo
    if a.fmt == "cartoon":
        # W70: short.json (armar_short.py) = acabado toon; un escenas.py con plano_N(k, shot) usa el kit simple.
        if (Path(a.short).resolve() / "short.json").exists():
            import kit_toon
            kit = kit_toon
        else:
            import kit_cartoon
            kit = kit_cartoon
    if a.fmt == "3d-documental":
        import kit_doc
        kit = kit_doc
    if a.fmt == "3d-animado":
        import kit_3danim
        kit = kit_3danim
    if a.fmt == "informacional-corte":
        import kit_corte
        kit = kit_corte
    short_dir = Path(a.short).resolve()
    shots = json.loads((short_dir / "shots.json").read_text(encoding="utf-8"))
    shot = next((x for x in shots if int(x.get("id", x.get("index", -1) + 1)) == a.shot), None)
    if shot is None:
        sys.exit(f"El plano {a.shot} no está en shots.json")

    escenas = cargar_escenas(short_dir)
    planos = getattr(escenas, "PLANOS", None) or {}
    fn = planos.get(a.shot) or getattr(escenas, f"plano_{a.shot}", None)
    if fn is None:
        sys.exit(f"escenas.py no tiene plano_{a.shot}(kit, shot)")

    if a.fmt not in ("3d-documental", "3d-animado", "informacional-corte"):
        ajustes_render(a)
    kit.limpiar()
    if a.fmt in ("roblox", "roblox-premium"):
        kit.iniciar(shot, a.fps, assets=short_dir / "assets/roblox")
    elif a.fmt == "informacional-corte":
        kit.iniciar(shot, a.fps, assets=short_dir / "humanos")
    else:
        kit.iniciar(shot, a.fps)
    if a.estilo == "premium":
        import kit_premium
        kit_premium.preparar(short_dir)
    fn(kit, shot)
    if a.fmt == "roblox":
        if hasattr(kit, "ajustes_pro"):
            kit.ajustes_pro(16 if a.mode == 'still' else a.samples)  # 16 stills / 24 final
        else:
            kit.ajustes_roblox(max(32, a.samples))
    if a.fmt == "roblox-premium":
        clay = any(getattr(h, "__name__", "") == "a_arcilla" for h in bpy.app.handlers.render_pre)
        kit.ajustes_mundo(8 if clay else a.samples, (540, 720) if clay else tuple(a.res))
    if a.fmt == "3d-documental":
        kit.ajustes_doc(tuple(a.res), a.fps, max(64, a.samples))
    hardware = None
    if a.fmt == "3d-animado":
        hardware = kit.ajustes_3danim(preview=a.preview, resolucion=1080 if a.preview else a.res[0],
                                     muestras=96 if a.preview else a.samples, dispositivo=a.dispositivo)
    if a.fmt == "informacional-corte":
        clay = any(getattr(h, "__name__", "") == "a_arcilla" for h in bpy.app.handlers.render_pre)   # etapa_clay.py va antes con -P
        hardware = kit.ajustes_corte(preview=a.preview, resolucion=a.res[0], muestras=a.samples,
                                     dispositivo=a.dispositivo, clay=clay)
        for linea in (f"CORTE_GPU {hardware['backend']} {hardware['devices']}",):
            print(linea)
    if a.estilo == "psx":
        kit.ajustes_psx(shot.get("luz", "sala"))
        if a.engine.upper() == "CYCLES":
            kit.psx_cycles(a.samples, "CPU" if a.dispositivo == "cpu" else "OPTIX")

    if a.estilo == "premium":
        kit_premium.acabado(shot, a.samples)

    if hasattr(kit, "poses_camara"):          # qa_camara lee camara.json: se funde por plano (un proceso por plano)
        cj = short_dir / "camara.json"
        try:
            datos = json.loads(cj.read_text(encoding="utf-8")) if cj.exists() else {"fps": a.fps, "planos": {}}
        except ValueError:
            datos = {"fps": a.fps, "planos": {}}
        datos["planos"].update({str(k): v for k, v in kit.poses_camara().items()})
        cj.write_text(json.dumps(datos), encoding="utf-8")
    if hasattr(kit, "etiquetas_log"):         # sfx_plan: un golpe suave por etiqueta (informacional-corte)
        ej = short_dir / "etiquetas.json"
        try:
            ed = json.loads(ej.read_text(encoding="utf-8")) if ej.exists() else {"planos": {}}
        except ValueError:
            ed = {"planos": {}}
        ed["planos"].update({str(k): v for k, v in kit.etiquetas_log().items()})
        ej.write_text(json.dumps(ed), encoding="utf-8")
    s = bpy.context.scene
    s.frame_start = int(shot["start_frame"])
    s.frame_end = int(shot["end_frame"])
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    if a.fmt == "cartoon" and a.mode != "still" and not a.benchmark:   # los subtítulos esquivan los carteles
        import carteles
        carteles.exportar(s, short_dir / "carteles.json", a.shot)
    if a.mode == "carteles":
        print(f"PLANO_OK {a.shot} carteles frames {s.frame_start}-{s.frame_end}")
        return

    if a.mode == "still" or a.benchmark:
        s.frame_set(kit.f(float(shot.get("still_u", 0.6))))
        s.render.filepath = str(out / f"shot_{a.shot:02d}.png")
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        elapsed = time.perf_counter() - t0
        if a.benchmark:
            if hardware is None:
                raise ValueError("--benchmark requiere --format 3d-animado")
            sys.path.insert(0, str(HERE.parent / "pipeline"))
            from estimate_3danim import fingerprint
            measurement = {**hardware, "seconds_per_frame": elapsed, "shot": a.shot,
                           "frame": s.frame_current, "input_fingerprint": fingerprint(short_dir)}
            Path(a.benchmark).write_text(json.dumps(measurement, indent=2), encoding="utf-8")
        # Revisión geométrica del still: piezas de personaje separadas (stills_check la lee).
        sueltas = kit.revisar_personajes()
        (out / f"shot_{a.shot:02d}.check.json").write_text(
            json.dumps({"shot": a.shot, "piezas_separadas": sueltas,
                        **(kit.medir_cuadro() if hasattr(kit, "medir_cuadro") else {})}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        for m in sueltas:
            print(f"PIEZA_SEPARADA {a.shot}: {m}")
    else:
        # Antes del render largo: piezas separadas al inicio, mitad y final del plano.
        for u in (0.0, 0.5, 1.0):
            s.frame_set(kit.f(u))
            for m in kit.revisar_personajes():
                print(f"AVISO PIEZA_SEPARADA plano {a.shot} u={u}: {m}")
        if a.cuadros:   # solo los cuadros que faltaron (recibir da la lista exacta); mismo nombre que el render completo
            for fr in sorted({int(x) for x in a.cuadros.split(",") if x.strip()}):
                if s.frame_start <= fr <= s.frame_end:
                    s.frame_set(fr)
                    s.render.filepath = str(out / f"frame_{fr:04d}")
                    bpy.ops.render.render(write_still=True)
        else:
            s.frame_set(s.frame_start)
            s.frame_step = max(1, a.cada)
            s.render.filepath = str(out / "frame_")
            bpy.ops.render.render(animation=True)
    print(f"PLANO_OK {a.shot} {a.mode} frames {s.frame_start}-{s.frame_end}")


if __name__ == "__main__":
    main()
