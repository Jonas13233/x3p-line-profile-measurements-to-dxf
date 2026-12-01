# x3p-linienprofil-dxf

Convert **x3p line-profile measurements** (ISO 5436-2 / OpenGPS) into
CAD-ready geometry.

`.x3p` is the standardized exchange format for surface-profile metrology —
**not** a CAD format. This tool reads **1D line-profile (PRF)** measurement
data and produces a file you can open in AutoCAD, Inventor, Fusion 360,
SolidWorks or CATIA.

Typical use cases: thread profiles, ribs, shafts, radii, edges and other
contact/tactile contour measurements.

Open source, free to use, modify and redistribute (MIT license).

---

## Features

- Reads x3p contour/line profiles (`FeatureType = PRF`)
- Handles **absolute** (`A`) and **equidistant** (`I`) axes
- Automatically removes invalid measurement points (contact gaps / NaN)
- **`--center`**: centers the profile (X from 0, Z about the mean) — prevents an
  empty/black view in CAD
- **`--detrend`**: removes the linear slope so a thread/contour appears as a
  clean sawtooth profile
- Lossless conversion (all measurement points kept 1:1, 64-bit precision)
- Outputs: **DXF** (ODA/CAD-verified), CSV, terminal text plot

> **Note:** For **1D line profiles (PRF)** only. 2D areal scans (SUR) and
> point clouds (PCL) are not supported yet.

---

## Quick start (Windows)

**Try it without a measurement file:** Drop both synthetic profiles from
[`examples/`](examples/) into the viewer: [wave](examples/test-welle.x3p) and
[triangle](examples/test-dreieck.x3p). Switch between the previews, then
export the selected profile. Each spans 20 mm and contains 401 points.

1. Double-click `start.bat`. It checks for usable Python 3.10+ with Tcl/Tk. If missing, press **J** (yes) to install Python 3.13 for your Windows account via WinGet, or **N** to exit without installing. Without WinGet, install Python from python.org and restart.
2. The launcher installs missing GUI dependencies (`ezdxf`, `tkinterdnd2`, `Pillow`) in a project-local virtual environment. Internet is only needed for installation.
3. Drop X3P files onto the window or use **Dateien hinzufügen**. Select a file to preview the actual centered, detrended DXF polyline in mm.
   Use the preview arrows, left/right keys, or the dropdown to switch files. The caption shows the filename and position. Only the displayed profile is loaded.
4. Export the selected profile. Two independent checkboxes control the filename and folder. Uncheck the first to enter a custom DXF filename, or the second to select another output directory. Leave both checked to save beside the source using its name. No folders are scanned.

## Quick start (Linux desktop)

In the project directory, run:

```sh
./start.sh
```

This opens the same GUI as on Windows, including drag-and-drop, previews and
selective DXF export. Use a graphical X11 or Wayland session with XWayland.
If the executable bit was lost when unpacking a ZIP, run `sh start.sh`.
The launcher checks Python 3.10+, Tkinter, venv and the Xcursor library for drag-and-drop. On systems with APT
or DNF it offers to install the missing prerequisites **only after confirmation**;
on other distributions, install these with your system package manager.
Python GUI libraries are installed into a separate `.venv-linux/` on first
use; later launches reuse it. Do not start the GUI with sudo.

## Quick start (NixOS desktop)

From the project directory, use **`nix run .`** instead of `./start.sh`.
If flakes are disabled, enable them just for this command:

```sh
nix --extra-experimental-features 'nix-command flakes' run .
```

Run as your normal desktop user (X11 or Wayland with XWayland).
The flake supplies Python, Tk, Pillow, ezdxf and the native drag-and-drop
library from the Nix store. No pip, virtual environment, sudo or change to
`configuration.nix` is needed. The first run downloads/builds dependencies.
To run the GUI and DXF regression tests on a virtual display: `nix flake check`.

## Manual conversion (no GUI required)

```bash
# DXF in sawtooth thread-display mode (default for threads):
# --dxf without a path takes the same name as the input .x3p (datei.x3p → datei.dxf)
python3 x3p_convert.py measurement.x3p --dxf --zh 1 --center --detrend

# With an explicit output path:
python3 x3p_convert.py measurement.x3p --dxf profil.dxf --zh 1 --center
```

Prerequisite for DXF: install `ezdxf` in a Python virtual environment.
After Linux GUI setup you can run `./.venv-linux/bin/python` instead of `python3` above.

## Batch processing (multiple files)

Pass several `.x3p` files at once — each is converted and every output takes the
**same name as its input** (space and special characters and numbers are kept,
e.g. `Gewinde M12 (B-Spitze).x3p → Gewinde M12 (B-Spitze).dxf`).

```bash
python3 x3p_convert.py a.x3p b.x3p c.x3p --dxf --center --detrend --zh 1
# → a.dxf, b.dxf, c.dxf
```


---

## Options

| Option | Meaning |
|---|---|
| `--dxf [out.dxf]` | Write output as DXF CAD file. Without a path the name is taken from the input (datei.x3p → datei.dxf); with a path the explicit name wins |
| `--zh N` | Scales the Z axis. `--zh 1` = mm scale-true, `--zh 1000` = µm→mm (strongly exaggerated for viewing) |
| `--center` | Center the profile (X from 0, Z about mean) – avoids empty view |
| `--detrend` | Remove linear slope – makes threads visible as sawtooth |
| `--csv out.csv` | Also export raw X,Y,Z data as text |
| `--xz out.txt` | Two-column X/Z (for MountainsLab / MountainsMap import) |
| `--x3p out.x3p` | Re-serialize as x3p with equidistant axes (for Gwyddion etc.) |
| `--plt` | Show profile as a terminal text diagram |

**Default for thread profiles:** `--zh 1 --center --detrend`

**Batch:** give several `.x3p` files as arguments; each output keeps the input
file name (special characters and numbers preserved). An explicit output path is
only used in single-file mode — in batch mode every output is named after its
source file.

---

## Accuracy

The drawing is **as accurate as the measurement** — the conversion is
lossless and adds nothing:

| Parameter | Value (from measurement file) |
|---|---|
| X accuracy | ~ 1 µm (0.001 mm) |
| Z sampling resolution | 1 nm (0.000001 mm) |
| Point spacing (step) | 0.5 µm |
| Reference instrument | Mahr MarSurf CD 140, probe PG A 24-350-25 |

Points are stored as IEEE-754 `double`; all measurement points are kept
unchanged (no interpolation, no smoothing).

---

## Understanding thread measurements

A tactile scan across a thread yields an absolute Z curve dominated by a
**strong linear slope** (the probe travels at an angle through the thread
flanks). The actual thread profile is only a small waviness on top of that
slope:

- **Without `--detrend`** → looks like "just lines" / a diagonal
- **With `--detrend`** → the slope is removed and the thread appears as a
  clean **sawtooth profile** (flank angle, thread depth and pitch stay
  scale-true)

---

## Opening in CAD

- **Open DXF/DWG directly:** the example `gewinde_profil_gewinde.dwg` opens
  in Inventor/AutoCAD and shows the thread as a sawtooth.
- **Autodesk Inventor – import DXF:** do NOT use `File → Open` (that loads it
  only as a background underlay). Instead: open a part → pick a sketch plane →
  **Sketch → Insert → ACAD** → units mm, scale 1:1 → OK.
- **Make a DWG from DXF:** save as `.dwg` in Inventor, or use the free
  [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter).

---

## Known pitfalls & solutions

| Problem | Solution |
|---|---|
| "Python was not found … Microsoft Store" | Windows has no real Python yet; install from python.org and tick **"Add Python to PATH"** |
| DXF won't open in Inventor | Import via `Sketch → Insert → ACAD`, not `File → Open` |
| Black/empty view in CAD | Convert with `--center`, or zoom to fit in CAD |
| Profile looks like "just lines" | Convert with `--detrend` (removes thread slope) |
| "Error opening the file" | The tool always writes valid DXF via `ezdxf` (R2000, layer `PROFIL`); make sure `ezdxf` is installed |

---

## Files

```
x3p_convert.py                           the tool (Python, stdlib + ezdxf)
start.bat                                one-click launcher for Windows
start.sh                                 GUI launcher for Linux desktops
profil.dxf / out.dxf                     output (default: same name as the input .x3p)
GUIDE.txt                                English end-user guide
ANLEITUNG.txt                            German end-user guide
```

---

## Related tools

- **Gwyddion** – free software; reads x3p (mainly equidistant axes)
- **MountainsLab / MountainsMap** (Digital Surf) – industry standard; opens
  x3p/ASCII
- **ODA File Converter** – free DXF⇄DWG converter

---

## License

MIT License — free to use, modify and distribute. See `LICENSE`.

`.x3p` is an open ISO standard (ISO 5436-2 / OpenGPS). This tool is not a
product of any measuring-instrument manufacturer. Provided **without warranty**.
