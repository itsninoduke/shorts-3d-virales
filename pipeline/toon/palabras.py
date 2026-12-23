"""words.json (whisper) -> palabras.json de la casa {w, s, e, f0, f1}, con la ortografía del guion y cuadros de Blender."""
import difflib
import json
import sys
from pathlib import Path

from . import director

FPS = 30


def alinear(words, guion_texto, fps=FPS):
    """Mantiene la ortografía del guion (cifras, tildes) y los tiempos de whisper. Cuadro de Blender = cuadro de film + 1."""
    gt = guion_texto.split()
    wt = [w["word"] if "word" in w else w["w"] for w in words]
    a, b = [director.norm(x) for x in gt], [director.norm(x) for x in wt]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = [None] * len(gt)
    for tag, i0, i1, j0, j1 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i1 - i0 == j1 - j0):
            for k in range(i1 - i0):
                out[i0 + k] = words[j0 + k]
        elif tag == "replace":  # reparte el tramo de whisper entre las palabras del guion
            s, e = words[j0].get("start", words[j0].get("s")), words[j1 - 1].get("end", words[j1 - 1].get("e"))
            for k in range(i1 - i0):
                out[i0 + k] = {"start": s + (e - s) * k / (i1 - i0), "end": s + (e - s) * (k + 1) / (i1 - i0)}
    prev = 0.0
    res = []
    for g, w in zip(gt, out):
        s = (w or {}).get("start", (w or {}).get("s", prev))
        e = (w or {}).get("end", (w or {}).get("e", s + 0.2))
        res.append({"w": g, "s": round(max(s, prev), 3), "e": round(max(e, s + 0.05), 3)})
        prev = res[-1]["e"]
    for r in res:
        r["f0"] = int(round(r["s"] * fps)) + 1
        r["f1"] = max(r["f0"], int(round(r["e"] * fps)) + 1)
    return res


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    words = json.loads(Path(a[0]).read_text(encoding="utf-8"))
    guion = Path(a[1]).read_text(encoding="utf-8")
    out = alinear(words, guion)
    Path(a[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(out)} palabras, {out[-1]['e']:.2f} s")


if __name__ == "__main__":
    main()
