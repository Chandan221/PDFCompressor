"""A single page thumbnail card."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import icons, theme

CARD_W = 152
CARD_H = 198
PAD = 9
LABEL_H = 30
THUMB_W = CARD_W - PAD * 2
THUMB_H = CARD_H - PAD * 2 - LABEL_H

BUTTON = 24
BUTTON_GAP = 4


class PageCard(QWidget):
    """Thumbnail + selection + per-page quick actions."""

    rotate_requested = Signal(int)
    delete_requested = Signal(int)
    activated = Signal(int, int)  # (position, modifiers)

    def __init__(self, position: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.position = position
        self.page_label = str(position + 1)
        self.rotation = 0
        self.selected = False
        self.hovered = False
        self.drop_target = False
        self.thumbnail: QPixmap | None = None
        self.setFixedSize(CARD_W, CARD_H)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptDrops(False)

    # ----------------------------------------------------------- state sync
    def set_state(self, position: int, page_label: str, rotation: int,
                  selected: bool, thumbnail: QPixmap | None) -> None:
        changed = (
            position != self.position
            or page_label != self.page_label
            or rotation != self.rotation
            or selected != self.selected
        )
        self.position = position
        self.page_label = page_label
        self.rotation = rotation % 360
        self.selected = selected
        if thumbnail is not None and thumbnail.cacheKey() != (
            self.thumbnail.cacheKey() if self.thumbnail else -1
        ):
            self.thumbnail = thumbnail
            changed = True
        if changed:
            self.update()

    # ---------------------------------------------------------- mouse input
    def enterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def _action_at(self, pos) -> str | None:
        if not (self.hovered or self.selected):
            return None
        top = PAD + 5
        right = CARD_W - PAD - 5
        delete_rect = QRectF(right - BUTTON, top, BUTTON, BUTTON)
        rotate_rect = QRectF(right - BUTTON - BUTTON_GAP - BUTTON, top, BUTTON, BUTTON)
        if delete_rect.contains(pos):
            return "delete"
        if rotate_rect.contains(pos):
            return "rotate"
        return None

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            action = self._action_at(event.position())
            if action == "rotate":
                self.rotate_requested.emit(self.position)
                return
            if action == "delete":
                self.delete_requested.emit(self.position)
                return
            self.activated.emit(
                self.position,
                int(event.modifiers()),
            )
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            action = self._action_at(event.position())
            if action is None:
                self.activated.emit(self.position, int(event.modifiers()))
        super().mouseDoubleClickEvent(event)

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):  # noqa: N802
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        # soft two-layer shadow
        if not self.selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 14 if not dark else 26))
            painter.drawRoundedRect(outer.adjusted(0, 2, 0, 2), 8, 8)
            painter.setBrush(QColor(0, 0, 0, 10 if not dark else 18))
            painter.drawRoundedRect(outer.adjusted(0, 1, 0, 1), 8, 8)

        # card body
        if self.selected:
            body = QColor(p["accent"])
        elif self.drop_target:
            body = QColor(p["accent_soft"])
        elif self.hovered:
            body = QColor(p["card_hover"])
        else:
            body = QColor(p["card"])

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(body)
        painter.drawRoundedRect(outer, 8, 8)

        # thumbnail
        thumb = QRectF(PAD, PAD, THUMB_W, THUMB_H)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["thumb_bg"]))
        painter.drawRoundedRect(thumb, 4, 4)

        if self.thumbnail is not None and not self.thumbnail.isNull():
            scaled = self.thumbnail.scaled(
                int(thumb.width() - 4), int(thumb.height() - 4),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = thumb.center().x() - scaled.width() / 2.0
            y = thumb.center().y() - scaled.height() / 2.0
            painter.drawPixmap(int(x), int(y), scaled)

        # thumbnail hairline
        pen = QPen(QColor(p["border"]) if not dark else QColor("#4A4A4A"))
        pen.setWidthF(1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(thumb, 4, 4)

        # selection ring
        if self.selected:
            ring = QPen(QColor(p["accent"]))
            ring.setWidthF(2)
            painter.setPen(ring)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(outer.adjusted(1, 1, -1, -1), 8, 8)

        # check badge
        if self.selected:
            badge = QRectF(thumb.left() + 5, thumb.top() + 5, 18, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p["accent"]))
            painter.drawRoundedRect(badge, 9, 9)
            painter.drawPixmap(
                int(badge.left() + 1), int(badge.top() + 1),
                icons.pixmap("check", "#FFFFFF", 16),
            )

        # quick action buttons
        if self.hovered and not self.selected or (self.hovered and self.selected):
            top = PAD + 5
            right = CARD_W - PAD - 5
            for offset, name, tip in (
                (BUTTON, "close", "Delete page"),
                (BUTTON + BUTTON_GAP + BUTTON, "rotate", "Rotate 90°"),
            ):
                rect = QRectF(right - offset, top, BUTTON, BUTTON)
                painter.setPen(QPen(QColor(p["border"])))
                painter.setBrush(QColor(p["card"]))
                painter.drawRoundedRect(rect, 5, 5)
                painter.drawPixmap(
                    int(rect.left() + 4), int(rect.top() + 4),
                    icons.pixmap(name, p["text_secondary"], 16),
                )

        # rotation badge
        if self.rotation:
            label = f"{self.rotation}°"
            font = QFont()
            font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            text_w = metrics.horizontalAdvance(label)
            badge_w = text_w + 26
            badge_h = 18
            rect = QRectF(
                thumb.right() - badge_w - 5,
                thumb.bottom() - badge_h - 5,
                badge_w, badge_h,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 170))
            painter.drawRoundedRect(rect, 9, 9)
            painter.setPen(QPen(QColor("#FFFFFF")))
            painter.drawText(
                QRectF(rect.left() + 3, rect.top(), rect.width() - 3, rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                label,
            )
            painter.drawPixmap(
                int(rect.left() + 5), int(rect.top() + 1),
                icons.pixmap("rotate", "#FFFFFF", 16),
            )

        # page number
        font = QFont()
        font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        font.setPixelSize(12)
        if self.selected:
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(p["text"] if self.selected else p["text_secondary"]))
        painter.drawText(
            QRectF(PAD, CARD_H - LABEL_H, THUMB_W, LABEL_H - 6),
            Qt.AlignmentFlag.AlignCenter,
            self.page_label,
        )

        painter.end()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(CARD_W, CARD_H)
