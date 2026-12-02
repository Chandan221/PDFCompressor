"""Custom Windows 11 caption bar for the frameless main window."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import icons, theme


class CaptionButton(QWidget):
    """A single Win11 caption button (minimise / maximise / restore / close)."""

    HEIGHT = 32
    WIDTH = 46

    def __init__(self, kind: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.kind = kind
        self._hovered = False
        self._pressed = False
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    # ------------------------------------------------------------- behaviour
    def enterEvent(self, event):  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        was = self._pressed
        self._pressed = False
        self.update()
        if was and self.rect().contains(event.position().toPoint()):
            self.clicked()
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        inside = self.rect().contains(event.position().toPoint())
        if inside != self._hovered:
            self._hovered = inside
            self.update()
        super().mouseMoveEvent(event)

    def clicked(self) -> None:
        window = self.window()
        handler = getattr(window, "caption_action", None)
        if handler:
            handler(self.kind)

    # ----------------------------------------------------------------- paint
    def paintEvent(self, event):  # noqa: N802
        dark = getattr(QApplication.instance(), "_pdfstudio_dark", False)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self.kind == "close":
            fill = QColor("#C42B1C") if (self._hovered or self._pressed) else QColor(0, 0, 0, 0)
            glyph = QColor("#FFFFFF") if (self._hovered or self._pressed) else (
                QColor("#FFFFFF") if dark else QColor("#1A1A1A")
            )
        else:
            if self._pressed:
                fill = theme.rgba("#FFFFFF", 18) if dark else theme.rgba("#000000", 11)
            elif self._hovered:
                fill = theme.rgba("#FFFFFF", 10) if dark else theme.rgba("#000000", 6)
            else:
                fill = QColor(0, 0, 0, 0)
            glyph = QColor("#FFFFFF") if dark else QColor("#1A1A1A")

        if fill.alpha() > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 4, 4)

        pen = QPen(glyph)
        pen.setWidthF(1.0)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self.kind == "min":
            painter.drawLine(QPointF(cx - 5, cy), QPointF(cx + 5, cy))
        elif self.kind in ("max", "restore"):
            if self.kind == "max":
                r = QRectF(cx - 5, cy - 5, 10, 10)
                painter.drawRect(r)
            else:
                painter.drawRect(QRectF(cx - 2, cy - 6, 9, 9))
                painter.drawLine(QPointF(cx - 5, cy - 3), QPointF(cx - 5, cy + 6))
                painter.drawLine(QPointF(cx - 5, cy + 6), QPointF(cx + 4, cy + 6))
        elif self.kind == "close":
            painter.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
            painter.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))
        painter.end()


class CaptionBar(QWidget):
    """Icon + title on the left, window controls on the right."""

    HEIGHT = 40

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("CaptionBar")
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._drag_origin: QPoint | None = None

        self._min = CaptionButton("min", self)
        self._max = CaptionButton("max", self)
        self._close = CaptionButton("close", self)

    def set_maximized(self, maximized: bool) -> None:
        self._max.kind = "restore" if maximized else "max"
        self._max.update()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        right = self.width()
        for button in (self._close, self._max, self._min):
            button.move(right - button.WIDTH, (self.HEIGHT - button.HEIGHT) // 2)
            right -= button.WIDTH

    # ------------------------------------------------------------ mouse input
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_origin is None or not (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            super().mouseMoveEvent(event)
            return

        window = self.window()
        current = event.globalPosition().toPoint()
        if window.isMaximized():
            # Leaving the maximised state while dragging restores first.
            delta = current - self._drag_origin
            window.showNormal()
            width = window.width()
            window.move(current.x() - width // 2, 0)
            self._drag_origin = window.mapToGlobal(QPoint(width // 2, 0))
            return

        window.move(window.pos() + (current - self._drag_origin))
        self._drag_origin = current

        # Dragging to the very top of the primary screen maximises.
        top = QApplication.primaryScreen().geometry().top()
        if current.y() <= top + 2:
            window.showMaximized()
            self._drag_origin = None

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            window.showNormal() if window.isMaximized() else window.showMaximized()
        super().mouseDoubleClickEvent(event)

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        dark = getattr(QApplication.instance(), "_pdfstudio_dark", False)
        text = QColor("#FFFFFF") if dark else QColor("#1A1A1A")
        secondary = theme.rgba("#FFFFFF", 60) if dark else theme.rgba("#000000", 55)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        icon_size = 16
        icon_x = 12
        icon_y = (self.HEIGHT - icon_size) // 2
        painter.drawPixmap(
            icon_x, icon_y,
            icons.pixmap("file", "#005FB8" if not dark else "#4CC2FF", icon_size),
        )

        font = QFont()
        font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(text)
        title = getattr(self.window(), "window_title", lambda: "PDF Studio 11")()
        painter.drawText(
            QRectF(icon_x + icon_size + 8, 0, self.width() - 200, self.HEIGHT),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            title,
        )

        painter.setPen(QPen(secondary))
        painter.setFont(font)
        painter.drawText(
            QRectF(0, 0, self.width() - 150, self.HEIGHT),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            "PDF Studio 11",
        )
        painter.end()


def caption_button_size() -> QSize:
    return QSize(CaptionButton.WIDTH, CaptionButton.HEIGHT)
