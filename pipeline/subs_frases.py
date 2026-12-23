"""Reglas comunes de corte de frase para los agrupadores de subtítulos (W53).

Un subtítulo nunca mezcla el final de una frase con el inicio de la siguiente («de fútbol americano Ni»):
se corta tras un punto o signo de cierre (aunque vaya seguido de comillas o paréntesis), tras una pausa larga
entre palabras de whisper y, si hay guion (`say.txt`), donde el guion cierra la frase aunque whisper no traiga la
puntuación.
"""
import re
import unicodedata

FIN = ".?!…"
CIERRES = "\"'”’»)]}"
PAUSA_S = 0.35    # hueco entre palabras que separa frases (el ritmo normal entre palabras es < 0,15 s)


def termina_frase(palabra, con_dos_puntos=True):
    """La palabra cierra frase: «.», «?», «!», «…» (también «:» y «;»), tras quitar comillas/paréntesis finales."""
    p = palabra.strip().rstrip(CIERRES)
    return p[-1:] in (FIN + (":;" if con_dos_puntos else ""))


def pausa_larga(prev, w, umbral=PAUSA_S):
    try:
        return float(w["start"]) - float(prev["end"]) >= umbral
    except (KeyError, TypeError, ValueError):
        return False


def _norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9ñ]", "", "".join(c for c in t if unicodedata.category(c) != "Mn" or c == "\u0303"))


def fines_de_frase(words, guion):
    """Índices de `words` que cierran frase según el guion (say.txt). Empareja palabra a palabra; lo que no encaja se salta."""
    if not guion:
        return set()
    fichas = [(_norm(t), termina_frase(t, False)) for t in guion.split()]
    fichas = [(n, f) for n, f in fichas if n]
    fines, j, saltar = set(), 0, 0
    for i, w in enumerate(words):
        if i < saltar:
            continue
        n = _norm(w["word"])
        if not n:
            continue
        hallado = False
        for k in range(j, min(j + 6, len(fichas))):   # tolera 5 palabras sueltas de diferencia
            if fichas[k][0] == n:
                if fichas[k][1]:
                    fines.add(i)
                j, hallado = k + 1, True
                break
        if hallado:
            continue
        # whisper parte a veces una palabra del guion en dos o tres trozos («sub» + «suelo» = «subsuelo»)
        for k in range(j, min(j + 6, len(fichas))):
            junto, fin_i = n, i
            for extra in (1, 2):
                if i + extra >= len(words):
                    break
                junto += _norm(words[i + extra]["word"])
                fin_i = i + extra
                if junto == fichas[k][0]:
                    if fichas[k][1]:
                        fines.add(fin_i)
                    j, saltar, hallado = k + 1, fin_i + 1, True
                    break
            if hallado:
                break
    return fines


def corta_entre(prev, w, indice_prev=None, fines=(), umbral=PAUSA_S):
    return termina_frase(prev["word"]) or pausa_larga(prev, w, umbral) or (indice_prev in fines)
