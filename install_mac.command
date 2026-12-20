#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
# Instalador Anim2D (macOS): copia los scripts a Harmony y configura las rutas de Harmony y Blender.
cd "$(dirname "$0")" || exit 1
PREF="$HOME/Library/Preferences/Toon Boom Animation"

echo "== Anim2D: instalacion en macOS =="
DIRS=()
while IFS= read -r d; do DIRS+=("$d"); done < <(ls -d "$PREF"/Toon\ Boom\ Harmony*/[0-9]*-scripts 2>/dev/null)
if [ ${#DIRS[@]} -eq 0 ]; then
  echo "No encuentro la carpeta de scripts de Harmony en: $PREF"
  echo "Abre Harmony una vez (para que se cree) y vuelve a ejecutar este instalador."
  read -n 1 -s -r -p "Pulsa una tecla para salir"; exit 1
fi
if [ ${#DIRS[@]} -eq 1 ]; then
  DEST="${DIRS[0]}"
else
  echo "Carpetas de scripts encontradas:"
  i=1; for d in "${DIRS[@]}"; do echo "  $i) $d"; i=$((i+1)); done
  read -r -p "Elige numero: " n
  DEST="${DIRS[$((n-1))]}"
fi
echo "Destino: $DEST"
VER=$(basename "$DEST" | sed 's/-scripts//' | cut -c1-2)     # 2500 -> 25

# Harmony: prefiere la version que coincide con la carpeta
HBIN=""
for app in /Applications/Toon\ Boom\ Harmony\ "$VER"*; do
  for b in "$app"/*.app/Contents/MacOS/Harmony*; do
    case "$b" in *.dylib) continue;; esac
    [ -f "$b" ] && HBIN="$b" && break 2
  done
done
if [ -z "$HBIN" ]; then
  for b in /Applications/Toon\ Boom\ Harmony*/*.app/Contents/MacOS/Harmony*; do
    case "$b" in *.dylib) continue;; esac
    [ -f "$b" ] && HBIN="$b"
  done
fi
# Blender: la ultima instalada
BBIN=""
for b in /Applications/Blender*.app/Contents/MacOS/Blender; do [ -f "$b" ] && BBIN="$b"; done

[ -z "$HBIN" ] && read -r -p "No encuentro Harmony. Ruta del ejecutable (Enter para dejarlo vacio): " HBIN
[ -z "$BBIN" ] && read -r -p "No encuentro Blender. Ruta del ejecutable (Enter para dejarlo vacio): " BBIN
echo "Harmony: ${HBIN:-(sin configurar)}"
echo "Blender: ${BBIN:-(sin configurar)}"

mkdir -p "$DEST/script-icons"
cp harmony/*.js "$DEST/"
cp blender/*.py "$DEST/"
cp harmony/script-icons/*.png "$DEST/script-icons/"
IMP="$DEST/harmony_gp_import.py"
for f in "$DEST/Anim2D_ExportSetup.js" "$DEST/Anim2D_OpenInBlender.js"; do
  HB="$HBIN" BB="$BBIN" IM="$IMP" perl -pi -e 's/__HARMONY_BIN__/$ENV{HB}/g; s/__BLENDER_BIN__/$ENV{BB}/g; s/__IMPORTER__/$ENV{IM}/g' "$f"
done

# buttonlist.xml: crea o anade lo que falte sin tocar tus otros botones
BL="$DEST/buttonlist.xml"
if [ ! -f "$BL" ]; then
  cp harmony/buttonlist.xml "$BL"
else
  for fn in Anim2D_ExportSetup Anim2D_ExportDrawings Anim2D_OpenInBlender Anim2D_ExportRemove; do
    grep -q "file=\"$fn.js\"" "$BL" || \
      FN="$fn" perl -0pi -e 's#</Scripts>#" <Script function=\"$ENV{FN}\" icon=\"$ENV{FN}\" file=\"$ENV{FN}.js\"/>\n</Scripts>"#e' "$BL"
  done
fi

echo
echo "Listo. Reinicia Harmony y, en Ventanas > Barras de herramientas, activa la barra de scripts."
read -n 1 -s -r -p "Pulsa una tecla para cerrar"
