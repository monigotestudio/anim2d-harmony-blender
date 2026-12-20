# Changelog

## 0.1.0 — first public release

- Harmony: `Anim2D_ExportSetup`, `Anim2D_OpenInBlender`, `Anim2D_ExportRemove` buttons; experimental `Anim2D_ExportDrawings`.
- Blender: `harmony_gp_import.py` add-on (frames folder import and experimental `.xstage` scene rebuild).
- Optional "2D Animation Tools" extension 0.6.0.
- macOS installer; Windows installer (untested).
- `Anim2D_ExportDrawings` rewritten from scratch (no Toon Boom sample code); calibration now finds the camera, its peg and sample layers in any scene; fills with holes use `evenodd`; coordinates rounded to 3 decimals; one failed drawing no longer stops the export.
- Known: camera offset in the `.xstage` path.
