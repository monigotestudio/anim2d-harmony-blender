# SPDX-License-Identifier: GPL-3.0-or-later
"""Peg: keyable 2D transform on a Grease Pencil layer, like a Harmony peg.

Written from scratch for Blender 5.x (it contains no code from Blender SPA; the
idea comes from the "peg" system described in the SPA documentation).

It drives the layer's own transform (translation / rotation / scale), so the
result is the normal Blender animation: it shows in the dopesheet, the graph
editor and renders without this add-on.

Drawing plane: the GP object's local XZ plane (the default front-view
canvas). Position uses X and Z, rotation turns around Y, scale uses X and Z.

The pivot of each layer is stored in the object as the custom property
"anim2d_pegs" (JSON {layer name: [x, z]}). Rotating or scaling with the panel
keeps the pivot point fixed, so the drawing turns around it.
"""

import json
import math

import bpy
from bpy.props import FloatProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

PIVOT_PROP = "anim2d_pegs"
OWNER_PROP = "anim2d_peg_owner"
CHANNELS = ("translation", "rotation", "scale")


# ---------------------------------------------------------------------------
# Pure math (no bpy): easy to test.
# ---------------------------------------------------------------------------

def rs_apply(rot_y, sx, sz, p):
    """Apply scale then rotation (around Y) to the 2D point p=(x, z)."""
    x, z = p[0] * sx, p[1] * sz
    c, s = math.cos(rot_y), math.sin(rot_y)
    return (x * c + z * s, -x * s + z * c)


def pivot_world(trans_xz, rot_y, sx, sz, pivot):
    """Where the pivot point ends up once the layer transform is applied."""
    r = rs_apply(rot_y, sx, sz, pivot)
    return (trans_xz[0] + r[0], trans_xz[1] + r[1])


def translation_keeping_pivot(trans_xz, old_rot, old_sx, old_sz, new_rot, new_sx, new_sz, pivot):
    """New (x, z) translation so the pivot stays where it was on screen."""
    px, pz = pivot_world(trans_xz, old_rot, old_sx, old_sz, pivot)
    r = rs_apply(new_rot, new_sx, new_sz, pivot)
    return (px - r[0], pz - r[1])


# ---------------------------------------------------------------------------
# Pivot storage
# ---------------------------------------------------------------------------

def _read_pivots(obj):
    try:
        data = json.loads(obj.get(PIVOT_PROP, "{}"))
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def get_pivot(obj, layer):
    v = _read_pivots(obj).get(layer.name)
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return (float(v[0]), float(v[1]))
    return (0.0, 0.0)


def set_pivot_keep_look(obj, layer, pivot):
    """Store the pivot. The layer transform is not touched, so nothing moves."""
    data = _read_pivots(obj)
    data[layer.name] = [float(pivot[0]), float(pivot[1])]
    obj[PIVOT_PROP] = json.dumps(data)


# ---------------------------------------------------------------------------
# Context helpers
# ---------------------------------------------------------------------------

def _active_layer(context):
    obj = context.object
    if obj is not None and obj.type == "EMPTY" and obj.get(OWNER_PROP):
        # A peg is selected: work with the drawing object it belongs to.
        obj = context.scene.objects.get(obj.get(OWNER_PROP))
    if obj is None or obj.type != "GREASEPENCIL":
        return None, None
    return obj, obj.data.layers.active


def _set_transform(obj, layer, rot=None, scale=None, trans=None):
    """Change rotation/scale/translation, keeping the pivot fixed on screen."""
    pivot = get_pivot(obj, layer)
    t = (layer.translation[0], layer.translation[2])
    r0, s0 = layer.rotation[1], layer.scale
    new_rot = r0 if rot is None else rot
    new_sx = s0[0] if scale is None else scale[0]
    new_sz = s0[2] if scale is None else scale[1]
    if trans is not None:
        t_new = trans
    else:
        t_new = translation_keeping_pivot(t, r0, s0[0], s0[2], new_rot, new_sx, new_sz, pivot)
    tr = layer.translation
    layer.translation = (t_new[0], tr[1], t_new[1])
    if rot is not None:
        rv = layer.rotation
        layer.rotation = (rv[0], new_rot, rv[2])
    if scale is not None:
        sv = layer.scale
        layer.scale = (new_sx, sv[1], new_sz)


# ---------------------------------------------------------------------------
# Panel values (get/set on the scene, they read and write the active layer)
# ---------------------------------------------------------------------------

def _g(fn, default=0.0):
    def getter(self):
        try:
            obj, layer = _active_layer(bpy.context)
            if layer is None:
                return default
            return fn(obj, layer)
        except Exception:
            return default
    return getter


def _s(fn):
    def setter(self, value):
        obj, layer = _active_layer(bpy.context)
        if layer is not None:
            fn(obj, layer, value)
    return setter


def _set_x(obj, layer, v):
    _set_transform(obj, layer, trans=(v, layer.translation[2]))


def _set_z(obj, layer, v):
    _set_transform(obj, layer, trans=(layer.translation[0], v))


def _set_rot(obj, layer, v):
    _set_transform(obj, layer, rot=math.radians(v))


def _set_scale(obj, layer, v):
    _set_transform(obj, layer, scale=(v, v))


def _set_px(obj, layer, v):
    set_pivot_keep_look(obj, layer, (v, get_pivot(obj, layer)[1]))


def _set_pz(obj, layer, v):
    set_pivot_keep_look(obj, layer, (get_pivot(obj, layer)[0], v))


class PegSettings(PropertyGroup):
    pos_x: FloatProperty(name="X", unit="LENGTH", precision=4,
                         get=_g(lambda o, l: l.translation[0]), set=_s(_set_x))
    pos_z: FloatProperty(name="Z", unit="LENGTH", precision=4,
                         get=_g(lambda o, l: l.translation[2]), set=_s(_set_z))
    rot: FloatProperty(name="Rotation", subtype="ANGLE", unit="NONE", precision=2,
                       description="Degrees, around the pivot",
                       get=_g(lambda o, l: math.degrees(l.rotation[1])), set=_s(_set_rot))
    scale: FloatProperty(name="Scale", precision=3, min=0.0001,
                         description="Uniform scale around the pivot",
                         get=_g(lambda o, l: l.scale[0], 1.0), set=_s(_set_scale))
    pivot_x: FloatProperty(name="Pivot X", unit="LENGTH", precision=4,
                           get=_g(lambda o, l: get_pivot(o, l)[0]), set=_s(_set_px))
    pivot_z: FloatProperty(name="Pivot Z", unit="LENGTH", precision=4,
                           get=_g(lambda o, l: get_pivot(o, l)[1]), set=_s(_set_pz))


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _poll(context):
    obj, layer = _active_layer(context)
    return layer is not None


def _targets(context, all_selected):
    obj, _l = _active_layer(context)
    if not all_selected:
        return [obj.data.layers.active]
    layers = [l for l in obj.data.layers if getattr(l, "select", False)]
    return layers or [obj.data.layers.active]


def _data_path(layer, channel):
    return 'layers["%s"].%s' % (layer.name.replace('"', '\\"'), channel)


class ANIM2D_OT_peg_key(Operator):
    bl_idname = "anim2d.peg_key"
    bl_label = "Key peg"
    bl_description = "Insert a key for position, rotation and scale of the layer at this frame"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        obj, _l = _active_layer(context)
        frame = context.scene.frame_current
        n = 0
        for layer in _targets(context, True):
            for ch in CHANNELS:
                try:
                    obj.data.keyframe_insert(data_path=_data_path(layer, ch), frame=frame,
                                             group="Peg " + layer.name)
                    n += 1
                except Exception as exc:  # keep going, report at the end
                    self.report({"WARNING"}, "%s.%s: %s" % (layer.name, ch, exc))
        self.report({"INFO"}, "Peg keyed on frame %d" % frame)
        return {"FINISHED"} if n else {"CANCELLED"}


class ANIM2D_OT_peg_unkey(Operator):
    bl_idname = "anim2d.peg_unkey"
    bl_label = "Delete peg key"
    bl_description = "Delete the peg key at this frame"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        obj, _l = _active_layer(context)
        frame = context.scene.frame_current
        for layer in _targets(context, True):
            for ch in CHANNELS:
                try:
                    obj.data.keyframe_delete(data_path=_data_path(layer, ch), frame=frame)
                except Exception:
                    pass  # no key on that channel
        return {"FINISHED"}


class ANIM2D_OT_peg_reset(Operator):
    bl_idname = "anim2d.peg_reset"
    bl_label = "Reset peg"
    bl_description = "Return position, rotation and scale to neutral (does not key)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        for layer in _targets(context, True):
            layer.translation = (0.0, layer.translation[1], 0.0)
            layer.rotation = (layer.rotation[0], 0.0, layer.rotation[2])
            layer.scale = (1.0, layer.scale[1], 1.0)
        return {"FINISHED"}


class ANIM2D_OT_peg_pivot(Operator):
    bl_idname = "anim2d.peg_pivot"
    bl_label = "Set pivot"
    bl_description = "Place the pivot of the layer (the drawing does not move)"
    bl_options = {"REGISTER", "UNDO"}

    where: bpy.props.EnumProperty(items=(("CURSOR", "3D cursor", ""), ("ZERO", "Origin", "")),
                                  default="CURSOR")

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        obj, layer = _active_layer(context)
        if self.where == "CURSOR":
            # Cursor in object space, then undo the layer transform to get layer space.
            p = obj.matrix_world.inverted() @ context.scene.cursor.location
            t = (layer.translation[0], layer.translation[2])
            sx, sz, rot = layer.scale[0], layer.scale[2], layer.rotation[1]
            x, z = p.x - t[0], p.z - t[1]
            c, s = math.cos(-rot), math.sin(-rot)
            x, z = x * c + z * s, -x * s + z * c
            pivot = (x / sx if sx else 0.0, z / sz if sz else 0.0)
        else:
            pivot = (0.0, 0.0)
        set_pivot_keep_look(obj, layer, pivot)
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# Peg objects (Empties) with hierarchy
#
# A peg is an Empty placed at the origin of the GP object. A layer is linked to
# a peg through its own parent field, and a peg can be the child of another peg,
# so transforms pass down (as in Harmony and in the SPA add-on). Select the peg
# and use G / R / S (or the gizmo), then key it with the Key button or I.
# ---------------------------------------------------------------------------

def would_cycle(child, new_parent, parent_of):
    """True if making new_parent the parent of child creates a loop."""
    seen = set()
    node = new_parent
    while node is not None and node not in seen:
        if node == child:
            return True
        seen.add(node)
        node = parent_of.get(node)
    return False


def tree_order(names, parent_of):
    """[(name, depth)] with every parent before its children."""
    names = list(names)
    children = {}
    roots = []
    for n in names:
        p = parent_of.get(n)
        if p in names:
            children.setdefault(p, []).append(n)
        else:
            roots.append(n)
    out = []

    def walk(n, d, seen):
        if n in seen:
            return
        seen.add(n)
        out.append((n, d))
        for c in sorted(children.get(n, [])):
            walk(c, d + 1, seen)

    seen = set()
    for r in sorted(roots):
        walk(r, 0, seen)
    return out


def pegs_of(context, gp_obj):
    return [o for o in context.scene.objects
            if o.type == "EMPTY" and o.get(OWNER_PROP) == gp_obj.name]


def peg_tree(context, gp_obj):
    pegs = {o.name: o for o in pegs_of(context, gp_obj)}
    parent_of = {n: (o.parent.name if o.parent else None) for n, o in pegs.items()}
    return [(pegs[n], d) for n, d in tree_order(pegs, parent_of)]


def _peg_object(context, name):
    o = context.scene.objects.get(name)
    return o if o is not None and o.get(OWNER_PROP) else None


class ANIM2D_OT_peg_add(Operator):
    bl_idname = "anim2d.peg_add"
    bl_label = "Add peg"
    bl_description = "Create a peg (Empty) at the object origin; it becomes a child of the active peg if one is selected"
    bl_options = {"REGISTER", "UNDO"}

    name: bpy.props.StringProperty(name="Name", default="Peg")
    link_layer: bpy.props.BoolProperty(name="Link active layer", default=True)

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        gp, layer = _active_layer(context)
        empty = bpy.data.objects.new(self.name or "Peg", None)
        empty.empty_display_type = "ARROWS"
        empty.empty_display_size = 0.3
        empty[OWNER_PROP] = gp.name
        for coll in (gp.users_collection or (context.scene.collection,)):
            coll.objects.link(empty)
        empty.matrix_world = gp.matrix_world.copy()
        # Under the selected peg, if any (keeps the look: parent inverse).
        sel = context.view_layer.objects.active
        if sel is not None and sel.get(OWNER_PROP) == gp.name and sel is not empty:
            empty.parent = sel
            empty.matrix_parent_inverse = sel.matrix_world.inverted()
        if self.link_layer and layer is not None:
            layer.parent = empty
        self.report({"INFO"}, "Peg '%s' created" % empty.name)
        return {"FINISHED"}


class ANIM2D_OT_peg_link(Operator):
    bl_idname = "anim2d.peg_link"
    bl_label = "Link layer to peg"
    bl_description = "Link the active layer to this peg (click again on the same peg to unlink)"
    bl_options = {"REGISTER", "UNDO"}

    peg: bpy.props.StringProperty()

    @classmethod
    def poll(cls, context):
        return _poll(context)

    def execute(self, context):
        gp, layer = _active_layer(context)
        peg = _peg_object(context, self.peg)
        if peg is None:
            return {"CANCELLED"}
        layer.parent = None if layer.parent == peg else peg
        return {"FINISHED"}


class ANIM2D_OT_peg_select(Operator):
    bl_idname = "anim2d.peg_select"
    bl_label = "Select peg"
    bl_description = "Make this peg the active object to move, rotate and scale it (the drawing object stays in the list)"
    bl_options = {"REGISTER", "UNDO"}

    peg: bpy.props.StringProperty()

    def execute(self, context):
        peg = _peg_object(context, self.peg)
        if peg is None:
            return {"CANCELLED"}
        for o in context.selected_objects:
            o.select_set(False)
        peg.select_set(True)
        context.view_layer.objects.active = peg
        return {"FINISHED"}


class ANIM2D_OT_peg_key_peg(Operator):
    bl_idname = "anim2d.peg_key_peg"
    bl_label = "Key peg"
    bl_description = "Key position, rotation and scale of this peg at the current frame"
    bl_options = {"REGISTER", "UNDO"}

    peg: bpy.props.StringProperty()
    delete: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        peg = _peg_object(context, self.peg)
        if peg is None:
            return {"CANCELLED"}
        frame = context.scene.frame_current
        for path in ("location", "rotation_euler", "scale"):
            try:
                if self.delete:
                    peg.keyframe_delete(path, frame=frame)
                else:
                    peg.keyframe_insert(path, frame=frame, group="Peg")
            except Exception:
                pass
        return {"FINISHED"}


def _parent_items(self, context):
    gp, _ = _active_layer(context)
    items = [("NONE", "(no parent)", "")]
    if gp is not None:
        items += [(o.name, o.name, "") for o in pegs_of(context, gp)]
    return items


class ANIM2D_OT_peg_parent(Operator):
    bl_idname = "anim2d.peg_parent"
    bl_label = "Set peg parent"
    bl_description = "Choose the parent of this peg"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "parent"

    peg: bpy.props.StringProperty()
    parent: bpy.props.EnumProperty(items=_parent_items, name="Parent")

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        peg = _peg_object(context, self.peg)
        if peg is None:
            return {"CANCELLED"}
        if self.parent == "NONE":
            world = peg.matrix_world.copy()
            peg.parent = None
            peg.matrix_world = world
            return {"FINISHED"}
        new = _peg_object(context, self.parent)
        if new is None:
            return {"CANCELLED"}
        gp, _ = _active_layer(context)
        pegs = {o.name: (o.parent.name if o.parent else None) for o in pegs_of(context, gp)}
        if would_cycle(peg.name, new.name, pegs):
            self.report({"ERROR"}, "A peg cannot hang from itself or from its children")
            return {"CANCELLED"}
        world = peg.matrix_world.copy()
        peg.parent = new
        peg.matrix_parent_inverse = new.matrix_world.inverted()
        peg.matrix_world = world
        return {"FINISHED"}


class ANIM2D_OT_peg_remove(Operator):
    bl_idname = "anim2d.peg_remove"
    bl_label = "Remove peg"
    bl_description = "Delete the peg; its layers and child pegs are released"
    bl_options = {"REGISTER", "UNDO"}

    peg: bpy.props.StringProperty()

    def execute(self, context):
        peg = _peg_object(context, self.peg)
        gp, _ = _active_layer(context)
        if peg is None or gp is None:
            return {"CANCELLED"}
        for layer in gp.data.layers:
            if layer.parent == peg:
                layer.parent = None
        for child in list(peg.children):
            world = child.matrix_world.copy()
            child.parent = peg.parent
            child.matrix_world = world
        bpy.data.objects.remove(peg, do_unlink=True)
        return {"FINISHED"}


class ANIM2D_OT_peg_toggle_visible(Operator):
    bl_idname = "anim2d.peg_toggle_visible"
    bl_label = "Show / hide peg symbol"
    bl_options = {"REGISTER", "UNDO"}

    peg: bpy.props.StringProperty()

    def execute(self, context):
        peg = _peg_object(context, self.peg)
        if peg is None:
            return {"CANCELLED"}
        peg.hide_viewport = not peg.hide_viewport
        return {"FINISHED"}


classes = (PegSettings, ANIM2D_OT_peg_key, ANIM2D_OT_peg_unkey,
           ANIM2D_OT_peg_reset, ANIM2D_OT_peg_pivot,
           ANIM2D_OT_peg_add, ANIM2D_OT_peg_link, ANIM2D_OT_peg_select,
           ANIM2D_OT_peg_key_peg, ANIM2D_OT_peg_parent, ANIM2D_OT_peg_remove,
           ANIM2D_OT_peg_toggle_visible)


def register_props():
    bpy.types.Scene.anim2d_peg = PointerProperty(type=PegSettings)


def unregister_props():
    try:
        del bpy.types.Scene.anim2d_peg
    except AttributeError:
        pass
