"""Left icon rail navigation (Windows 11 NavigationView style)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QSizePolicy, QVBoxLayout, QWidget

from . import icons, theme

NAV_ITEMS = [
    ("home", "Home", "Open and inspect your document"),
    ("pages", "Pages", "Reorder, duplicate and remove pages"),
    ("rotate", "Rotate", "Rotate single pages or whole groups"),
    ("compress", "Compress", "Reduce the file size"),
]


class RailButton(QWidget):
    HEIGHT = 54

    def __init__(self, key: str, label: str, tooltip: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.key = key
        self.label = label
        self.tooltip = tooltip
        self.checked = False
        self.hovered = False
        self.setFixedHeight(self.HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)

    def set_checked(self, value: bool) -> None:
        if value != self.checked:
            self.checked = value
            self.update()

    def enterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            rail = self.parent()
            while rail is not None and not isinstance(rail, SideRail):
                rail = rail.parent()
            if rail is not None:
                rail.activate(self.key)
        super().mousePressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = palette_for(dark)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(6, 5, -6, -5)
        if self.checked:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p["control_pressed"]))
            painter.drawRoundedRect(rect, 6, 6)
            # selection pill (Fluent NavigationView indicator)
            painter.setBrush(QColor(p["accent"]))
            painter.drawRoundedRect(QRectF(6, self.height() / 2 - 9, 3, 18), 1.5, 1.5)
        elif self.hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p["control_hover"] if not dark else "#363636"))
            painter.drawRoundedRect(rect, 6, 6)

        color = p["accent"] if self.checked else p["text_secondary"]
        pm = icons.pixmap(self.key, color, 20)
        icon_rect = QRectF(0, 4, self.width(), 26)
        painter.drawPixmap(
            int(icon_rect.center().x() - 10), 6, pm
        )

        font = QFont()
        font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        font.setPixelSize(10)
        if self.checked:
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(p["text"] if self.checked else p["text_secondary"]))
        painter.drawText(
            QRectF(0, 30, self.width(), 18),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            self.label,
        )
        painter.end()


def palette_for(dark: bool) -> dict:
    return theme.palette(dark)


class SideRail(QWidget):
    """Vertical navigation rail."""

    activated = Signal(str)

    WIDTH = 68

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SideRail")
        self.setFixedWidth(self.WIDTH)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(2)

        self._buttons: dict[str, RailButton] = {}
        for key, label, tip in NAV_ITEMS:
            button = RailButton(key, label, tip, self)
            self._buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)

        self._theme_button = RailButton("sun", "Theme", "Switch between light and dark", self)
        self._theme_button.label = "Light"
        layout.addWidget(self._theme_button)

        self._about_button = RailButton("info", "About", "About PDF Studio 11", self)
        layout.addWidget(self._about_button)

        self.set_active("home")

    def set_active(self, key: str) -> None:
        for name, button in self._buttons.items():
            button.set_checked(name == key)
        self._theme_button.set_checked(False)
        self._about_button.set_checked(False)
        self.activated.emit(key)

    def activate(self, key: str) -> None:
        if key in self._buttons:
            self.set_active(key)
            self.activated.emit(key)
            return
        if self._theme_button.key == key:
            self._theme_button.set_checked(False)
            self.theme_requested.emit()
        elif self._about_button.key == key:
            self._about_button.set_checked(False)
            self.about_requested.emit()

    theme_requested = Signal()
    about_requested = Signal()

    def set_theme_label(self, dark: bool) -> None:
        self._theme_button.key = "moon" if dark else "sun"
        self._theme_button.label = "Dark" if dark else "Light"
        self._theme_button.setToolTip(
            "Switch to light theme" if dark else "Switch to dark theme"
        )
        self._theme_button.update()

    def refresh(self) -> None:
        for button in self._buttons.values():
            button.update()
        self._theme_button.update()
        self._about_button.update()
