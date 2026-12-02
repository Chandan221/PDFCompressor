"""Frameless Fluent dialogs: progress, about and the export worker."""

from __future__ import annotations

import threading
from typing import Callable

from PySide6.QtCore import QEvent, QPointF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from . import icons, theme
from .titlebar import CaptionButton


class FramelessDialog(QDialog):
    """Rounded Mica surface, draggable by its caption, Esc dismisses."""

    def __init__(self, title: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._title = title
        self._drag_origin = None
        self._caption: QWidget | None = None

        self._shell = QWidget(self)
        self._shell.setObjectName("Root")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._shell)

        self._shell_layout = QVBoxLayout(self._shell)
        self._shell_layout.setContentsMargins(0, 0, 0, 0)
        self._shell_layout.setSpacing(0)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(44)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 95))
        self._shell.setGraphicsEffect(shadow)

    # ----------------------------------------------------------- caption bar
    def _build_caption(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("CaptionBar")
        bar.setFixedHeight(40)
        bar.installEventFilter(self)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 0, 4, 0)
        layout.setSpacing(0)

        label = QLabel(self._title)
        label.setObjectName("AppTitle")
        layout.addWidget(label)
        layout.addStretch(1)
        layout.addWidget(CaptionButton("close", bar))

        self._caption = bar
        self._shell_layout.addWidget(bar)
        return bar

    def caption_action(self, kind: str) -> None:
        if kind == "close":
            self.reject()

    # ---------------------------------------------------------------- mouse
    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._caption:
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_origin = event.globalPosition().toPoint()
                return False
            if kind == QEvent.Type.MouseMove and self._drag_origin is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    delta = event.globalPosition().toPoint() - self._drag_origin
                    self.move(self.pos() + delta)
                    self._drag_origin = event.globalPosition().toPoint()
                    return True
            if kind == QEvent.Type.MouseButtonRelease:
                self._drag_origin = None
                return False
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)


class ProgressDialog(FramelessDialog):
    """Determinate progress with a cancellable export."""

    def __init__(self, title: str, parent: QWidget | None = None):
        super().__init__(title, parent)
        self.setMinimumWidth(440)
        self.setModal(True)
        self._cancel_flag = threading.Event()

        self._build_caption()

        body = QVBoxLayout()
        body.setContentsMargins(24, 12, 24, 24)
        body.setSpacing(14)

        row = QHBoxLayout()
        row.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(icons.pixmap("compress", theme.palette(False)["accent"], 26))
        row.addWidget(icon)
        self._status = QLabel("Working…")
        font = QFont()
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        self._status.setFont(font)
        row.addWidget(self._status, 1)
        body.addLayout(row)

        self._detail = QLabel("")
        self._detail.setObjectName("Muted")
        body.addWidget(self._detail)

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setFixedHeight(6)
        body.addWidget(self._bar)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self._on_cancel)
        buttons.addWidget(cancel)
        body.addLayout(buttons)

        self._shell_layout.addLayout(body)
        self._cancel_button = cancel

    # -------------------------------------------------------------- controls
    def _on_cancel(self) -> None:
        self._cancel_flag.set()
        self._status.setText("Cancelling…")
        self._cancel_button.setEnabled(False)

    def cancelled(self) -> bool:
        return self._cancel_flag.is_set()

    def set_progress(self, stage: str, done: int, total: int) -> None:
        self._status.setText(stage)
        if total > 0:
            percent = int(round(done / total * 100.0))
            self._bar.setRange(0, 100)
            self._bar.setValue(max(0, min(100, percent)))
            self._detail.setText(f"{min(done, total)} of {total}")
        else:
            self._bar.setRange(0, 0)
            self._detail.setText("")

    def finish(self, message: str) -> None:
        self._bar.setRange(0, 100)
        self._bar.setValue(100)
        self._status.setText(message)
        self._cancel_button.setEnabled(False)


class AboutDialog(FramelessDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__("About", parent)
        self.setMinimumWidth(420)
        self.setModal(True)

        self._build_caption()

        body = QVBoxLayout()
        body.setContentsMargins(26, 12, 26, 26)
        body.setSpacing(10)

        icon = QLabel()
        icon.setPixmap(icons.pixmap("file", "#005FB8", 40))
        body.addWidget(icon)

        title = QLabel(__app_name__)
        font = QFont()
        font.setPixelSize(22)
        font.setWeight(QFont.Weight.DemiBold)
        title.setFont(font)
        body.addWidget(title)

        version = QLabel(f"Version {__version__}")
        version.setObjectName("Muted")
        body.addWidget(version)

        about = QLabel(
            "A Windows 11 style PDF workstation.\n\n"
            "• Reorder pages by dragging cards\n"
            "• Rotate single pages or whole groups\n"
            "• Duplicate, delete and move to a position\n"
            "• Compress with lossless, light, recommended or extreme presets\n\n"
            "Built with PySide6, pypdf and pypdfium2."
        )
        about.setWordWrap(True)
        about.setObjectName("Muted")
        body.addWidget(about)

        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        body.addLayout(row)

        self._shell_layout.addLayout(body)


class CompressionWorker(QThread):
    """Runs a document export off the GUI thread."""

    progressed = Signal(str, int, int)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, document, options, dest: str,
                 should_cancel: Callable[[], bool] | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._document = document
        self._options = options
        self._dest = dest
        self._should_cancel = should_cancel

    def run(self) -> None:  # noqa: A003
        try:
            result = self._document.save(
                self._dest,
                self._options,
                progress=self._on_progress,
                should_cancel=self._should_cancel,
            )
        except Exception as exc:
            message = str(exc).strip() or exc.__class__.__name__
            self.failed.emit(message)
            return
        self.succeeded.emit(result)

    def _on_progress(self, stage: str, done: int, total: int) -> None:
        self.progressed.emit(stage, done, total)
