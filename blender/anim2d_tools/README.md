# 2D Animation Tools

Traditional 2D animation helpers for Grease Pencil in Blender 5.x.

Independent add-on inspired by the workflow described in the Blender SPA
documentation. It contains no code from Blender SPA.

## Install

Edit > Preferences > Get Extensions > top-right arrow > Install from Disk,
then choose `anim2d_tools-0.6.0.zip`.

The tools live in the 3D Viewport sidebar (press N), tab **2D Anim**.

## Features

- **Scene**: one-click 2D scene (resolution, fps, white background, Standard
  view transform, orthographic camera, auto key, canvas object in Draw mode).
- **Timing**: copy or blank drawing to the next frame, insert / remove time
  (shifts later drawings, skips locked layers), previous / next key, flip canvas.
- **Layers**: layer rows with onion / hide / lock toggles.
- **Onion Skin**: ghosts with a switch and an opacity for each drawing, like
  the Toon Boom Harmony onion skin panel (see below). Blender's own onion skin
  settings stay available in a collapsed sub-panel.
- **Shift & Trace**: see a reference drawing moved, rotated and scaled so you
  can trace over it. Non-destructive: it is only an overlay, nothing in your
  drawings changes, and turning it off or pressing Reset puts it back.
- **Dope Sheet**: larger keys, brighter grid and Grease Pencil view; restorable.
- **Grease Pencil Tools** (optional, separate extension): its panel is shown in
  this same tab, with a panel for what it adds to this workflow (see below).

## Onion Skin (Harmony style)

Harmony's onion skin panel has numbered buttons 1-10 before and 1-10 after the
current drawing, each turning that ghost on or off, with a vertical slider
under each one for its opacity. Blender's own onion skin cannot do that (it
only has one global fade), so this add-on draws the ghosts itself as a
viewport overlay. It never changes your drawings.

Tick the checkbox in the **Onion Skin** panel header (or press Ctrl+Alt+O).
Turning it on switches off Blender's own onion skin overlay in the 3D views so
the ghosts are not drawn twice.

- **Red and green squares**: colour of the drawings before and after. The
  drop-down between them picks **By Drawings** (the n-th drawing before or
  after, as Harmony does) or **By Frames** (the drawing shown n scene frames
  away).
- **K, B, I**: which kinds of drawing may be shown: key, breakdown, in-between.
  Blender has no in-between type, so *I* means every other kind (moving hold,
  extreme, jitter, generated). Set the type of a drawing in the Dope Sheet.
  Harmony's "retake" filters (Ka, Ba, Ia) are not available.
- **Layers**: also show the ghosts of the other visible layers (otherwise only
  the active layer's).
- **Before / After lists**: one row per ghost, 1 being the nearest. The number
  button turns that ghost on or off and the slider next to it sets its opacity.
  Harmony lays these out as columns with vertical sliders; Blender panels have
  no vertical sliders, so the grid is turned 90 degrees.
- The ghosts are outlines only (no fills), and single-point strokes are not
  shown.

### Blender's own onion skin

Still available, collapsed, under **Onion Skin (Blender)**. Modelled on the
controls the Harmony documentation describes for its onion skin bar:

- **Onion** button: show or hide Blender's own onion skins in the viewport (also
  the checkbox in the panel header). Ctrl+Alt+O is for the Harmony-style one above.
- **Light Table** button (Ctrl+Alt+L): fades the other layers so the active one
  stands out; its opacity slider appears while it is on. Harmony's own shortcut
  is Shift+L, which is already used by Blender, so Ctrl+Alt+L is used here.
- **Onion Skin in Other Layers**: turns onion skin on for every layer, or back
  to the active layer only.
- **Red row / green row**: `-` and `+` buttons and a number for how many
  drawings are shown **before** (red) and **after** (green) the current one.
  Defaults are red for previous and green for next, as in Harmony.
- **Keyframes / Frames / Selected**: *Keyframes* counts drawings, which is what
  Harmony does; *Frames* counts scene frames.
- **Show**: only a given kind of drawing (key, breakdown, in-between...). Blender
  allows one kind at a time, whereas Harmony has one toggle per kind.
- Custom colours, fade and opacity. Opacity is a Blender setting; Harmony's
  docs do not describe an equivalent.
- Presets: Timing, Rough, Keys (key drawings only) and Off.

Not implemented: Harmony's draggable range markers in the timeline.

## Grease Pencil Tools (separate extension)

[Grease Pencil Tools](https://extensions.blender.org/add-ons/grease-pencil-tools/)
is a different extension by Samuel Bernou and contributors (GPL-3.0 or later).
It is **not** included here and none of its code is copied; this add-on only
works alongside it when you have installed and enabled it. Without it, the
**Grease Pencil Tools** panel just offers a link to its download page.

With it installed:

- Its sidebar panel (Box Deform, Straight Stroke, Zoom 1:1 / Fit, Reset / Save
  Rotation, Camera Mirror Flip) is moved into the **2D Anim** tab. This only
  changes that extension's own *Category* preference, and it is reversible: the
  arrow next to "Its panel is in this tab" moves it back, as does turning off
  *Keep Grease Pencil Tools in the 2D Anim tab* in this add-on's preferences, or
  disabling this add-on. The panel is placed a moment after Blender starts,
  because that extension may load after this one.
- The **Grease Pencil Tools** panel here adds buttons for **Layer Navigator**
  and **Rotate Canvas**, which its own panel does not list, and shows the
  shortcuts currently bound to Box Deform, Rotate Canvas, Layer Navigator and
  Timeline Scrub. They are read from your keymap, so they follow any change
  you make in Preferences > Keymap.

Its default shortcuts do not overlap with this add-on's (Ctrl+Alt+letter and
arrow keys): Box Deform is Ctrl+T, Layer Navigator Y, Timeline Scrub
Alt+Middle Mouse and Rotate Canvas Ctrl+Alt+Middle Mouse.

Two flip buttons: **Flip Canvas** (this add-on) mirrors the *view* only, while
**Camera Mirror Flip** (Grease Pencil Tools) inverts the camera's X scale, so
it also mirrors renders until you flip it back. If Flip Canvas does not work
for you, use Camera Mirror Flip.

## Flip Canvas

Mirrors the view horizontally. Blender describes this flip as flipping *the
camera view*, so the button puts the viewport in camera view first when the
scene has a camera (run **Set Up 2D Scene** if it has none). The button stays
pressed while the view is flipped. Shortcut: Ctrl+Alt+F.

## Shift & Trace

1. Select your Grease Pencil object and tick **Shift & Trace** in the panel
   (or press Ctrl+Alt+T).
2. Choose the reference drawing:
   - **Previous**: the last drawing before the current frame (default).
   - **Current**: the drawing shown at the current frame.
   - **Custom**: the drawing at a fixed frame, whatever the playhead does.
3. Choose **Active Layer** or **All Layers** (visible ones).
4. Move / Rotate / Scale it with the mouse (buttons or Ctrl+Alt+G / R / S).
   Click or Enter confirms, Esc or right click cancels. The canvas has to be
   seen from the front or through the camera.
5. Fine tune with the numeric fields or nudge with Alt+Shift+Arrows.
6. Draw over the orange reference. Untick the checkbox or press Reset when done.

Rotation and scale pivot around the centre of the reference's bounding box.

### Apply to Current Frame

Instead of tracing by hand you can copy the shifted reference into your
drawing: **Apply to Current Frame** (or Ctrl+Alt+A).

- The reference strokes are added, with the transform applied, to the drawing
  at the current frame. A keyframe is created there if there is none.
- Line weight follows the scale (radius is multiplied by it); opacity, material,
  colours and cyclic strokes are copied as they are.
- It adds strokes; it never replaces what is already drawn. Use Undo to revert.
- With **All Layers**, each layer is copied into its own drawing at the current
  frame.
- Locked layers are skipped, and it refuses to copy a drawing onto itself.

## Shortcuts (3D Viewport)

| Keys | Action |
| --- | --- |
| Ctrl+Alt+Right | Copy drawing to next frame |
| Ctrl+Alt+B | Blank drawing on next frame |
| Ctrl+Alt+Up | Insert time |
| Ctrl+Alt+Down | Remove time |
| Ctrl+Alt+F | Flip canvas |
| Ctrl+Alt+O | Toggle the Harmony-style onion skin |
| Ctrl+Alt+L | Toggle light table |
| Ctrl+Alt+T | Toggle Shift & Trace |
| Ctrl+Alt+G / R / S | Shift & Trace move / rotate / scale |
| Ctrl+Alt+A | Shift & Trace: apply to current frame |
| Alt+Shift+Arrows | Nudge the shifted reference |

## Known limits

- Blender 5.3 exposes only a few Dope Sheet theme colours to Python, so the
  "readable" option is modest.
- The layer list is drawn by hand because the layer collection has no active
  index in the 5.x API.
- Shift & Trace draws the reference as outlines (no fills), and single-point
  strokes are not shown.
- If the overlay cannot be drawn, the panel shows the error and the tool turns
  itself off for the rest of the session instead of flooding the console.
