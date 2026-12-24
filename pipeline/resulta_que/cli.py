"""Adaptador de studio.py para resulta-que (los pasos comunes: guion, lint, voz, estimar, render, qa, publicar)."""
import json
from datetime import datetime, timezone

from . import guion as G
from . import render, subida, voz
from .comun import FPS, cronologia, escribir, leer, sin_etiquetas


def estimar(base):
    guion = leer(base / "guion.json", {})
    chars = len(guion.get("texto", "")) if len(guion.get("clausulas", [])) > 1 else 600
    return {"formato": "resulta-que", "minutos_claude": 30, "piso_minutos": 25, "caza_min": "12 + 4 de relleno + 4 de re-caza",
            "render_min": 3, "tomas_voz": 2, "caracteres_fish": 2 * chars, "creditos_imagen_video": 0,
            "nota": "El zip trae el fondo de parkour; solo si falta se renderiza una vez con Blender (1-3 min)."}


def dispatch(studio, args):
    base = studio.slug_dir(args.slug)
    cmd = args.command
    if cmd in ("cazar", "elegir", "jurado", "status", "mark", "times", "final"):
        if cmd == "final":
            raise SystemExit(studio.run_script("finish_gate.py", [str(base)]))
        return False
    try:
        if cmd == "guion":
            print(f"Escribe guion.json, fuentes.txt y cifras.json en {base}.\n"
                  "Empieza con «Resulta que…»; gancho de 9-18 palabras; 20-23 cláusulas de 2-8 palabras; 30-35 s; "
                  "máximo 4 cifras; sin CTA; ≥ 8 visuales reales antes de escribir.\n"
                  f"Guía: {studio.FORMATOS_DIR / 'resulta-que.md'}")
            studio.mark_time(args.slug, "guion_start")
        elif cmd == "lint":
            g = leer(base / "guion.json")
            fallos, avisos, info = G.revisar(g, G.ritmo_de(base))
            fallos += subida.titulos_validos(g.get("titulos", []))
            for a in avisos:
                print("AVISO", a)
            for f in fallos:
                print("FALLA", f)
            print(json.dumps(info, ensure_ascii=False))
            if fallos:
                (base / ".lint_pass").unlink(missing_ok=True)
                raise SystemExit(1)
            (base / "say.txt").write_text(G.say(g), encoding="utf-8")
            (base / ".lint_pass").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
            cronologia(base, "guion", f"lint OK, {info['estimado_s']} s estimados")
            print("PASA lint")
        elif cmd == "voz":
            studio.check_prereqs(args.slug, "voz")
            if getattr(args, "en_seco", False):
                g = leer(base / "guion.json")
                print(f"EN SECO: 2 tomas × {len(g['texto'])} caracteres; no se llamó a Fish.")
                return True
            ts = voz.generar(base, propia=getattr(args, "voz_propia", None))
            cronologia(base, "voz", f"{ts[-1]['t1']} s, {len(ts)} tarjetas")
        elif cmd == "cortar":
            escribir(base / "tarjetas.json", voz.tarjetas(leer(base / "palabras.json"), leer(base / "guion.json"),
                                                          leer(base / "ritmo.json")["voz_s"]))
            print("tarjetas.json recalculado (las pausas ya se aprietan en «voz»)")
        elif cmd == "estimar":
            e = estimar(base)
            escribir(base / "estimacion.json", e)
            print(json.dumps(e, ensure_ascii=False, indent=1))
        elif cmd in ("render", "armar", "audio"):
            studio.check_prereqs(args.slug, "render")
            final, avisos = render.renderizar(base)
            for a in avisos:
                print("AVISO", a)
            cronologia(base, "render", final.name)
            print(f"{final}\nRevisa revision.jpg y hoja_final.jpg antes de qa.")
        elif cmd == "publicar":
            print(subida.escribir_subida(base))
            meta = leer(base / "meta.json")
            escribir(base / "upload_manifest.json", {"video": f"{base.name}_final.mp4", "titulo": meta["titulo"],
                                                     "descripcion": meta["descripcion"], "tags": meta["tags"],
                                                     "privacidad": "private", "subido": False})
        elif cmd == "qa":
            return False
        else:
            raise ValueError(f"'{cmd}' no pertenece a resulta-que. Usa guion, lint, voz, cazar, elegir, jurado, "
                             "render, qa, final o publicar.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"FALLA: {exc}") from None
    return True
