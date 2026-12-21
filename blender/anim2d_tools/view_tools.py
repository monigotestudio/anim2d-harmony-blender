# SPDX-License-Identifier: GPL-3.0-or-later
"""Layers and view helpers: pick a layer / drawing object by clicking a stroke,
and fade the inactive layers and objects.

Written from scratch for Blender 5.x (the features are the ones described in the
Blender SPA documentation; no SPA code is used).

* Alt + click: makes active the layer whose stroke is under the cursor.
* Ctrl + Shift + click: makes active the Grease Pencil object under the cursor
  (and its layer).
* "Fade inactive": uses Blender's own viewport overlay options.
"""

import bpy
import numpy as np
from bpy.props import BoolProperty

from . import shift_and_trace as sat

PICK_RADIUS_PX = 14.0


# ---------------------------------------------------------------------------
# Pure geometry (numpy only)
# ---------------------------------------------------------------------------

def project_points(pts_world, persp, width, height):
    """Project Nx3 world points to pixels. Returns (xy Nx2, valid N bool)."""
    n = len(pts_world)
    h = np.ones((n, 4), dtype=np.float64)
    h[:, :3] = pts_world
    clip = h @ np.asarray(persp, dtype=np.float64).T
    w = clip[:, 3]
    valid = w > 1e-9
    wsafe = np.where(valid, w, 1.0)
    x = (clip[:, 0] / wsafe * 0.5 + 0.5) * width
    y = (clip[:, 1] / wsafe * 0.5 + 0.5) * height
    return np.stack([x, y], axis=1), valid


def min_distance_to_strokes(xy, valid, offsets, mouse):
    """Smallest pixel distance from ``mouse`` to the polylines (and points)."""
    if len(xy) == 0:
        return float("inf")
    m = np.asarray(mouse, dtype=np.float64)
    best = float("inf")
    pv = valid
    if pv.any():
        d = np.hypot(xy[pv, 0] - m[0], xy[pv, 1] - m[1])
        best = float(d.min())
    if len(xy) >= 2:
        a, b = xy[:-1], xy[1:]
        ok = valid[:-1] & valid[1:]
        if offsets is not None and len(offsets) > 2:
            ok = ok.copy()
            ok[np.asarray(offsets[1:-1], dtype=np.int64) - 1] = False  # between two strokes
        if ok.any():
            a, b = a[ok], b[ok]
            ab = b - a
            ll = (ab ** 2).sum(axis=1)
            t = np.where(ll > 1e-12, ((m - a) * ab).sum(axis=1) / np.where(ll > 1e-12, ll, 1.0), 0.0)
            t = np.clip(t, 0.0, 1.0)
            c = a + ab * t[:, None]
            d = np.hypot(c[:, 0] - m[0], c[:, 1] - m[1])
            best = min(best, float(d.min()))
    return best


# ---------------------------------------------------------------------------
# Blender side
# ---------------------------------------------------------------------------

def _layer_distance(obj, layer, rv3d, region, mouse):
    frame = layer.current_frame()
    drawing = getattr(frame, "drawing", None) if frame is not None else None
    if drawing is None:
        return float("inf")
    pos = sat._read_attr(drawing, "position", "vector", 3)
    if pos is None or len(pos) == 0:
        return float("inf")
    offs = sat._curve_offsets(drawing, len(pos))
    m = np.array(obj.matrix_world, dtype=np.float64)
    lm = getattr(layer, "matrix_local", None)
    if lm is not None:
        m = m @ np.array(lm, dtype=np.float64)
    world = pos.astype(np.float64) @ m[:3, :3].T + m[:3, 3]
    xy, valid = project_points(world, rv3d.perspective_matrix, region.width, region.height)
    return min_distance_to_strokes(xy, valid, offs, mouse)


def pick(objects, rv3d, region, mouse, radius=PICK_RADIUS_PX):
    """(object, layer, distance) of the closest visible layer, or None."""
    best = None
    for obj in objects:
        for index, layer in enumerate(obj.data.layers):
            if getattr(layer, "hide", False):
                continue
            try:
                d = _layer_distance(obj, layer, rv3d, region, mouse)
            except Exception:
                continue
            # On ties the upper layer (later in the list) wins.
            if d <= radius and (best is None or d <= best[2]):
                best = (obj, layer, d)
    return best


class _PickBase:
    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == "VIEW_3D"
                and context.region is not None and context.region.type == "WINDOW"
                and context.space_data.region_3d is not None)

    def _objects(self, context):
        raise NotImplementedError

    def invoke(self, context, event):
        objs = self._objects(context)
        mouse = (event.mouse_region_x, event.mouse_region_y)
        res = pick(objs, context.space_data.region_3d, context.region, mouse)
        if res is None:
            return {"PASS_THROUGH"}
        obj, layer, _d = res
        if obj != context.object:
            for o in context.selected_objects:
                o.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj
        obj.data.layers.active = layer
        self.report({"INFO"}, "%s / %s" % (obj.name, layer.name))
        return {"FINISHED"}


class ANIM2D_OT_pick_layer(_PickBase, bpy.types.Operator):
    bl_idname = "anim2d.pick_layer"
    bl_label = "Pick Layer"
    bl_description = "Make active the layer whose stroke is under the cursor"
    bl_options = {"REGISTER", "UNDO"}

    def _objects(self, context):
        ob = context.object
        return [ob] if ob is not None and ob.type == "GREASEPENCIL" else []


class ANIM2D_OT_pick_object(_PickBase, bpy.types.Operator):
    bl_idname = "anim2d.pick_object"
    bl_label = "Pick Drawing Object"
    bl_description = "Make active the Grease Pencil object (and layer) under the cursor"
    bl_options = {"REGISTER", "UNDO"}

    def _objects(self, context):
        return [o for o in context.view_layer.objects
                if o.type == "GREASEPENCIL" and o.visible_get()]


# --- Fade inactive ---------------------------------------------------------

_FADE_PROPS = (
    "use_gpencil_fade_layers",
    "use_gpencil_fade_objects",
    "use_gpencil_fade_gp_objects",
)


def _overlays(context):
    for area in context.screen.areas:
        if area.type == "VIEW_3D":
            yield area.spaces.active.overlay


def fade_available(overlay):
    return [p for p in _FADE_PROPS if hasattr(overlay, p)]


class ANIM2D_OT_fade_inactive(bpy.types.Operator):
    bl_idname = "anim2d.fade_inactive"
    bl_label = "Fade Inactive"
    bl_description = "Dim the inactive layers and drawing objects so the active one stands out"
    bl_options = {"REGISTER"}

    enable: BoolProperty(default=True)

    def execute(self, context):
        found = False
        for overlay in _overlays(context):
            for p in fade_available(overlay):
                setattr(overlay, p, self.enable)
                found = True
        if not found:
            self.report({"WARNING"}, "This Blender has no fade options in the overlays")
            return {"CANCELLED"}
        return {"FINISHED"}


classes = (ANIM2D_OT_pick_layer, ANIM2D_OT_pick_object, ANIM2D_OT_fade_inactive)
