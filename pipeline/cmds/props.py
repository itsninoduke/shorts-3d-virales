"""Comando props; registro independiente del núcleo."""
import subprocess
import sys

LEGACY_HANDLER = "cmd_props"


def register(sub, studio):
    p_props = sub.add_parser("props", help="Modelos públicos CC0 de Poly Haven")
    props_sub = p_props.add_subparsers(dest="accion", required=True)
    p_buscar = props_sub.add_parser("buscar")
    p_buscar.add_argument("palabra")
    p_buscar.add_argument("--offline", action="store_true")
    p_buscar.add_argument("--json", action="store_true")
    p_descargar = props_sub.add_parser("descargar")
    p_descargar.add_argument("palabra", help="ID devuelto por buscar")
    p_descargar.add_argument("--res", choices=["1k", "2k", "4k"], default="1k")
    p_props.set_defaults(handler=studio.cmd_props)


def run(args, studio):
    script = studio.SKILL_ROOT / "setup" / "descargar_miniatura.py"
    arguments = [args.accion, args.palabra]
    if args.accion == "buscar":
        if args.offline:
            arguments.append("--offline")
        if args.json:
            arguments.append("--json")
    else:
        arguments.extend(["--res", args.res])
    sys.exit(subprocess.run([sys.executable, "-EXutf8", str(script)] + arguments).returncode)
