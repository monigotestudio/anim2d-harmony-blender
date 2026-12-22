// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim2D_ExportDrawings.js - Toon Boom Harmony (QtScript, ES5)
 *
 * Exporta CADA dibujo de las capas de dibujo (READ) de la escena como SVG, en coordenadas del
 * modelo (sin camara ni pegs). Escribe:
 *     <escena>/anim2d_drawings/<carpeta del elemento>/<nombre del dibujo>.svg
 *     <escena>/anim2d_drawings/calib.txt   (diagnostico de unidades para afinar la camara)
 * Despues, harmony_scene_to_blend.py lee el .xstage + esta carpeta y construye el .blend.
 *
 * Contrato con el lado de Blender (no cambiar sin cambiar harmony_scene_to_blend.py):
 *   - viewBox = -half..half en unidades de dibujo de Harmony, origen del dibujo en el centro;
 *   - eje Y hacia arriba (grupo con scale(1 -1));
 *   - nombres de carpeta y archivo pasados por a2dxSafe (misma regla que safe() en Python).
 *
 * Escrito sobre la API publica de scripting de Harmony (Drawing.getData, column, node, element).
 * Limitaciones: grosor de linea variable -> grosor medio; texturas -> gris; degradados -> color
 * del primer punto del degradado. */

var A2D_DRAW = {
    folder: "anim2d_drawings",
    half: 20000,          // debe coincidir con VB_HALF en harmony_scene_to_blend.py
    skipPrefix: "A2D_",
    decimals: 3,          // decimales en las coordenadas (unidades de dibujo)
    textureColor: "#808080",
    defaultStroke: "#000000",
    defaultWidth: 2
};

/* ---------- utilidades ---------- */

function a2dxLog(m) { MessageLog.trace("[Anim2D] " + m); }

// Misma regla que safe() en harmony_scene_to_blend.py
function a2dxSafe(s) { return String(s).replace(/[^A-Za-z0-9_\-.]/g, "_"); }

var A2D_POW = Math.pow(10, A2D_DRAW.decimals);
function a2dxNum(v) {
    var r = Math.round(Number(v) * A2D_POW) / A2D_POW;
    if (r === 0 || isNaN(r)) { return "0"; }      // evita "-0" y NaN
    return String(r);
}
function a2dxXY(p) { return a2dxNum(p.x) + " " + a2dxNum(p.y); }

function a2dxByte(v) {
    var n = Math.max(0, Math.min(255, Math.round(Number(v) || 0)));
    return (n < 16 ? "0" : "") + n.toString(16);
}
function a2dxHex(c) { return "#" + a2dxByte(c.r) + a2dxByte(c.g) + a2dxByte(c.b); }
function a2dxAlpha(c) {
    var a = (c && c.a !== undefined) ? Number(c.a) / 255 : 1;
    return Math.max(0, Math.min(1, a));
}

/* ---------- geometria ---------- */

/* Un segmento desde el punto actual hasta `end` con los puntos de control `ctrl`
 * (los puntos fuera de curva acumulados): 0 -> recta, 1 -> cuadratica, 2 -> cubica.
 * Con 3 o mas se encadenan cuadraticas con puntos intermedios implicitos. */
function a2dxSegment(out, ctrl, end) {
    var k;
    if (ctrl.length === 0) {
        out.push("L" + a2dxXY(end));
    } else if (ctrl.length === 1) {
        out.push("Q" + a2dxXY(ctrl[0]) + " " + a2dxXY(end));
    } else if (ctrl.length === 2) {
        out.push("C" + a2dxXY(ctrl[0]) + " " + a2dxXY(ctrl[1]) + " " + a2dxXY(end));
    } else {
        for (k = 0; k < ctrl.length - 1; k++) {
            var mid = { x: (ctrl[k].x + ctrl[k + 1].x) / 2, y: (ctrl[k].y + ctrl[k + 1].y) / 2 };
            out.push("Q" + a2dxXY(ctrl[k]) + " " + a2dxXY(mid));
        }
        out.push("Q" + a2dxXY(ctrl[ctrl.length - 1]) + " " + a2dxXY(end));
    }
}

/* Lista de puntos de Harmony ({x, y, onCurve}) -> atributo d de SVG.
 * El primer y el ultimo punto se tratan siempre como puntos de la curva. No modifica la entrada. */
function a2dxPathData(points, closed) {
    var n = points ? points.length : 0;
    if (!n) { return ""; }
    var out = ["M" + a2dxXY(points[0])];
    var ctrl = [], i;
    for (i = 1; i < n; i++) {
        if (points[i].onCurve || i === n - 1) {
            a2dxSegment(out, ctrl, points[i]);
            ctrl = [];
        } else {
            ctrl.push(points[i]);
        }
    }
    if (closed) { out.push("Z"); }
    return out.join(" ");
}

/* ---------- colores y grosor ---------- */

function a2dxFindColor(drawing, id) {
    var cols = drawing.colors;
    if (!cols) { return null; }
    if (cols[id]) { return cols[id]; }
    for (var i = 0; i < cols.length; i++) {
        if (cols[i] && cols[i].colorId === id) { return cols[i]; }
    }
    return null;
}

// Devuelve {color, opacity} o null si el color no se puede usar como plano
function a2dxPaint(col, fallback) {
    if (!col) { return { color: fallback, opacity: 1 }; }
    if (col.isTexture) { return { color: A2D_DRAW.textureColor, opacity: 1 }; }
    if (col.gradient || (col.gradientData && col.gradientData.length)) {
        var stop = (col.gradientData && col.gradientData.length) ? col.gradientData[0] : null;
        return stop ? { color: a2dxHex(stop), opacity: a2dxAlpha(stop) } : { color: fallback, opacity: 1 };
    }
    return { color: a2dxHex(col), opacity: a2dxAlpha(col) };
}

// Harmony da el semi-grosor; SVG necesita el ancho total
function a2dxStrokeWidth(stroke, layer) {
    var th = stroke.thickness;
    if (th && th.constant !== undefined) { return 2 * Number(th.constant); }
    if (th && layer.thicknessPaths) {
        var tp = layer.thicknessPaths[th.thicknessPath];
        if (tp) { return Number(tp.minThickness) + Number(tp.maxThickness); }   // 2 * media
    }
    return A2D_DRAW.defaultWidth;
}

/* ---------- SVG ---------- */

function a2dxFillElement(drawing, contour) {
    var d = a2dxPathData(contour.path, true);
    if (!d) { return ""; }
    var holes = contour.holes || [], h;
    for (h = 0; h < holes.length; h++) {
        var hd = a2dxPathData(holes[h], true);
        if (hd) { d += " " + hd; }
    }
    var paint = a2dxPaint(a2dxFindColor(drawing, contour.colorId), A2D_DRAW.textureColor);
    var attrs = ' fill="' + paint.color + '"';
    if (paint.opacity < 1) { attrs += ' fill-opacity="' + a2dxNum(paint.opacity) + '"'; }
    if (holes.length) { attrs += ' fill-rule="evenodd"'; }
    return '<path' + attrs + ' d="' + d + '"/>';
}

function a2dxStrokeElement(drawing, stroke, layer) {
    if (stroke.invisible) { return ""; }
    var d = a2dxPathData(stroke.path, false);
    if (!d) { return ""; }
    var paint = a2dxPaint(a2dxFindColor(drawing, stroke.colorId), A2D_DRAW.defaultStroke);
    var attrs = ' fill="none" stroke="' + paint.color + '"';
    if (paint.opacity < 1) { attrs += ' stroke-opacity="' + a2dxNum(paint.opacity) + '"'; }
    attrs += ' stroke-width="' + a2dxNum(a2dxStrokeWidth(stroke, layer)) + '"' +
             ' stroke-linecap="round" stroke-linejoin="round"';
    return '<path' + attrs + ' d="' + d + '"/>';
}

/* Datos de Drawing.getData -> texto SVG completo */
function a2dxBuildSVG(drawing) {
    var H = A2D_DRAW.half;
    var body = [], a, l, k;
    var arts = drawing.arts || [];
    for (a = 0; a < arts.length; a++) {
        var layers = arts[a].layers || [];
        for (l = 0; l < layers.length; l++) {
            var layer = layers[l];
            var contours = layer.contours || [];
            for (k = 0; k < contours.length; k++) {
                var fe = a2dxFillElement(drawing, contours[k]);
                if (fe) { body.push("    " + fe); }
            }
            var strokes = layer.strokes || [];
            for (k = 0; k < strokes.length; k++) {
                var se = a2dxStrokeElement(drawing, strokes[k], layer);
                if (se) { body.push("    " + se); }
            }
        }
    }
    return '<?xml version="1.0" encoding="utf-8"?>\n' +
           '<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + (-H) + ' ' + (-H) + ' ' + (2 * H) + ' ' + (2 * H) + '">\n' +
           '  <g transform="scale(1 -1)">\n' +
           body.join("\n") + (body.length ? "\n" : "") +
           '  </g>\n' +
           '</svg>\n';
}

/* ---------- archivos ---------- */

function a2dxWriteText(path, text) {
    var f = new File(path);
    f.open(FileAccess.WriteOnly);      // WriteOnly sobrescribe el archivo si ya existe
    f.write(text);
    f.close();
}

function a2dxMkdirs(path) {
    var d = new Dir(path);
    if (d.exists) { return true; }
    try { d.mkdirs(); } catch (e1) { }
    if (new Dir(path).exists) { return true; }
    try { d.mkdir(path); } catch (e2) { }
    return new Dir(path).exists;
}

// Nombre de la carpeta del elemento (el mismo que usa el .xstage)
function a2dxElementFolder(n) {
    var id = node.getElementId(n);
    var f = "";
    try { f = String(element.folder(id)); } catch (e) { }
    f = f.replace(/[\/\\]+$/, "");
    f = f.substring(Math.max(f.lastIndexOf("/"), f.lastIndexOf("\\")) + 1);
    if (!f) { f = String(element.getNameById(id)); }
    return f;
}

/* ---------- calibracion ---------- */

function a2dxFindCamera() {
    var cam = "";
    try { cam = String(scene.getCameraName() || ""); } catch (e) { }
    if (!cam) {
        var cams = node.getNodes(["CAMERA"]);
        if (cams.length) { cam = cams[0]; }
    }
    return cam;
}

function a2dxCameraPeg(cam) {
    try {
        var src = node.srcNode(cam, 0);
        if (src && node.type(src) === "PEG") { return src; }
    } catch (e) { }
    return "";
}

/* Escribe calib.txt: unidades de la escena y transformaciones de la camara, su peg y dos capas
 * de ejemplo en el primer fotograma, el central y el ultimo. Sirve para fijar la unidad de las
 * posiciones de los pegs en harmony_xstage.py. */
function a2dxCalib(base, layers) {
    var out = [];
    function add(k, fn) { try { out.push(k + " = " + fn()); } catch (e) { out.push(k + " ERROR " + e); } }
    function P(p) { return "(" + p.x + ", " + p.y + (p.z !== undefined ? ", " + p.z : "") + ")"; }
    function M(m) {
        var r = [], i, j;
        for (i = 1; i <= 4; i++) {
            var row = [];
            for (j = 1; j <= 4; j++) { row.push(m["m" + i + j]); }
            r.push(row.join(" "));
        }
        return r.join(" | ");
    }
    var last = frame.numberOf();
    var frames = [1];
    if (last > 2) { frames.push(Math.round((1 + last) / 2)); }
    if (last > 1) { frames.push(last); }

    add("frames", function () { return last; });
    add("units XYZ", function () { return scene.numberOfUnitsX() + " " + scene.numberOfUnitsY() + " " + scene.numberOfUnitsZ(); });
    add("aspect XY", function () { return scene.unitsAspectRatioX() + " " + scene.unitsAspectRatioY(); });
    add("resolution", function () { return scene.currentResolutionX() + "x" + scene.currentResolutionY(); });
    add("toOGL(1,0)", function () { return P(scene.toOGL(new Point2d(1, 0))); });
    add("toOGL(0,1)", function () { return P(scene.toOGL(new Point2d(0, 1))); });
    add("toOGL3(0,0,1)", function () { return P(scene.toOGL(new Point3d(0, 0, 1))); });
    add("fromOGL(1000,0)", function () { return P(scene.fromOGL(new Point2d(1000, 0))); });
    add("fromOGL(0,1000)", function () { return P(scene.fromOGL(new Point2d(0, 1000))); });

    var cam = a2dxFindCamera();
    var probes = [];
    if (cam) {
        probes.push(cam);
        var peg = a2dxCameraPeg(cam);
        if (peg) { probes.push(peg); }
        add("camera", function () { return cam + (peg ? "  (peg: " + peg + ")" : ""); });
        add("camera fov", function () { return node.getAttr(cam, 1, "FOV").doubleValue(); });
    } else {
        out.push("camera = (no encontrada)");
    }
    var i, j;
    for (i = 0; i < layers.length && i < 2; i++) { probes.push(layers[i]); }

    for (i = 0; i < probes.length; i++) {
        for (j = 0; j < frames.length; j++) {
            (function (n, f) {
                add(n + " f" + f + " matrix", function () { return M(node.getMatrix(n, f)); });
                add(n + " f" + f + " pos", function () {
                    return node.getAttr(n, f, "POSITION.X").doubleValue() + ", " +
                           node.getAttr(n, f, "POSITION.Y").doubleValue() + ", " +
                           node.getAttr(n, f, "POSITION.Z").doubleValue();
                });
                add(n + " f" + f + " coord", function () { return P(node.coordAtFrame(n, f)); });
            })(probes[i], frames[j]);
        }
    }
    if (layers.length) {
        add(layers[0] + " f1 box", function () {
            var b = Drawing.getData({ drawing: { node: layers[0], frame: 1 } }).box;
            return b.x0 + "," + b.y0 + " .. " + b.x1 + "," + b.y1;
        });
    }
    try { a2dxWriteText(base + "/calib.txt", out.join("\n") + "\n"); }
    catch (e) { a2dxLog("calib: " + e); }
}

/* ---------- principal ---------- */

// Capas de dibujo a exportar: nodos READ con columna de dibujo, sin los creados por Anim2D
function a2dxDrawingLayers() {
    var all = node.getNodes(["READ"]), res = [], i;
    for (i = 0; i < all.length; i++) {
        if (node.getName(all[i]).indexOf(A2D_DRAW.skipPrefix) === 0) { continue; }
        if (!node.linkedColumn(all[i], "DRAWING.ELEMENT")) { continue; }
        res.push(all[i]);
    }
    return res;
}

/* Dibujos distintos que expone una capa (sin repetidos), en orden de aparicion */
function a2dxUniqueDrawings(n, last) {
    var col = node.linkedColumn(n, "DRAWING.ELEMENT"), seen = {}, out = [], f, name;
    for (f = 1; f <= last; f++) {
        name = column.getEntry(col, 1, f);
        if (!name || seen[name]) { continue; }
        seen[name] = true;
        out.push({ name: name, frame: f });
    }
    return out;
}

/* Exporta una capa. `tick(texto)` se llama tras cada dibujo; si devuelve false, el usuario ha cancelado. */
function a2dxExportLayer(n, base, last, stats, tick) {
    var dir = base + "/" + a2dxSafe(a2dxElementFolder(n));
    if (!a2dxMkdirs(dir)) { a2dxLog("AVISO: no se pudo crear " + dir); stats.failed++; return true; }
    var list = a2dxUniqueDrawings(n, last), count = 0, i, d;
    for (i = 0; i < list.length; i++) {
        d = list[i];
        try {
            var data = Drawing.getData({ drawing: { node: n, frame: d.frame } });
            if (!data) { a2dxLog("AVISO: sin datos " + node.getName(n) + " / " + d.name); stats.failed++; }
            else { a2dxWriteText(dir + "/" + a2dxSafe(d.name) + ".svg", a2dxBuildSVG(data)); count++; }
        } catch (e) {
            a2dxLog("ERROR en " + node.getName(n) + " / " + d.name + ": " + e);
            stats.failed++;
        }
        if (tick && tick(node.getName(n) + "  -  dibujo " + d.name) === false) { stats.total += count; return false; }
    }
    stats.total += count;
    a2dxLog(node.getName(n) + ": " + count + " dibujos -> " + dir);
    return true;
}

/* Barra de progreso (QProgressDialog); si no esta disponible, se exporta igualmente sin barra. */
function a2dxProgress(total) {
    var p = null;
    try {
        p = new QProgressDialog("\nPreparando...", "Cancelar", 0, Math.max(1, total));
        p.windowTitle = "Anim2D - Exportando dibujos";
        p.minimumWidth = 420;
        p.modal = true;
        p.autoReset = false;
        p.autoClose = false;
        p.minimumDuration = 0;
        p.value = 0;
        p.show();
        QCoreApplication.processEvents();
    } catch (e) { a2dxLog("Sin barra de progreso: " + e); p = null; }
    return p;
}

function Anim2D_ExportDrawings() {
    var prog = null;
    try {
        var base = scene.currentProjectPath() + "/" + A2D_DRAW.folder;
        if (!a2dxMkdirs(base)) { throw "No se pudo crear la carpeta " + base; }
        var layers = a2dxDrawingLayers();
        a2dxCalib(base, layers);
        var stats = { total: 0, failed: 0, cancelled: false }, last = frame.numberOf(), i, total = 0, done = 0;
        for (i = 0; i < layers.length; i++) { total += a2dxUniqueDrawings(layers[i], last).length; }
        prog = a2dxProgress(total);
        var tick = function (text) {
            done++;
            if (prog) {
                prog.setLabelText("\n" + text + "\n" + done + " de " + total + "  (" + Math.round(100 * done / Math.max(1, total)) + " %)");
                prog.value = done;
                QCoreApplication.processEvents();
                if (prog.wasCanceled) { return false; }
            }
            return true;
        };
        for (i = 0; i < layers.length; i++) {
            if (!a2dxExportLayer(layers[i], base, last, stats, tick)) { stats.cancelled = true; break; }
        }
        if (prog) { try { prog.close(); } catch (e0) { } }
        var msg = (stats.cancelled ? "Anim2D: CANCELADO. Se exportaron " : "Anim2D: exportados ") + stats.total + " dibujos a\n" + base;
        if (stats.failed) { msg += "\n\n" + stats.failed + " con errores: mira las lineas [Anim2D] en el Registro de mensajes."; }
        MessageBox.information(msg);
    } catch (e) {
        if (prog) { try { prog.close(); } catch (e1) { } }
        a2dxLog("ERROR: " + e);
        MessageBox.warning("Anim2D: " + e);
    }
}

Anim2D_ExportDrawings();
