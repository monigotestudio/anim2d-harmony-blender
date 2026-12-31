# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar panels and keyboard shortcuts."""

import bpy

from . import audio, canvas_disc
from . import gptools_bridge as bridge

_addon_keymaps = []


def _is_gp(context):
    ob = context.object
    return ob is not None and ob.type == "GREASEPENCIL"


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = bridge.CATEGORY


class ANIM2D_PT_drawing(_Panel, bpy.types.Panel):
    """Harmony's drawing buttons: create, duplicate, delete, exposure and onion skin."""

    bl_label = "Drawing"
    bl_idname = "ANIM2D_PT_drawing"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.operator("anim2d.drawing_new", icon="FILE_NEW")
        col.operator("anim2d.drawing_duplicate", icon="DUPLICATE")
        col.operator("anim2d.drawing_delete", icon="TRASH")
        row = layout.row(align=True)
        row.operator("anim2d.insert_time", text="Hold +1", icon="ADD")
        row.operator("anim2d.remove_time", text="Hold -1", icon="REMOVE")
        row = layout.row(align=True)
        row.operator("anim2d.flip_step", text="", icon="TRIA_LEFT").mode = "PREV"
        row.operator("anim2d.flip_play", text="Flip", icon="PLAY")
        row.operator("anim2d.flip_step", text="", icon="TRIA_RIGHT").mode = "NEXT"
        row = layout.row(align=True)
        row.prop(context.scene.anim2d_honion, "enabled", text="Onion Skin", toggle=True, icon="ONIONSKIN_ON")
        row.operator("anim2d.light_table", text="Light Table", icon="LIGHT")


class ANIM2D_PT_setup(_Panel, bpy.types.Panel):
    bl_label = "Scene"
    bl_idname = "ANIM2D_PT_setup"

    def draw(self, context):
        layout = self.layout
        layout.operator("anim2d.workspace", icon="WORKSPACE", text="Harmony Layout")
        layout.operator("anim2d.setup_scene", icon="GREASEPENCIL")
        layout.operator("anim2d.harmony_fit", icon="CAMERA_DATA")
        row = layout.row(align=True)
        space = context.space_data
        flipped = (
            space is not None
            and space.type == "VIEW_3D"
            and space.region_3d is not None
            and getattr(space.region_3d, "use_view_flip_x", False)   # property only exists in Blender 5.3+
        )
        row.operator("anim2d.flip_canvas", icon="MOD_MIRROR", depress=flipped)
        row.prop(context.scene.tool_settings, "use_keyframe_insert_auto", text="Auto Key", toggle=True)
        if space is not None and space.type == "VIEW_3D":
            layout.operator("anim2d.clean_view", icon="OVERLAY")


class ANIM2D_PT_timing(_Panel, bpy.types.Panel):
    bl_label = "Timing"
    bl_idname = "ANIM2D_PT_timing"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.operator("anim2d.copy_to_next", text="Copy to Next", icon="DUPLICATE")
        op = col.operator("anim2d.copy_to_next", text="Blank Next", icon="FILE_NEW")
        op.blank = True
        row = layout.row(align=True)
        row.operator("anim2d.insert_time", text="Insert Time", icon="ADD")
        row.operator("anim2d.remove_time", text="Remove Time", icon="REMOVE")
        row = layout.row(align=True)
        row.operator("screen.keyframe_jump", text="Prev Key", icon="TRIA_LEFT").next = False
        row.operator("screen.keyframe_jump", text="Next Key", icon="TRIA_RIGHT").next = True


class ANIM2D_PT_flipping(_Panel, bpy.types.Panel):
    """Flip through drawings by kind, like Harmony's flipping and onion skin filters."""

    bl_label = "Flipping"
    bl_idname = "ANIM2D_PT_flipping"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw(self, context):
        layout = self.layout
        s = context.scene.anim2d_flip
        row = layout.row(align=True)
        row.prop(s, "show_key", text="K", toggle=True)
        row.prop(s, "show_breakdown", text="B", toggle=True)
        row.prop(s, "show_inbetween", text="I", toggle=True)
        row.prop(s, "all_layers", text="Layers", toggle=True)
        st = getattr(context.scene, "shift_trace", None)
        if st is not None:
            layout.prop(st, "enabled", toggle=True, icon="ONIONSKIN_ON",
                        text="Shift & Trace: ON (Ctrl+Alt+T)" if st.enabled else "Shift & Trace: OFF (Ctrl+Alt+T)")
        row = layout.row(align=True)
        row.operator("anim2d.flip_step", text="", icon="REW").mode = "FIRST"
        row.operator("anim2d.flip_step", text="Prev", icon="TRIA_LEFT").mode = "PREV"
        row.operator("anim2d.flip_step", text="Next", icon="TRIA_RIGHT").mode = "NEXT"
        row.operator("anim2d.flip_step", text="", icon="FF").mode = "LAST"
        row = layout.row(align=True)
        row.label(text="Mark as")
        for kind in ("K", "B", "I"):
            row.operator("anim2d.set_kind", text=kind).kind = kind
        row = layout.row(align=True)
        row.operator("anim2d.flip_play", text="Flip", icon="PLAY")
        row.prop(s, "speed", text="fps")
        row.prop(s, "loop", text="", icon="FILE_REFRESH")


class ANIM2D_PT_peg(_Panel, bpy.types.Panel):
    """Keyable 2D transform of the active layer (a Harmony-style peg)."""

    bl_label = "Peg"
    bl_idname = "ANIM2D_PT_peg"

    @classmethod
    def poll(cls, context):
        from . import peg as _peg
        return _peg._active_layer(context)[0] is not None

    def draw(self, context):
        layout = self.layout
        s = context.scene.anim2d_peg
        from . import peg as _peg
        gp, layer = _peg._active_layer(context)
        if layer is None:
            layout.label(text="No active layer")
            return
        layout.label(text=layer.name, icon="OUTLINER_DATA_GREASEPENCIL")
        col = layout.column(align=True)
        row = col.row(align=True)
        row.prop(s, "pos_x")
        row.prop(s, "pos_z")
        col.prop(s, "rot")
        col.prop(s, "scale")
        box = layout.box()
        box.label(text="Pivot")
        row = box.row(align=True)
        row.prop(s, "pivot_x", text="X")
        row.prop(s, "pivot_z", text="Z")
        row = box.row(align=True)
        row.operator("anim2d.peg_pivot", text="To 3D cursor").where = "CURSOR"
        row.operator("anim2d.peg_pivot", text="Origin").where = "ZERO"
        row = layout.row(align=True)
        row.operator("anim2d.peg_key", text="Key", icon="KEY_HLT")
        row.operator("anim2d.peg_unkey", text="Delete key", icon="KEY_DEHLT")
        layout.operator("anim2d.peg_reset", icon="LOOP_BACK")

        # Pegs (Empties) and hierarchy
        box = layout.box()
        head = box.row()
        head.label(text="Pegs")
        head.operator("anim2d.peg_add", text="", icon="ADD")
        for p, depth in _peg.peg_tree(context, gp):
            row = box.row(align=True)
            if depth:
                row.label(text="", icon="BLANK1")
                for _i in range(depth - 1):
                    row.label(text="", icon="BLANK1")
            linked = layer.parent == p
            op = row.operator("anim2d.peg_link", text="", icon="LINKED" if linked else "UNLINKED",
                              depress=linked)
            op.peg = p.name
            row.operator("anim2d.peg_select", text=p.name, icon="EMPTY_ARROWS").peg = p.name
            row.operator("anim2d.peg_key_peg", text="", icon="KEY_HLT").peg = p.name
            k = row.operator("anim2d.peg_key_peg", text="", icon="KEY_DEHLT")
            k.peg = p.name
            k.delete = True
            row.operator("anim2d.peg_parent", text="", icon="DECORATE_LINKED").peg = p.name
            row.operator("anim2d.peg_toggle_visible", text="",
                         icon="HIDE_ON" if p.hide_viewport else "HIDE_OFF").peg = p.name
            row.operator("anim2d.peg_remove", text="", icon="X").peg = p.name


class ANIM2D_PT_quick_edit(_Panel, bpy.types.Panel):
    """Lasso-select strokes while drawing and transform them."""

    bl_label = "Quick Edit"
    bl_idname = "ANIM2D_PT_quick_edit"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw(self, context):
        from . import quick_edit as qe
        layout = self.layout
        on = qe.is_active(context)
        layout.operator("anim2d.quick_edit", text="Quick Edit: ON" if on else "Quick Edit",
                        icon="SELECT_SET", depress=on)
        if not on:
            layout.label(text="Lasso + move / rotate / scale gizmos")
            return
        layout.label(text="Lasso: Shift adds, Ctrl subtracts")
        row = layout.row(align=True)
        for action, text in (("SELECT", "All"), ("DESELECT", "None"), ("INVERT", "Invert")):
            row.operator("anim2d.qe_select", text=text).action = action
        row = layout.row(align=True)
        for cmd, text in (("COPY", "Copy"), ("PASTE", "Paste"), ("DUPLICATE", "Duplicate"), ("DELETE", "Delete")):
            row.operator("anim2d.qe_command", text=text).command = cmd
        row = layout.row(align=True)
        row.operator("anim2d.qe_command", text="Flip H", icon="MOD_MIRROR").command = "FLIP_H"
        row.operator("anim2d.qe_command", text="Flip V").command = "FLIP_V"
        row.operator("anim2d.qe_command", text="Skew").command = "SKEW"
        layout.operator("anim2d.qe_move_to_layer", icon="OUTLINER_DATA_GREASEPENCIL")
        box = layout.box()
        box.label(text="Pivot")
        box.prop(context.scene.tool_settings, "transform_pivot_point", text="")
        box.operator("anim2d.qe_command", text="3D cursor to selection").command = "CURSOR"


class ANIM2D_PT_view_tools(_Panel, bpy.types.Panel):
    """Pick layers by clicking and fade the inactive ones."""

    bl_label = "Layers in viewport"
    bl_idname = "ANIM2D_PT_view_tools"

    def draw(self, context):
        from . import view_tools as vt
        layout = self.layout
        col = layout.column(align=True)
        col.operator("anim2d.pick_layer", text="Pick layer (Alt+click)", icon="RESTRICT_SELECT_OFF")
        col.operator("anim2d.pick_object", text="Pick drawing (Ctrl+Shift+click)", icon="OBJECT_DATA")
        space = context.space_data
        overlay = getattr(space, "overlay", None)
        if overlay is None:
            return
        props = vt.fade_available(overlay)
        if not props:
            return
        box = layout.box()
        row = box.row(align=True)
        row.operator("anim2d.fade_inactive", text="Fade on").enable = True
        row.operator("anim2d.fade_inactive", text="Fade off").enable = False
        labels = {"use_gpencil_fade_layers": "Inactive layers",
                  "use_gpencil_fade_objects": "Inactive objects",
                  "use_gpencil_fade_gp_objects": "Inactive drawings"}
        for p in props:
            box.prop(overlay, p, text=labels.get(p, p))
        for p, label in (("gpencil_fade_layer", "Layer opacity"), ("gpencil_fade_objects", "Object opacity")):
            if hasattr(overlay, p):
                box.prop(overlay, p, text=label, slider=True)


class ANIM2D_PT_layers(_Panel, bpy.types.Panel):
    bl_label = "Layers"
    bl_idname = "ANIM2D_PT_layers"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw(self, context):
        layout = self.layout
        gp = context.object.data
        # The layers collection has no active index in 5.x, so draw the rows
        # by hand (top layer first) and use the native operator to activate.
        active = gp.layers.active
        box = layout.box()
        col = box.column(align=True)
        for index in reversed(range(len(gp.layers))):
            layer = gp.layers[index]
            row = col.row(align=True)
            op = row.operator(
                "grease_pencil.layer_active",
                text=layer.name,
                depress=(layer == active),
            )
            op.layer = index
            row.prop(
                layer, "use_onion_skinning", text="",
                icon="ONIONSKIN_ON" if layer.use_onion_skinning else "ONIONSKIN_OFF",
            )
            row.prop(layer, "hide", text="", icon="HIDE_ON" if layer.hide else "HIDE_OFF")
            row.prop(layer, "lock", text="", icon="LOCKED" if layer.lock else "UNLOCKED")
        row = layout.row(align=True)
        row.operator("grease_pencil.layer_add", icon="ADD", text="Add")
        row.operator("grease_pencil.layer_remove", icon="REMOVE", text="Remove")
        row = layout.row(align=True)
        if bridge.has_operator("grease_pencil.layer_move"):
            row.operator("grease_pencil.layer_move", icon="TRIA_UP", text="Up").direction = "UP"
            row.operator("grease_pencil.layer_move", icon="TRIA_DOWN", text="Down").direction = "DOWN"
        if bridge.has_operator("grease_pencil.layer_duplicate"):
            row.operator("grease_pencil.layer_duplicate", icon="DUPLICATE", text="Duplicate")


class ANIM2D_PT_harmony_onion(_Panel, bpy.types.Panel):
    """Onion skin with a switch and an opacity per drawing, as in Harmony.

    Harmony shows its 10 + 10 ghosts as numbered buttons side by side with a
    vertical slider under each. Blender panels have no vertical sliders, so
    the same grid is turned 90 degrees: one row per ghost, "before" on the
    left and "after" on the right.
    """

    bl_label = "Onion Skin"
    bl_idname = "ANIM2D_PT_harmony_onion"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw_header(self, context):
        self.layout.prop(context.scene.anim2d_honion, "enabled", text="")

    def draw(self, context):
        from . import harmony_onion

        layout = self.layout
        s = context.scene.anim2d_honion
        layout.active = s.enabled

        if harmony_onion.overlay_error:
            box = layout.box()
            box.alert = True
            box.label(text="Overlay failed (see console):", icon="ERROR")
            box.label(text=harmony_onion.overlay_error[:60])

        # Colours either side of the mode, as in Harmony's bottom row.
        row = layout.row(align=True)
        row.prop(s, "color_before", text="")
        row.prop(s, "mode", text="")
        row.prop(s, "color_after", text="")

        # Kind of drawing to show: K, B, I.
        row = layout.row(align=True)
        row.prop(s, "show_key", text="K", toggle=True)
        row.prop(s, "show_breakdown", text="B", toggle=True)
        row.prop(s, "show_inbetween", text="I", toggle=True)
        row.prop(s, "all_layers", text="Layers", toggle=True)

        # Horizontal, like Harmony's onion bar: numbered buttons in a row with the
        # opacity sliders in a row right under them (before, then after).
        for label, icon, en, op in (
            ("Before", "COLORSET_01_VEC", "before_enabled", "before_opacity"),
            ("After", "COLORSET_03_VEC", "after_enabled", "after_opacity"),
        ):
            layout.label(text=label, icon=icon)
            col = layout.column(align=True)
            grid = col.grid_flow(row_major=True, columns=harmony_onion.COUNT, even_columns=True, even_rows=True, align=True)
            for i in range(harmony_onion.COUNT):
                grid.prop(s, en, index=i, text=str(i + 1), toggle=True)
            grid = col.grid_flow(row_major=True, columns=harmony_onion.COUNT, even_columns=True, even_rows=True, align=True)
            for i in range(harmony_onion.COUNT):
                cell = grid.row(align=True)
                cell.active = getattr(s, en)[i]
                cell.prop(s, op, index=i, text="", slider=True)

        row = layout.row(align=True)
        row.prop(s, "color_mode", text="")
        if s.color_mode == "TINT":
            row.prop(s, "tint", text="Tint", slider=True)
        row = layout.row(align=True)
        row.prop(s, "thickness", text="Thickness", slider=True)
        row.prop(s, "show_fills", text="Fills", toggle=True)
        row.operator("anim2d.hd_reset", text="Reset", icon="LOOP_BACK")


class ANIM2D_PT_onion(_Panel, bpy.types.Panel):
    """Blender's own onion skin settings (the native ghosts)."""

    bl_label = "Onion Skin (Blender)"
    bl_idname = "ANIM2D_PT_onion"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw_header(self, context):
        space = context.space_data
        if space is not None and space.type == "VIEW_3D":
            self.layout.prop(space.overlay, "show_onion_skins", text="")

    def _counter(self, layout, gp, side, prop, icon):
        """[-] [N] [+] for one side, with a red / green marker."""
        row = layout.row(align=True)
        row.label(text="", icon=icon)
        op = row.operator("anim2d.onion_step", text="", icon="REMOVE")
        op.side, op.delta = side, -1
        row.prop(gp, prop, text="")
        op = row.operator("anim2d.onion_step", text="", icon="ADD")
        op.side, op.delta = side, 1

    def draw(self, context):
        layout = self.layout
        gp = context.object.data
        space = context.space_data
        in_view = space is not None and space.type == "VIEW_3D"

        # Main bar: on/off, light table, other layers.
        row = layout.row(align=True)
        if in_view:
            overlay = space.overlay
            row.operator(
                "anim2d.onion_toggle", text="Onion",
                icon="ONIONSKIN_ON" if overlay.show_onion_skins else "ONIONSKIN_OFF",
                depress=overlay.show_onion_skins,
            )
            row.operator(
                "anim2d.light_table", text="Light Table", icon="LIGHT",
                depress=overlay.use_gpencil_fade_layers,
            )
        any_off = any(not layer.use_onion_skinning for layer in gp.layers)
        op = layout.operator(
            "anim2d.onion_other_layers",
            text="Onion Skin in Other Layers",
            icon="RENDERLAYERS",
            depress=not any_off,
        )
        op.enable = any_off

        # Drawings before (red) and after (green).
        col = layout.column(align=True)
        self._counter(col, gp, "BEFORE", "ghost_before_range", "COLORSET_01_VEC")
        self._counter(col, gp, "AFTER", "ghost_after_range", "COLORSET_03_VEC")

        layout.prop(gp, "onion_mode", expand=True)
        layout.prop(gp, "onion_keyframe_type", text="Show")

        col = layout.column(align=True)
        col.prop(gp, "use_ghost_custom_colors", text="Custom Colors")
        if gp.use_ghost_custom_colors:
            row = col.row(align=True)
            row.prop(gp, "before_color", text="")
            row.prop(gp, "after_color", text="")
        row = layout.row(align=True)
        row.prop(gp, "use_onion_fade", text="Fade", toggle=True)
        row.prop(gp, "onion_factor", text="Opacity", slider=True)
        if in_view and space.overlay.use_gpencil_fade_layers:
            layout.prop(space.overlay, "gpencil_fade_layer", text="Light Table", slider=True)

        layout.label(text="Presets")
        row = layout.row(align=True)
        for key, label in (("TIMING", "Timing"), ("ROUGH", "Rough"), ("KEYS", "Keys"), ("OFF", "Off")):
            row.operator("anim2d.onion_preset", text=label).preset = key


class ANIM2D_PT_gptools(_Panel, bpy.types.Panel):
    """What the separate Grease Pencil Tools extension adds to this workflow.

    Its own panel (Box Deform, Straight Stroke, zoom, rotation, camera
    mirror) is moved into this tab. This panel adds what that one lacks.
    """

    bl_label = "Grease Pencil Tools"
    bl_idname = "ANIM2D_PT_gptools"

    def draw(self, context):
        layout = self.layout

        if bridge.find_gptools() is None:
            layout.label(text="Not installed", icon="INFO")
            col = layout.column(align=True)
            col.label(text="Adds Box Deform, Layer Navigator,")
            col.label(text="Timeline Scrub and Rotate Canvas.")
            op = layout.operator("wm.url_open", text="Get Grease Pencil Tools", icon="URL")
            op.url = bridge.SITE_URL
            return

        gp = bridge.gptools_prefs()
        if gp is None:
            layout.label(text="Enabled, but its preferences", icon="ERROR")
            layout.label(text="are not available.")
            return

        in_tab = gp.category == bridge.CATEGORY
        row = layout.row(align=True)
        if in_tab:
            row.label(text="Its panel is in this tab", icon="CHECKMARK")
            op = row.operator("anim2d.gptools_place", text="", icon="LOOP_BACK")
            op.mode = "RESTORE"
        else:
            op = layout.operator(
                "anim2d.gptools_place", text="Move Its Panel Here", icon="IMPORT"
            )
            op.mode = "PLACE"

        # Tools that its own panel does not list.
        layout.operator_context = "INVOKE_REGION_WIN"
        if bridge.has_operator("gpencil.viewport_layer_nav_osd"):
            layout.operator(
                "gpencil.viewport_layer_nav_osd", text="Layer Navigator", icon="OUTLINER_DATA_GREASEPENCIL"
            )
        if bridge.has_operator("view3d.rotate_canvas"):
            layout.operator("view3d.rotate_canvas", text="Rotate Canvas", icon="DRIVER_ROTATIONAL_DIFFERENCE")

        # Shortcuts, as currently bound (they can be changed in Preferences).
        box = layout.box()
        box.label(text="Shortcuts")
        col = box.column(align=True)
        for label, idname in bridge.SHORTCUT_TOOLS:
            if not bridge.has_operator(idname):
                continue
            row = col.row()
            row.label(text=label)
            row.label(text=bridge.shortcut_text(idname) or "-")


class ANIM2D_PT_disc(_Panel, bpy.types.Panel):
    """Round animation disc shown while the canvas is rotated."""

    bl_label = "Animation Disc"
    bl_idname = "ANIM2D_PT_disc"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.prop(context.scene.anim2d_disc, "enabled", text="")

    def draw(self, context):
        self.layout.label(text="Turns with the canvas (camera view)")
        canvas_disc.draw_panel(self.layout, context)


class ANIM2D_PT_audio(_Panel, bpy.types.Panel):
    bl_label = "Audio"
    bl_idname = "ANIM2D_PT_audio"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        audio.draw_panel(self.layout, context)


class ANIM2D_PT_display(_Panel, bpy.types.Panel):
    bl_label = "Dope Sheet"
    bl_idname = "ANIM2D_PT_display"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator("anim2d.dopesheet_readable", icon="NLA")
        col.operator("anim2d.dopesheet_restore", icon="LOOP_BACK")


classes = (
    ANIM2D_PT_drawing,
    ANIM2D_PT_harmony_onion,
    ANIM2D_PT_layers,
    ANIM2D_PT_setup,
    ANIM2D_PT_timing,
    ANIM2D_PT_flipping,
    ANIM2D_PT_peg,
    ANIM2D_PT_quick_edit,
    ANIM2D_PT_view_tools,
    ANIM2D_PT_onion,
    ANIM2D_PT_gptools,
    ANIM2D_PT_disc,
    ANIM2D_PT_audio,
    ANIM2D_PT_display,
)

_CA = {"ctrl": True, "alt": True}
_AS = {"alt": True, "shift": True}

# (operator, key, modifiers, operator properties)
_SHORTCUTS = (
    ("anim2d.copy_to_next", "RIGHT_ARROW", _CA, {"blank": False}),
    ("anim2d.copy_to_next", "B", _CA, {"blank": True}),
    ("anim2d.insert_time", "UP_ARROW", _CA, {}),
    ("anim2d.remove_time", "DOWN_ARROW", _CA, {}),
    ("anim2d.flip_canvas", "F", _CA, {}),
    ("anim2d.drawing_new", "N", _CA, {}),
    ("anim2d.drawing_duplicate", "D", {"ctrl": True, "alt": True, "shift": True}, {}),
    ("anim2d.quick_edit", "Q", _CA, {}),
    ("anim2d.disc_toggle", "D", _CA, {}),
    ("gp.shift_trace_toggle", "T", _CA, {}),
    # Flipping (K / B / I filters)
    ("anim2d.flip_step", "COMMA", _CA, {"mode": "PREV"}),
    ("anim2d.flip_step", "PERIOD", _CA, {"mode": "NEXT"}),
    ("anim2d.flip_play", "P", _CA, {}),
    # Onion skin
    ("anim2d.hd_toggle", "O", _CA, {}),
    ("anim2d.light_table", "L", _CA, {}),
    # Pick by clicking a stroke
    ("anim2d.pick_layer", "LEFTMOUSE", {"alt": True}, {}),
    ("anim2d.pick_object", "LEFTMOUSE", {"ctrl": True, "shift": True}, {}),
)


def _header_draw(self, context):
    """Compact horizontal strip, close to Harmony's tool-properties bar."""
    if not _is_gp(context):
        return
    layout = self.layout
    flip = context.scene.anim2d_flip
    onion = context.scene.anim2d_honion
    layout.separator()
    row = layout.row(align=True)
    row.operator("anim2d.drawing_new", text="New", icon="FILE_NEW")
    row.operator("anim2d.drawing_duplicate", text="Duplicate", icon="DUPLICATE")
    row.operator("anim2d.drawing_delete", text="", icon="TRASH")
    row.separator()
    row.prop(onion, "enabled", text="Onion", toggle=True)
    row.separator()
    row.prop(flip, "show_key", text="K", toggle=True)
    row.prop(flip, "show_breakdown", text="B", toggle=True)
    row.prop(flip, "show_inbetween", text="I", toggle=True)
    row.operator("anim2d.flip_step", text="", icon="TRIA_LEFT").mode = "PREV"
    row.operator("anim2d.flip_step", text="", icon="TRIA_RIGHT").mode = "NEXT"
    row.operator("anim2d.flip_play", text="Flip", icon="PLAY")


_HEADERS = ("TIME_HT_editor_buttons", "DOPESHEET_HT_editor_buttons", "VIEW3D_HT_tool_header")
_headers_added = []


def register_headers():
    for name in _HEADERS:
        cls = getattr(bpy.types, name, None)
        if cls is not None:
            try:
                cls.append(_header_draw)
                _headers_added.append(cls)
            except Exception:
                pass


def unregister_headers():
    for cls in _headers_added:
        try:
            cls.remove(_header_draw)
        except Exception:
            pass
    _headers_added.clear()


def register_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc is None:
        return
    km = kc.keymaps.new(name="3D View", space_type="VIEW_3D")
    for idname, key, mods, props in _SHORTCUTS:
        kmi = km.keymap_items.new(idname, key, "PRESS", **mods)
        for name, value in props.items():
            setattr(kmi.properties, name, value)
        _addon_keymaps.append((km, kmi))


def unregister_keymaps():
    for km, kmi in _addon_keymaps:
        km.keymap_items.remove(kmi)
    _addon_keymaps.clear()
