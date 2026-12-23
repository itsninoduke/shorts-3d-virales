"""Materiales de miniatura: arcilla, holograma (translucido + borde fresnel), tela, piel, cromo, pantalla."""
import bpy


def hexa(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i+2], 16)/255 for i in (0, 2, 4)]
    lin = [((x+.055)/1.055)**2.4 if x > .04045 else x/12.92 for x in c]
    return (*lin, a)


def _nuevo(nombre):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    return m, n, l, out


def _prin(n, color, rug=.6, **kw):
    b = n.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = hexa(color)
    b.inputs["Roughness"].default_value = rug
    for k, v in kw.items():
        key = k.replace("_", " ")
        if key in b.inputs:
            b.inputs[key].default_value = v
    return b


def arcilla(nombre, color, rug=.82):
    m, n, l, out = _nuevo(nombre)
    b = _prin(n, color, rug, Specular_IOR_Level=.25)
    l.new(b.outputs[0], out.inputs[0]) if False else l.new(b.outputs[0], out.inputs["Surface"])
    return m


def tela(nombre, color, rug=.88, bump=.35, escala=900):
    m, n, l, out = _nuevo(nombre)
    b = _prin(n, color, rug, Sheen_Weight=.35, Sheen_Roughness=.5)
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = escala
    noise.inputs["Detail"].default_value = 6
    bm = n.new("ShaderNodeBump")
    bm.inputs["Strength"].default_value = bump
    bm.inputs["Distance"].default_value = .002
    coord = n.new("ShaderNodeTexCoord")
    l.new(coord.outputs["Object"], noise.inputs["Vector"])
    l.new(noise.outputs["Fac"], bm.inputs["Height"])
    l.new(bm.outputs["Normal"], b.inputs["Normal"])
    l.new(b.outputs[0], out.inputs["Surface"])
    return m


def piel(nombre, color):
    m, n, l, out = _nuevo(nombre)
    b = _prin(n, color, .5, Subsurface_Weight=.25, Subsurface_Radius=(1.0, .35, .2), Specular_IOR_Level=.35)
    l.new(b.outputs[0], out.inputs["Surface"])
    return m


def metal(nombre, color, rug=.18):
    m, n, l, out = _nuevo(nombre)
    b = _prin(n, color, rug, Metallic=1.0)
    l.new(b.outputs[0], out.inputs["Surface"])
    return m


def laca(nombre, color, rug=.3, coat=.8):
    m, n, l, out = _nuevo(nombre)
    b = _prin(n, color, rug, Coat_Weight=coat, Coat_Roughness=.12, Specular_IOR_Level=.5)
    l.new(b.outputs[0], out.inputs["Surface"])
    return m


def emisivo(nombre, color, fuerza=3.0):
    m, n, l, out = _nuevo(nombre)
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = hexa(color)
    e.inputs["Strength"].default_value = fuerza
    l.new(e.outputs[0], out.inputs["Surface"])
    return m


def holograma(nombre, color, borde="#FFFFFF", opacidad=.9, fuerza=1.25, borde_fuerza=2.6, scan=0.0, scan_frec=90.0, borde_pot=1.4):
    """Translucido con relleno de color y borde blanco por fresnel (cara de perfil = mas blanca)."""
    m, n, l, out = _nuevo(nombre)
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .3
    ramp = n.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = .12
    ramp.inputs["From Max"].default_value = .85
    l.new(lw.outputs["Fresnel"], ramp.inputs["Value"])
    tr = n.new("ShaderNodeBsdfTransparent")
    cuerpo = n.new("ShaderNodeEmission")
    cuerpo.inputs["Color"].default_value = hexa(color)
    cuerpo.inputs["Strength"].default_value = fuerza
    # algo de difuso para que se lea el volumen
    dif = _prin(n, color, .6)
    dif.inputs["Emission Color"].default_value = hexa(color)
    dif.inputs["Emission Strength"].default_value = fuerza*.55
    if scan:
        co = n.new("ShaderNodeTexCoord")
        sep = n.new("ShaderNodeSeparateXYZ")
        mul = n.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = scan_frec
        sn = n.new("ShaderNodeMath")
        sn.operation = "SINE"
        mp = n.new("ShaderNodeMapRange")
        mp.inputs["From Min"].default_value = -1
        mp.inputs["From Max"].default_value = 1
        mp.inputs["To Min"].default_value = 1.0-scan
        mp.inputs["To Max"].default_value = 1.0+scan*.6
        mfx = n.new("ShaderNodeMath")
        mfx.operation = "MULTIPLY"
        mfx.inputs[1].default_value = fuerza
        l.new(co.outputs["Object"], sep.inputs[0])
        l.new(sep.outputs["Z"], mul.inputs[0])
        l.new(mul.outputs[0], sn.inputs[0])
        l.new(sn.outputs[0], mp.inputs["Value"])
        l.new(mp.outputs[0], mfx.inputs[0])
        l.new(mfx.outputs[0], cuerpo.inputs["Strength"])
    mixc = n.new("ShaderNodeMixShader")
    mixc.inputs[0].default_value = .45
    l.new(cuerpo.outputs[0], mixc.inputs[1])
    l.new(dif.outputs[0], mixc.inputs[2])
    mix_t = n.new("ShaderNodeMixShader")
    mix_t.inputs[0].default_value = 1.0-opacidad
    l.new(mixc.outputs[0], mix_t.inputs[1])
    l.new(tr.outputs[0], mix_t.inputs[2])
    rim = n.new("ShaderNodeEmission")
    rim.inputs["Color"].default_value = hexa(borde)
    rim.inputs["Strength"].default_value = borde_fuerza
    # mascara de borde: 1 - facing remapeado
    pw = n.new("ShaderNodeMath")
    pw.operation, pw.inputs[1].default_value = "POWER", borde_pot
    fin = n.new("ShaderNodeMixShader")
    for (a, b) in ((ramp.outputs[0], pw.inputs[0]), (pw.outputs[0], fin.inputs[0]),
                   (mix_t.outputs[0], fin.inputs[1]), (rim.outputs[0], fin.inputs[2])):
        l.new(a, b)
    # caras traseras invisibles: solo se ve la superficie frontal (sin patrones internos raros)
    geo = n.new("ShaderNodeNewGeometry")
    tr2 = n.new("ShaderNodeBsdfTransparent")
    back = n.new("ShaderNodeMixShader")
    l.new(geo.outputs["Backfacing"], back.inputs[0])
    l.new(fin.outputs[0], back.inputs[1])
    l.new(tr2.outputs[0], back.inputs[2])
    l.new(back.outputs[0], out.inputs["Surface"])
    return m


def interior_oscuro(m, factor=.12):
    """Material con la cara interior (caras traseras) muy oscura: el hueco de una capucha."""
    n, l = m.node_tree.nodes, m.node_tree.links
    out = next(x for x in n if x.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    geo = n.new("ShaderNodeNewGeometry")
    sombra = n.new("ShaderNodeBsdfDiffuse")
    sombra.inputs["Color"].default_value = (.01, .004, .004, 1)
    mix = n.new("ShaderNodeMixShader")
    l.new(geo.outputs["Backfacing"], mix.inputs[0])
    l.new(src, mix.inputs[1])
    l.new(sombra.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs["Surface"])
    return m


def _por_modo(nombre, spec, zona, color_real, kind="tela"):
    modo = spec.get("modo", "real")
    if modo == "arcilla":
        m = arcilla(f"{nombre}_{zona}", spec.get("color", "#9A9A9A"))
        return interior_oscuro(m) if zona == "extra" and spec.get("capucha") else m
    if modo == "holograma":
        return holograma(f"{nombre}_{zona}", spec.get("color", "#1D75E6"), opacidad=spec.get("opacidad", .78))
    if kind == "piel":
        return piel(f"{nombre}_{zona}", color_real)
    if kind == "pelo":
        return tela(f"{nombre}_{zona}", color_real, rug=.55, bump=.15, escala=2500)
    if kind == "cuero":
        return laca(f"{nombre}_{zona}", color_real, rug=.4, coat=.4)
    return tela(f"{nombre}_{zona}", color_real)


def materiales_humano(spec, nombre):
    torso = spec.get("torso", "#808890")
    ms = [
        _por_modo(nombre, spec, "piel", spec.get("piel", "#D9A98B"), "piel"),
        _por_modo(nombre, spec, "pelo", spec.get("pelo_color", "#3B2A1E"), "pelo"),
        _por_modo(nombre, spec, "torso", torso),
        _por_modo(nombre, spec, "piernas", spec.get("piernas", "#2B3140")),
        _por_modo(nombre, spec, "zapatos", spec.get("zapatos", "#1C1C1E"), "cuero"),
        _por_modo(nombre, spec, "extra", spec.get("extra", torso)),
        _por_modo(nombre, spec, "mochila", spec.get("mochila_color", "#2B2F36")),
        _por_modo(nombre, spec, "mangas", spec.get("mangas_color", torso)),
        _por_modo(nombre, spec, "texto", spec.get("texto_color", "#F4F4F4")),
    ]
    return ms
