"""Comando consumo (W08b): informe final de minutos (trabajo, render local, espera) y cuota si se puede medir."""
import json
import sys

from estimador import _n

LEGACY_HANDLER = "cmd_consumo"
FASES = {"render": ("render_start", "render_done"), "armar": ("armar_start", "armar_done")}


def minutos_por_fase(times):
    out = {}
    for fase, (a, b) in FASES.items():
        ini = [t["epoch"] for t in times if t["stage"] == a]
        fin = [t["epoch"] for t in times if t["stage"] == b]
        if ini and fin and fin[-1] >= ini[0]:
            out[fase] = round((fin[-1] - ini[0]) / 60, 1)
    return out


def register(sub, studio):
    p = sub.add_parser("consumo", help="Informe de consumo: minutos reales frente a lo estimado")
    p.add_argument("slug")
    p.set_defaults(handler=studio.cmd_consumo)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    f = d / ".times.json"
    if not f.exists():
        sys.exit(f"Sin datos de tiempo para {args.slug}")
    times = json.loads(f.read_text(encoding="utf-8"))
    total = round((times[-1]["epoch"] - times[0]["epoch"]) / 60, 1) if len(times) > 1 else 0.0
    fases = minutos_por_fase(times)
    est = json.loads((d / "estimacion.json").read_text(encoding="utf-8")) if (d / "estimacion.json").exists() else None
    print(f"\n  === Consumo: {args.slug} ===")
    print(f"  Tiempo total en el reloj: {_n(total)} min")
    for k, v in fases.items():
        print(f"  {k}: {_n(v)} min")
    if est:
        loc = est["minutos_local"]["total"]
        print(f"  Estimado: render local {_n(loc)} min, nube {_n(est['minutos_nube'])} min (~{est['creditos']} créditos), "
              f"trabajo de Claude {est['minutos_claude']} min")
        if "render" in fases and loc:
            print(f"  Render real contra estimado: {100 * (fases['render'] - loc) / loc:+.0f} %")
    print("  Cuota del plan: no medible desde aquí (mira el uso en tu panel de Claude).\n")
