# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Fit Harmony layers (Grease Pencil objects imported from Harmony) to ANY camera.

Objects imported with harmony_scene_to_blend.py live in the Harmony stage: 1 field = 1 Blender unit, the drawing plane is XZ, depth is Y,
and the frame of the Harmony camera covers 9 fields of height x (9 x aspect) of width. When you append them into another scene whose camera is
different (different lens, distance, position) they look too small and in the wrong place.

This operator puts the selected objects inside an Empty ("Harmony_Rig") placed in front of the scene camera, rotated so that the Harmony plane
faces the camera, and scaled so that the Harmony frame fills the camera frame. It does not touch the objects' own animation.
"""

import math

import bpy
from mathutils import Matrix, Vector

RIG_NAME = "Harmony_Rig"
FIELD_HEIGHT = 9.0   # fields visible in the vertical direction of a Harmony frame (matches harmony_scene_to_blend.py: 4.5 * 2)


def _frame_size_at(scene, cam_obj, distance):
    """(width, height) of the camera frame at `distance` in front of the camera, in scene units."""
    cam = cam_obj.data
    pts = cam.view_frame(scene=scene)
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if cam.type == "ORTHO":
        return w, h
    z = abs(pts[0].z) or 1.0
    return w / z * distance, h / z * distance


def _targets(context):
    objs = [o for o in context.selected_objects if o.type == "GREASEPENCIL"]
    if objs:
        return objs
    coll = bpy.data.collections.get("Harmony")
    return [o for o in coll.all_objects if o.type == "GREASEPENCIL"] if coll else []


class ANIM2D_OT_harmony_fit(bpy.types.Operator):
    bl_idname = "anim2d.harmony_fit"
    bl_label = "Fit Harmony Layers to Camera"
    bl_description = (
        "Put the selected Harmony Grease Pencil objects (or the 'Harmony' collection) in front of the active camera, "
        "scaled so that the Harmony frame fills the camera frame"
    )
    bl_options = {"REGISTER", "UNDO"}

    distance: bpy.props.FloatProperty(
        name="Distance", description="Distance from the camera to the Harmony drawing plane", default=10.0, min=0.01, unit="LENGTH",
    )
    fit: bpy.props.EnumProperty(
        name="Fit",
        items=(("WIDTH", "Width", "Harmony frame width = camera frame width"),
               ("HEIGHT", "Height", "Harmony frame height = camera frame height")),
        default="WIDTH",
    )
    scale_multiplier: bpy.props.FloatProperty(
        name="Scale ×", description="Extra scale on top of the automatic fit (1 = the Harmony frame fills the camera frame). "
        "Use it if the Harmony scene's camera was zoomed in or out", default=1.0, min=0.001, soft_max=10.0,
    )
    follow_camera: bpy.props.BoolProperty(
        name="Follow camera", default=True,
        description="Parent the rig to the camera (drawings move with it). Off: fixed in the world, placed where the camera is at the current frame",
    )

    @classmethod
    def poll(cls, context):
        return context.scene.camera is not None

    def execute(self, context):
        scene = context.scene
        cam = scene.camera
        objs = _targets(context)
        if not objs:
            self.report({"ERROR"}, "Select the Harmony Grease Pencil objects (or have a 'Harmony' collection)")
            return {"CANCELLED"}
        aspect = scene.render.resolution_x / max(1, scene.render.resolution_y)
        cw, ch = _frame_size_at(scene, cam, self.distance)
        scale = (cw / (FIELD_HEIGHT * aspect)) if self.fit == "WIDTH" else (ch / FIELD_HEIGHT)

        scale *= self.scale_multiplier
        rig = bpy.data.objects.get(RIG_NAME)
        if rig is None:
            rig = bpy.data.objects.new(RIG_NAME, None)
            rig.empty_display_type = "PLAIN_AXES"
            rig.empty_display_size = 1.0
            scene.collection.objects.link(rig)
        elif rig.name not in scene.objects:
            scene.collection.objects.link(rig)

        # Local transform in camera space: camera looks along -Z, up is +Y.
        # Harmony X -> camera X, Harmony Z (up) -> camera Y, Harmony Y (depth, away) -> camera -Z  => rotation X of -90 degrees.
        local = Matrix.Translation((0.0, 0.0, -self.distance)) @ Matrix.Rotation(math.radians(-90.0), 4, "X") @ Matrix.Diagonal((scale, scale, scale, 1.0))
        rig.parent = None
        if self.follow_camera:
            rig.parent = cam
            rig.matrix_parent_inverse = Matrix.Identity(4)
            rig.matrix_basis = local
        else:
            rig.matrix_world = cam.matrix_world @ local

        moved = 0
        for o in objs:
            if o.parent not in (None, rig):
                self.report({"WARNING"}, "%s already has a parent (%s): skipped" % (o.name, o.parent.name))
                continue
            o.parent = rig
            o.matrix_parent_inverse = Matrix.Identity(4)
            moved += 1
        self.report({"INFO"}, "%d objects fitted to %s (1 field = %.3f units)" % (moved, cam.name, scale))
        return {"FINISHED"}


classes = (ANIM2D_OT_harmony_fit,)
