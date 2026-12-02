"""Scrollable, drag-and-drop page grid."""

from __future__ import annotations

import json
import math
from typing import Callable, Sequence

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QPoint,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QDrag, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from . import theme
from .page_card import CARD_H, CARD_W, PageCard

MIME_TYPE = "application/x-pdfstudio-pages"
GAP = 16
PAD = 20
PER_TICK = 6


class PageGrid(QWidget):
    """Flow layout of :class:`PageCard` with internal drag-reorder."""

    selection_changed = Signal(list)          # sorted positions
    move_requested = Signal(list, int)        # (positions, insert index)
    rotate_requested = Signal(int)
    delete_requested = Signal(int)
    activated = Signal(int, int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumWidth(CARD_W + PAD * 2)

        self._cards: list[PageCard] = []
        self._selected: set[int] = set()
        self._columns = 1
        self._indicator_index: int | None = None
        self._indicator_after = False

        self._press_index: int | None = None
        self._press_pos: QPoint | None = None
        self._dragging = False

        self._fetch_queue: list[int] = []
        self._fetch_timer = QTimer(self)
        self._fetch_timer.setInterval(0)
        self._fetch_timer.timeout.connect(self._fetch_tick)

        self._model: Callable[[], Sequence] | None = None
        self._thumbnail_fn: Callable[[int, int, float, float], object] | None = None

    # ------------------------------------------------------------- data hookup
    def bind(self, model, thumbnail_fn) -> None:
        self._model = model
        self._thumbnail_fn = thumbnail_fn

    @property
    def selected(self) -> set[int]:
        return set(self._selected)

    def selected_list(self) -> list[int]:
        return sorted(self._selected)

    def set_selection(self, positions: Sequence[int], emit: bool = True) -> None:
        count = len(self._cards)
        self._selected = {p for p in positions if 0 <= p < count}
        self._refresh_states()
        if emit:
            self.selection_changed.emit(self.selected_list())

    def select_all(self, emit: bool = True) -> None:
        self.set_selection(range(len(self._cards)), emit)

    def clear_selection(self, emit: bool = True) -> None:
        self.set_selection([], emit)

    def select_range(self, anchor: int, to: int, emit: bool = True) -> None:
        lo, hi = min(anchor, to), max(anchor, to)
        self.set_selection(range(lo, hi + 1), emit)

    # ------------------------------------------------------------- structural
    def sync(self, entries) -> None:
        """Rebuild cards to match *entries*, preserving selection where possible."""
        count = len(entries)
        old_count = len(self._cards)

        if count > old_count:
            for index in range(old_count, count):
                card = PageCard(index, self)
                card.rotate_requested.connect(self.rotate_requested)
                card.delete_requested.connect(self.delete_requested)
                card.activated.connect(self._on_card_activated)
                card.installEventFilter(self)
                self._cards.append(card)
        elif count < old_count:
            for card in self._cards[count:]:
                card.removeEventFilter(self)
                card.deleteLater()
            self._cards = self._cards[:count]

        self._selected = {p for p in self._selected if p < count}

        for index, card in enumerate(self._cards):
            entry = entries[index]
            rotation = getattr(entry, "rotation", 0)
            card.set_state(
                position=index,
                page_label=str(index + 1),
                rotation=rotation,
                selected=index in self._selected,
                thumbnail=None,
            )
            card.thumbnail = None
            card.show()

        self._relayout()
        self._queue_all()
        self.selection_changed.emit(self.selected_list())

    def refresh_labels(self) -> None:
        for index, card in enumerate(self._cards):
            if card.page_label != str(index + 1):
                card.page_label = str(index + 1)
                card.update()

    def _refresh_states(self) -> None:
        for index, card in enumerate(self._cards):
            selected = index in self._selected
            if card.selected != selected:
                card.selected = selected
                card.update()

    # ------------------------------------------------------------ layout
    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        available = max(self.width(), CARD_W + PAD * 2)
        columns = max(1, (available - PAD * 2 + GAP) // (CARD_W + GAP))
        self._columns = columns

        rows = math.ceil(len(self._cards) / columns) if self._cards else 0
        content_w = columns * CARD_W + (columns - 1) * GAP
        offset_x = max(PAD, (available - content_w) // 2)

        for index, card in enumerate(self._cards):
            row, col = divmod(index, columns)
            x = offset_x + col * (CARD_W + GAP)
            y = PAD + row * (CARD_H + GAP)
            card.move(x, y)
        height = PAD * 2 + rows * CARD_H + max(0, rows - 1) * GAP
        self.setFixedHeight(max(height, CARD_H + PAD * 2))
        self.update()

    # --------------------------------------------------------- thumbnails
    def _queue_all(self) -> None:
        self._fetch_queue = list(range(len(self._cards)))
        if self._fetch_queue and not self._fetch_timer.isActive():
            self._fetch_timer.start()

    def _fetch_tick(self) -> None:
        if not self._fetch_queue:
            self._fetch_timer.stop()
            return
        if self._thumbnail_fn is None:
            self._fetch_timer.stop()
            return

        budget = PER_TICK
        while self._fetch_queue and budget > 0:
            index = self._fetch_queue.pop(0)
            budget -= 1
            if not (0 <= index < len(self._cards)):
                continue
            model = self._model() if self._model else None
            if model is None or index >= len(model):
                # The document was closed or shrank while this card was still
                # queued; the card itself will be rebuilt by set_cards().
                continue
            entry = model[index]
            if entry is None:
                continue
            pixmap = self._thumbnail_fn(index, getattr(entry, "rotation", 0))
            if pixmap is not None:
                self._cards[index].thumbnail = pixmap
                self._cards[index].update()

        if not self._fetch_queue:
            self._fetch_timer.stop()

    def invalidate_thumbnails(self, positions: Sequence[int] | None = None) -> None:
        for index in (positions if positions is not None else range(len(self._cards))):
            if 0 <= index < len(self._cards):
                self._cards[index].thumbnail = None
                self._cards[index].update()
        self._queue_all()

    # ------------------------------------------------------------- clicks
    def _on_card_activated(self, position: int, modifiers: int) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        mod = Qt.KeyboardModifier(modifiers)
        ctrl = bool(mod & Qt.KeyboardModifier.ControlModifier) or bool(
            mod & Qt.KeyboardModifier.MetaModifier
        )
        shift = bool(mod & Qt.KeyboardModifier.ShiftModifier)

        if shift and self._cards:
            anchor = max(self._selected) if self._selected else position
            self.select_range(anchor, position)
        elif ctrl:
            chosen = set(self._selected)
            chosen.symmetric_difference_update({position})
            self.set_selection(sorted(chosen))
        else:
            if self._selected == {position}:
                self.activated.emit(position, modifiers)
                return
            self.set_selection([position])
        self.activated.emit(position, modifiers)

    def mousePressEvent(self, event):  # noqa: N802
        super().mousePressEvent(event)

    def eventFilter(self, obj, event):  # noqa: N802
        if isinstance(obj, PageCard):
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._press_index = obj.position
                    self._press_pos = event.globalPosition().toPoint()
                    self._dragging = False
            elif event.type() == QEvent.Type.MouseMove:
                if (
                    self._press_index is not None
                    and self._press_pos is not None
                    and not self._dragging
                    and (event.buttons() & Qt.MouseButton.LeftButton)
                ):
                    delta = event.globalPosition().toPoint() - self._press_pos
                    if (
                        abs(delta.x()) > QApplication.startDragDistance()
                        or abs(delta.y()) > QApplication.startDragDistance()
                    ):
                        self._start_drag(obj)
                        return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._press_index = None
                self._press_pos = None
        return super().eventFilter(obj, event)

    # -------------------------------------------------------------- drag & drop
    def _start_drag(self, card: PageCard) -> None:
        positions = self.selected_list()
        if card.position not in positions:
            positions = [card.position]
            self.set_selection(positions)

        self._dragging = True
        self._press_index = None
        self._press_pos = None

        mime = QMimeData()
        mime.setData(MIME_TYPE, json.dumps(positions).encode("utf-8"))
        mime.setText(
            f"{len(positions)} page{'s' if len(positions) != 1 else ''}"
        )

        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self._drag_preview(positions))
        drag.setHotSpot(QPoint(CARD_W // 2, CARD_H // 3))
        drag.exec(Qt.DropAction.MoveAction)
        self._dragging = False
        self._clear_indicator()

    def _drag_preview(self, positions: Sequence[int]) -> QPixmap:
        from PySide6.QtGui import QPixmap as QPM

        width = min(len(positions), 3) * 46 + 16
        pixmap = QPM(width, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)
        for i in range(min(len(positions), 3)):
            rect = QRect(8 + i * 46, 8, 42, 48)
            painter.setPen(QPen(QColor(p["accent"])))
            painter.setBrush(QColor(p["card"]))
            painter.drawRoundedRect(rect, 4, 4)
        painter.setPen(QPen(QColor(p["text"])))
        font = QFont()
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        if len(positions) > 1:
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter,
                             f"×{len(positions)}")
        painter.end()
        return pixmap

    def _insert_at(self, pos: QPoint) -> tuple[int, bool]:
        if not self._cards:
            return 0, False
        for index, card in enumerate(self._cards):
            rect = card.geometry()
            if rect.contains(pos):
                return index, pos.x() > rect.center().x()
        # past the last card -> append
        last = self._cards[-1].geometry()
        if pos.y() > last.bottom() or pos.x() > last.right():
            return len(self._cards) - 1, True
        return 0, False

    def _set_indicator(self, index: int | None, after: bool) -> None:
        if index == self._indicator_index and after == self._indicator_after:
            return
        previous = self._indicator_index
        self._indicator_index = index
        self._indicator_after = after
        if previous is not None and previous < len(self._cards):
            self._cards[previous].drop_target = False
            self._cards[previous].update()
        if index is not None and index < len(self._cards):
            self._cards[index].drop_target = True
            self._cards[index].update()
        self.update()

    def _clear_indicator(self) -> None:
        self._set_indicator(None, False)

    def dragEnterEvent(self, event):  # noqa: N802
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):  # noqa: N802
        if not event.mimeData().hasFormat(MIME_TYPE):
            event.ignore()
            return
        pos = event.position().toPoint()
        index, after = self._insert_at(pos)
        self._set_indicator(index, after)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):  # noqa: N802
        self._clear_indicator()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        if not event.mimeData().hasFormat(MIME_TYPE):
            event.ignore()
            return
        try:
            positions = json.loads(bytes(event.mimeData().data(MIME_TYPE)).decode("utf-8"))
        except Exception:
            positions = []
        index, after = self._insert_at(event.position().toPoint())
        self._clear_indicator()
        if positions:
            insert = index + (1 if after else 0)
            self.move_requested.emit(sorted(positions), insert)
        event.acceptProposedAction()

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        if self._indicator_index is None or self._indicator_index >= len(self._cards):
            return
        app = QApplication.instance()
        dark = getattr(app, "_pdfstudio_dark", False)
        p = theme.palette(dark)

        card = self._cards[self._indicator_index]
        rect = card.geometry()
        if self._indicator_after:
            x = rect.right() + GAP // 2
        else:
            x = rect.left() - GAP // 2

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(p["accent"]))
        pen.setWidthF(3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(x, rect.top() - 4, x, rect.bottom() + 4)
        painter.end()
