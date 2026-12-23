"""Personaje (diferencia 1): figura de formas simples, contorno desigual y calcomanías. Reparto PROPIO (8 bases).

Nada de aquí copia sus dibujos: son proporciones y cifras (que no son expresión) y diseños originales nuestros.
"""
# proporciones en anchos de cabeza
CABEZA_M = 0.48
PERSONA_M = 1.6
ALTO_CABEZAS = 3.1
TORSO = (0.54, 1.2)
PIERNAS = 1.3
BRILLO = (0.62, 0.72)          # autoiluminado; sigue la luz del lugar, la noche oscurece el MUNDO
LUZ_FORMA = {"origen": "arriba-izquierda", "tercio_lejano": 0.68, "borde_claro": "lado lejano"}
SOMBRA_CARA = tuple(round(v * f, 4) for v, f in zip((0xfc / 255, 0xf9 / 255, 0xf6 / 255), (0.915, 0.885, 0.945)))
CARA_DIA, CARA_NOCHE = "#f0efea", ("#b9a89f", "#ddc8bb")
TINTA = {"base_pct": 4.5, "grueso_pct": (6.5, 7.4), "fino_pct": (2.3, 3.0), "barbilla_pct": (6, 8),
         "color": "#2a0a14", "pixeles_pct": 1.0, "metodo": "casco_invertido", "solo_figuras": True}
CALCOMANIA_PX = 3200
CAMPOS_LIMITE_GIRO = 61  # grados: pasado esto la cara se saldría; nunca perfil ni espalda
TAMANOS = {"alto": 1.15, "normal": 1.0, "bajo": 0.88, "chico": 0.75, "nino": 0.6, "grande": 1.3}
SOMBREROS = ("gorra", "casco_obra", "casco_militar", "vaquero", "gorro_lana", "chistera", "bombin", "policia", "chef",
             "corona", "boina", "piloto")
CINTA = "cinta"  # el 13.º del reparto, la cinta
PEINADOS = ("corto", "largo", "moño", "rizado", "calvo", "flequillo", "cola")
EXPRESIONES = {
    "calidas": ("sonrisa", "feliz_cerrado", "orgulloso", "satisfecho", "tierno", "risa", "alivio"),
    "picaras": ("pillo", "burla", "ceja_alzada", "guino"),
    "sorpresa": ("sorpresa", "susto", "sorpresa_grande", "asombro"),
    "negativas": ("seria", "enfado", "furia", "triste", "duda"),
    "habla": ("habla",),
}
assert sum(len(v) for v in EXPRESIONES.values()) == 21
POSES = ("pie", "caminar", "correr", "senta", "agachado", "apisonar", "plantar", "hachazo", "senala", "brazos_cruzados",
         "manos_cadera", "sorprendido", "huir", "levanta_objeto", "lanza", "sostiene", "volante", "trepa", "cae", "tumbado",
         "celebra", "piensa", "asiente", "empuja", "tira", "mira_arriba", "saluda", "aplasta")
assert len(POSES) == 28

# 8 bases ORIGINALES (nombre propio, silueta, accesorio): ninguna reproduce un diseño suyo
REPARTO = {
    "capataz": {"cuerpo": "robusto", "sombrero": "casco_obra", "extra": "chaleco reflectante", "ropa": ("#e8a020", "#3a3a3a")},
    "conductora": {"cuerpo": "normal", "sombrero": "gorra", "extra": "gafas de sol", "ropa": ("#c0392b", "#f4f1ea")},
    "alguacil": {"cuerpo": "ancho", "sombrero": "vaquero", "extra": "bigote y estrella", "ropa": ("#b08a50", "#6b4a2b")},
    "abuelo": {"cuerpo": "encorvado", "sombrero": "boina", "extra": "bastón", "ropa": ("#6e8b6e", "#8a6f4a")},
    "mecanica": {"cuerpo": "delgado", "sombrero": "gorro_lana", "extra": "mono y guantes", "ropa": ("#2f5f9a", "#f0c040")},
    "alcaldesa": {"cuerpo": "normal", "sombrero": "bombin", "extra": "banda y perlas", "ropa": ("#7b3f8f", "#f2e6c8")},
    "granjero": {"cuerpo": "robusto", "sombrero": "pescador", "extra": "tirantes", "ropa": ("#4f7f3f", "#c8b27a")},
    "chaval": {"cuerpo": "chico", "sombrero": "gorra", "extra": "mochila", "ropa": ("#ff7f3f", "#2a4d8f")},
}
assert len(REPARTO) == 8
SOMBREROS_EXTRA = ("pescador",)


def contorno(lado="grueso", ancho_cara_px=100.0):
    """Grosor de tinta en px según el lado: desigual (grueso 6,5-7,4 %, fino 2,3-3 %, barbilla 6-8 %)."""
    rango = {"grueso": TINTA["grueso_pct"], "fino": TINTA["fino_pct"], "barbilla": TINTA["barbilla_pct"]}[lado]
    return round(ancho_cara_px * (sum(rango) / 2) / 100, 2)


def contorno_valido(grueso, fino, barbilla, ancho_cara):
    """True si las tres mediciones (px) están dentro de los rangos de la casa."""
    p = lambda v: v / ancho_cara * 100
    return (TINTA["grueso_pct"][0] <= p(grueso) <= TINTA["grueso_pct"][1] and
            TINTA["fino_pct"][0] <= p(fino) <= TINTA["fino_pct"][1] and
            TINTA["barbilla_pct"][0] <= p(barbilla) <= TINTA["barbilla_pct"][1] and grueso > fino * 1.8)


def brillo_figura(receta_luz_figura):
    """Brillo de la figura: el de la receta, acotado a la banda de la casa."""
    return round(max(BRILLO[0], min(BRILLO[1], receta_luz_figura)), 3)


def vestir(base, color1=None, color2=None, sombrero=None, peinado=None, tamano="normal", **extra):
    """Un personaje base se «viste» de otra persona: colores, sombrero (13), peinado (7), tamaño (6)."""
    if base not in REPARTO:
        raise KeyError(base)
    if sombrero and sombrero not in SOMBREROS + (CINTA,) + SOMBREROS_EXTRA:
        raise ValueError(f"sombrero «{sombrero}» no está en el vestuario")
    if peinado and peinado not in PEINADOS:
        raise ValueError(f"peinado «{peinado}» no está en el vestuario")
    if tamano not in TAMANOS:
        raise ValueError(f"tamaño «{tamano}»")
    b = REPARTO[base]
    return {"base": base, "ropa": (color1 or b["ropa"][0], color2 or b["ropa"][1]), "sombrero": sombrero or b["sombrero"],
            "peinado": peinado, "escala": TAMANOS[tamano], **extra}


def validar_figura(spec):
    errs = []
    if not BRILLO[0] <= spec.get("brillo", 0.65) <= BRILLO[1]:
        errs.append("brillo de la figura fuera de 0,62-0,72")
    if spec.get("tinta_mundo"):
        errs.append("el mundo no lleva tinta salvo «mundo entintado» pedido")
    if abs(spec.get("giro", 0)) > 1.8:
        errs.append("giro fuera de ±1,8 (nunca perfil real ni espalda)")
    return errs
