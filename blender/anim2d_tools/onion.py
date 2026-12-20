# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Onion skin controls, laid out like the Toon Boom Harmony onion skin bar.

Harmony's bar has: an on/off button, "reduce one" / "add one" buttons for the
drawings before (red) and after (green), toggles for which kinds of drawing
to show, onion skin in other layers, and a light table. These are mapped to
Grease Pencil settings below.

Blender's ``onion_mode``:
  RELATIVE  "Keyframes"  counts drawings (what Harmony does)
  ABSOLUTE  "Frames"     counts scene frames
"""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty

MAX_RANGE = 120  # hard limit of ghost_before_range / ghost_after_range

# name -> (mode, before, after, fade, factor, key type)
PRESETS = {
    "TIMING": ("RELATIVE", 1, 1, True, 0.5, "ALL"),
    "ROUGH": ("RELATIVE", 3, 2, True, 0.5, "ALL"),
    "KEYS": ("RELATIVE", 1, 1, False, 0.6, "KEYFRAME"),
    "OFF": ("RELATIVE", 0, 0, False, 0.5, "ALL"),
}

# Harmony defaults: previous drawings red, next drawings green.
BEFORE_COLOR = (1.0, 0.2, 0.2)
AFTER_COLOR = (0.2, 0.8, 0.3)


def apply_preset(gp, key):
    mode, before, after, fade, factor, key_type = PRESETS[key]
    gp.onion_mode = mode
    gp.ghost_before_range = before
    gp.ghost_after_range = after
    gp.use_onion_fade = fade
    gp.onion_factor = factor
    gp.onion_keyframe_type = key_type
    gp.use_ghost_custom_colors = True
    gp.before_color = BEFORE_COLOR
    gp.after_color = AFTER_COLOR


def step_range(value, delta):
    """New ghost range after ``delta``, kept inside Blender's limits."""
    return min(max(value + delta, 0), MAX_RANGE)


def _gp(context):
    ob = context.object
    return ob.data if ob is not None and ob.type == "GREASEPENCIL" else None


class _OnionOperator:
    @classmethod
    def poll(cls, context):
        return _gp(context) is not None


class ANIM2D_OT_onion_preset(_OnionOperator, bpy.types.Operator):
    """Apply an onion skin preset to the active Grease Pencil object"""

    bl_idname = "anim2d.onion_preset"
    bl_label = "Onion Skin Preset"
    bl_options = {"REGISTER", "UNDO"}

    preset: EnumProperty(
        name="Preset",
        items=(
            ("TIMING", "Timing", "One drawing before and after"),
            ("ROUGH", "Rough", "Several drawings before and after"),
            ("KEYS", "Keys", "Neighbouring key drawings only (no breakdowns or in-betweens)"),
            ("OFF", "Off", "No ghosts"),
        ),
        default="TIMING",
    )

    def execute(self, context):
        gp = _gp(context)
        apply_preset(gp, self.preset)
        for layer in gp.layers:
            layer.use_onion_skinning = self.preset != "OFF"
        return {"FINISHED"}


class ANIM2D_OT_onion_step(_OnionOperator, bpy.types.Operator):
    """Show one more or one fewer drawing before (red) or after (green)"""

    bl_idname = "anim2d.onion_step"
    bl_label = "Onion Skin Add / Reduce One"
    bl_options = {"REGISTER", "UNDO"}

    side: EnumProperty(
        name="Side",
        items=(("BEFORE", "Before", ""), ("AFTER", "After", "")),
        default="BEFORE",
    )
    delta: IntProperty(name="Change", default=1, min=-MAX_RANGE, max=MAX_RANGE)

    def execute(self, context):
        gp = _gp(context)
        name = "ghost_before_range" if self.side == "BEFORE" else "ghost_after_range"
        setattr(gp, name, step_range(getattr(gp, name), self.delta))
        return {"FINISHED"}


class ANIM2D_OT_onion_toggle(bpy.types.Operator):
    """Show or hide onion skins in the 3D viewport"""

    bl_idname = "anim2d.onion_toggle"
    bl_label = "Toggle Onion Skin"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space is not None and space.type == "VIEW_3D"

    def execute(self, context):
        overlay = context.space_data.overlay
        overlay.show_onion_skins = not overlay.show_onion_skins
        return {"FINISHED"}


class ANIM2D_OT_onion_other_layers(_OnionOperator, bpy.types.Operator):
    """Turn onion skin on for every layer, or only the active one"""

    bl_idname = "anim2d.onion_other_layers"
    bl_label = "Onion Skin in Other Layers"
    bl_options = {"REGISTER", "UNDO"}

    enable: BoolProperty(name="All Layers", default=True)

    def execute(self, context):
        gp = _gp(context)
        active = gp.layers.active
        for layer in gp.layers:
            layer.use_onion_skinning = self.enable or layer == active
        return {"FINISHED"}


class ANIM2D_OT_light_table(bpy.types.Operator):
    """Show the other layers faded, to use as a reference (light table)"""

    bl_idname = "anim2d.light_table"
    bl_label = "Light Table"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space is not None and space.type == "VIEW_3D"

    def execute(self, context):
        overlay = context.space_data.overlay
        overlay.use_gpencil_fade_layers = not overlay.use_gpencil_fade_layers
        return {"FINISHED"}


classes = (
    ANIM2D_OT_onion_preset,
    ANIM2D_OT_onion_step,
    ANIM2D_OT_onion_toggle,
    ANIM2D_OT_onion_other_layers,
    ANIM2D_OT_light_table,
)
