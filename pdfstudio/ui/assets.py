"""Runtime-generated raster assets.

Fluent QSS references glyph images through ``url(...)``.  Rather than shipping
loose PNGs (fragile under PyInstaller), the few glyphs we need are drawn here
once at start-up into a cache folder and handed to the stylesheet as absolute
``file:///`` URLs.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QByteArray, QDir, Qt
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer

_CACHE_DIR: str | None = None


def _cache_dir() -> str:
    global _CACHE_DIR
    if _CACHE_DIR is None:
        base = os.environ.get("TEMP") or os.environ.get("TMP") or QDir.tempPath()
        _CACHE_DIR = os.path.join(base, "pdfstudio11_assets")
        os.makedirs(_CACHE_DIR, exist_ok=True)
    return _CACHE_DIR


def _write_svg(name: str, svg: str, px: int = 48) -> str:
    path = os.path.join(_cache_dir(), f"{name}_{px}.png")
    if os.path.exists(path):
        return path
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    img.save(path, "PNG")
    return path


def _url(path: str) -> str:
    return path.replace("\\", "/")


def install_assets() -> dict[str, str]:
    """Create the glyph assets and return their ``file:///`` URLs."""
    check = _write_svg(
        "check",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16" '
        'fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="m3.5 8.3 3 3 6-6.6"/></svg>',
        32,
    )
    chevron = _write_svg(
        "chevron",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16" '
        'fill="none" stroke="#5E5E5E" stroke-width="1.6" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="m4 6.2 4 4 4-4"/></svg>',
        32,
    )
    dark_check = _write_svg(
        "check_dark",
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16" '
        'fill="none" stroke="#000000" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="m3.5 8.3 3 3 6-6.6"/></svg>',
        32,
    )
    return {
        "check": _url(check),
        "chevron": _url(chevron),
        "check_dark": _url(dark_check),
    }


def chevron_pixmap(color: str = "#5E5E5E", size: int = 12) -> QPixmap:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="16" height="16" '
        f'fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
        'stroke-linejoin="round"><path d="m4 6.2 4 4 4-4"/></svg>'
    )
    px = size * 3
    img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    r.render(p)
    p.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(3.0)
    return pm
