# SPDX-License-Identifier: GPL-3.0-or-later
"""2D Animation Tools: traditional 2D animation helpers for Grease Pencil.

Independent add-on inspired by the workflow described in the Blender SPA
documentation. It does not contain any code from Blender SPA.

It can also tidy up the separate "Grease Pencil Tools" extension by Samuel
Bernou (see gptools_bridge.py); none of that extension's code is included.

shift_and_trace.py is the "Grease Pencil Shift & Trace" extension (5.2.10,
GPL-3.0-or-later) included here with a few integration changes (see its header).
"""

import bpy

from . import (
    audio,
    canvas_disc,
    dopesheet,
    flipping,
    gptools_bridge,
    harmony_fit,
    harmony_onion,
    onion,
    peg,
    quick_edit,
    scene_setup,
    shift_and_trace,
    timing,
    ui,
    view_tools,
    workspace,
)

# The preferences class and property groups come before ui, whose panels use them.
_modules = (
    gptools_bridge,
    onion,
    scene_setup,
    timing,
    flipping,
    peg,
    quick_edit,
    view_tools,
    workspace,
    canvas_disc,
    dopesheet,
    audio,
    harmony_fit,
    harmony_onion,
    ui,
    shift_and_trace,   # after ui so its panels come last in the 2D Anim tab
)


def register():
    for module in _modules:
        for cls in module.classes:
            bpy.utils.register_class(cls)
    flipping.register_props()
    peg.register_props()
    canvas_disc.register_props()
    audio.register_props()
    shift_and_trace.register_props()
    harmony_onion.register_props()
    ui.register_keymaps()
    ui.register_headers()
    gptools_bridge.schedule_placement()


def unregister():
    gptools_bridge.unregister_hooks()
    ui.unregister_headers()
    ui.unregister_keymaps()
    harmony_onion.unregister_props()
    audio.unregister_props()
    canvas_disc.unregister_props()
    peg.unregister_props()
    flipping.unregister_props()
    shift_and_trace.unregister_props()
    for module in reversed(_modules):
        for cls in reversed(module.classes):
            bpy.utils.unregister_class(cls)
