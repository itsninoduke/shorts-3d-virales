"""Prendas para las personas de la miniatura (W24 v1): tubos de ropa modelados sobre las secciones del cuerpo.

Sin bpy: trabaja con numpy. Cada prenda es una malla de anillos (secciones elipticas medidas en el cuerpo + holgura),
con remates (cuello, dobladillo, punos, cinturon, cremallera, bolsillo). Las secciones se miden en reposo; la pose
la aplica despues el esqueleto de kit_humano, igual que al cuerpo.
"""
import math

import numpy as np


def _base_ortho(d):
    d = d/np.linalg.norm(d)
    ref = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < .9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(d, ref)
    u /= np.linalg.norm(u)
    return d, u, np.cross(d, u)


def _tubo(anillos):
    """anillos: (n, m, 3) -> (puntos, caras) con las caras hacia fuera."""
    n, m, _ = anillos.shape
    pts = anillos.reshape(-1, 3)
    caras = []
    for i in range(n-1):
        for j in range(m):
            a, b = i*m+j, i*m+(j+1) % m
            caras.append((a, b, (i+1)*m+(j+1) % m, (i+1)*m+j))
    # orientacion: normal media apunta lejos del eje
    eje = anillos.mean(axis=1)
    mal = 0
    for (a, b, c, d) in caras[::3]:
        nrm = np.cross(pts[b]-pts[a], pts[d]-pts[a])
        centro = (pts[a]+pts[b]+pts[c]+pts[d])/4
        fuera = centro-eje[a//m]
        mal += 1 if nrm@fuera < 0 else -1
    if mal > 0:
        caras = [f[::-1] for f in caras]
    return pts, caras


def medir_anillos(P, a, b, t0, t1, n, holgura, nseg=24, rizo=0.0, ensanche=0.0, losa=.035, centro_fijo=None):
    """Secciones elipticas de los puntos P a lo largo del segmento a->b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    largo = np.linalg.norm(b-a)
    d, u, w = _base_ortho(b-a)
    par = (P-a)@d
    ang = np.linspace(0, 2*math.pi, nseg, endpoint=False)
    out = []
    for i, t in enumerate(np.linspace(t0, t1, n)):
        s = t*largo
        sel = np.abs(par-s) < losa
        if sel.sum() < 8:
            sel = np.argsort(np.abs(par-s))[:24]
        Q = P[sel]
        c = Q.mean(axis=0) if centro_fijo is None else np.asarray(centro_fijo, float)
        c = c+d*(s-(c-a)@d)
        ru = max(np.percentile(np.abs((Q-c)@u), 97), .025)
        rw = max(np.percentile(np.abs((Q-c)@w), 97), .025)
        h = holgura+rizo*math.sin(i*1.9+t*7)+ensanche*(t**4)
        out.append(c+np.outer(np.cos(ang), u)*(ru+h)+np.outer(np.sin(ang), w)*(rw+h))
    return np.array(out)


def aro(c, u, w, d, ru, rw, g, nseg=28, nsec=7):
    """Tubo en aro (dobladillo, cuello, puño, cinturon): seccion circular de radio g sobre una elipse."""
    ang = np.linspace(0, 2*math.pi, nseg, endpoint=False)
    sec = np.linspace(0, 2*math.pi, nsec, endpoint=False)
    anillos = []
    for th in ang:
        base = c+math.cos(th)*ru*u+math.sin(th)*rw*w
        rad = math.cos(th)*u+math.sin(th)*w
        anillos.append([base+g*(math.cos(s)*rad+math.sin(s)*d) for s in sec])
    anillos = np.array(anillos+[anillos[0]])
    pts, caras = _tubo(anillos)
    return pts[:-nsec], [tuple(i % (nseg*nsec) for i in f) for f in caras]


def caja(c, tam):
    hx, hy, hz = (t/2 for t in tam)
    p = np.array([(x, y, z) for x in (-hx, hx) for y in (-hy, hy) for z in (-hz, hz)])+np.asarray(c)
    return p, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def construir(v, bn, jt, spec):
    """v: vertices del cuerpo (reposo); bn: nombre de hueso dominante por vertice; jt: articulaciones.

    Devuelve (piezas, quitar_zonas, info). piezas = [(puntos, caras, zona)]."""
    tipo = spec.get("prendas", "chaqueta")  # sudadera | chaqueta | camiseta | jersey
    piezas = []
    info = {}
    esta = lambda *pref: np.array([b.startswith(pref) for b in bn])
    zp = jt["pelvis"][2]
    zn = jt["neck"][2]
    ease_t = {"sudadera": .024, "chaqueta": .02, "jersey": .014, "camiseta": .008}.get(tipo, .026)
    dob = {"sudadera": .095, "chaqueta": .13, "jersey": .06, "camiseta": .035}.get(tipo, .08)
    # ---- torso: del dobladillo a los hombros
    P = v[esta("pelvis", "pecho", "cuello", "muslo") & (np.abs(v[:, 0]) < .26) & (v[:, 2] > zp-dob-.06)]
    P = P[P[:, 2] < zn]
    ejeA, ejeB = np.array([0, jt["spine-2"][1], zp-dob]), np.array([0, jt["spine-2"][1], zn-.03])
    anillos = medir_anillos(P, ejeA, ejeB, 0, 1, 13, ease_t, nseg=28, rizo=.004 if tipo != "camiseta" else .002, losa=.03)
    # cuello: dos anillos manuales hacia la nuca
    d, u, w = _base_ortho(ejeB-ejeA)
    ang = np.linspace(0, 2*math.pi, 28, endpoint=False)
    cy = float(jt["neck"][1])
    extra = []
    for dz, ru, rw in ((.0, .11, .085), (.035, .066, .062)):
        c = np.array([0, cy, zn+dz])
        extra.append(c+np.outer(np.cos(ang), u)*ru+np.outer(np.sin(ang), w)*rw)
    anillos = np.vstack([anillos, np.array(extra)])
    pt, cr = _tubo(anillos)
    piezas.append((pt, cr, 2))
    info["torso"] = pt
    # remates del torso
    ru0 = np.linalg.norm(anillos[0][0]-anillos[0].mean(axis=0))
    c0 = anillos[0].mean(axis=0)
    ru_h = np.abs((anillos[0]-c0)@u).max()
    rw_h = np.abs((anillos[0]-c0)@w).max()
    banda = {"sudadera": .02, "chaqueta": .012, "jersey": .016, "camiseta": .008}.get(tipo, .01)
    p, f = aro(c0, u, w, d, ru_h, rw_h, banda)
    piezas.append((p, f, 2))
    cc = anillos[-2].mean(axis=0)
    p, f = aro(cc+np.array([0, 0, .01]), u, w, d, .07 if tipo != "sudadera" else .12, .066 if tipo != "sudadera" else .105,
               .018 if tipo != "sudadera" else .03)
    piezas.append((p, f, 2))
    ymin = lambda zz: float(info["torso"][(np.abs(info["torso"][:, 0]) < .05) & (np.abs(info["torso"][:, 2]-zz) < .05), 1].min())
    if tipo == "chaqueta":
        z0, z1 = zp-dob+.02, zn-.0
        zc = (z0+z1)/2
        pp, ff = caja((0, ymin(zc)-.003, zc), (.014, .012, z1-z0))
        piezas.append((pp, ff, 5))
        for sx in (-1, 1):  # solapas
            pp, ff = caja((sx*.055, ymin(zn-.05)-.004, zn-.04), (.045, .02, .10))
            piezas.append((pp, ff, 2))
    if tipo == "sudadera":
        zb = zp+.02
        pp, ff = caja((0, ymin(zb)+.006, zb), (.26, .05, .11))
        piezas.append((pp, ff, 2))
        for sx in (-1, 1):
            pp, ff = caja((sx*.04, ymin(zn-.1)-.004, zn-.1), (.012, .012, .15))
            piezas.append((pp, ff, 5))
    # ---- pelvis + piernas
    Pp = v[esta("pelvis", "muslo") & (np.abs(v[:, 0]) < .26) & (v[:, 2] > zp-.12) & (v[:, 2] < zp+.1)]
    a1, b1 = np.array([0, jt["pelvis"][1], zp+.075]), np.array([0, jt["pelvis"][1], zp-.1])
    pel = medir_anillos(Pp, a1, b1, 0, 1, 4, .026, nseg=28, losa=.03)
    pt, cr = _tubo(pel)
    piezas.append((pt, cr, 3))
    pc = pel[0].mean(axis=0)
    d2, u2, w2 = _base_ortho(b1-a1)
    p, f = aro(pc+np.array([0, 0, .012]), u2, w2, d2, np.abs((pel[0]-pc)@u2).max(), np.abs((pel[0]-pc)@w2).max(), .012)
    piezas.append((p, f, 5))
    largo_t1 = .55 if spec.get("pantalon") == "corto" else .985
    for s, lado in (("l", "L"), ("r", "R")):
        PL = v[esta(f"muslo_{lado}", f"pierna_{lado}")]
        A, B = jt[f"{s}-upper-leg"], jt[f"{s}-ankle"]
        an = medir_anillos(PL, A, B, .10, largo_t1, 9, .016, nseg=22, rizo=.004, ensanche=.010, losa=.04)
        pt, cr = _tubo(an)
        piezas.append((pt, cr, 3))
    # ---- mangas
    mangas = spec.get("mangas", "larga")
    if mangas != "sin":
        for s, lado in (("l", "L"), ("r", "R")):
            Pb = v[esta(f"brazo_{lado}")]
            S, E, H = jt[f"{s}-shoulder"], jt[f"{s}-elbow"], jt[f"{s}-hand"]
            if mangas == "larga":
                a1 = medir_anillos(Pb, S, E, 0, 1, 5, ease_t*.7, nseg=18, losa=.04)
                Pa = v[esta(f"antebrazo_{lado}")]
                a2 = medir_anillos(Pa, E, H, 0, .93, 5, ease_t*.6, nseg=18, rizo=.003, losa=.04)
                an = np.vstack([a1, a2])
                fin = an[-1]
            else:
                an = medir_anillos(Pb, S, E, 0, .56, 5, ease_t*.8, nseg=18, losa=.04)
                fin = an[-1]
            pt, cr = _tubo(an)
            piezas.append((pt, cr, 7))
            cf = fin.mean(axis=0)
            dd = an[-1].mean(axis=0)-an[-2].mean(axis=0)
            dd, uu, ww = _base_ortho(dd)
            p, f = aro(cf, uu, ww, dd, np.abs((fin-cf)@uu).max(), np.abs((fin-cf)@ww).max(), .011 if tipo != "camiseta" else .006)
            piezas.append((p, f, 7))
            info[f"manga_fin_{lado}"] = .56 if mangas != "larga" else None
    return piezas, {2, 3, 7}, info
