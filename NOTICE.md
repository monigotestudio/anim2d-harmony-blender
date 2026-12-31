# Notices and credits

Anim2D: Harmony → Blender
Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
Licensed under the GNU General Public License v3.0 or later (see LICENSE).

## Third-party material

All code in this repository was written for this project on top of the public Toon Boom Harmony
and Blender scripting APIs. No code from Toon Boom's sample scripts is included.

### Grease Pencil Tools
The optional `anim2d_tools` extension can work alongside
[Grease Pencil Tools](https://extensions.blender.org/add-ons/grease-pencil-tools/)
by Samuel Bernou and contributors (GPL-3.0-or-later). None of its code is included.

### Grease Pencil Shift & Trace
`blender/anim2d_tools/shift_and_trace.py` is the "Grease Pencil Shift & Trace" extension 5.2.10
(GPL-3.0-or-later; manifest maintainer "Shift and Trace"), included with a few integration changes
described in the file header (panels in the "2D Anim" tab, K/B/I filter, registration from `__init__.py`).

### Pegbar by Coffee Cat
`blender/anim2d_tools/audio.py` is adapted from the audio part of Pegbar
([danilars-maker/pegbar-blender](https://github.com/danilars-maker/pegbar-blender) v0.16.0, GPL-3.0-or-later):
the waveform envelope, the Dope Sheet waveform drawing and the import/remove audio operators. Changes are listed
in the file header (settings stored on the scene, no thumbnail offset, panel in the "2D Anim" tab).

### Blender SPA
The Peg, Flipping, Quick Edit and layer-picking features follow ideas described in the public
[Blender SPA user documentation](https://the-spa-studios.github.io/blender-spa-userdoc/).
No code from Blender SPA is included.

## Trademarks
"Toon Boom" and "Harmony" are trademarks of Toon Boom Animation Inc. "Blender" is a
trademark of the Blender Foundation. This project is not affiliated with or endorsed
by either.
