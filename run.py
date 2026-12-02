"""PDF Studio 11 — root launcher.

This is the PyInstaller entry point (``pdfstudio/main.py`` cannot be used
directly because it relies on relative imports, which require a package
context).

Run from source::

    python run.py [file.pdf]

Verify a packaged build::

    PDFStudio11.exe --selftest sample/photos.pdf --log build/selftest.log
"""

from __future__ import annotations

import os
import sys


def _selftest_excepthook(exc_type, exc, tb) -> None:
    """Log an unhandled error and exit without any UI.

    The packaged build is a *windowed* executable, so an unhandled exception
    would otherwise raise PyInstaller's blocking error dialog and hang an
    unattended build.  Only stdlib is used here on purpose: this hook must be
    installed before anything else can fail.
    """
    import traceback

    log = os.environ.get("PDFSTUDIO_SELFTEST_LOG") or os.path.join(
        os.environ.get("TEMP") or os.environ.get("TMP") or ".",
        "pdfstudio11_selftest.log",
    )
    try:
        with open(log, "a", encoding="utf-8") as handle:
            handle.write("UNHANDLED EXCEPTION\n")
            traceback.print_exception(exc_type, exc, tb, file=handle)
            handle.flush()
    except Exception:
        pass
    sys.stderr.write("".join(traceback.format_exception(exc_type, exc, tb)))
    os._exit(1)  # noqa: S606 - deliberate hard exit, nothing left to flush


def _main(argv: list[str]) -> int:
    if "--selftest" in argv:
        # Installed before importing the app so a frozen build can never pop a
        # modal dialog while build.ps1 is waiting on the exit code.
        sys.excepthook = _selftest_excepthook
        from pdfstudio.selftest import run_selftest

        return run_selftest(argv)

    from pdfstudio.main import main

    return main(argv)


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
