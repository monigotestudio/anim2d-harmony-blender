# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration with the separate "Grease Pencil Tools" extension.

Grease Pencil Tools (by Samuel Bernou and contributors, GPL-3.0-or-later,
https://extensions.blender.org/add-ons/grease-pencil-tools/) is a different
extension. Nothing of its code is copied here. This module only:

  * finds it when it is installed and enabled;
  * moves its sidebar panel into this add-on's tab, using the "Category"
    preference that extension itself provides, and moves it back on request;
  * reads its keyboard shortcuts so the panel can show them.

Without Grease Pencil Tools installed, everything here stays inactive.
"""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

CATEGORY = "2D Anim"
DEFAULT_CATEGORY = "Grease Pencil"  # that extension's own default tab
SITE_URL = "https://extensions.blender.org/add-ons/grease-pencil-tools/"

_GPTOOLS_MODULES = {"grease_pencil_tools", "greasepencil_tools"}

# Tools shown in the panel: (label, operator idname)
SHORTCUT_TOOLS = (
    ("Box Deform", "view3d.gp_box_deform"),
    ("Rotate Canvas", "view3d.rotate_canvas"),
    ("Layer Navigator", "gpencil.viewport_layer_nav_osd"),
    ("Timeline Scrub", "animation.time_scrub"),
)

_timer_fn = None


# --------------------------------------------------------------------------
# Finding the other extension
# --------------------------------------------------------------------------


def find_gptools():
    """Module name of the enabled Grease Pencil Tools, or None."""
    addons = bpy.context.preferences.addons
    for key in addons.keys():
        if key.rsplit(".", 1)[-1] in _GPTOOLS_MODULES:
            return key
    return None


def gptools_prefs():
    """Its preferences, or None if it is missing or has no preferences."""
    key = find_gptools()
    if key is None:
        return None
    prefs = bpy.context.preferences.addons[key].preferences
    if prefs is None or not hasattr(prefs, "category"):
        return None
    return prefs


def has_operator(idname):
    """True if an operator is registered.

    hasattr(bpy.ops.x, "y") is always True (Blender only checks when the
    operator is called), so ask for its RNA definition instead.
    """
    module, _, name = idname.partition(".")
    try:
        getattr(getattr(bpy.ops, module), name).get_rna_type()
    except Exception:
        return False
    return True


def our_prefs():
    """This add-on's preferences, or None when not available."""
    try:
        return bpy.context.preferences.addons[__package__].preferences
    except KeyError:
        return None


# --------------------------------------------------------------------------
# Shortcuts
# --------------------------------------------------------------------------


def _key_text(kmi):
    parts = []
    if kmi.oskey:
        parts.append("OS")
    if kmi.ctrl:
        parts.append("Ctrl")
    if kmi.alt:
        parts.append("Alt")
    if kmi.shift:
        parts.append("Shift")
    item = kmi.bl_rna.properties["type"].enum_items.get(kmi.type)
    parts.append(item.name if item is not None else kmi.type)
    return "+".join(parts)


def shortcut_text(idname):
    """Shortcut currently bound to an operator ('' when there is none)."""
    wm = bpy.context.window_manager
    for kc in (wm.keyconfigs.user, wm.keyconfigs.active, wm.keyconfigs.addon):
        if kc is None:
            continue
        for km in kc.keymaps:
            for kmi in km.keymap_items:
                if kmi.idname == idname and kmi.active:
                    return _key_text(kmi)
    return ""


# --------------------------------------------------------------------------
# Placing its panel in our tab
# --------------------------------------------------------------------------


def place_panel(mine):
    """Show its panel in our tab. Returns False if it is not available."""
    gp = gptools_prefs()
    if gp is None:
        return False
    if gp.category != CATEGORY:
        if mine is not None:
            mine.prev_category = gp.category
        gp.category = CATEGORY  # its update callback re-registers the panel
    return True


def restore_panel(mine):
    """Put its panel back in the tab it had before."""
    gp = gptools_prefs()
    if gp is None:
        return False
    if gp.category == CATEGORY:
        previous = mine.prev_category if mine is not None else ""
        gp.category = previous if previous and previous != CATEGORY else DEFAULT_CATEGORY
    return True


def _on_auto_move(self, context):
    if self.auto_move:
        place_panel(self)
    else:
        restore_panel(self)


# --------------------------------------------------------------------------
# Save Rotation at start-up
# --------------------------------------------------------------------------
# Grease Pencil Tools' "Save Rotation" (operator view3d.rotate_canvas_set) keeps
# the scene camera's rotation_euler in the camera custom property
# "stored_rotation"; "Restore Rotation" (view3d.rotate_canvas_reset) puts it back.
# The operator only runs in camera view, so the same value is stored directly here.

STORED_PROP = "stored_rotation"


def store_camera_rotation(scene, overwrite=False):
    """Save the scene camera's rotation as GP Tools does. True if it was saved.

    By default an angle the user already saved is never replaced.
    """
    cam = getattr(scene, "camera", None)
    if cam is None:
        return False
    if STORED_PROP in cam and not overwrite:
        return False
    cam[STORED_PROP] = tuple(float(v) for v in cam.rotation_euler)
    try:
        cam.id_properties_ui(STORED_PROP).update(
            description="Rotation stored by Save Rotation", subtype="EULER"
        )
    except Exception:
        pass
    return True


def _auto_save_enabled():
    mine = our_prefs()
    return mine is None or getattr(mine, "auto_save_rotation", True)


def _auto_save_now():
    if not _auto_save_enabled():
        return None
    try:
        for scene in bpy.data.scenes:
            store_camera_rotation(scene)
    except Exception as exc:  # never get in the way of loading a file
        print("[2D Animation Tools] could not save the camera rotation:", exc)
    return None


@bpy.app.handlers.persistent
def _on_load_post(_dummy):
    if not bpy.app.background:
        bpy.app.timers.register(_auto_save_now, first_interval=0.5)


class Anim2DPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    auto_move: BoolProperty(
        name="Keep Grease Pencil Tools in the 2D Anim tab",
        description=(
            "Show the Grease Pencil Tools panel inside this add-on's tab "
            "(changes only that extension's Category preference)"
        ),
        default=True,
        update=_on_auto_move,
    )
    auto_save_rotation: BoolProperty(
        name="Save the camera rotation at start-up",
        description=(
            "When Blender starts or a file is opened, store the scene camera's rotation as "
            "Grease Pencil Tools' Save Rotation does, so Restore Rotation always has an angle "
            "to return to. An angle you saved yourself is never replaced"
        ),
        default=True,
    )
    prev_category: StringProperty(
        name="Previous Category",
        description="Tab the other extension's panel was in before it was moved",
        default="",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "auto_move")
        layout.prop(self, "auto_save_rotation")
        found = find_gptools()
        if found is None:
            layout.label(text="Grease Pencil Tools is not installed.", icon="INFO")
            op = layout.operator("wm.url_open", text="Get Grease Pencil Tools", icon="URL")
            op.url = SITE_URL
        else:
            layout.label(text="Grease Pencil Tools detected.", icon="CHECKMARK")


class ANIM2D_OT_gptools_place(bpy.types.Operator):
    """Move the Grease Pencil Tools panel into this tab, or back to its own"""

    bl_idname = "anim2d.gptools_place"
    bl_label = "Place Grease Pencil Tools Panel"

    mode: EnumProperty(
        name="Mode",
        items=(
            ("PLACE", "Here", "Show its panel in the 2D Anim tab"),
            ("RESTORE", "Back", "Return its panel to its own tab"),
        ),
        default="PLACE",
    )

    @classmethod
    def poll(cls, context):
        return gptools_prefs() is not None

    def execute(self, context):
        mine = our_prefs()
        place = self.mode == "PLACE"
        if mine is not None:
            mine.auto_move = place  # remember the choice across sessions
        # Both calls are idempotent, so it does not matter whether the
        # preference's update callback already did the move.
        (place_panel if place else restore_panel)(mine)
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
        return {"FINISHED"}


classes = (Anim2DPreferences, ANIM2D_OT_gptools_place)


# --------------------------------------------------------------------------
# Start-up and shut-down
# --------------------------------------------------------------------------


def schedule_placement():
    """Move its panel once it is up (it may load after this add-on)."""
    global _timer_fn
    if bpy.app.background:
        return
    state = {"tries": 0}

    def run():
        mine = our_prefs()
        if mine is not None and not mine.auto_move:
            return None
        if mine is not None and gptools_prefs() is not None:
            place_panel(mine)
            return None
        state["tries"] += 1
        return 1.0 if state["tries"] < 30 else None

    _timer_fn = run
    bpy.app.timers.register(run, first_interval=1.0)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)
    bpy.app.timers.register(_auto_save_now, first_interval=1.5)   # Blender's own start-up scene


def unregister_hooks():
    """Stop the start-up timer and give its panel back its own tab."""
    global _timer_fn
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    if _timer_fn is not None and bpy.app.timers.is_registered(_timer_fn):
        bpy.app.timers.unregister(_timer_fn)
    _timer_fn = None
    try:
        mine = our_prefs()
        gp = gptools_prefs()
        if gp is not None and gp.category == CATEGORY:
            restore_panel(mine)
    except Exception as exc:  # never block disabling this add-on
        print("[2D Animation Tools] could not restore Grease Pencil Tools tab:", exc)
