# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Lector del .xstage de Toon Boom Harmony (XML). Sin dependencias de Blender.

Extrae: ajustes de escena (fps, resolucion, fotogramas), elementos y dibujos, timing por columna,
animacion de pegs/capas/camara (columnas bezier y trayectorias 3D) y el orden de apilado que sale del
arbol de nodos (composites, grupos, multiport).

Limitaciones (v1): las curvas bezier se interpolan linealmente (con tramos constantes); las trayectorias
3D se interpolan en linea recta entre sus puntos fijados en el tiempo (se ignora la curva de velocidad);
no se evalua la rotacion 3D, el sesgo (skew) ni los efectos.
"""
import math
import re
import xml.etree.ElementTree as ET

DRAWING_UNITS_PER_FIELD = 2500.0 / 6.0   # 12 campos = 5000 unidades de dibujo (a verificar con tu escena)


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def parse_frames(spec):
    """'1-15' / '1,16,32' / '2,15-20' -> lista de enteros."""
    out = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            a, b = part.split("-", 1) if not part.startswith("-") else (part, part)
            try:
                out.extend(range(int(a), int(b) + 1))
            except ValueError:
                pass
        else:
            try:
                out.append(int(part))
            except ValueError:
                pass
    return out


class Column:
    def __init__(self, el):
        self.name = el.get("name")
        self.type = el.get("type")
        self.el = el
        self.keys = []        # (frame, value, const_after)  tipo 3
        self.path = []        # (frame, (x, y, z))           tipo 2
        self.exposures = {}   # frame -> drawing name        tipo 0
        self.element_id = el.get("id")
        if self.type == "3":
            pts = el.find("points")
            if pts is not None:
                for p in pts.findall("pt"):
                    val = _f(p.get("y"))
                    const = p.get("constSeg") == "true"
                    for fr in parse_frames(p.get("x", "")):
                        self.keys.append((fr, val, const))
                self.keys.sort(key=lambda k: k[0])
        elif self.type == "2":
            p3 = el.find("path3D/points")
            if p3 is not None:
                for p in p3.findall("pt"):
                    v = [_f(x) for x in str(p.get("val", "0,0,0")).split(",")]
                    while len(v) < 3:
                        v.append(0.0)
                    self.path.append((int(_f(p.get("lockedInTime"), 1)), tuple(v[:3])))
                self.path.sort(key=lambda k: k[0])
        elif self.type == "0":
            for seq in el.findall("elementSeq"):
                name = seq.get("val")
                for fr in parse_frames(seq.get("exposures", "")):
                    self.exposures[fr] = name

    def value(self, frame, default=0.0):
        if not self.keys:
            return default
        keys = self.keys
        if frame <= keys[0][0]:
            return keys[0][1]
        if frame >= keys[-1][0]:
            return keys[-1][1]
        prev = keys[0]
        for k in keys[1:]:
            if k[0] >= frame:
                if k[0] == frame:
                    return k[1]
                if prev[2]:
                    return prev[1]
                t = (frame - prev[0]) / float(k[0] - prev[0])
                return prev[1] + (k[1] - prev[1]) * t
            prev = k
        return keys[-1][1]

    def position(self, frame):
        if not self.path:
            return (0.0, 0.0, 0.0)
        pts = self.path
        if frame <= pts[0][0]:
            return pts[0][1]
        if frame >= pts[-1][0]:
            return pts[-1][1]
        prev = pts[0]
        for k in pts[1:]:
            if k[0] >= frame:
                t = (frame - prev[0]) / float(max(1, k[0] - prev[0]))
                return tuple(prev[1][i] + (k[1][i] - prev[1][i]) * t for i in range(3))
            prev = k
        return pts[-1][1]

    def drawing_at(self, frame):
        return self.exposures.get(frame)


class Node:
    def __init__(self, el, group_path, scene):
        self.el = el
        self.name = el.get("name")
        self.type = el.tag == "group" and "GROUP" or el.get("type")
        self.group_path = group_path
        self.path = (group_path + "/" if group_path else "") + self.name
        self.scene = scene
        self.attrs = el.find("attrs")
        self.disabled = False
        opts = el.find("options/disabled")
        if opts is not None and opts.get("val") == "true":
            self.disabled = True
        self.children = {}     # solo grupos
        self.links = []        # enlaces internos (solo grupos)

    # --- acceso a atributos -------------------------------------------------
    def _attr(self, *path):
        e = self.attrs
        for p in path:
            if e is None:
                return None
            e = e.find(p)
        return e

    def num(self, frame, *path, default=0.0):
        e = self._attr(*path)
        if e is None:
            return default
        col = e.get("col")
        if col and col in self.scene.columns:
            return self.scene.columns[col].value(frame, _f(e.get("val"), default))
        return _f(e.get("val"), default)

    def column_name(self, *path):
        e = self._attr(*path)
        return e.get("col") if e is not None else None

    def position(self, frame):
        """(x, y, z) en campos. 'position' (pegs/capas) + 'offset' (capas)."""
        out = [0.0, 0.0, 0.0]
        for block in ("position", "offset"):
            if self._attr(block) is None:
                continue
            path_col = self.column_name(block, "attr3dpath")
            sep = self._attr(block, "separate")
            separate = sep is None or sep.get("val") != "false"
            if not separate and path_col and path_col in self.scene.columns:
                p = self.scene.columns[path_col].position(frame)
                for i in range(3):
                    out[i] += p[i]
            else:
                for i, ax in enumerate("xyz"):
                    out[i] += self.num(frame, block, ax)
        return tuple(out)

    def scale(self, frame):
        sep = self._attr("scale", "separate")
        if sep is not None and sep.get("val") == "false":
            s = self.num(frame, "scale", "xy", default=1.0)
            return (s, s, self.num(frame, "scale", "z", default=1.0))
        return (self.num(frame, "scale", "x", default=1.0),
                self.num(frame, "scale", "y", default=1.0),
                self.num(frame, "scale", "z", default=1.0))

    def angle(self, frame):
        if self._attr("angle") is not None:
            return self.num(frame, "angle")
        return self.num(frame, "rotation", "anglez")

    def pivot(self, frame):
        return (self.num(frame, "pivot", "x"), self.num(frame, "pivot", "y"))

    def local_matrix(self, frame):
        """Matriz 2D afin 3x3 (campos) = T(pos) * T(pivot) * R * S * T(-pivot)."""
        x, y, _ = self.position(frame)
        sx, sy, _ = self.scale(frame)
        a = math.radians(self.angle(frame))
        px, py = self.pivot(frame)
        c, s = math.cos(a), math.sin(a)
        rs = [[c * sx, -s * sy, 0.0], [s * sx, c * sy, 0.0], [0.0, 0.0, 1.0]]
        tx = x + px - (rs[0][0] * px + rs[0][1] * py)
        ty = y + py - (rs[1][0] * px + rs[1][1] * py)
        return [[rs[0][0], rs[0][1], tx], [rs[1][0], rs[1][1], ty], [0.0, 0.0, 1.0]]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def decompose(m):
    """(tx, ty, rot_deg, sx, sy)"""
    sx = math.hypot(m[0][0], m[1][0])
    sy = math.hypot(m[0][1], m[1][1])
    rot = math.degrees(math.atan2(m[1][0], m[0][0]))
    return m[0][2], m[1][2], rot, sx, sy


class Layer:
    """Una capa de dibujo lista para Blender."""
    def __init__(self, node, order):
        self.node = node
        self.order = order
        self.parents = []       # nodos PEG, del mas cercano a la capa hacia la raiz
        self.element = None     # dict(name, folder)
        self.column = None


class HarmonyScene:
    def __init__(self, path):
        self.path = path
        root = ET.parse(path).getroot()
        self.root = root
        opts = root.find("options")
        res = opts.find("resolution").get("size", "1920,1080").split(",")
        self.res_x, self.res_y = int(res[0]), int(res[1])
        self.fps = _f(opts.find("framerate").get("val"), 24.0) if opts.find("framerate") is not None else 24.0
        self.elements = {}
        for e in root.find("elements"):
            self.elements[e.get("id")] = {
                "id": e.get("id"), "name": e.get("elementName"), "folder": e.get("elementFolder") or e.get("elementName"),
                "drawings": [d.get("name") for d in e.findall("drawings/dwg")],
            }
        sc = root.find("scenes/scene")
        self.name = sc.get("name")
        self.frame_start = int(sc.get("startFrame", "1"))
        self.frame_stop = int(sc.get("stopFrame", sc.get("nbframes", "1")))
        self.columns = {c.get("name"): Column(c) for c in sc.find("columns")}
        self.sound = []
        for c in sc.find("columns"):
            if c.get("type") == "1":
                for s in c.findall("soundSequence"):
                    self.sound.append({"name": s.get("name"), "start": int(s.get("startFrame")), "stop": int(s.get("stopFrame"))})
        self.top = self._load_group(sc.find("rootgroup"), "")
        self.camera = self._find_type(self.top, "CAMERA")

    # --- carga del arbol --------------------------------------------------------
    def _load_group(self, g, path):
        grp = Node(g, path, self) if path or g.tag == "group" else Node.__new__(Node)
        if grp.__class__ is Node and not hasattr(grp, "children"):
            grp.children = {}
        if not hasattr(grp, "children") or grp.children is None:
            grp.children = {}
        grp.links = [dict(l.attrib) for l in (g.find("linkedlist") or [])] if g.find("linkedlist") is not None else []
        grp.nodes_order = []
        nl = g.find("nodeslist")
        if nl is not None:
            for n in nl:
                if n.tag == "group":
                    sub = self._load_group(n, (path + "/" if path else "") + n.get("name"))
                    sub.name = n.get("name")
                    grp.children[sub.name] = sub
                else:
                    node = Node(n, path, self)
                    grp.children[node.name] = node
        grp.group_path = path
        if not hasattr(grp, "type"):
            grp.type = "GROUP"
        return grp

    def _find_type(self, grp, typ):
        for n in grp.children.values():
            if n.type == typ:
                return n
            if n.type == "GROUP":
                r = self._find_type(n, typ)
                if r is not None:
                    return r
        return None

    # --- topologia -----------------------------------------------------------
    @staticmethod
    def _inputs(grp, name):
        """Enlaces que entran a 'name' dentro del grupo: [(inport, linkdict)] ordenados."""
        res = []
        for l in grp.links:
            if l.get("in") == name:
                res.append((int(l.get("inport", "0")), l))
        res.sort(key=lambda t: t[0])
        return res

    def _parents_of(self, grp, node, outer_ctx):
        """Cadena de pegs que afectan a 'node' (cercano -> raiz)."""
        chain = []
        seen = set()
        cur = node
        cur_grp = grp
        ctx = outer_ctx
        while True:
            ins = self._inputs(cur_grp, cur.name)
            nxt = None
            for port, l in ins:
                src = cur_grp.children.get(l["out"])
                if src is None:
                    continue
                if src.type == "PEG":
                    nxt = (cur_grp, src, ctx)
                    break
                if src.type == "MULTIPORT_IN" and ctx is not None:
                    outer_grp, group_node, outer_ctx2 = ctx
                    outport = int(l.get("outport", "0"))
                    for p2, l2 in self._inputs(outer_grp, group_node.name):
                        if p2 == outport:
                            s2 = outer_grp.children.get(l2["out"])
                            if s2 is not None and s2.type == "PEG":
                                nxt = (outer_grp, s2, outer_ctx2)
                                break
                    if nxt:
                        break
            if nxt is None:
                break
            cur_grp, cur, ctx = nxt
            if cur.path in seen:
                break
            seen.add(cur.path)
            chain.append(cur)
        return chain

    def layers(self, include_disabled=False):
        """Capas READ en orden de apilado (de atras hacia delante)."""
        out = []
        top = self.top
        final = None
        for n in top.children.values():
            if n.type == "DISPLAY":
                ins = self._inputs(top, n.name)
                if ins:
                    final = top.children.get(ins[0][1]["out"])
        if final is None:
            for n in top.children.values():
                if n.type == "WRITE":
                    ins = self._inputs(top, n.name)
                    if ins:
                        final = top.children.get(ins[0][1]["out"])

        def visit(grp, node, ctx, seen):
            if node is None or node.path in seen:
                return
            seen = seen | {node.path}
            if node.type == "READ":
                if node.disabled and not include_disabled:
                    return
                lay = Layer(node, len(out))
                lay.parents = self._parents_of(grp, node, ctx)
                col_name = node.column_name("drawing", "element")
                lay.column = self.columns.get(col_name) if col_name else None
                if lay.column is not None and lay.column.element_id in self.elements:
                    lay.element = self.elements[lay.column.element_id]
                out.append(lay)
            elif node.type == "COMPOSITE" or node.type == "GROUP" and False:
                for port, l in self._inputs(grp, node.name):
                    visit(grp, grp.children.get(l["out"]), ctx, seen)
            elif node.type == "GROUP":
                if node.disabled and not include_disabled:
                    return                      # grupo desactivado: no se ve nada de lo que contiene
                # entrar al grupo por su Multi-Port-Out
                mo = next((c for c in node.children.values() if c.type == "MULTIPORT_OUT"), None)
                if mo is not None:
                    for port, l in self._inputs(node, mo.name):
                        visit(node, node.children.get(l["out"]), (grp, node, ctx), seen)
            elif node.type in ("PEG", "MULTIPORT_IN", "WRITE", "DISPLAY", "CAMERA"):
                return
            else:  # efectos u otros nodos con una entrada: seguir hacia atras
                for port, l in self._inputs(grp, node.name):
                    visit(grp, grp.children.get(l["out"]), ctx, seen)

        visit(top, final, None, frozenset())
        for i, lay in enumerate(out):
            lay.order = i
        return out

    # --- transformaciones ------------------------------------------------------
    def layer_matrix(self, layer, frame):
        m = layer.node.local_matrix(frame)
        for p in layer.parents:
            if not p.disabled:
                m = mat_mul(p.local_matrix(frame), m)
        return m

    def layer_z(self, layer, frame):
        z = layer.node.position(frame)[2]
        for p in layer.parents:
            if not p.disabled:
                z += p.position(frame)[2]
        return z

    def exposure_changes(self, layer):
        """[(frame, drawing)] solo donde cambia el dibujo (hold implicito)."""
        if layer.column is None:
            return []
        out, prev = [], None
        for f in range(self.frame_start, self.frame_stop + 1):
            d = layer.column.drawing_at(f)
            if d != prev:
                out.append((f, d))
                prev = d
        return out

    def camera_state(self, frame):
        """Camara efectiva: nodo CAMERA + cadena de pegs que lo mueven (Camera_Peg)."""
        cam = self.camera
        if cam is None:
            return {"x": 0.0, "y": 0.0, "z": 12.0, "angle": 0.0}
        x, y, z = cam.position(frame)
        z = z or 12.0
        m = cam.local_matrix(frame)
        try:
            chain = self._parents_of(self.top, cam, None)
        except Exception:
            chain = []
        for p in chain:
            if not p.disabled:
                m = mat_mul(p.local_matrix(frame), m)
                z += p.position(frame)[2]
        tx, ty, rot, sx, sy = decompose(m)
        sc = (sx + sy) / 2.0 or 1.0
        return {"x": tx, "y": ty, "z": z * sc, "angle": rot}
