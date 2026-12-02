"""PDF Studio 11 — application entry point.

Run with::

    python -m pdfstudio.main [file.pdf]
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __app_name__, __org_name__, __version__
from .app import MainWindow
from .ui import assets, theme


def _parse_args(argv: list[str]) -> str | None:
    """Return a PDF path passed on the command line, if any."""
    for arg in argv[1:]:
        if arg.startswith("-"):
            continue
        if arg.lower().endswith(".pdf"):
            return arg
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    initial_pdf = _parse_args(argv)

    # High-DPI is the default on Qt6; make the behaviour explicit.
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__org_name__)
    app.setDesktopFileName(__app_name__)

    # Window/taskbar icon.  The packaged .exe already embeds assets/app.ico
    # (see build/PDFStudio11.spec), but a run straight from source has no exe
    # resource to fall back on, so set it explicitly when the file is there.
    _ico = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets", "app.ico",
    )
    if os.path.isfile(_ico):
        app.setWindowIcon(QIcon(_ico))

    # Generate the few glyph assets the stylesheet needs (checkmark, chevron).
    asset_urls = assets.install_assets()

    settings = QSettings()
    dark = settings.value("appearance/dark", False, type=bool)

    # Install the theme before the first paint so nothing flashes white.
    app._pdfstudio_dark = dark
    theme.apply_theme(app, dark, asset_urls)

    window = MainWindow(dark=dark, asset_urls=asset_urls)
    window.set_dark(dark)  # sync rail label + icons with the stored theme
    window.show()

    if initial_pdf and os.path.isfile(initial_pdf):
        # Defer so the window is on screen before we parse a file.
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, lambda: window.open_path(initial_pdf))

    try:
        code = app.exec()
    finally:
        settings.setValue("appearance/dark", window._dark)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
