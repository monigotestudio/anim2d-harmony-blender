// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim2D_OpenInBlender.js - Toon Boom Harmony (QtScript, ES5)
 * Abre Blender con la carpeta "frames" ya importada como objetos Grease Pencil
 * (un objeto por capa exportada con Anim2D_ExportSetup.js).
 * Ejecutalo DESPUES de renderizar los nodos de escritura. */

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
        var p = new Process2(A2D_BLENDER.blender, "--python", A2D_BLENDER.importer, "--", folder);
        var rc = p.launchAndDetach();
        MessageLog.trace("[Anim2D] launchAndDetach = " + rc);
    } catch (e) {
        MessageLog.trace("[Anim2D] ERROR: " + e);
        MessageBox.warning("Anim2D: " + e);
    }
}

Anim2D_OpenInBlender();
