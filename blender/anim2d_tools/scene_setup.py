# SPDX-License-Identifier: GPL-3.0-or-later
"""One-click 2D animation scene: canvas object, camera, onion skin, auto key."""

import math

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import gptools_bridge as bridge
from . import onion


def _iter_areas(context, area_type):
    wm = context.window_manager
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == area_type:
                yield area


def _ensure_camera(scene, ortho_scale):
    cam_obj = scene.camera
    if cam_obj is None:
        cam_data = bpy.data.cameras.new("Camera 2D")
        cam_obj = bpy.data.objects.new("Camera 2D", cam_data)
        scene.collection.objects.link(cam_obj)
        scene.camera = cam_obj
    cam_obj.data.type = "ORTHO"
    cam_obj.data.ortho_scale = ortho_scale
    cam_obj.location = (0.0, -10.0, 0.0)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    return cam_obj


def _ensure_white_background(scene):
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World 2D")
        scene.world = world
    world.color = (1.0, 1.0, 1.0)
    tree = world.node_tree
    if tree is not None:
        bg = tree.nodes.get("Background")
        if bg is not None:
            bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)


def _new_canvas(context, name):
    scene = context.scene
    gp = bpy.data.grease_pencils.new(name)
    layer = gp.layers.new("Lines")
    gp.layers.active = layer
    layer.frames.new(scene.frame_start)

    mat = bpy.data.materials.new("Line")
    bpy.data.materials.create_gpencil_data(mat)
    gp.materials.append(mat)

    obj = bpy.data.objects.new(name, gp)
    scene.collection.objects.link(obj)
    return obj


class ANIM2D_OT_setup_scene(bpy.types.Operator):
    """Configure this scene for traditional 2D animation"""

    bl_idname = "anim2d.setup_scene"
    bl_label = "Set Up 2D Scene"
    bl_options = {"REGISTER", "UNDO"}

    width: IntProperty(name="Width", default=1920, min=16, max=16384)
    height: IntProperty(name="Height", default=1080, min=16, max=16384)
    fps: IntProperty(name="Frame Rate", default=24, min=1, max=240)
    frame_end: IntProperty(name="End Frame", default=48, min=1)
    ortho_scale: FloatProperty(name="Camera Size", default=6.0, min=0.1)
    add_canvas: BoolProperty(
        name="Add Canvas",
        description="Create a Grease Pencil object ready to draw on",
        default=True,
    )

    def execute(self, context):
        scene = context.scene
        scene.render.resolution_x = self.width
        scene.render.resolution_y = self.height
        scene.render.resolution_percentage = 100
        scene.render.fps = self.fps
        scene.frame_start = 1
        scene.frame_end = max(self.frame_end, 1)
        scene.frame_current = 1
        scene.view_settings.view_transform = "Standard"
        scene.tool_settings.use_keyframe_insert_auto = True

        _ensure_white_background(scene)
        _ensure_camera(scene, self.ortho_scale)
        bridge.store_camera_rotation(scene, overwrite=True)   # new home angle for Restore Rotation

        canvas = None
        if self.add_canvas:
            canvas = _new_canvas(context, "Animation")
            onion.apply_preset(canvas.data, "TIMING")
            for layer in canvas.data.layers:
                layer.use_onion_skinning = True
            for obj in context.view_layer.objects.selected:
                obj.select_set(False)
            context.view_layer.objects.active = canvas
            canvas.select_set(True)
            try:
                bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
            except RuntimeError:
                # No usable UI context (e.g. background mode); the object is
                # still created and the user can enter Draw mode manually.
                pass

        for area in _iter_areas(context, "VIEW_3D"):
            space = area.spaces.active
            space.overlay.show_onion_skins = True
            if area.regions and space.region_3d is not None:
                space.region_3d.view_perspective = "CAMERA"

        self.report({"INFO"}, "2D scene ready")
        return {"FINISHED"}

    def invoke(self, context, event):
        scene = context.scene
        self.width = scene.render.resolution_x
        self.height = scene.render.resolution_y
        self.fps = scene.render.fps
        self.frame_end = scene.frame_end
        return context.window_manager.invoke_props_dialog(self)


classes = (ANIM2D_OT_setup_scene,)
