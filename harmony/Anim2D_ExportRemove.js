// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
/* Anim2D_ExportRemove.js - Toon Boom Harmony (QtScript, ES5)
 * Borra todos los nodos creados por Anim2D_ExportSetup.js (los que empiezan por A2D_). */

function Anim2D_ExportRemove() {
    try {
        var root = node.root();
        var subs = node.subNodes(root);
        var i, removed = 0;
        scene.beginUndoRedoAccum("Anim2D: quitar exportacion");
        for (i = 0; i < subs.length; i++) {
            if (node.getName(subs[i]).indexOf("A2D_") === 0) {
                node.deleteNode(subs[i], true, true);
                removed++;
            }
        }
        // elementos huerfanos A2D_ (si quedan, comparten carpeta y rompen el guardado)
        var e, ids = [];
        for (e = 0; e < element.numberOf(); e++) {
            var eid = element.id(e);
            if (String(element.getNameById(eid)).indexOf("A2D_") === 0) { ids.push(eid); }
        }
        for (e = 0; e < ids.length; e++) {
            try { element.deleteElement(ids[e]); removed++; } catch (eD) { }
        }
        scene.endUndoRedoAccum();
        MessageBox.information("Eliminados " + removed + " nodos A2D_.");
    } catch (e) {
        try { scene.cancelUndoRedoAccum(); } catch (e2) { }
        MessageBox.warning("Anim2D: " + e);
    }
}

Anim2D_ExportRemove();
