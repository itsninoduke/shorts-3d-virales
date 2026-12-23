"""Comando ideas (W08a): 4 temas que no repiten los de shorts/*/meta.json, o «tengo un tema»."""
import json
import sys
from pathlib import Path

LEGACY_HANDLER = "cmd_ideas"
ARCHIVO = "ideas.json"


def register(sub, studio):
    p = sub.add_parser("ideas", help="Propone 4 temas nuevos (o registra el tuyo) para el siguiente short")
    p.add_argument("--formato", default="low-poly")
    p.add_argument("-n", type=int, default=4)
    p.add_argument("--tengo", metavar="TEMA", help="ya tienes tema: lo registra y salta la propuesta")
    p.add_argument("--elegir", type=int, metavar="N", help="elige la propuesta N de la última lista")
    p.set_defaults(handler=studio.cmd_ideas)


def run(args, studio):
    import aprobaciones
    destino = Path.cwd() / ARCHIVO
    if args.tengo:
        data = {"formato": args.formato, "propuestas": [], "elegido": args.tengo.strip()}
        destino.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Tema registrado: {data['elegido']}\nSiguiente: studio.py new <slug> {args.formato} --tema auto")
        return
    if args.elegir:
        if not destino.exists():
            sys.exit("Primero corre studio.py ideas para ver las propuestas")
        data = json.loads(destino.read_text(encoding="utf-8"))
        if not 1 <= args.elegir <= len(data["propuestas"]):
            sys.exit(f"Elige un número entre 1 y {len(data['propuestas'])}")
        data["elegido"] = data["propuestas"][args.elegir - 1]
        destino.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Tema elegido: {data['elegido']}\nSiguiente: studio.py new <slug> {data['formato']} --tema auto")
        return
    if args.formato not in studio.format_ids():
        sys.exit(f"Formato desconocido: {args.formato}")
    propuestas = aprobaciones.proponer(args.formato, studio.shorts_dir(), args.n)
    if not propuestas:
        sys.exit("No quedan temas nuevos en el banco para este formato: dime el tuyo con --tengo \"tema\"")
    destino.write_text(json.dumps({"formato": args.formato, "propuestas": propuestas, "elegido": None},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Temas nuevos para {args.formato} (no repiten tus shorts):")
    for i, t in enumerate(propuestas, 1):
        print(f"  [{i}] {t}")
    print("  [T] Ya traigo mi tema  ->  studio.py ideas --tengo \"mi tema\"")
    print("Elige con: studio.py ideas --elegir N")
