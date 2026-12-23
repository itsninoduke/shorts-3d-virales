# Fuentes OFL para canal-faceless (descargar y poner en fonts/)

Todas son Open Font License — redistribuir con la comunidad es legal.
Verificado: soporte completo de acentos ES (á é í ó ú ñ ü ¿ ¡).

## Descarga rápida (una vez)

```bash
mkdir -p fonts && cd fonts

# Anton — títulos gruesos, miniaturas y subtítulos
curl -L -o Anton.zip "https://fonts.google.com/download?family=Anton"
unzip -o Anton.zip -d . && rm Anton.zip

# Archivo Black — alternativa titular
curl -L -o ArchivoBlack.zip "https://fonts.google.com/download?family=Archivo+Black"
unzip -o ArchivoBlack.zip -d . && rm ArchivoBlack.zip

# Montserrat — texto, gráficos documentales
curl -L -o Montserrat.zip "https://fonts.google.com/download?family=Montserrat"
unzip -o Montserrat.zip -d . && rm Montserrat.zip

# DM Sans — texto limpio
curl -L -o DMSans.zip "https://fonts.google.com/download?family=DM+Sans"
unzip -o DMSans.zip -d . && rm DMSans.zip

# Figtree — alternativa moderna
curl -L -o Figtree.zip "https://fonts.google.com/download?family=Figtree"
unzip -o Figtree.zip -d . && rm Figtree.zip

# JetBrains Mono — números, código, datos
curl -L -o JBMono.zip "https://fonts.google.com/download?family=JetBrains+Mono"
unzip -o JBMono.zip -d . && rm JBMono.zip

# Rubik — subtítulos (alternativa a Verdana Bold, mejor en 9:16)
curl -L -o Rubik.zip "https://fonts.google.com/download?family=Rubik"
unzip -o Rubik.zip -d . && rm Rubik.zip
```

## Qué usa cada formato

| Formato | Títulos/miniatura | Subtítulos | Datos/gráficos |
|---|---|---|---|
| low-poly | Anton | Rubik Bold | JetBrains Mono |
| roblox | Anton | Rubik Bold | JetBrains Mono |
| cartoon | Archivo Black | Rubik Bold | Montserrat |
| 3d-documental | Montserrat Bold | DM Sans | JetBrains Mono |
| 3d-animado | Anton | Rubik Bold | Montserrat |
| miniatura | Anton (Blender) | — | — |

## Licencia

Todas bajo SIL Open Font License 1.1 — se pueden redistribuir, modificar y usar
en proyectos comerciales, siempre que el texto de la licencia (OFL.txt, dentro de cada zip de
Google Fonts) acompañe a las fuentes. Hoy `fonts/` trae solo los .ttf: ver `LICENCIAS.md`.
