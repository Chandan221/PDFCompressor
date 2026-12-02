"""Non-blocking success / info notifications."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QWidget

from . import icons, theme


class Toast(QWidget):
    """A Fluent transient notification anchored to the window."""

    dismissed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 80))
        self.setGraphicsEffect(shadow)

        self._shell = QWidget(self)
        shell_layout = QHBoxLayout(self._shell)
        shell_layout.setContentsMargins(16, 12, 20, 12)
        shell_layout.setSpacing(10)

        self._icon = QLabel(self._shell)
        self._message = QLabel(self._shell)
        self._message.setWordWrap(False)
        shell_layout.addWidget(self._icon)
        shell_layout.addWidget(self._message)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide_animated)

        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(160)

    def show_message(self, message: str, kind: str = "success",
                     timeout_ms: int = 3600) -> None:
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)

        icon_name = {"success": "check", "info": "info", "error": "warning"}[kind]
        color = {"success": p["success"], "info": p["accent"], "error": p["danger"]}[kind]

        self._icon.setPixmap(icons.pixmap(icon_name, color, 18))
        self._message.setText(message)
        font = QFont()
        font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        font.setPixelSize(13)
        self._message.setFont(font)
        self._message.setStyleSheet(f"color: {p['text']}; background: transparent;")
        self._shell.setStyleSheet(
            f"#ToastShell {{ background-color: {p['layer']};"
            f" border: 1px solid {p['border']}; border-radius: 8px; }}"
        )
        self._shell.setObjectName("ToastShell")
        self._shell.style().unpolish(self._shell)
        self._shell.style().polish(self._shell)

        self._shell.adjustSize()
        self.setFixedSize(self._shell.size())
        self._shell.resize(self.size())
        self._place()

        self.show()
        self.raise_()
        self._timer.start(timeout_ms)

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 18
        x = parent.width() - self.width() - margin
        y = parent.height() - self.height() - margin - 34  # clear the status bar
        self.move(max(margin, x), max(margin, y))

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._shell.resize(self.size())
        self._place()

    def hide_animated(self) -> None:
        self.hide()
        self.dismissed.emit()

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
