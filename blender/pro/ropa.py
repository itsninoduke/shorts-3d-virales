"""Vestuario pintado: texturas de cuerpo (2048x1024), parches y símbolos de pupila. Se corre con Python y Pillow, no con Blender.

    python ropa.py <carpeta_img> <carpeta_fuentes>

En la textura del cuerpo, x = 0,5 es el centro del pecho, x = 0 y 1 la espalda; y = 1 es el cuello, y = 0 la entrepierna.
"""
import math
import random
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, SS = 2048, 1024, 2
TINTA = "#2B0E12"


class Lienzo:
    def __init__(self, color):
        self.im = Image.new("RGB", (W * SS, H * SS), color)
        self.d = ImageDraw.Draw(self.im)

    def p(self, u, v):
        return (u * W * SS, (1 - v) * H * SS)

    def poli(self, pts, color, tinta=9, cerrado=True, borde=TINTA):
        q = [self.p(*a) for a in pts]
        if color:
            self.d.polygon(q, fill=color)
        if tinta:
            self.trazo(pts + ([pts[0]] if cerrado else []), tinta, borde)

    def trazo(self, pts, ancho=9, color=TINTA):
        q = [self.p(*a) for a in pts]
        w = int(ancho * SS)
        self.d.line(q, fill=color, width=w, joint="curve")
        for x, y in q:
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    def punteado(self, pts, ancho=5, color="#E9C46A", paso=22, hueco=14):
        q = [self.p(*a) for a in pts]
        for (x0, y0), (x1, y1) in zip(q, q[1:]):
            L = math.hypot(x1 - x0, y1 - y0); t = 0
            while t < L:
                a, b = t / L, min((t + paso * SS) / L, 1)
                self.d.line((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b), fill=color, width=int(ancho * SS))
                t += (paso + hueco) * SS

    def disco(self, u, v, r, color, tinta=7, borde=TINTA):
        x, y = self.p(u, v); r *= SS
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=color, outline=borde if tinta else None, width=int(tinta * SS))

    def caja(self, u0, v0, u1, v1, color, tinta=9, radio=18, borde=TINTA):
        x0, y0 = self.p(u0, v1); x1, y1 = self.p(u1, v0)
        self.d.rounded_rectangle((x0, y0, x1, y1), radius=radio * SS, fill=color, outline=borde if tinta else None, width=int(tinta * SS))

    def texto(self, u, v, t, fuente, tam, color):
        f = ImageFont.truetype(str(FUENTES / fuente), tam * SS)
        x, y = self.p(u, v)
        self.d.text((x, y), t, font=f, fill=color, anchor="mm")

    def estrella(self, u, v, r, color, puntas=5, tinta=6, bolas=False):
        x, y = self.p(u, v); r *= SS
        q = [(x + math.sin(i * math.pi / puntas) * r * (1 if i % 2 == 0 else .45), y - math.cos(i * math.pi / puntas) * r * (1 if i % 2 == 0 else .45)) for i in range(puntas * 2)]
        self.d.polygon(q, fill=color)
        self.d.line(q + [q[0]], fill=TINTA, width=int(tinta * SS), joint="curve")
        if bolas:
            for i in range(0, puntas * 2, 2):
                b = r * .13
                self.d.ellipse((q[i][0] - b, q[i][1] - b, q[i][0] + b, q[i][1] + b), fill=color, outline=TINTA, width=int(tinta * SS * .8))

    def sombra_borde(self):
        """Oscurece muy poco espalda y bajos: volumen sin perder el color plano."""
        g = Image.new("L", (256, 128), 255)
        px = g.load()
        for i in range(256):
            for j in range(128):
                k = 1 - .10 * abs(i / 128 - 1) ** 2 - .10 * (j / 127) ** 3
                px[i, j] = int(255 * k)
        g = g.resize(self.im.size, Image.BICUBIC)
        self.im = Image.composite(self.im, Image.eval(self.im, lambda v: int(v * .55)), g)
        self.d = ImageDraw.Draw(self.im)

    def guardar(self, nombre):
        self.sombra_borde()
        self.im.resize((W, H), Image.LANCZOS).save(IMG / f"ropa_{nombre}.png")


def cuello_camisa(z, color, sombra):
    z.poli([(.40, 1.0), (.435, .80), (.50, .895), (.565, .80), (.60, 1.0)], sombra, 0)
    z.poli([(.385, 1.0), (.425, .785), (.50, .90), (.47, 1.0)], color)
    z.poli([(.615, 1.0), (.575, .785), (.50, .90), (.53, 1.0)], color)


def bolsillo(z, u, v, an, al, color, tapa=True, boton="#F3E3C3"):
    z.caja(u - an / 2, v - al / 2, u + an / 2, v + al / 2, color, 7, 14)
    if tapa:
        z.poli([(u - an / 2 - .004, v + al / 2), (u - an / 2 - .004, v + al * .16), (u, v - al * .06), (u + an / 2 + .004, v + al * .16), (u + an / 2 + .004, v + al / 2)], color, 7)
        z.disco(u, v + al * .10, 8, boton, 4)


def gruero():
    z = Lienzo("#F2DFB8")
    for v in (.80, .885, .97):                         # camiseta de rayas
        z.poli([(0, v - .022), (1, v - .022), (1, v + .022), (0, v + .022)], "#E8742A", 0)
    az, osc, luz = "#2F66B0", "#234E8A", "#4C86D0"
    z.poli([(0, 0), (1, 0), (1, .46), (.66, .46), (.635, .70), (.365, .70), (.34, .46), (0, .46)], az)
    z.punteado([(.012, .44), (.345, .44)], 5); z.punteado([(.655, .44), (.99, .44)], 5)
    z.punteado([(.378, .685), (.622, .685)], 5); z.punteado([(.352, .46), (.375, .68)], 5); z.punteado([(.648, .46), (.625, .68)], 5)
    for s in (-1, 1):                                  # tirantes
        z.poli([(.5 + s * .118, .70), (.5 + s * .078, .70), (.5 + s * .10, 1.0), (.5 + s * .145, 1.0)], az)
        z.poli([(.5 + s * .355, .46), (.5 + s * .315, .46), (.5 + s * .29, 1.0), (.5 + s * .335, 1.0)], az)
        z.disco(.5 + s * .098, .672, 21, "#F0B93A", 6); z.disco(.5 + s * .098, .672, 8, "#C98A1B", 0)
    z.caja(.425, .47, .575, .635, luz, 7, 20)
    z.punteado([(.433, .62), (.567, .62)], 4)
    z.caja(.442, .505, .558, .592, "#FF8A1F", 6, 14); z.texto(.5, .548, "GRÚAS", "Archivo-Black-400.ttf", 46, "#FFF4DC")
    for s in (-1, 1):
        z.poli([(.5 + s * .10, .33), (.5 + s * .20, .36), (.5 + s * .215, .12), (.5 + s * .115, .12)], None, 6)
        z.punteado([(.5 + s * .11, .315), (.5 + s * .195, .342)], 4)
    z.trazo([(.5, 0), (.5, .30)], 6)
    z.caja(.03, .16, .13, .36, osc, 6, 16)
    z.guardar("gruero")


def sheriff():
    k, osc = "#D3AE72", "#B98F54"
    z = Lienzo(k)
    z.poli([(0, 0), (1, 0), (1, .24), (0, .24)], "#5A3A22", 0)
    z.trazo([(.5, .22), (.5, .86)], 6)
    for v in (.34, .46, .58, .70):
        z.disco(.522, v, 9, "#F5E6C8", 4)
    for s in (-1, 1):
        bolsillo(z, .5 + s * .125, .60, .115, .19, osc)
        z.poli([(.5 + s * .20, 1.0), (.5 + s * .29, 1.0), (.5 + s * .285, .93), (.5 + s * .205, .93)], osc, 6)
    cuello_camisa(z, k, "#F7EEDC")
    z.poli([(.482, .865), (.518, .865), (.526, .80), (.53, .44), (.50, .385), (.47, .44), (.474, .80)], "#2E5B3C", 7)
    z.poli([(.478, .875), (.522, .875), (.514, .81), (.486, .81)], "#3A7350", 6)
    z.estrella(.622, .775, 56, "#F5C33B", 5, 7, True); z.disco(.622, .772, 14, "#E09A1C", 4)
    z.caja(.0, .215, 1.0, .325, "#3A2317", 8, 0)
    z.caja(.455, .20, .545, .34, "#E8B437", 7, 14); z.caja(.478, .235, .522, .305, "#3A2317", 5, 8)
    for u in (.12, .25, .36, .64, .75, .88):
        z.caja(u - .012, .205, u + .012, .335, "#4B2F20", 5, 5)
    z.trazo([(.5, 0), (.5, .20)], 6)
    z.guardar("sheriff")


def obrero():
    z = Lienzo("#FF7A1C")
    z.poli([(0, 0), (1, 0), (1, .24), (0, .24)], "#3E5C86", 0); z.trazo([(0, .24), (1, .24)], 9)
    z.poli([(.445, .24), (.555, .24), (.565, 1.0), (.435, 1.0)], "#2C4A86", 8)
    for a, b in ((.36, .46),):
        z.poli([(0, a), (.447, a), (.446, b), (0, b)], "#F9F27A", 7); z.poli([(1, a), (.553, a), (.554, b), (1, b)], "#F9F27A", 7)
        z.poli([(0, a + .03), (.447, a + .03), (.446, b - .03), (0, b - .03)], "#E9EDF0", 0); z.poli([(1, a + .03), (.553, a + .03), (.554, b - .03), (1, b - .03)], "#E9EDF0", 0)
    for s in (-1, 1):
        z.poli([(.5 + s * .135, .46), (.5 + s * .195, .46), (.5 + s * .20, 1.0), (.5 + s * .14, 1.0)], "#F9F27A", 7)
        z.poli([(.5 + s * .152, .46), (.5 + s * .178, .46), (.5 + s * .183, 1.0), (.5 + s * .157, 1.0)], "#E9EDF0", 0)
    z.trazo([(.5, 0), (.5, .22)], 6)
    z.guardar("obrero")


def viejita():
    z = Lienzo("#B58AD6")
    z.poli([(0, 0), (1, 0), (1, .34), (0, .34)], "#5C3C86", 8)
    r = random.Random(4)
    for _ in range(70):
        u, v = r.random(), r.uniform(.02, .31)
        for i in range(5):
            a = i * 1.2566; x, y = z.p(u, v)
            z.d.ellipse((x + math.cos(a) * 17 * SS - 10 * SS, y + math.sin(a) * 17 * SS - 10 * SS, x + math.cos(a) * 17 * SS + 10 * SS, y + math.sin(a) * 17 * SS + 10 * SS), fill="#F6C1DC")
        z.disco(u, v, 8, "#FFE27A", 0)
    z.poli([(.462, .34), (.538, .34), (.56, 1.0), (.44, 1.0)], "#FBF2E2", 8)
    for v in (.42, .53, .64, .75):
        z.disco(.445 - .01, v, 11, "#FFF6DD", 5)
    for s in (-1, 1):
        z.trazo([(.5 + s * .09, .46), (.5 + s * .17, .46), (.5 + s * .165, .38)], 6)
    for i in range(13):
        a = math.pi * i / 12
        z.disco(.5 - math.cos(a) * .085, .95 - math.sin(a) * .16, 15, "#FFFDF4", 5)
    z.guardar("viejita")


def conductores():
    z = Lienzo("#E5484D")                               # sudadera
    z.poli([(.40, 1.0), (.42, .80), (.50, .74), (.58, .80), (.60, 1.0)], "#B8323A", 8)
    for s in (-1, 1):
        z.trazo([(.5 + s * .035, .82), (.5 + s * .04, .56)], 9, "#FFF4E2")
    z.poli([(.36, .16), (.40, .38), (.60, .38), (.64, .16)], "#CF3A41", 8)
    z.poli([(0, 0), (1, 0), (1, .10), (0, .10)], "#38507A", 8)
    z.guardar("sudadera")
    z = Lienzo("#3C4657")                               # traje
    z.poli([(.415, 1.0), (.50, .42), (.585, 1.0)], "#FAF7F0", 8)
    z.poli([(.483, .93), (.517, .93), (.528, .58), (.50, .47), (.472, .58)], "#D8372F", 7)
    z.poli([(.40, 1.0), (.50, .42), (.445, .62), (.40, .70), (.36, .82)], "#4C586C", 8); z.poli([(.60, 1.0), (.50, .42), (.555, .62), (.60, .70), (.64, .82)], "#4C586C", 8)
    z.trazo([(.5, .42), (.5, .0)], 7); z.disco(.52, .33, 11, "#20252E", 5); z.disco(.52, .20, 11, "#20252E", 5)
    z.poli([(.60, .66), (.655, .67), (.652, .74), (.603, .73)], "#FAF7F0", 6)
    z.guardar("traje")
    z = Lienzo("#18A79B")                               # hawaiana
    r = random.Random(9)
    for _ in range(46):
        u, v = r.random(), r.random(); x, y = z.p(u, v); c = r.choice(["#FFE066", "#FF7B54", "#FFF4E2"])
        for i in range(5):
            a = i * 1.2566 + u * 6
            z.d.ellipse((x + math.cos(a) * 30 * SS - 21 * SS, y + math.sin(a) * 30 * SS - 21 * SS, x + math.cos(a) * 30 * SS + 21 * SS, y + math.sin(a) * 30 * SS + 21 * SS), fill=c)
        z.disco(u, v, 15, "#E5484D", 0)
    z.trazo([(.5, 0), (.5, .86)], 7); cuello_camisa(z, "#1DBBAE", "#FBE9D0")
    z.poli([(0, 0), (1, 0), (1, .14), (0, .14)], "#E8DCC2", 8)
    z.guardar("hawaiana")
    z = Lienzo("#FFF4E2")                               # rayas marineras
    for v in [.12 + .11 * i for i in range(8)]:
        z.poli([(0, v), (1, v), (1, v + .045), (0, v + .045)], "#2D4B8E", 0)
    z.poli([(0, 0), (1, 0), (1, .12), (0, .12)], "#C9423A", 8)
    z.guardar("rayas")
    z = Lienzo("#5E7D4F")                               # mecánico
    z.trazo([(.5, .0), (.5, .92)], 8)
    for s in (-1, 1):
        bolsillo(z, .5 + s * .12, .66, .11, .16, "#6F9160")
    z.caja(.565, .755, .675, .815, "#FFF4E2", 6, 12); z.texto(.62, .785, "TALLER", "Archivo-Black-400.ttf", 34, "#C9423A")
    cuello_camisa(z, "#6F9160", "#F4F1E8"); z.caja(0, .26, 1, .34, "#3C5233", 7, 0)
    z.guardar("mecanico")


def billete_parche():
    """Parche de la gorra: billete de caricatura propio, con marco cosido."""
    w, h = 1024, 512
    im = Image.new("RGB", (w, h), "#E9F2D8"); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w - 1, h - 1), outline="#F7F3DF", width=26)
    d.rectangle((26, 26, w - 27, h - 27), fill="#8FBF7A", outline="#2F6B3A", width=12)
    d.rectangle((62, 62, w - 63, h - 63), outline="#D9EBC4", width=8)
    d.ellipse((w / 2 - 170, h / 2 - 190, w / 2 + 170, h / 2 + 190), fill="#D9EBC4", outline="#2F6B3A", width=12)
    f = ImageFont.truetype(str(FUENTES / "Archivo-Black-400.ttf"), 320)
    d.text((w / 2, h / 2 - 4), "$", font=f, fill="#2F6B3A", anchor="mm")
    f = ImageFont.truetype(str(FUENTES / "Archivo-Black-400.ttf"), 92)
    for x, y in ((190, 138), (w - 190, 138), (190, h - 138), (w - 190, h - 138)):
        d.text((x, y), "100", font=f, fill="#2F6B3A", anchor="mm")
    im.save(IMG / "parche_billete.png")


def simbolos():
    """Símbolos de pupila con alfa."""
    n = 512
    def nuevo():
        im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)
    im, d = nuevo()
    f = ImageFont.truetype(str(FUENTES / "Archivo-Black-400.ttf"), 470)
    d.text((n / 2, n / 2 - 6), "$", font=f, fill="#2FA84F", anchor="mm", stroke_width=22, stroke_fill="#0F3D1C"); im.save(IMG / "sim_dolar.png")
    im, d = nuevo()                                     # flecha en C como el cartel
    d.arc((60, 40, 420, 400), 100, 330, fill="#3A0A0D", width=112)
    d.polygon([(232, 250), (232, 500), (452, 376)], fill="#3A0A0D")
    d.arc((78, 58, 402, 382), 104, 328, fill="#FF2A1F", width=76)
    d.polygon([(254, 292), (254, 462), (408, 376)], fill="#FF2A1F")
    d.arc((100, 80, 380, 360), 106, 326, fill="#FFE9B8", width=20)
    im.save(IMG / "sim_flecha.png")
    im, d = nuevo()                                     # espiral de mareo
    pts = [(n / 2 + math.cos(t) * t * 13.5, n / 2 + math.sin(t) * t * 13.5) for t in [i * .08 for i in range(int(5.6 * math.pi / .08))]]
    d.line(pts, fill=TINTA, width=42, joint="curve"); im.save(IMG / "sim_espiral.png")
    im, d = nuevo()                                     # arbolito
    d.rectangle((226, 300, 286, 480), fill="#7A4A28", outline="#2B0E12", width=16)
    d.ellipse((70, 40, 442, 350), fill="#2B0E12"); d.ellipse((92, 62, 420, 328), fill="#55B02E"); d.ellipse((140, 90, 280, 200), fill="#8FDC4C")
    im.save(IMG / "sim_arbol.png")
    im, d = nuevo()                                     # estrella de ilusión
    q = [(n / 2 + math.sin(i * math.pi / 4) * (230 if i % 2 == 0 else 78), n / 2 - math.cos(i * math.pi / 4) * (230 if i % 2 == 0 else 78)) for i in range(8)]
    d.polygon(q, fill="#FFD84A", outline="#2B0E12", width=16); im.save(IMG / "sim_brillo.png")


if __name__ == "__main__":
    IMG, FUENTES = Path(sys.argv[1]), Path(sys.argv[2])
    gruero(); sheriff(); obrero(); viejita(); conductores(); billete_parche(); simbolos()
    print("ropa lista en", IMG)
