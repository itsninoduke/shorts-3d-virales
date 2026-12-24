#!/usr/bin/env python3
"""qa_sync (G09): cada corte de plano cae en el inicio de su primera palabra (± 80 ms) y no hay cuadros negros.

Plan: lista de planos {n, ini|start_s, voz, [start_word]}; `start_word` es el índice de la palabra en words.json.
Sin `start_word`, el índice sale de contar las palabras de `voz` de los planos anteriores.
Palabras: words.json = [{word, start, end}]. Con --video se pasa blackdetect (cuadros con luma < 0,05).
Uso: qa_sync.py plan.json words.json [--video clay.mp4] [--tol 0.08]
"""
import argparse, json, re, subprocess, sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

TOL = 0.08


def n_palabras(texto):
    return len(re.findall(r'\S+', texto or ''))


def revisar(plan, palabras, tol=TOL):
    fallos, idx = [], 0
    for p in plan:
        ini = p.get('start_s', p.get('ini'))
        i = p.get('start_word', idx)
        if i >= len(palabras):
            fallos.append(f"plano {p.get('n')}: sin palabra {i} (words.json tiene {len(palabras)})"); continue
        d = ini - palabras[i]['start']
        if abs(d) > tol:
            fallos.append(f"plano {p.get('n')}: corte {ini:.3f} s vs palabra «{palabras[i]['word']}» {palabras[i]['start']:.3f} s ({d*1000:+.0f} ms)")
        if 'start_word' not in p:
            idx += n_palabras(p.get('voz', ''))
        else:
            idx = i + n_palabras(p.get('voz', ''))
    return fallos


def cuadros_negros(video, umbral=.05):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', str(video), '-vf', f'blackdetect=d=0.04:pic_th=0.98:pix_th={umbral}', '-an', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', r.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan', type=Path); ap.add_argument('words', type=Path)
    ap.add_argument('--video', type=Path); ap.add_argument('--tol', type=float, default=TOL)
    a = ap.parse_args(argv)
    plan = json.loads(a.plan.read_text(encoding='utf-8')); words = json.loads(a.words.read_text(encoding='utf-8'))
    fallos = revisar(plan, words, a.tol)
    if a.video:
        for s, e in cuadros_negros(a.video):
            fallos.append(f'cuadros negros {s}-{e} s en {a.video.name}')
    if fallos:
        print('FALLA — qa_sync'); [print('  ' + f) for f in fallos]; return 1
    print(f'PASA — qa_sync: {len(plan)} cortes dentro de ±{int(a.tol*1000)} ms'); return 0


if __name__ == '__main__':
    sys.exit(main())
