"""Corredor de planos.

  blender -b -P render_pro.py -- <modulo> <planos> <salida> [--muestras N] [--escala X] [--cuadros a,b,c | --momentos 3 | --salto 3] [--parte i/n]

`planos`: «todos», «01,03b» o «05-12». Cada cuadro sale como <salida>/<plano>/<cuadro global>.png.
"""
import importlib, json, os, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import rodaje as ro


def opcion(a, nombre, defecto=None):
    return a[a.index(nombre) + 1] if nombre in a else defecto


def elegir(texto):
    ids = sorted(ro.PLANOS)
    if texto == "todos":
        return ids
    out = []
    for q in texto.split(","):
        if "-" in q:
            x, y = q.split("-"); out += [i for i in ids if x <= i <= y + "z"]
        else:
            out += [i for i in ids if i == q] or [i for i in ids if i.rstrip("abcdefgh") == q]
    return out


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    importlib.import_module(a[0])
    ids, salida = elegir(a[1]), a[2]
    mu, esc = int(opcion(a, "--muestras", 48)), float(opcion(a, "--escala", 1.0))
    parte = opcion(a, "--parte")
    os.makedirs(salida, exist_ok=True)
    hoja = {i: {"g0": round(p["ini"] * ro.FPS), "n": round(p["fin"] * ro.FPS) - round(p["ini"] * ro.FPS), "clima": p.get("clima", "dia"), "franja": p.get("franja")} for i, p in ro.PLANOS.items()}
    tmp = os.path.join(salida, f".planos_{os.getpid()}.json"); json.dump(hoja, open(tmp, "w", encoding="utf-8"), indent=1); os.replace(tmp, os.path.join(salida, "planos.json"))
    fallos = 0
    for i in ids:
        p = ro.PLANOS[i]; t0 = time.time()
        try:
            t = ro.Toma(**{**{k: v for k, v in p.items() if k != "f"}, "muestras": p.get("muestras", mu) if mu >= 40 else mu, "escala": esc})
            p["f"](t); t.cerrar()
        except Exception:
            print(f"FALLO {i}\n{traceback.format_exc()}", flush=True); fallos += 1; continue
        tm = time.time() - t0; t0 = time.time()
        if opcion(a, "--cuadros"):
            cs = [int(c) for c in opcion(a, "--cuadros").split(",")]
        elif opcion(a, "--momentos"):
            k = int(opcion(a, "--momentos")); cs = sorted({min(t.n, max(1, round(1 + (t.n - 1) * (j + .5) / k))) for j in range(k)}) if k > 1 else [t.n // 2]
        else:
            cs = list(range(1, t.n + 1, int(opcion(a, "--salto", 1))))
        if parte:
            x, y = map(int, parte.split("/")); cs = cs[x::y]
        d = os.path.join(salida, i); os.makedirs(d, exist_ok=True); hechos = 0
        for c in cs:
            ruta = os.path.join(d, f"{t.g0 + c - 1:05d}.png")
            if os.path.exists(ruta) and "--rehacer" not in a:
                continue
            t.poner(c)
            t.s.render.filepath = ruta + ".tmp.png"
            bpy.ops.render.render(write_still=True); os.replace(ruta + ".tmp.png", ruta); hechos += 1
        print(f"PLANO {i} montaje {tm:.1f} s, {hechos} cuadros en {time.time() - t0:.1f} s", flush=True)
    print(f"FIN {len(ids)} planos, {fallos} fallos", flush=True)


main()
