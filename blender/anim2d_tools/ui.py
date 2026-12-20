# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Sidebar panels and keyboard shortcuts."""

import bpy

from . import gptools_bridge as bridge

_addon_keymaps = []


def _is_gp(context):
    ob = context.object
    return ob is not None and ob.type == "GREASEPENCIL"


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = bridge.CATEGORY


class ANIM2D_PT_setup(_Panel, bpy.types.Panel):
    bl_label = "Scene"
    bl_idname = "ANIM2D_PT_setup"

    def draw(self, context):
        layout = self.layout
        layout.operator("anim2d.setup_scene", icon="GREASEPENCIL")
        row = layout.row(align=True)
        space = context.space_data
        flipped = (
            space is not None
            and space.type == "VIEW_3D"
            and space.region_3d is not None
            and space.region_3d.use_view_flip_x
        )
        row.operator("anim2d.flip_canvas", icon="MOD_MIRROR", depress=flipped)
        row.prop(context.scene.tool_settings, "use_keyframe_insert_auto", text="Auto Key", toggle=True)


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

        split = layout.split(factor=0.5, align=True)
        left = split.column(align=True)
        right = split.column(align=True)
        left.label(text="Before", icon="COLORSET_01_VEC")
        right.label(text="After", icon="COLORSET_03_VEC")
        for i in range(harmony_onion.COUNT):
            row = left.row(align=True)
            row.prop(s, "before_enabled", index=i, text=str(i + 1), toggle=True)
            sub = row.row(align=True)
            sub.active = s.before_enabled[i]
            sub.prop(s, "before_opacity", index=i, text="", slider=True)

            row = right.row(align=True)
            sub = row.row(align=True)
            sub.active = s.after_enabled[i]
            sub.prop(s, "after_opacity", index=i, text="", slider=True)
            row.prop(s, "after_enabled", index=i, text=str(i + 1), toggle=True)

        row = layout.row(align=True)
        row.prop(s, "line_width", text="Line Width")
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


class ANIM2D_PT_shift_trace(_Panel, bpy.types.Panel):
    bl_label = "Shift & Trace"
    bl_idname = "ANIM2D_PT_shift_trace"

    @classmethod
    def poll(cls, context):
        return _is_gp(context)

    def draw_header(self, context):
        self.layout.prop(context.scene.anim2d_shift_trace, "enabled", text="")

    def draw(self, context):
        from . import shift_trace

        layout = self.layout
        st = context.scene.anim2d_shift_trace
        layout.active = st.enabled

        if shift_trace.overlay_error:
            box = layout.box()
            box.alert = True
            box.label(text="Overlay failed (see console):", icon="ERROR")
            box.label(text=shift_trace.overlay_error[:60])

        col = layout.column(align=True)
        col.prop(st, "reference", expand=True)
        if st.reference == "CUSTOM":
            col.prop(st, "custom_frame")
        layout.prop(st, "layers", text="")

        row = layout.row(align=True)
        for mode, label, icon in (
            ("MOVE", "Move", "ORIENTATION_GLOBAL"),
            ("ROTATE", "Rotate", "DRIVER_ROTATIONAL_DIFFERENCE"),
            ("SCALE", "Scale", "FULLSCREEN_ENTER"),
        ):
            row.operator("anim2d.shift_trace_transform", text=label, icon=icon).mode = mode

        col = layout.column(align=True)
        col.prop(st, "offset", index=0, text="Offset X")
        col.prop(st, "offset", index=1, text="Offset Z")
        col.prop(st, "rotation")
        col.prop(st, "scale")

        row = layout.row(align=True)
        for icon, dx, dz in (
            ("TRIA_LEFT", -1, 0),
            ("TRIA_UP", 0, 1),
            ("TRIA_DOWN", 0, -1),
            ("TRIA_RIGHT", 1, 0),
        ):
            op = row.operator("anim2d.shift_trace_nudge", text="", icon=icon)
            op.dx = dx
            op.dz = dz
        row.operator("anim2d.shift_trace_reset", text="Reset", icon="LOOP_BACK")
        layout.prop(st, "nudge_step")
        layout.operator("anim2d.shift_trace_apply", icon="IMPORT")

        col = layout.column(align=True)
        col.prop(st, "color", text="")
        col.prop(st, "opacity")
        col.prop(st, "line_width")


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


class ANIM2D_PT_display(_Panel, bpy.types.Panel):
    bl_label = "Dope Sheet"
    bl_idname = "ANIM2D_PT_display"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator("anim2d.dopesheet_readable", icon="NLA")
        col.operator("anim2d.dopesheet_restore", icon="LOOP_BACK")


classes = (
    ANIM2D_PT_setup,
    ANIM2D_PT_timing,
    ANIM2D_PT_layers,
    ANIM2D_PT_harmony_onion,
    ANIM2D_PT_onion,
    ANIM2D_PT_shift_trace,
    ANIM2D_PT_gptools,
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
    # Onion skin
    ("anim2d.hd_toggle", "O", _CA, {}),
    ("anim2d.light_table", "L", _CA, {}),
    # Shift & Trace
    ("anim2d.shift_trace_toggle", "T", _CA, {}),
    ("anim2d.shift_trace_apply", "A", _CA, {}),
    ("anim2d.shift_trace_transform", "G", _CA, {"mode": "MOVE"}),
    ("anim2d.shift_trace_transform", "R", _CA, {"mode": "ROTATE"}),
    ("anim2d.shift_trace_transform", "S", _CA, {"mode": "SCALE"}),
    ("anim2d.shift_trace_nudge", "LEFT_ARROW", _AS, {"dx": -1, "dz": 0}),
    ("anim2d.shift_trace_nudge", "RIGHT_ARROW", _AS, {"dx": 1, "dz": 0}),
    ("anim2d.shift_trace_nudge", "UP_ARROW", _AS, {"dx": 0, "dz": 1}),
    ("anim2d.shift_trace_nudge", "DOWN_ARROW", _AS, {"dx": 0, "dz": -1}),
)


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
