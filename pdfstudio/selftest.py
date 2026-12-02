"""End-to-end self test for a packaged build.

Invoked through the root launcher so it runs inside the *frozen* executable::

    PDFStudio11.exe --selftest sample/photos.pdf --log build/selftest.log

It boots the real ``MainWindow``, opens the given PDF, renders thumbnails
(which can only succeed if ``pdfium.dll`` was bundled and loaded), exercises
the editing model and both compression engines, then writes a plain-text log
and returns 0/1.  The build script relies on the exit code, so no output goes
to stdout: a windowed executable has no console.
"""

from __future__ import annotations

import os
import sys
import time
import traceback

__all__ = ["run_selftest"]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _parse(argv: list[str]) -> tuple[str, str]:
    """Return ``(pdf_path, log_path)`` from ``--selftest <pdf> [--log <path>]``."""
    pdf = ""
    log = ""
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--selftest" and i + 1 < len(argv):
            pdf = argv[i + 1]
            i += 2
        elif arg == "--log" and i + 1 < len(argv):
            log = argv[i + 1]
            i += 2
        else:
            i += 1
    if not log:
        log = os.path.join(
            os.environ.get("TEMP") or os.environ.get("TMP") or ".",
            "pdfstudio11_selftest.log",
        )
    return pdf, log


def _pump(ms: int) -> None:
    """Run the Qt event loop for *ms* milliseconds (nested, no app.exec)."""
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Checks:
    """Collects PASS/FAIL lines and counts failures."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.failures = 0

    def add(self, name: str, detail: str = "") -> None:
        self.lines.append(f"PASS  {name}" + (f"  [{detail}]" if detail else ""))

    def fail(self, name: str, exc: BaseException) -> None:
        self.failures += 1
        self.lines.append(f"FAIL  {name}  [{exc.__class__.__name__}: {exc}]")
        for line in traceback.format_exc().rstrip().splitlines():
            self.lines.append("        " + line)

    def check(self, name: str, fn, expect=None):
        """Run *fn*; pass its return value (or *expect*) as the detail."""
        try:
            value = fn()
            self.add(name, expect if expect is not None else _detail(value))
            return value
        except Exception as exc:  # noqa: BLE001 - the whole point of a self test
            self.fail(name, exc)
            return None


def _detail(value) -> str:
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (int, float, str)):
        return str(value)
    return ""


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


# --------------------------------------------------------------------------- #
# the test itself
# --------------------------------------------------------------------------- #

def run_selftest(argv: list[str]) -> int:
    pdf, log_path = _parse(argv)
    checks = Checks()
    started = time.perf_counter()

    # Header always goes into the log, even if booting fails.
    # Plain ASCII on purpose: the log is read by build scripts and consoles
    # with unpredictable code pages.
    checks.lines.append("PDF Studio 11 - packaged build self test")
    checks.lines.append(f"  time     : {time.strftime('%Y-%m-%d %H:%M:%S')}")
    checks.lines.append(f"  python   : {sys.version.split()[0]}  frozen={bool(getattr(sys, 'frozen', False))}")
    checks.lines.append(f"  executable: {sys.executable}")
    checks.lines.append(f"  pdf      : {pdf or '(none given)'}")
    checks.lines.append("")

    if not pdf:
        checks.fail("arguments", AssertionError("no PDF path after --selftest"))
        return _write_log(log_path, checks, started)
    if not os.path.isfile(pdf):
        checks.fail("arguments", AssertionError(f"not a file: {pdf}"))
        return _write_log(log_path, checks, started)

    src_size = os.path.getsize(pdf)
    out_dir = os.path.join(
        os.environ.get("TEMP") or os.environ.get("TMP") or ".", "pdfstudio11_selftest"
    )
    os.makedirs(out_dir, exist_ok=True)

    window = None
    app = None
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        from pdfstudio import __app_name__, __version__
        from pdfstudio.core.compressor import PRESETS
        from pdfstudio.ui import assets, theme

        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
        app = QApplication.instance() or QApplication(sys.argv[:1])
        app.setApplicationName(__app_name__)
        app.setApplicationVersion(__version__)

        # --- boot ---------------------------------------------------------
        asset_urls = checks.check("runtime assets written to temp", assets.install_assets)
        app._pdfstudio_dark = False
        checks.check(
            "stylesheet installs",
            lambda: theme.apply_theme(app, False, asset_urls) or True,
            expect="ok",
        )

        from pdfstudio.app import MainWindow

        window = checks.check(
            "main window constructs",
            lambda: MainWindow(dark=False, asset_urls=asset_urls),
        )
        _assert(window is not None, "MainWindow() returned nothing")
        window.show()
        _pump(120)
        checks.check("window visible", lambda: window.isVisible() or _boom("not visible"))

        # --- open ---------------------------------------------------------
        checks.check("open PDF", lambda: window.open_path(pdf) or True, expect=pdf)
        doc = window._document
        _assert(doc is not None, "no document after open_path()")
        pages = doc.page_count
        checks.add("document opened", f"{pages} pages, {src_size:,} bytes")

        # --- pdfium (proves pdfium.dll was bundled and loads) --------------
        image = checks.check(
            "pdfium renders thumbnail",
            lambda: doc.thumbnail(0, 0, 134, 150),
        )
        _assert(image is not None and not image.isNull(), "null QImage — pdfium.dll missing?")
        checks.add("thumbnail pixels", f"{image.width()}x{image.height()}")

        # --- UI grid ------------------------------------------------------
        _pump(1500)  # let the grid's 0-interval fetch timer paint the cards
        rendered = sum(1 for c in window.grid._cards if c.thumbnail)
        checks.check(
            "grid painted thumbnails",
            lambda: _assert(rendered >= min(pages, 1), f"only {rendered}/{pages}"),
            expect=f"{rendered}/{len(window.grid._cards)}",
        )

        # --- editing model -------------------------------------------------
        checks.check("select all", lambda: window.select_all() or True, expect="ok")
        checks.check("clear selection", lambda: window.clear_selection() or True, expect="ok")

        doc.rotate([0], 90)
        checks.check("rotate +90", lambda: _assert(doc.entries[0].rotation == 90, "rotation lost"))
        checks.check("undo rotation", lambda: doc.undo() or True, expect="ok")
        checks.check("undo restored 0 deg", lambda: _assert(doc.entries[0].rotation == 0, "not undone"))

        before = [e.source_index for e in doc.entries]
        doc.move_down([0])
        checks.check(
            "reorder page 1 down",
            lambda: _assert([e.source_index for e in doc.entries] != before, "order unchanged"),
        )
        doc.undo()
        checks.check(
            "undo reorder",
            lambda: _assert(
                [e.source_index for e in doc.entries] == before, "order not restored"
            ),
        )

        # --- compression ---------------------------------------------------
        for key in ("recommended", "extreme"):
            dest = os.path.join(out_dir, f"selftest_{key}.pdf")
            if os.path.exists(dest):
                os.remove(dest)

            def run(key=key, dest=dest):
                return doc.save(dest, PRESETS[key])

            result = checks.check(f"compress [{key}]", run)
            _assert(os.path.isfile(dest), f"{dest} was not written")
            out_size = os.path.getsize(dest)
            checks.add(
                f"size [{key}]",
                f"{src_size:,} -> {out_size:,} bytes "
                f"({100.0 * (src_size - out_size) / max(src_size, 1):.1f}% saved)",
            )
            if key == "recommended" and src_size > 500_000:
                # Image-heavy input must actually shrink with the default preset.
                checks.check(
                    "recommended shrinks image-heavy PDF",
                    lambda: _assert(out_size < src_size, f"{src_size} -> {out_size}"),
                )

            # Re-read with pypdf: proves the output is a valid PDF.
            from pypdf import PdfReader

            reader = checks.check(f"output [{key}] re-readable", lambda: PdfReader(dest))
            _assert(reader is not None and len(reader.pages) == pages,
                    f"expected {pages} pages, got {0 if reader is None else len(reader.pages)}")
            checks.add(f"page count [{key}]", f"{len(reader.pages)} pages")

        # --- rotation survives a save ---------------------------------------
        doc.set_rotation([0], 90)
        dest = os.path.join(out_dir, "selftest_rotation.pdf")
        if os.path.exists(dest):
            os.remove(dest)
        checks.check("save with rotation", lambda: doc.save(dest, PRESETS["lossless"]) or True,
                     expect=dest)
        from pypdf import PdfReader

        angle = PdfReader(dest).pages[0].get("/Rotate")
        checks.check("rotation preserved on disk", lambda: _assert(angle == 90, f"/Rotate={angle}"))

        # --- close ----------------------------------------------------------
        checks.check("close document", lambda: (window.close(), True)[1], expect="ok")
        window = None
        _pump(80)

    except Exception as exc:  # noqa: BLE001
        checks.fail("self test aborted", exc)
    finally:
        try:
            if window is not None:
                window.close()
        except Exception:
            pass

    return _write_log(log_path, checks, started)


def _write_log(path: str, checks: Checks, started: float) -> int:
    checks.lines.append("")
    checks.lines.append(
        f"{'FAILED' if checks.failures else 'OK'} - "
        f"{checks.failures} failure(s), {time.perf_counter() - started:.1f}s"
    )
    text = "\n".join(checks.lines) + "\n"

    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except Exception:
        # Still try to surface something even if the log cannot be written.
        os.environ["PDFSTUDIO_SELFTEST_LOG"] = path
        raise
    return 1 if checks.failures else 0


def _boom(message: str) -> bool:
    raise AssertionError(message)
