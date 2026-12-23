"""Atlas original: seis personajes × diez expresiones; solo biblioteca estándar.

También funciona dentro del Python de Blender, sin instalar Pillow.
"""
import math
import struct
import zlib
from pathlib import Path

EXPRESIONES = ("neutral", "sonrisa", "abierta", "dientes", "enfado",
               "furia", "gafas", "bigote", "sorpresa", "triste")
REPARTO = {
    "Nico": {"camiseta": "#168F88", "accesorio": "gorra"},
    "Lola": {"camiseta": "#D77346", "accesorio": None},
    "Bruno": {"camiseta": "#A79861", "accesorio": "sheriff"},
    "Vera": {"camiseta": "#487ABB", "accesorio": "sol"},
    "Teo": {"camiseta": "#CFB53C", "accesorio": None},
    "Inés": {"camiseta": "#9560AD", "accesorio": None},
}


def generar_atlas(destino, lado=128):
    """PNG RGB, filas en orden REPARTO; no sobrescribe ningún recurso ajeno."""
    if lado < 64:
        raise ValueError("El atlas necesita celdas de al menos 64 px")
    ancho, alto = lado * len(EXPRESIONES), lado * len(REPARTO)
    pix = bytearray([255]) * (ancho * alto * 3)
    for fila, nombre in enumerate(REPARTO):
        for columna, expresion in enumerate(EXPRESIONES):
            def punto(x, y, radio, color=(22, 24, 27)):
                x, y, radio = x * lado, y * lado, radio * lado
                for py in range(max(0, int(y-radio)), min(lado, int(y+radio)+1)):
                    for px in range(max(0, int(x-radio)), min(lado, int(x+radio)+1)):
                        if (px-x)**2 + (py-y)**2 <= radio**2:
                            i = ((fila*lado+py)*ancho+columna*lado+px)*3
                            pix[i:i+3] = bytes(color)

            def linea(puntos, grosor=.014, color=(22, 24, 27)):
                for a, b in zip(puntos, puntos[1:]):
                    pasos = max(2, int(math.dist(a, b)*lado*2))
                    for i in range(pasos+1):
                        t = i/pasos
                        punto(a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t, grosor, color)

            ojos_y = .40 + (fila % 3 - 1)*.013
            for x in (.34, .66):
                if expresion == "furia":
                    linea([(x+(.008+.08*t/60)*math.cos(t*.30),
                            ojos_y+(.008+.08*t/60)*math.sin(t*.30)) for t in range(61)],
                          .006, (210, 25, 32))
                else:
                    punto(x, ojos_y, .025 if expresion != "sorpresa" else .038)
                if expresion == "gafas":
                    linea([(x+.105*math.cos(t*math.tau/48), ojos_y+.085*math.sin(t*math.tau/48))
                           for t in range(49)], .018, (241, 187, 32))
            if expresion == "gafas":
                linea([(.45, ojos_y), (.55, ojos_y)], .016, (241, 187, 32))
            if expresion in ("enfado", "furia"):
                linea([(.24, .27), (.43, .33)])
                linea([(.57, .33), (.76, .27)])
            if expresion in ("abierta", "sorpresa"):
                for y in (.65, .69, .73):
                    punto(.50, y, .07)
                punto(.50, .75, .035, (222, 96, 112))
            elif expresion == "dientes":
                for y in (.65, .68, .71):
                    linea([(.35, y), (.65, y)], .026)
                linea([(.37, .67), (.63, .67)], .021, (255, 255, 255))
                for x in (.43, .50, .57):
                    linea([(x, .65), (x, .70)], .006)
            elif expresion in ("sonrisa", "gafas", "bigote"):
                linea([(.32+i*.018, .66+.08*math.sin(i*math.pi/20)) for i in range(21)])
            elif expresion in ("triste", "enfado", "furia"):
                linea([(.35+i*.015, .72-.05*math.sin(i*math.pi/20)) for i in range(21)])
            else:
                linea([(.42, .70), (.58, .70)])
            if expresion == "bigote" or nombre == "Bruno":
                linea([(.30, .62), (.42, .57), (.50, .60), (.58, .57), (.70, .62)],
                      .045 if expresion == "bigote" else .028)
            if nombre == "Lola":
                for x in (.25, .75):
                    punto(x, .55, .018, (227, 156, 146))

    def chunk(tipo, data):
        return struct.pack(">I", len(data))+tipo+data+struct.pack(">I", zlib.crc32(tipo+data)&0xffffffff)
    raw = b"".join(b"\0"+pix[y*ancho*3:(y+1)*ancho*3] for y in range(alto))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(png+chunk(b"IDAT", zlib.compress(raw))+chunk(b"IEND", b""))
    return destino


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destino", type=Path)
    generar_atlas(p.parse_args().destino)
