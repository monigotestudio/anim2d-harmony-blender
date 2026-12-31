# Changelog

## Extension 0.19.4

- Fixed an error that broke the Scene panel in Blender 5.2: `RegionView3D.use_view_flip_x` only exists from 5.3. Flip Canvas now says it needs 5.3 instead of failing. Other 5.3-only calls may still exist (the extension was developed on 5.3).

## Extension 0.19.3

- Audio: fixed the panel not showing the decode error text (it looked it up by strip name instead of sound name).

## Extension 0.19.2

- Audio: waveform decoding tries several aud methods and, for plain WAV files, a standard-library reader, because Blender 5.2 reported "Cannot decode" where 5.3 worked. The panel shows the real error text if it still fails. Only the fallback was tested (outside Blender).

## Extension 0.19.1

- Audio: the panel now says why a waveform is missing (cannot decode the file, drawing error, or how many times it was drawn).

## Extension 0.19.0

- **Audio** (new panel in the 2D Anim tab): import a sound file, hear it while you drag the playhead (audio scrub, on by default)
  and see its waveform in the Dope Sheet / Timeline. Per-sound mute, volume and remove; waveform on/off and height.
  Adapted from the audio part of Pegbar v0.16.0 (GPL-3.0-or-later, attribution in NOTICE.md). Only the envelope maths was
  tested outside Blender; the panel, the waveform drawing and the scrubbing still need a real Blender 5.x test.

## Extension 0.18.1

- Fit Harmony Layers to Camera: new "Scale ×" option to correct the automatic fit by hand.

## Extension 0.18.0

- **Fit Harmony Layers to Camera** (Scene panel): puts the Harmony Grease Pencil objects you appended into another scene in front of
  that scene's camera (any lens/position), rotated to face it and scaled so the Harmony frame fills the camera frame. Options: distance,
  fit width/height, follow camera or fixed in the world. Not tested in Blender yet (only compiled).

## Extension 0.17.0

- **Harmony-style drawing controls**: new *Drawing* panel at the top of the 2D Anim tab with Create
  Drawing, Duplicate Drawing, Delete Drawing, Hold +1/-1, flip back/forward/play, Onion Skin and Light
  Table. The same buttons sit in the viewport tool header. Shortcuts: Ctrl+Alt+N create, Ctrl+Alt+Shift+D
  duplicate.
- Panel order now follows Harmony: Drawing, Onion Skin, Layers, then the rest.
- Layers panel: move layer up/down and duplicate layer.

## Extension 0.16.1

- **Fix: crash of Blender 5.3** when pressing the *Harmony 2D Workspace* button (it created and
  switched workspaces from Python). The button is now **Harmony Layout**: it configures the
  current workspace only and never creates or switches workspaces.

## Extension 0.16.0

- **Harmony 2D workspace** (button at the top of the Scene panel): a copy of Blender's "2D Animation"
  workspace set up Harmony-style: camera view on paper colour, no grid/axes/cursor/gizmos, tools on
  the left, the 2D Anim tab on the right, dope sheet in Grease Pencil mode at the bottom, draw mode on.
  *Clean Canvas* toggles the 3D clutter in any viewport.

## Extension 0.15.2

- Animation Disc: on/off checkbox in the panel header and shortcut Ctrl+Alt+D.

## Extension 0.15.1

- Animation Disc redrawn after a real plexiglass disc: two long ruler peg bars (top and bottom,
  overhanging the disc) with centre and slot pegs, and a hole near the rim on each side.

## Extension 0.15.0

- **Animation Disc**: when the canvas is rotated (Grease Pencil Tools' Rotate Canvas) a round
  disc with degree ticks, a peg bar and the angle turns with the drawing, like Harmony's
  animation disc. Viewport overlay only. Options in the new *Animation Disc* panel
  (when rotated / always / off, outside dimming, size, angle label).

## Extension 0.14.1

- Shift & Trace: the transform box no longer closes when flipping to a frame without a reference drawing; new on/off toggle in the Flipping panel and Ctrl+Alt+T.

## 0.2.0

- Importer: the Grease Pencil objects are always placed on the XZ plane with Y = 0 and no rotation (they used to take the 3D cursor / view alignment when created).
- **Windows**: Harmony and Blender are launched through a small `.bat` in `%TEMP%` (Harmony's `Process2` does not quote paths with spaces, so Blender received pieces of the path as files: "The file is not a valid Blender file"). Mac/Linux behaviour is unchanged. Tested on Harmony 24 + Blender 5.3 (Windows 11).
- `install_windows.ps1`: picks the Harmony version that matches the chosen scripts folder and writes the scripts as UTF-8 without BOM.
- Extension **2D Animation Tools 0.14.0** (was 0.6.0): Flipping box (K/B/I filters, Mark as), horizontal onion-skin controls and header strip, Harmony-style onion drawing, Shift & Trace included (GPL-3.0-or-later, see NOTICE), Peg panel with pegs that hang from other pegs, Quick Edit (lasso + transform), Alt+click layer picking and fade of inactive layers, automatic Save Rotation for Grease Pencil Tools. Not tested inside Blender yet beyond the logic; please report problems.

## 0.1.0 — first public release

- Harmony: `Anim2D_ExportSetup`, `Anim2D_OpenInBlender`, `Anim2D_ExportRemove` buttons; experimental `Anim2D_ExportDrawings`.
- Blender: `harmony_gp_import.py` add-on (frames folder import and experimental `.xstage` scene rebuild).
- Optional "2D Animation Tools" extension 0.6.0.
- macOS installer; Windows installer (untested).
- `Anim2D_ExportDrawings` rewritten from scratch (no Toon Boom sample code); calibration now finds the camera, its peg and sample layers in any scene; fills with holes use `evenodd`; coordinates rounded to 3 decimals; one failed drawing no longer stops the export.
- Known: camera offset in the `.xstage` path.

## Anim22 (Harmony 22)
- Nuevos `Anim22_Export.js`, `Anim22_Blender.js`, `anim22_build.py` e `install_windows_22.ps1`; no cambian los scripts Anim2D_* existentes.
- Anim22: dialogo para elegir capas (o todas), barra de progreso con Cancelar y contador de dibujos; los scripts ya no se autoejecutan (el boton los llamaba dos veces).
- Anim2D_ExportSetup.js y Anim2D_ExportDrawings.js: barra de progreso con boton Cancelar (ExportDrawings: contador de dibujos; ExportSetup: preparacion de capas, guardado, render y apertura de Blender). Sin probar aun en Harmony 24/25.
