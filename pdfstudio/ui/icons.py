"""Consistent 1.5px-stroke inline SVG icon set.

Every icon is authored on a 24x24 grid and rendered to a QPixmap at 3x for
crispness.  Icons are recoloured by string substitution of ``{c}`` so the same
path data serves the light and dark palettes.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}

STROKE = 'stroke="{c}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"'


def _svg(body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'{STROKE}>{{c}}{body}</svg>'
    ).replace('fill="none"{c}', "{c}")


# --------------------------------------------------------------------------- #
# Path data (24x24)
# --------------------------------------------------------------------------- #

_PATHS: dict[str, str] = {
    # navigation -----------------------------------------------------------
    "home": '<path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-4V14h-5v6.5h-4A1.5 1.5 0 0 1 4 19z"/>',
    "pages": '<path d="M8 3.5h7.5L19 7v10.5a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 17V5A1.5 1.5 0 0 1 8 3.5z"/><path d="M15 3.7V7h3.4"/><path d="M4.5 7v13A1.5 1.5 0 0 0 6 21.5h9.5"/>',
    "rotate": '<path d="M20 11a8 8 0 1 0-2.4 5.7"/><path d="M20 5.5V11h-5.5"/>',
    "compress": '<path d="M12 3.5v7"/><path d="m8.8 7.3 3.2 3.2 3.2-3.2"/><path d="M12 20.5v-7"/><path d="m8.8 16.7 3.2-3.2 3.2 3.2"/><path d="M4 4.5h2.5M17.5 4.5H20M4 19.5h2.5M17.5 19.5H20"/>',
    "save": '<path d="M5.5 4.5h10L19 8v11.5a1 1 0 0 1-1 1H6.5a1 1 0 0 1-1-1z"/><path d="M8.5 4.5v5h7"/><path d="M8.5 20.5v-6h7v6"/>',
    "open": '<path d="M3.5 7.5A1.5 1.5 0 0 1 5 6h4l2 2.5h6.5A1.5 1.5 0 0 1 19 10v.5"/><path d="M3.5 7.5v10A1.5 1.5 0 0 0 5 19h12.6a1.5 1.5 0 0 0 1.4-1l1.5-6a1.2 1.2 0 0 0-1.2-1.5H6.4a1.5 1.5 0 0 0-1.4 1z"/>',
    # actions --------------------------------------------------------------
    "plus": '<path d="M12 5.5v13M5.5 12h13"/>',
    "minus": '<path d="M5.5 12h13"/>',
    "trash": '<path d="M4.5 6.5h15"/><path d="M9 6.5V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v1.5"/><path d="M6.5 6.5 7.3 19a1.5 1.5 0 0 0 1.5 1.4h6.4a1.5 1.5 0 0 0 1.5-1.4l.8-12.5"/><path d="M10.5 10v6M13.5 10v6"/>',
    "duplicate": '<rect x="8.5" y="8.5" width="11" height="11" rx="1.6"/><path d="M15.5 5.5v-.6A1.4 1.4 0 0 0 14.1 3.5H5.4A1.4 1.4 0 0 0 4 4.9v8.7a1.4 1.4 0 0 0 1.4 1.4h.6"/>',
    "undo": '<path d="M4 9.5h9.5a5.5 5.5 0 0 1 0 11H9"/><path d="M7.5 5.5 3.5 9.5l4 4"/>',
    "redo": '<path d="M20 9.5h-9.5a5.5 5.5 0 0 0 0 11H15"/><path d="m16.5 5.5 4 4-4 4"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "chevron_down": '<path d="m6.5 9.5 5.5 5.5 5.5-5.5"/>',
    "chevron_right": '<path d="m9.5 6.5 5.5 5.5-5.5 5.5"/>',
    "chevron_left": '<path d="m14.5 6.5-5.5 5.5 5.5 5.5"/>',
    "drag": '<circle cx="9" cy="6.5" r="1.3" fill="{c}" stroke="none"/><circle cx="15" cy="6.5" r="1.3" fill="{c}" stroke="none"/><circle cx="9" cy="12" r="1.3" fill="{c}" stroke="none"/><circle cx="15" cy="12" r="1.3" fill="{c}" stroke="none"/><circle cx="9" cy="17.5" r="1.3" fill="{c}" stroke="none"/><circle cx="15" cy="17.5" r="1.3" fill="{c}" stroke="none"/>',
    "select_all": '<rect x="4.5" y="4.5" width="15" height="15" rx="2.2"/><path d="m8.2 12.2 2.6 2.6 5-5.4"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5"/><circle cx="12" cy="8" r="0.9" fill="{c}" stroke="none"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/>',
    "moon": '<path d="M20 14.2A8.2 8.2 0 0 1 9.8 4 8.5 8.5 0 1 0 20 14.2z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 14.5a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1v.2a2 2 0 0 1-4 0v-.1a1.6 1.6 0 0 0-2.8-1.1l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0-1.1-2.7H3.5a2 2 0 0 1 0-4h.1a1.6 1.6 0 0 0 1.1-2.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 2.7-1.1V3.5a2 2 0 0 1 4 0v.1a1.6 1.6 0 0 0 2.7 1.1l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7h.2a2 2 0 0 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/>',
    "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M12 3.5v2.2M12 18.3v2.2M3.5 12h2.2M18.3 12h2.2M6 6l1.6 1.6M16.4 16.4 18 18M18 6l-1.6 1.6M7.6 16.4 6 18"/>',
    "file": '<path d="M13.5 3.5H7A1.5 1.5 0 0 0 5.5 5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8.5z"/><path d="M13.5 3.5v5h5"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.4"/><rect x="13" y="4" width="7" height="7" rx="1.4"/><rect x="4" y="13" width="7" height="7" rx="1.4"/><rect x="13" y="13" width="7" height="7" rx="1.4"/>',
    "arrow_up": '<path d="M12 19V5.5"/><path d="m6 11.5 6-6 6 6"/>',
    "arrow_down": '<path d="M12 5v13.5"/><path d="m6 12.5 6 6 6-6"/>',
    "arrow_left": '<path d="M19 12H5.5"/><path d="M11.5 6 5.5 12l6 6"/>',
    "arrow_right": '<path d="M5 12h13.5"/><path d="M12.5 6 18.5 12l-6 6"/>',
    "refresh": '<path d="M20 5.5v5h-5"/><path d="M19.6 10.5A8 8 0 1 0 20 14"/>',
    "image": '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m4.6 17 4.4-4.4 3.2 3.2 2.8-2.8 4.4 4.4"/>',
    "shield": '<path d="M12 3.5 5 6v5.5c0 4 3 7.4 7 8.9 4-1.5 7-4.9 7-8.9V6z"/><path d="m9 12 2.2 2.2L15.2 10"/>',
    "warning": '<path d="M10.6 4.3 3.4 17a1.6 1.6 0 0 0 1.4 2.4h14.4a1.6 1.6 0 0 0 1.4-2.4L13.4 4.3a1.6 1.6 0 0 0-2.8 0z"/><path d="M12 9.5v4"/><circle cx="12" cy="16.4" r="0.9" fill="{c}" stroke="none"/>',
}


def svg_for(name: str, color: str = "#1A1A1A") -> str:
    body = _PATHS[name]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'width="24" height="24" fill="none" stroke-width="1.5" '
        f'stroke="{color}" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    ).replace("{c}", color)


def pixmap(name: str, color: str = "#1A1A1A", size: int = 20, scale: int = 3) -> QPixmap:
    """Render (or fetch) a crisp square pixmap of *size* logical pixels."""
    key = (name, color, size, scale)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg_for(name, color).encode("utf-8")))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(float(scale))
    _ICON_CACHE[key] = pm
    return pm


def icon(name: str, color: str = "#1A1A1A", size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))


def colored(name: str, base: str, size: int = 20) -> QIcon:
    """Convenience: tint an icon with an arbitrary hex colour."""
    return icon(name, base, size)
