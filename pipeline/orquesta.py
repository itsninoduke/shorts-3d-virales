"""Orquestación de W08b: `todo`, cola y lote. Todo se ejecuta a través de `ejecutar(argumentos) -> código`, así se prueba sin Blender."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
# voz -> cortar -> planos -> stills -> [revisar] -> render (con audio en paralelo) -> armar
SECUENCIA = ("voz", "cortar", "planos", "stills", "revisar", "render", "audio", "armar")
PARALELO = ("render", "audio")       # el audio (música, SFX, subtítulos) no depende de los cuadros
ARCHIVO_COLA = "cola.json"


def ejecutor_studio(cwd=None):
    def run(args):
        sys.stdout.flush()
        return subprocess.run([sys.executable, str(HERE / "studio.py"), *args], cwd=cwd).returncode
    return run


def pasos_pendientes(steps, hecho):
    """Pasos de SECUENCIA que el formato usa y todavía no están hechos."""
    return [s for s in SECUENCIA if s in steps and not hecho(s)]


def correr_todo(slug, steps, hecho, ejecutar, modo="calidad", sin_aprobacion=False):
    """Corre lo que falta. Devuelve {"orden": [...], "hecho": bool, "fallo": paso|None, "paralelo": bool}."""
    pend = pasos_pendientes(steps, hecho)
    orden, paralelo = [], False

    def comando(paso):
        extra = []
        if paso == "render":
            extra = ["--modo", modo] + (["--sin-aprobacion"] if sin_aprobacion else [])
        if paso == "armar" and sin_aprobacion:
            extra = ["--sin-aprobacion"]
        return [paso, slug, *extra]

    i = 0
    while i < len(pend):
        paso = pend[i]
        if paso == "revisar":     # revisor independiente: no se automatiza; solo avanza si ya pasó
            if not hecho("revisar"):
                return {"orden": orden, "hecho": False, "fallo": "revisar", "paralelo": paralelo,
                        "motivo": "falta el visto del revisor independiente: studio.py revisar " + slug}
            i += 1
            continue
        if pend[i:i + 2] == list(PARALELO):
            paralelo = True
            with ThreadPoolExecutor(2) as pool:
                futs = {p: pool.submit(ejecutar, comando(p)) for p in PARALELO}
            for p, f in futs.items():
                orden.append(p)
                if f.result():
                    return {"orden": orden, "hecho": False, "fallo": p, "paralelo": True, "motivo": f"{p} salió con error"}
            i += 2
            continue
        orden.append(paso)
        if ejecutar(comando(paso)):
            return {"orden": orden, "hecho": False, "fallo": paso, "paralelo": paralelo, "motivo": f"{paso} salió con error"}
        i += 1
    return {"orden": orden, "hecho": True, "fallo": None, "paralelo": paralelo}


def leer_cola(base):
    f = Path(base) / ARCHIVO_COLA
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


def guardar_cola(base, cola):
    (Path(base) / ARCHIVO_COLA).write_text(json.dumps(cola, ensure_ascii=False, indent=2), encoding="utf-8")


def cola_add(base, slug, modo="calidad"):
    cola = leer_cola(base)
    if any(c["slug"] == slug and c["estado"] == "pendiente" for c in cola):
        raise ValueError(f"{slug} ya está en la cola")
    cola.append({"slug": slug, "modo": modo, "estado": "pendiente",
                 "agregado": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    guardar_cola(base, cola)
    return cola


def cola_run(base, correr, limite=None):
    """Procesa pendientes en orden. `correr(item)` devuelve el dict de correr_todo. Un fallo no corta el resto."""
    cola = leer_cola(base)
    hechos = 0
    for item in cola:
        if item["estado"] != "pendiente":
            continue
        if limite is not None and hechos >= limite:
            break
        hechos += 1
        try:
            res = correr(item)
        except (OSError, ValueError, SystemExit) as exc:
            res = {"hecho": False, "fallo": "excepción", "motivo": str(exc)}
        item["estado"] = "hecho" if res["hecho"] else "fallo"
        item["motivo"] = "" if res["hecho"] else res.get("motivo", "")
        item["fin"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        guardar_cola(base, cola)
    return cola


def procesar(studio, base, limite=None, sin_aprobacion=False):
    """Corre la cola con `todo` por short usando el contexto `studio`."""
    def correr(item):
        d = studio.slug_dir(item["slug"])
        return correr_todo(item["slug"], studio.project_format(d)["steps"], lambda s: studio.step_done(d, s),
                           ejecutor_studio(str(base)), item.get("modo", "calidad"), sin_aprobacion)
    return cola_run(base, correr, limite)


def mostrar(cola):
    if not cola:
        print("Cola vacía. Añade un short: studio.py cola add <slug>")
    for c in cola:
        print(f"  {c['estado']:9s} {c['slug']:24s} {c['modo']}" + (f"  — {c['motivo']}" if c.get("motivo") else ""))
