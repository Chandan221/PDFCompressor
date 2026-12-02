"""Generate ``assets/app.ico`` — the Fluent-style icon used by the executable.

The icon is drawn from scratch with Pillow (no binary assets are checked in)
so it can be regenerated at any time::

    python build/make_icon.py

Design: a rounded accent-blue tile, a white document with a folded corner and
a red "PDF" banner — recognisable down to 16 px.
"""

from __future__ import annotations

import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

# Sizes emitted into the .ico container (PNG-encoded entries: Vista and later).
SIZES = (16, 24, 32, 48, 64, 128, 256)

#: Supersampling factor used while drawing, before the LANCZOS downscale.
SS = 4
MASTER = 256 * SS

ACCENT_TOP = (30, 139, 231)      # tile, top-left
ACCENT_BOTTOM = (0, 80, 178)     # tile, bottom-right
PAGE_WHITE = (255, 255, 255)
FOLD_FILL = (211, 216, 222)      # back of the folded corner
CREASE = (170, 178, 187)
BANNER_RED = (209, 52, 56)       # Fluent red
TEXT_WHITE = (255, 255, 255)

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\segoeuib.ttf",   # Segoe UI Bold
    r"C:\Windows\Fonts\arialbd.ttf",    # Arial Bold
    r"C:\Windows\Fonts\tahomabd.ttf",   # Tahoma Bold
)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _gradient(size: int) -> Image.Image:
    """Diagonal accent gradient (2x2 control image upscaled = bilinear)."""
    mid = tuple((a + b) // 2 for a, b in zip(ACCENT_TOP, ACCENT_BOTTOM))
    control = Image.new("RGB", (2, 2))
    control.putpixel((0, 0), ACCENT_TOP)
    control.putpixel((1, 0), mid)
    control.putpixel((0, 1), mid)
    control.putpixel((1, 1), ACCENT_BOTTOM)
    return control.resize((size, size), Image.Resampling.BICUBIC)


def _rounded_mask(box: tuple[int, int, int, int], radius: int) -> Image.Image:
    mask = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    return mask


def _poly_mask(points: list[tuple[int, int]]) -> Image.Image:
    mask = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask


def draw_master() -> Image.Image:
    """Render the 1024x1024 master artwork."""
    s = SS  # shorthand: 256-scale coordinate -> master coordinate
    canvas = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    gradient = _gradient(MASTER)

    # 1. accent tile -------------------------------------------------------
    tile_box = (10 * s, 10 * s, 246 * s, 246 * s)
    canvas.paste(gradient, (0, 0), _rounded_mask(tile_box, 54 * s))

    # 2. white document ----------------------------------------------------
    page_box = (76 * s, 48 * s, 180 * s, 200 * s)
    page = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    ImageDraw.Draw(page).rounded_rectangle(page_box, radius=10 * s, fill=PAGE_WHITE)
    canvas.alpha_composite(page)

    # 3. cut the top-right corner away (shows the tile again) --------------
    cut = [(150 * s, 48 * s), (180 * s, 48 * s), (180 * s, 78 * s)]
    canvas.paste(gradient, (0, 0), _poly_mask(cut))

    # 4. the folded flap + its crease --------------------------------------
    flap = [(150 * s, 48 * s), (180 * s, 78 * s), (150 * s, 78 * s)]
    flap_layer = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    ImageDraw.Draw(flap_layer).polygon(flap, fill=FOLD_FILL)
    ImageDraw.Draw(flap_layer).line(
        [(150 * s, 48 * s), (180 * s, 78 * s)], fill=CREASE, width=max(1, 2 * s)
    )
    canvas.alpha_composite(flap_layer)

    # 5. red banner across the bottom of the page, with the "PDF" label -----
    # Everything must be drawn onto *banner* before it is composited: the
    # ImageDraw target keeps a reference to its image, so text added after
    # alpha_composite() would never reach the canvas.
    banner_box = (76 * s, 160 * s, 180 * s, 200 * s)
    banner = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    draw = ImageDraw.Draw(banner)
    draw.rounded_rectangle(banner_box, radius=10 * s, fill=BANNER_RED)
    # square off the top two corners so the banner meets the page edge flush
    draw.rectangle((76 * s, 160 * s, 180 * s, 172 * s), fill=BANNER_RED)

    font = _font(54 * s)
    label = "PDF"
    left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
    draw.text(
        (128 * s - (right + left) // 2, 180 * s - (bottom + top) // 2),
        label,
        font=font,
        fill=TEXT_WHITE,
    )
    canvas.alpha_composite(banner)

    return canvas


def write_ico(master: Image.Image, path: str) -> None:
    """Write a .ico whose entries are PNGs (full control over resampling)."""
    blobs: list[bytes] = []
    for size in SIZES:
        frame = master.resize((size, size), Image.Resampling.LANCZOS)
        out = __import__("io").BytesIO()
        frame.save(out, format="PNG", optimize=True)
        blobs.append(out.getvalue())

    header = struct.pack("<HHH", 0, 1, len(SIZES))  # reserved, type=icon, count
    entries = bytearray()
    offset = 6 + 16 * len(SIZES)
    for size, blob in zip(SIZES, blobs):
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,   # width  (0 == 256)
            0 if size >= 256 else size,   # height (0 == 256)
            0,                            # palette colours
            0,                            # reserved
            1,                            # colour planes
            32,                           # bits per pixel
            len(blob),                    # payload size
            offset,                       # payload offset
        )
        offset += len(blob)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(header + bytes(entries) + b"".join(blobs))


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target = os.path.join(root, "assets", "app.ico")
    master = draw_master()
    write_ico(master, target)
    print(f"wrote {target} ({os.path.getsize(target):,} bytes, sizes={SIZES})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
