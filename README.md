<p align="center">
  <img src="images/pdfcompressoricon.png" alt="PDF Studio 11 icon" width="160">
</p>

<h1 align="center">PDF Studio 11</h1>

<p align="center">
  A Windows 11 desktop application for reordering, rotating and compressing PDF
  files — built with a Fluent-styled interface (Mica-like window, Segoe UI,
  accent blue, light/dark themes) and packaged as a self-contained <code>.exe</code>.
</p>

Everything is non-destructive: pages are reordered and rotated in memory, and
nothing touches your original file until you choose **Save**.

---

## Screenshots

**Home** — dark theme, ready for a file:

![Home screen in dark theme](images/Screenshot1.png)

**Compress** — presets, fine-tune sliders and the before/after size:

![Compress panel with presets and fine-tune sliders](images/Screenshot2.png)

---

## Features

**Open**
- File dialog, drag-and-drop onto the window, or pass a path on the command line
- Page thumbnails render in a grid; click, Ctrl-click and Shift-click to select

**Reorder pages**
- Drag and drop cards to new positions
- Numeric *move to position* entry for exact placement
- Move up / down / to front / to back

**Rotate pages**
- Rotate the selection ±90° or 180°
- Reset rotation, or rotate every page at once

**Compress**
- Five presets — Lossless, Light, Recommended, Extreme, Custom
- Live before/after size and percentage saved
- Runs on a background thread with a progress dialog and cancel support

**Editing**
- Duplicate and delete pages
- Full undo / redo history

**Polish**
- Frameless Windows 11 window with proper caption buttons, rounded corners and
  a real resize border
- Light and dark theme, remembered between launches
- Toast notifications, About dialog, keyboard shortcuts throughout

---

## Download and install

Grab one of the archives from the
[**Releases**](https://github.com/Chandan221/PDFCompressor/releases) page of this
repository:

| File | What it is |
|---|---|
| `PDFStudio11-1.0.0-win64-onefile.zip` | A single `PDFStudio11.exe`. Simplest to share. |
| `PDFStudio11-1.0.0-win64-portable.zip` | A `PDFStudio11\` folder. Starts faster — no extraction on launch. |

Unzip and double-click `PDFStudio11.exe`. There is no installer and nothing is
written to the registry; settings (the light/dark choice) are stored through
`QSettings`.

Building locally (see below) produces the same two archives in `release/`.

Windows SmartScreen may warn on first run for an unsigned executable — choose
**More info → Run anyway**.

---

## Using PDF Studio 11

### Open a PDF

Click **Open PDF…** on the home screen, press `Ctrl+O`, drag a `.pdf` onto the
window, or launch it with a path:

```
PDFStudio11.exe "C:\path\to\document.pdf"
```

The home panel then lists the file's name, location, page count, original
size, current size and modification status.

### Reorder pages

Switch to **Pages** in the left rail. Drag a card to its new spot, or select
one or more cards and use **Move up**, **Move down**, **To front** and
**To back**. For an exact destination, type a number into **Move to position**
and press **Go**.

### Rotate pages

Switch to **Rotate**. Select the pages you want, then use **Left 90°**,
**Right 90°**, **180°** or **Reset**. Under **Whole document**,
**Rotate all left** and **Rotate all right** turn every page at once.

### Compress

Switch to **Compress**, pick a preset, adjust the **Fine tune** sliders if you
like, and press **Compress and save…**. The result is written to a new file
— your original is never modified unless you explicitly save over it.

Afterwards the panel shows the before/after pair and the saving, for example:

```
1.3 MB → 638.9 KB
Saved 697.8 KB (52.2%)
```

### Save

`Ctrl+S` saves to the current path (with an overwrite confirmation),
`Ctrl+Shift+S` saves to a new location. Page order and rotation are baked into
the saved file.

---

## Compression presets

| Preset | Strategy | Typical result |
|---|---|---|
| **Lossless** | Re-Flate content streams, drop orphaned objects. No pixel changes. | Small savings, bit-for-bit visual fidelity |
| **Light** | Re-encode embedded images at JPEG q88, cap longest edge at 2600 px | Barely visible change |
| **Recommended** | JPEG q72, cap 1800 px | **Best balance** — the default |
| **Extreme** | Every page is re-rendered as a full-bleed JPEG at 100–110 DPI | Smallest file; text stops being selectable |
| **Custom** | Your own quality / max-width / grayscale / rasterise settings | Full control |

Measured on the bundled `sample/photos.pdf` (5 pages, 1,368,824 bytes):

```
Recommended : 1,368,824 -> 654,266 bytes   (52.2% smaller)
Extreme     : 1,368,824 -> 340,841 bytes   (75.1% smaller)
```

Under the hood the *image* engine re-encodes each embedded raster with Pillow
and writes it back as `DCTDecode`, then re-compresses content streams with
Flate and prunes duplicate objects. The *rasterise* engine (Extreme) rebuilds
each page from a `pypdfium2` render. Outputs are always re-readable PDFs with
the correct page count, and `/Rotate` values survive a save.

---

## Keyboard shortcuts

| Key | Action |
|---|---|
| `Ctrl+O` | Open |
| `Ctrl+S` / `Ctrl+Shift+S` | Save / Save as |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo |
| `Ctrl+A` / `Ctrl+D` | Select all / Clear selection |
| `Del` | Delete selected pages |
| `Ctrl+↑` / `Ctrl+↓` | Move selection up / down |
| `Ctrl+Shift+↑` / `Ctrl+Shift+↓` | Move selection to front / back |
| `Ctrl+←` / `Ctrl+→` | Rotate selection −90° / +90° |
| `F1` | About |

---

## Getting the source

```powershell
git clone https://github.com/Chandan221/PDFCompressor.git
cd PDFCompressor
```

The repository contains only source, tests, the build pipeline and the sample
PDFs (a few MB). Virtual environments, build output and the shipped
executables are excluded via `.gitignore` — regenerate them with the commands
below.

---

## Building from source

### Prerequisites

- Windows 11, Python 3.11+
- ~500 MB free disk space

### Setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install pyinstaller pyinstaller-hooks-contrib
```

### Run from source

```powershell
.venv\Scripts\python.exe run.py sample\photos.pdf
```

### Run the tests

Two layers of verification:

```powershell
# 1. offscreen regression suite — 69 checks over the whole UI and document model
.venv\Scripts\python.exe tests\smoke_test.py

# 2. end-to-end self test — boots the real window, opens a PDF,
#    renders thumbnails, edits, compresses both ways
.venv\Scripts\python.exe run.py --selftest sample\photos.pdf --log selftest.log
Get-Content selftest.log
```

### Build the release executables

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Clean
```

The script:

1. regenerates `assets/app.ico`
2. runs PyInstaller twice from `build/PDFStudio11.spec` (onedir + onefile)
3. asserts `pdfium.dll` and the `version.json` files landed in the bundle
4. **runs the packaged self test against each finished `.exe`** and fails the
   build if anything does not pass
5. assembles `release/` with the executables, README, sample PDFs and zips

Switches: `-SkipOnefile`, `-SkipOnedir`, `-Clean`, `-NoSelfTest`.

---

## Project structure

```
run.py                       root launcher / PyInstaller entry point
build.ps1                    release pipeline
build/
  PDFStudio11.spec           PyInstaller specification
  make_icon.py               builds assets/app.ico from images/pdfcompressoricon.png
  version_info.txt           Windows version resource
assets/app.ico               application icon (16-256 px, embedded in the .exe)
images/
  pdfcompressoricon.png      source artwork for the icon
  Screenshot1.png            home screen (dark theme)
  Screenshot2.png            compress panel
pdfstudio/
  main.py                    QApplication bootstrap, theme, CLI file open
  app.py                     main window: layout, commands, drag & drop, shortcuts
  selftest.py                packaged-build end-to-end check
  core/
    pdf_document.py          document model: entries, undo/redo, thumbnails, save
    compressor.py            presets + image / rasterise compression engines
  ui/
    theme.py                 light + dark palettes, QSS generation
    assets.py                runtime-generated glyph images
    icons.py                 SVG glyph renderer and cache
    titlebar.py              custom caption bar (min / max / restore / close)
    sidebar.py               navigation rail
    page_grid.py             thumbnail grid with drag-and-drop reordering
    page_card.py             individual page card
    panels.py                home / pages / rotate / compress side panels
    dialogs.py               about, progress, compression worker thread
    toast.py                 transient notifications
tests/
  smoke_test.py              69-check offscreen regression suite
sample/
  make_samples.py            regenerates the sample PDFs
  pages.pdf                  8-page vector/text document
  photos.pdf                 5-page image-heavy document (compression demo)
```

### Why these libraries

| Library | Role |
|---|---|
| **PySide6** | Qt 6 bindings for the Fluent-style UI |
| **pypdf** | page reordering, rotation, object pruning, stream compression |
| **pypdfium2** | fast page rendering for thumbnails and rasterisation (bundles `pdfium.dll`) |
| **Pillow** | JPEG re-encoding of embedded images |
| **PyInstaller** | packaging |

---

## Troubleshooting

**The app starts but thumbnails are blank.** The self test checks this
explicitly — `pdfium.dll` must sit in `_internal\pypdfium2_raw\`. Re-run
`build.ps1`; it asserts the file is present.

**Compression reports "0 images re-encoded".** The document may contain only
vector content, in which case only stream compression applies. Try the
**Extreme** preset, which rasterises regardless.

**SmartScreen blocks the exe.** Unsigned binary — *More info → Run anyway*.

**Build fails with a missing module.** Ensure the hooks package is installed:
`pyinstaller-hooks-contrib` supplies the `pypdfium2` hooks that bundle
`pdfium.dll`.

---

## License

Provided as-is for evaluation and internal use.
