"""Lugares del short: cabina de la patrulla, calle principal y taller.

Cada función construye la colección `lug_<nombre>` en la escena y devuelve su raíz (Empty).
Ya guardados: `biblioteca.traer("lug_cabina")`, `"lug_calle"`, `"lug_taller"`.
"""


def cabina():
    """Interior de la patrulla. Ver `lug_cabina` para partes animables."""
    import lug_cabina
    return lug_cabina.construir().raiz


def calle():
    """Calle principal del pueblo. Ver `lug_calle`."""
    import lug_calle
    return lug_calle.construir().raiz


def taller():
    """Interior del taller mecánico. Ver `lug_taller`."""
    import lug_taller
    return lug_taller.construir().raiz
