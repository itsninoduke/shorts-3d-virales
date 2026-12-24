"""Banco de sonido propio del cartoon pro: cada efecto se calcula aquí (sin archivos ni licencias de terceros).

Cada función devuelve mono float64 a 48 kHz con el golpe en el segundo 0 (o donde diga su ficha en `GOLPE`).
Se combinan en capas: un choque = tumbo + chapa + vidrios + escombros. `hacer("choque", semilla=3)` arma el efecto.
"""
import math

import numpy as np

SR = 48000


# ---------------------------------------------------------------- piezas de síntesis

def _n(seg):
    return max(int(round(seg * SR)), 1)


def _t(seg):
    return np.arange(_n(seg)) / SR


def filtro(x, bajo=None, alto=None, orden=4):
    """Pasa banda por FFT con caída tipo Butterworth; `bajo` = corte inferior, `alto` = corte superior (Hz)."""
    n = len(x)
    m = 1 << (n + 2048 - 1).bit_length()
    f = np.fft.rfftfreq(m, 1 / SR)
    h = np.ones_like(f)
    if bajo:
        with np.errstate(divide="ignore"):
            h = h / np.sqrt(1 + (bajo / np.maximum(f, 1e-6)) ** (2 * orden))
    if alto:
        h = h / np.sqrt(1 + (f / alto) ** (2 * orden))
    return np.fft.irfft(np.fft.rfft(x, m) * h, m)[:n]


def ruido(seg, rng, color=0.0):
    """color 0 blanco, 1 rosa, 2 marrón."""
    x = rng.standard_normal(_n(seg))
    if not color:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= np.maximum(f, 20.0) ** (-color / 2)
    x = np.fft.irfft(X, len(x))
    return x / (x.std() + 1e-12)


def cae(seg, tau, ataque=.001):
    """Envolvente: sube en `ataque` y cae a 1/e en `tau`."""
    t = _t(seg)
    return np.minimum(t / max(ataque, 1e-5), 1) * np.exp(-np.maximum(t - ataque, 0) / tau)


def campana(seg, pico=.5, ancho=.28):
    t = np.linspace(0, 1, _n(seg))
    e = np.exp(-((t - pico) / ancho) ** 2)
    return e * np.minimum(1, np.minimum(t, 1 - t) / .04)


def barrido(f, seg=None):
    """Seno con frecuencia instantánea `f` (arreglo) o (f0, f1) exponencial."""
    if isinstance(f, tuple):
        f = f[0] * (f[1] / f[0]) ** np.linspace(0, 1, _n(seg))
    return np.sin(2 * math.pi * np.cumsum(f) / SR)


def modos(seg, frecs, amps, taus, rng=None):
    """Cuerpo que resuena: suma de senos amortiguados."""
    t, y = _t(seg), np.zeros(_n(seg))
    for f, a, k in zip(frecs, amps, taus):
        if f < SR / 2.2:
            y += a * np.exp(-t / k) * np.sin(2 * math.pi * f * t + (rng.uniform(0, 6.28) if rng is not None else 0))
    return y


def banda_movil(seg, centro, rng, ancho=.55, color=0.0):
    """Ruido que pasa por una banda cuyo centro se mueve: `centro(u)` en Hz, u de 0 a 1; `ancho` en octavas."""
    n, v, s = _n(seg), 1024, 256
    x = np.concatenate([np.zeros(v), ruido(seg, rng, color), np.zeros(2 * v)])
    y, w = np.zeros_like(x), np.hanning(v)
    f = np.maximum(np.fft.rfftfreq(v, 1 / SR), 1)
    for i in range(0, len(x) - v, s):
        u = min(max((i - v / 2) / n, 0), 1)
        h = np.exp(-(np.log2(f / centro(u)) / ancho) ** 2)
        y[i:i + v] += np.fft.irfft(np.fft.rfft(x[i:i + v] * w) * h, v) * w
    y = y[v:v + n]
    return y / (np.abs(y).max() + 1e-12)


def suma(*capas):
    """[(señal, ganancia, retraso s)] -> una sola pista."""
    n = max(len(x) + _n(r) for x, _, r in capas)
    y = np.zeros(n + 1)
    for x, g, r in capas:
        i = _n(r) if r > 0 else 0
        y[i:i + len(x)] += x * g
    return y


def norma(x, pico=.9):
    return x * (pico / (np.abs(x).max() + 1e-12))


def satura(x, k=2.0):
    return np.tanh(x * k) / math.tanh(k)


def granos(seg, cuantos, hacer_grano, rng, reparto=None):
    """Siembra `cuantos` granos; `reparto(rng)` da el instante 0-1 (por defecto parejo)."""
    y = np.zeros(_n(seg) + SR // 2)
    for _ in range(cuantos):
        u = reparto(rng) if reparto else rng.uniform()
        g = hacer_grano(rng)
        i = int(min(max(u, 0), 1) * _n(seg))
        k = min(len(g), len(y) - i)
        y[i:i + k] += g[:k]
    return y


# ---------------------------------------------------------------- capas

def tumbo(rng, f0=135, f1=40, tau=.16, seg=.6, suelo=.35):
    """Golpe grave que se siente en el pecho."""
    c = barrido((f0, f1), seg) * cae(seg, tau, .002)
    s = filtro(ruido(seg, rng, 1), 60, 900) * cae(seg, tau * .45, .001)
    return norma(satura(suma((c, 1, 0), (norma(s), suelo, 0)), 1.6))


def tierra(rng, seg=.45):
    """Puñado de tierra que cae."""
    g = lambda r: filtro(r.standard_normal(_n(r.uniform(.004, .014))), 300, r.uniform(1500, 4200)) * r.uniform(.1, 1) ** 2
    return norma(granos(seg, 130, g, rng, lambda r: r.beta(1.0, 3.2)))


def chapa(rng, seg=.8, cuantos=46, f0=130, f1=5200, tau=.12):
    """Chapa que se dobla: muchos modos inarmónicos excitados por un arranque sucio."""
    fr = np.exp(rng.uniform(math.log(f0), math.log(f1), cuantos))
    am = rng.uniform(.3, 1, cuantos) * (400 / (fr + 260)) ** .55
    ta = tau * rng.uniform(.35, 1.9, cuantos) * (900 / (fr + 500)) ** .35
    m = modos(seg, fr, am, ta, rng)
    a = filtro(ruido(seg, rng), 250, 6500) * cae(seg, .045, .001)
    dobla = banda_movil(seg, lambda u: 900 * (1 - u) + 260, rng, .8) * cae(seg, .16, .01)
    return norma(satura(suma((norma(m), 1, 0), (norma(a), .8, 0), (norma(dobla), .45, .012)), 1.8))


def vidrios(rng, seg=.9, cuantos=70, rapido=4.5):
    """Vidrio que estalla y cae en trozos."""
    def g(r):
        f = r.uniform(2600, 9800); d = r.uniform(.012, .07)
        return modos(d * 3, [f, f * r.uniform(1.31, 1.62), f * r.uniform(1.9, 2.3)], [1, .6, .35], [d, d * .6, d * .4], r) * r.uniform(.12, 1) ** 1.6
    q = filtro(ruido(.16, rng), 2600, 11000) * cae(.16, .035, .001)
    return norma(suma((granos(seg, cuantos, g, rng, lambda r: r.beta(.7, rapido)), 1, 0), (norma(q), 1.1, 0)))


def escombros(rng, seg=1.0, cuantos=22):
    """Piezas sueltas de metal y plástico que rebotan."""
    def g(r):
        f = r.uniform(420, 2600); d = r.uniform(.012, .05)
        return modos(d * 4, [f, f * 1.47, f * 2.31, f * 3.1], [1, .7, .5, .3], [d, d * .8, d * .5, d * .3], r) * r.uniform(.15, 1)
    return norma(granos(seg, cuantos, g, rng, lambda r: r.beta(1.2, 2.2)))


def madera(rng, f=210, seg=.4, seco=.7):
    """Golpe en madera maciza."""
    fr = [f, f * 1.62, f * 2.41, f * 3.55, f * 4.9, f * 6.7]
    m = modos(seg, fr, [1, .75, .55, .42, .3, .2], [.055, .040, .028, .018, .012, .008], rng)
    k = filtro(ruido(seg, rng), 700, 5200) * cae(seg, .010, .0006)
    return norma(satura(suma((norma(m), 1, 0), (norma(k), seco, 0)), 1.5))


def crujido(rng, seg=1.2, r0=16, r1=95, f=340):
    """Madera que cede: tirones cada vez más seguidos y un chasquido al final."""
    y = np.zeros(_n(seg) + SR // 4)
    t = 0.0
    while t < seg:
        u = t / seg
        g = modos(.05, [f * (1 + .5 * u), f * 2.3, f * 3.9, f * 6.2], [1, .8, .6, .4], [.012, .009, .006, .004], rng)
        g = g * rng.uniform(.35, 1) * (.35 + .65 * u)
        i = _n(t); y[i:i + len(g)] += g
        t += rng.uniform(.6, 1.5) / (r0 * (r1 / r0) ** u)
    return norma(y)


def hojas(rng, seg=.8, densidad=900, reparto=None):
    """Follaje sacudido."""
    g = lambda r: filtro(r.standard_normal(_n(r.uniform(.003, .012))), r.uniform(1600, 3200), r.uniform(5200, 11000), 2) * r.uniform(.05, 1) ** 2
    y = granos(seg, int(densidad * seg), g, rng, reparto or (lambda r: r.beta(1.6, 2.6)))
    return norma(filtro(y, 900, 10500, 2))


def fiu(rng, seg=.34, f0=380, f1=2700, f2=620, pico=.55):
    """Aire que pasa rápido."""
    def c(u):
        return f0 * (f1 / f0) ** (u / pico) if u < pico else f1 * (f2 / f1) ** ((u - pico) / (1 - pico))
    a = banda_movil(seg, c, rng, .62) * campana(seg, pico, .25)
    b = banda_movil(seg, lambda u: c(u) * .42, rng, .7, 1) * campana(seg, pico, .30)
    return norma(suma((a, 1, 0), (b, .7, 0)))


def pop(rng, f0=300, f1=1050, seg=.10):
    x = barrido((f0, f1), seg) * cae(seg, .026, .0015)
    return norma(suma((x, 1, 0), (filtro(ruido(.012, rng), 1500, 8000) * cae(.012, .003), .25, 0)))


def metal(rng, f=620, seg=.7, brillo=1.0, tau=.14):
    """Martillo sobre acero."""
    r = [1, 1.51, 2.24, 2.92, 3.81, 5.06, 6.4]
    m = modos(seg, [f * k for k in r], [1, .8, .7, .55, .45, .3 * brillo, .2 * brillo], [tau, tau * .8, tau * .7, tau * .5, tau * .4, tau * .3, tau * .2], rng)
    k = filtro(ruido(.02, rng), 1200, 9000) * cae(.02, .004, .0004)
    return norma(satura(suma((norma(m), 1, 0), (norma(k), .7, 0)), 1.4))


def resorte(rng, f=165, seg=.75, vaiven=11, hondo=.42, tau=.22):
    """Muelle: el «boing» de lo que se dobla y vuelve. `vaiven` = oscilaciones por segundo; `hondo` = cuánto baila el tono."""
    t = _t(seg)
    w = 1 + hondo * np.sin(2 * math.pi * vaiven * t + 1.2) * np.exp(-t / (tau * 1.4))
    a = sum(barrido(f * k * w) * g for k, g in ((1, 1), (2.01, .62), (3.02, .42), (4.05, .24), (5.4, .14)))
    return norma(suma((norma(a * cae(seg, tau, .003)), 1, 0), (metal(rng, f * 3.4, .25, .5, .04), .30, 0)))


def ting(rng, f=2350, seg=.8, tau=.22):
    """Destello."""
    m = modos(seg, [f, f * 2.01, f * 2.99, f * 4.21], [1, .55, .32, .18], [tau, tau * .7, tau * .5, tau * .3], rng)
    return norma(m * (1 + .25 * np.sin(2 * math.pi * 23 * _t(seg))))


def caja(rng):
    """Caja registradora: palanca, campana y cajón."""
    k = lambda: norma(modos(.05, [1150, 2300, 3900], [1, .7, .5], [.006, .005, .003], rng))
    b = modos(.9, [2093, 2637, 4186, 5274, 6640], [1, .8, .55, .4, .25], [.30, .26, .18, .13, .09], rng)
    c = banda_movil(.22, lambda u: 700 + 900 * u, rng, .8) * campana(.22, .6, .4)
    t = tumbo(rng, 210, 95, .04, .15, .8)
    return norma(suma((k(), .55, 0), (k(), .45, .055), (norma(b), 1, .10), (c, .30, .12), (t, .5, .33)))


def billetes(rng, seg=.9, ritmo=26):
    """Billetes que revolotean."""
    return norma(granos(seg, int(ritmo * seg * 1.6), _aleteo, rng))


def _aleteo(r):
    d = r.uniform(.012, .032)
    return filtro(r.standard_normal(_n(d)), r.uniform(500, 1100), r.uniform(3000, 7500), 2) * np.hanning(_n(d)) * r.uniform(.25, 1)


def palmada(rng, f=1250):
    """Una sola palmada, seca."""
    g = filtro(rng.standard_normal(_n(.035)), f * .6, f * 2.4, 2) * cae(.035, .0065, .0006)
    return norma(suma((g, 1, 0), (g, .5, .004), (filtro(ruido(.05, rng, 1), 250, 900) * cae(.05, .012), .12, 0)))


def aplauso(rng, seg=1.0, gente=9):
    """Palmas sueltas de un grupo pequeño, sin voces."""
    y = np.zeros(_n(seg) + SR // 3)
    for _ in range(gente):
        f = rng.uniform(850, 1900); p = rng.uniform(.17, .25); t = rng.uniform(0, p); a = rng.uniform(.4, 1)
        while t < seg:
            d = .035
            g = filtro(rng.standard_normal(_n(d)), f * .6, f * 2.4, 2) * cae(d, .0065, .0006)
            g = suma((g, 1, 0), (g, .5, rng.uniform(.0025, .006)))
            i = _n(t); y[i:i + len(g)] += norma(g) * a * rng.uniform(.7, 1)
            t += p * rng.uniform(.93, 1.07)
    return norma(y)


def motor(rng, seg=2.0, rpm0=1500, rpm1=1500, cil=4, aspero=.35):
    """Motor de calle: explosiones de los cilindros con caja de resonancia. rpm puede ser función u -> rpm."""
    n = _n(seg); u = np.linspace(0, 1, n)
    rpm = np.array([rpm0(v) for v in u[::480]]) if callable(rpm0) else np.linspace(rpm0, rpm1, len(u[::480]))
    rpm = np.interp(u, u[::480], rpm) * (1 + .012 * filtro(rng.standard_normal(n), None, 6, 2) * 40)
    fase = np.cumsum(rpm / 60 * cil / 2) / SR
    p = np.exp(-((fase % 1) * 5.2)) - .16
    med = np.exp(-(((fase / cil * 2) % 1) * 3)) - .3
    x = p + .35 * med + aspero * filtro(rng.standard_normal(n), 200, 2600, 2) * (p + .3)
    y = filtro(x, 45, 1500, 2) + .5 * filtro(x, 170, 420, 3)
    return norma(satura(norma(y), 1.5) * np.minimum(1, np.minimum(u, 1 - u) * seg / .06))


def rodadura(rng, seg=2.0, mojado=False):
    y = filtro(ruido(seg, rng, 1), 120, 1500, 2)
    if mojado:
        y = norma(y) * .6 + norma(filtro(ruido(seg, rng), 1800, 9000, 2)) * .5
    return norma(y * (1 + .3 * norma(filtro(rng.standard_normal(len(y)), None, 9, 2))))


def pasada(rng, seg=1.3, pico=.5, mojado=False):
    """Un coche cruza: el tono cae al pasar."""
    n = _n(seg); u = np.linspace(0, 1, n)
    f = 1 + .11 * np.tanh((pico - u) * 14)
    fase = np.cumsum(92 * f) / SR
    m = filtro(np.exp(-((fase % 1) * 5)) - .18, 60, 1300, 2)
    r = banda_movil(seg, lambda v: 480 + 1500 * math.exp(-((v - pico) / .16) ** 2), rng, .9, .6)
    e = 1 / (1 + ((u - pico) / .11) ** 2)
    a = rodadura(rng, seg, mojado)
    return norma((norma(m) * .55 + r * .8 + a * .5) * e * np.minimum(1, np.minimum(u, 1 - u) / .05))


def derrape(rng, seg=.5, f=930):
    """Goma que chilla."""
    n = _n(seg); u = np.linspace(0, 1, n)
    j = filtro(rng.standard_normal(n), None, 45, 2); j = j / (np.abs(j).max() + 1e-9)
    ff = f * (1.06 - .16 * u) * (1 + .05 * j)
    fase = 2 * math.pi * np.cumsum(ff) / SR
    x = np.sin(fase) + .55 * np.sin(2.01 * fase) + .4 * np.sin(3.03 * fase) + .2 * np.sin(4.6 * fase)
    x = x * (.65 + .35 * j) + .45 * norma(filtro(ruido(seg, rng), 900, 6000, 2))
    return norma(satura(x, 1.2) * np.minimum(1, u * seg / .02) * np.minimum(1, (1 - u) * seg / .09))


def trueno(rng, seg=4.0, cerca=.5):
    y = np.zeros(_n(seg))
    for k in range(7):
        i = _n(.0 if k == 0 else rng.uniform(.05, .45) * seg)
        d = seg - i / SR
        g = filtro(ruido(d, rng, 2), 28, 420 if k else 900, 2) * cae(d, rng.uniform(.35, 1.0), .02 if k else .008) * rng.uniform(.4, 1)
        y[i:i + len(g)] += g[:len(y) - i]
    c = filtro(ruido(.5, rng), 500, 5000, 2) * cae(.5, .09, .003)
    y = norma(y); y[:len(c)] += norma(c) * cerca
    return norma(y * np.minimum(1, (seg - _t(seg)) / (seg * .35)))


def lluvia(rng, seg=6.0, techo=.0):
    """Lluvia pareja; `techo` mezcla las gotas sobre la chapa del coche."""
    a = norma(filtro(ruido(seg, rng, .6), 700, 9500, 2)) * .5
    g = lambda r: filtro(r.standard_normal(_n(.004)), r.uniform(1800, 4000), 11000, 2) * r.uniform(.05, 1) ** 3
    y = a[:_n(seg)] + norma(granos(seg, int(420 * seg), g, rng))[:_n(seg)] * .45
    if techo:
        def h(r):
            f = r.uniform(260, 1500)
            return modos(.05, [f, f * 1.7, f * 2.6], [1, .6, .4], [.010, .007, .004], r) * r.uniform(.05, 1) ** 2.4
        y = y * (1 - .75 * techo) + norma(granos(seg, int(230 * seg), h, rng))[:_n(seg)] * techo
    return norma(y)


def limpia(rng, seg=.30, goma=.25):
    """Una pasada del limpiaparabrisas sobre el vidrio mojado."""
    a = banda_movil(seg, lambda u: 700 + 1300 * math.sin(math.pi * min(u * 1.1, 1)), rng, .8) * campana(seg, .45, .33)
    g = derrape(rng, .07, 1500) * goma
    t = tumbo(rng, 180, 90, .025, .08, .7) * .5
    return norma(suma((a, 1, 0), (g, 1, seg * .82), (t, 1, seg * .92)))


def chispa(rng, seg=.22):
    """Descarga eléctrica corta."""
    n = _n(seg); t = _t(seg)
    q = (rng.uniform(size=n) < 260 / SR).astype(float) * rng.uniform(.3, 1, n)
    q = np.convolve(q, np.exp(-np.arange(90) / 12.0) * np.sin(np.arange(90) * .9), "same")
    z = np.sign(np.sin(2 * math.pi * 120 * t)) * filtro(ruido(seg, rng), 1800, 9000, 2)
    return norma((norma(q) + .5 * norma(z)) * cae(seg, seg * .38, .001))


def rele(rng):
    """Interruptor grande."""
    a = modos(.12, [340, 870, 1900, 3300], [1, .8, .6, .4], [.022, .014, .008, .005], rng)
    return norma(suma((norma(a), .75, 0), (norma(a), 1, .045), (tumbo(rng, 150, 70, .05, .2), .7, .045)))



def limpiando(rng, seg=2.0, paso=.6, fase=0.0):
    """Limpiaparabrisas en marcha: una pasada cada `paso` segundos, ida y vuelta con distinto peso."""
    y = np.zeros(_n(seg + .5)); t, i = fase, 0
    while t < seg:
        x = limpia(rng, .30, .25 if i % 2 else .12) * (1.0 if i % 2 == 0 else .75)
        k = _n(t); y[k:k + len(x)] += x[:len(y) - k]; t += paso; i += 1
    return y[:_n(seg)]


def neon(rng, seg=2.0):
    """Zumbido de letrero encendido."""
    t = _t(seg)
    x = sum(a * np.sin(2 * math.pi * 120 * k * t + k) for k, a in ((1, 1), (2, .7), (3, .45), (4, .35), (6, .25), (9, .15), (14, .1)))
    x = x * (1 + .15 * norma(filtro(rng.standard_normal(len(t)), None, 14, 2))) + .12 * filtro(ruido(seg, rng), 3000, 9000, 2)
    return norma(x * np.minimum(1, np.minimum(t, seg - t) / .05))


def silbido(rng, notas=((1174.7, 1), (1396.9, 1), (1760, 1.6)), seg_nota=.13):
    """Silbido humano: [(Hz, duración relativa)]; la nota se desliza a la siguiente."""
    f, a = [], []
    for k, (hz, d) in enumerate(notas):
        n = _n(seg_nota * d); u = np.linspace(0, 1, n)
        sig = notas[k + 1][0] if k + 1 < len(notas) else hz * .97
        f.append(np.where(u < .8, hz * (1 + .012 * np.sin(2 * math.pi * 6.2 * u * seg_nota * d)), hz * (sig / hz) ** ((u - .8) / .2)))
        a.append(np.minimum(1, np.minimum(u / .12, (1 - u) / .14 + .25)))
    f, a = np.concatenate(f), np.concatenate(a)
    s = np.sin(2 * math.pi * np.cumsum(f) / SR)
    aire = norma(filtro(rng.standard_normal(len(s)), 1500, 4200, 2)) * .10
    return norma((s + .06 * np.sin(4 * math.pi * np.cumsum(f) / SR) + aire) * a)


def tic(rng, f=1900):
    """Número que cambia en el contador."""
    return norma(suma((modos(.05, [f, f * 1.83, f * 2.7], [1, .6, .4], [.005, .004, .003], rng), 1, 0), (tumbo(rng, 260, 120, .014, .05, .9), .5, .004)))


def tela(rng, seg=.22):
    """Lona o sombrilla que se abre de golpe."""
    a = filtro(ruido(seg, rng, .8), 120, 2400, 2) * cae(seg, .045, .012)
    return norma(suma((fiu(rng, .14, 300, 1400, 700), .5, 0), (norma(a), 1, .10), (tumbo(rng, 170, 80, .04, .15), .5, .11), (tic(rng, 1300), .4, .16)))


def sube(rng, seg=.45, f0=170, f1=900):
    """Algo crece de golpe: aire que sube y un pequeño estallido al final."""
    x = barrido((f0, f1), seg) * np.linspace(.15, 1, _n(seg)) ** 1.6
    a = banda_movil(seg, lambda u: 350 * 7 ** u, rng, .6) * np.linspace(.1, 1, _n(seg)) ** 1.5
    return norma(suma((filtro(x, 100, 2500, 2), .35, 0), (a, .8, 0), (pop(rng, 420, 1300), 1, seg - .01)))


def bip(rng, f=1320, seg=.10):
    """Aviso electrónico corto, de panel."""
    t = _t(seg)
    x = sum(a * np.sin(2 * math.pi * f * k * t) for k, a in ((1, 1), (3, .30), (5, .12)))
    return norma(suma((x * np.minimum(1, np.minimum(t, seg - t) / .004), 1, 0), (tic(rng, f * 1.4), .25, 0)))


def paso(rng, grava=.6, peso=1.0):
    """Una pisada: talón, suela y piedrecitas."""
    g = lambda r: filtro(r.standard_normal(_n(r.uniform(.003, .010))), 900, r.uniform(2600, 7000), 2) * r.uniform(.1, 1) ** 2
    t = tumbo(rng, 150, 70, .035 * peso, .16, .8)
    p = norma(granos(.16, 46, g, rng, lambda r: r.beta(1.3, 3.0)))
    return norma(suma((t, 1, 0), (p, grava, .006), (filtro(ruido(.05, rng), 300, 2200, 2) * cae(.05, .012, .002) * .12, .8, .035)))


def ronquido(rng, seg=1.15):
    """Ronquido: tira de aire áspero hacia dentro y silbido suave hacia fuera."""
    n = _n(seg); u = np.linspace(0, 1, n); k = .56
    r = np.where(u < k, 26 + 20 * np.sin(math.pi * np.minimum(u / k, 1)), 24)
    p = np.exp(-((np.cumsum(r * (1 + .10 * norma(filtro(rng.standard_normal(n), None, 12, 2)))) / SR) % 1) * 4.5) - .2
    x = filtro(p * (1 + .5 * filtro(rng.standard_normal(n), 300, 2400, 2)), 90, 900, 2)
    x = norma(x) * np.where(u < k, np.sin(math.pi * np.minimum(u / k, 1)) ** .7, 0)
    v = np.clip((u - k - .06) / (1 - k - .06), 0, 1)
    s = np.sin(2 * math.pi * np.cumsum(880 - 260 * v) / SR) * np.sin(math.pi * v) ** 1.4 * .10
    a = banda_movil(seg, lambda q: 1500 if q < k else 900, rng, .8) * np.where(u < k, .10, .16) * np.sin(math.pi * np.where(u < k, u / k, v)) ** 1.2
    return norma(x + s + a)


def tiza(rng, trazos=(.10, .08, .12), pausa=.05):
    """Tiza sobre pizarra: un trazo por cada valor (segundos) con su golpecito de entrada."""
    c, t = [], 0.0
    for d in trazos:
        r = banda_movil(d, lambda u, f=rng.uniform(2300, 3400): f * (1 + .25 * u), rng, .7) * campana(d, .45, .45)
        r = r * (.7 + .3 * np.sign(np.sin(2 * math.pi * rng.uniform(70, 120) * _t(d))))
        c += [(tic(rng, rng.uniform(1500, 2100)), .55, t), (norma(r), .8, t + .004)]; t += d + pausa * rng.uniform(.7, 1.3)
    return norma(suma(*c))


def coctelera(rng, seg=.36, golpes=3):
    """Hielo que choca dentro de un vaso de metal."""
    y = np.zeros(_n(seg) + SR // 3)
    for k in range(golpes):
        for _ in range(7):
            f = rng.uniform(1900, 5200); d = rng.uniform(.006, .022)
            g = modos(d * 5, [f, f * 1.53, f * 2.2], [1, .6, .35], [d, d * .7, d * .4], rng) * rng.uniform(.2, 1)
            i = _n(max((k + rng.normal(0, .07)) * seg / golpes, 0)); y[i:i + len(g)] += g
        a = filtro(ruido(.07, rng), 600, 4500, 2) * cae(.07, .018, .006) * .10
        i = _n(k * seg / golpes); y[i:i + len(a)] += a
    return norma(y)


def vapor(rng, seg=.7):
    """Chorro de vapor por las orejas."""
    u = np.linspace(0, 1, _n(seg))
    x = filtro(ruido(seg, rng), 1700, 9500, 2) * np.minimum(1, u / .06) * (1 - u) ** 1.3
    return norma(norma(x) + .10 * np.sin(2 * math.pi * np.cumsum(1900 + 260 * u) / SR) * np.minimum(1, u / .08) * (1 - u) ** 1.6)


def apagado(rng, seg=.55, f0=620, f1=70):
    """Aparato que se queda sin corriente: el tono se cae y salta el relé."""
    x = barrido((f0, f1), seg) + .4 * barrido((f0 * 2.01, f1 * 2.01), seg)
    return norma(suma((filtro(x, 50, 2600, 2) * np.linspace(1, 0, _n(seg)) ** .8, .7, 0), (norma(neon(rng, seg)) * np.linspace(1, 0, _n(seg)) ** 1.5, .4, 0), (rele(rng), 1, seg - .10)))


def andador(rng):
    """Un apoyo del andador: tubo de aluminio y taco de goma."""
    return norma(suma((metal(rng, 1050, .22, .5, .030), .55, 0), (tumbo(rng, 190, 90, .025, .10, .7), 1, .004), (metal(rng, 1430, .16, .4, .020), .30, .035)))


def bandera(rng, seg=.8, golpes=5):
    """Tela que restalla al aire."""
    c, t = [], 0.0
    for _ in range(golpes):
        a = filtro(ruido(.10, rng, .6), 180, 3000, 2) * cae(.10, .020, .006)
        c.append((norma(a), rng.uniform(.5, 1), t)); t += seg / golpes * rng.uniform(.75, 1.25)
    return norma(suma(*c))


# ---------------------------------------------------------------- recetas con nombre

def _choque(rng, fuerza=1.0):
    return norma(satura(suma((tumbo(rng, 150, 36, .20, .8), 1.15 * fuerza, 0), (chapa(rng, .9, tau=.13 * fuerza), 1, 0), (vidrios(rng, 1.0), .50 * fuerza, .012),
                             (chapa(rng, .5, 30, 240, 4200, .07), .5, .07), (escombros(rng, 1.1), .32, .14)), 1.9))


RECETAS = {
    "choque": lambda r: _choque(r, 1.0),
    "choque_leve": lambda r: norma(suma((tumbo(r, 120, 48, .10, .4), .9, 0), (chapa(r, .5, 28, 200, 3800, .07), 1, 0), (escombros(r, .7, 12), .35, .1))),
    "golpe": lambda r: tumbo(r),
    "golpe_tierra": lambda r: norma(suma((tumbo(r, 120, 46, .10, .4), 1, 0), (tierra(r), .55, .01))),
    "brota": lambda r: norma(suma((sube(r, .42), 1, 0), (hojas(r, .5, 1100), .55, .34), (crujido(r, .35, 30, 60, 420), .25, .05))),
    "hachazo": lambda r: norma(suma((madera(r, 190), 1, 0), (tumbo(r, 150, 60, .06, .3), .6, 0), (madera(r, 520, .2), .35, .004), (escombros(r, .3, 8), .12, .05))),
    "clavo": lambda r: norma(suma((metal(r, 1250, .5, 1.2, .10), 1, 0), (madera(r, 260, .25), .8, 0))),
    "yunque": lambda r: metal(r, 780, 1.0, 1.2, .26),
    "letrero": lambda r: norma(suma((tumbo(r, 140, 42, .16, .6), 1, 0), (chapa(r, 1.0, 40, 180, 4200, .22), .9, 0), (vidrios(r, .5, 26), .22, .03), (madera(r, 170), .5, 0))),
    "arbol_cae": lambda r: norma(satura(suma((tumbo(r, 110, 30, .30, 1.1), 1.25, 0), (madera(r, 130, .5), .8, 0), (crujido(r, .30, 60, 40, 300), .5, .01), (hojas(r, 1.3, 1300, lambda q: q.beta(1, 3.5)), .75, .01), (tierra(r, .6), .35, .02)), 1.6)),
    "caida_coche": lambda r: norma(suma((tumbo(r, 125, 38, .17, .6), 1.1, 0), (chapa(r, .6, 30, 150, 2600, .10), .7, 0), (escombros(r, .8, 16), .35, .06))),
    "hojas": lambda r: hojas(r), "fiu": lambda r: fiu(r), "pop": lambda r: pop(r), "ting": lambda r: ting(r), "caja": lambda r: caja(r),
    "billetes": lambda r: billetes(r), "aplauso": lambda r: aplauso(r), "rele": lambda r: rele(r), "chispa": lambda r: chispa(r), "tic": lambda r: tic(r),
    "tela": lambda r: tela(r), "vidrios": lambda r: vidrios(r), "derrape": lambda r: derrape(r), "pasada": lambda r: pasada(r), "trueno": lambda r: trueno(r),
    "crujido": lambda r: crujido(r), "limpia": lambda r: limpia(r), "tierra": lambda r: tierra(r), "escombros": lambda r: escombros(r),
    "salto": lambda r: norma(suma((fiu(r, .22, 500, 1900, 1100), .7, 0), (tumbo(r, 130, 60, .06, .25), .8, .16))),
    "bip": lambda r: bip(r), "paso": lambda r: paso(r), "ronquido": lambda r: ronquido(r), "tiza": lambda r: tiza(r), "coctelera": lambda r: coctelera(r),
    "vapor": lambda r: vapor(r), "apagado": lambda r: apagado(r), "andador": lambda r: andador(r), "bandera": lambda r: bandera(r), "resorte": lambda r: resorte(r),
    "palmada": lambda r: palmada(r),
}
GOLPE = {"brota": .43, "caja": .10, "pasada": .65, "fiu": .19, "tela": .10, "crujido": 1.2, "salto": .16}


def hacer(nombre, semilla=1, **k):
    """Efecto por nombre: receta con capas o cualquier función de este módulo con sus parámetros."""
    rng = np.random.default_rng(semilla)
    if k or nombre not in RECETAS:
        return globals()[nombre](rng, **k)
    return RECETAS[nombre](rng)
