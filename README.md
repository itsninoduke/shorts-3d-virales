# Canal faceless con Claude

Skill de Claude Code para producir shorts faceless en español de punta a punta: guion, voz clonada, escenas 3D en Blender, render, música y efectos, subtítulos y video listo para subir, con controles de calidad que bloquean.

**El skill es gratis.** Algunos servicios que usa son de pago y corren con tus propias cuentas: tu plan de Claude y Fish Audio (la voz). Si no tienes Blender en tu máquina, el render en la nube gasta créditos de Higgsfield.

## Formatos

Low-poly, documental 3D, 3D animado, informacional con corte, cartoon (con el perfil pro nuevo), roblox y «Resulta que…» (datos curiosos con tarjetas). Low-poly y roblox traen además un modo premium en beta. Además, miniatura 3D y dos formatos de video generado con IA. Cada uno tiene su guía en [`formatos/`](formatos/).

## Instalar

```bash
# 1. Clona el repo en la carpeta de skills de Claude Code
git clone https://github.com/itsninoduke/shorts-3d-virales.git ~/.claude/skills/canal-faceless

# 2. Revisa qué te falta (Mac y Windows; en Windows escribe py en vez de python3)
cd ~/.claude/skills/canal-faceless
python3 setup/check.py

# 3. Instala lo que se puede instalar solo
python3 setup/check.py --instalar
```

Si ya tenías la versión anterior en `~/.claude/skills/shorts-3d-virales`, bórrala o muévela para no tener dos skills parecidos.

Después abre Claude Code y pide: «haz un short faceless sobre por qué duele pisar un Lego».

Los pasos completos están en [`SKILL.md`](SKILL.md).

## Licencias

El código está bajo licencia MIT ([`LICENSE`](LICENSE)). Los recursos de terceros (fuentes, modelos, cielos y algunos efectos de sonido) conservan su propia licencia: revisa [`recursos/LICENCIAS.md`](recursos/LICENCIAS.md). Los efectos CC BY 4.0 piden crédito: [`recursos/sfx-ccby/CREDITOS.txt`](recursos/sfx-ccby/CREDITOS.txt).

## La Fábrica

Este skill produce shorts faceless. Si quieres el sistema completo de contenido diario, mira **La Fábrica**: [maquina-ia.com](https://maquina-ia.com)
