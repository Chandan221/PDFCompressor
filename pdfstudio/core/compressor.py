"""Compression engines for PDF Studio 11.

Two complementary strategies are implemented:

``rasterize``
    Re-render every page to a JPEG and rebuild the document as image-only
    pages.  Guaranteed large savings on *any* input, at the cost of selectable
    text.  Used by the *Extreme* preset.

``image`` (default)
    Keep vector text and page structure intact, but re-encode every embedded
    raster image at a lower JPEG quality / smaller pixel budget, recompress
    content streams with Flate, prune orphaned objects and optionally drop
    document metadata.  This is what real-world PDF compressors do.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from typing import Callable, Sequence

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

ProgressFn = Callable[[str, int, int], None]

#: Target modes PIL's PDF encoder maps to ``DCTDecode`` (JPEG).
_JPEG_MODES = ("RGB", "L", "CMYK")


# --------------------------------------------------------------------------- #
# Options
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CompressionOptions:
    key: str = "recommended"
    label: str = "Recommended"
    description: str = "Balanced size and quality."
    #: Rebuild each page as a single full-bleed JPEG.
    rasterize: bool = False
    #: Re-encode embedded images as JPEG.
    recompress_images: bool = True
    #: JPEG quality for re-encoded images (2-100).
    quality: int = 72
    #: Longest-edge budget, in pixels, for embedded images.
    max_width: int = 1800
    #: Convert images to grayscale.
    grayscale: bool = False
    #: Re-Flate-compress content streams.
    compress_streams: bool = True
    #: Drop orphaned / duplicate objects.
    prune_objects: bool = True
    #: Remove /Info, XMP and other document metadata.
    strip_metadata: bool = False
    #: JPEG quality used when rasterizing pages.
    page_quality: int = 60
    #: DPI used when rasterizing pages.
    raster_dpi: int = 110


PRESETS: dict[str, CompressionOptions] = {
    "lossless": CompressionOptions(
        key="lossless",
        label="Lossless",
        description="No quality change — only structure and stream optimisation.",
        rasterize=False,
        recompress_images=False,
        quality=100,
        max_width=0,
        grayscale=False,
        compress_streams=True,
        prune_objects=True,
        strip_metadata=False,
    ),
    "light": CompressionOptions(
        key="light",
        label="Light",
        description="Barely visible change, modest savings.",
        rasterize=False,
        recompress_images=True,
        quality=88,
        max_width=2600,
        grayscale=False,
        compress_streams=True,
        prune_objects=True,
        strip_metadata=False,
    ),
    "recommended": CompressionOptions(
        key="recommended",
        label="Recommended",
        description="The best balance of size and readability.",
        rasterize=False,
        recompress_images=True,
        quality=72,
        max_width=1800,
        grayscale=False,
        compress_streams=True,
        prune_objects=True,
        strip_metadata=False,
    ),
    "extreme": CompressionOptions(
        key="extreme",
        label="Extreme",
        description="Smallest possible file — pages become images.",
        rasterize=True,
        recompress_images=False,
        quality=45,
        max_width=1200,
        grayscale=False,
        compress_streams=True,
        prune_objects=True,
        strip_metadata=True,
        page_quality=48,
        raster_dpi=100,
    ),
}


@dataclass
class CompressionReport:
    """Outcome of a compression run, for display in the UI."""

    source_bytes: int = 0
    output_bytes: int = 0
    pages: int = 0
    images_reencoded: int = 0
    images_skipped: int = 0
    elapsed: float = 0.0
    mode: str = "image"
    errors: list[str] = field(default_factory=list)

    @property
    def saved_bytes(self) -> int:
        return max(0, self.source_bytes - self.output_bytes)

    @property
    def saved_percent(self) -> float:
        if self.source_bytes <= 0:
            return 0.0
        return self.saved_bytes / self.source_bytes * 100.0


# --------------------------------------------------------------------------- #
# Image re-encoding
# --------------------------------------------------------------------------- #

def _prepare_for_jpeg(pil):
    """Coerce a decoded image into a mode PIL's PDF writer encodes as JPEG."""
    from PIL import Image  # noqa: F401  (import guard)

    mode = pil.mode
    if mode in ("RGBA", "LA", "PA"):
        alpha = pil.getchannel("A")
        lo, _hi = alpha.getextrema()
        if lo < 255:
            return None, "transparency"
        return (pil.convert("L") if mode == "LA" else pil.convert("RGB")), None
    if mode == "P":
        pil = pil.convert("RGBA" if "transparency" in pil.info else "RGB")
        return _prepare_for_jpeg(pil)[0], None
    if mode == "1":
        return pil.convert("L"), None
    if mode in _JPEG_MODES:
        return pil, None
    try:
        return pil.convert("RGB"), None
    except Exception:
        return None, "unsupported-mode"


def _recompress_images(writer: PdfWriter, opts: CompressionOptions,
                       report: CompressionReport, progress: ProgressFn | None,
                       check: Callable[[], None] | None = None) -> None:
    from PIL import Image

    total_pages = len(writer.pages)
    seen: set[int] = set()

    for index, page in enumerate(writer.pages):
        if progress:
            progress("Re-encoding images", index, total_pages)
        if check:
            check()
        try:
            images = list(page.images)
        except Exception as exc:  # malformed resources must not abort the run
            report.errors.append(f"page {index + 1}: {exc}")
            continue

        for img in images:
            if img.is_inline or img.indirect_reference is None:
                report.images_skipped += 1
                continue
            key = img.indirect_reference.idnum
            if key in seen:
                continue
            seen.add(key)

            try:
                pil = img.image
            except Exception:
                report.images_skipped += 1
                continue
            if pil is None:
                report.images_skipped += 1
                continue

            prepared, reason = _prepare_for_jpeg(pil)
            if prepared is None:
                report.images_skipped += 1
                continue

            width, height = prepared.size
            if opts.max_width and max(width, height) > opts.max_width:
                scale = opts.max_width / max(width, height)
                new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                prepared = prepared.resize(new_size, Image.Resampling.LANCZOS)

            if opts.grayscale and prepared.mode != "L":
                prepared = prepared.convert("L")

            try:
                old_len = len(img.data)
            except Exception:
                old_len = 0

            try:
                probe = io.BytesIO()
                prepared.save(probe, "JPEG", quality=opts.quality, optimize=True)
                if old_len and probe.getbuffer().nbytes >= old_len:
                    report.images_skipped += 1
                    continue
                img.replace(prepared, quality=opts.quality, optimize=True)
                report.images_reencoded += 1
            except Exception:
                report.images_skipped += 1

    if progress:
        progress("Re-encoding images", total_pages, total_pages)


# --------------------------------------------------------------------------- #
# Page rasterisation
# --------------------------------------------------------------------------- #

def _rasterize(writer: PdfWriter, fb, entries, opts: CompressionOptions,
               report: CompressionReport, progress: ProgressFn | None,
               check: Callable[[], None] | None = None) -> None:
    from PIL import Image

    total = len(entries)
    dpi_scale = opts.raster_dpi / 72.0

    for index, entry in enumerate(entries):
        if progress:
            progress("Rasterising pages", index, total)
        if check:
            check()
        with fb_lock(fb):
            frame = fb[entry.source_index]
            bitmap = frame.render(scale=dpi_scale, rotation=entry.rotation % 360)
            payload = bytes(bitmap.buffer)
            width, height = bitmap.width, bitmap.height
            stride = bitmap.stride
            mode = bitmap.mode

        fmt = {
            "RGB": "RGB", "RGBA": "RGBA", "BGR": "RGB",
            "BGRA": "RGBA", "BGRx": "RGB", "Gray": "L",
        }.get(mode, "RGB")
        if fmt == "RGB" and mode in ("BGR", "BGRx"):
            # BGR(A) byte order -> swap into RGB for Pillow
            img = Image.frombytes("RGB", (width, height), payload, "raw", "BGR", stride, 1)
        elif fmt == "RGBA" and mode == "BGRA":
            img = Image.frombytes("RGBA", (width, height), payload, "raw", "BGRA", stride, 1)
        else:
            img = Image.frombytes(fmt, (width, height), payload, "raw", fmt, stride, 1)

        if opts.grayscale and img.mode != "L":
            img = img.convert("L")
        elif img.mode not in ("RGB", "L", "CMYK"):
            img = img.convert("RGB")

        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=opts.page_quality, optimize=True, progressive=True)
        jpeg = buf.getvalue()

        page_width = 612.0
        page_height = 792.0
        with fb_lock(fb):
            page_width, page_height = fb[entry.source_index].get_size()
        if entry.rotation % 180 == 90:
            page_width, page_height = page_height, page_width

        _add_image_page(writer, jpeg, width, height, page_width, page_height)

    if progress:
        progress("Rasterising pages", total, total)


class _FbLock:
    """Serialise access to the shared pypdfium2 document."""

    _locks: dict[int, object] = {}

    def __call__(self, fb):
        import threading

        key = id(fb)
        lock = self._locks.get(key)
        if lock is None:
            lock = threading.RLock()
            self._locks[key] = lock
        return lock


fb_lock = _FbLock()


def _add_image_page(writer: PdfWriter, jpeg: bytes, img_w: int, img_h: int,
                    page_w: float, page_h: float) -> None:
    page = writer.add_blank_page(page_w, page_h)

    image_stream = DecodedStreamObject()
    image_stream.set_data(jpeg)
    image_stream.update({
        NameObject("/Type"): NameObject("/XObject"),
        NameObject("/Subtype"): NameObject("/Image"),
        NameObject("/Width"): NumberObject(img_w),
        NameObject("/Height"): NumberObject(img_h),
        NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
        NameObject("/BitsPerComponent"): NumberObject(8),
        NameObject("/Filter"): NameObject("/DCTDecode"),
    })
    image_ref = writer._add_object(image_stream)

    content = DecodedStreamObject()
    content.set_data(f"q {page_w:.2f} 0 0 {page_h:.2f} 0 0 cm /Im0 Do Q".encode("ascii"))
    content_ref = writer._add_object(content)

    page[NameObject("/Contents")] = content_ref
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): image_ref}),
    })


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

class _Cancelled(Exception):
    """Raised internally when the user aborts an export.

    The message is deliberately the exact word ``Cancelled``: the UI decides
    whether a failure is a quiet cancellation or a real error by comparing
    the message, so it must never be an arbitrary string.
    """

    def __init__(self) -> None:
        super().__init__("Cancelled")


def save_document(reader: PdfReader, fb, entries, opts: CompressionOptions,
                  dest: str, progress: ProgressFn | None = None,
                  source_bytes: int = 0,
                  should_cancel: Callable[[], bool] | None = None) -> CompressionReport:
    """Apply *entries* + *opts* and write the result to *dest*."""

    def check() -> None:
        if should_cancel is not None and should_cancel():
            raise _Cancelled()

    started = time.perf_counter()
    report = CompressionReport(mode="raster" if opts.rasterize else "image")

    if opts.rasterize:
        writer = PdfWriter()
        _rasterize(writer, fb, entries, opts, report, progress, check)
    else:
        writer = PdfWriter()
        total = len(entries)
        for index, entry in enumerate(entries):
            if progress:
                progress("Building document", index, total)
            check()
            new_page = writer.add_page(reader.pages[entry.source_index])
            if entry.rotation % 360:
                new_page.rotate(entry.rotation)
            report.pages += 1
        if progress:
            progress("Building document", total, total)

        if opts.recompress_images:
            _recompress_images(writer, opts, report, progress, check)

        if opts.compress_streams:
            if progress:
                progress("Compressing streams", 0, 1)
            for page in writer.pages:
                check()
                try:
                    page.compress_content_streams()
                except Exception:
                    pass

        if opts.prune_objects:
            try:
                writer.compress_identical_objects()
            except Exception as exc:
                report.errors.append(f"prune: {exc}")

    check()

    if opts.strip_metadata:
        try:
            writer.metadata = None
        except Exception:
            pass

    with open(dest, "wb") as handle:
        writer.write(handle)
    writer.close()

    if not report.pages:
        report.pages = len(entries)

    import os

    report.output_bytes = os.path.getsize(dest)
    report.source_bytes = source_bytes
    report.elapsed = time.perf_counter() - started
    if progress:
        progress("Done", 1, 1)
    return report

def estimate_label(opts: CompressionOptions) -> str:
    if opts.rasterize:
        return f"pages @ {opts.raster_dpi} DPI, JPEG q{opts.page_quality}"
    if not opts.recompress_images:
        return "structural optimisation only"
    grey = ", grayscale" if opts.grayscale else ""
    return f"images @ q{opts.quality}, ≤{opts.max_width}px{grey}"
