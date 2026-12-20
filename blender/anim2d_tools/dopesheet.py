# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Make the Dope Sheet easier to read for hand-drawn timing."""

import bpy

# Blender 5.3 only exposes a handful of Dope Sheet theme values to Python,
# so readability is a mix of these and per-editor display options.
_DEFAULTS = {
    "keyframe_scale_factor": 1.0,
    "grid": (0.086, 0.086, 0.086),
    "keyframe_border": (0.0, 0.0, 0.0, 1.0),
    "keyframe_border_selected": (0.0, 0.0, 0.0, 1.0),
}

_READABLE = {
    "keyframe_scale_factor": 1.4,
    "grid": (0.20, 0.20, 0.20),
    "keyframe_border": (0.0, 0.0, 0.0, 1.0),
    "keyframe_border_selected": (1.0, 1.0, 1.0, 1.0),
}


def _theme():
    return bpy.context.preferences.themes[0].dopesheet_editor


def _write(values):
    theme = _theme()
    for name, value in values.items():
        setattr(theme, name, value)


def _dopesheets(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "DOPESHEET_EDITOR":
                yield area.spaces.active


class ANIM2D_OT_dopesheet_readable(bpy.types.Operator):
    """Larger keys, brighter grid and the Grease Pencil view in every Dope Sheet"""

    bl_idname = "anim2d.dopesheet_readable"
    bl_label = "Readable Dope Sheet"
    bl_options = {"REGISTER"}

    def execute(self, context):
        _write(_READABLE)
        for space in _dopesheets(context):
            space.ui_mode = "GPENCIL"
            space.show_interpolation = True
            space.show_extremes = True
            space.show_sliders = False
        context.preferences.is_dirty = True
        return {"FINISHED"}


class ANIM2D_OT_dopesheet_restore(bpy.types.Operator):
    """Return the Dope Sheet theme values to Blender's defaults"""

    bl_idname = "anim2d.dopesheet_restore"
    bl_label = "Restore Dope Sheet Theme"
    bl_options = {"REGISTER"}

    def execute(self, context):
        _write(_DEFAULTS)
        context.preferences.is_dirty = True
        return {"FINISHED"}


classes = (ANIM2D_OT_dopesheet_readable, ANIM2D_OT_dopesheet_restore)
