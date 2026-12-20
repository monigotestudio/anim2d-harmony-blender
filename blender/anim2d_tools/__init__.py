# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""2D Animation Tools: traditional 2D animation helpers for Grease Pencil.

Independent add-on inspired by the workflow described in the Blender SPA
documentation. It does not contain any code from Blender SPA.

It can also tidy up the separate "Grease Pencil Tools" extension by Samuel
Bernou (see gptools_bridge.py); none of that extension's code is included.
"""

import bpy

from . import (
    dopesheet,
    gptools_bridge,
    harmony_onion,
    onion,
    scene_setup,
    shift_trace,
    timing,
    ui,
)

# The preferences class and property groups come before ui, whose panels use them.
_modules = (
    gptools_bridge,
    onion,
    scene_setup,
    timing,
    dopesheet,
    shift_trace,
    harmony_onion,
    ui,
)


def register():
    for module in _modules:
        for cls in module.classes:
            bpy.utils.register_class(cls)
    shift_trace.register_props()
    harmony_onion.register_props()
    ui.register_keymaps()
    gptools_bridge.schedule_placement()


def unregister():
    gptools_bridge.unregister_hooks()
    ui.unregister_keymaps()
    harmony_onion.unregister_props()
    shift_trace.unregister_props()
    for module in reversed(_modules):
        for cls in reversed(module.classes):
            bpy.utils.unregister_class(cls)
