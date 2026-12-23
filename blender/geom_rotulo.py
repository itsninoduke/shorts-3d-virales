"""Geometría pura de los rótulos del formato informacional-corte (sin bpy, para poder probarla offline).

La línea guía nace en el ancla y termina en el borde de la placa, nunca en su centro: así no cruza el texto.
Los vectores `der` y `arr` son los ejes del plano de la placa (en cámara, el plano de la imagen)."""


def _dot(u, v):
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def _sub(u, v):
    return (u[0] - v[0], u[1] - v[1], u[2] - v[2])


def extremo_linea(a, b, ancho, alto, der=(1, 0, 0), arr=(0, 0, 1), margen=1.08):
    """Punto donde la línea ancla→centro `b` toca el borde de la placa (`ancho`x`alto`, centrada en `b`)."""
    v = _sub(a, b)
    vx, vz = _dot(v, der), _dot(v, arr)
    hw, hh = ancho * .5 * margen, alto * .5 * margen
    if abs(vx) < 1e-9 and abs(vz) < 1e-9:
        return tuple(b)
    s = min(hw / abs(vx) if abs(vx) > 1e-9 else 1e9, hh / abs(vz) if abs(vz) > 1e-9 else 1e9, 1.0)
    return tuple(b[i] + v[i] * s for i in range(3))


def dentro_de_placa(p, b, ancho, alto, der=(1, 0, 0), arr=(0, 0, 1)):
    """True si el punto `p`, proyectado al plano de la placa, cae dentro del rectángulo (sin margen)."""
    v = _sub(p, b)
    return abs(_dot(v, der)) < ancho * .5 and abs(_dot(v, arr)) < alto * .5


def separar(items, hueco=.05, y_min=.42, y_max=.93):
    """Separa en vertical los rótulos que se pisan o quedan pegados. `items`: lista de dicts con cx, cy, hw, hh (NDC).
    Modifica `cy` en sitio y devuelve la lista."""
    for _ in range(6):
        movido = False
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                p, q = items[i], items[j]
                if abs(p["cx"] - q["cx"]) >= p["hw"] + q["hw"] + hueco:
                    continue
                req = p["hh"] + q["hh"] + hueco
                dy = abs(p["cy"] - q["cy"])
                if dy >= req - 1e-9:
                    continue
                arriba, abajo = (p, q) if p["cy"] > q["cy"] else (q, p)
                falta = req - dy
                arriba["cy"] += falta / 2
                abajo["cy"] -= falta / 2
                for r in (arriba, abajo):
                    r["cy"] = min(max(r["cy"], y_min + r["hh"]), y_max - r["hh"])
                resto = req - abs(arriba["cy"] - abajo["cy"])
                if resto > 1e-9:                   # el tope frenó a uno: el otro absorbe lo que falta
                    if arriba["cy"] >= y_max - arriba["hh"] - 1e-9:
                        abajo["cy"] = max(abajo["cy"] - resto, y_min + abajo["hh"])
                    else:
                        arriba["cy"] = min(arriba["cy"] + resto, y_max - arriba["hh"])
                movido = True
        if not movido:
            break
    return items
