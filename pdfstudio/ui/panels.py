"""Right-hand settings panels: Home, Pages, Rotate and Compress."""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF, QSize, QSizeF, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIntValidator,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..core.compressor import PRESETS, CompressionOptions, estimate_label
from . import icons, theme


# --------------------------------------------------------------------------- #
# Building blocks
# --------------------------------------------------------------------------- #

def make_button(text: str, kind: str = "Secondary",
                icon_name: str | None = None) -> QPushButton:
    """Build a themed Fluent button.

    *icon_name* is accepted for call-site readability but intentionally unused:
    baked-in glyph colours would not survive a light/dark theme switch.
    """
    button = QPushButton(text)
    button.setObjectName(kind)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def section_label(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("SectionLabel")
    return label


def muted(text: str = "", wrap: bool = True) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(wrap)
    return label


class ElidedLabel(QLabel):
    """Label that never widens the layout.

    A path or filename contains no spaces, so word-wrap cannot break it and
    ``QLabel.minimumSizeHint()`` would demand the full text width - which
    inside ``SidePanels``' fixed 300 px rail pushed the whole panel content
    out of view (the horizontal scrollbar is intentionally suppressed).

    This label reports zero width to the layout and middle-elides its text
    to whatever width the layout actually grants; the full text stays in the
    tooltip.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._full = text
        self.setToolTip(text)

    def setText(self, text: str) -> None:  # noqa: N802 - mirrors QLabel API
        self._full = str(text)
        super().setText(self._full)
        self.setToolTip(self._full)
        self.update()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - mirrors Qt API
        base = super().minimumSizeHint()
        return QSize(0, base.height())

    def sizeHint(self) -> QSize:  # noqa: N802 - mirrors Qt API
        base = super().sizeHint()
        return QSize(0, base.height())

    def paintEvent(self, event) -> None:  # noqa: N802 - mirrors Qt API
        full = getattr(self, "_full", "") or self.text()
        rect = self.contentsRect()
        elided = self.fontMetrics().elidedText(
            full, Qt.TextElideMode.ElideMiddle, max(0, rect.width())
        )
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(rect, int(self.alignment()), elided)
        painter.end()


def card(widget: QWidget | None = None) -> QFrame:
    frame = QFrame()
    frame.setObjectName("PanelCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 14, 14, 14)
    layout.setSpacing(10)
    if widget is not None:
        layout.addWidget(widget)
    return frame


class InfoGrid(QGridLayout):
    """Tiny key/value table used on the Home panel."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setHorizontalSpacing(12)
        self.setVerticalSpacing(8)
        self._row = 0

    def add_pair(self, key: str, value: str, value_cls=QLabel) -> QLabel:
        k = QLabel(key)
        v = value_cls(value)
        v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if not isinstance(v, ElidedLabel):
            v.setWordWrap(True)
        self.addWidget(k, self._row, 0)
        self.addWidget(v, self._row, 1)
        self._row += 1
        return v


class PresetRow(QWidget):
    """Selectable preset card used by the Compress panel."""

    def __init__(self, key: str, title: str, description: str,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.key = key
        self.title = title
        self.description = description
        self.checked = False
        self.hovered = False
        self.selected = False
        self.setFixedHeight(60)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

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
            group = self.parent()
            while group is not None and not hasattr(group, "choose_preset"):
                group = group.parent()
            if group is not None:
                group.choose_preset(self.key)
        super().mousePressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.checked:
            painter.setPen(QPen(QColor(p["accent"]), 2))
            painter.setBrush(QColor(p["accent_soft"]))
        else:
            painter.setPen(QPen(QColor(p["border"])))
            painter.setBrush(QColor(p["control"] if self.hovered else p["layer"]))
        painter.drawRoundedRect(rect, 6, 6)

        dot = QRectF(rect.left() + 14, rect.center().y() - 7, 14, 14)
        painter.setPen(QPen(QColor(p["accent"] if self.checked else p["border_strong"]), 1.5))
        painter.setBrush(QColor(p["layer"]))
        painter.drawEllipse(dot)
        if self.checked:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p["accent"]))
            painter.drawEllipse(dot.adjusted(4, 4, -4, -4))

        font = QFont()
        font.setFamilies([theme.BODY_FONT, theme.FALLBACK_FONT])
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(p["text"]))
        text_w = max(0, int(rect.width() - 46))
        painter.drawText(
            QRectF(rect.left() + 36, rect.top() + 9, text_w, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            # Elide instead of letting a long preset name/description paint
            # past the card (the rail is only ~264 px of usable width).
            QFontMetrics(font).elidedText(
                self.title, Qt.TextElideMode.ElideRight, text_w
            ),
        )

        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(p["text_secondary"]))
        painter.drawText(
            QRectF(rect.left() + 36, rect.top() + 31, text_w, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            QFontMetrics(font).elidedText(
                self.description, Qt.TextElideMode.ElideRight, text_w
            ),
        )
        painter.end()


def QApplication_instance():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance()


class SliderRow(QWidget):
    """Label + live value above a Fluent slider."""

    changed = Signal(int)

    def __init__(self, title: str, minimum: int, maximum: int, value: int,
                 suffix: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._suffix = suffix
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        top = QHBoxLayout()
        self._title = QLabel(title)
        self._value = QLabel(f"{value}{suffix}")
        self._value.setAlignment(Qt.AlignmentFlag.AlignRight)
        top.addWidget(self._title)
        top.addStretch(1)
        top.addWidget(self._value)
        layout.addLayout(top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        self.slider.valueChanged.connect(self._on_change)
        layout.addWidget(self.slider)

    def _on_change(self, value: int) -> None:
        self._value.setText(f"{value}{self._suffix}")
        self.changed.emit(value)

    def value(self) -> int:
        return self.slider.value()

    def set_value(self, value: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self._value.setText(f"{value}{self._suffix}")
        self.slider.blockSignals(False)


class BasePanel(QWidget):
    """Shared chrome for every panel."""

    def __init__(self, title: str, subtitle: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(18, 16, 18, 20)
        self._root.setSpacing(12)

        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        sub = QLabel(subtitle)
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)

        self._root.addWidget(heading)
        self._root.addWidget(sub)
        self._root.addSpacing(4)
        self._body = QVBoxLayout()
        self._body.setSpacing(12)
        self._root.addLayout(self._body)
        self._root.addStretch(1)

    def add(self, widget: QWidget) -> QWidget:
        self._body.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:
        self._body.addLayout(layout)

    def set_enabled_document(self, has_document: bool) -> None:
        for index in range(self._body.count()):
            item = self._body.itemAt(index)
            widget = item.widget()
            if widget is not None:
                widget.setEnabled(has_document)

    def set_document(self, document) -> None:
        """Hook for panels that track the open document. Default: ignore."""


# --------------------------------------------------------------------------- #
# Home
# --------------------------------------------------------------------------- #

class HomePanel(BasePanel):
    open_requested = Signal()
    save_requested = Signal()
    save_as_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Home", "Open a PDF, then reorder, rotate and compress it.", parent)

        self._drop_hint = muted(
            "You can also drag and drop a PDF anywhere on this window."
        )
        self.add(self._drop_hint)

        open_btn = make_button("Open PDF…", "Primary", "open")
        open_btn.clicked.connect(self.open_requested)
        self.add(open_btn)

        actions = QHBoxLayout()
        save_btn = make_button("Save", "Secondary", "save")
        save_as_btn = make_button("Save as…", "Standard")
        save_btn.clicked.connect(self.save_requested)
        save_as_btn.clicked.connect(self.save_as_requested)
        actions.addWidget(save_btn)
        actions.addWidget(save_as_btn)
        self.add_layout(actions)

        self.add(section_label("Document"))

        info_card = card()
        self._grid = InfoGrid()
        info_card.layout().addLayout(self._grid)
        self.add(info_card)

        self._values: dict[str, QLabel] = {}
        for key in ("Name", "Location", "Pages", "Original size", "Current size", "Status"):
            # Every value is elided rather than wrapped: a path, a size or
            # "Unmodified" has no useful break point, and its natural width
            # used to push the card (and the whole rail) past the window.
            value = self._grid.add_pair(key, "—", ElidedLabel)
            value.setObjectName("Muted")
            self._values[key] = value

        self._document = None

    def set_document(self, document) -> None:
        self._document = document
        if document is None:
            for label in self._values.values():
                label.setText("—")
            return
        import os

        self._values["Name"].setText(document.file_name)
        self._values["Location"].setText(os.path.dirname(document.path))
        self._values["Pages"].setText(str(document.page_count))
        self._values["Original size"].setText(_human(document.source_size))
        self._values["Current size"].setText(_human(document.source_size))
        self._values["Status"].setText("Unmodified")
        self._values["Status"].setObjectName("Muted")

    def refresh(self) -> None:
        if self._document is None:
            return
        self._values["Pages"].setText(str(self._document.page_count))
        modified = self._document.is_modified
        self._values["Status"].setText("Modified" if modified else "Unmodified")
        self._values["Status"].setObjectName("StatusModified" if modified else "Muted")
        self._values["Status"].style().unpolish(self._values["Status"])
        self._values["Status"].style().polish(self._values["Status"])


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #

class PagesPanel(BasePanel):
    select_all_requested = Signal()
    clear_selection_requested = Signal()
    duplicate_requested = Signal()
    delete_requested = Signal()
    move_requested = Signal(str)      # front | back | up | down
    move_to_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Pages", "Reorder pages by dragging them, or use precise moves.", parent)

        self.add(section_label("Selection"))

        sel = QHBoxLayout()
        all_btn = make_button("Select all", "Standard", "select_all")
        none_btn = make_button("Clear", "Standard")
        all_btn.clicked.connect(self.select_all_requested)
        none_btn.clicked.connect(self.clear_selection_requested)
        sel.addWidget(all_btn)
        sel.addWidget(none_btn)
        self.add_layout(sel)

        self._selection_label = muted("No pages selected", wrap=False)
        self.add(self._selection_label)

        self.add(section_label("Move"))

        grid = QGridLayout()
        grid.setSpacing(8)
        self._move_buttons: dict[str, QPushButton] = {}
        specs = [
            ("up", "Move up", "arrow_up"),
            ("down", "Move down", "arrow_down"),
            ("front", "To front", "arrow_up"),
            ("back", "To back", "arrow_down"),
        ]
        for index, (key, text, icon_name) in enumerate(specs):
            button = make_button(text, "Standard", icon_name)
            button.clicked.connect(lambda _=False, k=key: self.move_requested.emit(k))
            self._move_buttons[key] = button
            grid.addWidget(button, index // 2, index % 2)
        self.add_layout(grid)

        self.add(section_label("Move to position"))
        position_row = QHBoxLayout()
        self._position_spin = _IntInput(1, 1, 1)
        goto = make_button("Go", "Standard")
        goto.clicked.connect(self._emit_move_to)
        self._position_spin.returnPressed.connect(self._emit_move_to)
        position_row.addWidget(self._position_spin, 1)
        position_row.addWidget(goto)
        self.add_layout(position_row)

        self.add(section_label("Actions"))
        actions = QHBoxLayout()
        dup = make_button("Duplicate", "Standard", "duplicate")
        dele = make_button("Delete", "Danger", "trash")
        dup.clicked.connect(self.duplicate_requested)
        dele.clicked.connect(self.delete_requested)
        actions.addWidget(dup)
        actions.addWidget(dele)
        self.add_layout(actions)

        hint = muted(
            "Tip: hold Ctrl or Shift while clicking to select a range, "
            "then drag any selected card to move the whole group."
        )
        self.add(hint)

    def _emit_move_to(self) -> None:
        self.move_to_requested.emit(max(1, self._position_spin.value()))

    def set_selection_count(self, count: int, total: int) -> None:
        if count == 0:
            text = "No pages selected"
        elif count == total:
            text = f"All {total} pages selected"
        else:
            text = f"{count} of {total} pages selected"
        self._selection_label.setText(text)
        for button in self._move_buttons.values():
            button.setEnabled(count > 0)
        self._position_spin.setEnabled(count > 0)

    def set_page_count(self, total: int) -> None:
        self._position_spin.setRange(1, max(1, total))
        if self._position_spin.value() > total:
            self._position_spin.setValue(max(1, total))


class _IntInput(QLineEdit):
    """Small numeric field used for 'move to position'."""

    def __init__(self, value: int, minimum: int, maximum: int,
                 parent: QWidget | None = None):
        super().__init__(str(value), parent)
        self.setFixedWidth(88)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._validator = QIntValidator(minimum, maximum, self)
        self.setValidator(self._validator)

    def setRange(self, minimum: int, maximum: int) -> None:  # noqa: N802
        self._validator.setRange(minimum, maximum)

    def value(self) -> int:
        try:
            return int(self.text())
        except ValueError:
            return self._validator.bottom()

    def setValue(self, value: int) -> None:  # noqa: N802
        self.setText(str(max(self._validator.bottom(),
                             min(value, self._validator.top()))))


# --------------------------------------------------------------------------- #
# Rotate
# --------------------------------------------------------------------------- #

class RotatePanel(BasePanel):
    rotate_requested = Signal(int)          # degrees for the selection
    rotate_all_requested = Signal(int)      # degrees for the document
    reset_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Rotate", "Turn pages clockwise or counter-clockwise.", parent)

        self.add(section_label("Selection"))
        # Stacked full-width: side-by-side needed 293 px of content with the
        # themed font, which overflowed the rail's 326 px worst-case viewport.
        for text, degrees, icon_name in (
            ("Left 90°", -90, "rotate"),
            ("Right 90°", 90, "rotate"),
        ):
            button = make_button(text, "Primary" if degrees > 0 else "Standard", icon_name)
            button.clicked.connect(lambda _=False, d=degrees: self.rotate_requested.emit(d))
            self.add(button)

        row2 = QHBoxLayout()
        flip = make_button("180°", "Standard")
        flip.clicked.connect(lambda: self.rotate_requested.emit(180))
        reset = make_button("Reset", "Standard", "refresh")
        reset.clicked.connect(self.reset_requested)
        row2.addWidget(flip)
        row2.addWidget(reset)
        self.add_layout(row2)

        self._selection_label = muted("Rotating the current selection")
        self.add(self._selection_label)

        self.add(section_label("Whole document"))
        # Stacked full-width: two side-by-side needed ~412 px, wider than the
        # 300 px rail, which forced the whole panel out of view.
        for text, degrees in (("Rotate all left", -90), ("Rotate all right", 90)):
            button = make_button(text, "Standard")
            button.clicked.connect(
                lambda _=False, d=degrees: self.rotate_all_requested.emit(d)
            )
            self.add(button)

    def set_selection_count(self, count: int, total: int) -> None:
        if count == 0:
            self._selection_label.setText(
                f"Nothing selected — whole-document actions apply to all {total} pages."
            )
        else:
            verb = "page" if count == 1 else "pages"
            self._selection_label.setText(f"Rotating {count} selected {verb}.")


# --------------------------------------------------------------------------- #
# Compress
# --------------------------------------------------------------------------- #

class CompressPanel(BasePanel):
    compress_requested = Signal(object)   # CompressionOptions

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Compress", "Shrink the file while keeping it readable.", parent)

        self.add(section_label("Preset"))
        self._preset_host = QWidget()
        self._preset_layout = QVBoxLayout(self._preset_host)
        self._preset_layout.setContentsMargins(0, 0, 0, 0)
        self._preset_layout.setSpacing(8)
        self.add(self._preset_host)

        self._rows: dict[str, PresetRow] = {}
        for key in ("lossless", "light", "recommended", "extreme"):
            preset = PRESETS[key]
            row = PresetRow(key, preset.label, preset.description)
            self._rows[key] = row
            self._preset_layout.addWidget(row)
        self._rows["recommended"].set_checked(True)

        self._detail = muted(estimate_label(PRESETS["recommended"]))
        self.add(self._detail)

        self.add(section_label("Fine tune"))

        self._quality = SliderRow("Image quality", 20, 95, PRESETS["recommended"].quality, "")
        self._width = SliderRow("Max image width", 600, 4000,
                                PRESETS["recommended"].max_width, " px")
        self._quality.changed.connect(lambda _: self._mark_custom())
        self._width.changed.connect(lambda _: self._mark_custom())
        self.add(self._quality)
        self.add(self._width)

        self._grayscale = QCheckBox("Grayscale images")
        self._grayscale.toggled.connect(lambda _: self._mark_custom())
        self.add(self._grayscale)

        # Short label on purpose: the old wording (44 chars) had a 552 px
        # minimum width and pushed the panel content out of the 300 px rail.
        self._rasterize = QCheckBox("Flatten pages")
        self._rasterize.toggled.connect(lambda _: self._mark_custom())
        self.add(self._rasterize)
        self.add(muted("Biggest saving, but text is no longer selectable."))

        self._strip = QCheckBox("Strip metadata")
        self.add(self._strip)

        self.add(section_label("Output"))
        self._output_label = muted("—")
        self.add(self._output_label)

        # "Compress and save as…" was 303 px with the themed font - wider
        # than the rail; the ellipsis still signals the save dialog.
        run = make_button("Compress and save…", "Primary", "compress")
        run.clicked.connect(self._emit)
        self.add(run)

        self._custom = False
        self._document = None

    # ------------------------------------------------------------- behaviour
    def choose_preset(self, key: str) -> None:
        if key not in PRESETS:
            return
        self._custom = False
        for name, row in self._rows.items():
            row.set_checked(name == key)
        preset = PRESETS[key]
        self._quality.set_value(preset.quality)
        self._width.set_value(preset.max_width)
        self._grayscale.setChecked(preset.grayscale)
        self._rasterize.setChecked(preset.rasterize)
        self._strip.setChecked(preset.strip_metadata)
        self._detail.setText(estimate_label(preset))
        self._sync_enabled()

    def _mark_custom(self) -> None:
        if self._custom:
            return
        self._custom = True
        for row in self._rows.values():
            row.set_checked(False)
        self._detail.setText(self._custom_text())

    def _custom_text(self) -> str:
        # Built straight from the controls: going through options() would
        # recurse, since options() uses this string as its description.
        if self._rasterize.isChecked():
            label = f"pages @ 110 DPI, JPEG q{max(30, min(85, self._quality.value() - 10))}"
        else:
            grey = ", grayscale" if self._grayscale.isChecked() else ""
            label = (
                f"images @ q{self._quality.value()}, "
                f"≤{self._width.value()}px{grey}"
            )
        return "Custom — " + label

    def current_preset_key(self) -> str:
        if self._custom:
            return "custom"
        for key, row in self._rows.items():
            if row.checked:
                return key
        return "recommended"

    def options(self) -> CompressionOptions:
        base_key = self.current_preset_key()
        base = PRESETS.get(base_key, PRESETS["recommended"])
        if base_key == "custom":
            return CompressionOptions(
                key="custom",
                label="Custom",
                description=self._custom_text(),
                rasterize=self._rasterize.isChecked(),
                recompress_images=not self._rasterize.isChecked(),
                quality=self._quality.value(),
                max_width=self._width.value(),
                grayscale=self._grayscale.isChecked(),
                compress_streams=True,
                prune_objects=True,
                strip_metadata=self._strip.isChecked(),
                page_quality=max(30, min(85, self._quality.value() - 10)),
                raster_dpi=110,
            )
        return base

    def _sync_enabled(self) -> None:
        custom_mode = self._custom
        self._quality.setEnabled(True)
        self._width.setEnabled(not self._rasterize.isChecked())
        self._grayscale.setEnabled(True)
        self._detail.setText(
            self._custom_text() if custom_mode else estimate_label(self.options())
        )

    def _emit(self) -> None:
        self.compress_requested.emit(self.options())

    def set_document(self, document) -> None:
        self._document = document

    def set_result(self, source_bytes: int, output_bytes: int, saved_percent: float) -> None:
        if output_bytes <= 0:
            self._output_label.setText("—")
            return
        self._output_label.setText(
            f"{_human(source_bytes)} → {_human(output_bytes)}\n"
            f"Saved {_human(source_bytes - output_bytes)} ({saved_percent:.1f}%)"
        )


# --------------------------------------------------------------------------- #
# Panel host
# --------------------------------------------------------------------------- #

class SidePanels(QScrollArea):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        # Safety net: content should always fit (the panels are width-audited
        # in tests/smoke_test.py), but if a future string or a large system
        # font ever overflows the rail, the user must be able to scroll to it
        # instead of silently losing the right-hand side of the panel.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFrameShape(QFrame.Shape.NoFrame)
        # 340 is the floor rather than 300: the Compress panel's fine-tune
        # rows need ~304 px, and at 300 they were clipped (the rail used to
        # have a hard 300-360 range with no way to see the overflow).
        self.setMinimumWidth(340)
        self.setMaximumWidth(380)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        from PySide6.QtWidgets import QStackedWidget

        self._stack = QStackedWidget()
        self.setWidget(self._stack)

        self.home = HomePanel()
        self.pages = PagesPanel()
        self.rotate = RotatePanel()
        self.compress = CompressPanel()
        for panel in (self.home, self.pages, self.rotate, self.compress):
            self._stack.addWidget(panel)

    def show_panel(self, key: str) -> None:
        order = {"home": 0, "pages": 1, "rotate": 2, "compress": 3}
        self._stack.setCurrentIndex(order.get(key, 0))
        # Note: no adjustSize() here - the scroll area (widgetResizable)
        # owns the geometry; forcing a sizeHint-sized geometry made the
        # current panel wider than the viewport.

    @property
    def current(self) -> BasePanel:
        return self._stack.currentWidget()


def _human(size: float) -> str:
    size = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"
