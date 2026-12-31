# SPDX-License-Identifier: GPL-3.0-or-later
"""Timing helpers for frame-by-frame work on Grease Pencil layers."""

import bpy
from bpy.props import BoolProperty, IntProperty


def _active_gp(context):
    ob = context.object
    if ob is not None and ob.type == "GREASEPENCIL":
        return ob.data
    return None


def _target_layers(gp, all_layers):
    if all_layers:
        return [layer for layer in gp.layers if not layer.lock]
    active = gp.layers.active
    return [active] if active is not None and not active.lock else []


class _GPOperator:
    @classmethod
    def poll(cls, context):
        return _active_gp(context) is not None


class ANIM2D_OT_insert_time(_GPOperator, bpy.types.Operator):
    """Hold the current drawing longer by pushing later drawings forward"""

    bl_idname = "anim2d.insert_time"
    bl_label = "Insert Time"
    bl_options = {"REGISTER", "UNDO"}

    amount: IntProperty(name="Frames", default=1, min=1, max=1000)
    all_layers: BoolProperty(name="All Layers", default=True)

    def execute(self, context):
        gp = _active_gp(context)
        current = context.scene.frame_current
        moved_any = False
        for layer in _target_layers(gp, self.all_layers):
            later = sorted(
                (f.frame_number for f in layer.frames if f.frame_number > current),
                reverse=True,
            )
            # Move the last drawing first so frames never collide.
            for number in later:
                layer.frames.move(number, number + self.amount)
                moved_any = True
        if not moved_any:
            self.report({"INFO"}, "No later drawings to move")
            return {"CANCELLED"}
        last = max(
            f.frame_number for layer in gp.layers for f in layer.frames
        )
        if last > context.scene.frame_end:
            context.scene.frame_end = last
        return {"FINISHED"}


class ANIM2D_OT_remove_time(_GPOperator, bpy.types.Operator):
    """Shorten the hold of the current drawing by pulling later drawings back"""

    bl_idname = "anim2d.remove_time"
    bl_label = "Remove Time"
    bl_options = {"REGISTER", "UNDO"}

    amount: IntProperty(name="Frames", default=1, min=1, max=1000)
    all_layers: BoolProperty(name="All Layers", default=True)

    def execute(self, context):
        gp = _active_gp(context)
        current = context.scene.frame_current
        layers = _target_layers(gp, self.all_layers)

        # Never pull a drawing onto (or before) the current frame.
        room = []
        for layer in layers:
            later = [f.frame_number for f in layer.frames if f.frame_number > current]
            if later:
                room.append(min(later) - current - 1)
        if not room:
            self.report({"INFO"}, "No later drawings to move")
            return {"CANCELLED"}
        step = min(self.amount, min(room))
        if step <= 0:
            self.report({"INFO"}, "No gap left to remove at this frame")
            return {"CANCELLED"}

        for layer in layers:
            later = sorted(f.frame_number for f in layer.frames if f.frame_number > current)
            for number in later:
                layer.frames.move(number, number - step)
        return {"FINISHED"}


class ANIM2D_OT_copy_to_next(_GPOperator, bpy.types.Operator):
    """Copy the current drawing to the next frame and go there"""

    bl_idname = "anim2d.copy_to_next"
    bl_label = "Copy Drawing to Next Frame"
    bl_options = {"REGISTER", "UNDO"}

    blank: BoolProperty(
        name="Blank",
        description="Create an empty drawing instead of copying",
        default=False,
    )

    def execute(self, context):
        gp = _active_gp(context)
        layer = gp.layers.active
        if layer is None or layer.lock:
            self.report({"WARNING"}, "Select an unlocked layer")
            return {"CANCELLED"}

        scene = context.scene
        target = scene.frame_current + 1
        if layer.get_frame_at(target) is not None and any(
            f.frame_number == target for f in layer.frames
        ):
            # Already a drawing there: just move on.
            scene.frame_current = target
            return {"FINISHED"}

        source = layer.current_frame()
        if self.blank or source is None:
            layer.frames.new(target)
        else:
            layer.frames.copy(source.frame_number, target)
        scene.frame_current = target
        if target > scene.frame_end:
            scene.frame_end = target
        return {"FINISHED"}


class ANIM2D_OT_drawing_new(_GPOperator, bpy.types.Operator):
    """Create a blank drawing: at the current frame if it has none, otherwise right after the current one"""

    bl_idname = "anim2d.drawing_new"
    bl_label = "Create Drawing"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        gp = _active_gp(context)
        layer = gp.layers.active
        if layer is None or layer.lock:
            self.report({"WARNING"}, "Select an unlocked layer")
            return {"CANCELLED"}
        scene = context.scene
        current = scene.frame_current
        numbers = {f.frame_number for f in layer.frames}
        target = current + 1 if current in numbers else current
        while target in numbers:
            target += 1
        layer.frames.new(target)
        scene.frame_current = target
        if target > scene.frame_end:
            scene.frame_end = target
        return {"FINISHED"}


class ANIM2D_OT_drawing_duplicate(_GPOperator, bpy.types.Operator):
    """Duplicate the current drawing on the next free frame and go there"""

    bl_idname = "anim2d.drawing_duplicate"
    bl_label = "Duplicate Drawing"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        gp = _active_gp(context)
        layer = gp.layers.active
        if layer is None or layer.lock:
            self.report({"WARNING"}, "Select an unlocked layer")
            return {"CANCELLED"}
        source = layer.current_frame()
        if source is None:
            self.report({"WARNING"}, "There is no drawing to duplicate here")
            return {"CANCELLED"}
        scene = context.scene
        numbers = {f.frame_number for f in layer.frames}
        target = scene.frame_current + 1
        while target in numbers:
            target += 1
        layer.frames.copy(source.frame_number, target)
        scene.frame_current = target
        if target > scene.frame_end:
            scene.frame_end = target
        return {"FINISHED"}


class ANIM2D_OT_drawing_delete(_GPOperator, bpy.types.Operator):
    """Delete the current drawing (the previous one holds in its place)"""

    bl_idname = "anim2d.drawing_delete"
    bl_label = "Delete Drawing"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        gp = _active_gp(context)
        layer = gp.layers.active
        if layer is None or layer.lock:
            self.report({"WARNING"}, "Select an unlocked layer")
            return {"CANCELLED"}
        source = layer.current_frame()
        if source is None:
            return {"CANCELLED"}
        layer.frames.remove(source.frame_number)
        return {"FINISHED"}


def flip_view(rv3d, scene):
    """Flip the viewport horizontally. Returns (ok, switched_to_camera, message).

    Blender describes its flip as flipping "the camera view", so the view is
    put in camera view first when the scene has a camera. The native
    ``view3d.view_flip`` operator is tried first; if it is unavailable or
    leaves the flip state unchanged, the property is toggled directly.
    """
    if not hasattr(rv3d, "use_view_flip_x"):
        return False, False, "Flip Canvas needs Blender 5.3 or newer"
    switched = False
    if rv3d.view_perspective != "CAMERA":
        if scene.camera is None:
            return False, False, "Flip needs a camera: run Set Up 2D Scene first"
        rv3d.view_perspective = "CAMERA"
        switched = True

    before = rv3d.use_view_flip_x
    try:
        bpy.ops.view3d.view_flip(direction="HORIZONTAL")
    except (RuntimeError, AttributeError):
        pass
    if rv3d.use_view_flip_x == before:
        rv3d.use_view_flip_x = not before
    return True, switched, ""


class ANIM2D_OT_flip_canvas(bpy.types.Operator):
    """Mirror the camera view horizontally to check the drawing with fresh eyes"""

    bl_idname = "anim2d.flip_canvas"
    bl_label = "Flip Canvas"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return (
            space is not None
            and space.type == "VIEW_3D"
            and space.region_3d is not None
        )

    def execute(self, context):
        ok, switched, message = flip_view(context.space_data.region_3d, context.scene)
        if not ok:
            self.report({"WARNING"}, message)
            return {"CANCELLED"}
        if switched:
            self.report({"INFO"}, "Switched to camera view (flip applies there)")
        if context.area is not None:
            context.area.tag_redraw()
        return {"FINISHED"}


classes = (
    ANIM2D_OT_insert_time,
    ANIM2D_OT_remove_time,
    ANIM2D_OT_copy_to_next,
    ANIM2D_OT_drawing_new,
    ANIM2D_OT_drawing_duplicate,
    ANIM2D_OT_drawing_delete,
    ANIM2D_OT_flip_canvas,
)
