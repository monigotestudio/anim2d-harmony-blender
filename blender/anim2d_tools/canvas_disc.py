# SPDX-License-Identifier: GPL-3.0-or-later
"""Animation disc: a round paper disc with a peg bar drawn over the camera view.

While the canvas is rotated (Grease Pencil Tools' Rotate Canvas turns the
camera), the disc turns with the drawing, like the old animation desk disc
shown by Harmony, instead of just seeing the lines at an angle.

Pure viewport overlay (nothing is added to the scene or to renders).
Written from scratch for Blender 5.x.
"""

import math

import blf
import bpy
import gpu
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty
from gpu_extras.batch import batch_for_shader
from mathutils import Vector

_handle = None
_shader = None


# ---------------------------------------------------------------------------
# Pure geometry
# ---------------------------------------------------------------------------

def screen_angle(center, up_point):
    """Degrees, clockwise, between screen-up and the vector center -> up_point."""
    dx = up_point[0] - center[0]
    dy = up_point[1] - center[1]
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return 0.0
    return math.degrees(math.atan2(dx, dy))


def polar(center, radius, angle_deg):
    """Point at `angle_deg` (clockwise from screen-up) on a circle."""
    a = math.radians(angle_deg)
    return (center[0] + radius * math.sin(a), center[1] + radius * math.cos(a))


def ring_tris(center, r_in, r_out, steps=96):
    """Triangles filling the ring between two radii."""
    pts = []
    for i in range(steps):
        a0 = 360.0 * i / steps
        a1 = 360.0 * (i + 1) / steps
        p0, p1 = polar(center, r_in, a0), polar(center, r_in, a1)
        q0, q1 = polar(center, r_out, a0), polar(center, r_out, a1)
        pts += [p0, q0, q1, p0, q1, p1]
    return pts


def disc_tris(center, radius, steps=48):
    pts = []
    for i in range(steps):
        pts += [center, polar(center, radius, 360.0 * i / steps),
                polar(center, radius, 360.0 * (i + 1) / steps)]
    return pts


def circle_lines(center, radius, steps=96):
    pts = []
    for i in range(steps):
        pts += [polar(center, radius, 360.0 * i / steps),
                polar(center, radius, 360.0 * (i + 1) / steps)]
    return pts


def tick_lines(center, radius, angle_offset, step=15.0):
    """Radial ticks every `step` degrees, longer at 45 and 90 degree marks."""
    pts = []
    n = int(round(360.0 / step))
    for i in range(n):
        a = angle_offset + i * step
        deg = i * step
        if deg % 90 == 0:
            ln = 0.06
        elif deg % 45 == 0:
            ln = 0.045
        else:
            ln = 0.025
        pts += [polar(center, radius, a), polar(center, radius * (1.0 - ln), a)]
    return pts


def rect_tris(center, along, across, direction_deg):
    """Rectangle centered on `center`, `along` long on the radial direction."""
    a = math.radians(direction_deg)
    ux, uy = math.sin(a), math.cos(a)        # radial
    vx, vy = uy, -ux                         # tangent
    hx, hy = along * 0.5, across * 0.5
    c = center
    p = [
        (c[0] - ux * hx - vx * hy, c[1] - uy * hx - vy * hy),
        (c[0] + ux * hx - vx * hy, c[1] + uy * hx - vy * hy),
        (c[0] + ux * hx + vx * hy, c[1] + uy * hx + vy * hy),
        (c[0] - ux * hx + vx * hy, c[1] - uy * hx + vy * hy),
    ]
    return [p[0], p[1], p[2], p[0], p[2], p[3]]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

class DiscSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(
        name="Animation Disc", default=True,
        description="Show the animation disc over the camera view",
    )
    mode: EnumProperty(
        name="Show",
        items=[
            ("ROTATED", "When rotated", "Only while the canvas is rotated"),
            ("ALWAYS", "Always", "Always in camera view"),
        ],
        default="ROTATED",
    )
    dim: FloatProperty(
        name="Outside Dim", min=0.0, max=1.0, default=0.45,
        description="How dark the area outside the disc is",
    )
    scale: FloatProperty(
        name="Size", min=0.5, max=1.5, default=1.0,
        description="Disc radius relative to the camera frame corners",
    )
    show_angle: BoolProperty(name="Show Angle", default=True)


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def _get_shader():
    global _shader
    if _shader is None:
        try:
            _shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        except Exception:
            _shader = gpu.shader.from_builtin("2D_UNIFORM_COLOR")
    return _shader


def _draw_batch(kind, pts, color):
    if not pts:
        return
    shader = _get_shader()
    coords = [(p[0], p[1], 0.0) for p in pts]
    batch = batch_for_shader(shader, kind, {"pos": coords})
    shader.bind()
    shader.uniform_float("color", color)
    batch.draw(shader)


def _project(region, rv3d, co):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    return location_3d_to_region_2d(region, rv3d, co)


def _disc_geometry(context):
    """(center, radius, angle) in region pixels, or None."""
    region = context.region
    rv3d = context.region_data
    scene = context.scene
    cam = scene.camera
    if rv3d is None or cam is None or rv3d.view_perspective != "CAMERA":
        return None

    mw = cam.matrix_world
    frame = [mw @ v for v in cam.data.view_frame(scene=scene)]
    pts = [_project(region, rv3d, v) for v in frame]
    if any(p is None for p in pts):
        return None

    # Centre of the drawing: where the camera axis meets the canvas plane (Y = 0).
    origin = mw.translation
    forward = mw.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    if abs(forward.y) > 1e-6:
        t = -origin.y / forward.y
        centre3d = origin + forward * t if t > 0 else origin + forward * 10.0
    else:
        centre3d = origin + forward * 10.0

    c = _project(region, rv3d, centre3d)
    up = _project(region, rv3d, centre3d + Vector((0.0, 0.0, 1.0)))
    if c is None or up is None:
        return None
    c = (c.x, c.y)
    angle = screen_angle(c, (up.x, up.y))

    # Radius: half the diagonal of the camera frame on screen.
    mx = sum(p.x for p in pts) / 4.0
    my = sum(p.y for p in pts) / 4.0
    radius = max(math.hypot(p.x - mx, p.y - my) for p in pts)
    return c, radius, angle


BAR_OFFSET = 0.77     # bar centre distance from the disc centre (x radius)
BAR_HALF_LEN = 0.87   # half length of the bar (x radius); it overhangs the disc
BAR_THICK = 0.085


def _along(centre, radius, side_deg, offset, shift):
    """Point `offset` x radius out in direction `side_deg`, `shift` x radius sideways."""
    p = polar(centre, radius * offset, side_deg)
    a = math.radians(side_deg)
    return (p[0] + math.cos(a) * radius * shift, p[1] - math.sin(a) * radius * shift)


def _draw_peg_bar(centre, radius, side_deg):
    brass = (0.86, 0.66, 0.22, 1.0)
    white = (0.95, 0.95, 0.95, 0.95)
    mid = _along(centre, radius, side_deg, BAR_OFFSET, 0.0)
    # Dark bar with its ruler marks.
    _draw_batch("TRIS", rect_tris(mid, radius * BAR_THICK, radius * BAR_HALF_LEN * 2.0, side_deg),
                (0.04, 0.04, 0.05, 0.95))
    ticks = []
    for i in range(-8, 9):
        sh = i * 0.1
        ln = 0.03 if i % 5 == 0 else 0.018
        ticks += [_along(centre, radius, side_deg, BAR_OFFSET - BAR_THICK * 0.5, sh),
                  _along(centre, radius, side_deg, BAR_OFFSET - BAR_THICK * 0.5 + ln, sh)]
    _draw_batch("LINES", ticks, (0.8, 0.8, 0.85, 0.8))
    # Pegs: round at the centre and ends, slots at +-0.42.
    for sh in (0.0, -0.82, 0.82):
        _draw_batch("TRIS", disc_tris(_along(centre, radius, side_deg, BAR_OFFSET, sh), radius * 0.014), brass)
    for sh in (-0.42, 0.42):
        _draw_batch("TRIS", rect_tris(_along(centre, radius, side_deg, BAR_OFFSET, sh),
                                      radius * 0.02, radius * 0.045, side_deg), brass)
    # Hanging hole beyond the bar, near the rim.
    hole = _along(centre, radius, side_deg, 0.93, 0.0)
    _draw_batch("TRIS", disc_tris(hole, radius * 0.045), (0.04, 0.04, 0.05, 0.95))
    _draw_batch("TRIS", disc_tris(hole, radius * 0.028), white)


def _draw_callback():
    context = bpy.context
    scene = context.scene
    cfg = getattr(scene, "anim2d_disc", None)
    if cfg is None or not cfg.enabled:
        return
    geo = _disc_geometry(context)
    if geo is None:
        return
    centre, radius, angle = geo
    if cfg.mode == "ROTATED" and abs(((angle + 180.0) % 360.0) - 180.0) < 0.05:
        return
    radius *= cfg.scale

    region = context.region
    big = max(region.width, region.height) * 3.0

    gpu.state.blend_set("ALPHA")
    # Canvas "down" direction on screen.
    down = angle + 180.0
    try:
        # Dim everything outside the disc.
        if cfg.dim > 0.0:
            _draw_batch("TRIS", ring_tris(centre, radius, big), (0.08, 0.08, 0.1, cfg.dim))
        # Paper edge.
        gpu.state.line_width_set(3.0)
        _draw_batch("LINES", circle_lines(centre, radius), (0.15, 0.15, 0.18, 0.95))
        gpu.state.line_width_set(1.0)
        _draw_batch("LINES", tick_lines(centre, radius * 0.985, angle),
                    (0.85, 0.85, 0.9, 0.9))

        # Peg bars at the top and bottom of the drawing, like a real disc.
        for side in (angle, down):
            _draw_peg_bar(centre, radius, side)
    finally:
        gpu.state.line_width_set(1.0)
        gpu.state.blend_set("NONE")

    if cfg.show_angle:
        shown = ((angle + 180.0) % 360.0) - 180.0
        font = 0
        blf.size(font, 14.0)
        blf.color(font, 1.0, 1.0, 1.0, 0.95)
        label = "%.1f\u00b0" % shown
        w, _h = blf.dimensions(font, label)
        blf.position(font, centre[0] - w * 0.5, centre[1] + radius * 0.80, 0)
        blf.draw(font, label)


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

class ANIM2D_OT_disc_toggle(bpy.types.Operator):
    bl_idname = "anim2d.disc_toggle"
    bl_label = "Animation Disc"
    bl_description = "Show or hide the animation disc over the camera view"

    def execute(self, context):
        cfg = context.scene.anim2d_disc
        cfg.enabled = not cfg.enabled
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
        return {"FINISHED"}


def draw_panel(layout, context):
    cfg = context.scene.anim2d_disc
    layout.prop(cfg, "enabled", text="Show disc", toggle=True,
                icon="CHECKBOX_HLT" if cfg.enabled else "CHECKBOX_DEHLT")
    if cfg.enabled:
        layout.prop(cfg, "mode", text="")
        col = layout.column(align=True)
        col.prop(cfg, "dim", slider=True)
        col.prop(cfg, "scale", slider=True)
        layout.prop(cfg, "show_angle")


def register_props():
    global _handle
    bpy.types.Scene.anim2d_disc = PointerProperty(type=DiscSettings)
    if _handle is None and not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_callback, (), "WINDOW", "POST_PIXEL"
        )


def unregister_props():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    try:
        del bpy.types.Scene.anim2d_disc
    except AttributeError:
        pass


classes = (DiscSettings, ANIM2D_OT_disc_toggle)
