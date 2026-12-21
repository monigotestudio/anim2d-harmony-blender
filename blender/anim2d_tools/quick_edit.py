# SPDX-License-Identifier: GPL-3.0-or-later
"""Quick Edit: lasso-select strokes while drawing and transform them.

Written from scratch for Blender 5.x (the idea is the "Quick Edit" tool described
in the Blender SPA documentation; no SPA code is used).

It does not reimplement editing: it puts Grease Pencil in Edit mode with
whole-stroke selection and the lasso tool, shows the move / rotate / scale
gizmos and offers one-click commands (copy, paste, duplicate, delete, move to
layer, flip, skew, pivot). Toggle it again to go back to the previous mode and
tool. Lasso: Shift adds to the selection, Ctrl subtracts.
"""

import bpy
from bpy.props import EnumProperty

_saved = {}

PIVOTS = (
    ("BOUNDING_BOX_CENTER", "Bounding box", "Pivot at the centre of the selection"),
    ("CURSOR", "3D cursor", "Pivot at the 3D cursor"),
    ("INDIVIDUAL_ORIGINS", "Individual", "Each stroke around its own centre"),
    ("MEDIAN_POINT", "Median", "Pivot at the median point"),
)
_GIZMOS = ("show_gizmo_object_translate", "show_gizmo_object_rotate", "show_gizmo_object_scale")


def is_active(context=None):
    """On only while we are really in the Edit mode that Quick Edit started."""
    if not _saved:
        return False
    if context is not None and not context.mode.startswith("EDIT"):
        _saved.clear()  # the user left Edit mode by hand
        return False
    return True


def _in_edit(context):
    return context.mode.startswith("EDIT")


def _active_tool_id(context):
    try:
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        return tool.idname if tool is not None else None
    except Exception:
        return None


def _set_tool(name):
    try:
        bpy.ops.wm.tool_set_by_id(name=name)
        return True
    except Exception:
        return False


def _selection_mode_stroke(context):
    try:
        bpy.ops.grease_pencil.set_selection_mode(mode="STROKE")
        return True
    except Exception:
        pass
    try:
        context.scene.tool_settings.gpencil_selectmode_edit = "STROKE"
        return True
    except Exception:
        return False


def _gp_object(context):
    ob = context.object
    return ob if ob is not None and ob.type == "GREASEPENCIL" else None


class _QE:
    @classmethod
    def poll(cls, context):
        return _gp_object(context) is not None

    def _run(self, fn, label):
        try:
            fn()
            return True
        except Exception as exc:
            self.report({"WARNING"}, "%s: %s" % (label, str(exc).strip().splitlines()[-1] if str(exc).strip() else exc))
            return False


class ANIM2D_OT_quick_edit(_QE, bpy.types.Operator):
    bl_idname = "anim2d.quick_edit"
    bl_label = "Quick Edit"
    bl_description = "Toggle: lasso-select strokes while drawing and transform them with the gizmos"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = _gp_object(context)
        space = context.space_data
        if is_active(context):
            return self._leave(context, ob, space)
        return self._enter(context, ob, space)

    def _enter(self, context, ob, space):
        _saved["mode"] = ob.mode if not _in_edit(context) else "PAINT_GREASE_PENCIL"
        _saved["tool"] = _active_tool_id(context)
        ts = context.scene.tool_settings
        _saved["pivot"] = ts.transform_pivot_point
        if space is not None and space.type == "VIEW_3D":
            _saved["gizmos"] = {n: getattr(space, n) for n in _GIZMOS if hasattr(space, n)}
            for n in _saved["gizmos"]:
                setattr(space, n, True)
        try:
            bpy.ops.object.mode_set(mode="EDIT")
        except Exception as exc:
            _saved.clear()
            self.report({"ERROR"}, "Could not enter Edit mode: %s" % exc)
            return {"CANCELLED"}
        if not _selection_mode_stroke(context):
            self.report({"WARNING"}, "Could not switch to whole-stroke selection")
        if not _set_tool("builtin.select_lasso"):
            self.report({"WARNING"}, "Lasso tool not available: select with the active tool")
        self.report({"INFO"}, "Quick Edit on (same shortcut to go back)")
        return {"FINISHED"}

    def _leave(self, context, ob, space):
        try:
            bpy.ops.object.mode_set(mode=_saved.get("mode", "PAINT_GREASE_PENCIL"))
        except Exception:
            pass
        tool = _saved.get("tool")
        if tool:
            _set_tool(tool)
        try:
            context.scene.tool_settings.transform_pivot_point = _saved.get("pivot", "MEDIAN_POINT")
        except Exception:
            pass
        if space is not None and space.type == "VIEW_3D":
            for n, v in _saved.get("gizmos", {}).items():
                setattr(space, n, v)
        _saved.clear()
        return {"FINISHED"}


class ANIM2D_OT_qe_select(_QE, bpy.types.Operator):
    bl_idname = "anim2d.qe_select"
    bl_label = "Select"
    bl_options = {"REGISTER", "UNDO"}

    action: EnumProperty(items=(("SELECT", "All", ""), ("DESELECT", "None", ""), ("INVERT", "Invert", "")),
                         default="SELECT")

    def execute(self, context):
        if not _in_edit(context):
            self.report({"WARNING"}, "Start Quick Edit first")
            return {"CANCELLED"}
        return {"FINISHED"} if self._run(
            lambda: bpy.ops.grease_pencil.select_all(action=self.action), "Select") else {"CANCELLED"}


class ANIM2D_OT_qe_command(_QE, bpy.types.Operator):
    bl_idname = "anim2d.qe_command"
    bl_label = "Quick Edit command"
    bl_options = {"REGISTER", "UNDO"}

    command: EnumProperty(items=(
        ("COPY", "Copy", ""), ("PASTE", "Paste", ""), ("DUPLICATE", "Duplicate", ""),
        ("DELETE", "Delete", ""), ("FLIP_H", "Flip horizontal", ""), ("FLIP_V", "Flip vertical", ""),
        ("SKEW", "Skew", ""), ("CURSOR", "Cursor to selection", ""),
    ), default="COPY")

    def execute(self, context):
        if not _in_edit(context):
            self.report({"WARNING"}, "Start Quick Edit first")
            return {"CANCELLED"}
        ops = bpy.ops
        table = {
            "COPY": lambda: ops.grease_pencil.copy(),
            "PASTE": lambda: ops.grease_pencil.paste(),
            "DUPLICATE": lambda: ops.grease_pencil.duplicate_move("INVOKE_DEFAULT"),
            "DELETE": lambda: ops.grease_pencil.delete(),
            "FLIP_H": lambda: ops.transform.mirror(orient_type="LOCAL", constraint_axis=(True, False, False)),
            "FLIP_V": lambda: ops.transform.mirror(orient_type="LOCAL", constraint_axis=(False, False, True)),
            "SKEW": lambda: ops.transform.shear("INVOKE_DEFAULT"),
            "CURSOR": lambda: ops.view3d.snap_cursor_to_selected(),
        }
        ok = self._run(table[self.command], self.command.title())
        return {"FINISHED"} if ok else {"CANCELLED"}


def _layer_items(self, context):
    ob = _gp_object(context)
    items = [("__NEW__", "(new layer)", "Move to a new layer")]
    if ob is not None:
        items += [(l.name, l.name, "") for l in ob.data.layers]
    return items


class ANIM2D_OT_qe_move_to_layer(_QE, bpy.types.Operator):
    bl_idname = "anim2d.qe_move_to_layer"
    bl_label = "Move to Layer"
    bl_description = "Move the selected strokes to another layer"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "layer"

    layer: EnumProperty(items=_layer_items, name="Layer")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if not _in_edit(context):
            self.report({"WARNING"}, "Start Quick Edit first")
            return {"CANCELLED"}
        if self.layer == "__NEW__":
            fn = lambda: bpy.ops.grease_pencil.move_to_layer(add_new_layer=True)
        else:
            fn = lambda: bpy.ops.grease_pencil.move_to_layer(target_layer_name=self.layer)
        return {"FINISHED"} if self._run(fn, "Move to layer") else {"CANCELLED"}


classes = (ANIM2D_OT_quick_edit, ANIM2D_OT_qe_select, ANIM2D_OT_qe_command,
           ANIM2D_OT_qe_move_to_layer)
