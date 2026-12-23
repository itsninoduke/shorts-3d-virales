"""Comando character; registro independiente del núcleo."""
import sys
from pathlib import Path

LEGACY_HANDLER = "cmd_character"


def register(sub, studio):
    p_character = sub.add_parser("character", help="Personaje PSX con tu foto local")
    character_commands = p_character.add_subparsers(dest="character_command", required=True)
    p_character_new = character_commands.add_parser("new")
    p_character_new.add_argument("nombre")
    p_character_new.add_argument("--foto", type=Path, required=True)
    p_character_new.add_argument("--recorte", type=float, nargs=4)
    p_character_new.add_argument("--expresiones", type=Path)
    p_character_new.add_argument("--puntos", type=float, nargs=6,
                                 metavar=("OJO_I_X", "OJO_I_Y", "OJO_D_X", "OJO_D_Y", "BOCA_X", "BOCA_Y"))
    p_character_new.add_argument("--ropa", help="p. ej. «traje negro»")
    p_character_new.add_argument("--estilo", choices=("foto", "caricatura"), default="foto")
    p_character_ropa = character_commands.add_parser("ropa", help="Cambia la ropa de un personaje")
    p_character_ropa.add_argument("nombre")
    p_character_ropa.add_argument("descripcion")
    p_reg = character_commands.add_parser("registrar", help="Registra un personaje ya preparado (carpeta con character.json y las 6 caras)")
    p_reg.add_argument("carpeta", type=Path)
    p_reg.add_argument("--nombre")
    p_reg.add_argument("--forzar", action="store_true", help="reemplaza el personaje si ya existe")
    p_asig = character_commands.add_parser("asignar", help="Qué personaje registrado es cada nombre del plan (meta.json «caras»)")
    p_asig.add_argument("slug")
    p_asig.add_argument("pares", nargs="+", metavar="nombre=personaje",
                        help="p. ej. prota=nino piloto1=anciano pulga=-  («-» = sin cara: animal u objeto)")
    p_character.set_defaults(handler=studio.cmd_character)


def run(args, studio):
    if getattr(args, "character_command", "new") == "registrar":
        command = ["registrar", str(args.carpeta)]
        if args.nombre:
            command += ["--nombre", args.nombre]
        if args.forzar:
            command += ["--forzar"]
        sys.exit(studio.run_script("character_psx.py", command))
    if getattr(args, "character_command", "new") == "asignar":
        sys.exit(studio.run_script("character_psx.py", ["asignar", str(studio.slug_dir(args.slug)), *args.pares]))
    if getattr(args, "character_command", "new") == "ropa":
        sys.exit(studio.run_script("character_psx.py", ["ropa", args.nombre, args.descripcion]))
    command = [args.nombre, "--foto", str(args.foto)]
    if args.recorte:
        command += ["--recorte", *map(str,args.recorte)]
    if args.expresiones:
        command += ["--expresiones", str(args.expresiones)]
    if getattr(args, "puntos", None):
        command += ["--puntos", *map(str, args.puntos)]
    if getattr(args, "estilo", "foto") != "foto":
        command += ["--estilo", args.estilo]
    if getattr(args, "ropa", None):
        command += ["--ropa", args.ropa]
    sys.exit(studio.run_script("character_psx.py", command))
