# Canal faceless con Claude

Skill de Claude Code para producir shorts faceless en español de punta a punta: guion, voz clonada, escenas 3D en Blender, render, música y efectos, subtítulos y video listo para subir, con controles de calidad que bloquean.

**El skill es gratis.** Lo que se paga corre con tus propias cuentas: tu plan de Claude y el saldo de API de Fish Audio para la voz (se compra aparte del plan de la app de Fish). Low-poly, Roblox, cartoon simple, «Resulta que…» y miniaturas corren con Blender en tu máquina. Cartoon pro, los modos premium, documental 3D, 3D animado e informacional con corte piden una GPU potente (NVIDIA en algunos) o el render en la nube, que gasta créditos de Higgsfield, igual que el render 3D si no tienes Blender. Los dos formatos de video con IA también gastan créditos de Higgsfield.

## Formatos

Low-poly, documental 3D, 3D animado, informacional con corte, cartoon (con el perfil pro nuevo), roblox y «Resulta que…» (datos curiosos con tarjetas). Low-poly y roblox traen además un modo premium en beta. Además, miniatura 3D y dos formatos de video generado con IA. Cada uno tiene su guía en [`formatos/`](formatos/).

## Instalar

Necesitas git y Python 3.10 a 3.13. En Windows, si te faltan: `winget install -e --id Python.Python.3.13` y `winget install -e --id Git.Git`; después abre una ventana nueva. En Mac, si falta git, macOS te ofrece instalarlo, y si tu Python es viejo, el chequeo del paso 2 te dice cuál bajar.

Mac:

```bash
# 1. Clona el repo en la carpeta de skills de Claude Code
git clone https://github.com/itsninoduke/shorts-3d-virales.git ~/.claude/skills/canal-faceless

# 2. Revisa qué te falta
python3 ~/.claude/skills/canal-faceless/setup/check.py

# 3. Instala lo que se puede instalar solo
python3 ~/.claude/skills/canal-faceless/setup/check.py --instalar
```

Windows, en CMD (en PowerShell es igual, con `$HOME` en vez de `%USERPROFILE%`; si instalaste Python 3.13 aparte de otro más nuevo, escribe `py -3.13` en vez de `py`):

```bat
git clone https://github.com/itsninoduke/shorts-3d-virales.git "%USERPROFILE%\.claude\skills\canal-faceless"
py "%USERPROFILE%\.claude\skills\canal-faceless\setup\check.py"
py "%USERPROFILE%\.claude\skills\canal-faceless\setup\check.py" --instalar
```

Si ya tenías la versión anterior en `~/.claude/skills/shorts-3d-virales`, bórrala o muévela fuera de `~/.claude/skills` para no tener dos skills parecidos (el chequeo no la detecta).

Después abre Claude Code y pide: «haz un short faceless sobre por qué duele pisar un Lego».

Los pasos completos están en [`SKILL.md`](SKILL.md).

## Actualizar

Antes de actualizar, si tienes un short renderizado y sin `final` en cartoon (también pro), documental 3D, 3D animado, Roblox (también premium) o low-poly largo (el que se hace con `calco`), termínalo: la 1.2.1 cambia el kit de esos formatos respecto a la versión anterior de este repositorio, y `final` te pediría renderizar sus planos otra vez. Low-poly (también premium, salvo el largo de `calco`), informacional, «Resulta que…» y micro no cambian.

Mac: `git -C ~/.claude/skills/canal-faceless pull`. Windows: `git -C "%USERPROFILE%\.claude\skills\canal-faceless" pull` en CMD, o con `$HOME` en PowerShell. Tu `.env` y tu `pipeline/config.local.json` no están en el repo, así que se quedan. Para ver qué versión tienes, corre otra vez el chequeo (la orden de `check.py` sin `--instalar`): arriba dice `=== Skill canal-faceless X ===`.

Si lo instalaste desde el zip (no hay carpeta `.git`), actualiza con los pasos de [`CAMBIOS.md`](CAMBIOS.md): `git pull` solo sirve si lo clonaste.

Qué cambió en cada versión: [`CAMBIOS.md`](CAMBIOS.md).

## Licencias

El código está bajo licencia MIT ([`LICENSE`](LICENSE)). Los recursos de terceros (fuentes, modelos, cielos y algunos efectos de sonido) conservan su propia licencia: revisa [`recursos/LICENCIAS.md`](recursos/LICENCIAS.md). Los efectos CC BY 4.0 piden crédito: [`recursos/sfx-ccby/CREDITOS.txt`](recursos/sfx-ccby/CREDITOS.txt).

## La Fábrica

Este skill produce shorts faceless. Si quieres el sistema completo de contenido diario, mira **La Fábrica**: [maquina-ia.com](https://maquina-ia.com)
