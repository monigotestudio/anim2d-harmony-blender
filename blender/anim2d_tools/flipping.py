# SPDX-License-Identifier: GPL-3.0-or-later
"""Flipping: step or flip through drawings filtered by kind (key, breakdown, in-between).

Modelled on the way Harmony's flipping controls and onion skin filters work:
three switches K / B / I choose which kinds of drawing are visited. Blender has
no in-between type, so *I* means every drawing that is neither a key nor a
breakdown (moving hold, extreme, jitter, generated), the same rule the onion
skin overlay uses. Nothing in the drawings is changed; only the current frame.
"""

import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty

from .harmony_onion import type_group


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------


def wanted_frames(frames, allowed):
    """Sorted unique frame numbers whose kind is in ``allowed``.

    ``frames``: iterable of (frame_number, group) with group 'K', 'B' or 'I'.
    """
    return sorted({number for number, group in frames if group in allowed})


def step_target(numbers, current, mode):
    """Frame to go to from ``current``. ``mode``: PREV, NEXT, FIRST or LAST.

    Returns None when there is nowhere to go.
    """
    if not numbers:
        return None
    if mode == "FIRST":
        return numbers[0] if numbers[0] != current else None
    if mode == "LAST":
        return numbers[-1] if numbers[-1] != current else None
    if mode == "NEXT":
        later = [n for n in numbers if n > current]
        return later[0] if later else None
    earlier = [n for n in numbers if n < current]
    return earlier[-1] if earlier else None


def next_in_loop(numbers, current, loop):
    """Next drawing for playback; wraps to the first when ``loop`` is set."""
    target = step_target(numbers, current, "NEXT")
    if target is None and loop and numbers:
        return numbers[0]
    return target


# --------------------------------------------------------------------------
# Settings and Blender glue
# --------------------------------------------------------------------------


class FlippingSettings(bpy.types.PropertyGroup):
    show_key: BoolProperty(name="Key", description="Visit key drawings", default=True)
    show_breakdown: BoolProperty(
        name="Breakdown", description="Visit breakdown drawings", default=True
    )
    show_inbetween: BoolProperty(
        name="In-between",
        description="Visit in-betweens (every drawing that is not a key or a breakdown)",
        default=True,
    )
    all_layers: BoolProperty(
        name="All Layers",
        description="Visit the drawings of every visible layer, not only the active one",
        default=False,
    )
    loop: BoolProperty(name="Loop", description="Start again after the last drawing", default=True)
    speed: FloatProperty(
        name="Speed",
        description="Drawings shown per second while flipping",
        default=8.0,
        min=0.5,
        max=60.0,
    )


def _allowed(settings):
    out = set()
    if settings.show_key:
        out.add("K")
    if settings.show_breakdown:
        out.add("B")
    if settings.show_inbetween:
        out.add("I")
    return out


def _numbers(context):
    ob = context.object
    s = context.scene.anim2d_flip
    gp = ob.data
    if s.all_layers:
        layers = [layer for layer in gp.layers if not layer.hide]
    else:
        active = gp.layers.active
        layers = [active] if active is not None else []
    frames = []
    for layer in layers:
        frames.extend((f.frame_number, type_group(f.keyframe_type)) for f in layer.frames)
    return wanted_frames(frames, _allowed(s))


def _go(context, frame):
    context.scene.frame_current = frame


def _redraw(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {"VIEW_3D", "DOPESHEET_EDITOR", "TIMELINE"}:
                area.tag_redraw()


class _GPOperator:
    @classmethod
    def poll(cls, context):
        ob = context.object
        return ob is not None and ob.type == "GREASEPENCIL"


class ANIM2D_OT_flip_step(_GPOperator, bpy.types.Operator):
    """Jump to the previous or next drawing of the kinds switched on (K / B / I)"""

    bl_idname = "anim2d.flip_step"
    bl_label = "Flip Step"
    bl_options = {"REGISTER", "UNDO"}

    mode: bpy.props.EnumProperty(
        name="Mode",
        items=(
            ("PREV", "Previous", ""),
            ("NEXT", "Next", ""),
            ("FIRST", "First", ""),
            ("LAST", "Last", ""),
        ),
        default="NEXT",
    )

    def execute(self, context):
        s = context.scene.anim2d_flip
        if not _allowed(s):
            self.report({"INFO"}, "Switch on at least one of K, B, I")
            return {"CANCELLED"}
        target = step_target(_numbers(context), context.scene.frame_current, self.mode)
        if target is None:
            self.report({"INFO"}, "No drawing of that kind in that direction")
            return {"CANCELLED"}
        _go(context, target)
        return {"FINISHED"}


class ANIM2D_OT_flip_play(_GPOperator, bpy.types.Operator):
    """Flip through the drawings of the kinds switched on (Esc, right click or Enter to stop)"""

    bl_idname = "anim2d.flip_play"
    bl_label = "Flip Play"

    _timer = None

    def invoke(self, context, event):
        s = context.scene.anim2d_flip
        if not _allowed(s):
            self.report({"INFO"}, "Switch on at least one of K, B, I")
            return {"CANCELLED"}
        numbers = _numbers(context)
        if not numbers:
            self.report({"INFO"}, "No drawings of that kind to flip through")
            return {"CANCELLED"}
        self._start = context.scene.frame_current
        # Start from the first drawing at or after the current frame, else from the first.
        later = [n for n in numbers if n >= context.scene.frame_current]
        _go(context, later[0] if later else numbers[0])
        wm = context.window_manager
        self._timer = wm.event_timer_add(1.0 / s.speed, window=context.window)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {"ESC", "RIGHTMOUSE", "RET", "NUMPAD_ENTER"} and event.value == "PRESS":
            self.cancel(context)
            return {"FINISHED"}
        if event.type == "TIMER":
            s = context.scene.anim2d_flip
            if context.object is None or context.object.type != "GREASEPENCIL":
                self.cancel(context)
                return {"CANCELLED"}
            target = next_in_loop(_numbers(context), context.scene.frame_current, s.loop)
            if target is None:
                self.cancel(context)
                return {"FINISHED"}
            _go(context, target)
            _redraw(context)
        return {"PASS_THROUGH"}

    def cancel(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None


# Kind -> Blender keyframe type. "I" uses Moving Hold: it is drawn small and grey in the
# Dope Sheet, which reads as an in-between and is not a key or a breakdown.
SET_TYPES = {"K": "KEYFRAME", "B": "BREAKDOWN", "I": "MOVING_HOLD"}


class ANIM2D_OT_set_kind(_GPOperator, bpy.types.Operator):
    """Mark the current drawing (or the selected drawings) as key, breakdown or in-between"""

    bl_idname = "anim2d.set_kind"
    bl_label = "Set Drawing Kind"
    bl_options = {"REGISTER", "UNDO"}

    kind: bpy.props.EnumProperty(
        name="Kind",
        items=(("K", "Key", ""), ("B", "Breakdown", ""), ("I", "In-between (Moving Hold)", "")),
        default="K",
    )

    def execute(self, context):
        gp = context.object.data
        new_type = SET_TYPES[self.kind]
        changed = 0
        selected = [(layer, f) for layer in gp.layers for f in layer.frames if f.select]
        if selected:
            targets = selected
        else:
            layer = gp.layers.active
            frame = layer.get_frame_at(context.scene.frame_current) if layer is not None else None
            targets = [(layer, frame)] if frame is not None else []
        for _layer, frame in targets:
            frame.keyframe_type = new_type
            changed += 1
        if not changed:
            self.report({"INFO"}, "No drawing to mark on this layer")
            return {"CANCELLED"}
        _redraw(context)
        return {"FINISHED"}


classes = (FlippingSettings, ANIM2D_OT_flip_step, ANIM2D_OT_flip_play, ANIM2D_OT_set_kind)


def register_props():
    bpy.types.Scene.anim2d_flip = PointerProperty(type=FlippingSettings)


def unregister_props():
    del bpy.types.Scene.anim2d_flip
