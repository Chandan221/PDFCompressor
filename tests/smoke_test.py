"""Offscreen smoke test: boot the real MainWindow and exercise every feature.

Run from anywhere::

    .venv\\Scripts\\python.exe tests\\smoke_test.py
"""
from __future__ import annotations

import os
import sys
import traceback

# Make the project root importable and the CWD stable, regardless of where the
# test is invoked from (the fixtures below use paths relative to the root).
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
os.chdir(_ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import QApplication

from pdfstudio import __app_name__, __version__
from pdfstudio.app import MainWindow
from pdfstudio.ui import assets, theme

FAILURES: list[str] = []


def check(name: str, fn):
    try:
        fn()
        print(f"  PASS  {name}")
    except Exception as exc:
        FAILURES.append(f"{name}: {exc.__class__.__name__}: {exc}")
        print(f"  FAIL  {name}: {exc.__class__.__name__}: {exc}")
        traceback.print_exc()


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("PDFStudio")

    asset_urls = assets.install_assets()
    app._pdfstudio_dark = False
    theme.apply_theme(app, False, asset_urls)

    win = MainWindow(dark=False, asset_urls=asset_urls)
    win.show()
    QApplication.processEvents()

    print("== boot ==")
    check("window visible", lambda: (_ for _ in ()).throw(AssertionError("not visible")) if not win.isVisible() else None)

    # ---- open a document -------------------------------------------------
    pdf = os.path.join("sample", "pages.pdf")
    print("== open ==")
    check("open pages.pdf", lambda: win.open_path(pdf))
    check("document set", lambda: (_ for _ in ()).throw(AssertionError("no doc")) if win._document is None else None)
    check("8 pages", lambda: (_ for _ in ()).throw(AssertionError(f"got {win._document.page_count}")) if win._document.page_count != 8 else None)
    check("grid synced", lambda: (_ for _ in ()).throw(AssertionError(f"cards={len(win.grid._cards)}")) if len(win.grid._cards) != 8 else None)
    check("stack shows grid", lambda: (_ for _ in ()).throw(AssertionError("stack idx")) if win._stack.currentIndex() != 1 else None)

    # let the thumbnail timer run
    for _ in range(30):
        QApplication.processEvents()
        QTimer.singleShot(0, lambda: None)
    print("== thumbnails ==")
    check("thumbnails rendered", lambda: (_ for _ in ()).throw(
        AssertionError(f"only {sum(1 for c in win.grid._cards if c.thumbnail)}/8")
    ) if sum(1 for c in win.grid._cards if c.thumbnail) < 8 else None)

    # ---- selection -------------------------------------------------------
    print("== selection ==")
    check("select all", lambda: win.select_all())
    check("selection = 8", lambda: (_ for _ in ()).throw(
        AssertionError(f"got {len(win._selected)}")) if len(win._selected) != 8 else None)
    check("clear", lambda: win.clear_selection())
    check("selection = 0", lambda: (_ for _ in ()).throw(
        AssertionError(f"got {len(win._selected)}")) if len(win._selected) != 0 else None)

    # ---- reorder ---------------------------------------------------------
    print("== reorder ==")
    doc = win._document
    before = [e.source_index for e in doc.entries]
    win.grid.set_selection([0])
    check("move to front noop", lambda: doc.move_to_front([0]))
    check("move page 1 down", lambda: doc.move_down([0]))
    check("order changed", lambda: (_ for _ in ()).throw(
        AssertionError(f"{before} -> {[e.source_index for e in doc.entries]}"))
        if [e.source_index for e in doc.entries] == before else None)
    check("move to position 1", lambda: doc.move_to([1], 1))
    check("page2 first", lambda: (_ for _ in ()).throw(
        AssertionError(f"{[e.source_index for e in doc.entries]}"))
        if doc.entries[0].source_index != before[0] else None)

    # ---- rotate ----------------------------------------------------------
    print("== rotate ==")
    check("rotate sel +90", lambda: doc.rotate([0], 90))
    check("rotation = 90", lambda: (_ for _ in ()).throw(
        AssertionError(f"got {doc.entries[0].rotation}")) if doc.entries[0].rotation != 90 else None)
    check("rotate all +90", lambda: doc.rotate_all(90))
    check("all rotated", lambda: (_ for _ in ()).throw(
        AssertionError(f"{[e.rotation for e in doc.entries]}"))
        if [e.rotation for e in doc.entries] != [180, 90, 90, 90, 90, 90, 90, 90] else None)
    check("reset rotation", lambda: doc.set_rotation(range(doc.page_count), 0))
    check("all = 0", lambda: (_ for _ in ()).throw(
        AssertionError(f"{[e.rotation for e in doc.entries]}"))
        if any(e.rotation != 0 for e in doc.entries) else None)

    # ---- duplicate / delete ---------------------------------------------
    print("== duplicate/delete ==")
    n0 = doc.page_count
    check("duplicate page 0", lambda: doc.duplicate([0]))
    check("count +1", lambda: (_ for _ in ()).throw(
        AssertionError(f"{n0} -> {doc.page_count}")) if doc.page_count != n0 + 1 else None)
    check("delete one", lambda: doc.delete([1]))
    check("count back", lambda: (_ for _ in ()).throw(
        AssertionError(f"{doc.page_count}")) if doc.page_count != n0 else None)

    # ---- undo / redo -----------------------------------------------------
    print("== undo/redo ==")
    check("can_undo", lambda: (_ for _ in ()).throw(AssertionError("no undo")) if not doc.can_undo else None)
    check("undo", lambda: doc.undo())
    check("count restored", lambda: (_ for _ in ()).throw(
        AssertionError(f"{doc.page_count}")) if doc.page_count != n0 + 1 else None)
    check("redo", lambda: doc.redo())
    check("count re-applied", lambda: (_ for _ in ()).throw(
        AssertionError(f"{doc.page_count}")) if doc.page_count != n0 else None)

    # ---- UI-level commands ----------------------------------------------
    print("== ui commands ==")
    win.grid.set_selection([2])
    check("ui rotate", lambda: win.rotate(90))
    check("ui undo", lambda: win.undo())
    check("panels wired", lambda: (_ for _ in ()).throw(AssertionError("panel")) if win.panels is None else None)

    # ---- panels ----------------------------------------------------------
    print("== panels ==")
    for key in ("home", "pages", "rotate", "compress"):
        check(f"show {key}", lambda k=key: win._set_section(k))
    check("compress options", lambda: win.panels.compress.options())
    check("preset extreme", lambda: win.panels.compress.choose_preset("extreme"))
    check("extreme rasterize", lambda: (_ for _ in ()).throw(AssertionError(
        "not raster")) if not win.panels.compress.options().rasterize else None)
    check("preset lossless", lambda: win.panels.compress.choose_preset("lossless"))
    check("lossless no raster", lambda: (_ for _ in ()).throw(AssertionError(
        "raster")) if win.panels.compress.options().rasterize else None)

    # ---- panel width audit -------------------------------------------------
    # Regression: fine-tune slider values and buttons used to sit outside the
    # visible rail (content was 784 px wide inside a 300 px viewport with the
    # horizontal scrollbar suppressed, so maximising never helped). The rail
    # is 340-380 px and its viewport loses ~14 px to a vertical scrollbar,
    # so every panel must fit 340 - 14 = 326 px.
    worst = win.panels.minimumWidth() - 14

    def _widest(widget):
        best_w, best_name = 0, "?"
        for child in widget.findChildren(object):
            try:
                cw = child.minimumSizeHint().width()
            except Exception:
                continue
            if cw > best_w:
                text = ""
                if hasattr(child, "text") and callable(getattr(child, "text")):
                    try:
                        text = str(child.text())[:44]
                    except Exception:
                        pass
                best_w = cw
                best_name = f"{child.__class__.__name__}('{text}')"
        return best_w, best_name

    for key in ("home", "pages", "rotate", "compress"):
        win._set_section(key)
        panel = win.panels.current
        width = panel.minimumSizeHint().width()
        widest_w, widest_name = _widest(panel)
        check(f"panel {key} fits rail", lambda w=width, lim=worst, dw=widest_w,
              dn=widest_name: (
            (_ for _ in ()).throw(AssertionError(
                f"{w} > {lim}; widest child {dn} = {dw}")) if w > lim else None))
    check("stack fits viewport", lambda: (_ for _ in ()).throw(AssertionError(
        f"{win.panels._stack.minimumSizeHint().width()} > "
        f"{win.panels.viewport().width()}"))
        if win.panels._stack.minimumSizeHint().width() > win.panels.viewport().width()
        else None)

    # ---- theme toggle ----------------------------------------------------
    print("== theme ==")
    check("dark on", lambda: win.set_dark(True))
    check("dark flag", lambda: (_ for _ in ()).throw(AssertionError("flag")) if not app._pdfstudio_dark else None)
    check("light on", lambda: win.set_dark(False))

    # ---- caption / resize ------------------------------------------------
    print("== window ==")
    check("caption min", lambda: win.caption_action("min"))
    check("caption max", lambda: win.caption_action("max"))
    check("caption restore", lambda: win.caption_action("max"))
    check("frame rect", lambda: win._frame_rect())
    check("edges none maximised", lambda: (_ for _ in ()).throw(AssertionError(
        "edges")) if win._edges_at(win.mapToGlobal(win.rect().center())) != 0 else None)

    # ---- compression round-trip -----------------------------------------
    print("== compress ==")
    out = os.path.join(os.environ.get("TEMP", "."), "smoke_out.pdf")
    if os.path.exists(out):
        os.remove(out)
    from pdfstudio.core.compressor import PRESETS

    photos = os.path.join("sample", "photos.pdf")
    check("open photos.pdf", lambda: win.open_path(photos))
    src_size = win._document.source_size

    result_box = {}
    done = {}

    def run_compress():
        opts = PRESETS["recommended"]
        try:
            result_box["r"] = win._document.save(out, opts)
            done["ok"] = True
        except Exception as exc:
            FAILURES.append(f"compress: {exc}")
            print(f"  FAIL  compress: {exc}")
            traceback.print_exc()

    run_compress()
    check("compress produced file", lambda: (_ for _ in ()).throw(
        AssertionError("missing")) if not os.path.exists(out) else None)
    check("compress shrank", lambda: (_ for _ in ()).throw(
        AssertionError(f"{src_size} -> {os.path.getsize(out)}"))
        if os.path.exists(out) and os.path.getsize(out) >= src_size else None)
    print(f"        {src_size:,} -> {os.path.getsize(out):,} bytes")

    check("output readable", lambda: __import__("pypdf").PdfReader(out))
    check("output pages == 5", lambda: (_ for _ in ()).throw(
        AssertionError(f"{len(__import__('pypdf').PdfReader(out).pages)}"))
        if len(__import__("pypdf").PdfReader(out).pages) != 5 else None)

    # ---- extreme preset ---------------------------------------------------
    out2 = os.path.join(os.environ.get("TEMP", "."), "smoke_extreme.pdf")
    if os.path.exists(out2):
        os.remove(out2)
    check("extreme compress", lambda: win._document.save(out2, PRESETS["extreme"]))
    check("extreme smaller", lambda: (_ for _ in ()).throw(
        AssertionError(f"{os.path.getsize(out)} -> {os.path.getsize(out2)}"))
        if os.path.exists(out2) and os.path.getsize(out2) >= os.path.getsize(out) else None)
    print(f"        recommended {os.path.getsize(out):,} -> extreme {os.path.getsize(out2):,}")

    # ---- should_cancel plumbing -------------------------------------------
    # Regression: PdfDocument.save() used to reject the should_cancel kwarg,
    # so the UI's CompressionWorker always raised TypeError - and because the
    # message contained "should_cancel" it was mis-reported as a quiet
    # "Cancelled", i.e. the Compress button never produced a file.
    c1 = os.path.join(os.environ.get("TEMP", "."), "smoke_cancel_ok.pdf")
    c2 = os.path.join(os.environ.get("TEMP", "."), "smoke_cancel_no.pdf")
    for p in (c1, c2):
        if os.path.exists(p):
            os.remove(p)
    check("save accepts should_cancel", lambda: win._document.save(
        c1, PRESETS["lossless"], should_cancel=lambda: False))
    check("should_cancel False wrote file", lambda: (_ for _ in ()).throw(
        AssertionError("missing")) if not os.path.exists(c1) else None)

    def _expect_cancelled():
        try:
            win._document.save(c2, PRESETS["lossless"], should_cancel=lambda: True)
        except Exception as exc:
            if str(exc) != "Cancelled":
                raise AssertionError(f"message {str(exc)!r} != 'Cancelled'")
            if os.path.exists(c2):
                raise AssertionError("file written despite cancel")
            return
        raise AssertionError("no exception raised")

    check("should_cancel aborts export", _expect_cancelled)

    # ---- save the edited document ---------------------------------------
    print("== save ==")
    win.open_path(pdf)
    win.grid.set_selection([0])
    win.rotate(90)
    out3 = os.path.join(os.environ.get("TEMP", "."), "smoke_edit.pdf")
    if os.path.exists(out3):
        os.remove(out3)
    check("save edit", lambda: win._document.save(out3, PRESETS["lossless"]))
    check("edit kept rotation", lambda: (_ for _ in ()).throw(
        AssertionError(f"{__import__('pypdf').PdfReader(out3).pages[0].get('/Rotate')}"))
        if __import__("pypdf").PdfReader(out3).pages[0].get("/Rotate") != 90 else None)

    # ---- close ------------------------------------------------------------
    print("== close ==")
    check("close", lambda: win.close())
    QApplication.processEvents()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILURE(S):")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
