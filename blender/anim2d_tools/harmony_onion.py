# SPDX-License-Identifier: GPL-3.0-or-later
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
    color_mode: EnumProperty(
        name="Color",
        items=(
            ("TINT", "Tint", "Drawing colours tinted red / green"),
            ("MATERIAL", "Material", "Real colours of the drawing"),
            ("FLAT", "Flat", "One colour per side (red / green)"),
        ),
        default="TINT",
        update=_redraw,
    )
    tint: FloatProperty(name="Tint", default=0.75, min=0.0, max=1.0, update=_redraw)
    thickness: FloatProperty(
        name="Thickness", description="Stroke thickness multiplier", default=1.0, min=0.05, max=5.0, update=_redraw
    )
    show_fills: BoolProperty(name="Fills", description="Also show the fills", default=True, update=_redraw)


# --------------------------------------------------------------------------
# Viewport overlay
# --------------------------------------------------------------------------

_handle = None
overlay_error = ""


_ghost_cache = {}


def _mix(col, settings, side):
    if settings.color_mode == "MATERIAL":
        return col
    base = np.array(settings.color_before if side == "BEFORE" else settings.color_after, dtype=np.float32)
    out = col.copy()
    if settings.color_mode == "FLAT":
        out[:, :3] = base
    else:
        k = settings.tint
        out[:, :3] = out[:, :3] * (1.0 - k) + base * k
    return out


def _ghost_batch(sat, ob, layer, key, side, color, alpha, settings, view_dir):
    """Batch of fills + stroke ribbons for one ghost, drawn like Shift & Trace does."""
    geo, _pivot, _lo, _hi = sat.onion_geometry(ob, {"frame": key, "entries": [(layer.name, key)]})
    if geo is None:
        return None
    all_v, all_c, all_t = [], [], []
    off = 0
    rmul = settings.thickness
    if settings.show_fills:
        for f in geo["fills"]:
            fc = _mix(f["color"].reshape(1, 4), settings, side)[0].copy()
            fc[3] *= alpha
            p = f["world"]
            all_v.append(p)
            all_c.append(np.tile(fc, (len(p), 1)).astype(np.float32))
            all_t.append(f["tris"] + off)
            off += len(p)
    force_all = not geo["fills"] and not any(x["show_stroke"] for x in geo["strokes"])
    zero = np.zeros(3, dtype=np.float32)
    for s in geo["strokes"]:
        if not s["show_stroke"] and not force_all:
            continue
        p = s["world"]
        r = s["radius_w"] * rmul
        col = s["color"]
        closed = bool(s["cyclic"]) and len(p) > 2
        if closed:
            p = np.vstack([p, p[:1]])
            r = np.concatenate([r, r[:1]])
            col = np.vstack([col, col[:1]])
        verts, tris = sat.build_ribbon(p, r, closed, zero, view_dir, False)
        col = np.repeat(_mix(col, settings, side), 2, axis=0).astype(np.float32)
        col[:, 3] *= alpha
        all_v.append(verts)
        all_c.append(col)
        all_t.append(tris + off)
        off += len(verts)
    if not all_v:
        return None
    return batch_for_shader(
        sat.shader_tris(), "TRIS",
        {"pos": np.concatenate(all_v, axis=0), "color": np.concatenate(all_c, axis=0)},
        indices=np.concatenate(all_t, axis=0),
    )


def _draw_callback():
    global overlay_error
    if overlay_error:
        return
    try:
        from . import shift_and_trace as sat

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
        rv3d = context.region_data
        if rv3d is None:
            return
        ghosts = ghosts_for_object(ob, scene.frame_current, settings)
        if not ghosts:
            return

        view_dir = np.array(sat.view_forward(rv3d), dtype=np.float32)
        vkey = tuple(np.round(view_dir, 2))
        mwt = tuple(round(v, 5) for row in ob.matrix_world for v in row)
        if len(_ghost_cache) > 300:
            _ghost_cache.clear()

        shader = sat.shader_tris()
        gpu.state.blend_set("ALPHA")
        prev_depth = gpu.state.depth_test_get()
        gpu.state.depth_test_set("NONE")
        try:
            gpu.state.depth_mask_set(False)
        except Exception:
            pass
        try:
            for layer, side, n, key in ghosts:
                data = sat.build_drawing(ob, layer.name, key)
                if not data:
                    continue
                color = settings.color_before if side == "BEFORE" else settings.color_after
                alpha = float(settings.before_opacity[n - 1] if side == "BEFORE" else settings.after_opacity[n - 1])
                ck = (
                    ob.name, layer.name, key, id(data), side, tuple(color), round(alpha, 3),
                    settings.color_mode, round(settings.tint, 3), round(settings.thickness, 3),
                    settings.show_fills, vkey, mwt,
                )
                batch = _ghost_cache.get(ck)
                if batch is None and ck not in _ghost_cache:
                    batch = _ghost_batch(sat, ob, layer, key, side, color, alpha, settings, view_dir)
                    _ghost_cache[ck] = batch
                if batch is not None:
                    shader.bind()
                    batch.draw(shader)
        finally:
            try:
                gpu.state.depth_mask_set(True)
            except Exception:
                pass
            gpu.state.blend_set("NONE")
            gpu.state.depth_test_set(prev_depth)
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
