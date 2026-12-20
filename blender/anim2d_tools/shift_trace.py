# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Shift & Trace: move, rotate and scale a reference drawing to trace over it.

Non-destructive. The reference drawing is only drawn as a viewport overlay,
so nothing in the Grease Pencil data changes; turning the tool off (or
resetting it) puts everything back.

Transform used for every reference point, in the canvas plane (object-local
X and Z, seen from the front):

    p' = pivot + scale * R(rotation) * (p - pivot) + offset

with R a counter-clockwise rotation and pivot the centre of the reference's
bounding box.
"""

import math

import bpy
import gpu
import numpy as np
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
)
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

# --------------------------------------------------------------------------
# Pure helpers (no GPU / UI needed, unit-testable)
# --------------------------------------------------------------------------


def pick_frame_number(keys, mode, current, custom):
    """Return the keyframe number to use as reference, or None.

    PREVIOUS: the last drawing strictly before the playhead.
    CURRENT:  the drawing shown at the playhead (holds count).
    CUSTOM:   the drawing shown at ``custom``, whatever the playhead does.
    """
    keys = sorted(keys)
    if mode == "PREVIOUS":
        return max((k for k in keys if k < current), default=None)
    target = custom if mode == "CUSTOM" else current
    return max((k for k in keys if k <= target), default=None)


def transform_points(points, pivot, offset, rotation, scale):
    """Apply the Shift & Trace transform to an (N, 3) array."""
    out = points.copy()
    dx = points[:, 0] - pivot[0]
    dz = points[:, 2] - pivot[1]
    c, s = math.cos(rotation), math.sin(rotation)
    out[:, 0] = pivot[0] + scale * (c * dx - s * dz) + offset[0]
    out[:, 2] = pivot[1] + scale * (s * dx + c * dz) + offset[1]
    return out


def build_segments(points, offsets, cyclic):
    """Turn strokes into a flat (2*S, 3) float32 array of line segments."""
    n = len(points)
    if n < 2:
        return np.empty((0, 3), np.float32)
    starts = np.asarray(offsets[:-1], dtype=np.int64)
    starts = starts[starts < n]
    is_start = np.zeros(n, bool)
    is_start[starts] = True
    idx = np.nonzero(~is_start[1:])[0]
    parts = [np.stack([points[idx], points[idx + 1]], axis=1).reshape(-1, 3)]
    if cyclic is not None and len(cyclic) and np.any(cyclic):
        for i in np.nonzero(cyclic)[0]:
            first, end = int(offsets[i]), int(offsets[i + 1])
            if end - first > 2:
                parts.append(np.array([points[end - 1], points[first]]))
    return np.concatenate(parts).astype(np.float32)


def bbox_center(point_arrays):
    """Centre (x, z) of the bounding box of several (N, 3) arrays."""
    stacked = np.concatenate(point_arrays)
    lo = stacked.min(axis=0)
    hi = stacked.max(axis=0)
    return (float((lo[0] + hi[0]) / 2.0), float((lo[2] + hi[2]) / 2.0))


def ray_plane_xz(matrix_world, origin, direction):
    """Hit point (x, z) of a world-space ray on the object's canvas plane.

    The canvas plane is object-local Y = 0. Returns None if the ray is
    parallel to it.
    """
    inv = np.linalg.inv(np.asarray(matrix_world, dtype=np.float64))
    o = inv[:3, :3] @ np.asarray(origin, dtype=np.float64) + inv[:3, 3]
    d = inv[:3, :3] @ np.asarray(direction, dtype=np.float64)
    if abs(d[1]) < 1e-9:
        return None
    t = -o[1] / d[1]
    p = o + t * d
    return (float(p[0]), float(p[2]))


class TransformSession:
    """Interactive move / rotate / scale driven by points on the canvas."""

    MIN_SCALE = 0.01
    MAX_SCALE = 100.0

    def __init__(self, mode, pivot, offset, rotation, scale, start_point):
        self.mode = mode
        self.pivot = pivot
        self.start_offset = (offset[0], offset[1])
        self.start_rotation = rotation
        self.start_scale = scale
        self.start_point = start_point
        # The pivot travels with the offset.
        self.center = (pivot[0] + offset[0], pivot[1] + offset[1])

    def update(self, point):
        """Return (offset, rotation, scale) for the current mouse point."""
        offset = self.start_offset
        rotation = self.start_rotation
        scale = self.start_scale
        p0, c = self.start_point, self.center
        if self.mode == "MOVE":
            offset = (
                self.start_offset[0] + point[0] - p0[0],
                self.start_offset[1] + point[1] - p0[1],
            )
        elif self.mode == "ROTATE":
            ax, az = p0[0] - c[0], p0[1] - c[1]
            bx, bz = point[0] - c[0], point[1] - c[1]
            if math.hypot(ax, az) > 1e-9 and math.hypot(bx, bz) > 1e-9:
                rotation = self.start_rotation + math.atan2(
                    ax * bz - az * bx, ax * bx + az * bz
                )
        elif self.mode == "SCALE":
            r0 = math.hypot(p0[0] - c[0], p0[1] - c[1])
            r1 = math.hypot(point[0] - c[0], point[1] - c[1])
            if r0 > 1e-9:
                scale = min(
                    max(self.start_scale * r1 / r0, self.MIN_SCALE), self.MAX_SCALE
                )
        return offset, rotation, scale


# --------------------------------------------------------------------------
# Reading the reference drawings from Grease Pencil data
# --------------------------------------------------------------------------


class Reference:
    """Points of one reference drawing, in object space."""

    def __init__(self, points, offsets, cyclic):
        self.points = points
        self.offsets = offsets
        self.cyclic = cyclic
        # Filled in by collect_references; needed to copy strokes back.
        self.layer = None
        self.frame_number = None
        self.drawing = None
        self.matrix = np.eye(4)


def read_drawing(drawing, layer_matrix):
    """Read positions, stroke offsets and cyclic flags from a drawing."""
    pos = drawing.attributes.get("position")
    if pos is None or len(pos.data) == 0:
        return None
    buf = np.empty(len(pos.data) * 3, np.float32)
    pos.data.foreach_get("vector", buf)
    points = buf.reshape(-1, 3).astype(np.float64)
    m = np.asarray(layer_matrix, dtype=np.float64)
    points = points @ m[:3, :3].T + m[:3, 3]

    offsets = np.array([o.value for o in drawing.curve_offsets], dtype=np.int64)

    cyclic = None
    attr = drawing.attributes.get("cyclic")
    if attr is not None and len(attr.data):
        cyclic = np.zeros(len(attr.data), np.bool_)
        attr.data.foreach_get("value", cyclic)
    return Reference(points, offsets, cyclic)


def collect_references(ob, current_frame, mode, custom_frame, layers_mode):
    gp = ob.data
    if layers_mode == "ACTIVE":
        active = gp.layers.active
        layers = [active] if active is not None else []
    else:
        layers = [layer for layer in gp.layers if not layer.hide]

    refs = []
    for layer in layers:
        number = pick_frame_number(
            [f.frame_number for f in layer.frames], mode, current_frame, custom_frame
        )
        if number is None:
            continue
        ref = reference_for_layer(layer, number)
        if ref is not None:
            refs.append(ref)
    return refs


def reference_for_layer(layer, number):
    """Read the drawing keyed at exactly ``number`` on ``layer`` (or None)."""
    for frame in layer.frames:
        if frame.frame_number == number:
            ref = read_drawing(frame.drawing, layer.matrix_local)
            if ref is not None:
                ref.layer = layer
                ref.frame_number = number
                ref.drawing = frame.drawing
                ref.matrix = np.asarray(layer.matrix_local, dtype=np.float64)
            return ref
    return None


# Attribute data types we know how to copy: type -> (property, components).
_ATTR_COPY = {
    "FLOAT": ("value", 1, np.float32),
    "INT": ("value", 1, np.int32),
    "INT8": ("value", 1, np.int8),
    "BOOLEAN": ("value", 1, np.bool_),
    "FLOAT_VECTOR": ("vector", 3, np.float32),
    "FLOAT2": ("vector", 2, np.float32),
    "FLOAT_COLOR": ("color", 4, np.float32),
    "QUATERNION": ("value", 4, np.float32),
}


def _attr_array(attr):
    prop, comps, dtype = _ATTR_COPY[attr.data_type]
    n = len(attr.data)
    arr = np.zeros(n * comps, dtype)
    if n:
        attr.data.foreach_get(prop, arr)
    return arr.reshape(n, comps) if comps > 1 else arr


def _set_attr_array(attr, arr):
    prop = _ATTR_COPY[attr.data_type][0]
    if len(attr.data):
        attr.data.foreach_set(prop, np.ascontiguousarray(arr).ravel())


def append_transformed(ref, dst, pivot, offset, rotation, scale):
    """Add the transformed strokes of ``ref`` to the Grease Pencil drawing ``dst``.

    Positions get the Shift & Trace transform (done in object space, then
    mapped back into the layer's space). Every other attribute (radius,
    opacity, material, cyclic, colours...) is copied; radius is multiplied by
    ``scale`` so line weight follows the drawing. Returns the number of
    strokes added.
    """
    src = ref.drawing
    sizes = np.diff(ref.offsets).astype(np.int64)
    if len(sizes) == 0 or int(sizes.sum()) == 0:
        return 0

    points_before = len(dst.attributes["position"].data)
    curves_before = len(dst.curve_offsets) - 1
    n_points = len(ref.points)
    n_curves = len(sizes)

    dst.add_strokes([int(s) for s in sizes])

    moved = transform_points(ref.points, pivot, offset, rotation, scale)
    inv = np.linalg.inv(ref.matrix)
    layer_space = moved @ inv[:3, :3].T + inv[:3, 3]
    dst_pos = dst.attributes["position"]
    full = _attr_array(dst_pos)
    full[points_before:points_before + n_points] = layer_space
    _set_attr_array(dst_pos, full)

    for attr in src.attributes:
        name = attr.name
        if name == "position" or name.startswith(".") or attr.data_type not in _ATTR_COPY:
            continue
        values = _attr_array(attr)
        if attr.domain == "POINT":
            start, count = points_before, n_points
        elif attr.domain == "CURVE":
            start, count = curves_before, n_curves
        else:
            continue
        if len(values) < count:
            continue
        target = dst.attributes.get(name)
        if target is None:
            target = dst.attributes.new(name, attr.data_type, attr.domain)
        data = _attr_array(target)
        chunk = values[:count].copy()
        if name == "radius":
            chunk = chunk * scale
        data[start:start + count] = chunk
        _set_attr_array(target, data)

    dst.tag_positions_changed()
    return n_curves


def references_for(context, ob=None):
    ob = ob or context.object
    if ob is None or ob.type != "GREASEPENCIL":
        return []
    st = context.scene.anim2d_shift_trace
    return collect_references(
        ob, context.scene.frame_current, st.reference, st.custom_frame, st.layers
    )


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------


def _redraw(self, context):
    wm = bpy.context.window_manager
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


class ShiftTraceSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(
        name="Shift & Trace",
        description="Show the reference drawing with the transform applied",
        default=False,
        update=_redraw,
    )
    reference: EnumProperty(
        name="Reference",
        items=(
            ("PREVIOUS", "Previous", "Last drawing before the current frame"),
            ("CURRENT", "Current", "Drawing shown at the current frame"),
            ("CUSTOM", "Custom", "Drawing at a fixed frame"),
        ),
        default="PREVIOUS",
        update=_redraw,
    )
    custom_frame: IntProperty(name="Frame", default=1, min=0, update=_redraw)
    layers: EnumProperty(
        name="Layers",
        items=(
            ("ACTIVE", "Active Layer", ""),
            ("ALL", "All Layers", "All visible layers"),
        ),
        default="ACTIVE",
        update=_redraw,
    )
    offset: FloatVectorProperty(
        name="Offset", size=2, subtype="TRANSLATION", unit="LENGTH", update=_redraw
    )
    rotation: FloatProperty(
        name="Rotation", subtype="ANGLE", unit="ROTATION", update=_redraw
    )
    scale: FloatProperty(
        name="Scale", default=1.0, min=0.01, max=100.0, update=_redraw
    )
    nudge_step: FloatProperty(
        name="Nudge", default=0.05, min=0.0001, subtype="DISTANCE", unit="LENGTH"
    )
    color: FloatVectorProperty(
        name="Color",
        size=3,
        subtype="COLOR",
        min=0.0,
        max=1.0,
        default=(1.0, 0.45, 0.1),
        update=_redraw,
    )
    opacity: FloatProperty(
        name="Opacity", default=0.8, min=0.0, max=1.0, subtype="FACTOR", update=_redraw
    )
    line_width: FloatProperty(
        name="Line Width", default=2.0, min=1.0, max=10.0, update=_redraw
    )


# --------------------------------------------------------------------------
# Viewport overlay
# --------------------------------------------------------------------------

_handle = None
_shader_cache = {}
overlay_error = ""


def _get_shader():
    if "shader" not in _shader_cache:
        try:
            _shader_cache["shader"] = (
                gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR"),
                True,
            )
        except Exception:
            _shader_cache["shader"] = (gpu.shader.from_builtin("UNIFORM_COLOR"), False)
    return _shader_cache["shader"]


def _draw_callback():
    global overlay_error
    if overlay_error:
        return
    try:
        context = bpy.context
        scene = context.scene
        st = getattr(scene, "anim2d_shift_trace", None)
        ob = context.object
        if st is None or not st.enabled or ob is None or ob.type != "GREASEPENCIL":
            return
        refs = references_for(context, ob)
        if not refs:
            return

        pivot = bbox_center([r.points for r in refs])
        chunks = []
        for ref in refs:
            pts = transform_points(
                ref.points, pivot, st.offset, st.rotation, st.scale
            )
            seg = build_segments(pts, ref.offsets, ref.cyclic)
            if len(seg):
                chunks.append(seg)
        if not chunks:
            return

        local = np.concatenate(chunks).astype(np.float64)
        m = np.asarray(ob.matrix_world, dtype=np.float64)
        world = (local @ m[:3, :3].T + m[:3, 3]).astype(np.float32)

        shader, is_polyline = _get_shader()
        batch = batch_for_shader(shader, "LINES", {"pos": world})
        region = context.region

        gpu.state.blend_set("ALPHA")
        gpu.state.depth_test_set("NONE")
        shader.bind()
        shader.uniform_float("color", (*st.color, st.opacity))
        if is_polyline:
            shader.uniform_float("viewportSize", (region.width, region.height))
            shader.uniform_float("lineWidth", st.line_width)
        else:
            gpu.state.line_width_set(st.line_width)
        batch.draw(shader)
        gpu.state.blend_set("NONE")
    except Exception as exc:  # never spam the console on every redraw
        overlay_error = f"{type(exc).__name__}: {exc}"
        print("[2D Animation Tools] Shift & Trace overlay disabled:", overlay_error)


# --------------------------------------------------------------------------
# Operators
# --------------------------------------------------------------------------


def _is_gp(context):
    ob = context.object
    return ob is not None and ob.type == "GREASEPENCIL"


class ANIM2D_OT_shift_trace_toggle(bpy.types.Operator):
    """Show or hide the shifted reference drawing"""

    bl_idname = "anim2d.shift_trace_toggle"
    bl_label = "Toggle Shift & Trace"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def execute(self, context):
        st = context.scene.anim2d_shift_trace
        st.enabled = not st.enabled
        return {"FINISHED"}


class ANIM2D_OT_shift_trace_reset(bpy.types.Operator):
    """Put the reference drawing back where it was drawn"""

    bl_idname = "anim2d.shift_trace_reset"
    bl_label = "Reset Shift & Trace"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        st = context.scene.anim2d_shift_trace
        st.offset = (0.0, 0.0)
        st.rotation = 0.0
        st.scale = 1.0
        return {"FINISHED"}


class ANIM2D_OT_shift_trace_nudge(bpy.types.Operator):
    """Move the reference drawing by one step"""

    bl_idname = "anim2d.shift_trace_nudge"
    bl_label = "Nudge Shift & Trace"
    bl_options = {"REGISTER", "UNDO"}

    dx: IntProperty(name="X", default=0, min=-1, max=1)
    dz: IntProperty(name="Z", default=0, min=-1, max=1)

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def execute(self, context):
        st = context.scene.anim2d_shift_trace
        step = st.nudge_step
        st.offset = (st.offset[0] + self.dx * step, st.offset[1] + self.dz * step)
        st.enabled = True
        return {"FINISHED"}


class ANIM2D_OT_shift_trace_apply(bpy.types.Operator):
    """Copy the shifted reference strokes into the drawing at the current frame"""

    bl_idname = "anim2d.shift_trace_apply"
    bl_label = "Apply to Current Frame"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def execute(self, context):
        scene = context.scene
        st = scene.anim2d_shift_trace
        refs = references_for(context)
        if not refs:
            self.report({"WARNING"}, "No reference drawing for the current settings")
            return {"CANCELLED"}

        current = scene.frame_current
        pivot = bbox_center([r.points for r in refs])
        offset, rotation, scale = tuple(st.offset), st.rotation, st.scale

        # Decide first what to copy, from where, to which layer. Creating
        # keyframes can change what "current" means and may invalidate the
        # drawings read so far, so everything is re-read afterwards.
        plan = []
        skipped_lock = skipped_same = 0
        for ref in refs:
            if ref.layer.lock:
                skipped_lock += 1
            elif ref.frame_number == current:
                skipped_same += 1
            else:
                plan.append((ref.layer, ref.frame_number))

        for layer, _number in plan:
            if not any(f.frame_number == current for f in layer.frames):
                layer.frames.new(current)

        strokes = 0
        for layer, number in plan:
            ref = reference_for_layer(layer, number)
            target = next((f for f in layer.frames if f.frame_number == current), None)
            if ref is None or target is None:
                continue
            strokes += append_transformed(
                ref, target.drawing, pivot, offset, rotation, scale
            )

        if strokes == 0:
            if skipped_same:
                self.report({"WARNING"}, "The reference is the drawing at the current frame")
            elif skipped_lock:
                self.report({"WARNING"}, "The target layer is locked")
            else:
                self.report({"WARNING"}, "Nothing to copy")
            return {"CANCELLED"}

        if current > scene.frame_end:
            scene.frame_end = current
        self.report({"INFO"}, f"Copied {strokes} strokes to frame {current}")
        return {"FINISHED"}


class ANIM2D_OT_shift_trace_transform(bpy.types.Operator):
    """Move, rotate or scale the reference drawing with the mouse"""

    bl_idname = "anim2d.shift_trace_transform"
    bl_label = "Shift & Trace Transform"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    mode: EnumProperty(
        name="Mode",
        items=(
            ("MOVE", "Move", ""),
            ("ROTATE", "Rotate", ""),
            ("SCALE", "Scale", ""),
        ),
        default="MOVE",
    )

    @classmethod
    def poll(cls, context):
        return _is_gp(context) and context.area and context.area.type == "VIEW_3D"

    def _canvas_point(self, context, event):
        """Mouse position on the canvas plane as object-local (x, z)."""
        region = self._region
        coord = (event.mouse_x - region.x, event.mouse_y - region.y)
        rv3d = self._rv3d
        origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)
        direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
        return ray_plane_xz(context.object.matrix_world, origin, direction)

    def invoke(self, context, event):
        st = context.scene.anim2d_shift_trace
        refs = references_for(context)
        if not refs:
            self.report({"WARNING"}, "No reference drawing for the current settings")
            return {"CANCELLED"}

        area = context.area
        regions = [r for r in area.regions if r.type == "WINDOW"]
        if not regions or context.space_data.type != "VIEW_3D":
            return {"CANCELLED"}
        self._region = regions[0]
        self._rv3d = context.space_data.region_3d

        start = self._canvas_point(context, event)
        if start is None:
            self.report({"WARNING"}, "View the canvas from the front or camera")
            return {"CANCELLED"}

        st.enabled = True
        self._initial = (tuple(st.offset), st.rotation, st.scale)
        self._session = TransformSession(
            self.mode,
            bbox_center([r.points for r in refs]),
            st.offset,
            st.rotation,
            st.scale,
            start,
        )
        context.window_manager.modal_handler_add(self)
        area.header_text_set(
            f"Shift & Trace {self.mode.title()}: move mouse, click/Enter to confirm, Esc/right click to cancel"
        )
        return {"RUNNING_MODAL"}

    def _finish(self, context):
        context.area.header_text_set(None)

    def modal(self, context, event):
        st = context.scene.anim2d_shift_trace
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            return {"PASS_THROUGH"}
        if event.type == "MOUSEMOVE":
            point = self._canvas_point(context, event)
            if point is not None:
                offset, rotation, scale = self._session.update(point)
                st.offset = offset
                st.rotation = rotation
                st.scale = scale
            return {"RUNNING_MODAL"}
        if event.type in {"LEFTMOUSE", "RET", "NUMPAD_ENTER"} and event.value == "PRESS":
            self._finish(context)
            return {"FINISHED"}
        if event.type in {"RIGHTMOUSE", "ESC"} and event.value == "PRESS":
            st.offset, st.rotation, st.scale = self._initial
            self._finish(context)
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}


classes = (
    ShiftTraceSettings,
    ANIM2D_OT_shift_trace_toggle,
    ANIM2D_OT_shift_trace_reset,
    ANIM2D_OT_shift_trace_nudge,
    ANIM2D_OT_shift_trace_apply,
    ANIM2D_OT_shift_trace_transform,
)


def register_props():
    global _handle, overlay_error
    overlay_error = ""
    _shader_cache.clear()
    bpy.types.Scene.anim2d_shift_trace = PointerProperty(type=ShiftTraceSettings)
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_callback, (), "WINDOW", "POST_VIEW"
        )


def unregister_props():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    del bpy.types.Scene.anim2d_shift_trace
