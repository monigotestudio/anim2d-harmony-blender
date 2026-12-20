# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Construye un .blend desde cero a partir de una escena de Harmony (.xstage) + sus dibujos en SVG.

Uso dentro de Blender (Text editor) o por linea de comandos:
    blender -b --python harmony_scene_to_blend.py -- <escena.xstage> <carpeta_dibujos> <salida.blend> [--disabled]

<carpeta_dibujos> la crea Anim2D_ExportDrawings.js en Harmony: <carpeta>/<elemento>/<dibujo>.svg
(SVG en coordenadas del modelo, sin camara ni pegs). Lo demas (timing, pegs, camara, orden) sale del .xstage.

Convencion: 1 campo de Harmony = 1 unidad de Blender. Plano XZ, la camara mira hacia +Y; la profundidad Z de Harmony
es -Y en Blender.
"""
import math
import os
import re
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import harmony_xstage as hx  # noqa: E402

SVG_PX_M = 0.0254 / 96.0              # un px de SVG en metros para el importador nativo
VB_HALF = 20000.0                     # los SVG que escribe Harmony usan viewBox -R..R en unidades de dibujo
IMPORT_SCALE = (1.0 / hx.DRAWING_UNITS_PER_FIELD) / SVG_PX_M
STACK_EPS = 0.002                     # separacion en profundidad entre capas para el orden de apilado


def safe(name):
    return re.sub(r"[^A-Za-z0-9_\-.]", "_", str(name))


def import_svg(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.grease_pencil_import_svg(filepath=path, scale=IMPORT_SCALE, recenter_bounds=False, use_scene_unit=False)
    new = [o for o in set(bpy.data.objects) - before if o.type == "GREASEPENCIL"]
    return new[0] if new else None


def sparse_keys(samples, eps=1e-6):
    """[(frame, valores)] -> solo los fotogramas donde algo cambia (y los de alrededor, para mantener las pausas)."""
    n = len(samples)
    out = []
    def same(a, b):
        return all(abs(x - y) <= eps for x, y in zip(a, b))
    for i, (f, v) in enumerate(samples):
        if i == 0 or i == n - 1:
            out.append((f, v))
            continue
        if not same(v, samples[i - 1][1]) or not same(v, samples[i + 1][1]):
            out.append((f, v))
    return out


def key_transform(obj, frame, tx, ty, rot_deg, sx, sy, depth_y):
    obj.location = (tx, depth_y, ty)
    obj.rotation_euler = (0.0, math.radians(-rot_deg), 0.0)
    obj.scale = (sx, 1.0, sy)
    obj.keyframe_insert("location", frame=frame)
    obj.keyframe_insert("rotation_euler", frame=frame)
    obj.keyframe_insert("scale", frame=frame)


def build(xstage, drawings_dir, out_blend=None, include_disabled=False, log=print, fresh=True):
    scene_h = hx.HarmonyScene(xstage)
    if fresh:
        if bpy.app.background:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        else:
            # dentro de una sesion interactiva NO se puede reiniciar Blender (cierra el programa):
            # se vacia la escena a mano
            for o in list(bpy.data.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            for coll in (bpy.data.grease_pencils, bpy.data.cameras, bpy.data.lights, bpy.data.meshes,
                         bpy.data.actions, bpy.data.collections):
                for d in list(coll):
                    if d.users == 0 or coll is bpy.data.collections:
                        try:
                            coll.remove(d)
                        except Exception:
                            pass
    scn = bpy.context.scene
    scn.render.resolution_x, scn.render.resolution_y = scene_h.res_x, scene_h.res_y
    scn.render.resolution_percentage = 100
    fps = scene_h.fps
    scn.render.fps = int(round(fps))
    scn.render.fps_base = 1.0 if abs(fps - round(fps)) < 1e-6 else round(fps) / fps
    scn.frame_start, scn.frame_end = scene_h.frame_start, scene_h.frame_stop
    scn.frame_set(scene_h.frame_start)

    coll = bpy.data.collections.new("Harmony")
    scn.collection.children.link(coll)

    layers = scene_h.layers(include_disabled=include_disabled)
    frames = list(range(scene_h.frame_start, scene_h.frame_stop + 1))
    report = {"layers": 0, "drawings": 0, "missing": []}
    cache = {}

    for lay in layers:
        node = lay.node
        if lay.element is None or lay.column is None:
            continue
        exposures = scene_h.exposure_changes(lay)
        if not [e for e in exposures if e[1]]:
            continue   # capa sin dibujos expuestos (efectos, etc.)

        # Un unico objeto Grease Pencil por capa: el movimiento (capa + pegs) va en el propio objeto
        gp_data = bpy.data.grease_pencils.new(safe(node.name))
        gp = bpy.data.objects.new(safe(node.name), gp_data)
        coll.objects.link(gp)
        samples = []
        for f in frames:
            m = scene_h.layer_matrix(lay, f)
            tx, ty, rot, sx, sy = hx.decompose(m)
            z = scene_h.layer_z(lay, f)
            samples.append((f, (tx, ty, rot, sx, sy, -z - lay.order * STACK_EPS)))
        for f, v in sparse_keys(samples):
            key_transform(gp, f, *v)
        gp_layer = gp_data.layers.new(node.name)
        # el SVG usa viewBox -R..R: llevar el origen del dibujo al origen del objeto (offset de la capa GP)
        k = 1.0 / hx.DRAWING_UNITS_PER_FIELD
        gp_layer.translation = (-VB_HALF * k, 0.0, VB_HALF * k)

        for fr, dname in exposures:
            if not dname:
                # hueco: frame vacio
                if fr in [x.frame_number for x in gp_layer.frames]:
                    gp_layer.frames.remove(fr)
                gp_layer.frames.new(fr)
                continue
            svg = os.path.join(drawings_dir, lay.element["folder"], safe(dname) + ".svg")
            if not os.path.isfile(svg):
                report["missing"].append(svg)
                if fr not in [x.frame_number for x in gp_layer.frames]:
                    gp_layer.frames.new(fr)
                continue
            if svg not in cache:
                tmp = import_svg(svg)
                if tmp is None:
                    report["missing"].append(svg)
                    continue
                try:
                    cache[svg] = tmp.data.layers[0].frames[0].drawing
                    tmp.data.use_fake_user = True    # que el dibujo compartido sobreviva al guardar
                except (IndexError, KeyError):
                    cache[svg] = None                # SVG sin trazos: dibujo en blanco
                    bpy.data.grease_pencils.remove(tmp.data)
                    tmp = None
                if tmp is not None:
                    bpy.data.objects.remove(tmp, do_unlink=True)
                report["drawings"] += 1
            if fr in [x.frame_number for x in gp_layer.frames]:
                gp_layer.frames.remove(fr)
            nf = gp_layer.frames.new(fr)
            if cache[svg] is not None:
                nf.drawing = cache[svg]
        report["layers"] += 1

    # Camara: perspectiva, 12 campos de ancho a la distancia de camara de Harmony
    cam_data = bpy.data.cameras.new("Harmony_Cam")
    cam = bpy.data.objects.new("Harmony_Cam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.sensor_fit = "HORIZONTAL"
    st0 = scene_h.camera_state(scene_h.frame_start)
    cam_data.angle_x = 2.0 * math.atan((4.5 * scene_h.res_x / scene_h.res_y) / max(0.1, st0["z"]))
    csamples = []
    for f in frames:
        st = scene_h.camera_state(f)
        csamples.append((f, (round(st["x"], 6), round(st["y"], 6), round(st["z"], 6), round(st["angle"], 6))))
    for f, (cx, cy, cz, ca) in sparse_keys(csamples):
        cam.location = (cx, -cz, cy)
        cam.rotation_euler = (math.radians(90.0), math.radians(-ca), 0.0)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

    # Audio de la escena (solo se anade el aviso: el .wav se enlaza a mano si existe)
    for s in scene_h.sound:
        wav = os.path.join(os.path.dirname(xstage), "audio", s["name"])
        if os.path.isfile(wav) and scn.sequence_editor is None:
            scn.sequence_editor_create()
        if os.path.isfile(wav):
            try:
                se = scn.sequence_editor
                coll = se.strips if hasattr(se, "strips") else se.sequences
                coll.new_sound(s["name"], wav, 1, s["start"])
            except Exception as e:
                log("Audio no importado: %s" % e)

    # Espacio de trabajo: vista de camara
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                for sp in area.spaces:
                    if sp.type == "VIEW_3D":
                        sp.region_3d.view_perspective = "CAMERA"

    if out_blend:
        bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    log("Capas: %d, dibujos importados: %d, SVG que faltan: %d -> %s"
        % (report["layers"], report["drawings"], len(report["missing"]), out_blend))
    return report


class IMPORT_OT_harmony_scene(bpy.types.Operator):
    """Reconstruye la escena de Harmony (.xstage + dibujos SVG exportados) en esta sesion"""
    bl_idname = "import_scene.harmony_xstage"
    bl_label = "Importar escena de Harmony"
    bl_options = {"REGISTER", "UNDO"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*", options={"HIDDEN"})
    include_disabled: bpy.props.BoolProperty(name="Incluir capas desactivadas", default=False)
    new_file: bpy.props.BoolProperty(name="Empezar de cero (vaciar la escena actual)", default=True)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        xs = self.filepath
        if os.path.isdir(xs):
            xs = os.path.join(xs, "x")
        if not xs.lower().endswith(".xstage"):
            # vale cualquier archivo de la carpeta de la escena: se busca el .xstage
            folder = os.path.dirname(xs)
            cands = sorted(f for f in os.listdir(folder) if f.lower().endswith(".xstage"))
            if not cands:
                self.report({"ERROR"}, "No hay ningun .xstage en %s" % folder)
                return {"CANCELLED"}
            xs = os.path.join(folder, cands[0])
        drw = os.path.join(os.path.dirname(xs), "anim2d_drawings")
        if not os.path.isfile(xs):
            self.report({"ERROR"}, "Elige un archivo .xstage")
            return {"CANCELLED"}
        if not os.path.isdir(drw):
            self.report({"ERROR"}, "Falta la carpeta anim2d_drawings junto al .xstage. "
                        "En Harmony pulsa antes el boton Anim2D_ExportDrawings.")
            return {"CANCELLED"}
        try:
            rep = build(xs, drw, None, include_disabled=self.include_disabled,
                        log=lambda m: self.report({"INFO"}, m), fresh=self.new_file)
        except Exception as e:
            self.report({"ERROR"}, "Error: %s" % e)
            return {"CANCELLED"}
        if rep["missing"]:
            self.report({"WARNING"}, "%d dibujos sin SVG (revisa la exportacion)" % len(rep["missing"]))
        return {"FINISHED"}


def _menu(self, context):
    self.layout.operator(IMPORT_OT_harmony_scene.bl_idname, text="Escena de Harmony (.xstage)")


def register():
    try:
        bpy.utils.register_class(IMPORT_OT_harmony_scene)
    except ValueError:
        pass
    bpy.types.TOPBAR_MT_file_import.append(_menu)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(_menu)
    bpy.utils.unregister_class(IMPORT_OT_harmony_scene)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 3:
        print(__doc__)
        return
    build(argv[0], argv[1], argv[2], include_disabled="--disabled" in argv)


if __name__ == "__main__":
    if "--" in sys.argv and len(sys.argv[sys.argv.index("--") + 1:]) >= 3:
        main()
    else:
        register()
