# Monigotes Estudio 2.0 — Contexto del proyecto

Documento para retomar el trabajo en un chat o proyecto nuevo sin perder contexto.
Dile a Claude: «lee `docs/PROYECTO.md` y `CHANGELOG.md` de este repositorio».

Contacto del estudio: info@monigotestudio.com

## Qué es

Un flujo de animación 2D tradicional **Harmony ⇄ Blender** y una extensión de Blender
(**2D Animation Tools**, paquete `anim2d_tools`, ahora 0.17.0) para Grease Pencil de Blender 5.x.

- `harmony/` — scripts de Harmony (QtScript ES5): exportar a Blender, abrir en Blender, quitar exportación.
- `blender/` — importador (`harmony_gp_import.py` y módulos de escena) y la extensión `anim2d_tools/`.
- `install_mac.command`, `install_windows.ps1` — instaladores. Hay que reiniciar Harmony tras cambiar un `.js`.

## Equipos

- Mac mini: Harmony 25.2 y Blender 5.3 Beta.
- PC Windows «vittorio» (usuario `vpira`): Harmony 22/24/25 Premium y Blender 4.4/5.0/5.2/5.3.
  Scripts en `%APPDATA%\Toon Boom Animation\Toon Boom Harmony Premium\2400-scripts` (Harmony 24) o `2500-scripts` (25).
  La carpeta `2500-scripts` de ese PC aún no tiene las últimas correcciones (lanzar Blender con `.bat`, Y=0 del importador).

## Reglas fijas

1. Responder siempre en **español**.
2. No sobrescribir los scripts de Harmony del usuario sin necesidad. No tocar su `ExportForBlenderGP.js`.
3. La versión 2 de la exportación (`Anim2D_V2_*`, 3D con pegs y cámara) **no se publica en el repositorio**: su JS
   parte de un ejemplo de Toon Boom (`TB_ExportSVG.js`). Solo se publicaría tras reescribirlo desde cero.
4. Sin código de The-SPA-Studios (solo ideas). El código de Shift & Trace es GPL-3.0-or-later con atribución
   (ver `NOTICE.md`). Si se reutiliza código de Pegbar (GPL-3.0), añadir su atribución a `NOTICE.md`.
5. No dibujar el logotipo de Blender. Preguntar antes de salir de las carpetas concedidas.
6. Los commits van como «Monigotes Estudio 2.0 <info@monigotestudio.com>».
7. Decir siempre qué se ha probado de verdad. Nada de la extensión se ha comprobado aún en Blender
   salvo lo que el usuario ha ido viendo; el código solo se compila y se prueba la lógica con simuladores.

## Lecciones técnicas

- Windows: `Process2` de Harmony no pone comillas a las rutas con espacios → los scripts escriben un `.bat`
  en `%TEMP%` y lo lanzan con `cmd.exe /c`.
- Marcadores en los scripts de Harmony: `__HARMONY_BIN__`, `__BLENDER_BIN__`, `__IMPORTER__` (los instaladores los sustituyen).
- Blender 5.3, Grease Pencil v3: las capas tienen `translation`, `rotation`, `scale`, `parent`. Los pegs son Empties
  usados como padre de capa. `grease_pencil_add` coloca el objeto en el cursor 3D (causa del Y≠0 en el importador).
- **No crear, duplicar ni cambiar de entorno de trabajo desde Python en Blender 5.3**: provocó un cierre del programa
  (0.16.0). El botón «Harmony Layout» solo configura el entorno actual.
- Las comprobaciones se hacen con `python -m py_compile` y, para Harmony, `npx acorn --ecma5`.

## Extensión: qué incluye (0.17.0)

Panel *Drawing* (crear/duplicar/borrar dibujo, hold, flip, onion, mesa de luz), Onion Skin estilo Harmony (1–10 con
opacidades), Layers, Scene (Set up 2D scene, Harmony Layout, Clean Canvas), Timing, Flipping (con salto entre K/B/I),
Peg con jerarquía, Quick Edit, selección por clic (Alt+clic capa, Ctrl+Shift+clic objeto), Shift & Trace, Animation
Disc (disco con dos barras de pegs que gira con el lienzo), integración con Grease Pencil Tools (guardar y restaurar
rotación). Atajos listados en el panel de la extensión.

## Pendiente (ideas por orden de utilidad)

1. Probar en Blender 0.14–0.17 y corregir lo que falle (pegs, Quick Edit, cabecera, flipping, disco).
2. Paletas de Harmony `.plt` (leer y escribir). Referencia con licencia GPL: `pegbar_palettes_brushes/palettes.py`
   en https://github.com/danilars-maker/pegbar-blender
3. Ciclos (bucle, ping-pong, aleatorio) e intercalados automáticos (Pegbar: `trace_cycles.py`, `inbetweens.py`).
4. X-sheet (Pegbar: `xsheet.py`, `thumbs.py`).
5. **Lip-sync con Papagayo** (importar `.dat` de exportación MOHO a una capa de bocas; mapa fonema → dibujo) y
   Rhubarb. Referencia: Pegbar `lipsync.py`. Falta un `.dat` real para comprobar el formato.
6. Entorno «Harmony 2D» propio: prepararlo a mano, guardarlo en un `.blend` y añadirlo con Append (nunca por Python).
7. Cuadrícula de 12 campos y zonas seguras sobre la cámara.
8. Exportación V2 (3D con pegs): cámara y escala de Y aproximadas, degradados, bitmaps y cutter sin resolver.

## Version para Harmony 22 (Anim22)

PC del estudio con solo Harmony 22 (sin escritura SVG). Archivos propios, sin tocar los Anim2D_*:
- `harmony/v22/Anim22_Export.js` (boton: exporta dibujos a `<escena>/anim2d_drawings`) y `Anim22_Blender.js` (exporta, construye el .blend con Blender en segundo plano y lo abre).
- `blender/anim22_build.py` (usa `harmony_scene_to_blend.py` + `harmony_xstage.py`), `install_windows_22.ps1` (instala en `2200-scripts`).
- Probado en Harmony 22 Premium + Blender 5.3.1 con la escena Sq08_06: 6 capas, 144 dibujos, 0 SVG que faltan; el personaje aparece en la vista de camara.
- Sin comprobar: posicion/escala respecto a la camara de Harmony, rellenos/degradados, capas bitmap (el fondo no aparece).
