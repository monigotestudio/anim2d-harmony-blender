# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Onion skin with one switch and one opacity per drawing, like Harmony's.

Blender's own onion skin only has a global fade, so this module draws the
ghosts itself as a viewport overlay (outlines only, no fills). Nothing in the
Grease Pencil data is changed.

Harmony's panel, which this follows:
  * numbered buttons 1..10 before and 1..10 after the current drawing, each
    turning that ghost on or off;
  * a slider under each button for that ghost's opacity;
  * a colour for the drawings before (red) and after (green);
  * a "by drawings" / "by frames" choice;
  * filters for the kind of drawing (key, breakdown, in-between).

Not reproduced: the "retake" filters (Ka, Ba, Ia), which Blender has no
equivalent for.
"""

import bpy
import gpu
import numpy as np
from bpy.props import (
    BoolProperty,
    BoolVectorProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    PointerProperty,
)
from gpu_extras.batch import batch_for_shader

from . import shift_trace as st_mod

COUNT = 10

DEFAULT_OPACITY = tuple(round(0.9 * (1.0 - i / COUNT), 2) for i in range(COUNT))
DEFAULT_ENABLED = (True, True) + (False,) * (COUNT - 2)

# Harmony kinds -> Blender keyframe types. Blender has no "in-between" type,
# so everything that is neither a key nor a breakdown counts as one.
_KEY_TYPES = {"KEYFRAME": "K", "BREAKDOWN": "B"}


# --------------------------------------------------------------------------
# Pure helpers (unit-testable, no UI)
# --------------------------------------------------------------------------


def type_group(keyframe_type):
    """'K' (key), 'B' (breakdown) or 'I' (in-between) for a Blender type."""
    return _KEY_TYPES.get(keyframe_type, "I")


def pick_ghosts(frames, current, mode, before_on, after_on, allowed):
    """Decide which drawings to show as ghosts.

    ``frames``: sorted list of (frame_number, group) for one layer.
    ``mode``: "BY_DRAWINGS" (n-th drawing before / after the current one) or
    "BY_FRAMES" (the drawing shown n scene frames away).
    ``before_on`` / ``after_on``: COUNT booleans, index 0 = nearest.
    ``allowed``: set of groups ('K', 'B', 'I') that may be shown.

    Returns a list of (side, n, frame_number), n starting at 1.
    """
    keys = [number for number, _group in frames]
    group = dict(frames)
    cur_idx = max((i for i, k in enumerate(keys) if k <= current), default=-1)
    cur_key = keys[cur_idx] if cur_idx >= 0 else None
    out = []

    if mode == "BY_DRAWINGS":
        earlier = keys[:cur_idx] if cur_idx >= 0 else []
        before = [k for k in reversed(earlier) if group[k] in allowed]
        after = [k for k in keys[cur_idx + 1:] if group[k] in allowed]
        for n in range(1, COUNT + 1):
            if before_on[n - 1] and n <= len(before):
                out.append(("BEFORE", n, before[n - 1]))
            if after_on[n - 1] and n <= len(after):
                out.append(("AFTER", n, after[n - 1]))
        return out

    for side, sign, flags in (("BEFORE", -1, before_on), ("AFTER", 1, after_on)):
        seen = set()
        for n in range(1, COUNT + 1):
            if not flags[n - 1]:
                continue
            key = max((k for k in keys if k <= current + sign * n), default=None)
            if key is None or key == cur_key or key in seen or group[key] not in allowed:
                continue
            seen.add(key)
            out.append((side, n, key))
    return out


def ghosts_for_object(ob, current, settings):
    """List of (layer, side, n, frame_number) to draw for a GP object."""
    gp = ob.data
    if settings.all_layers:
        layers = [layer for layer in gp.layers if not layer.hide]
    else:
        active = gp.layers.active
        layers = [active] if active is not None and not active.hide else []

    allowed = set()
    if settings.show_key:
        allowed.add("K")
    if settings.show_breakdown:
        allowed.add("B")
    if settings.show_inbetween:
        allowed.add("I")

    before_on = tuple(settings.before_enabled)
    after_on = tuple(settings.after_enabled)
    out = []
    for layer in layers:
        frames = sorted(
            (f.frame_number, type_group(f.keyframe_type)) for f in layer.frames
        )
        for side, n, key in pick_ghosts(
            frames, current, settings.mode, before_on, after_on, allowed
        ):
            out.append((layer, side, n, key))
    return out


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------


def _redraw(self, context):
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _on_enabled(self, context):
    if self.enabled:
        # Avoid showing Blender's own ghosts on top of these.
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.spaces.active.overlay.show_onion_skins = False
    _redraw(self, context)


class HarmonyOnionSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(
        name="Harmony Onion Skin",
        description="Draw ghosts with a switch and an opacity for each drawing",
        default=False,
        update=_on_enabled,
    )
    mode: EnumProperty(
        name="Mode",
        items=(
            ("BY_DRAWINGS", "By Drawings", "Count drawings before and after the current one"),
            ("BY_FRAMES", "By Frames", "Count scene frames before and after the current one"),
        ),
        default="BY_DRAWINGS",
        update=_redraw,
    )
    before_enabled: BoolVectorProperty(
        name="Show Before", size=COUNT, default=DEFAULT_ENABLED, update=_redraw
    )
    after_enabled: BoolVectorProperty(
        name="Show After", size=COUNT, default=DEFAULT_ENABLED, update=_redraw
    )
    before_opacity: FloatVectorProperty(
        name="Opacity Before", size=COUNT, min=0.0, max=1.0,
        default=DEFAULT_OPACITY, update=_redraw,
    )
    after_opacity: FloatVectorProperty(
        name="Opacity After", size=COUNT, min=0.0, max=1.0,
        default=DEFAULT_OPACITY, update=_redraw,
    )
    color_before: FloatVectorProperty(
        name="Before", size=3, subtype="COLOR", min=0.0, max=1.0,
        default=(1.0, 0.0, 0.0), update=_redraw,
    )
    color_after: FloatVectorProperty(
        name="After", size=3, subtype="COLOR", min=0.0, max=1.0,
        default=(0.0, 0.6, 0.15), update=_redraw,
    )
    show_key: BoolProperty(
        name="Key", description="Show key drawings", default=True, update=_redraw
    )
    show_breakdown: BoolProperty(
        name="Breakdown", description="Show breakdown drawings", default=True, update=_redraw
    )
    show_inbetween: BoolProperty(
        name="In-between",
        description="Show every other kind of drawing (moving hold, extreme, jitter, generated)",
        default=True,
        update=_redraw,
    )
    all_layers: BoolProperty(
        name="Other Layers",
        description="Also show the ghosts of the other visible layers",
        default=False,
        update=_redraw,
    )
    line_width: FloatProperty(name="Line Width", default=2.0, min=1.0, max=10.0, update=_redraw)


# --------------------------------------------------------------------------
# Viewport overlay
# --------------------------------------------------------------------------

_handle = None
overlay_error = ""


def _draw_callback():
    global overlay_error
    if overlay_error:
        return
    try:
        context = bpy.context
        scene = context.scene
        settings = getattr(scene, "anim2d_honion", None)
        ob = context.object
        if (
            settings is None
            or not settings.enabled
            or ob is None
            or ob.type != "GREASEPENCIL"
        ):
            return
        ghosts = ghosts_for_object(ob, scene.frame_current, settings)
        if not ghosts:
            return

        m = np.asarray(ob.matrix_world, dtype=np.float64)
        shader, is_polyline = st_mod._get_shader()
        region = context.region

        gpu.state.blend_set("ALPHA")
        gpu.state.depth_test_set("NONE")
        try:
            for layer, side, n, key in ghosts:
                ref = st_mod.reference_for_layer(layer, key)
                if ref is None:
                    continue
                seg = st_mod.build_segments(ref.points, ref.offsets, ref.cyclic)
                if not len(seg):
                    continue
                world = (seg.astype(np.float64) @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
                if side == "BEFORE":
                    color, alpha = settings.color_before, settings.before_opacity[n - 1]
                else:
                    color, alpha = settings.color_after, settings.after_opacity[n - 1]
                batch = batch_for_shader(shader, "LINES", {"pos": world})
                shader.bind()
                shader.uniform_float("color", (color[0], color[1], color[2], alpha))
                if is_polyline:
                    shader.uniform_float("viewportSize", (region.width, region.height))
                    shader.uniform_float("lineWidth", settings.line_width)
                else:
                    gpu.state.line_width_set(settings.line_width)
                batch.draw(shader)
        finally:
            gpu.state.blend_set("NONE")
    except Exception as exc:  # never spam the console on every redraw
        overlay_error = f"{type(exc).__name__}: {exc}"
        print("[2D Animation Tools] Harmony onion overlay disabled:", overlay_error)


# --------------------------------------------------------------------------
# Operators
# --------------------------------------------------------------------------


class ANIM2D_OT_hd_toggle(bpy.types.Operator):
    """Turn the Harmony-style onion skin on or off"""

    bl_idname = "anim2d.hd_toggle"
    bl_label = "Toggle Harmony Onion Skin"

    def execute(self, context):
        settings = context.scene.anim2d_honion
        settings.enabled = not settings.enabled
        return {"FINISHED"}


class ANIM2D_OT_hd_reset(bpy.types.Operator):
    """Restore the default switches and opacities"""

    bl_idname = "anim2d.hd_reset"
    bl_label = "Reset Onion Skin"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        s = context.scene.anim2d_honion
        s.before_enabled = DEFAULT_ENABLED
        s.after_enabled = DEFAULT_ENABLED
        s.before_opacity = DEFAULT_OPACITY
        s.after_opacity = DEFAULT_OPACITY
        return {"FINISHED"}


classes = (HarmonyOnionSettings, ANIM2D_OT_hd_toggle, ANIM2D_OT_hd_reset)


def register_props():
    global _handle, overlay_error
    overlay_error = ""
    bpy.types.Scene.anim2d_honion = PointerProperty(type=HarmonyOnionSettings)
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_callback, (), "WINDOW", "POST_VIEW"
        )


def unregister_props():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    del bpy.types.Scene.anim2d_honion
