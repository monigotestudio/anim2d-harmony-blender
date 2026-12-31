# 2D Animation Tools

Traditional 2D animation helpers for Grease Pencil in Blender 5.x.

Independent add-on inspired by the workflow described in the Blender SPA
documentation. It contains no code from Blender SPA.

## Install

Edit > Preferences > Get Extensions > top-right arrow > Install from Disk,
then choose `anim2d_tools-0.11.0.zip`.

The tools live in the 3D Viewport sidebar (press N), tab **2D Anim**.

## Features

- **Scene**: one-click 2D scene (resolution, fps, white background, Standard
  view transform, orthographic camera, auto key, canvas object in Draw mode).
- **Timing**: copy or blank drawing to the next frame, insert / remove time
  (shifts later drawings, skips locked layers), previous / next key, flip canvas.
- **Flipping**: step or flip through drawings by kind, like Harmony's K / B / I
  filters. Switch on any of **K** (key), **B** (breakdown), **I** (in-between;
  in Blender this is every drawing that is not a key or breakdown). **Prev** /
  **Next** jump to the nearest drawing of those kinds (Ctrl+Alt+, and
  Ctrl+Alt+.), the end buttons go to the first / last, and **Flip**
  (Ctrl+Alt+P) plays only those drawings at the fps you set, looping if the
  loop button is on; Esc, right click or Enter stops it. **Layers** makes it
  visit the drawings of all visible layers instead of the active one. **Mark as K / B / I**
  sets the kind of the current drawing (or of the drawings selected in the Dope
  Sheet); I uses Blender's *Moving Hold* type, which the Dope Sheet draws small
  and grey. You can also set any type yourself in the Dope Sheet (R).
  Browsing only changes the current frame.
- **Horizontal layout**: the Onion Skin panel now lays the 10 + 10 buttons out in
  rows (a row of numbered buttons with a row of opacity sliders under it, for the
  drawings before and for those after), and the Timeline / Dope Sheet header gets
  a compact strip with Onion, K B I, Prev / Next and Flip, like Harmony's bar.
  Vertical sliders do not exist in Blender, so the sliders are thin horizontal ones.
- **Layers**: layer rows with onion / hide / lock toggles.
- **Onion Skin**: ghosts with a switch and an opacity for each drawing, like
  the Toon Boom Harmony onion skin panel (see below). Blender's own onion skin
  settings stay available in a collapsed sub-panel.
- **Shift & Trace**: movable, rotatable, scalable reference with a transform box (see below).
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
- Ghosts are drawn like Shift & Trace draws its references: real stroke thickness, fills, and
  Bezier / Catmull-Rom / NURBS curves. **Colour** can be *Tint* (drawing colours tinted red / green,
  with an amount), *Material* (real colours) or *Flat*; **Thickness** scales the strokes and **Fills**
  turns the fills on or off.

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

## Save Rotation at start-up

Grease Pencil Tools' **Save Rotation** keeps the scene camera's angle so **Restore Rotation** can
return to it after you rotate the canvas. This add-on does that for you: a moment after Blender
starts or a file is opened, it stores the camera's rotation in the same custom property
(`stored_rotation` on the camera), so you never have to remember. An angle you saved yourself is
never replaced, and **Set Up 2D Scene** stores the new camera angle. Turn it off in this add-on's
preferences ("Save the camera rotation at start-up").

## Shift & Trace while flipping

Flipping between keys no longer closes the Shift & Trace transform box: on a frame with no reference drawing the box is simply hidden and returns on the next valid frame. Switch Shift & Trace on or off at any time with the toggle in the Flipping panel or Ctrl+Alt+T.

## Peg (keyable 2D transform of a layer)

Panel "Peg" in the 2D Anim tab, like a Harmony peg on a drawing layer. It drives
the layer's own transform, so keys appear in the dopesheet and graph editor and
render without the add-on. Written from scratch; the idea comes from the peg
system described in the Blender SPA documentation (no SPA code is used).

- Position (X, Z), rotation and uniform scale of the active layer.
- Pivot per layer (stored in the object as `anim2d_pegs`): rotating or scaling
  keeps the pivot fixed. "To 3D cursor" places it without moving the drawing.
- Key / Delete key insert or remove keys for the selected layers (or the active
  one) at the current frame. Reset returns to neutral without keying.
- Works in the object's XZ plane (the default front-view canvas); rotation turns
  around Y.

### Pegs with hierarchy

A peg is an Empty created at the origin of the drawing object (+ in the "Pegs"
box). Per row: link the active layer to it (click again to unlink), select it
(then G / R / S or the gizmo), key / delete key, choose its parent peg, hide its
symbol, remove it. A new peg becomes a child of the selected peg, so transforms
pass down; loops are refused. The panel stays available while a peg is
selected. Not included: muting a peg's animation.

## Quick Edit

Toggle with the button or Ctrl+Alt+Q. It puts Grease Pencil in Edit mode with
whole-stroke selection, the lasso tool (Shift adds, Ctrl subtracts) and the
move / rotate / scale gizmos on; toggling again returns to the previous mode and
tool. Buttons: select all / none / invert, copy, paste, duplicate, delete,
flip H / V, skew, move to layer, pivot choice and "3D cursor to selection". It
relies on Blender's own Edit-mode operators, so a command that this Blender
version does not have shows a warning instead of failing.

## Layers in the viewport

- Alt+click: the layer whose stroke is under the cursor becomes active.
- Ctrl+Shift+click: the same across drawing objects (also makes the object active).
- Fade inactive: switches Blender's own overlay options for inactive layers and
  objects (only the options that exist in your Blender are shown).

## Flip Canvas

Mirrors the view horizontally. Blender describes this flip as flipping *the
camera view*, so the button puts the viewport in camera view first when the
scene has a camera (run **Set Up 2D Scene** if it has none). The button stays
pressed while the view is flipped. Shortcut: Ctrl+Alt+F.

## Shift & Trace

Included from the extension **Grease Pencil Shift & Trace 5.2.10** (GPL-3.0-or-later; see the
header of `shift_and_trace.py` for what was changed). Its panels are at the bottom of the
**2D Anim** tab. Do not install the separate extension as well.

1. Tick Shift & Trace in its panel.
2. Choose the reference drawing with the - and + buttons (Alt+1 / Alt+2 pick previous / next).
3. Press Transform: drag inside to move, on the squares to scale, outside a corner to rotate.
4. Alt+T switches to Draw mode so you can draw with the reference in place.

**K / B / I** in the Referencias box choose which kinds of drawing the - and + buttons may pick as
reference (key, breakdown, in-between), the same filters as the onion skin. A reference set by hand
with an exact frame number ignores them.

It handles fills, Bezier / Catmull-Rom / NURBS curves, copy to the other drawing, reset, front
view and a diagnostic report. Its shortcuts can be changed in Preferences > Keymap.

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

## Known limits

- Blender 5.3 exposes only a few Dope Sheet theme colours to Python, so the
  "readable" option is modest.
- The layer list is drawn by hand because the layer collection has no active
  index in the 5.x API.
- If the overlay cannot be drawn, the panel shows the error and the tool turns
  itself off for the rest of the session instead of flooding the console.

## Audio

The **Audio** panel (2D Anim tab, collapsed by default) imports a sound file (wav, mp3, ogg, flac, m4a, aac, aif, opus).
You **hear it while you drag the playhead** (button *Hear while dragging*) and its **waveform is drawn in the Dope Sheet and Timeline**
(button *Waveform*, adjustable height). Each sound has mute, volume and remove. Import sets the scene to audio sync, so playback
drops frames instead of slowing down. Adapted from the audio part of Pegbar (see NOTICE.md); not yet tested in a real Blender 5.x.

## Animation Disc

In camera view, while the canvas is rotated, a round disc (degree ticks, peg bar at the bottom,
angle in the middle) turns with the drawing, like the animation disc in Harmony. The area outside
it is dimmed. It is a viewport overlay only. Configure it in the **Animation Disc** panel: show
*when rotated* (default) or *always*, plus dimming, size and the angle label.

## Harmony layout

The **Harmony Layout** button (top of the *Scene* panel) configures the workspace you are in, Harmony
style: camera view on paper colour without the 3D grid, axes, cursor or gizmos, the 2D Anim tab open,
the dope sheet in layers mode, and draw mode on. It only changes settings; it never creates or
switches workspaces (that crashed Blender 5.3 in version 0.16.0). Use it on Blender's "2D Animation"
workspace. **Clean Canvas** shows or hides the 3D clutter in any viewport.

## Drawing controls (Harmony style)

The **Drawing** panel (top of the 2D Anim tab) and the viewport tool header have **Create Drawing**
(Ctrl+Alt+N: a blank drawing at the current frame, or right after it if the frame already starts a
drawing), **Duplicate Drawing** (Ctrl+Alt+Shift+D), **Delete Drawing**, **Hold +1/-1**, flip
back/forward/play, **Onion Skin** and **Light Table**. Below it come the Harmony-style Onion Skin and
Layers panels (with move up/down and duplicate layer).
