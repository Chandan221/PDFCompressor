"""PDF Studio 11 — main window."""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFont,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __app_name__
from .core.compressor import PRESETS, CompressionOptions
from .core.pdf_document import PdfDocument, PdfOpenError
from .ui import icons, theme
from .ui.dialogs import AboutDialog, CompressionWorker, ProgressDialog
from .ui.page_card import THUMB_H, THUMB_W
from .ui.page_grid import PageGrid
from .ui.panels import SidePanels
from .ui.sidebar import SideRail
from .ui.titlebar import CaptionBar, CaptionButton
from .ui.toast import Toast

FRAME_MARGIN = 12
EDGE = 7
MIN_WIDTH = 1020
MIN_HEIGHT = 660


def human(size: float) -> str:
    size = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"


class DropZone(QWidget):
    """Empty state — a large Fluent drop target."""

    browse_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._highlighted = False
        self.setMinimumSize(460, 340)

        self._browse = QPushButton("Browse…")
        self._browse.setObjectName("Primary")
        self._browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browse.clicked.connect(self.browse_requested)
        self._browse.hide()

    def set_highlighted(self, value: bool) -> None:
        if value != self._highlighted:
            self._highlighted = value
            self.update()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._browse.adjustSize()
        self._browse.move(
            self.width() // 2 - self._browse.width() // 2,
            self.rect().top() + 214,
        )

    def paintEvent(self, event):  # noqa: N802
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRect(self.rect()).adjusted(6, 6, -6, -6)
        if self._highlighted:
            painter.setPen(QPen(QColor_accent(p), 2))
            painter.setBrush(QColor_accent_soft(p))
        else:
            painter.setPen(QPen(QColor_border(p), 1))
            painter.setBrush(QColor_layer(p))
        painter.drawRoundedRect(rect, 10, 10)

        center = rect.center()
        pm = icons.pixmap("open", p["accent"], 54)
        painter.drawPixmap(center.x() - 27, rect.top() + 56, pm)

        title_font = QFont()
        title_font.setFamilies([theme.DISPLAY_FONT, theme.FALLBACK_FONT])
        title_font.setPixelSize(20)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor_text(p))
        painter.drawText(
            QRect(rect.left(), rect.top() + 134, rect.width(), 30),
            Qt.AlignmentFlag.AlignCenter,
            "Drop a PDF here",
        )

        body_font = QFont()
        body_font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        body_font.setPixelSize(13)
        painter.setFont(body_font)
        painter.setPen(QColor_secondary(p))
        painter.drawText(
            QRect(rect.left(), rect.top() + 170, rect.width(), 24),
            Qt.AlignmentFlag.AlignCenter,
            "or browse your files to get started",
        )
        painter.end()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._browse.show()
        self._browse.raise_()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.browse_requested.emit()
        super().mouseDoubleClickEvent(event)


# -- tiny colour helpers so paint code stays readable ------------------------
def QColor_text(p):        from PySide6.QtGui import QColor; return QColor(p["text"])
def QColor_secondary(p):   from PySide6.QtGui import QColor; return QColor(p["text_secondary"])
def QColor_border(p):      from PySide6.QtGui import QColor; return QColor(p["border"])
def QColor_layer(p):       from PySide6.QtGui import QColor; return QColor(p["layer"])
def QColor_accent(p):      from PySide6.QtGui import QColor; return QColor(p["accent"])
def QColor_accent_soft(p): from PySide6.QtGui import QColor; return QColor(p["accent_soft"])


class MainWindow(QWidget):
    """The frameless Fluent application window."""

    # ---------------------------------------------------------------- setup
    def __init__(self, dark: bool = False, asset_urls: dict | None = None):
        super().__init__()
        self.setWindowTitle(__app_name__)
        self.setWindowFlags(Qt.WindowType.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.resize(1320, 860)

        self._dark = dark
        self._asset_urls = asset_urls or {}
        self._document: PdfDocument | None = None
        self._selected: list[int] = []
        self._section = "home"
        self._worker: CompressionWorker | None = None
        self._progress: ProgressDialog | None = None
        self._busy = False
        self._last_dir = os.path.expanduser("~")

        self._resize_edges: int | None = None
        self._resize_start_geom: QRect | None = None
        self._resize_start_pos: QPoint | None = None

        self._command_buttons: dict[str, QPushButton] = {}
        self._built = False

        self._build_ui()
        self._build_shortcuts()
        self._built = True

        QApplication.instance().installEventFilter(self)
        QApplication.instance().aboutToQuit.connect(self._on_quit)
        self._set_section("home")

    # ------------------------------------------------------------- UI build
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(FRAME_MARGIN, FRAME_MARGIN, FRAME_MARGIN, FRAME_MARGIN)
        outer.setSpacing(0)

        self.root = QWidget()
        self.root.setObjectName("Root")
        outer.addWidget(self.root)

        self._shadow = QGraphicsDropShadowEffect(self.root)
        self._shadow.setBlurRadius(46)
        self._shadow.setOffset(0, 10)
        self._shadow.setColor(QColor0())
        self.root.setGraphicsEffect(self._shadow)

        root_layout = QVBoxLayout(self.root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.caption = CaptionBar(self.root)
        root_layout.addWidget(self.caption)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root_layout.addLayout(body, 1)

        self.rail = SideRail()
        self.rail.activated.connect(self._set_section)
        self.rail.theme_requested.connect(self.toggle_theme)
        self.rail.about_requested.connect(self.show_about)
        body.addWidget(self.rail)

        # ---------------------------------------------------------- central
        central = QWidget()
        central_l = QVBoxLayout(central)
        central_l.setContentsMargins(26, 20, 26, 0)
        central_l.setSpacing(12)
        body.addWidget(central, 1)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = QLabel("No document open")
        self._title.setObjectName("PageTitle")
        self._subtitle = QLabel("Open a PDF to get started")
        self._subtitle.setObjectName("PageSubtitle")
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        header_row = QHBoxLayout()
        header_row.addLayout(titles, 1)
        header_row.addStretch(1)
        central_l.addLayout(header_row)

        self._command_bar = QWidget()
        self._command_bar.setObjectName("CommandBar")
        cb = QHBoxLayout(self._command_bar)
        cb.setContentsMargins(6, 5, 6, 5)
        cb.setSpacing(2)
        self._build_command_bar(cb)
        central_l.addWidget(self._command_bar)

        self._stack = QStackedWidget()
        self._drop_zone = DropZone()
        self._drop_zone.browse_requested.connect(self.open_dialog)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self._scroll.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.grid = PageGrid()
        self.grid.bind(
            lambda: self._document.entries if self._document else [],
            self._thumb_fn,
        )
        self.grid.selection_changed.connect(self._on_selection_changed)
        self.grid.move_requested.connect(self._on_move_requested)
        self.grid.rotate_requested.connect(self._on_card_rotate)
        self.grid.delete_requested.connect(self._on_card_delete)
        self._scroll.setWidget(self.grid)

        self._stack.addWidget(self._drop_zone)
        self._stack.addWidget(self._scroll)
        central_l.addWidget(self._stack, 1)

        # ----------------------------------------------------------- panels
        self.panels = SidePanels()
        body.addWidget(self.panels)
        self._wire_panels()

        # ------------------------------------------------------- status bar
        status = QWidget()
        status.setObjectName("StatusBar")
        status.setFixedHeight(30)
        sl = QHBoxLayout(status)
        sl.setContentsMargins(16, 0, 16, 0)
        sl.setSpacing(10)
        self._status_msg = QLabel("Ready")
        self._status_info = QLabel("")
        sl.addWidget(self._status_msg)
        sl.addStretch(1)
        sl.addWidget(self._status_info)
        root_layout.addWidget(status)

        # ------------------------------------------------------------- toast
        self._toast = Toast(self.root)
        self._toast.hide()

    def _build_command_bar(self, layout: QHBoxLayout) -> None:
        specs = [
            ("open", "Open", "open", self.open_dialog),
            ("save", "Save", "save", self.save),
            ("saveas", "Save as…", None, self.save_as),
            ("sep", None, None, None),
            ("undo", "Undo", "undo", self.undo),
            ("redo", "Redo", "redo", self.redo),
            ("sep", None, None, None),
            ("selectall", "Select all", "select_all", self.select_all),
            ("clear", "Clear", None, self.clear_selection),
            ("sep", None, None, None),
            ("rotl", "Rotate left", "rotate", lambda: self.rotate(-90)),
            ("rotr", "Rotate right", "rotate", lambda: self.rotate(90)),
            ("sep", None, None, None),
            ("delete", "Delete", "trash", self.delete_pages),
        ]
        for key, text, icon_name, handler in specs:
            if key == "sep":
                line = QFrame()
                line.setObjectName("CommandSeparator")
                line.setFixedWidth(1)
                line.setFixedHeight(20)
                layout.addWidget(line)
                continue
            button = QPushButton(text)
            button.setObjectName("CmdBtn")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setProperty("icon_name", icon_name or "")
            button.clicked.connect(handler)
            self._command_buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)

    def _wire_panels(self) -> None:
        home = self.panels.home
        home.open_requested.connect(self.open_dialog)
        home.save_requested.connect(self.save)
        home.save_as_requested.connect(self.save_as)

        pages = self.panels.pages
        pages.select_all_requested.connect(self.select_all)
        pages.clear_selection_requested.connect(self.clear_selection)
        pages.duplicate_requested.connect(self.duplicate_pages)
        pages.delete_requested.connect(self.delete_pages)
        pages.move_requested.connect(self._on_move_command)
        pages.move_to_requested.connect(self._on_move_to)

        rotate = self.panels.rotate
        rotate.rotate_requested.connect(self.rotate)
        rotate.rotate_all_requested.connect(self.rotate_all)
        rotate.reset_requested.connect(self.reset_rotation)

        self.panels.compress.compress_requested.connect(self.compress)

    def _build_shortcuts(self) -> None:
        def win(key, slot):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(slot)
            return shortcut

        def doc(key, slot):
            shortcut = QShortcut(QKeySequence(key), self.grid)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(slot)
            return shortcut

        win("Ctrl+O", self.open_dialog)
        win("Ctrl+S", self.save)
        win("Ctrl+Shift+S", self.save_as)
        win("Ctrl+Z", self.undo)
        win("Ctrl+Y", self.redo)
        win("Ctrl+Shift+Z", self.redo)
        win("F1", self.show_about)

        doc("Ctrl+A", self.select_all)
        doc("Ctrl+D", self.clear_selection)
        doc("Del", self.delete_pages)
        doc("Ctrl+Up", lambda: self.move("up"))
        doc("Ctrl+Down", lambda: self.move("down"))
        doc("Ctrl+Shift+Up", lambda: self.move("front"))
        doc("Ctrl+Shift+Down", lambda: self.move("back"))
        doc("Ctrl+Left", lambda: self.rotate(-90))
        doc("Ctrl+Right", lambda: self.rotate(90))

    # ----------------------------------------------------------- navigation
    def _set_section(self, key: str) -> None:
        self._section = key
        if self._built:
            self.panels.show_panel(key)
            self._update_command_states()
            self._update_header()

    # ---------------------------------------------------------------- theme
    def toggle_theme(self) -> None:
        self.set_dark(not self._dark)

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        app = QApplication.instance()
        app._pdfstudio_dark = dark
        theme.apply_theme(app, dark, self._asset_urls)
        self.rail.set_theme_label(dark)
        self._refresh_icons()
        for widget in self.findChildren(QWidget):
            widget.update()
        self.update()
        self._toast.hide()

    def _refresh_icons(self) -> None:
        p = theme.palette(self._dark)
        for button in self._command_buttons.values():
            name = button.property("icon_name")
            if name:
                button.setIcon(icons.icon(name, p["text"], 16))
                button.setIconSize(QPixmap(16, 16).size())
        self.rail.refresh()

    # ------------------------------------------------------------- document
    def open_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open PDF", self._last_dir, "PDF files (*.pdf);;All files (*.*)"
        )
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        if not self._confirm_discard():
            return
        try:
            document = PdfDocument(path)
        except PdfOpenError as exc:
            QMessageBox.critical(self, "Could not open PDF", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(
                self, "Could not open PDF",
                f"An unexpected error occurred:\n{exc}",
            )
            return

        if self._document is not None:
            self._document.close()

        self._document = document
        self._last_dir = os.path.dirname(document.path)
        self.grid.bind(
            lambda: self._document.entries if self._document else [],
            self._thumb_fn,
        )
        self.grid.sync(document.entries)
        self.grid.clear_selection(emit=False)
        self._selected = []

        self._stack.setCurrentIndex(1)
        for panel in (self.panels.home, self.panels.pages,
                      self.panels.rotate, self.panels.compress):
            panel.set_document(document)

        self.panels.pages.set_page_count(document.page_count)
        self.panels.pages.set_selection_count(0, document.page_count)
        self.panels.rotate.set_selection_count(0, document.page_count)

        self._refresh_all()
        self._status_msg.setText(f"Opened {document.file_name}")
        self._toast.show_message(
            f"{document.file_name} — {document.page_count} pages", "info"
        )

    def _thumb_fn(self, index: int, rotation: int):
        if self._document is None or not (0 <= index < self._document.page_count):
            return None
        entry = self._document.entries[index]
        image = self._document.thumbnail(entry.source_index, rotation, THUMB_W, THUMB_H)
        if image.isNull():
            return None
        return QPixmap.fromImage(image)

    # ------------------------------------------------------------- commands
    def select_all(self) -> None:
        if self._document:
            self.grid.select_all()

    def clear_selection(self) -> None:
        self.grid.clear_selection()

    def rotate(self, degrees: int) -> None:
        if self._document is None or not self._selected:
            return
        changed = self._document.rotate(self._selected, degrees)
        if changed:
            self._after_structural()
            self._status_msg.setText(
                f"Rotated {changed} page{'s' if changed != 1 else ''}"
            )

    def rotate_all(self, degrees: int) -> None:
        if self._document is None:
            return
        changed = self._document.rotate_all(degrees)
        if changed:
            self._after_structural()
            self._status_msg.setText("Rotated every page")

    def reset_rotation(self) -> None:
        if self._document is None:
            return
        targets = list(self._selected) or list(range(self._document.page_count))
        changed = self._document.set_rotation(targets, 0)
        if changed:
            self._after_structural()
            self._status_msg.setText("Rotation reset")

    def delete_pages(self) -> None:
        if self._document is None or not self._selected:
            return
        count = len(self._selected)
        if count >= self._document.page_count:
            QMessageBox.information(
                self, "Cannot delete", "A document must keep at least one page."
            )
            return
        answer = QMessageBox.question(
            self, "Delete pages",
            f"Delete {count} page{'s' if count != 1 else ''}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._document.delete(self._selected)
        self._selected = []
        self.grid.clear_selection(emit=False)
        self._after_structural()
        self._status_msg.setText(f"Deleted {count} page{'s' if count != 1 else ''}")

    def duplicate_pages(self) -> None:
        if self._document is None or not self._selected:
            return
        new_positions = self._document.duplicate(self._selected)
        if new_positions:
            self._after_structural(selection=new_positions)
            self._status_msg.setText(f"Duplicated {len(new_positions)} page(s)")

    def _on_move_command(self, action: str) -> None:
        if self._document is None or not self._selected:
            return
        handler = {
            "up": self._document.move_up,
            "down": self._document.move_down,
            "front": self._document.move_to_front,
            "back": self._document.move_to_back,
        }.get(action)
        if handler:
            new_positions = handler(self._selected)
            if new_positions:
                self._after_structural(selection=new_positions)

    def _on_move_to(self, position: int) -> None:
        if self._document is None or not self._selected:
            return
        new_positions = self._document.move_to(self._selected, position)
        if new_positions:
            self._after_structural(selection=new_positions)
            self._status_msg.setText(f"Moved to position {position}")

    def _on_move_requested(self, positions: list[int], insert_at: int) -> None:
        if self._document is None:
            return
        new_positions = self._document.move(positions, insert_at)
        if new_positions:
            self._after_structural(selection=new_positions)

    def _on_card_rotate(self, position: int) -> None:
        if self._document is None:
            return
        self._document.rotate([position], 90)
        self._after_structural()
        self._status_msg.setText(f"Rotated page {position + 1}")

    def _on_card_delete(self, position: int) -> None:
        if self._document is None:
            return
        if self._document.page_count <= 1:
            QMessageBox.information(
                self, "Cannot delete", "A document must keep at least one page."
            )
            return
        self._document.delete([position])
        self._selected = [p for p in self._selected if p != position]
        self._after_structural()
        self._status_msg.setText("Deleted 1 page")

    def undo(self) -> None:
        if self._document and self._document.undo():
            self._after_structural()
            self._status_msg.setText("Undone")

    def redo(self) -> None:
        if self._document and self._document.redo():
            self._after_structural()
            self._status_msg.setText("Redone")

    def _after_structural(self, selection: list[int] | None = None) -> None:
        """Re-sync the grid after any model mutation."""
        if self._document is None:
            return
        self.grid.sync(self._document.entries)
        if selection is not None:
            self.grid.set_selection(selection)
        self._refresh_all()

    def _refresh_all(self) -> None:
        self._update_header()
        self._update_status()
        self._update_command_states()
        if self._document is None:
            return
        total = self._document.page_count
        self.panels.pages.set_page_count(total)
        self.panels.pages.set_selection_count(len(self._selected), total)
        self.panels.rotate.set_selection_count(len(self._selected), total)
        self.panels.home.refresh()
        self.panels.compress.set_document(self._document)

    def _update_header(self) -> None:
        if self._document is None:
            self._title.setText("No document open")
            self._subtitle.setText("Open a PDF to get started")
            return
        self._title.setText(self._document.file_name)
        parts = [f"{self._document.page_count} pages", human(self._document.source_size)]
        if self._document.is_modified:
            parts.append("Modified")
        if self._selected:
            parts.append(f"{len(self._selected)} selected")
        self._subtitle.setText("  ·  ".join(parts))

    def _update_status(self) -> None:
        if self._document is None:
            self._status_info.setText("")
            return
        info = [f"{self._document.page_count} pages", human(self._document.source_size)]
        if self._selected:
            info.append(f"{len(self._selected)} selected")
        self._status_info.setText("   ·   ".join(info))

    def _update_command_states(self) -> None:
        has_doc = self._document is not None
        has_sel = bool(self._selected)
        buttons = self._command_buttons
        buttons["open"].setEnabled(not self._busy)
        buttons["save"].setEnabled(has_doc and not self._busy)
        buttons["saveas"].setEnabled(has_doc and not self._busy)
        buttons["undo"].setEnabled(has_doc and self._document.can_undo and not self._busy)
        buttons["redo"].setEnabled(has_doc and self._document.can_redo and not self._busy)
        buttons["selectall"].setEnabled(has_doc and not self._busy)
        buttons["clear"].setEnabled(has_sel and not self._busy)
        for key in ("rotl", "rotr", "delete"):
            buttons[key].setEnabled(has_sel and not self._busy)

    def _on_selection_changed(self, positions: list[int]) -> None:
        self._selected = positions
        self._refresh_all()

    # --------------------------------------------------------------- saving
    def save(self) -> None:
        if self._document is None or self._busy:
            return
        self._export(self._document.path, PRESETS["lossless"], compressing=False)

    def save_as(self) -> None:
        if self._document is None or self._busy:
            return
        default = os.path.join(self._last_dir, f"{self._document.title}-edited.pdf")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save as", default, "PDF files (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self._export(path, PRESETS["lossless"], compressing=False)

    def compress(self, options: CompressionOptions) -> None:
        if self._document is None or self._busy:
            return
        default = os.path.join(self._last_dir, f"{self._document.title}-compressed.pdf")
        path, _ = QFileDialog.getSaveFileName(
            self, "Compress and save as", default, "PDF files (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self._export(path, options, compressing=True)

    def _confirm_destination(self, dest: str) -> bool:
        """Return True when it is safe to write to *dest*."""
        if self._document is None:
            return False
        if os.path.abspath(dest) == os.path.abspath(self._document.path):
            answer = QMessageBox.question(
                self, "Overwrite original?",
                "You are about to overwrite the original file.\n\nContinue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return answer == QMessageBox.StandardButton.Yes
        if os.path.exists(dest):
            answer = QMessageBox.question(
                self, "Replace file?",
                f"{os.path.basename(dest)} already exists.\n\nReplace it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return answer == QMessageBox.StandardButton.Yes
        return True

    def _export(self, dest: str, options: CompressionOptions,
                compressing: bool) -> None:
        if self._document is None or self._busy:
            return
        if not self._confirm_destination(dest):
            return

        self._busy = True
        self._update_command_states()

        progress = ProgressDialog("Compressing" if compressing else "Saving", self)
        worker = CompressionWorker(
            self._document, options, dest,
            should_cancel=progress.cancelled,
            parent=self,
        )
        worker.progressed.connect(progress.set_progress)
        worker.succeeded.connect(
            lambda result: self._on_export_success(result, progress, compressing)
        )
        worker.failed.connect(
            lambda message: self._on_export_failure(message, progress)
        )
        self._worker = worker
        self._progress = progress
        progress.show()
        worker.start()

    def _on_export_success(self, result, progress: ProgressDialog,
                           compressing: bool) -> None:
        progress.finish("Done")
        QTimer.singleShot(360, progress.deleteLater)
        self._worker = None
        self._progress = None
        self._busy = False

        report = result.report
        if compressing:
            message = (
                f"Saved {human(report.output_bytes)} — "
                f"{report.saved_percent:.1f}% smaller"
            )
        else:
            message = f"Saved {os.path.basename(result.path)}"
        self._toast.show_message(message, "success")
        self._status_msg.setText(message)
        self.panels.compress.set_result(
            report.source_bytes, report.output_bytes, report.saved_percent
        )
        self._refresh_all()

    def _on_export_failure(self, message: str, progress: ProgressDialog) -> None:
        progress.reject()
        progress.deleteLater()
        self._worker = None
        self._progress = None
        self._busy = False
        self._update_command_states()
        # A genuine cancellation carries the exact word "Cancelled" (see
        # compressor._Cancelled); anything else - including bugs - must be
        # surfaced in the error dialog rather than silently swallowed.
        if message.strip().lower() in ("cancel", "cancelled", "_cancelled"):
            self._status_msg.setText("Cancelled")
            return
        QMessageBox.critical(self, "Export failed", message)
        self._status_msg.setText("Export failed")

    def _export_blocking(self, dest: str, options: CompressionOptions) -> bool:
        """Synchronous export, used when closing the application."""
        if self._document is None:
            return False
        if not self._confirm_destination(dest):
            return False

        progress = ProgressDialog("Saving", self)
        progress.show()
        QApplication.processEvents()
        try:
            self._document.save(
                dest, options,
                progress=lambda s, d, t: (
                    progress.set_progress(s, d, t),
                    QApplication.processEvents(),
                ),
            )
        except Exception as exc:
            progress.reject()
            progress.deleteLater()
            QMessageBox.critical(self, "Export failed", str(exc))
            return False
        progress.finish("Done")
        progress.deleteLater()
        QApplication.processEvents()
        return True

    # ----------------------------------------------------------------- misc
    def show_about(self) -> None:
        AboutDialog(self).exec()

    def window_title(self) -> str:
        if self._document is None:
            return __app_name__
        suffix = " *" if self._document.is_modified else ""
        return f"{self._document.file_name}{suffix} — {__app_name__}"

    def caption_action(self, kind: str) -> None:
        if kind == "min":
            self.showMinimized()
        elif kind == "max":
            self.showNormal() if self.isMaximized() else self.showMaximized()
        elif kind == "close":
            self.close()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() != QEvent.Type.WindowStateChange or not self._built:
            return
        maximized = self.isMaximized()
        self.caption.set_maximized(maximized)
        self.root.setProperty("maximized", maximized)
        self.root.style().unpolish(self.root)
        self.root.style().polish(self.root)
        if maximized:
            # Never pass None here: setGraphicsEffect(None) deletes the effect
            # and self._shadow would become a dangling pointer.  Zeroing the
            # blur achieves the same look (no shadow when full-screen).
            self._shadow.setBlurRadius(0)
            self._shadow.setOffset(0, 0)
            self.layout().setContentsMargins(0, 0, 0, 0)
        else:
            self._shadow.setBlurRadius(46)
            self._shadow.setOffset(0, 10)
            self.layout().setContentsMargins(
                FRAME_MARGIN, FRAME_MARGIN, FRAME_MARGIN, FRAME_MARGIN
            )
        QTimer.singleShot(0, self._toast.hide)

    # -------------------------------------------------------- drag and drop
    def dragEnterEvent(self, event):  # noqa: N802
        if self._has_pdf(event.mimeData()):
            event.acceptProposedAction()
            self._drop_zone.set_highlighted(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        self._drop_zone.set_highlighted(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        self._drop_zone.set_highlighted(False)
        if not self._has_pdf(event.mimeData()):
            event.ignore()
            return
        urls = event.mimeData().urls()
        path = urls[0].toLocalFile() if urls else ""
        if path and path.lower().endswith(".pdf"):
            event.acceptProposedAction()
            self.open_path(path)
        else:
            event.ignore()

    @staticmethod
    def _has_pdf(mime) -> bool:
        if not mime.hasUrls():
            return False
        return any(url.toLocalFile().lower().endswith(".pdf") for url in mime.urls())

    # -------------------------------------------------------- window resize
    def eventFilter(self, obj, event):  # noqa: N802
        kind = event.type()

        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            if isinstance(obj, QWidget) and (obj is self or self.isAncestorOf(obj)):
                if self._begin_resize(event):
                    return True

        if kind == QEvent.Type.MouseMove and self._resize_edges is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._update_resize(event)
                return True
            self._end_resize()

        if kind == QEvent.Type.MouseButtonRelease and self._resize_edges is not None:
            self._end_resize()
            return True

        return super().eventFilter(obj, event)

    def _frame_rect(self) -> QRect:
        return QRect(
            FRAME_MARGIN, FRAME_MARGIN,
            self.width() - FRAME_MARGIN * 2,
            self.height() - FRAME_MARGIN * 2,
        )

    def _edges_at(self, global_pos: QPoint) -> int:
        if self.isMaximized():
            return 0
        local = self.mapFromGlobal(global_pos)
        frame = self._frame_rect()
        edges = 0
        if abs(local.x() - frame.left()) <= EDGE:
            edges |= Qt.Edge.LeftEdge
        elif abs(local.x() - frame.right()) <= EDGE:
            edges |= Qt.Edge.RightEdge
        if abs(local.y() - frame.top()) <= EDGE:
            edges |= Qt.Edge.TopEdge
        elif abs(local.y() - frame.bottom()) <= EDGE:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _begin_resize(self, event) -> bool:
        if self._busy or self.isMaximized():
            return False
        global_pos = event.globalPosition().toPoint()
        widget = QApplication.widgetAt(global_pos)
        if isinstance(widget, CaptionButton):
            return False
        edges = self._edges_at(global_pos)
        if not edges:
            return False
        self._resize_edges = edges
        self._resize_start_geom = self.geometry()
        self._resize_start_pos = global_pos
        self.grabMouse()
        return True

    def _end_resize(self) -> None:
        self._resize_edges = None
        self._resize_start_geom = None
        self._resize_start_pos = None
        try:
            self.releaseMouse()
        except Exception:
            pass

    def _update_resize(self, event) -> None:
        if self._resize_edges is None or self._resize_start_geom is None:
            return
        delta = event.globalPosition().toPoint() - self._resize_start_pos
        rect = QRect(self._resize_start_geom)
        edges = self._resize_edges

        if edges & Qt.Edge.LeftEdge:
            rect.setLeft(rect.left() + delta.x())
        if edges & Qt.Edge.RightEdge:
            rect.setRight(rect.right() + delta.x())
        if edges & Qt.Edge.TopEdge:
            rect.setTop(rect.top() + delta.y())
        if edges & Qt.Edge.BottomEdge:
            rect.setBottom(rect.bottom() + delta.y())

        if rect.width() < MIN_WIDTH:
            if edges & Qt.Edge.LeftEdge:
                rect.setLeft(rect.right() - MIN_WIDTH + 1)
            else:
                rect.setRight(rect.left() + MIN_WIDTH - 1)
        if rect.height() < MIN_HEIGHT:
            if edges & Qt.Edge.TopEdge:
                rect.setTop(rect.bottom() - MIN_HEIGHT + 1)
            else:
                rect.setBottom(rect.top() + MIN_HEIGHT - 1)

        self.setGeometry(rect)

    def mousePressEvent(self, event):  # noqa: N802
        if self._resize_edges is not None:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._resize_edges is not None:
            self._update_resize(event)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._resize_edges is not None:
            self._end_resize()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ----------------------------------------------------------- lifecycle
    def _confirm_discard(self) -> bool:
        if self._document is None or not self._document.is_modified:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes",
            "Your changes have not been saved.\n\nSave them before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Discard:
            return True
        return self._export_blocking(self._document.path, PRESETS["lossless"])

    def _on_quit(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(5000)

    def closeEvent(self, event):  # noqa: N802
        if not self._confirm_discard():
            event.ignore()
            return
        if self._document is not None:
            self._document.close()
            self._document = None
        event.accept()


def QColor0():
    from PySide6.QtGui import QColor

    return QColor(0, 0, 0, 95)
