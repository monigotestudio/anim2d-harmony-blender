# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
bl_info = {
    "name": "Harmony frames -> Grease Pencil (carpeta)",
    "author": "Monigotes Estudio 2.0",
    "version": (8, 0, 0),
    "blender": (5, 0, 0),
    "location": "File > Import > Harmony SVG frames (carpeta)",
    "description": "Lee una carpeta 'frames' exportada por Anim2D_ExportSetup.js (final-<capa>-0001.svg ...), "
                   "crea un objeto Grease Pencil por capa con un dibujo por cambio (holds) y quita las marcas de pivote.",
    "category": "Import-Export",
}

import hashlib
import os
import re

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

NAME_RE = re.compile(r"^(?P<name>.*?)[-_]?(?P<num>\d+)\.svg$", re.IGNORECASE)


def sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def group_files(folder):
    """{capa: [(numero, ruta), ...]} ordenado por numero de fotograma."""
    groups = {}
    for fn in sorted(os.listdir(folder)):
        m = NAME_RE.match(fn)
        if not m:
            continue
        name = m.group("name")
        if name.lower().startswith("final-"):
            name = name[6:]
        name = name.strip("-_") or "Drawing"
        groups.setdefault(name, []).append((int(m.group("num")), os.path.join(folder, fn)))
    for lst in groups.values():
        lst.sort()
    return groups


MM_RE = re.compile(r'<svg[^>]*?width="([\d.]+)mm"[^>]*?height="([\d.]+)mm"', re.S)


def svg_size_m(path):
    """(ancho, alto) en metros del encuadre de camara que escribe Harmony, o None."""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            head = f.read(2000)
    except OSError:
        return None
    m = MM_RE.search(head)
    if not m:
        return None
    return float(m.group(1)) / 1000.0, float(m.group(2)) / 1000.0


def read_scene_info(folder):
    """anim2d_scene.json lo escribe Anim2D_ExportSetup.js junto a la carpeta frames."""
    import json
    for d in (folder, os.path.dirname(folder.rstrip("/\\"))):
        fp = os.path.join(d, "anim2d_scene.json")
        if os.path.isfile(fp):
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
    return {}


def import_one_svg(path, scale, recenter=True):
    before = set(bpy.data.objects)
    bpy.ops.wm.grease_pencil_import_svg(filepath=path, scale=scale, recenter_bounds=recenter,
                                        use_scene_unit=False)
    new = [o for o in set(bpy.data.objects) - before if o.type == "GREASEPENCIL"]
    return new[0] if new else None


def remove_marks(drawing, max_size):
    """Quita los trazos diminutos cerrados (las marcas de pivote)."""
    idx = []
    for i, s in enumerate(drawing.strokes):
        pts = s.points
        if len(pts) > 6 or len(pts) < 3 or not s.cyclic:
            continue
        xs = [p.position.x for p in pts]
        zs = [p.position.z for p in pts]
        ys = [p.position.y for p in pts]
        size = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        if size <= max_size:
            idx.append(i)
    if idx:
        drawing.remove_strokes(indices=idx)
    return len(idx)


def setup_2d_environment(context, frame_wh, info):
    """Escena 2D: camara ortografica frontal, resolucion/fps de Harmony y espacio de trabajo 2D."""
    import math
    scene = context.scene
    # limpiar los objetos por defecto de una escena nueva
    for name in ("Cube", "Light"):
        o = bpy.data.objects.get(name)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)

    resx = int(info.get("resX", 0) or 0)
    resy = int(info.get("resY", 0) or 0)
    if resx > 0 and resy > 0:
        scene.render.resolution_x, scene.render.resolution_y = resx, resy
    elif frame_wh:
        scene.render.resolution_x = 1920
        scene.render.resolution_y = max(1, int(round(1920 * frame_wh[1] / frame_wh[0])))
    scene.render.resolution_percentage = 100
    fps = float(info.get("fps", 0) or 0)
    if fps > 0:
        scene.render.fps = int(round(fps))
        scene.render.fps_base = 1.0 if abs(fps - round(fps)) < 1e-3 else round(fps) / fps

    cam = bpy.data.objects.get("Harmony_Cam")
    if cam is None:
        cam_data = bpy.data.cameras.new("Harmony_Cam")
        cam = bpy.data.objects.new("Harmony_Cam", cam_data)
        scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    old = bpy.data.objects.get("Camera")
    if old is not None and old is not cam:
        bpy.data.objects.remove(old, do_unlink=True)
    cam.location = (0.0, -10.0, 0.0)
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    if frame_wh:
        aspect = scene.render.resolution_x / float(scene.render.resolution_y)
        cam.data.ortho_scale = max(frame_wh[0], frame_wh[1] * aspect)
    scene.camera = cam

    ws = bpy.data.workspaces.get("2D Animation")
    if ws is not None:
        try:
            context.window.workspace = ws
        except Exception:
            pass
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        space.region_3d.view_perspective = "CAMERA"


class IMPORT_OT_harmony_frames(Operator, ImportHelper):
    bl_idname = "import_scene.harmony_frames"
    bl_label = "Harmony SVG frames (carpeta)"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".svg"
    filter_glob: StringProperty(default="*.svg", options={"HIDDEN"})
    directory: StringProperty(subtype="DIR_PATH")
    filepath: StringProperty(subtype="FILE_PATH", options={"HIDDEN"})

    start_frame: IntProperty(name="Fotograma inicial", default=1, min=0)
    import_scale: FloatProperty(name="Escala", default=10.0, min=0.0001)
    remove_pivots: BoolProperty(name="Quitar marcas de pivote", default=True)
    pivot_max_size: FloatProperty(
        name="Tamaño máx. marca", default=0.08, min=0.0001,
        description="Trazos cerrados más pequeños que esto (unidades Blender) se consideran marcas")
    collection_name: StringProperty(name="Colección", default="Harmony")
    match_harmony: BoolProperty(
        name="Respetar encuadre de Harmony", default=True,
        description="Cada SVG es el encuadre de la cámara de Harmony: se importa sin recentrar, a su "
                    "tamaño real y centrado en el origen. Desactívalo para alinear con las marcas de pivote")
    setup_2d: BoolProperty(name="Preparar entorno 2D (cámara, resolución, fps)", default=True)

    def execute(self, context):
        folder = self.directory or os.path.dirname(self.filepath)
        if not os.path.isdir(folder):
            self.report({"ERROR"}, "Carpeta no válida")
            return {"CANCELLED"}
        groups = group_files(folder)
        if not groups:
            self.report({"ERROR"}, "No hay SVG 'nombre-0001.svg' en la carpeta")
            return {"CANCELLED"}

        coll = bpy.data.collections.get(self.collection_name)
        if coll is None:
            coll = bpy.data.collections.new(self.collection_name)
            context.scene.collection.children.link(coll)

        sample = next(iter(groups.values()))[0][1]
        size = svg_size_m(sample) if self.match_harmony else None
        frame_wh = None
        if size:
            frame_wh = (size[0] * self.import_scale, size[1] * self.import_scale)
        first_all = min(lst[0][0] for lst in groups.values())
        last_frame = self.start_frame
        total = sum(len(v) for v in groups.values())
        wm = context.window_manager
        wm.progress_begin(0, total)
        done = 0
        removed = 0

        for lname, files in sorted(groups.items()):
            master = self._make_master(context, lname, coll)
            # Plano de dibujo XZ: Y siempre 0 (grease_pencil_add coloca el objeto en el cursor 3D y
            # puede alinearlo con la vista, lo que dejaba Y distinto de cero)
            master.rotation_euler = (0.0, 0.0, 0.0)
            master.delta_location = (0.0, 0.0, 0.0)
            if frame_wh:
                # origen del SVG = esquina superior izquierda: centrar el encuadre en el origen
                master.location = (-frame_wh[0] / 2.0, 0.0, frame_wh[1] / 2.0)
            else:
                master.location = (0.0, 0.0, 0.0)
            layer = master.data.layers[0]
            prev_hash = None
            for num, path in files:
                done += 1
                wm.progress_update(done)
                h = sha1_file(path)
                if h == prev_hash:
                    continue  # hold: el dibujo anterior sigue expuesto
                prev_hash = h
                frame = self.start_frame + (num - first_all)
                tmp = import_one_svg(path, self.import_scale, recenter=frame_wh is None)
                if tmp is None:
                    continue
                tframe = tmp.data.layers[0].frames[0]
                drawing = tframe.drawing
                if self.remove_pivots:
                    removed += remove_marks(drawing, self.pivot_max_size)
                if frame in [f.frame_number for f in layer.frames]:
                    layer.frames.remove(frame)
                layer.frames.new(frame).drawing = drawing
                bpy.data.objects.remove(tmp, do_unlink=True)
                last_frame = max(last_frame, self.start_frame + (files[-1][0] - first_all))
            last_frame = max(last_frame, self.start_frame + (files[-1][0] - first_all))

        wm.progress_end()
        if self.setup_2d:
            setup_2d_environment(context, frame_wh, read_scene_info(folder))
        context.scene.frame_start = self.start_frame
        context.scene.frame_end = last_frame
        context.scene.frame_set(self.start_frame)
        self.report({"INFO"}, "Importadas %d capa(s), %d archivos, %d marcas quitadas"
                    % (len(groups), total, removed))
        return {"FINISHED"}

    def _make_master(self, context, name, coll):
        old = bpy.data.objects.get(name)
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        bpy.ops.object.grease_pencil_add(type="EMPTY")
        obj = context.active_object
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        coll.objects.link(obj)
        obj.name = name
        obj.data.name = name
        if not obj.data.layers:
            obj.data.layers.new(name)
        else:
            obj.data.layers[0].name = name
        return obj


def menu_func_import(self, context):
    self.layout.operator(IMPORT_OT_harmony_frames.bl_idname, text="Harmony SVG frames (carpeta)")



# --- modulos incrustados (el add-on es un unico archivo) ---
def _embed():
    import sys, types, zlib, base64
    for name, data in (("harmony_xstage", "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"), ("harmony_scene_to_blend", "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")):
        if name in sys.modules:
            continue
        m = types.ModuleType(name)
        m.__file__ = __file__
        sys.modules[name] = m
        exec(compile(zlib.decompress(base64.b64decode(data)).decode("utf-8"), name + ".py", "exec"), m.__dict__)
_embed()


def register():
    bpy.utils.register_class(IMPORT_OT_harmony_frames)
    try:
        import harmony_scene_to_blend as _hs
        _hs.register()
    except Exception as e:
        print("[harmony] escena xstage no disponible:", e)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)


def unregister():
    try:
        import harmony_scene_to_blend as _hs
        _hs.unregister()
    except Exception:
        pass
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.utils.unregister_class(IMPORT_OT_harmony_frames)


if __name__ == "__main__":
    register()


def _cli():
    """blender --python harmony_gp_import.py -- <carpeta_frames>  (abre Blender con todo montado)"""
    import sys
    if "--" not in sys.argv:
        return
    args = sys.argv[sys.argv.index("--") + 1:]
    if not args:
        return
    folder = args[0]

    def run():
        try:
            register()
        except Exception:
            pass
        bpy.ops.import_scene.harmony_frames(directory=folder + "/", filepath=os.path.join(folder, "x.svg"))
        return None

    bpy.app.timers.register(run, first_interval=0.5)


_cli()
