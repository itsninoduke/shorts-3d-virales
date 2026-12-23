"""blender -b -P gen_red.py -- salida.json [n_art n_ven]: genera la red vascular de cuerpo entero (se corre una vez)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import escena_3danim as E
a = sys.argv[sys.argv.index("--") + 1:]
E.generar_red(a[0], n_art=int(a[1]) if len(a) > 1 else 12000, n_ven=int(a[2]) if len(a) > 2 else 7000)
print("RED_OK", a[0])
