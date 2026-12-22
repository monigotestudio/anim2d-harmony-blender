# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Construye el .blend de una escena de Harmony (version Harmony 22).

    blender -b --python anim22_build.py -- <carpeta de la escena> <salida.blend>

Busca el .xstage mas reciente de la carpeta y usa <carpeta>/anim2d_drawings (lo crea Anim22_Export.js).
Usa harmony_scene_to_blend.py y harmony_xstage.py, que deben estar en la misma carpeta.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 2:
        print(__doc__)
        return
    folder, out = argv[0], argv[1]
    xs = sorted((os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".xstage")),
                key=os.path.getmtime)
    if not xs:
        raise SystemExit("No hay .xstage en %s" % folder)
    drw = os.path.join(folder, "anim2d_drawings")
    if not os.path.isdir(drw):
        raise SystemExit("Falta %s: exporta antes los dibujos" % drw)
    import harmony_scene_to_blend as hb
    print("xstage:", xs[-1])
    rep = hb.build(xs[-1], drw, out, log=print)
    for m in rep["missing"][:20]:
        print("SVG que falta:", m)


main()
