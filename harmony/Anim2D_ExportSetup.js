// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim2D_ExportSetup.js - Toon Boom Harmony (QtScript, ES5)
 *
 * Para cada capa de dibujo SELECCIONADA en el Node View crea, listo para exportar a Blender:
 *   - A2D_Pivotes_<capa> : capa vectorial con 4 marcas diminutas en las esquinas de la caja
 *                          que contiene todos sus dibujos (expuesta en todos los fotogramas)
 *   - A2D_Comp_<capa>    : Composite en modo vector con la capa + los pivotes
 *   - A2D_Write_<capa>   : Write en SVG -> frames/final-<capa>-0001.svg ...
 * No toca tus nodos Composite / Write existentes.
 * Despues solo hay que renderizar (Archivo > Renderizar / Render All Write Nodes).
 * Quitar todo lo creado: Anim2D_ExportRemove.js */


// Windows: Process2 no pasa bien las rutas con espacios (Blender recibia los trozos como archivos:
// "not a valid Blender file"). Aqui se escribe un .bat con la linea de comandos entre comillas y se
// ejecuta ese .bat (ruta sin espacios). En Mac/Linux se llama a Process2 directamente como siempre.
function a2dIsWindows() {
    var os = "";
    try { os = String(System.getenv("OS")); } catch (e) { os = ""; }
    return os.indexOf("Windows") === 0;
}
function a2dBat(bin, args, detach, name) {
    var tmp = "C:/Windows/Temp", t, i, line, f, p;
    try { t = String(System.getenv("TEMP")); if (t && t !== "undefined") { tmp = t.replace(/\\/g, "/"); } } catch (e) { }
    p = tmp + "/" + name + ".bat";
    line = (detach ? 'start "" ' : "") + '"' + String(bin).replace(/\//g, "\\") + '"';
    for (i = 0; i < args.length; i++) { line += ' "' + String(args[i]).replace(/\//g, "\\") + '"'; }
    f = new File(p);
    f.open(FileAccess.WriteOnly);
    f.write("@echo off\r\n" + line + "\r\n");
    f.close();
    MessageLog.trace("[Anim2D] " + p + ": " + line);
    return new Process2("cmd.exe", "/c", p);
}
function a2dProc(bin, args, detach, name) {
    if (a2dIsWindows()) { return a2dBat(bin, args, detach, name); }
    if (args.length === 2) { return new Process2(bin, args[0], args[1]); }
    if (args.length === 4) { return new Process2(bin, args[0], args[1], args[2], args[3]); }
    if (args.length === 5) { return new Process2(bin, args[0], args[1], args[2], args[3], args[4]); }
    return new Process2(bin, args[0], args[1], args[2], args[3], args[4], args[5]);
}

var A2D = {
    prefix: "A2D_",
    pad: 120,          // separacion entre el dibujo mas grande y las marcas (unidades de dibujo)
    markSize: 2,       // medio lado de cada marca
    thickness: 4,
    colorId: "0000000000000003",
    filePattern: "frames/final-%NAME%-",  // %NAME% = nombre de la capa; se anade 0001, 0002...
    usePivots: false,    // los SVG de Harmony ya son el encuadre de camara: Blender los alinea sin marcas
    autoRender: true,    // guarda la escena y renderiza los Write por linea de comandos (Harmony -batch)
    openBlender: true,   // al terminar abre Blender con todo importado
    harmonyBin: "__HARMONY_BIN__",
    blenderBin: "__BLENDER_BIN__",
    importer: "__IMPORTER__"
};

function a2dWriteSceneInfo(projectPath) {
    try {
        var info = '{"resX": ' + scene.currentResolutionX() + ', "resY": ' + scene.currentResolutionY() +
                   ', "fps": ' + scene.getFrameRate() + ', "frames": ' + frame.numberOf() + '}';
        var f = new File(projectPath + "/anim2d_scene.json");
        f.open(FileAccess.WriteOnly);
        f.write(info);
        f.close();
        a2dLog("anim2d_scene.json = " + info);
    } catch (e) { a2dLog("AVISO: no se pudo escribir anim2d_scene.json: " + e); }
}

function a2dFindXstage(projectPath) {
    var d = new Dir(projectPath);
    var list = d.entryList("*.xstage", 2, 0);   // 2 = archivos
    var i;
    for (i = 0; list && i < list.length; i++) {
        if (String(list[i]).indexOf("~") < 0) { return projectPath + "/" + list[i]; }
    }
    return "";
}

/* Barra de progreso (QProgressDialog). Si no esta disponible, no hace nada. */
function a2dProgressOpen(total, firstLabel) {
    var p = null;
    try {
        p = new QProgressDialog("\n" + firstLabel, "Cancelar", 0, Math.max(1, total));
        p.windowTitle = "Anim2D - Exportando";
        p.minimumWidth = 420;
        p.modal = true;
        p.autoReset = false;
        p.autoClose = false;
        p.minimumDuration = 0;
        p.value = 0;
        p.show();
        QCoreApplication.processEvents();
    } catch (e) { a2dLog("Sin barra de progreso: " + e); p = null; }
    return p;
}
/* Avanza la barra y devuelve false si el usuario ha pulsado Cancelar. */
function a2dProgressStep(p, done, total, label) {
    if (!p) { return true; }
    try {
        p.setLabelText("\n" + label + "\n" + done + " de " + total + "  (" + Math.round(100 * done / Math.max(1, total)) + " %)");
        p.value = done;
        QCoreApplication.processEvents();
        return !p.wasCanceled;
    } catch (e) { return true; }
}
function a2dProgressClose(p) { if (p) { try { p.close(); } catch (e) { } } }

function a2dBatchRenderAndOpen(prog, done, total) {
    var projectPath = scene.currentProjectPath();
    a2dProgressStep(prog, done, total, "Guardando la escena...");
    a2dWriteSceneInfo(projectPath);
    if (!scene.saveAll()) { a2dLog("AVISO: scene.saveAll() devolvio false"); }
    var xstage = a2dFindXstage(projectPath);
    if (!xstage) { throw "No encuentro el .xstage en " + projectPath; }
    if (!new File(A2D.harmonyBin).exists) { throw "No encuentro Harmony en " + A2D.harmonyBin; }
    a2dLog("Render por lotes: " + xstage);
    done++;
    // El render lo hace otro Harmony en segundo plano y esta ventana no puede avanzar mientras tanto
    a2dProgressStep(prog, done, total, "Renderizando los SVG (Harmony en segundo plano, puede tardar unos minutos)...");
    var p = a2dProc(A2D.harmonyBin, ["-batch", xstage], false, "anim2d_harmony_batch");
    var rc = p.launch();
    a2dLog("Render por lotes terminado (codigo " + rc + ")");
    done++;
    if (A2D.openBlender) {
        a2dProgressStep(prog, done, total, "Abriendo Blender...");
        if (!new File(A2D.blenderBin).exists) { throw "No encuentro Blender en " + A2D.blenderBin; }
        var b = a2dProc(A2D.blenderBin, ["--python", A2D.importer, "--", projectPath + "/frames"], true, "anim2d_blender");
        a2dLog("Abriendo Blender, launchAndDetach = " + b.launchAndDetach());
    }
}

var A2D_used = {};

function a2dLog(msg) { MessageLog.trace("[Anim2D] " + msg); }

function a2dLastFrame() {
    var n = frame.numberOf();
    return n > 0 ? n : 1;
}

function a2dSafe(s) { return String(s).replace(/[^A-Za-z0-9_\-]/g, "_"); }

function a2dMark(x, y) {
    var d = A2D.markSize;
    return {
        shaderLeft: 0, stroke: true, pencilColorId: A2D.colorId, thickness: A2D.thickness,
        polygon: true,
        path: [
            { x: x - d, y: y - d }, { x: x + d, y: y - d },
            { x: x + d, y: y + d }, { x: x - d, y: y + d },
            { x: x - d, y: y - d }
        ]
    };
}

function a2dBuildStrokes(b) {
    var x0 = b.minX - A2D.pad, x1 = b.maxX + A2D.pad;
    var y0 = b.minY - A2D.pad, y1 = b.maxY + A2D.pad;
    return [a2dMark(x0, y0), a2dMark(x1, y0), a2dMark(x1, y1), a2dMark(x0, y1)];
}

function a2dSelectedReadNodes() {
    var out = [], i, n = selection.numberOfNodesSelected();
    for (i = 0; i < n; i++) {
        var p = selection.selectedNode(i);
        if (node.type(p) === "READ" && node.getName(p).indexOf(A2D.prefix) !== 0) { out.push(p); }
    }
    return out;
}

function a2dGrow(b, x, y) {
    if (x < b.minX) { b.minX = x; }
    if (x > b.maxX) { b.maxX = x; }
    if (y < b.minY) { b.minY = y; }
    if (y > b.maxY) { b.maxY = y; }
    b.points++;
}

function a2dTiming(col, f) {
    var t = col ? column.getEntry(col, 1, f) : "";
    return t ? String(t) : "";
}

function a2dMeasure(srcNode, last) {
    var b = { minX: 1e12, maxX: -1e12, minY: 1e12, maxY: -1e12, points: 0, drawings: 0 };
    var seen = {};
    var col = node.linkedColumn(srcNode, "DRAWING.ELEMENT");
    var f, a, li, si, pi, name, res, layer, st, pt, th;
    for (f = 1; f <= last; f++) {
        name = a2dTiming(col, f);
        if (!name || seen[name]) { continue; }
        seen[name] = true;
        b.drawings++;
        for (a = 0; a <= 3; a++) {
            res = Drawing.query.getStrokes({ drawing: { node: srcNode, frame: f }, art: a });
            if (!res || !res.layers) { continue; }
            for (li = 0; li < res.layers.length; li++) {
                layer = res.layers[li];
                if (!layer.strokes) { continue; }
                for (si = 0; si < layer.strokes.length; si++) {
                    st = layer.strokes[si];
                    th = (st.thickness || 0) / 2;
                    for (pi = 0; st.path && pi < st.path.length; pi++) {
                        pt = st.path[pi];
                        a2dGrow(b, pt.x - th, pt.y - th);
                        a2dGrow(b, pt.x + th, pt.y + th);
                    }
                }
            }
        }
    }
    return b.points > 0 ? b : null;
}

function a2dSourceTvg(srcNode, last) {
    var col = node.linkedColumn(srcNode, "DRAWING.ELEMENT");
    var el = node.getElementId(srcNode);
    var f, name, fn;
    for (f = 1; f <= last; f++) {
        name = a2dTiming(col, f);
        if (!name) { continue; }
        fn = Drawing.filename(el, name);
        if (fn && new File(fn).exists) { return fn; }
    }
    return "";
}

function a2dCountStrokes(n, elemId) {
    var keys = [{ node: n, frame: 1 }, { elementId: elemId, exposure: "1" }];
    var i, a, ci, res, cnt, best = 0;
    for (i = 0; i < keys.length; i++) {
        cnt = 0;
        try {
            for (a = 0; a <= 3; a++) {
                res = Drawing.query.getStrokes({ drawing: keys[i], art: a });
                for (ci = 0; res && res.layers && ci < res.layers.length; ci++) {
                    cnt += res.layers[ci].strokes ? res.layers[ci].strokes.length : 0;
                }
            }
        } catch (e) { }
        if (cnt > best) { best = cnt; }
    }
    return best;
}

function a2dClearDrawing(n) {
    var a, res, cnt, idx, i;
    for (a = 0; a <= 3; a++) {
        try {
            res = Drawing.query.getStrokes({ drawing: { node: n, frame: 1 }, art: a });
            cnt = res && res.layers ? res.layers.length : 0;
            if (cnt > 0) {
                idx = [];
                for (i = 0; i < cnt; i++) { idx.push(i); }
                DrawingTools.deleteLayers({ drawing: { node: n, frame: 1 }, art: a, layers: idx });
            }
        } catch (e) { }
    }
}

/* Crea la capa de pivotes (vectorial). Devuelve la ruta del nodo o lanza un error. */
function a2dElementNameExists(name) {
    var i, n = element.numberOf();
    for (i = 0; i < n; i++) {
        if (String(element.getNameById(element.id(i))) === name) { return true; }
    }
    return false;
}

// Los elementos viejos pueden seguir en la escena aunque se borre el nodo: nombre siempre nuevo
// (si no, dos elementos comparten carpeta en elements/ y falla el guardado).
function a2dUniqueElementName(base) {
    // sufijo con la hora: evita tambien carpetas sueltas que hayan quedado en elements/ de intentos fallidos
    var stamp = (new Date()).getTime().toString(36);
    var name = base + "_" + stamp, k = 1;
    while (a2dElementNameExists(name)) { k++; name = base + "_" + stamp + k; }
    return name;
}

function a2dDeleteOldElement(elemId) {
    try { if (elemId >= 0) { element.deleteElement(elemId); } } catch (e) { }
}

function a2dMakePivots(parent, pivName, bb, srcFile, last, diag) {
    var n = node.add(parent, pivName, "READ", 0, 0, 0);
    var colName = pivName, ci0 = 0;
    while (column.type(colName) !== "") { ci0++; colName = pivName + "_" + ci0; }
    if (!column.add(colName, "DRAWING")) { throw "No se pudo crear la columna " + colName; }
    var elemName = a2dUniqueElementName(pivName);
    var elemId = element.add(elemName, "COLOR", 12, "SCAN", "TVG");
    if (elemId < 0) { throw "element.add fallo (id " + elemId + ")"; }
    column.setElementIdOfDrawing(colName, elemId);
    node.linkAttr(n, "DRAWING.ELEMENT", colName);

    var f;
    for (f = 1; f <= last; f++) { column.setEntry(colName, 1, f, "1"); }

    // Drawing.create solo registra el dibujo; el contenido viene de importar un .tvg existente
    Drawing.create(elemId, "1", true, false);
    Drawing.importDrawing(elemId, "1", srcFile);
    a2dClearDrawing(n);
    var before = a2dCountStrokes(n, elemId);

    DrawingTools.createLayers({
        label: "Anim2D pivotes",
        drawing: { node: n, frame: 1 },
        art: 2,
        layers: [{ shaders: [{ colorId: A2D.colorId }], strokes: a2dBuildStrokes(bb) }]
    });
    var got = a2dCountStrokes(n, elemId) - before;
    diag.push("pivotes: trazos nuevos = " + got);
    if (got <= 0) { throw "No se pudieron dibujar las marcas de " + pivName; }
    return n;
}

/* Pone un atributo de tipo lista probando varios textos (los valores dependen del idioma) */
function a2dSetEnum(n, attr, candidates, verify, diag) {
    var i, cur;
    for (i = 0; i < candidates.length; i++) {
        try { node.setTextAttr(n, attr, 1, candidates[i]); } catch (e) { continue; }
        cur = String(node.getTextAttr(n, 1, attr));
        if (verify.test(cur)) { diag.push(attr + " = " + cur); return true; }
    }
    diag.push("AVISO: no se pudo fijar " + attr + " (valor actual: " + node.getTextAttr(n, 1, attr) + ")");
    return false;
}

function a2dLink(src, sp, dst, dp, diag) {
    var combos = [[false, true], [true, true], [true, false], [false, false]];
    var i;
    for (i = 0; i < combos.length; i++) {
        try { node.link(src, sp, dst, dp, combos[i][0], combos[i][1]); } catch (e) { continue; }
        if (node.srcNode(dst, dp) === src) { return true; }
    }
    diag.push("AVISO: no se pudo conectar " + src + " -> " + dst + " (puerto " + dp + ")");
    return false;
}

function a2dSetupLayer(srcNode, last) {
    var parent = node.root();
    var name = node.getName(srcNode);
    var safe = a2dSafe(name);
    // dos capas con el mismo nombre (grupos distintos): nombres de nodo distintos
    if (A2D_used[safe]) { A2D_used[safe]++; safe = safe + "_" + A2D_used[safe]; } else { A2D_used[safe] = 1; }
    var pivName = A2D.prefix + "Pivotes_" + safe;
    var compName = A2D.prefix + "Comp_" + safe;
    var writeName = A2D.prefix + "Write_" + safe;
    var diag = [];

    if (node.getName(parent + "/" + pivName) !== "" || node.getName(parent + "/" + compName) !== "" ||
        node.getName(parent + "/" + writeName) !== "") {
        a2dLog("'" + name + "': ya existia la configuracion, se reconstruye.");
        var old = [pivName, compName, writeName], oi;
        var oldElem = -1;
        try { oldElem = node.getElementId(parent + "/" + pivName); } catch (eE) { }
        for (oi = 0; oi < old.length; oi++) {
            try { node.deleteNode(parent + "/" + old[oi], true, true); } catch (eDel) { }
        }
        a2dDeleteOldElement(oldElem);
    }
    var x = node.coordX(srcNode), y = node.coordY(srcNode);
    var piv = "";
    if (A2D.usePivots) {
        var bb = a2dMeasure(srcNode, last);
        if (!bb) { throw "'" + name + "': no se encontraron trazos."; }
        var srcFile = a2dSourceTvg(srcNode, last);
        if (!srcFile) { throw "'" + name + "': no se encontro el .tvg de partida."; }
        a2dLog("'" + name + "': " + bb.drawings + " dibujos, X " + Math.round(bb.minX) + ".." +
               Math.round(bb.maxX) + ", Y " + Math.round(bb.minY) + ".." + Math.round(bb.maxY));
        piv = a2dMakePivots(parent, pivName, bb, srcFile, last, diag);
        node.setCoord(piv, x + 150, y);
    }

    var comp = node.add(parent, compName, "COMPOSITE", x + 60, y + 120, 0);
    a2dSetEnum(comp, "COMPOSITE_MODE", ["As Vector", "Como vector", "Vector", "AS_VECTOR"], /vector/i, diag);

    var write = node.add(parent, writeName, "WRITE", x + 60, y + 240, 0);
    a2dSetEnum(write, "EXPORT_TO_MOVIE", ["Output Drawings", "Generar dibujos", "Output drawings"], /dibujo|drawing/i, diag);
    a2dSetEnum(write, "DRAWING_TYPE", ["SVG"], /SVG/, diag);
    node.setTextAttr(write, "DRAWING_NAME", 1, A2D.filePattern.replace("%NAME%", safe));
    node.setTextAttr(write, "LEADING_ZEROS", 1, "4");
    node.setTextAttr(write, "START", 1, "1");
    diag.push("DRAWING_NAME = " + node.getTextAttr(write, 1, "DRAWING_NAME") +
              ", LEADING_ZEROS = " + node.getTextAttr(write, 1, "LEADING_ZEROS"));

    a2dLink(srcNode, 0, comp, 0, diag);
    if (piv) { a2dLink(piv, 0, comp, 1, diag); }
    a2dLink(comp, 0, write, 0, diag);

    var k;
    for (k = 0; k < diag.length; k++) { a2dLog("  " + diag[k]); }
    return true;
}

var A2D_SEL_LABEL = "[Seleccion actual en el Node View]";
var A2D_ALL_LABEL = "[Todas las capas de dibujo]";

function a2dAllReadNodes() {
    var out = [], all = node.getNodes(["READ"]), i;
    for (i = 0; i < all.length; i++) {
        if (node.getName(all[i]).indexOf(A2D.prefix) !== 0) { out.push(all[i]); }
    }
    return out;
}

function a2dDisplayName(path) { return String(path).replace(/^Top\//, ""); }

// Dialogo: devuelve {nodes: [...], render: bool, blender: bool} o null si se cancela.
function a2dAskUser() {
    var selected = a2dSelectedReadNodes();
    var all = a2dAllReadNodes();
    if (all.length === 0) {
        MessageBox.warning("No hay capas de dibujo en la escena.");
        return null;
    }
    if (typeof Dialog === "undefined") {   // sin dialogo: usa la seleccion
        return selected.length ? { nodes: selected, render: A2D.autoRender, blender: A2D.openBlender } : null;
    }
    var items = [], i;
    if (selected.length > 0) { items.push(A2D_SEL_LABEL + " (" + selected.length + ")"); }
    for (i = 0; i < all.length; i++) { items.push(a2dDisplayName(all[i])); }
    items.push(A2D_ALL_LABEL);

    var d = new Dialog();
    d.title = "Anim2D - Exportar a Blender";
    d.okButtonText = "Exportar";
    d.cancelButtonText = "Cancelar";
    var combo = new ComboBox();
    combo.label = "Capa a exportar";
    combo.itemList = items;
    d.add(combo);
    var chkRender = new CheckBox();
    chkRender.text = "Renderizar los SVG en la carpeta frames";
    chkRender.checked = A2D.autoRender;
    d.add(chkRender);
    var chkBlender = new CheckBox();
    chkBlender.text = "Abrir Blender al terminar";
    chkBlender.checked = A2D.openBlender;
    d.add(chkBlender);
    if (!d.exec()) { return null; }

    var choice = String(combo.currentItem), nodes = [];
    if (choice.indexOf(A2D_SEL_LABEL) === 0) { nodes = selected; }
    else if (choice === A2D_ALL_LABEL) { nodes = all; }
    else {
        for (i = 0; i < all.length; i++) {
            if (a2dDisplayName(all[i]) === choice) { nodes = [all[i]]; break; }
        }
    }
    return { nodes: nodes, render: chkRender.checked, blender: chkBlender.checked };
}

function Anim2D_ExportSetup() {
    var prog = null;
    try {
        var ask = a2dAskUser();
        if (!ask) { return; }
        if (ask.nodes.length === 0) {
            MessageBox.warning("No se ha podido determinar la capa a exportar.");
            return;
        }
        A2D.autoRender = ask.render;
        A2D.openBlender = ask.render && ask.blender;
        var sel = ask.nodes;
        var last = a2dLastFrame();
        var total = sel.length + (A2D.autoRender ? 2 : 0) + (A2D.openBlender ? 1 : 0);
        prog = a2dProgressOpen(total, "Preparando capas...");
        scene.beginUndoRedoAccum("Anim2D: preparar exportacion");
        var i, made = 0, cancelled = false;
        for (i = 0; i < sel.length; i++) {
            if (a2dSetupLayer(sel[i], last)) { made++; }
            if (!a2dProgressStep(prog, i + 1, total, "Preparada la capa " + a2dDisplayName(sel[i]))) { cancelled = true; break; }
        }
        if (cancelled) {
            try { scene.cancelUndoRedoAccum(); } catch (e3) { scene.endUndoRedoAccum(); }
            a2dProgressClose(prog);
            MessageBox.information("Anim2D: cancelado. Se han deshecho los nodos creados.");
            return;
        }
        scene.endUndoRedoAccum();
        if (made === 0) { a2dProgressClose(prog); return; }
        if (A2D.autoRender) {
            try { a2dBatchRenderAndOpen(prog, sel.length, total); } finally { a2dProgressClose(prog); }
        } else {
            a2dProgressClose(prog);
            MessageBox.information("Preparada la exportacion de " + made + " capa(s).\n" +
                "Ahora renderiza (Archivo > Renderizar nodos de escritura) y los SVG saldran en la carpeta frames.");
        }
    } catch (e) {
        try { scene.cancelUndoRedoAccum(); } catch (e2) { }
        try { a2dProgressClose(prog); } catch (e4) { }
        a2dLog("ERROR: " + e);
        MessageBox.warning("Anim2D: " + e);
    }
}

Anim2D_ExportSetup();
