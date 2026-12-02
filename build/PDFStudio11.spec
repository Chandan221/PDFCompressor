# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for PDF Studio 11.

Two build shapes are produced from this single spec, selected by environment
variable so ``build.ps1`` can drive both without duplicating configuration::

    PDFSTUDIO_ONEFILE=0  ->  dist/PDFStudio11/PDFStudio11.exe   (onedir, fast start)
    PDFSTUDIO_ONEFILE=1  ->  dist/PDFStudio11.exe               (single file)

Run it as::

    pyinstaller --noconfirm build/PDFStudio11.spec
"""

from __future__ import annotations

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

# SPECPATH is injected by PyInstaller and points at the spec's own folder.
ROOT = Path(SPECPATH).resolve().parent
ONEFILE = os.environ.get("PDFSTUDIO_ONEFILE", "0") == "1"

APP_NAME = "PDFStudio11"

# --- collected modules -------------------------------------------------------
#
# PIL decides which decoder/encoder to use at runtime via Image.init(), which
# imports plugins by name; no static analysis can follow that.  hook-PIL.Image
# already does this, but collecting explicitly means a future hook change can
# never silently break JPEG re-encoding in a shipped build.
hiddenimports = collect_submodules("PIL", lambda name: "ImagePlugin" in name)

# pypdf resolves its optional crypto backends through guarded imports; pulling
# the whole package in is cheap (pure Python) and removes any doubt.
hiddenimports += collect_submodules("pypdf")

# Explicit: this is the module that binds the native library.
hiddenimports += ["pypdfium2_raw.bindings"]

# --- data --------------------------------------------------------------------
#
# pdfium.dll and the version.json files are contributed by the
# pyinstaller-hooks-contrib hooks for pypdfium2 / pypdfium2_raw, which place
# them exactly where the loaders look (next to bindings.py / __file__).
# build.ps1 asserts they are present in the finished build.

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # never pulled in by the app; listed so an accidental import in a
        # dependency cannot drag a GUI toolkit or scientific stack along.
        "tkinter",
        "matplotlib",
        "numpy",
        "IPython",
        "PyQt5",
        "PyQt6",
        "PySide2",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

ICON = str(ROOT / "assets" / "app.ico")
VERSION_FILE = str(ROOT / "build" / "version_info.txt")

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=APP_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        runtime_tmpdir=None,
        console=False,          # windowed app: no console window
        disable_windowed_traceback=False,
        icon=ICON,
        version=VERSION_FILE,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=APP_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=ICON,
        version=VERSION_FILE,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name=APP_NAME,
    )
