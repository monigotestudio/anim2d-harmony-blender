#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
# Builds dist/anim2d_tools-<version>.zip from blender/anim2d_tools.
# If Blender is on PATH you can also use: blender --command extension build
set -e
cd "$(dirname "$0")/.."
SRC=blender/anim2d_tools
VER=$(sed -n 's/^version *= *"\(.*\)"/\1/p' "$SRC/blender_manifest.toml")
mkdir -p dist
OUT="$PWD/dist/anim2d_tools-$VER.zip"
rm -f "$OUT"
(cd "$SRC" && zip -q -r "$OUT" . -x '__pycache__/*' '*.pyc' '.DS_Store')
echo "Built $OUT"
