// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim2D_OpenInBlender.js - Toon Boom Harmony (QtScript, ES5)
 * Abre Blender con la carpeta "frames" ya importada como objetos Grease Pencil
 * (un objeto por capa exportada con Anim2D_ExportSetup.js).
 * Ejecutalo DESPUES de renderizar los nodos de escritura. */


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

var A2D_BLENDER = {
    blender: "__BLENDER_BIN__",
    importer: "__IMPORTER__",
    framesDir: "frames"   // relativo a la carpeta de la escena
};

function Anim2D_OpenInBlender() {
    try {
        var projectPath = scene.currentProjectPath();
        var folder = projectPath + "/" + A2D_BLENDER.framesDir;
        if (!new Dir(folder).exists) {
            MessageBox.warning("No existe la carpeta " + folder + "\nRenderiza antes los nodos de escritura.");
            return;
        }
        if (!new File(A2D_BLENDER.blender).exists) {
            MessageBox.warning("No encuentro Blender en:\n" + A2D_BLENDER.blender + "\nEditalo al principio del script.");
            return;
        }
        if (!new File(A2D_BLENDER.importer).exists) {
            MessageBox.warning("No encuentro el importador:\n" + A2D_BLENDER.importer);
            return;
        }
        MessageLog.trace("[Anim2D] Abriendo Blender con " + folder);
        var p = a2dProc(A2D_BLENDER.blender, ["--python", A2D_BLENDER.importer, "--", folder], true, "anim2d_blender");
        var rc = p.launchAndDetach();
        MessageLog.trace("[Anim2D] launchAndDetach = " + rc);
    } catch (e) {
        MessageLog.trace("[Anim2D] ERROR: " + e);
        MessageBox.warning("Anim2D: " + e);
    }
}

Anim2D_OpenInBlender();
