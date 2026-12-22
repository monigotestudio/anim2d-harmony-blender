// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim22_Export.js - Toon Boom Harmony (QtScript, ES5)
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
 *   - nombres de carpeta y archivo pasados por a22xSafe (misma regla que safe() en Python).
 *
 * Escrito sobre la API publica de scripting de Harmony (Drawing.getData, column, node, element).
 * Limitaciones: grosor de linea variable -> grosor medio; texturas -> gris; degradados -> color
 * del primer punto del degradado. */

var A22_DRAW = {
    folder: "anim2d_drawings",
    half: 20000,          // debe coincidir con VB_HALF en harmony_scene_to_blend.py
    skipPrefix: "A2D_",
    decimals: 3,          // decimales en las coordenadas (unidades de dibujo)
    textureColor: "#808080",
    defaultStroke: "#000000",
    defaultWidth: 2
};

/* ---------- utilidades ---------- */

function a22xLog(m) { MessageLog.trace("[Anim22] " + m); }

// Misma regla que safe() en harmony_scene_to_blend.py
function a22xSafe(s) { return String(s).replace(/[^A-Za-z0-9_\-.]/g, "_"); }

var A2D_POW = Math.pow(10, A22_DRAW.decimals);
function a22xNum(v) {
    var r = Math.round(Number(v) * A2D_POW) / A2D_POW;
    if (r === 0 || isNaN(r)) { return "0"; }      // evita "-0" y NaN
    return String(r);
}
function a22xXY(p) { return a22xNum(p.x) + " " + a22xNum(p.y); }

function a22xByte(v) {
    var n = Math.max(0, Math.min(255, Math.round(Number(v) || 0)));
    return (n < 16 ? "0" : "") + n.toString(16);
}
function a22xHex(c) { return "#" + a22xByte(c.r) + a22xByte(c.g) + a22xByte(c.b); }
function a22xAlpha(c) {
    var a = (c && c.a !== undefined) ? Number(c.a) / 255 : 1;
    return Math.max(0, Math.min(1, a));
}

/* ---------- geometria ---------- */

/* Un segmento desde el punto actual hasta `end` con los puntos de control `ctrl`
 * (los puntos fuera de curva acumulados): 0 -> recta, 1 -> cuadratica, 2 -> cubica.
 * Con 3 o mas se encadenan cuadraticas con puntos intermedios implicitos. */
function a22xSegment(out, ctrl, end) {
    var k;
    if (ctrl.length === 0) {
        out.push("L" + a22xXY(end));
    } else if (ctrl.length === 1) {
        out.push("Q" + a22xXY(ctrl[0]) + " " + a22xXY(end));
    } else if (ctrl.length === 2) {
        out.push("C" + a22xXY(ctrl[0]) + " " + a22xXY(ctrl[1]) + " " + a22xXY(end));
    } else {
        for (k = 0; k < ctrl.length - 1; k++) {
            var mid = { x: (ctrl[k].x + ctrl[k + 1].x) / 2, y: (ctrl[k].y + ctrl[k + 1].y) / 2 };
            out.push("Q" + a22xXY(ctrl[k]) + " " + a22xXY(mid));
        }
        out.push("Q" + a22xXY(ctrl[ctrl.length - 1]) + " " + a22xXY(end));
    }
}

/* Lista de puntos de Harmony ({x, y, onCurve}) -> atributo d de SVG.
 * El primer y el ultimo punto se tratan siempre como puntos de la curva. No modifica la entrada. */
function a22xPathData(points, closed) {
    var n = points ? points.length : 0;
    if (!n) { return ""; }
    var out = ["M" + a22xXY(points[0])];
    var ctrl = [], i;
    for (i = 1; i < n; i++) {
        if (points[i].onCurve || i === n - 1) {
            a22xSegment(out, ctrl, points[i]);
            ctrl = [];
        } else {
            ctrl.push(points[i]);
        }
    }
    if (closed) { out.push("Z"); }
    return out.join(" ");
}

/* ---------- colores y grosor ---------- */

function a22xFindColor(drawing, id) {
    var cols = drawing.colors;
    if (!cols) { return null; }
    if (cols[id]) { return cols[id]; }
    for (var i = 0; i < cols.length; i++) {
        if (cols[i] && cols[i].colorId === id) { return cols[i]; }
    }
    return null;
}

// Devuelve {color, opacity} o null si el color no se puede usar como plano
function a22xPaint(col, fallback) {
    if (!col) { return { color: fallback, opacity: 1 }; }
    if (col.isTexture) { return { color: A22_DRAW.textureColor, opacity: 1 }; }
    if (col.gradient || (col.gradientData && col.gradientData.length)) {
        var stop = (col.gradientData && col.gradientData.length) ? col.gradientData[0] : null;
        return stop ? { color: a22xHex(stop), opacity: a22xAlpha(stop) } : { color: fallback, opacity: 1 };
    }
    return { color: a22xHex(col), opacity: a22xAlpha(col) };
}

// Harmony da el semi-grosor; SVG necesita el ancho total
function a22xStrokeWidth(stroke, layer) {
    var th = stroke.thickness;
    if (th && th.constant !== undefined) { return 2 * Number(th.constant); }
    if (th && layer.thicknessPaths) {
        var tp = layer.thicknessPaths[th.thicknessPath];
        if (tp) { return Number(tp.minThickness) + Number(tp.maxThickness); }   // 2 * media
    }
    return A22_DRAW.defaultWidth;
}

/* ---------- SVG ---------- */

function a22xFillElement(drawing, contour) {
    var d = a22xPathData(contour.path, true);
    if (!d) { return ""; }
    var holes = contour.holes || [], h;
    for (h = 0; h < holes.length; h++) {
        var hd = a22xPathData(holes[h], true);
        if (hd) { d += " " + hd; }
    }
    var paint = a22xPaint(a22xFindColor(drawing, contour.colorId), A22_DRAW.textureColor);
    var attrs = ' fill="' + paint.color + '"';
    if (paint.opacity < 1) { attrs += ' fill-opacity="' + a22xNum(paint.opacity) + '"'; }
    if (holes.length) { attrs += ' fill-rule="evenodd"'; }
    return '<path' + attrs + ' d="' + d + '"/>';
}

function a22xStrokeElement(drawing, stroke, layer) {
    if (stroke.invisible) { return ""; }
    var d = a22xPathData(stroke.path, false);
    if (!d) { return ""; }
    var paint = a22xPaint(a22xFindColor(drawing, stroke.colorId), A22_DRAW.defaultStroke);
    var attrs = ' fill="none" stroke="' + paint.color + '"';
    if (paint.opacity < 1) { attrs += ' stroke-opacity="' + a22xNum(paint.opacity) + '"'; }
    attrs += ' stroke-width="' + a22xNum(a22xStrokeWidth(stroke, layer)) + '"' +
             ' stroke-linecap="round" stroke-linejoin="round"';
    return '<path' + attrs + ' d="' + d + '"/>';
}

/* Datos de Drawing.getData -> texto SVG completo */
function a22xBuildSVG(drawing) {
    var H = A22_DRAW.half;
    var body = [], a, l, k;
    var arts = drawing.arts || [];
    for (a = 0; a < arts.length; a++) {
        var layers = arts[a].layers || [];
        for (l = 0; l < layers.length; l++) {
            var layer = layers[l];
            var contours = layer.contours || [];
            for (k = 0; k < contours.length; k++) {
                var fe = a22xFillElement(drawing, contours[k]);
                if (fe) { body.push("    " + fe); }
            }
            var strokes = layer.strokes || [];
            for (k = 0; k < strokes.length; k++) {
                var se = a22xStrokeElement(drawing, strokes[k], layer);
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

function a22xWriteText(path, text) {
    var f = new File(path);
    f.open(FileAccess.WriteOnly);      // WriteOnly sobrescribe el archivo si ya existe
    f.write(text);
    f.close();
}

function a22xMkdirs(path) {
    var d = new Dir(path);
    if (d.exists) { return true; }
    try { d.mkdirs(); } catch (e1) { }
    if (new Dir(path).exists) { return true; }
    try { d.mkdir(path); } catch (e2) { }
    return new Dir(path).exists;
}

// Nombre de la carpeta del elemento (el mismo que usa el .xstage)
function a22xElementFolder(n) {
    var id = node.getElementId(n);
    var f = "";
    try { f = String(element.folder(id)); } catch (e) { }
    f = f.replace(/[\/\\]+$/, "");
    f = f.substring(Math.max(f.lastIndexOf("/"), f.lastIndexOf("\\")) + 1);
    if (!f) { f = String(element.getNameById(id)); }
    return f;
}

/* ---------- calibracion ---------- */

function a22xFindCamera() {
    var cam = "";
    try { cam = String(scene.getCameraName() || ""); } catch (e) { }
    if (!cam) {
        var cams = node.getNodes(["CAMERA"]);
        if (cams.length) { cam = cams[0]; }
    }
    return cam;
}

function a22xCameraPeg(cam) {
    try {
        var src = node.srcNode(cam, 0);
        if (src && node.type(src) === "PEG") { return src; }
    } catch (e) { }
    return "";
}

/* Escribe calib.txt: unidades de la escena y transformaciones de la camara, su peg y dos capas
 * de ejemplo en el primer fotograma, el central y el ultimo. Sirve para fijar la unidad de las
 * posiciones de los pegs en harmony_xstage.py. */
function a22xCalib(base, layers) {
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

    var cam = a22xFindCamera();
    var probes = [];
    if (cam) {
        probes.push(cam);
        var peg = a22xCameraPeg(cam);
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
            })(probes[i], frames[j]);
        }
    }
    if (layers.length) {
        add(layers[0] + " f1 box", function () {
            var b = Drawing.getData({ drawing: { node: layers[0], frame: 1 } }).box;
            return b.x0 + "," + b.y0 + " .. " + b.x1 + "," + b.y1;
        });
    }
    try { a22xWriteText(base + "/calib.txt", out.join("\n") + "\n"); }
    catch (e) { a22xLog("calib: " + e); }
}

/* ---------- principal ---------- */

// Capas de dibujo a exportar: nodos READ con columna de dibujo, sin los creados por Anim2D
function a22xDrawingLayers() {
    var all = node.getNodes(["READ"]), res = [], i;
    for (i = 0; i < all.length; i++) {
        if (node.getName(all[i]).indexOf(A22_DRAW.skipPrefix) === 0) { continue; }
        if (!node.linkedColumn(all[i], "DRAWING.ELEMENT")) { continue; }
        res.push(all[i]);
    }
    return res;
}

/* Dibujos distintos que expone una capa (sin repetidos), en orden de aparicion */
function a22xUniqueDrawings(n, last) {
    var col = node.linkedColumn(n, "DRAWING.ELEMENT"), seen = {}, out = [], f, name;
    for (f = 1; f <= last; f++) {
        name = column.getEntry(col, 1, f);
        if (!name || seen[name]) { continue; }
        seen[name] = true;
        out.push({ name: name, frame: f });
    }
    return out;
}

/* Exporta una capa. `tick(texto)` se llama tras cada dibujo; si devuelve false el usuario ha cancelado. */
function a22xExportLayer(n, base, last, stats, tick) {
    var dir = base + "/" + a22xSafe(a22xElementFolder(n));
    if (!a22xMkdirs(dir)) { a22xLog("AVISO: no se pudo crear " + dir); stats.failed++; return true; }
    var list = a22xUniqueDrawings(n, last), count = 0, i, d;
    for (i = 0; i < list.length; i++) {
        d = list[i];
        try {
            var data = Drawing.getData({ drawing: { node: n, frame: d.frame } });
            if (!data) { a22xLog("AVISO: sin datos " + node.getName(n) + " / " + d.name); stats.failed++; }
            else { a22xWriteText(dir + "/" + a22xSafe(d.name) + ".svg", a22xBuildSVG(data)); count++; }
        } catch (e) {
            a22xLog("ERROR en " + node.getName(n) + " / " + d.name + ": " + e);
            stats.failed++;
        }
        if (tick && tick(node.getName(n) + "  -  dibujo " + d.name) === false) { stats.total += count; return false; }
    }
    stats.total += count;
    a22xLog(node.getName(n) + ": " + count + " dibujos -> " + dir);
    return true;
}

/* ---------- dialogo de seleccion y barra de progreso ---------- */

/* Pregunta que capas exportar. Devuelve la lista elegida, o null si se cancela. */
function a22xChooseLayers(layers) {
    var d = new Dialog(), i, boxes = [], all, last = frame.numberOf();
    d.title = "Anim22 - Exportar capas a Blender";
    d.okButtonText = "Exportar";
    d.cancelButtonText = "Cancelar";
    d.width = 420;
    var lbl = new Label();
    lbl.text = "Marca las capas de dibujo que quieres exportar:";
    d.add(lbl);
    all = new CheckBox();
    all.text = "TODAS las capas (" + layers.length + ")";
    all.checked = true;
    d.add(all);
    d.addSpace(6);
    for (i = 0; i < layers.length; i++) {
        var cb = new CheckBox();
        cb.text = node.getName(layers[i]) + "   (" + a22xUniqueDrawings(layers[i], last).length + " dibujos)";
        cb.checked = false;
        d.add(cb);
        boxes.push(cb);
    }
    var note = new Label();
    note.text = "Si marcas 'TODAS' se ignoran las demas casillas.";
    d.addSpace(6);
    d.add(note);
    if (!d.exec()) { return null; }
    if (all.checked) { return layers; }
    var sel = [];
    for (i = 0; i < boxes.length; i++) { if (boxes[i].checked) { sel.push(layers[i]); } }
    return sel;
}

function a22xProgress(total) {
    var p = null;
    try {
        p = new QProgressDialog("\nPreparando...", "Cancelar", 0, Math.max(1, total));
        p.windowTitle = "Anim22 - Exportando";
        p.minimumWidth = 420;
        p.modal = true;
        p.autoReset = false;
        p.autoClose = false;
        p.minimumDuration = 0;
        p.value = 0;
        p.show();
        QCoreApplication.processEvents();
    } catch (e) { a22xLog("Sin barra de progreso: " + e); p = null; }
    return p;
}

/* Exporta las capas elegidas con barra de progreso. Devuelve {total, failed, base, cancelled, layers} o null si se cancela el dialogo. */
function Anim22_ExportRun(projectPath) {
    var base = projectPath + "/" + A22_DRAW.folder;
    if (!a22xMkdirs(base)) { throw "No se pudo crear la carpeta " + base; }
    var all = a22xDrawingLayers();
    if (!all.length) { throw "No hay capas de dibujo en la escena."; }
    var layers = a22xChooseLayers(all);
    if (layers === null) { return null; }
    if (!layers.length) { throw "No has marcado ninguna capa."; }
    var last = frame.numberOf(), i, total = 0;
    for (i = 0; i < layers.length; i++) { total += a22xUniqueDrawings(layers[i], last).length; }
    a22xCalib(base, all);
    var stats = { total: 0, failed: 0, base: base, cancelled: false, layers: layers.length };
    var prog = a22xProgress(total), done = 0;
    var tick = function (text) {
        done++;
        if (prog) {
            prog.setLabelText("\n" + text + "\n" + done + " de " + total + "  (" + Math.round(100 * done / total) + " %)");
            prog.value = done;
            QCoreApplication.processEvents();
            if (prog.wasCanceled) { return false; }
        }
        return true;
    };
    for (i = 0; i < layers.length; i++) {
        if (!a22xExportLayer(layers[i], base, last, stats, tick)) { stats.cancelled = true; break; }
    }
    if (prog) { try { prog.close(); } catch (e) { } }
    return stats;
}
/* ---------- abrir en Blender (Windows: .bat en %TEMP%, Process2 no entrecomilla rutas con espacios) ---------- */

var A22_BLENDER = {
    blender: "__BLENDER_BIN__",
    builder: "__BUILDER__"      // anim22_build.py, junto a los demas scripts
};

function a22Bat(lines, name) {
    var tmp = "C:/Windows/Temp", t, p, f, i;
    try { t = String(System.getenv("TEMP")); if (t && t !== "undefined") { tmp = t.replace(/\\/g, "/"); } } catch (e) { }
    p = tmp + "/" + name + ".bat";
    f = new File(p);
    f.open(FileAccess.WriteOnly);
    f.write("@echo off\r\n");
    for (i = 0; i < lines.length; i++) { f.write(lines[i] + "\r\n"); }
    f.close();
    return p;
}
function a22Q(s) { return '"' + String(s).replace(/\//g, "\\") + '"'; }

function a22OpenBlender(folder) {
    if (!new File(A22_BLENDER.blender).exists) { throw "No encuentro Blender en:\n" + A22_BLENDER.blender; }
    if (!new File(A22_BLENDER.builder).exists) { throw "No encuentro " + A22_BLENDER.builder; }
    var sceneName = a22xSafe(String(scene.currentScene() || "escena"));
    var out = folder + "/anim22_" + sceneName + ".blend";
    var log = folder + "/anim22_blender_log.txt";
    var bat = a22Bat([
        "del " + a22Q(out) + " 2>nul",
        a22Q(A22_BLENDER.blender) + " -b --python " + a22Q(A22_BLENDER.builder) + " -- " + a22Q(folder) + " " + a22Q(out) + " > " + a22Q(log) + " 2>&1",
        "if exist " + a22Q(out) + " (start \"\" " + a22Q(A22_BLENDER.blender) + " " + a22Q(out) + ") else (echo No se creo el .blend. Mira " + a22Q(log) + " & pause)"
    ], "anim22_blender");
    a22xLog("Construyendo " + out);
    var p = new Process2("cmd.exe", "/c", bat);
    p.launchAndDetach();
}

function Anim22_Blender() {
    try {
        var folder = scene.currentProjectPath();
        var st = Anim22_ExportRun(folder);
        if (st === null) { return; }
        if (st.cancelled) { MessageBox.information("Anim22: exportacion cancelada. No se abre Blender."); return; }
        if (st.failed) { MessageBox.warning("Anim22: " + st.failed + " dibujos con errores (Registro de mensajes). Se abre Blender igualmente."); }
        a22OpenBlender(folder);
    } catch (e) {
        a22xLog("ERROR: " + e);
        MessageBox.warning("Anim22: " + e);
    }
}

// La funcion Anim22_Blender() la llama el boton de la barra de scripts (buttonlist.xml); no se autoejecuta.
