#!/usr/bin/env python3
"""Empaqueta lo necesario para renderizar miniaturas en la caja GPU: kit de Blender, fuentes, planes y la malla
humana base (CC0). Sin .env ni config local. Uso: python3 pipeline/cloud_pack_miniatura.py <salida.tar> [--base base.obj]"""
import argparse
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUIR = ["blender/kit_thumb.py", "blender/kit_thumb_mat.py", "blender/kit_humano.py", "blender/prendas_humano.py", "blender/props_thumb.py",
           "blender/kit_lowpoly.py", "blender/etapa_clay.py", "pipeline/thumb_plan.py",
           "pipeline/registro.py", "pipeline/formatos", "pipeline/cloud_miniatura.sh", "recursos/fonts", "ejemplos/miniatura-calco"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("salida", type=Path)
    ap.add_argument("--base", type=Path, default=None)
    args = ap.parse_args(argv)
    if args.base is None:
        args.base = next((c for c in (ROOT/"recursos/assets-3d/cache/makehuman/base.obj", ROOT/"_w24_cache/base.obj") if c.is_file()), Path("falta"))
    if not args.base.is_file():
        raise SystemExit("Falta la malla base: python3 setup/descargar_miniatura.py humano")
    with tarfile.open(args.salida, "w") as tar:
        for rel in INCLUIR:
            p = ROOT/rel
            if not p.exists():
                raise SystemExit(f"Falta {rel}")
            tar.add(p, arcname="skill/"+rel, filter=lambda t: None if "__pycache__" in t.name else t)
        tar.add(args.base, arcname="base.obj")
    print(args.salida, args.salida.stat().st_size//1024, "KiB")


if __name__ == "__main__":
    main()
