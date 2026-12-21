# SPDX-License-Identifier: GPL-3.0-or-later
"""A Harmony-like workspace: clean camera view, tools on the left, the 2D Anim
tab on the right and the layers/timing at the bottom.

Built from Blender's own "2D Animation" workspace (or a copy of the current one)
and then configured. Written from scratch for Blender 5.x.
"""

import os

import bpy

from . import gptools_bridge as bridge

WORKSPACE_NAME = "Harmony 2D"
PAPER = (0.94, 0.94, 0.93)


def _template_blend():
    base = bpy.utils.resource_path("LOCAL")
    path = os.path.join(base, "scripts", "startup", "bl_app_templates_system",
                        "2D_Animation", "startup.blend")
    return path if os.path.isfile(path) else None


def clean_3d_view(space, clean=True):
    """Hide what makes a viewport look like a 3D program (grid, axes, cursor, gizmos)."""
    ov = space.overlay
    for attr in ("show_floor", "show_axis_x", "show_axis_y", "show_axis_z",
                 "show_cursor", "show_object_origins", "show_extras"):
        if hasattr(ov, attr):
            setattr(ov, attr, not clean)
    for attr in ("show_gizmo_navigate",):
        if hasattr(space, attr):
            setattr(space, attr, not clean)
    for attr in ("show_object_viewport_mesh", "show_object_viewport_light"):
        if hasattr(space, attr):
            setattr(space, attr, not clean)
    space.show_region_toolbar = True
    space.show_region_ui = True


def _set_tab(area, tab):
    for region in area.regions:
        if region.type == "UI":
            try:
                region.active_panel_category = tab
            except Exception:
                pass


def configure_screen(screen, scene):
    cam = scene.camera
    if cam is not None and cam.type == "CAMERA":
        cam.data.show_passepartout = True
        cam.data.passepartout_alpha = 0.85
    for area in screen.areas:
        space = area.spaces.active
        if area.type == "VIEW_3D":
            clean_3d_view(space, True)
            try:
                sh = space.shading
                sh.type = "SOLID"
                sh.light = "FLAT"
                sh.color_type = "TEXTURE"
                sh.show_object_outline = False
                sh.background_type = "VIEWPORT"
                sh.background_color = PAPER
            except (AttributeError, TypeError):
                pass
            if cam is not None:
                space.region_3d.view_perspective = "CAMERA"
            _set_tab(area, bridge.CATEGORY)
        elif area.type == "DOPESHEET_EDITOR" and space.mode != "TIMELINE":
            try:
                space.ui_mode = "GPENCIL"
            except Exception:
                pass
        area.tag_redraw()


def _find_or_create(context):
    ws = bpy.data.workspaces.get(WORKSPACE_NAME)
    if ws is not None:
        return ws
    before = set(bpy.data.workspaces.keys())
    source = bpy.data.workspaces.get("2D Animation")
    path = _template_blend()
    if source is not None:
        context.window.workspace = source
        bpy.ops.workspace.duplicate()
    elif path:
        bpy.ops.workspace.append_activate(idname="2D Animation", filepath=path)
    else:
        bpy.ops.workspace.duplicate()
    new = [n for n in bpy.data.workspaces.keys() if n not in before]
    ws = bpy.data.workspaces[new[0]] if new else context.window.workspace
    ws.name = WORKSPACE_NAME
    return ws


class ANIM2D_OT_workspace(bpy.types.Operator):
    bl_idname = "anim2d.workspace"
    bl_label = "Harmony 2D Workspace"
    bl_description = (
        "Open a Harmony-like workspace: clean camera view on paper, tools on the left, "
        "the 2D Anim tab on the right and the layers at the bottom"
    )

    def execute(self, context):
        try:
            ws = _find_or_create(context)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        context.window.workspace = ws
        scene = context.scene
        if not any(o.type == "GREASEPENCIL" for o in scene.objects):
            bpy.ops.anim2d.setup_scene("EXEC_DEFAULT")
        for screen in ws.screens:
            configure_screen(screen, scene)

        def _later():
            try:
                ctx = bpy.context
                ob = ctx.object
                if ob is None or ob.type != "GREASEPENCIL":
                    gp = next((o for o in ctx.scene.objects if o.type == "GREASEPENCIL"), None)
                    if gp is not None:
                        ctx.view_layer.objects.active = gp
                        gp.select_set(True)
                        ob = gp
                if ob is not None and ctx.mode != "PAINT_GREASE_PENCIL":
                    win = ctx.window_manager.windows[0]
                    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
                    with ctx.temp_override(window=win, area=area):
                        bpy.ops.object.mode_set(mode="PAINT_GREASE_PENCIL")
                for screen in bpy.data.workspaces[WORKSPACE_NAME].screens:
                    configure_screen(screen, ctx.scene)
            except Exception:
                pass
            return None

        bpy.app.timers.register(_later, first_interval=0.2)
        return {"FINISHED"}


class ANIM2D_OT_clean_view(bpy.types.Operator):
    bl_idname = "anim2d.clean_view"
    bl_label = "Clean Canvas"
    bl_description = "Show or hide the 3D grid, axes, 3D cursor and navigation gizmos"

    def execute(self, context):
        space = context.space_data
        if space is None or space.type != "VIEW_3D":
            return {"CANCELLED"}
        clean_3d_view(space, space.overlay.show_floor)
        return {"FINISHED"}


classes = (ANIM2D_OT_workspace, ANIM2D_OT_clean_view)
