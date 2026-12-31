# Anim2D: Harmony → Blender (Grease Pencil)

*[Versión en español: LEEME.md](LEEME.md)*

![Blender's 2D Animation workspace with the 2D Animation Tools extension: a Grease Pencil drawing on an animation disc that turns with the canvas](docs/images/animation-disc.png)

Export drawing layers from **Toon Boom Harmony** as SVG and bring them into **Blender** as Grease Pencil objects, in a ready-to-use 2D setup, at the same scale and position as in Harmony.

One button inside Harmony: pick the layer in a dialog and the script creates the vector Composite and the SVG Write node, renders the `frames` folder and opens Blender with everything imported.

![Harmony / Blender equivalences: where each Harmony tool lives in Blender with the 2D Animation Tools extension](docs/images/equivalencias.png)

<!-- A short GIF or video of the export button in action would go well here. -->

Only have Harmony 22? There is a [specific version for Harmony 22](#harmony-22-specific-version-windows).

Tested on: Harmony Premium 25.2 (macOS) and Harmony Premium 24 (Windows 11), both with Blender 5.3.
Both the scripts and the Windows installer are tested. If something fails on your setup, please report it in an issue.

License: **GPL-3.0-or-later** (see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md)).

---

## The Harmony buttons

| | Button | What it does | Status |
|---|---|---|---|
| <img src="harmony/script-icons/Anim2D_ExportSetup.png" width="64" alt=""> | **Anim2D_ExportSetup** | Pick layers, render them as SVG and open Blender with everything imported. | Stable |
| <img src="harmony/script-icons/Anim2D_ExportDrawings.png" width="64" alt=""> | **Anim2D_ExportDrawings** | Export every drawing of the scene, to rebuild the whole scene in Blender from the `.xstage`. | **Experimental** |
| <img src="harmony/script-icons/Anim2D_OpenInBlender.png" width="64" alt=""> | **Anim2D_OpenInBlender** | Open Blender with a `frames` folder you already rendered. | Stable |
| <img src="harmony/script-icons/Anim2D_ExportRemove.png" width="64" alt=""> | **Anim2D_ExportRemove** | Remove the `A2D_` nodes the export created. | Stable |

> [!WARNING]
> **Full scene export is still incomplete.** Rebuilding a whole scene from the `.xstage` (`Anim2D_ExportDrawings` + *File → Import → Harmony scene*) works, but:
> - **the camera's lateral and vertical motion is offset** (size and zoom match): fix the framing by hand for now;
> - layers with their own pegs may have the same offset (not yet checked);
> - **bitmap drawings** (e.g. a `.psd` or `.png` background) come out empty: only vectors are exported;
> - Bézier and velocity curves are interpolated linearly; skew, 3D rotation and effects are ignored;
> - variable line width is approximated by its average;
> - tested on one production scene (5 layers, 160 frames at 25 fps).
>
> The per-layer export (`Anim2D_ExportSetup`) does not have these limits. You can help fix the camera by sending the `calib.txt` from your scenes in an issue.

## Features

- **Harmony → Blender in one click**: dialog to choose a layer, the current Node View selection or all drawing layers; renders and opens Blender.
- **Correct scale and framing**: each SVG is the full camera frame, so drawings land in place with no pivot marks.
- **One Grease Pencil object per layer**, one drawing per exposure change (holds are kept as a single drawing), Harmony's resolution and fps, a front orthographic camera fitted to the frame.
- **Experimental, still incomplete: rebuild a `.blend` from the `.xstage`** — reads the real exposure sheet, peg and camera motion, stacking order and audio.
- **Optional Blender extension "2D Animation Tools"**: Harmony-style onion skin, timing tools (insert/remove time, copy/blank drawing to next frame), Shift & Trace, flip canvas, light table, 2D scene setup.

## Automatic updates (Blender extension repository)

Add this repository once and Blender will check for new versions and offer **Update**:

1. Blender > Edit > Preferences > Get Extensions > Repositories (the arrow at the top right) > **+** > *Add Remote Repository*.
2. URL: `https://raw.githubusercontent.com/monigotestudio/anim2d-harmony-blender/main/docs/extensions/index.json`
3. Name it e.g. "Monigotes 2D", leave *Check for Updates on Start* on, and enable *Allow Online Access* if Blender asks.
4. Install **2D Animation Tools** from the list. Later updates appear in the *Extensions* tab with an Update button.

(Maintainers: after bumping the version run `python3 tools/make_extension_repo.py` and push; it regenerates `docs/extensions/`.)

## Harmony 22 (specific version, Windows)

Harmony 22 has no SVG Write node, so the main button cannot work there. For machines that only have Harmony 22 there is a **separate version, `Anim22`**, with its own files. It does not touch or replace the `Anim2D_*` scripts above.

- It reads the vector drawings directly with scripting (`Drawing.getData`) and writes one SVG per drawing; Blender 5.x then rebuilds the scene from the `.xstage` + those SVGs.
- Two buttons in Harmony's script toolbar: **Anim22_Export** (a dialog lets you pick the layers, or all, with a progress bar and a Cancel button) and **Anim22_Blender** (the same, then it builds a `.blend` next to the scene and opens it in Blender).
- Only vector drawing layers are exported. Background images/bitmaps, fills and gradients are **not** handled yet.
- Tested on Harmony 22 Premium + Blender 5.3 (Windows) with one real scene: 6 layers, 144 drawings imported, framing matches Harmony on frame 1. Animation of layers/camera over time is not verified, and the `install_windows_22.ps1` installer has not been run on another machine yet (the scripts were tested installed by hand).

Install (Windows): unzip, open PowerShell **in the unzipped folder** and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows_22.ps1
```

`-ExecutionPolicy Bypass` applies only to this run. The installer copies the scripts to `...\Toon Boom Harmony Premium\2200-scripts` and finds the newest Blender; restart Harmony 22 and enable the script toolbar (Window > Toolbars > Scripts). Files: `harmony/v22/` (scripts, icons, `buttonlist.xml`), `blender/anim22_build.py`, `install_windows_22.ps1`.

## Contents

```
anim2d-harmony-blender/
├── README.md / LEEME.md      documentation (English / Spanish)
├── LICENSE, NOTICE.md        GPL-3.0 license and third-party credits
├── CHANGELOG.md
├── install_mac.command       macOS installer
├── install_windows.ps1       Windows installer
├── install_windows_22.ps1    Windows installer for Harmony 22 (separate Anim22 version)
├── harmony/
│   ├── Anim2D_ExportSetup.js     main button: dialog + nodes + render + open Blender
│   ├── Anim2D_ExportDrawings.js  (experimental) every drawing as SVG, to rebuild the .blend
│   ├── Anim2D_OpenInBlender.js   only opens Blender with an already rendered frames folder
│   ├── Anim2D_ExportRemove.js    removes the A2D_ nodes and elements
│   ├── buttonlist.xml            registers the 4 buttons
│   ├── script-icons/*.png
│   └── v22/                      Anim22 version for Harmony 22 (own scripts, icons, buttonlist)
├── blender/
│   ├── harmony_gp_import.py      Blender add-on (frames folder and .xstage import, single file)
│   ├── harmony_xstage.py         .xstage reader (already inside the add-on; for command-line use)
│   ├── harmony_scene_to_blend.py .blend builder (already inside the add-on; for command-line use)
│   └── anim2d_tools/             (optional) "2D Animation Tools" extension source
└── tools/build_extension.sh  builds anim2d_tools-<version>.zip
```

## Requirements

- Toon Boom Harmony Premium 24 or 25 (QtScript/ES5).
- Blender **5.0 or later** (uses the native SVG → Grease Pencil importer, `wm.grease_pencil_import_svg`).
- The Harmony scene must be in a folder where Harmony can create subfolders (see *Known issues*).

## Install

### macOS
1. Unzip.
2. Double-click `install_mac.command` (if macOS blocks it: right-click → Open).
3. The installer finds Harmony's scripts folder and the Harmony and Blender apps, copies the scripts, icons and importer, writes the paths into the scripts and adds the 4 buttons to `buttonlist.xml` without touching your existing ones.
4. Restart Harmony.

### Windows
1. Unzip.
2. Open PowerShell **in the unzipped folder**: in File Explorer, click the address bar, type `powershell` and press Enter.
3. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
   ```
   `-ExecutionPolicy Bypass` applies only to this run, so you don't need to change any system setting. (Right-click → *Run with PowerShell* also works when your execution policy allows it.)
4. Restart Harmony.
It picks the Harmony that matches the scripts folder you choose (`2400-scripts` → Harmony 24) and the newest Blender.
On Windows the scripts start Harmony (`-batch`) and Blender through a small `.bat` written to your `%TEMP%` folder, because Harmony's `Process2` does not quote paths with spaces (Blender then reports *"The file is not a valid Blender file"*). Nothing to configure.

### Manual
1. Copy into Harmony's scripts folder (`…/Toon Boom Harmony Premium/2500-scripts/`): the 4 `.js` files from `harmony/`, `buttonlist.xml` (or add its 4 lines to yours), the `script-icons/` folder and `blender/harmony_gp_import.py`.
2. In `Anim2D_ExportSetup.js` and `Anim2D_OpenInBlender.js` replace:
   - `__HARMONY_BIN__` → Harmony executable
     (macOS: `/Applications/Toon Boom Harmony 25.2 Premium/Harmony 25.2 Premium.app/Contents/MacOS/Harmony Premium`);
   - `__BLENDER_BIN__` → Blender executable
     (macOS: `/Applications/Blender.app/Contents/MacOS/Blender`; Windows: `C:/Program Files/Blender Foundation/Blender 5.0/blender.exe`);
   - `__IMPORTER__` → full path of the copied `harmony_gp_import.py`.
   On Windows use forward slashes `/`.
3. Restart Harmony.

Show the buttons: *Windows → Toolbars →* enable the scripting toolbar.

### Optional: importer inside Blender
*Edit → Preferences → Add-ons → Install from Disk…* → `blender/harmony_gp_import.py`. It adds *File → Import → Harmony SVG frames (folder)* and *Harmony scene (.xstage)*.

The **2D Animation Tools** extension is separate: download `anim2d_tools-<version>.zip` from *Releases* (or build it with `tools/build_extension.sh`) and install it from *Preferences → Get Extensions → Install from Disk*. Its own documentation is in [`blender/anim2d_tools/README.md`](blender/anim2d_tools/README.md).

## Usage

1. In Harmony, open and **save** your scene.
2. Click the cube button (**Anim2D_ExportSetup**).
3. Choose the layer, whether to render the SVGs and whether to open Blender, then click *Export*.
4. The script creates `A2D_Comp_<layer>` and `A2D_Write_<layer>` (`frames/final-<layer>-0001.svg`, …), saves the scene, renders with `Harmony -batch`, writes `anim2d_scene.json` (resolution and fps) and opens Blender.
5. In Blender, the `Harmony` collection holds one Grease Pencil object per layer, with the camera view active.

- **Remove the setup**: **Anim2D_ExportRemove** deletes the `A2D_` nodes. Exporting again rebuilds them.
- **Only open Blender** (already rendered): **Anim2D_OpenInBlender**.

### Rebuild a .blend from the .xstage (experimental)
1. In Harmony, save and click **Anim2D_ExportDrawings**: writes every drawing as SVG in model coordinates to `<scene>/anim2d_drawings/<element>/<drawing>.svg`, plus `calib.txt`.
2. In Blender: *File → Import → Harmony scene (.xstage)*.

Command line:
```
blender -b --python harmony_scene_to_blend.py -- "/path/scene.xstage" "/path/anim2d_drawings" out.blend [--disabled]
```

This path is experimental: see the limits in [The Harmony buttons](#the-harmony-buttons). Details in LEEME.md §4b.

## Known issues

- *"Cannot create the folder for element…" when saving*: Harmony cannot write inside the scene folder (seen with scenes in Downloads). Move the scene elsewhere.
- *Blender opens and says "not a valid Blender file"* (Windows): make sure you are on version 0.2.0 or later of the scripts and that you **restarted Harmony** after copying them (Harmony keeps scripts in memory).
- *The buttons do not appear*: enable *Windows → Toolbars → Scripts* and restart Harmony. Each Harmony version has its own folder (`2400-scripts` for 24, `2500-scripts` for 25).
- *No new SVGs in `frames`*: check *Windows → Message Log* for `[Anim2D]` lines and that `harmonyBin` points to the right executable.
- *Your old Write node also renders*: `-batch` renders every enabled Write node. Disable the ones you don't want.
- The script **saves the scene** before rendering.
- Layers inside groups are listed as `Group/Layer`, but new nodes are created at the root; complex groups untested.

## Uninstall
1. In Harmony, click **Anim2D_ExportRemove** in every scene you exported.
2. Delete from the scripts folder: `Anim2D_*.js`, `harmony_gp_import.py`, `harmony_xstage.py`, `harmony_scene_to_blend.py`, `script-icons/Anim2D_*.png` and the `Anim2D_` lines in `buttonlist.xml`.

## Contributing
Bug reports and test results are very welcome, especially for other Harmony/Blender versions, and `calib.txt` files from your scenes (to fix the camera offset). Please use the bug report template and include your OS, versions and the `[Anim2D]` lines from Harmony's Message Log.

## Author
Made by **Monigotes Estudio 2.0** — [info@monigotestudio.com](mailto:info@monigotestudio.com).
For studio pipeline integration or custom tools, get in touch.

## License
GPL-3.0-or-later. You may use, modify and redistribute it, including in commercial work; modified versions you distribute must stay GPL and ship their source. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

Not affiliated with Toon Boom Animation or the Blender Foundation. "Toon Boom" and "Harmony" are trademarks of Toon Boom Animation Inc.; "Blender" is a trademark of the Blender Foundation.
