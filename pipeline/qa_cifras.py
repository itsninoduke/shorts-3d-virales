#!/usr/bin/env python3
"""qa_cifras (G03): ningún número de la voz ni de la pantalla sin dato verificado con 2 fuentes.

Plan = lista de planos: {n, voz, pantalla: [textos], cifras: ['D01', ...], fuente: 'texto de pie'}.
Tabla = cifras.json: [{id, valores: [...], fuentes: [f1, f2]}].
FALLA si: un número no está entre los `valores` de los D-id del plano; un D-id no existe o tiene < 2 fuentes
(salvo `nota` explícita); un plano gráfico no trae `fuente` (pie obligatorio).
"""
import json
import re
import sys
from pathlib import Path

NUM = re.compile(r'\d[\d.,]*\d|\d')


def tokens(texto):
    out = []
    for t in NUM.findall(texto or ''):
        out.append(t.rstrip('.,'))
    return out


def revisar(plan, tabla):
    por_id = {e['id']: e for e in tabla}
    fallos = []
    for e in tabla:
        if len(e.get('fuentes', [])) < 2 or len({f.strip() for f in e['fuentes']}) < 2:
            fallos.append(f"{e['id']}: menos de 2 fuentes distintas")
    for p in plan:
        n = p.get('n')
        ids = p.get('cifras', [])
        faltan = [i for i in ids if i not in por_id]
        if faltan:
            fallos.append(f'plano {n}: D-id inexistente {faltan}')
        ok = {v for i in ids if i in por_id for v in por_id[i]['valores']}
        textos = [p.get('voz', '')] + list(p.get('pantalla', []))
        for t in textos:
            for tok in tokens(t):
                if tok not in ok:
                    fallos.append(f'plano {n}: número «{tok}» sin dato verificado (en «{t[:50]}»)')
        if p.get('tipo') == 'grafico' and not p.get('fuente'):
            fallos.append(f'plano {n}: gráfico sin pie de fuente')
    return fallos


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) < 2:
        print('uso: qa_cifras.py plan.json cifras.json'); return 2
    plan = json.loads(Path(a[0]).read_text(encoding='utf-8'))
    tabla = json.loads(Path(a[1]).read_text(encoding='utf-8'))
    f = revisar(plan, tabla)
    print(json.dumps({'gate': 'qa_cifras', 'pasa': not f, 'fallos': f}, ensure_ascii=False, indent=1))
    return 1 if f else 0


if __name__ == '__main__':
    sys.exit(main())
