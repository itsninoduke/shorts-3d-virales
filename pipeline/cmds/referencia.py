"""Comando referencia (W12): mide un video (URL o archivo) y deja referencia.md, ref/pNN.jpg y un plan_calco.json."""
import json
import sys
import tempfile
from pathlib import Path


def register(sub, studio):
    p = sub.add_parser("referencia", help="Analiza un video de referencia: cortes, cuadros, paleta, luz, tempo, LUFS, cámara")
    p.add_argument("fuente", help="URL (necesita yt-dlp) o archivo de video")
    p.add_argument("--ini", type=float, help="segundo donde empieza el tramo")
    p.add_argument("--fin", type=float, help="segundo donde termina el tramo")
    p.add_argument("--crop", help="recorte w:h:x:y (ej. 608:1080:656:0 para sacar el vertical de una captura)")
    p.add_argument("--formato", default="", help="id del formato, para el esqueleto del plan")
    p.add_argument("--estilo", default="")
    p.add_argument("--salida", type=Path, help="carpeta de salida (por defecto referencias/<nombre>)")
    p.add_argument("--fps", type=float, default=30.0, help="cuadros por segundo del análisis (30 por defecto)")
    p.add_argument("--umbral", type=float, default=0.10, help="sensibilidad de corte (0,10 por defecto; baja = más cortes)")
    p.set_defaults(handler=lambda args: run(args, studio))


def run(args, studio=None):
    import analisis_ref as A
    fuente = args.fuente
    try:
        if fuente.startswith(("http://", "https://")):
            tmp = Path(tempfile.mkdtemp(prefix="referencia_"))
            print("Bajando con yt-dlp...")
            fuente = A.bajar(fuente, tmp)
        elif not Path(fuente).is_file():
            raise ValueError(f"No existe el archivo {fuente}")
        nombre = Path(fuente).stem[:40].replace(" ", "_")
        salida = Path(args.salida or Path.cwd() / "referencias" / nombre)
        if (salida / "referencia.md").exists():
            raise ValueError(f"{salida} ya tiene una referencia; elige otra --salida para no pisarla")
        salida.mkdir(parents=True, exist_ok=True)
        res = A.analizar(fuente, args.ini, args.fin, args.crop, args.fps, args.umbral, salida)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    (salida / "referencia.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "referencia.md").write_text(A.referencia_md(res, f"Referencia: {nombre}"), encoding="utf-8")
    (salida / "plan_calco.json").write_text(json.dumps(A.esqueleto(res, args.formato, args.estilo), ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    try:
        import contacto
        contacto.hoja([{"imagen": salida / p["ref"], "etiqueta": f"{p['dur']} s · {p['camara']['tipo']}", "ok": True}
                       for p in res["planos"]], salida / "ref" / "contacto.jpg")
    except Exception as exc:  # la hoja es un extra; no debe tumbar el análisis
        print(f"(sin hoja de contacto: {exc})")
    t = res["tempo"]
    print(f"OK {res['planos_n']} planos en {res['duracion']} s (mediana {t['mediana_s']} s), LUFS {res['lufs']} → {salida}")
