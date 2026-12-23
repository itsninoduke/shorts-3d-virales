"""Compositor de la casa en numpy (equivale al de Blender): bloom por luz, viñeta elíptica y negros levantados.

Se aplica sobre los PNG del render; así los stills y los cuadros finales pasan por el MISMO acabado y se puede
probar sin Blender. Valores de la especificación: viñeta elíptica 0,95 x 1,05 desenfocada 300 px (a 1440 de ancho),
negros +4 % hacia gris lila (0,36; 0,33; 0,45), corrección leve de verde (-0,018 sombras, -0,022 medios).
"""
import numpy as np

NEGROS = 0.04
LILA = np.array([0.36, 0.33, 0.45], dtype="float32")
VERDE_SOMBRAS, VERDE_MEDIOS = -0.018, -0.022
ELIPSE = (0.95, 1.05)
DESENFOQUE_PX_1440 = 300


def _blur(a, sigma):
    from scipy import ndimage as ndi
    if a.ndim == 3:
        return np.stack([ndi.gaussian_filter(a[..., i], sigma) for i in range(a.shape[2])], -1)
    return ndi.gaussian_filter(a, sigma)


def mascara_vineta(w, h, vineta):
    """Máscara que multiplica de (1 - viñeta) en las esquinas a 1 en el centro."""
    yy, xx = np.mgrid[0:h, 0:w].astype("float32")
    d = np.sqrt(((xx / w - 0.5) / (ELIPSE[0] / 2)) ** 2 + ((yy / h - 0.5) / (ELIPSE[1] / 2)) ** 2)
    dentro = (d <= 1.0).astype("float32")
    sigma = DESENFOQUE_PX_1440 * w / 1440 / 2.355
    m = _blur(dentro, sigma)
    m = m / max(float(m.max()), 1e-6)
    return (1 - vineta) + vineta * m


def aplicar(img, luz=None, bloom=0.4, umbral=0.95, vineta=0.32, negros=NEGROS, verde=True):
    """img: PIL RGB o array float 0-1. Devuelve el mismo tipo."""
    from PIL import Image
    es_pil = hasattr(img, "convert")
    a = np.asarray(img.convert("RGB"), dtype="float32") / 255 if es_pil else img.astype("float32")
    if luz:
        bloom, umbral, vineta = luz.get("bloom", bloom), luz.get("umbral", umbral), luz.get("vineta", vineta)
    h, w = a.shape[:2]
    if bloom > 0:
        lum = a.mean(-1, keepdims=True)
        brillo = np.clip(lum - umbral * 0.8, 0, None) * (a / np.maximum(lum, 1e-3))
        a = a + bloom * 0.5 * _blur(brillo, max(2.0, w / 120))
    a = a * mascara_vineta(w, h, vineta)[..., None]
    if verde:
        lum = a.mean(-1)
        sombras = np.clip(1 - lum * 2.5, 0, 1)
        medios = np.clip(1 - np.abs(lum - 0.5) * 3, 0, 1)
        a[..., 1] += VERDE_SOMBRAS * sombras + VERDE_MEDIOS * medios
    a = a * (1 - negros) + LILA * negros
    a = np.clip(a, 0, 1)
    return Image.fromarray((a * 255 + 0.5).astype("uint8")) if es_pil else a
