"""Comando auditar (W11): QA por rondas con revisor fresco, parche solo de lo marcado y gate."""
import json
import sys
from pathlib import Path


def register(sub, studio):
    p = sub.add_parser("auditar", help="QA por rondas: hoja numerada -> revisor fresco -> parche -> re-render -> gate")
    p.add_argument("slug")
    p.add_argument("--etapa", choices=["stills", "review"], default="stills",
                   help="stills = previews (nota >= 7); review = cuadros reales del render (plano y película >= 8)")
    p.add_argument("--rondas", type=int, help="máximo de rondas de revisor que quieres usar ahora (tope de la regla: 2)")
    p.add_argument("--parche-cmd", help="con --rondas: comando que arregla SOLO los planos marcados; recibe {planos} y {fixes} (un programa y sus argumentos, sin tuberías ni &&; un argumento o ruta con espacios va ENTERO entre comillas dobles: \"--nota=dos palabras\")")
    p.add_argument("--veredictos", help="con --rondas: JSON de revisor por ronda, separados por coma (para pruebas sin claude)")
    p.add_argument("--final", action="store_true", help="veredicto final sin ronda de arreglos (junto con --revisor o --veredicto)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--brief", action="store_true", help="imprime la hoja numerada y el encargo del revisor")
    g.add_argument("--revisor", action="store_true", help="lanza el revisor fresco (claude -p) y registra su ronda")
    g.add_argument("--veredicto", type=Path, help="registra el JSON de un revisor fresco ya hecho")
    g.add_argument("--parchear", help="ids de los planos que vas a arreglar (solo los marcados), p. ej. 3,5")
    g.add_argument("--rehacer", help="planos ya rehechos desde cero, p. ej. 7,12; cuadros distintos conceden una ronda más")
    g.add_argument("--aceptar-bajo-barra", help="solo la persona dueña del canal: acepta estos planos con --motivo; un agente nunca lo usa por su cuenta")
    p.add_argument("--motivo", help="motivo de la aceptación humana (al menos 15 caracteres)")
    g.add_argument("--gate", action="store_true", help="PASA / FALLA; una aceptación humana vigente se indica expresamente")
    g.add_argument("--una-ronda-mas", action="store_true", help="solo si el alumno la pide")
    g.add_argument("--estado", action="store_true")
    p.add_argument("--exigir-piso", action="store_true", help="el piso de trabajo (180 min desde 45 s) pasa de aviso a FALLA")
    p.set_defaults(handler=lambda args: run(args, studio))




def _ids(texto):
    return [int(x) for x in texto.split(",") if x.strip()]


def run(args, studio):
    import rondas as R
    d = studio.slug_dir(args.slug)
    if not d.is_dir():
        sys.exit(f"FALLA: no existe {d}")
    et = args.etapa
    try:
        if args.motivo is not None and not args.aceptar_bajo_barra:
            raise ValueError("--motivo solo se usa con --aceptar-bajo-barra")
        if args.rehacer:
            R.rehacer(d, et, _ids(args.rehacer))
            print(f"Planos {args.rehacer} rehechos: tienes una ronda más de revisor en {et}. Pídela con --revisor.")
            return
        if args.aceptar_bajo_barra:
            R.aceptar_bajo_barra(d, et, _ids(args.aceptar_bajo_barra), args.motivo)
            print("Aceptación registrada por decisión de la persona dueña del canal; un agente nunca la usa por su cuenta.")
            ok, lineas = R.gate(d, et, args.exigir_piso)
            print("\n".join(lineas))
            sys.exit(0 if ok else 1)
        if args.brief:
            R.exigir_cuadros(d, et)
            hoja = R.hoja_numerada(d, et)
            e = R.cargar(d)["etapas"].get(et, {"rondas": []})
            print(f"Hoja numerada: {hoja}\n")
            print(R.brief(d, et, len(e["rondas"]) + 1))
            return
        if args.una_ronda_mas:
            R.una_ronda_mas(d, et)
            print(f"Ronda extra concedida en {et} (solo porque el alumno la pidió).")
            return
        if args.parchear:
            n = R.parchear(d, et, _ids(args.parchear))
            print(f"Arreglo {n}/{R.tope_arreglos(d)} anotado para los planos {args.parchear}. Cambia SOLO esos planos, re-renderízalos y pide la siguiente ronda.")
            print(f"  re-render: studio.py {'stills' if et == 'stills' else 'render'} {args.slug} --shots {args.parchear}")
            return
        if args.gate:
            ok, lineas = R.gate(d, et, args.exigir_piso)
            print("\n".join(lineas))
            sys.exit(0 if ok else 1)
        if args.estado:
            print(json.dumps(R.cargar(d), ensure_ascii=False, indent=2))
            return
        if args.revisor or args.veredicto:
            if args.veredicto:
                v = json.loads(Path(args.veredicto).read_text(encoding="utf-8"))
            else:
                e = R.cargar(d)["etapas"].get(et, {"rondas": []})
                v = R.revisor_auto(d, et, len(e["rondas"]) + 1, args.final)
            v, avisos = R.registrar(d, et, v, final=args.final)
            for a in avisos:
                print("AVISO:", a)
            abiertos, film_bajo = R.defectos_abiertos(d, et, v)
            print(f"Ronda {v['ronda']} ({'final' if v['final'] else et}): película {v['film']['score']:g}; "
                  f"{len(abiertos)} planos bajo la barra" + (" y película bajo la barra" if film_bajo else ""))
            for x in abiertos:
                print(f"  plano {x['plano']}: {x['score']:g} — {x['fix']}")
            if abiertos and not args.final:
                print(f"Siguiente: auditar {args.slug} --etapa {et} --parchear {','.join(str(x['plano']) for x in abiertos)}")
            return
        if args.rondas:
            return _bucle(args, studio, R, d, et)
        print(f"Usa --rondas N, --brief, --revisor, --veredicto, --parchear, --rehacer, --aceptar-bajo-barra o --gate (etapa {et}).")
        sys.exit(2)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")


def _bucle(args, studio, R, d, et):
    import os
    import shlex
    import subprocess
    if args.rondas > R.RONDAS_REVISOR:
        print(f"Aviso: el tope de la regla es {R.RONDAS_REVISOR} rondas de revisor por etapa; se usan {R.RONDAS_REVISOR}.")
    archivos = [Path(x) for x in args.veredictos.split(",")] if args.veredictos else []

    def obtener(ronda):
        if archivos:
            if ronda > len(archivos):
                raise ValueError(f"Faltan veredictos: la ronda {ronda} no tiene archivo")
            return json.loads(archivos[ronda - 1].read_text(encoding="utf-8"))
        return R.revisor_auto(d, et, ronda)

    parche = None
    if args.parche_cmd:
        sueltas = [x for x in shlex.split(args.parche_cmd, posix=os.name != "nt")
                   if x in ("&&", "||", "|", ";", "&") or x.startswith((">", "<", "2>", "~", "$"))]
        if sueltas:
            raise ValueError(f"--parche-cmd no pasa por la shell ({' '.join(sueltas)} no funciona): usa un solo programa "
                             "con sus argumentos o un script .py")
        def parche(abiertos):
            planos = ",".join(str(x["plano"]) for x in abiertos)
            fixes = json.dumps({x["plano"]: x["fix"] for x in abiertos}, ensure_ascii=False)
            # Sin shell: en cmd.exe las comillas de shlex.quote no protegen nada y las rutas con espacios se parten.
            partes = [x.strip('"') for x in shlex.split(args.parche_cmd, posix=os.name != "nt")]
            r = subprocess.run([x.replace("{planos}", planos).replace("{fixes}", fixes) for x in partes])
            if r.returncode:
                raise ValueError(f"El parche falló (código {r.returncode})")

    def rerender(ids):
        accion = "stills" if et == "stills" else "render"
        extra = []
        rc = studio.run_script("studio.py", [accion, args.slug, "--shots", ",".join(map(str, ids)), *extra])
        if rc:
            raise ValueError(f"El re-render de los planos {ids} falló")

    ok, lineas, usadas = R.bucle(d, et, min(args.rondas, R.RONDAS_REVISOR), obtener, parche,
                                 rerender if (args.parche_cmd and not args.veredictos) else None)
    print(f"Rondas de revisor usadas ahora: {usadas}")
    print("\n".join(lineas))
    sys.exit(0 if ok else 1)
