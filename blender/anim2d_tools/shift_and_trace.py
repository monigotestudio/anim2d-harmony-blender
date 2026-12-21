# SPDX-License-Identifier: GPL-3.0-or-later
#
# Shift & Trace para Grease Pencil  -  version 5.2.10 (Blender 5.2 LTS)
# Incorporado tal cual en este add-on a partir de la extension "Grease Pencil
# Shift & Trace" 5.2.10 (GPL-3.0-or-later). Cambios: sus paneles viven en la
# pestana "2D Anim", se quita su clase de preferencias (este add-on tiene la suya)
# y el registro se hace desde __init__.py (register_props / unregister_props).
# ------------------------------------------------------------------
# Onion skin propio (anterior / siguiente) que se puede mover (X, Z),
# rotar (eje Y) y escalar en tiempo real con una caja de transformacion.
#
# Novedades de esta version respecto a la de Blender 4.5:
#  - Se instala como extension (.zip) de Blender 5.2.
#  - Rellenos de Blender 5.1/5.2: se leen del atributo fill_id (grupos de
#    relleno con agujeros) en lugar del material.
#  - Curvas Bezier, Catmull-Rom y NURBS del nuevo pincel de 5.2 (antes se
#    dibujaban como poligonos con los puntos de control).
#  - Fotogramas "fin" (sin dibujo) ignorados; capas dentro de grupos.
#  - Modo DIBUJAR / TRANSFORMAR: con la caja abierta se puede seguir dibujando.
#  - Atajos configurables en Preferencias, copiar al otro dibujo, aviso y
#    boton de vista frontal.
#  - Los shaders ya no se guardan entre redibujados (evita un cierre
#    inesperado corregido en 5.2.4).

import math
import traceback
from bisect import bisect_left, bisect_right

import bpy
import gpu
import numpy as np
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

from . import gptools_bridge as bridge
from .harmony_onion import type_group

# ---------------------------------------------------------------------------
# Estado global
# ---------------------------------------------------------------------------

_draw_handle = None
_gizmo_handle = None
_cache = {}              # (obj, capa, fotograma) -> datos numpy del dibujo
_batch_cache = {}        # slot -> (clave, batch GPU)
_keys_cache = {}         # (obj, capa) -> (claves, vacios, no_vacios)
_dirty_geo = False
_saved_native = {}       # puntero del espacio 3D -> estado original del onion nativo
_printed = set()
_disable_pending = False
_draw_log = []          # que paso en el ultimo dibujado (para el diagnostico)
_op = None               # operador modal activo (solo puede haber uno)

_EMPTY = "EMPTY"
GP_TYPES = {'GREASEPENCIL'}
BUSY_MODES = {'PAINT_GREASE_PENCIL', 'SCULPT_GREASE_PENCIL',
              'VERTEX_GREASE_PENCIL', 'WEIGHT_GREASE_PENCIL',
              'EDIT_GREASE_PENCIL'}

# Tipos de curva de Blender (CurveType)
CT_CATMULL, CT_POLY, CT_BEZIER, CT_NURBS = 0, 1, 2, 3
NEW_FILL = tuple(bpy.app.version) >= (5, 1, 0)

HANDLE_PX = 6.5
HIT_PX = 12.0
ROT_MIN, ROT_MAX = 12.0, 38.0


def log_once(tag):
    msg = traceback.format_exc()
    if msg not in _printed:
        _printed.add(msg)
        print(f"[Shift&Trace] {tag}\n{msg}")


# Los shaders se piden en cada dibujado, nunca se guardan.
def shader_tris():
    return gpu.shader.from_builtin('SMOOTH_COLOR')


def shader_flat():
    return gpu.shader.from_builtin('UNIFORM_COLOR')


def shader_poly():
    return gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')


def clear_geometry():
    _cache.clear()
    _batch_cache.clear()


def clear_cache():
    clear_geometry()
    _keys_cache.clear()


def tag_redraw_all():
    try:
        wm = bpy.context.window_manager
    except Exception:
        return
    if not wm:
        return
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _update_redraw(self, context):
    tag_redraw_all()


def view_forward(rv3d):
    """Direccion hacia la que mira la vista (tambien en vista de camara)."""
    return rv3d.view_matrix.inverted().to_3x3() @ Vector((0.0, 0.0, -1.0))


# ---------------------------------------------------------------------------
# Lectura de Grease Pencil
# ---------------------------------------------------------------------------

def get_gp_object(context=None):
    context = context or bpy.context
    obj = getattr(context, "object", None)
    if obj is None:
        vl = getattr(context, "view_layer", None)
        obj = vl.objects.active if vl else None
    if obj is not None and obj.type in GP_TYPES:
        return obj
    return None


def layer_is_visible(layer, strict=True):
    if getattr(layer, "hide", False):
        return False
    if not strict:
        return True
    if hasattr(layer, "use_onion_skinning") and not layer.use_onion_skinning:
        return False
    grp = getattr(layer, "parent_group", None)
    depth = 0
    while grp is not None and depth < 32:
        if getattr(grp, "hide", False):
            return False
        grp = getattr(grp, "parent_group", None)
        depth += 1
    return True


def layer_keys(obj, layer):
    """(todas las claves, claves vacias, claves con dibujo), cacheado.
    Un fotograma sin dibujo es un "fin" de pausa: no se muestra."""
    k = (obj.name, layer.name)
    try:
        nframes = len(layer.frames)
    except Exception:
        nframes = -1
    v = _keys_cache.get(k)
    if v is None or v[3] != nframes:
        keys, empties = [], set()
        for f in layer.frames:
            fn = f.frame_number
            keys.append(fn)
            try:
                if f.drawing is None:
                    empties.add(fn)
            except Exception:
                pass
        keys.sort()
        if len(empties) == len(keys):      # proteccion: nunca "todo vacio"
            empties = set()
        v = (keys, empties, [x for x in keys if x not in empties], nframes)
        _keys_cache[k] = v
    return v


def kinds_allowed(st):
    """Grupos de dibujo que se pueden elegir como referencia: 'K', 'B', 'I'."""
    out = set()
    if st.kind_key:
        out.add('K')
    if st.kind_breakdown:
        out.add('B')
    if st.kind_inbetween:
        out.add('I')
    return out


def filter_kinds(layer, ne, allowed):
    """Claves con dibujo (``ne``) de la capa cuyo tipo esta permitido.
    Blender no tiene tipo "intercalado": I = todo lo que no es clave ni breakdown."""
    if len(allowed) == 3:
        return ne
    keep = set(ne)
    out = []
    for f in layer.frames:
        fn = f.frame_number
        if fn in keep and type_group(f.keyframe_type) in allowed:
            out.append(fn)
    out.sort()
    return out


def _read_attr(drawing, name, prop, ncomp=1, dtypes=(np.float32,)):
    """Lee un atributo completo de golpe. Devuelve None si no existe."""
    try:
        attr = drawing.attributes.get(name)
        if attr is None:
            return None
        n = len(attr.data)
        for dt in dtypes:
            try:
                buf = np.empty(n * ncomp, dtype=dt)
                attr.data.foreach_get(prop, buf)
                return buf.reshape(n, ncomp) if ncomp > 1 else buf
            except Exception:
                continue
    except Exception:
        pass
    return None


def _curve_offsets(drawing, npts):
    """Indices donde empieza cada trazo (longitud = trazos + 1)."""
    try:
        offs = np.array(list(drawing.curve_offsets), dtype=np.int64)
        if len(offs) >= 2 and offs[0] == 0 and offs[-1] == npts:
            return offs
    except Exception:
        pass
    try:
        lens = [len(s.points) for s in drawing.strokes]
        offs = np.zeros(len(lens) + 1, dtype=np.int64)
        offs[1:] = np.cumsum(lens)
        if offs[-1] == npts:
            return offs
    except Exception:
        pass
    return None


def _material_data(obj, index, cache):
    """(color trazo, color relleno o None, muestra trazo)"""
    if index in cache:
        return cache[index]
    res = (np.array((0.0, 0.0, 0.0, 1.0), np.float32), None, True)
    try:
        gpm = obj.data.materials[index].grease_pencil
        stroke_col = np.array(gpm.color, dtype=np.float32)
        fill = None
        if hasattr(gpm, "fill_color"):
            fill = np.array(gpm.fill_color, dtype=np.float32)
        legacy_fill = bool(getattr(gpm, "show_fill", False))
        res = (stroke_col, fill, bool(getattr(gpm, "show_stroke", True)), legacy_fill)
    except Exception:
        res = (res[0], res[1], res[2], False)
    cache[index] = res
    return res


# -- curvas: Bezier, Catmull-Rom y NURBS -------------------------------------

def _lerp_idx(arr, idx):
    """Interpola un atributo por punto (n,) o (n,k) en indices fraccionarios."""
    n = len(arr)
    i0 = np.clip(np.floor(idx).astype(np.int64), 0, n - 1)
    i1 = np.clip(i0 + 1, 0, n - 1)
    t = (idx - i0).astype(np.float32)
    if arr.ndim > 1:
        t = t[:, None]
    return arr[i0] * (1.0 - t) + arr[i1] * t


def _eval_bezier(p, hl, hr, cyclic, res):
    n = len(p)
    segs = n if cyclic else n - 1
    i = np.arange(segs)
    j = (i + 1) % n
    t = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    tt = t[None, :, None]
    mt = 1.0 - tt
    p0, p1 = p[i][:, None, :], hr[i][:, None, :]
    p2, p3 = hl[j][:, None, :], p[j][:, None, :]
    pts = (mt ** 3) * p0 + 3 * (mt ** 2) * tt * p1 + 3 * mt * (tt ** 2) * p2 + (tt ** 3) * p3
    idx = (i[:, None] + t[None, :]).reshape(-1)
    pts = pts.reshape(-1, 3)
    if not cyclic:
        pts = np.vstack([pts, p[-1:]])
        idx = np.concatenate([idx, [n - 1.0]])
    return pts.astype(np.float32), idx.astype(np.float32)


def _eval_catmull(p, cyclic, res):
    n = len(p)
    segs = n if cyclic else n - 1
    i = np.arange(segs)
    if cyclic:
        a, b, c, d = (i - 1) % n, i, (i + 1) % n, (i + 2) % n
    else:
        a, b, c, d = np.clip(i - 1, 0, n - 1), i, i + 1, np.clip(i + 2, 0, n - 1)
    t = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    tt = t[None, :, None]
    P0, P1, P2, P3 = (p[a][:, None, :], p[b][:, None, :],
                      p[c][:, None, :], p[d][:, None, :])
    pts = 0.5 * ((2 * P1) + (-P0 + P2) * tt
                 + (2 * P0 - 5 * P1 + 4 * P2 - P3) * tt ** 2
                 + (-P0 + 3 * P1 - 3 * P2 + P3) * tt ** 3)
    idx = (i[:, None] + t[None, :]).reshape(-1)
    pts = pts.reshape(-1, 3)
    if not cyclic:
        pts = np.vstack([pts, p[-1:]])
        idx = np.concatenate([idx, [n - 1.0]])
    return pts.astype(np.float32), idx.astype(np.float32)


def _eval_nurbs(p, w, order, samples):
    """NURBS con nudos abrazados a los extremos (aproximacion razonable)."""
    n = len(p)
    k = min(max(int(order), 2), n)
    knots = np.concatenate([np.zeros(k), np.arange(1, n - k + 1), np.full(k, n - k + 1)])
    knots = knots.astype(np.float64)
    top = knots[-1]
    u = np.linspace(0.0, top, samples)
    u[-1] = top - 1e-9
    nk = len(knots)
    N = np.zeros((samples, nk - 1))
    for i in range(nk - 1):
        N[:, i] = ((u >= knots[i]) & (u < knots[i + 1])).astype(np.float64)
    for d in range(1, k):
        M = np.zeros((samples, nk - 1 - d))
        for i in range(nk - 1 - d):
            a = knots[i + d] - knots[i]
            b = knots[i + d + 1] - knots[i + 1]
            term = np.zeros(samples)
            if a > 0:
                term += (u - knots[i]) / a * N[:, i]
            if b > 0:
                term += (knots[i + d + 1] - u) / b * N[:, i + 1]
            M[:, i] = term
        N = M
    N = N[:, :n] * w[None, :n]
    s = N.sum(axis=1, keepdims=True)
    s[s < 1e-12] = 1.0
    pts = (N / s) @ p
    idx = u / top * (n - 1)
    return pts.astype(np.float32), idx.astype(np.float32)


def _evaluate_curve(ctype, p, hl, hr, w, order, res, cyclic):
    """Devuelve (puntos evaluados, indice fraccionario de cada uno)."""
    n = len(p)
    res = int(min(max(res, 2), 24))
    try:
        if ctype == CT_BEZIER and hl is not None and hr is not None and n >= 2:
            return _eval_bezier(p, hl, hr, cyclic, res)
        if ctype == CT_CATMULL and n >= 3:
            return _eval_catmull(p, cyclic, res)
        if ctype == CT_NURBS and n >= 3:
            ww = w if w is not None else np.ones(n, np.float32)
            return _eval_nurbs(p, ww, order, res * (n - 1) + 1)
    except Exception:
        log_once("evaluar curva")
    return p, np.arange(n, dtype=np.float32)


# -- triangulacion de rellenos -------------------------------------------------

def _tessellate_group(polys):
    """Triangula varios contornos juntos (con agujeros, regla par-impar).
    Devuelve (vertices concatenados, triangulos) o None."""
    if not polys:
        return None
    allp = np.concatenate(polys, axis=0)
    extent = allp.max(axis=0) - allp.min(axis=0)
    drop = int(np.argmin(extent))
    axes = [a for a in (0, 1, 2) if a != drop]
    try:
        lines = [[Vector((float(q[axes[0]]), float(q[axes[1]]), 0.0)) for q in poly]
                 for poly in polys if len(poly) >= 3]
        if not lines:
            return None
        tris = tessellate_polygon(lines)
        if not tris:
            return None
        kept = np.concatenate([poly for poly in polys if len(poly) >= 3], axis=0)
        return kept, np.array(tris, dtype=np.int32)
    except Exception:
        log_once("triangular relleno")
        return None


def build_drawing(obj, layer_name, frame_number):
    """Trazos y rellenos de un dibujo en espacio de objeto. Solo se guardan
    datos numpy, nunca referencias a objetos de Blender."""
    key = (obj.name, layer_name, frame_number)
    cached = _cache.get(key)
    if cached is not None:
        return None if isinstance(cached, str) else cached

    layer = next((l for l in obj.data.layers if l.name == layer_name), None)
    if layer is None:
        return None
    frame = next((f for f in layer.frames if f.frame_number == frame_number), None)
    drawing = getattr(frame, "drawing", None) if frame is not None else None
    if drawing is None:
        _cache[key] = _EMPTY
        return None

    pos = _read_attr(drawing, "position", "vector", 3)
    if pos is None or len(pos) == 0:
        _cache[key] = _EMPTY
        return None
    npts = len(pos)
    offs = _curve_offsets(drawing, npts)
    if offs is None:
        _cache[key] = _EMPTY
        return None
    ncur = len(offs) - 1

    radius = _read_attr(drawing, "radius", "value")
    if radius is None:
        radius = np.full(npts, 0.01, np.float32)
    opacity = _read_attr(drawing, "opacity", "value")
    if opacity is None:
        opacity = np.ones(npts, np.float32)
    vcol = _read_attr(drawing, "vertex_color", "color", 4)
    hl_all = _read_attr(drawing, "handle_left", "vector", 3)
    hr_all = _read_attr(drawing, "handle_right", "vector", 3)
    w_all = _read_attr(drawing, "nurbs_weight", "value")

    i32 = (np.int32, np.float32)
    cyclic_a = _read_attr(drawing, "cyclic", "value", 1, (np.bool_, np.int32, np.float32))
    mat_a = _read_attr(drawing, "material_index", "value", 1, i32)
    ctype_a = _read_attr(drawing, "curve_type", "value", 1, i32)
    res_a = _read_attr(drawing, "resolution", "value", 1, i32)
    order_a = _read_attr(drawing, "nurbs_order", "value", 1, i32)
    fill_id_a = _read_attr(drawing, "fill_id", "value", 1, i32)
    hide_a = _read_attr(drawing, "hide_stroke", "value", 1, (np.bool_, np.int32, np.float32))
    fcol_a = _read_attr(drawing, "fill_color", "color", 4)
    fop_a = _read_attr(drawing, "fill_opacity", "value")

    lm = getattr(layer, "matrix_local", None)
    if lm is not None:
        m = np.array(lm, dtype=np.float32)
        pos = pos @ m[:3, :3].T + m[:3, 3]
        if hl_all is not None:
            hl_all = hl_all @ m[:3, :3].T + m[:3, 3]
        if hr_all is not None:
            hr_all = hr_all @ m[:3, :3].T + m[:3, 3]
        radius = radius * float(np.mean(np.linalg.norm(m[:3, :3], axis=0)))

    layer_opacity = float(getattr(layer, "opacity", 1.0))
    mat_cache = {}
    strokes = []
    n_hidden_attr = n_mat_off = 0
    groups = {}          # fill_id -> {"polys": [...], "color": rgba}

    for ci in range(ncur):
        a, b = int(offs[ci]), int(offs[ci + 1])
        n = b - a
        if n < 2:
            continue
        cyc = bool(cyclic_a[ci]) if cyclic_a is not None else False
        mi = int(mat_a[ci]) if mat_a is not None else 0
        ctype = int(ctype_a[ci]) if ctype_a is not None else CT_CATMULL
        res = int(res_a[ci]) if res_a is not None else 8
        order = int(order_a[ci]) if order_a is not None else 4
        mat = _material_data(obj, mi, mat_cache)
        mat_col, mat_fill, show_stroke, legacy_fill = mat

        p = pos[a:b]
        r = radius[a:b]
        col = np.tile(mat_col, (n, 1)).astype(np.float32)
        if vcol is not None:
            vc = vcol[a:b]
            va = vc[:, 3:4]
            col[:, :3] = col[:, :3] * (1.0 - va) + vc[:, :3] * va
        col[:, 3] = col[:, 3] * opacity[a:b] * layer_opacity

        pe, idx = _evaluate_curve(
            ctype, p,
            hl_all[a:b] if hl_all is not None else None,
            hr_all[a:b] if hr_all is not None else None,
            w_all[a:b] if w_all is not None else None,
            order, res, cyc)
        if len(pe) != n:
            r = _lerp_idx(r, idx)
            col = _lerp_idx(col, idx)
        if len(pe) < 2:
            continue

        # Relleno
        if NEW_FILL:
            fid = int(fill_id_a[ci]) if fill_id_a is not None else 0
        else:
            fid = -(ci + 1) if legacy_fill else 0
        if fid != 0 and len(pe) >= 3:
            g = groups.get(fid)
            if g is None:
                fc = (mat_fill if mat_fill is not None else mat_col).copy()
                if fcol_a is not None:
                    sfc = fcol_a[ci]
                    if sfc[3] > 0.0:
                        fc[:3] = fc[:3] * (1.0 - sfc[3]) + sfc[:3] * sfc[3]
                fo = float(fop_a[ci]) if fop_a is not None else 1.0
                fc[3] = fc[3] * fo * layer_opacity
                g = {"polys": [], "color": fc}
                groups[fid] = g
            g["polys"].append(np.ascontiguousarray(pe, dtype=np.float32))

        hidden = bool(hide_a[ci]) if hide_a is not None else False
        n_hidden_attr += int(hidden)
        n_mat_off += int(not show_stroke)
        # Desde Blender 5.1 la visibilidad del trazo es por curva (hide_stroke);
        # el interruptor del material ya no manda y puede venir apagado.
        visible = (not hidden) and (True if NEW_FILL else bool(show_stroke))
        strokes.append({
            "pos": np.ascontiguousarray(pe, dtype=np.float32),
            "radius": np.ascontiguousarray(r, dtype=np.float32),
            "color": np.ascontiguousarray(col, dtype=np.float32),
            "cyclic": cyc,
            "show_stroke": visible,
        })

    fills = []
    for g in groups.values():
        if g["color"][3] <= 0.001:
            continue
        res_t = _tessellate_group(g["polys"])
        if res_t is None:
            continue
        verts, tris = res_t
        fills.append({"pos": verts, "tris": tris, "color": g["color"]})

    if not strokes and not fills:
        _cache[key] = _EMPTY
        return None
    data = {"strokes": strokes, "fills": fills,
            "stats": {"hidden_attr": n_hidden_attr, "mat_off": n_mat_off}}
    _cache[key] = data
    return data


# ---------------------------------------------------------------------------
# Onion: solo anterior y siguiente
# ---------------------------------------------------------------------------

def collect_onion(context, obj):
    res = _collect_onion(context, obj, True)
    if not res:       # por si algun filtro de capa lo dejara todo vacio
        res = _collect_onion(context, obj, False)
    return res


def _collect_onion(context, obj, strict):
    """Hasta dos entradas: {'slot': 'PREV'|'NEXT', 'frame': int,
    'entries': [(nombre_capa, fotograma_clave)]}.
    El dibujo que se ve ahora en pantalla nunca cuenta como anterior y los
    fotogramas "fin" (sin dibujo) se ignoran."""
    if obj is None or obj.type not in GP_TYPES:
        return []
    st = context.scene.shift_trace
    cur = context.scene.frame_current
    need_all = st.prev_exact > 0 or st.next_exact > 0
    allowed = kinds_allowed(st)

    per_layer = []
    prev_set, next_set, all_ne = set(), set(), set()
    for layer in obj.data.layers:
        if not layer_is_visible(layer, strict):
            continue
        keys, empties, ne = layer_keys(obj, layer)[:3]
        i = bisect_right(keys, cur)
        active = keys[i - 1] if i > 0 else None
        per_layer.append((layer.name, keys, empties, active))
        if need_all:
            all_ne.update(ne)           # fotograma elegido a mano: sin filtro de tipo
        ne = filter_kinds(layer, ne, allowed)

        # candidatos: solo los que pueden llegar a elegirse (N hacia cada lado)
        a = bisect_left(ne, cur)                 # claves con dibujo < actual
        for k in ne[max(0, a - st.prev_steps - 1):a]:
            if k != active:                      # lo que ya se ve ahora no cuenta
                prev_set.add(k)
        b = bisect_right(ne, cur)                # claves con dibujo > actual
        next_set.update(ne[b:b + st.next_steps])

    def pick(slot):
        exact = st.prev_exact if slot == 'PREV' else st.next_exact
        steps = st.prev_steps if slot == 'PREV' else st.next_steps
        if exact > 0 and all_ne:                 # fotograma elegido a mano
            return min(all_ne, key=lambda k: (abs(k - exact), k))
        lst = sorted(prev_set, reverse=True) if slot == 'PREV' else sorted(next_set)
        if not lst:
            return None
        return lst[min(max(steps, 1), len(lst)) - 1]

    prev_fn, next_fn = pick('PREV'), pick('NEXT')

    out = []
    for slot, fn in (('PREV', prev_fn), ('NEXT', next_fn)):
        if fn is None:
            continue
        entries = []
        for name, keys, empties, active in per_layer:
            j = bisect_right(keys, fn)
            if j == 0:
                continue
            k = keys[j - 1]
            if k in empties or k == active:
                continue
            entries.append((name, k))
        if entries:
            out.append({'slot': slot, 'frame': fn, 'entries': entries})
    return out


def candidate_keys(context, obj, side, limit=12):
    """Fotogramas con dibujo que se pueden elegir como referencia a cada lado.
    Usa los mismos filtros de capa que el onion (con el mismo respaldo)."""
    res = _candidate_keys(context, obj, side, limit, True)
    if not res:
        res = _candidate_keys(context, obj, side, limit, False)
    return res


def slot_position(context, obj, side):
    """(posicion, total, fotograma) de la referencia de un lado; 1 = la mas cercana."""
    cands = candidate_keys(context, obj, side, 50)
    info = get_slot_info(context, obj, side)
    fr = info['frame'] if info else None
    pos = 1
    if fr in cands:
        pos = (len(cands) - cands.index(fr)) if side == 'PREV' else (cands.index(fr) + 1)
    return pos, len(cands), fr


def _candidate_keys(context, obj, side, limit, strict):
    cur = context.scene.frame_current
    allowed = kinds_allowed(context.scene.shift_trace)
    out = set()
    for layer in obj.data.layers:
        if not layer_is_visible(layer, strict):
            continue
        keys, empties, ne = layer_keys(obj, layer)[:3]
        ne = filter_kinds(layer, ne, allowed)
        i = bisect_right(keys, cur)
        active = keys[i - 1] if i > 0 else None
        if side == 'PREV':
            a = bisect_left(ne, cur)
            out.update(k for k in ne[max(0, a - limit - 1):a] if k != active)
        else:
            b = bisect_right(ne, cur)
            out.update(ne[b:b + limit])
    lst = sorted(out)
    return lst[-limit:] if side == 'PREV' else lst[:limit]


def get_slot_info(context, obj, slot):
    for info in collect_onion(context, obj):
        if info['slot'] == slot:
            return info
    return None


def other_slot(slot):
    return 'NEXT' if slot == 'PREV' else 'PREV'


def onion_geometry(obj, info):
    """({'strokes','fills'} en mundo sin shift, pivote, bbox_min, bbox_max)"""
    mw = np.array(obj.matrix_world, dtype=np.float32)
    obj_scale = float(np.mean(np.linalg.norm(mw[:3, :3], axis=0)))

    strokes, fills = [], []
    mins = maxs = None

    def grow(p):
        nonlocal mins, maxs
        lo, hi = p.min(axis=0), p.max(axis=0)
        mins = lo if mins is None else np.minimum(mins, lo)
        maxs = hi if maxs is None else np.maximum(maxs, hi)

    for layer_name, fn in info['entries']:
        d = build_drawing(obj, layer_name, fn)
        if not d:
            continue
        for s in d["strokes"]:
            p = s["pos"] @ mw[:3, :3].T + mw[:3, 3]
            grow(p)
            strokes.append({**s, "world": p, "radius_w": s["radius"] * obj_scale})
        for f in d["fills"]:
            p = f["pos"] @ mw[:3, :3].T + mw[:3, 3]
            grow(p)
            fills.append({**f, "world": p})

    if mins is None:
        return None, None, None, None
    return {"strokes": strokes, "fills": fills}, (mins + maxs) * 0.5, mins, maxs


# ---------------------------------------------------------------------------
# Propiedades
# ---------------------------------------------------------------------------

class ST_TransformItem(PropertyGroup):
    frame: IntProperty(name="Fotograma")
    offset_x: FloatProperty(name="Desplazar X", default=0.0, subtype='DISTANCE',
                            unit='LENGTH', precision=4, update=_update_redraw,
                            description="Desplazamiento horizontal del dibujo de referencia")
    offset_z: FloatProperty(name="Desplazar Z", default=0.0, subtype='DISTANCE',
                            unit='LENGTH', precision=4, update=_update_redraw,
                            description="Desplazamiento vertical del dibujo de referencia")
    rot_y: FloatProperty(name="Rotar Y", default=0.0, subtype='ANGLE',
                         unit='ROTATION', update=_update_redraw,
                         description="Rotacion del dibujo de referencia (eje Y)")
    scale_x: FloatProperty(name="Escala X", default=1.0, update=_update_redraw,
                           description="Escala horizontal")
    scale_z: FloatProperty(name="Escala Z", default=1.0, update=_update_redraw,
                           description="Escala vertical")


def _on_target_change(self, context):
    # La caja, si esta abierta, se recoloca sola sobre el nuevo dibujo
    tag_redraw_all()


def _on_hide_native(self, context):
    apply_native_onion(context)
    tag_redraw_all()


def _on_interact_change(self, context):
    refresh_header()
    tag_redraw_all()


class ST_Settings(PropertyGroup):
    enabled: BoolProperty(
        name="Activar Shift & Trace", default=False,
        description="Dibuja el onion skin propio (manipulable) en lugar del nativo",
        update=lambda self, ctx: toggle_enabled(self, ctx))

    target: EnumProperty(
        name="Dibujo",
        items=[('PREV', "Anterior", "Manipular el dibujo anterior"),
               ('NEXT', "Siguiente", "Manipular el dibujo siguiente")],
        default='PREV', update=_on_target_change)

    interact: EnumProperty(
        name="Modo",
        items=[('TRANSFORM', "Transformar",
                "Arrastrar la caja mueve, escala o rota el dibujo de referencia"),
               ('DRAW', "Dibujar",
                "Los clics atraviesan la caja y puedes dibujar. Mantén Alt para mover la referencia")],
        default='TRANSFORM', update=_on_interact_change)

    kind_key: BoolProperty(
        name="K", default=True, update=_update_redraw,
        description="Permitir dibujos clave (Keyframe) como referencia")
    kind_breakdown: BoolProperty(
        name="B", default=True, update=_update_redraw,
        description="Permitir breakdowns como referencia")
    kind_inbetween: BoolProperty(
        name="I", default=True, update=_update_redraw,
        description="Permitir intercalados como referencia (todo lo que no es clave ni breakdown: "
                    "Moving Hold, Extreme, Jitter...). Marca el tipo en el Dope Sheet o con 'Marcar como'")

    prev_steps: IntProperty(
        name="Dibujos atrás", default=1, min=1, max=50, update=_update_redraw,
        description="Cuántos dibujos hacia atrás está la referencia anterior (1 = el inmediato)")
    next_steps: IntProperty(
        name="Dibujos adelante", default=1, min=1, max=50, update=_update_redraw,
        description="Cuántos dibujos hacia delante está la referencia siguiente (1 = el inmediato)")
    prev_exact: IntProperty(
        name="Fotograma anterior", default=0, min=0, update=_update_redraw,
        description="Número de fotograma exacto para la referencia anterior (0 = automático). "
                    "Si no hay dibujo ahí, usa el más cercano")
    next_exact: IntProperty(
        name="Fotograma siguiente", default=0, min=0, update=_update_redraw,
        description="Número de fotograma exacto para la referencia siguiente (0 = automático). "
                    "Si no hay dibujo ahí, usa el más cercano")

    show_prev: BoolProperty(name="Ver anterior", default=True, update=_update_redraw,
                            description="Mostrar el dibujo anterior")
    show_next: BoolProperty(name="Ver siguiente", default=True, update=_update_redraw,
                            description="Mostrar el dibujo siguiente")

    move_both: BoolProperty(
        name="Mover ambos a la vez", default=False,
        description="Aplica la misma transformacion al anterior y al siguiente",
        update=_update_redraw)

    hide_native: BoolProperty(
        name="Ocultar onion nativo", default=True, update=_on_hide_native,
        description="Apaga el onion skin de Blender mientras Shift & Trace esta activo")

    color_mode: EnumProperty(
        name="Color",
        items=[('MATERIAL', "Material", "Colores reales del dibujo"),
               ('TINT', "Tintado", "Colores del dibujo tenidos de rojo y azul"),
               ('FLAT', "Plano", "Un solo color por dibujo")],
        default='TINT', update=_update_redraw)

    tint: FloatProperty(name="Cantidad de tinte", default=0.75, min=0.0, max=1.0,
                        subtype='FACTOR', update=_update_redraw)
    color_before: FloatVectorProperty(name="Color anterior", subtype='COLOR', size=3,
                                      min=0.0, max=1.0, default=(1.0, 0.25, 0.25),
                                      update=_update_redraw)
    color_after: FloatVectorProperty(name="Color siguiente", subtype='COLOR', size=3,
                                     min=0.0, max=1.0, default=(0.25, 0.65, 1.0),
                                     update=_update_redraw)

    opacity: FloatProperty(name="Opacidad", default=0.45, min=0.0, max=1.0,
                           subtype='FACTOR', update=_update_redraw)
    dim_inactive: FloatProperty(
        name="Atenuar el otro", default=0.5, min=0.0, max=1.0, subtype='FACTOR',
        description="Reduce la opacidad del dibujo que no esta seleccionado",
        update=_update_redraw)
    thickness: FloatProperty(name="Grosor", default=1.0, min=0.05, max=5.0,
                             subtype='FACTOR', update=_update_redraw)
    show_fills: BoolProperty(name="Mostrar rellenos", default=True,
                             update=_update_redraw)
    strokes_on_top: BoolProperty(
        name="Mi dibujo siempre encima", default=True, update=_update_redraw,
        description="Tus trazos quedan por encima de la referencia. "
                    "Si lo desactivas, la referencia se dibuja por encima de todo")

    gizmo_color: FloatVectorProperty(
        name="Color del gizmo", subtype='COLOR', size=3, min=0.0, max=1.0,
        default=(1.0, 0.75, 0.0), update=_update_redraw)

    lock_aspect: BoolProperty(name="Bloquear proporcion", default=True,
                              description="Al escalar desde una esquina, mantener la proporcion (Shift la invierte)")


# ---------------------------------------------------------------------------
# Onion nativo: ocultar y restaurar tal como estaba
# ---------------------------------------------------------------------------

def _native_prop(overlay):
    for prop in ("use_gpencil_onion_skin", "use_grease_pencil_onion_skin"):
        if hasattr(overlay, prop):
            return prop
    return None


def _iter_view3d_spaces():
    try:
        wm = bpy.context.window_manager
    except Exception:
        return
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type != 'VIEW_3D':
                continue
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    yield space


def apply_native_onion(context):
    st = context.scene.shift_trace
    hide = bool(st.enabled and st.hide_native)
    for space in _iter_view3d_spaces():
        prop = _native_prop(space.overlay)
        if prop is None:
            continue
        key = space.as_pointer()
        try:
            if hide:
                if key not in _saved_native:
                    _saved_native[key] = bool(getattr(space.overlay, prop))
                setattr(space.overlay, prop, False)
            elif key in _saved_native:
                setattr(space.overlay, prop, _saved_native.pop(key))
        except Exception:
            log_once("onion nativo")


def restore_native_all():
    for space in _iter_view3d_spaces():
        key = space.as_pointer()
        prop = _native_prop(space.overlay)
        if prop and key in _saved_native:
            try:
                setattr(space.overlay, prop, _saved_native[key])
            except Exception:
                pass
    _saved_native.clear()


def sync_draw_handler():
    try:
        any_on = any(s.shift_trace.enabled for s in bpy.data.scenes)
    except Exception:
        any_on = False
    if any_on:
        enable_draw_handler()
    else:
        disable_draw_handler()


def toggle_enabled(self, context):
    stop_transform()
    sync_draw_handler()
    apply_native_onion(context)
    clear_cache()
    tag_redraw_all()


# -- items: uno por numero de fotograma -------------------------------------
# IMPORTANTE: nunca guardar el resultado de get_item() entre eventos; anadir
# elementos a la coleccion puede invalidar las referencias anteriores.

def get_item(obj, frame, create=False):
    for it in obj.shift_trace_items:
        if it.frame == frame:
            return it
    if not create:
        return None
    it = obj.shift_trace_items.add()
    it.frame = frame
    return it


def get_target_item(context, obj, create=False):
    if obj is None:
        return None
    info = get_slot_info(context, obj, context.scene.shift_trace.target)
    if info is None:
        return None
    return get_item(obj, info['frame'], create)


# ---------------------------------------------------------------------------
# Transformacion
# ---------------------------------------------------------------------------

def rot2(x, z, ang):
    c, s = math.cos(ang), math.sin(ang)
    return x * c + z * s, -x * s + z * c


def apply_transform(verts, item, pivot):
    if item is None:
        return verts
    out = verts - pivot
    if item.scale_x != 1.0 or item.scale_z != 1.0:
        out[:, 0] *= item.scale_x
        out[:, 2] *= item.scale_z
    if item.rot_y != 0.0:
        c, s = math.cos(item.rot_y), math.sin(item.rot_y)
        x = out[:, 0].copy()
        z = out[:, 2].copy()
        out[:, 0] = x * c + z * s
        out[:, 2] = -x * s + z * c
    out += pivot
    out[:, 0] += item.offset_x
    out[:, 2] += item.offset_z
    return out


def transform_point(p, item, pivot):
    v = np.array([[float(p[0]), float(p[1]), float(p[2])]], dtype=np.float32)
    v = apply_transform(v, item, np.asarray(pivot, dtype=np.float32))
    return Vector((float(v[0, 0]), float(v[0, 1]), float(v[0, 2])))


def radius_scale(item):
    if item is None:
        return 1.0
    return math.sqrt(max(1e-6, abs(item.scale_x * item.scale_z)))


# ---------------------------------------------------------------------------
# Cintas con grosor real
# ---------------------------------------------------------------------------

def build_ribbon(pos, radius, closed, view_loc, view_dir, is_persp):
    n = len(pos)
    t = np.empty_like(pos)
    t[1:-1] = pos[2:] - pos[:-2]
    t[0] = pos[1] - pos[0]
    t[-1] = pos[-1] - pos[-2]
    if closed and n > 3:
        t[0] = t[-1] = pos[1] - pos[-2]

    v = (pos - view_loc) if is_persp else np.broadcast_to(view_dir, pos.shape)
    side = np.cross(t, v)
    ln = np.linalg.norm(side, axis=1, keepdims=True)
    ln[ln < 1e-12] = 1.0
    side = side / ln * radius[:, None]

    verts = np.empty((n * 2, 3), dtype=np.float32)
    verts[0::2] = pos + side
    verts[1::2] = pos - side

    seg = np.arange(n - 1, dtype=np.int32) * 2
    tris = np.empty((len(seg) * 2, 3), dtype=np.int32)
    tris[0::2, 0] = seg
    tris[0::2, 1] = seg + 1
    tris[0::2, 2] = seg + 3
    tris[1::2, 0] = seg
    tris[1::2, 1] = seg + 3
    tris[1::2, 2] = seg + 2
    return verts, tris


def mix_color(col, st, is_prev):
    if st.color_mode == 'MATERIAL':
        return col
    base = np.array(st.color_before if is_prev else st.color_after, dtype=np.float32)
    out = col.copy()
    if st.color_mode == 'FLAT':
        out[:, :3] = base
    else:
        k = st.tint
        out[:, :3] = out[:, :3] * (1.0 - k) + base * k
    return out


# ---------------------------------------------------------------------------
# Dibujado del onion skin
# ---------------------------------------------------------------------------

def _build_batch(obj, info, item, st, alpha, is_prev, view_loc, view_dir, is_persp, push):
    geo, pivot, _, _ = onion_geometry(obj, info)
    if geo is None:
        return None, None

    rmul = st.thickness
    all_v, all_c, all_t = [], [], []
    off = 0

    if st.show_fills:
        for f in geo["fills"]:
            p = f["world"] + push
            fc = mix_color(f["color"].reshape(1, 4), st, is_prev)[0].copy()
            fc[3] *= alpha
            all_v.append(p)
            all_c.append(np.tile(fc, (len(p), 1)).astype(np.float32))
            all_t.append(f["tris"] + off)
            off += len(p)

    force_all = not geo["fills"] and not any(x["show_stroke"] for x in geo["strokes"])
    for s in geo["strokes"]:
        if not s["show_stroke"] and not force_all:
            continue
        p = s["world"] + push
        r = s["radius_w"] * rmul
        col = s["color"]
        closed = bool(s["cyclic"]) and len(p) > 2
        if closed:                     # cerrar el contorno
            p = np.vstack([p, p[:1]])
            r = np.concatenate([r, r[:1]])
            col = np.vstack([col, col[:1]])
        verts, tris = build_ribbon(p, r, closed, view_loc, view_dir, is_persp)
        col = np.repeat(mix_color(col, st, is_prev), 2, axis=0).astype(np.float32)
        col[:, 3] *= alpha
        all_v.append(verts)
        all_c.append(col)
        all_t.append(tris + off)
        off += len(verts)

    if not all_v:
        return None, None
    batch = batch_for_shader(
        shader_tris(), 'TRIS',
        {"pos": np.concatenate(all_v, axis=0),
         "color": np.concatenate(all_c, axis=0)},
        indices=np.concatenate(all_t, axis=0))
    return batch, pivot


def item_matrix(item, pivot):
    """Misma transformacion que apply_transform, como matriz para la GPU:
    mover = T(pivote + desplazamiento) · R_y · S · T(-pivote)."""
    px, py, pz = float(pivot[0]), float(pivot[1]), float(pivot[2])
    t1 = Matrix.Translation((-px, -py, -pz))
    sc = Matrix.Diagonal(Vector((item.scale_x, 1.0, item.scale_z, 1.0)))
    rot = Matrix.Rotation(item.rot_y, 4, 'Y')
    t2 = Matrix.Translation((px + item.offset_x, py, pz + item.offset_z))
    return t2 @ rot @ sc @ t1


def draw_onion():
    try:
        _draw_onion()
    except Exception:
        log_once("draw_onion")


def _draw_onion():
    global _dirty_geo
    context = bpy.context
    st = getattr(context.scene, "shift_trace", None)
    if st is None or not st.enabled:
        return
    obj = get_gp_object(context)
    if obj is None or not obj.visible_get():
        _draw_log[:] = ["objeto GP no visible o no activo"]
        return
    rv3d = context.region_data
    if rv3d is None:
        return

    if _dirty_geo and context.mode not in BUSY_MODES:
        clear_geometry()
        _dirty_geo = False

    infos = collect_onion(context, obj)
    if not infos:
        _draw_log[:] = ["no hay dibujos anteriores ni siguientes que mostrar"]
        return
    log = []

    # La cinta de cada trazo se orienta segun la direccion de la vista (no la
    # posicion de la camara): asi hacer zoom o desplazar la vista NO obliga a
    # reconstruir nada; solo girar la vista lo hace.
    is_persp = False
    view_loc = np.zeros(3, dtype=np.float32)
    view_dir = np.array(view_forward(rv3d), dtype=np.float32)
    vkey = tuple(np.round(view_dir, 2))
    mwt = tuple(round(v, 5) for row in obj.matrix_world for v in row)

    # Para que tus trazos queden encima, la referencia se empuja un poco hacia
    # atras (lejos de la camara) y se compara con la profundidad que ya dejo
    # Grease Pencil. El empuje se aplica con la matriz al dibujar (barato).
    if st.strokes_on_top:
        dist = max(float(rv3d.view_distance), 0.1)
        push_m = Matrix.Translation(Vector(tuple(float(x) for x in view_dir * (dist * 0.003))))
    else:
        push_m = None
    push = np.zeros(3, dtype=np.float32)

    shader = shader_tris()
    gpu.state.blend_set('ALPHA')
    prev_depth = gpu.state.depth_test_get()
    gpu.state.depth_test_set('LESS_EQUAL' if st.strokes_on_top else 'NONE')
    try:
        gpu.state.depth_mask_set(False)      # la referencia no escribe profundidad
    except Exception:
        pass

    try:
        for info in infos:
            slot = info['slot']
            is_prev = (slot == 'PREV')
            if is_prev and not st.show_prev:
                log.append("PREV oculto por 'Ver anterior'")
                continue
            if not is_prev and not st.show_next:
                log.append("NEXT oculto por 'Ver siguiente'")
                continue

            item = get_item(obj, info['frame'])

            alpha = st.opacity
            if slot != st.target:
                alpha *= (1.0 - st.dim_inactive * 0.8)

            key = (obj.name, info['frame'], tuple(info['entries']),
                   st.color_mode, round(st.tint, 3), tuple(st.color_before),
                   tuple(st.color_after), round(st.thickness, 3), st.show_fills,
                   round(alpha, 3), vkey, mwt)

            cached = _batch_cache.get(slot)
            if cached is not None and cached[0] == key:
                batch, pivot = cached[1], cached[2]
            else:
                batch, pivot = _build_batch(obj, info, item, st, alpha, is_prev,
                                            view_loc, view_dir, is_persp, push)
                _batch_cache[slot] = (key, batch, pivot)

            log.append(f"{slot} fotograma={info['frame']} capas={len(info['entries'])} "
                       f"geometria={'OK' if batch is not None else 'VACIA'}")
            if batch is not None:
                shader.bind()
                m = item_matrix(item, pivot) if item is not None else None
                if push_m is not None:
                    m = push_m if m is None else push_m @ m
                if m is not None:
                    with gpu.matrix.push_pop():
                        gpu.matrix.multiply_matrix(m)
                        batch.draw(shader)
                else:
                    batch.draw(shader)
    finally:
        _draw_log[:] = log
        try:
            gpu.state.depth_mask_set(True)
        except Exception:
            pass
        gpu.state.blend_set('NONE')
        gpu.state.depth_test_set(prev_depth)


def enable_draw_handler():
    global _draw_handle
    if _draw_handle is None:
        _draw_handle = bpy.types.SpaceView3D.draw_handler_add(
            draw_onion, (), 'WINDOW', 'POST_VIEW')


def disable_draw_handler():
    global _draw_handle
    if _draw_handle is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_draw_handle, 'WINDOW')
        except Exception:
            pass
        _draw_handle = None


# ---------------------------------------------------------------------------
# Caja de transformacion
# ---------------------------------------------------------------------------

def box_points(item, pivot, mins, maxs):
    y = float(pivot[1])
    x0, x1 = float(mins[0]), float(maxs[0])
    z0, z1 = float(mins[2]), float(maxs[2])
    if x1 - x0 < 1e-4:
        x0 -= 0.05
        x1 += 0.05
    if z1 - z0 < 1e-4:
        z0 -= 0.05
        z1 += 0.05
    raw = np.array([
        [x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1],
        [(x0 + x1) * 0.5, y, z0],
        [x1, y, (z0 + z1) * 0.5],
        [(x0 + x1) * 0.5, y, z1],
        [x0, y, (z0 + z1) * 0.5],
    ], dtype=np.float32)
    return apply_transform(raw.copy(), item, np.asarray(pivot, np.float32)), raw


def project(region, rv3d, p3):
    return view3d_utils.location_3d_to_region_2d(
        region, rv3d, Vector((float(p3[0]), float(p3[1]), float(p3[2]))))


def point_in_quad(pt, quad):
    x, y = pt
    inside = False
    n = len(quad)
    for i in range(n):
        ax, ay = quad[i]
        bx, by = quad[(i + 1) % n]
        if (ay > y) != (by > y):
            if x < (bx - ax) * (y - ay) / (by - ay + 1e-12) + ax:
                inside = not inside
    return inside


def _quad(x, y, h):
    return [(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)]


def _draw_line_strip(points2d, width, color, region):
    """Linea gruesa que respeta el grosor tambien en Windows."""
    try:
        sh = shader_poly()
        pts3 = [(float(x), float(y), 0.0) for x, y in points2d]
        sh.bind()
        sh.uniform_float("viewportSize", (region.width, region.height))
        sh.uniform_float("lineWidth", width)
        sh.uniform_float("color", color)
        batch_for_shader(sh, 'LINE_STRIP', {"pos": pts3}).draw(sh)
    except Exception:
        sh = shader_flat()
        sh.bind()
        sh.uniform_float("color", color)
        batch_for_shader(sh, 'LINE_STRIP', {"pos": list(points2d)}).draw(sh)


def draw_gizmo():
    try:
        _draw_gizmo()
    except Exception:
        log_once("draw_gizmo")


def _draw_gizmo():
    op = _op
    context = bpy.context
    st = getattr(context.scene, "shift_trace", None)

    if op is None or not getattr(op, "alive", False) or st is None or not st.enabled:
        request_disable_gizmo()
        return
    if context.area is None or context.area.as_pointer() != op.area_ptr:
        return
    if context.region is None or context.region_data is None:
        return

    pts = op.screen_points(context)
    if pts is None:
        return

    region = context.region
    corners = pts[:4]
    col = tuple(st.gizmo_color)
    soft = 1.0 if st.interact == 'TRANSFORM' else 0.55   # mas tenue al dibujar
    main = (col[0], col[1], col[2], soft)
    dark = (0.0, 0.0, 0.0, 0.85 * soft)
    shader = shader_flat()

    prev_depth = gpu.state.depth_test_get()
    gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('ALPHA')
    try:
        loop = [tuple(c) for c in corners] + [tuple(corners[0])]
        _draw_line_strip(loop, 5.0, dark, region)
        _draw_line_strip(loop, 2.0, main, region)

        for pad, c in ((2.5, dark), (0.0, main)):
            verts, tris = [], []
            off = 0
            for i, (x, y) in enumerate(pts):
                hovered = (op.hover_kind == 'SCALE' and op.hover_index == i)
                h = HANDLE_PX + pad + (2.0 if hovered else 0.0)
                verts += _quad(x, y, h)
                tris += [(off, off + 1, off + 2), (off, off + 2, off + 3)]
                off += 4
            batch = batch_for_shader(shader, 'TRIS', {"pos": verts}, indices=tris)
            shader.bind()
            shader.uniform_float("color", c)
            batch.draw(shader)

        c2 = op.screen_center(context)
        if c2 is not None:
            cx, cy = c2
            for r, cc in ((7.0, dark), (4.5, (1.0, 1.0, 1.0, soft))):
                v = [(cx - r, cy), (cx, cy - r), (cx + r, cy), (cx, cy + r)]
                batch = batch_for_shader(shader, 'TRIS', {"pos": v},
                                         indices=[(0, 1, 2), (0, 2, 3)])
                shader.bind()
                shader.uniform_float("color", cc)
                batch.draw(shader)
    finally:
        gpu.state.blend_set('NONE')
        gpu.state.depth_test_set(prev_depth)


def enable_gizmo_handler():
    global _gizmo_handle
    if _gizmo_handle is None:
        _gizmo_handle = bpy.types.SpaceView3D.draw_handler_add(
            draw_gizmo, (), 'WINDOW', 'POST_PIXEL')


def disable_gizmo_handler():
    global _gizmo_handle
    if _gizmo_handle is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_gizmo_handle, 'WINDOW')
        except Exception:
            pass
        _gizmo_handle = None


def _deferred_disable():
    global _disable_pending
    _disable_pending = False
    if _op is None or not getattr(_op, "alive", False):
        disable_gizmo_handler()
    return None


def request_disable_gizmo():
    """Quitar un handler desde dentro de su propio dibujado puede cerrar Blender;
    se hace un instante despues con un temporizador."""
    global _disable_pending
    if _disable_pending:
        return
    _disable_pending = True
    try:
        bpy.app.timers.register(_deferred_disable, first_interval=0.0)
    except Exception:
        _disable_pending = False


def header_text(st):
    if st.interact == 'TRANSFORM':
        return ("Shift & Trace · TRANSFORMAR: dentro = mover · tiradores = escalar · "
                "fuera de la esquina = rotar · Shift = fino · Ctrl = pasos · "
                "Alt+T = dibujar · Enter = cerrar")
    return ("Shift & Trace · DIBUJAR: dibuja con normalidad · mantén Alt y arrastra "
            "para mover la referencia · Alt+T = transformar · Enter = cerrar")


def refresh_header():
    """Actualiza el texto de la cabecera del area donde esta la caja."""
    op = _op
    if op is None or not getattr(op, "alive", False):
        return
    try:
        st = bpy.context.scene.shift_trace
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D' and area.as_pointer() == op.area_ptr:
                    area.header_text_set(header_text(st))
    except Exception:
        pass


def stop_transform():
    """Cierra la caja pase lo que pase."""
    global _op
    if _op is not None:
        _op.alive = False
        _op = None
    disable_gizmo_handler()
    try:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.header_text_set(None)
    except Exception:
        pass
    tag_redraw_all()


class GP_OT_shift_trace_transform(Operator):
    """Abre la caja de transformacion del onion skin """
    bl_idname = "gp.shift_trace_transform"
    bl_label = "Caja de transformacion"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        st = getattr(context.scene, "shift_trace", None)
        if st is None or not st.enabled:
            return False
        if context.area is None or context.area.type != 'VIEW_3D':
            return False
        obj = get_gp_object(context)
        if obj is None:
            return False
        return get_slot_info(context, obj, st.target) is not None

    # -- base geometrica ---------------------------------------------------

    def ensure_base(self, context):
        obj = get_gp_object(context)
        st = context.scene.shift_trace
        if obj is None:
            return False
        key = (obj.name, context.scene.frame_current, st.target,
               st.prev_steps, st.next_steps, st.prev_exact, st.next_exact,
               st.kind_key, st.kind_breakdown, st.kind_inbetween)
        if key == getattr(self, "base_key", None) and self.pivot is not None:
            self.obj = obj
            return True

        info = get_slot_info(context, obj, st.target)
        if info is None:
            return False
        geo, pivot, mins, maxs = onion_geometry(obj, info)
        if geo is None:
            return False
        self.obj = obj
        self.frame = info['frame']
        self.pivot = pivot
        self.mins = mins
        self.maxs = maxs
        self.base_key = key
        return True

    def current_item(self):
        return get_item(self.obj, self.frame)

    def screen_points(self, context):
        if not self.ensure_base(context):
            return None
        world, _ = box_points(self.current_item(), self.pivot, self.mins, self.maxs)
        pts = []
        for p in world:
            co = project(context.region, context.region_data, p)
            if co is None:
                return None
            pts.append((co.x, co.y))
        return pts

    def screen_center(self, context):
        item = self.current_item()
        ox = item.offset_x if item else 0.0
        oz = item.offset_z if item else 0.0
        co = project(context.region, context.region_data,
                     (float(self.pivot[0]) + ox, float(self.pivot[1]),
                      float(self.pivot[2]) + oz))
        return (co.x, co.y) if co else None

    def mouse_world(self, context, mx, my):
        c = Vector((float(self.pivot[0]), float(self.pivot[1]), float(self.pivot[2])))
        return view3d_utils.region_2d_to_location_3d(
            context.region, context.region_data, (mx, my), c)

    def hit_test(self, context, mx, my):
        pts = self.screen_points(context)
        if pts is None:
            return 'NONE', -1
        for i, (px, py) in enumerate(pts):
            if abs(mx - px) <= HIT_PX and abs(my - py) <= HIT_PX:
                return 'SCALE', i
        if point_in_quad((mx, my), pts[:4]):
            return 'MOVE', -1
        for i in range(4):
            px, py = pts[i]
            d = math.hypot(mx - px, my - py)
            if ROT_MIN <= d <= ROT_MAX:
                return 'ROTATE', i
        return 'NONE', -1

    # -- modal -------------------------------------------------------------

    def invoke(self, context, event):
        global _op
        # Abrir siempre arranca una caja nueva; la anterior (si quedaba algo)
        # se da por terminada sin tocar el estado de la nueva.
        if _op is not None:
            _op.alive = False
            _op = None

        self.pivot = None
        self.base_key = None
        self.alive = True
        if not self.ensure_base(context):
            self.alive = False
            self.report({'WARNING'}, "No hay dibujo anterior o siguiente que manipular")
            return {'CANCELLED'}

        self.hover_kind = 'NONE'
        self.hover_index = -1
        self.action = None
        self.start_state = {}
        self.area_ptr = context.area.as_pointer()

        _op = self
        enable_gizmo_handler()
        context.area.header_text_set(header_text(context.scene.shift_trace))
        context.window_manager.modal_handler_add(self)
        tag_redraw_all()
        return {'RUNNING_MODAL'}

    def _close(self, context):
        was_current = (_op is self)
        self.alive = False
        if was_current:          # una caja vieja nunca cierra la nueva
            stop_transform()

    def cancel(self, context):
        self._close(context)

    def _each(self):
        """Pares (item, estado inicial) siempre con referencias recien obtenidas."""
        for fr, s in self.start_state.items():
            t = get_item(self.obj, fr)
            if t is not None:
                yield t, s

    def start_action(self, context, event):
        kind, idx = self.hit_test(context, event.mouse_region_x, event.mouse_region_y)
        if kind == 'NONE':
            return False

        st = context.scene.shift_trace
        frames = [self.frame]
        if st.move_both:
            for info in collect_onion(context, self.obj):
                if info['frame'] not in frames:
                    frames.append(info['frame'])
        for fr in frames:                       # crear primero todos los items
            get_item(self.obj, fr, create=True)
        self.start_state = {}
        for fr in frames:                       # y despues leerlos
            t = get_item(self.obj, fr)
            if t is not None:
                self.start_state[fr] = (t.offset_x, t.offset_z, t.rot_y,
                                        t.scale_x, t.scale_z)
        if self.frame not in self.start_state:
            self.start_state = {}
            return False

        self.action = kind
        self.index = idx
        self.start_mouse = self.mouse_world(context, event.mouse_region_x,
                                            event.mouse_region_y)

        item = self.current_item()
        pivot = np.asarray(self.pivot, np.float32)

        if kind == 'ROTATE':
            c = self.screen_center(context)
            if c is None:
                self.action = None
                return False
            self.rot_center2d = c
            self.start_angle = math.atan2(event.mouse_region_y - c[1],
                                          event.mouse_region_x - c[0])
            fwd = view_forward(context.region_data)
            self.sign = -1.0 if fwd.y > 0.0 else 1.0

        elif kind == 'SCALE':
            _, raw = box_points(item, pivot, self.mins, self.maxs)
            anchor_i = ((idx + 2) % 4) + (4 if idx >= 4 else 0)
            self.anchor_raw = raw[anchor_i]
            handle_raw = raw[idx]
            self.anchor_world = transform_point(self.anchor_raw, item, pivot)
            self.d0 = (float(handle_raw[0] - self.anchor_raw[0]),
                       float(handle_raw[2] - self.anchor_raw[2]))
        return True

    def update_action(self, context, event):
        item = self.current_item()
        if item is None or self.frame not in self.start_state:
            return
        st = context.scene.shift_trace
        pivot = np.asarray(self.pivot, np.float32)
        s0 = self.start_state[self.frame]
        rot_now = item.rot_y

        if self.action == 'MOVE':
            cur = self.mouse_world(context, event.mouse_region_x, event.mouse_region_y)
            if cur is None:
                return
            dx, dz = cur.x - self.start_mouse.x, cur.z - self.start_mouse.z
            if event.shift:
                dx *= 0.2
                dz *= 0.2
            if event.ctrl:
                step = 0.05
                dx = round(dx / step) * step
                dz = round(dz / step) * step
            for t, s in self._each():
                t.offset_x = s[0] + dx
                t.offset_z = s[1] + dz

        elif self.action == 'ROTATE':
            a = math.atan2(event.mouse_region_y - self.rot_center2d[1],
                           event.mouse_region_x - self.rot_center2d[0])
            delta = (a - self.start_angle) * self.sign
            if event.shift:
                delta *= 0.2
            if event.ctrl:
                step = math.radians(5.0)
                delta = round(delta / step) * step
            for t, s in self._each():
                t.rot_y = s[2] + delta

        elif self.action == 'SCALE':
            m = self.mouse_world(context, event.mouse_region_x, event.mouse_region_y)
            if m is None:
                return
            A = self.anchor_world
            wx, wz = rot2(m.x - A.x, m.z - A.z, -rot_now)
            d0x, d0z = self.d0
            sx, sz = s0[3], s0[4]
            if abs(d0x) > 1e-6:
                sx = wx / d0x
            if abs(d0z) > 1e-6:
                sz = wz / d0z

            uniform = (st.lock_aspect != event.shift)
            if uniform and abs(d0x) > 1e-6 and abs(d0z) > 1e-6:
                k = (abs(sx) + abs(sz)) * 0.5
                sx = math.copysign(k, sx if sx != 0 else 1.0)
                sz = math.copysign(k, sz if sz != 0 else 1.0)
            if event.ctrl:
                sx = round(sx * 10.0) / 10.0
                sz = round(sz * 10.0) / 10.0
            sx = math.copysign(max(abs(sx), 0.02), sx if sx != 0 else 1.0)
            sz = math.copysign(max(abs(sz), 0.02), sz if sz != 0 else 1.0)

            ax, az = float(self.anchor_raw[0]), float(self.anchor_raw[2])
            px, pz = float(pivot[0]), float(pivot[2])
            rx, rz = rot2((ax - px) * sx, (az - pz) * sz, rot_now)
            d_off_x = (A.x - px - rx) - s0[0]
            d_off_z = (A.z - pz - rz) - s0[1]
            d_sx = sx / (s0[3] or 1.0)
            d_sz = sz / (s0[4] or 1.0)

            for t, s in self._each():
                t.scale_x = s[3] * d_sx
                t.scale_z = s[4] * d_sz
                t.offset_x = s[0] + d_off_x
                t.offset_z = s[1] + d_off_z

        tag_redraw_all()

    def cancel_action(self):
        for t, s in self._each():
            t.offset_x, t.offset_z, t.rot_y, t.scale_x, t.scale_z = s
        self.action = None

    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception:
            log_once("modal")
            self._close(context)
            return {'CANCELLED'}

    def _modal(self, context, event):
        st = getattr(context.scene, "shift_trace", None)
        if (not self.alive or _op is not self or st is None or not st.enabled
                or context.area is None or context.area.type != 'VIEW_3D'):
            self._close(context)
            return {'CANCELLED'}
        if not self.ensure_base(context):
            # Fotograma sin dibujo de referencia (p. ej. al hacer flip entre claves):
            # la caja se oculta pero NO se cierra; vuelve sola en el siguiente fotograma
            # valido. Solo se cierra al desactivar Shift & Trace.
            if self.action:
                self.cancel_action()
            return {'PASS_THROUGH'}

        # En modo Dibujar solo se captura el clic si se mantiene Alt
        can_grab = (st.interact == 'TRANSFORM') or event.alt

        if event.type in {'RET', 'NUMPAD_ENTER', 'ESC'} and event.value == 'PRESS':
            if self.action:
                if event.type == 'ESC':
                    self.cancel_action()
                else:
                    self.action = None
                tag_redraw_all()
                return {'RUNNING_MODAL'}
            self._close(context)
            return {'FINISHED'}

        if event.type == 'MOUSEMOVE':
            if self.action:
                self.update_action(context, event)
                return {'RUNNING_MODAL'}
            if can_grab:
                kind, idx = self.hit_test(context, event.mouse_region_x,
                                          event.mouse_region_y)
            else:
                kind, idx = 'NONE', -1
            if (kind, idx) != (self.hover_kind, self.hover_index):
                self.hover_kind, self.hover_index = kind, idx
                context.area.tag_redraw()
            return {'PASS_THROUGH'}

        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS':
                if can_grab and self.start_action(context, event):
                    return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'}
            if event.value == 'RELEASE' and self.action:
                self.action = None
                return {'RUNNING_MODAL'}

        if event.type == 'RIGHTMOUSE' and event.value == 'PRESS' and self.action:
            self.cancel_action()
            tag_redraw_all()
            return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}


# ---------------------------------------------------------------------------
# Operadores
# ---------------------------------------------------------------------------

def _invoke_transform(context):
    for area in context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        if region is None:
            continue
        with context.temp_override(window=context.window, area=area, region=region,
                                   space_data=area.spaces.active):
            if GP_OT_shift_trace_transform.poll(bpy.context):
                bpy.ops.gp.shift_trace_transform('INVOKE_DEFAULT')
        return


def _active_poll(context):
    st = getattr(context.scene, "shift_trace", None)
    return bool(st and st.enabled and get_gp_object(context) is not None)


class GP_OT_shift_trace_set_target(Operator):
    """Elige que dibujo del onion se manipula"""
    bl_idname = "gp.shift_trace_set_target"
    bl_label = "Seleccionar dibujo"
    bl_options = {'REGISTER', 'INTERNAL'}

    slot: EnumProperty(items=[('PREV', "Anterior", ""), ('NEXT', "Siguiente", "")])

    @classmethod
    def poll(cls, context):
        return _active_poll(context)

    def execute(self, context):
        st = context.scene.shift_trace
        obj = get_gp_object(context)
        if obj is None:
            return {'CANCELLED'}
        if get_slot_info(context, obj, self.slot) is None:
            self.report({'WARNING'}, "No hay dibujo en esa direccion")
            return {'CANCELLED'}

        st.target = self.slot
        get_target_item(context, obj, create=True)
        tag_redraw_all()
        return {'FINISHED'}


class GP_OT_shift_trace_step(Operator):
    """Salta al dibujo siguiente o anterior de la referencia"""
    bl_idname = "gp.shift_trace_step"
    bl_label = "Cambiar dibujo de referencia"
    bl_options = {'REGISTER', 'INTERNAL'}

    slot: EnumProperty(items=[('PREV', "Anterior", ""), ('NEXT', "Siguiente", "")])
    delta: IntProperty(default=1)

    @classmethod
    def description(cls, context, properties):
        # La flecha apunta en la direccion del tiempo
        earlier = (properties.slot == 'PREV') == (properties.delta > 0)
        return "Usar un dibujo anterior en el tiempo" if earlier else "Usar un dibujo posterior en el tiempo"

    @classmethod
    def poll(cls, context):
        return _active_poll(context)

    def execute(self, context):
        st = context.scene.shift_trace
        obj = get_gp_object(context)
        if obj is None:
            return {'CANCELLED'}
        pos, avail, _fr = slot_position(context, obj, self.slot)
        if avail == 0:
            self.report({'WARNING'}, "No hay dibujos a ese lado")
            return {'CANCELLED'}
        new = max(1, min(avail, pos + self.delta))     # relativo a lo que se ve ahora
        if self.slot == 'PREV':
            st.prev_exact = 0
            st.prev_steps = new
        else:
            st.next_exact = 0
            st.next_steps = new
        st.target = self.slot
        get_target_item(context, obj, create=True)
        tag_redraw_all()
        return {'FINISHED'}


class GP_OT_shift_trace_box(Operator):
    """Abre o cierra la caja de transformacion"""
    bl_idname = "gp.shift_trace_box"
    bl_label = "Caja de transformacion"
    bl_description = "Abre la caja para mover, escalar y rotar la referencia"

    close: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return GP_OT_shift_trace_transform.poll(context) or _op is not None

    def execute(self, context):
        if self.close:
            stop_transform()
            return {'FINISHED'}
        context.scene.shift_trace.interact = 'TRANSFORM'
        get_target_item(context, get_gp_object(context), create=True)
        _invoke_transform(context)
        return {'FINISHED'}


class GP_OT_shift_trace_toggle_interact(Operator):
    """Alterna entre modo Dibujar y modo Transformar"""
    bl_idname = "gp.shift_trace_toggle_interact"
    bl_label = "Alternar Dibujar / Transformar"

    @classmethod
    def poll(cls, context):
        return _active_poll(context)

    def execute(self, context):
        st = context.scene.shift_trace
        if _op is None:
            self.report({'INFO'}, "Abre primero la caja con el botón Transformar")
            return {'CANCELLED'}
        st.interact = 'DRAW' if st.interact == 'TRANSFORM' else 'TRANSFORM'
        return {'FINISHED'}


class GP_OT_shift_trace_copy_other(Operator):
    """Copia la posicion, rotacion y escala del dibujo seleccionado al otro"""
    bl_idname = "gp.shift_trace_copy_other"
    bl_label = "Copiar al otro dibujo"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _active_poll(context)

    def execute(self, context):
        st = context.scene.shift_trace
        obj = get_gp_object(context)
        src_info = get_slot_info(context, obj, st.target)
        dst_info = get_slot_info(context, obj, other_slot(st.target))
        if src_info is None or dst_info is None:
            self.report({'WARNING'}, "Hacen falta un dibujo anterior y uno siguiente")
            return {'CANCELLED'}
        src = get_item(obj, src_info['frame'], create=True)
        get_item(obj, dst_info['frame'], create=True)
        src = get_item(obj, src_info['frame'])          # referencias recien pedidas
        dst = get_item(obj, dst_info['frame'])
        if src is None or dst is None:
            return {'CANCELLED'}
        dst.offset_x, dst.offset_z = src.offset_x, src.offset_z
        dst.rot_y = src.rot_y
        dst.scale_x, dst.scale_z = src.scale_x, src.scale_z
        tag_redraw_all()
        return {'FINISHED'}


class GP_OT_shift_trace_reset(Operator):
    """Restablece la transformacion"""
    bl_idname = "gp.shift_trace_reset"
    bl_label = "Restablecer"
    bl_options = {'REGISTER', 'UNDO'}

    all_frames: BoolProperty(default=False)

    def execute(self, context):
        obj = get_gp_object(context)
        if obj is None:
            return {'CANCELLED'}
        if self.all_frames:
            items = list(obj.shift_trace_items)
        else:
            items = [get_target_item(context, obj)]
        for it in items:
            if it is None:
                continue
            it.offset_x = it.offset_z = it.rot_y = 0.0
            it.scale_x = it.scale_z = 1.0
        tag_redraw_all()
        return {'FINISHED'}


class GP_OT_shift_trace_front_view(Operator):
    """Pone la vista 3D en vista frontal (el movimiento es en X y Z)"""
    bl_idname = "gp.shift_trace_front_view"
    bl_label = "Vista frontal"

    def execute(self, context):
        area = context.area
        if area is None or area.type != 'VIEW_3D':
            return {'CANCELLED'}
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        if region is None:
            return {'CANCELLED'}
        with context.temp_override(window=context.window, area=area, region=region):
            bpy.ops.view3d.view_axis(type='FRONT')
        return {'FINISHED'}


def diagnostic_text(context, obj):
    lines = [f"Blender {bpy.app.version_string}", f"Shift&Trace 5.2.2",
             f"objeto={obj.name} tipo={obj.type} fotograma_actual={context.scene.frame_current}"]
    try:
        for layer in obj.data.layers:
            frames = list(layer.frames)
            drawn = 0
            for f in frames:
                try:
                    if f.drawing is not None:
                        drawn += 1
                except Exception:
                    pass
            lines.append(
                f"capa '{layer.name}': hide={getattr(layer, 'hide', '?')} "
                f"onion={getattr(layer, 'use_onion_skinning', '?')} "
                f"grupo={'si' if getattr(layer, 'parent_group', None) else 'no'} "
                f"fotogramas={len(frames)} con_dibujo={drawn} "
                f"claves={sorted(f.frame_number for f in frames)[:25]}")
    except Exception as e:
        lines.append(f"error leyendo capas: {e!r}")
    try:
        infos = collect_onion(context, obj)
        lines.append(f"resultado={[(i['slot'], i['frame'], i['entries']) for i in infos]}")
        for i in infos:
            for name, fn in i['entries']:
                d = build_drawing(obj, name, fn)
                if d is None:
                    lines.append(f"  dibujo {name}@{fn}: SIN GEOMETRIA")
                else:
                    vis = sum(1 for x in d['strokes'] if x['show_stroke'])
                    lines.append(f"  dibujo {name}@{fn}: trazos={len(d['strokes'])} visibles={vis} "
                                 f"rellenos={len(d['fills'])} stats={d.get('stats')}")
    except Exception as e:
        lines.append(f"error en collect: {e!r}")
    st = context.scene.shift_trace
    lines.append(f"ajustes: encima={st.strokes_on_top} opacidad={st.opacity:.2f} "
                 f"ver_ant={st.show_prev} ver_sig={st.show_next}")
    lines.append(f"ultimo dibujado: {_draw_log}")
    if _printed:
        lines.append("errores internos:")
        lines.extend(list(_printed)[:3])
    return "\n".join(lines)


class GP_OT_shift_trace_diagnose(Operator):
    """Copia al portapapeles un informe para encontrar por que no se ven los dibujos"""
    bl_idname = "gp.shift_trace_diagnose"
    bl_label = "Copiar diagnóstico"

    def execute(self, context):
        obj = get_gp_object(context)
        if obj is None:
            return {'CANCELLED'}
        txt = diagnostic_text(context, obj)
        context.window_manager.clipboard = txt
        print("[Shift&Trace] diagnostico\n" + txt)
        self.report({'INFO'}, "Diagnóstico copiado: pégalo en el chat")
        return {'FINISHED'}


class GP_OT_shift_trace_toggle(Operator):
    """Activa o desactiva Shift & Trace (atajo: Ctrl+Alt+T)"""
    bl_idname = "gp.shift_trace_toggle"
    bl_label = "Shift & Trace on/off"
    bl_options = {'REGISTER'}

    def execute(self, context):
        st = context.scene.shift_trace
        st.enabled = not st.enabled
        self.report({'INFO'}, "Shift & Trace " + ("activado" if st.enabled else "desactivado"))
        return {'FINISHED'}


class GP_OT_shift_trace_refresh(Operator):
    """Reconstruye el onion skin y cierra la caja"""
    bl_idname = "gp.shift_trace_refresh"
    bl_label = "Refrescar"

    def execute(self, context):
        stop_transform()
        clear_cache()
        apply_native_onion(context)
        tag_redraw_all()
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Preferencias (atajos configurables)
# ---------------------------------------------------------------------------

KEYMAP_DEFS = (
    ("gp.shift_trace_set_target", 'ONE', {"alt": True}, {"slot": 'PREV'}),
    ("gp.shift_trace_set_target", 'TWO', {"alt": True}, {"slot": 'NEXT'}),
    ("gp.shift_trace_toggle_interact", 'T', {"alt": True}, {}),
)


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------

def _is_front_view(context):
    try:
        rv3d = context.space_data.region_3d
        return abs(view_forward(rv3d).y) > 0.98
    except Exception:
        return True


class VIEW3D_PT_shift_trace(Panel):
    bl_label = "Shift & Trace"
    bl_idname = "VIEW3D_PT_shift_trace"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = bridge.CATEGORY

    def draw(self, context):
        layout = self.layout
        st = context.scene.shift_trace
        obj = get_gp_object(context)

        row = layout.row()
        row.scale_y = 1.4
        row.prop(st, "enabled", text="Shift & Trace activado" if st.enabled
                 else "Activar Shift & Trace", toggle=True, icon='ONIONSKIN_ON')

        if obj is None:
            layout.label(text="Selecciona un objeto Grease Pencil", icon='INFO')
            return
        if not st.enabled:
            col = layout.column(align=True)
            col.label(text="Mueve y rota el dibujo anterior o")
            col.label(text="el siguiente para calcar con precisión.")
            return

        if not _is_front_view(context):
            box = layout.box()
            box.alert = True
            box.label(text="El movimiento es en X y Z: usa la vista frontal", icon='ERROR')
            box.operator("gp.shift_trace_front_view", icon='VIEW_CAMERA')

        if st.hide_native and _native_prop(context.space_data.overlay) is None:
            box = layout.box()
            box.label(text="Desactiva el onion nativo en Overlays", icon='ERROR')

        infos = collect_onion(context, obj)
        frames = {i['slot']: i['frame'] for i in infos}

        if not infos:
            box = layout.box()
            box.label(text="No hay dibujos antes ni después de este fotograma", icon='INFO')

        # --- Referencias: ojo = ver / ocultar, flechas = moverse en el tiempo ---
        box = layout.box()
        box.label(text="Referencias", icon='ONIONSKIN_ON')
        row = box.row(align=True)
        row.prop(st, "kind_key", text="K", toggle=True)
        row.prop(st, "kind_breakdown", text="B", toggle=True)
        row.prop(st, "kind_inbetween", text="I", toggle=True)
        for side in ('PREV', 'NEXT'):
            is_prev = (side == 'PREV')
            cands = candidate_keys(context, obj, side, 50)
            avail = len(cands)
            fr = frames.get(side)
            pos = 1                        # 1 = el dibujo mas cercano al actual
            if fr in cands:
                pos = (avail - cands.index(fr)) if is_prev else (cands.index(fr) + 1)

            text = ("Anterior" if is_prev else "Siguiente") + f"  ·  {fr if fr is not None else '—'}"
            show_prop = "show_prev" if is_prev else "show_next"
            visible = getattr(st, show_prop)
            left_delta = 1 if is_prev else -1       # flecha izquierda = mas atras en el tiempo
            can_left = (pos < avail) if is_prev else (pos > 1)
            can_right = (pos > 1) if is_prev else (pos < avail)

            row = box.row(align=True)
            row.scale_y = 1.3
            row.prop(st, show_prop, text="", icon='HIDE_OFF' if visible else 'HIDE_ON')
            sub = row.row(align=True)
            sub.enabled = can_left and avail > 0
            op = sub.operator("gp.shift_trace_step", text="", icon='TRIA_LEFT')
            op.slot, op.delta = side, left_delta
            op = row.operator("gp.shift_trace_set_target", text=text,
                              icon='COLORSET_01_VEC' if is_prev else 'COLORSET_04_VEC',
                              depress=(st.target == side))
            op.slot = side
            sub = row.row(align=True)
            sub.enabled = can_right and avail > 0
            op = sub.operator("gp.shift_trace_step", text="", icon='TRIA_RIGHT')
            op.slot, op.delta = side, -left_delta

        # --- Transformar ---
        box = layout.box()
        if not _op:
            row = box.row()
            row.scale_y = 1.6
            op = row.operator("gp.shift_trace_box", text="Transformar", icon='CON_SIZELIKE')
            op.close = False
        else:
            row = box.row(align=True)
            row.scale_y = 1.4
            row.prop(st, "interact", expand=True)
            row = box.row()
            op = row.operator("gp.shift_trace_box", text="Terminar", icon='CHECKMARK')
            op.close = True
        row = box.row(align=True)
        row.operator("gp.shift_trace_copy_other", text="Copiar al otro", icon='COPYDOWN')
        row.operator("gp.shift_trace_reset", text="Restablecer", icon='LOOP_BACK').all_frames = False

        col = layout.column(align=True)
        col.prop(st, "move_both")
        col.prop(st, "lock_aspect")


class VIEW3D_PT_shift_trace_values(Panel):
    bl_label = "Valores"
    bl_parent_id = "VIEW3D_PT_shift_trace"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = bridge.CATEGORY
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.scene.shift_trace.enabled and get_gp_object(context) is not None

    def draw(self, context):
        layout = self.layout
        obj = get_gp_object(context)
        item = get_target_item(context, obj)
        if item is None:
            layout.label(text="No hay dibujo seleccionado", icon='INFO')
            return
        layout.label(text=f"Fotograma {item.frame}", icon='GREASEPENCIL')
        c = layout.column(align=True)
        c.prop(item, "offset_x", text="Desplazar X")
        c.prop(item, "offset_z", text="Desplazar Z")
        c.prop(item, "rot_y", text="Rotar Y")
        c = layout.column(align=True)
        c.prop(item, "scale_x", text="Escala X")
        c.prop(item, "scale_z", text="Escala Z")
        layout.operator("gp.shift_trace_reset", text="Restablecer todos los fotogramas",
                        ).all_frames = True


class VIEW3D_PT_shift_trace_display(Panel):
    bl_label = "Visualización"
    bl_parent_id = "VIEW3D_PT_shift_trace"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = bridge.CATEGORY
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        return context.scene.shift_trace.enabled

    def draw(self, context):
        layout = self.layout
        st = context.scene.shift_trace

        layout.prop(st, "color_mode")
        if st.color_mode != 'MATERIAL':
            c = layout.column(align=True)
            if st.color_mode == 'TINT':
                c.prop(st, "tint")
            c.prop(st, "color_before")
            c.prop(st, "color_after")

        c = layout.column(align=True)
        c.prop(st, "opacity")
        c.prop(st, "dim_inactive")
        c.prop(st, "thickness")
        c.prop(st, "show_fills")
        c.prop(st, "strokes_on_top")
        layout.prop(st, "gizmo_color")
        layout.prop(st, "hide_native")


class VIEW3D_PT_shift_trace_advanced(Panel):
    bl_label = "Avanzado"
    bl_parent_id = "VIEW3D_PT_shift_trace_display"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = bridge.CATEGORY
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        col = self.layout.column(align=True)
        col.operator("gp.shift_trace_refresh", text="Refrescar", icon='FILE_REFRESH')
        col.operator("gp.shift_trace_diagnose", text="Copiar diagnóstico", icon='COPYDOWN')


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

@bpy.app.handlers.persistent
def _on_frame_change(scene, depsgraph=None):
    global _dirty_geo
    _keys_cache.clear()
    if _dirty_geo:
        clear_geometry()
        _dirty_geo = False


@bpy.app.handlers.persistent
def _on_depsgraph(scene, depsgraph=None):
    global _dirty_geo
    try:
        dg = depsgraph or bpy.context.evaluated_depsgraph_get()
        for update in dg.updates:
            idb = update.id
            if idb.__class__.__name__ == "GreasePencil" or hasattr(idb, "layers"):
                busy = bpy.context.mode in BUSY_MODES
                if not busy:
                    _keys_cache.clear()
                if update.is_updated_geometry:
                    _dirty_geo = True
        if _dirty_geo and bpy.context.mode not in BUSY_MODES:
            clear_geometry()
            _dirty_geo = False
    except Exception:
        pass


@bpy.app.handlers.persistent
def _on_load(dummy):
    _saved_native.clear()
    stop_transform()
    clear_cache()
    sync_draw_handler()

    def _reapply():
        try:
            ctx = bpy.context
            if ctx.scene.shift_trace.enabled:
                apply_native_onion(ctx)
                tag_redraw_all()
        except Exception:
            pass
        return None

    try:
        bpy.app.timers.register(_reapply, first_interval=0.3)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Registro
# ---------------------------------------------------------------------------

classes = (
    ST_TransformItem,
    ST_Settings,
    GP_OT_shift_trace_transform,
    GP_OT_shift_trace_set_target,
    GP_OT_shift_trace_step,
    GP_OT_shift_trace_box,
    GP_OT_shift_trace_toggle_interact,
    GP_OT_shift_trace_copy_other,
    GP_OT_shift_trace_reset,
    GP_OT_shift_trace_front_view,
    GP_OT_shift_trace_diagnose,
    GP_OT_shift_trace_toggle,
    GP_OT_shift_trace_refresh,
    VIEW3D_PT_shift_trace,
    VIEW3D_PT_shift_trace_values,
    VIEW3D_PT_shift_trace_display,
    VIEW3D_PT_shift_trace_advanced,
)

_keymaps = []


def register_keymaps():
    kc = bpy.context.window_manager.keyconfigs.addon
    if not kc:
        return
    km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
    for idname, key, mods, props in KEYMAP_DEFS:
        kmi = km.keymap_items.new(idname, key, 'PRESS', **mods)
        for k, v in props.items():
            setattr(kmi.properties, k, v)
        _keymaps.append((km, kmi))


def unregister_keymaps():
    for km, kmi in _keymaps:
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _keymaps.clear()


def register_props():
    bpy.types.Scene.shift_trace = PointerProperty(type=ST_Settings)
    bpy.types.Object.shift_trace_items = CollectionProperty(type=ST_TransformItem)

    if _on_frame_change not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(_on_frame_change)
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)

    register_keymaps()

    # Si el .blend ya tenia Shift & Trace activado, retomarlo
    try:
        sync_draw_handler()
        bpy.app.timers.register(
            lambda: (apply_native_onion(bpy.context)
                     if bpy.context.scene.shift_trace.enabled else None),
            first_interval=0.3)
    except Exception:
        pass


def unregister_props():
    unregister_keymaps()
    stop_transform()
    disable_draw_handler()
    restore_native_all()
    clear_cache()

    for lst, fn in ((bpy.app.handlers.frame_change_post, _on_frame_change),
                    (bpy.app.handlers.depsgraph_update_post, _on_depsgraph),
                    (bpy.app.handlers.load_post, _on_load)):
        if fn in lst:
            lst.remove(fn)

    del bpy.types.Object.shift_trace_items
    del bpy.types.Scene.shift_trace

