"""Document model for PDF Studio 11.

The model is deliberately *non-destructive*: a document is an ordered list of
:class:`PageEntry` records pointing at pages of the untouched source file,
each carrying its own accumulated rotation.  Nothing is written to disk until
the user exports, so reordering, rotating, duplicating and deleting are all
instant and fully undoable.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, replace as _replace
from typing import Callable, Iterable, Sequence

from PySide6.QtGui import QImage, Qt as _Qt  # noqa: F401  (re-exported Qt for callers)
from pypdf import PdfReader, PdfWriter

import pypdfium2 as pdfium

from .compressor import (
    CompressionOptions,
    CompressionReport,
    PRESETS,
    save_document,
)

__all__ = ["PageEntry", "PdfDocument", "PdfOpenError", "SaveResult"]

ProgressFn = Callable[[str, int, int], None]

_BITMAP_FORMATS = {
    "BGRA": QImage.Format.Format_ARGB32,
    "ARGB": QImage.Format.Format_ARGB32,
    "BGRx": QImage.Format.Format_RGB32,
    "RGBA": QImage.Format.Format_RGBA8888,
    "RGB": QImage.Format.Format_RGB888,
    "BGR": QImage.Format.Format_BGR888,
    "Gray": QImage.Format.Format_Grayscale8,
    "L": QImage.Format.Format_Grayscale8,
}

_HISTORY_LIMIT = 80
_THUMB_CACHE_LIMIT = 768


class PdfOpenError(Exception):
    """Raised when a PDF cannot be opened or read."""


@dataclass
class PageEntry:
    """One page of the output document."""

    source_index: int
    rotation: int = 0

    @property
    def normalized(self) -> int:
        return self.rotation % 360

    def copy(self) -> "PageEntry":
        return PageEntry(self.source_index, self.rotation)


@dataclass(frozen=True)
class SaveResult:
    path: str
    report: CompressionReport


def _bitmap_to_qimage(bitmap) -> QImage:
    fmt = _BITMAP_FORMATS.get(bitmap.mode)
    if fmt is None:
        raise ValueError(f"unsupported bitmap mode {bitmap.mode!r}")
    data = bytes(bitmap.buffer)
    image = QImage(data, bitmap.width, bitmap.height, bitmap.stride, fmt)
    if image.isNull():
        raise ValueError("failed to wrap pdfium bitmap")
    return image.copy()


class PdfDocument:
    """An open, editable PDF."""

    # ------------------------------------------------------------------ init

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        if not os.path.isfile(self.path):
            raise PdfOpenError(f"File not found: {path}")

        try:
            self.reader = PdfReader(self.path)
        except Exception as exc:
            raise PdfOpenError(f"Could not read the PDF: {exc}") from exc

        if self.reader.is_encrypted:
            try:
                if self.reader.decrypt("") == 0:
                    raise PdfOpenError("This PDF is password protected.")
            except PdfOpenError:
                raise
            except Exception as exc:
                raise PdfOpenError("This PDF is password protected.") from exc

        try:
            self._fb = pdfium.PdfDocument(self.path)
        except Exception:
            self._fb = None

        try:
            count = len(self.reader.pages)
        except Exception as exc:
            raise PdfOpenError(f"Could not enumerate pages: {exc}") from exc
        if count == 0:
            raise PdfOpenError("This PDF contains no pages.")

        self.entries: list[PageEntry] = [PageEntry(i) for i in range(count)]
        self.source_size = os.path.getsize(self.path)

        self._render_lock = threading.RLock()
        self._thumb_cache: dict[tuple, QImage] = {}
        self._undo: list[list[PageEntry]] = []
        self._redo: list[list[PageEntry]] = []
        self._saved_state: list[PageEntry] = [e.copy() for e in self.entries]

    # ------------------------------------------------------------ properties

    @property
    def title(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def file_name(self) -> str:
        return os.path.basename(self.path)

    @property
    def page_count(self) -> int:
        return len(self.entries)

    @property
    def source_page_count(self) -> int:
        return len(self.reader.pages)

    @property
    def is_modified(self) -> bool:
        return [(e.source_index, e.rotation) for e in self.entries] != [
            (e.source_index, e.rotation) for e in self._saved_state
        ]

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def mark_saved(self) -> None:
        self._saved_state = [e.copy() for e in self.entries]

    # --------------------------------------------------------------- history

    def _push_history(self) -> None:
        self._undo.append([e.copy() for e in self.entries])
        if len(self._undo) > _HISTORY_LIMIT:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append([e.copy() for e in self.entries])
        self.entries = self._undo.pop()
        self._invalidate_thumbs_for_order_change()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append([e.copy() for e in self.entries])
        self.entries = self._redo.pop()
        self._invalidate_thumbs_for_order_change()
        return True

    # ------------------------------------------------------------ operations

    @staticmethod
    def _normalise(indices: Iterable[int], count: int) -> list[int]:
        return sorted({i for i in indices if 0 <= i < count})

    def rotate(self, indices: Iterable[int], degrees: int) -> int:
        """Rotate the given positions by *degrees*. Returns how many changed."""
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return 0
        self._push_history()
        for i in targets:
            self.entries[i].rotation = (self.entries[i].rotation + degrees) % 360
        self._invalidate(targets)
        return len(targets)

    def set_rotation(self, indices: Iterable[int], degrees: int) -> int:
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return 0
        self._push_history()
        for i in targets:
            self.entries[i].rotation = degrees % 360
        self._invalidate(targets)
        return len(targets)

    def rotate_all(self, degrees: int) -> int:
        return self.rotate(range(self.page_count), degrees)

    def delete(self, indices: Iterable[int]) -> int:
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return 0
        if len(targets) >= self.page_count:
            raise ValueError("A document must keep at least one page.")
        self._push_history()
        drop = set(targets)
        self.entries = [e for i, e in enumerate(self.entries) if i not in drop]
        self._invalidate_thumbs_for_order_change()
        return len(targets)

    def duplicate(self, indices: Iterable[int]) -> list[int]:
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return []
        self._push_history()
        clones: list[PageEntry] = [self.entries[i].copy() for i in targets]
        insert_at = max(targets) + 1
        for offset, clone in enumerate(clones):
            self.entries.insert(insert_at + offset, clone)
        self._invalidate_thumbs_for_order_change()
        return list(range(insert_at, insert_at + len(clones)))

    def move(self, indices: Iterable[int], insert_at: int) -> list[int]:
        """Move *indices* so the block starts at *insert_at* in ``rest``.

        Returns the new positions of the moved block (empty when nothing
        actually changed).
        """
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return []
        block = [self.entries[i] for i in targets]
        chosen = set(targets)
        rest = [e for i, e in enumerate(self.entries) if i not in chosen]

        # Translate a position in the original list into one in ``rest``.
        position = sum(1 for i in range(min(insert_at, self.page_count)) if i not in chosen)
        position = max(0, min(position, len(rest)))
        result = rest[:position] + block + rest[position:]
        if result == self.entries:
            return []
        self._push_history()
        self.entries = result
        self._invalidate_thumbs_for_order_change()
        return list(range(position, position + len(block)))

    def move_to(self, indices: Iterable[int], position: int) -> list[int]:
        """Move *indices* so the block begins at 1-based *position*."""
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return []
        block = [self.entries[i] for i in targets]
        chosen = set(targets)
        rest = [e for i, e in enumerate(self.entries) if i not in chosen]
        at = max(0, min(int(position) - 1, len(rest)))
        result = rest[:at] + block + rest[at:]
        if result == self.entries:
            return []
        self._push_history()
        self.entries = result
        self._invalidate_thumbs_for_order_change()
        return list(range(at, at + len(block)))

    def move_to_front(self, indices: Iterable[int]) -> list[int]:
        return self._shift(indices, "front")

    def move_to_back(self, indices: Iterable[int]) -> list[int]:
        return self._shift(indices, "back")

    def move_up(self, indices: Iterable[int], steps: int = 1) -> list[int]:
        return self._nudge(indices, -abs(steps))

    def move_down(self, indices: Iterable[int], steps: int = 1) -> list[int]:
        return self._nudge(indices, abs(steps))

    def _shift(self, indices: Iterable[int], where: str) -> list[int]:
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return []
        block = [self.entries[i] for i in targets]
        rest = [e for i, e in enumerate(self.entries) if i not in set(targets)]
        at = 0 if where == "front" else len(rest)
        result = rest[:at] + block + rest[at:]
        if result == self.entries:
            return []
        self._push_history()
        self.entries = result
        self._invalidate_thumbs_for_order_change()
        return list(range(at, at + len(block)))

    def _nudge(self, indices: Iterable[int], delta: int) -> list[int]:
        targets = self._normalise(indices, self.page_count)
        if not targets:
            return []
        first = targets[0]
        new_first = max(0, min(first + delta, self.page_count - len(targets)))
        if new_first == first:
            return []
        return self.move(targets, new_first + (1 if delta > 0 else 0))

    def select_all(self) -> list[int]:
        return list(range(self.page_count))

    # ----------------------------------------------------------- thumbnails

    def thumbnail(self, source_index: int, rotation: int, box_w: float,
                  box_h: float) -> QImage:
        """Render (or fetch from cache) a page thumbnail fitted to the box."""
        key = (source_index, rotation % 360, int(box_w), int(box_h))
        cached = self._thumb_cache.get(key)
        if cached is not None:
            return cached

        if self._fb is None:
            return QImage()

        with self._render_lock:
            frame = self._fb[source_index]
            page_w, page_h = frame.get_size()  # already includes /Rotate
            if rotation % 180 == 90:
                avail_w, avail_h = page_h, page_w
            else:
                avail_w, avail_h = page_w, page_h

            fit = min(box_w / max(avail_w, 1.0), box_h / max(avail_h, 1.0))
            scale = max(0.02, min(fit * 2.0, 6.0))  # 2x oversample for crispness
            bitmap = frame.render(scale=scale, rotation=rotation % 360)
            image = _bitmap_to_qimage(bitmap)

        if len(self._thumb_cache) >= _THUMB_CACHE_LIMIT:
            self._thumb_cache.clear()
        self._thumb_cache[key] = image
        return image

    def _invalidate(self, indices: Sequence[int]) -> None:
        for i in indices:
            entry = self.entries[i] if i < len(self.entries) else None
            if entry is None:
                continue
            for key in list(self._thumb_cache):
                if key[0] == entry.source_index:
                    self._thumb_cache.pop(key, None)

    def _invalidate_thumbs_for_order_change(self) -> None:
        # Order changes do not alter pixel data, only positions; nothing to do.
        return None

    # ----------------------------------------------------------------- save

    def save(self, dest: str, options: CompressionOptions | None = None,
             progress: ProgressFn | None = None,
             should_cancel: Callable[[], bool] | None = None) -> SaveResult:
        """Write the document to *dest* using *options*.

        ``should_cancel`` is polled between pages/streams; when it returns
        True the export aborts by raising the compressor's cancellation
        exception (nothing is written to *dest* in that case).
        """
        opts = options or PRESETS["recommended"]
        dest = os.path.abspath(dest)
        parent = os.path.dirname(dest)
        if parent:
            os.makedirs(parent, exist_ok=True)

        report = save_document(
            self.reader,
            self._fb,
            [e.copy() for e in self.entries],
            opts,
            dest,
            progress=progress,
            source_bytes=self.source_size,
            should_cancel=should_cancel,
        )
        self.mark_saved()
        return SaveResult(dest, report)

    def close(self) -> None:
        self._thumb_cache.clear()
        try:
            if self._fb is not None:
                self._fb.close()
        except Exception:
            pass
        self._fb = None
        self.reader = None
