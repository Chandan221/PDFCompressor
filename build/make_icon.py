"""Generate ``assets/app.ico`` — the application icon used by the executable.

The artwork comes from ``images/pdfcompressoricon.png`` (a 3D press squeezing a
PDF page), so the icon in Explorer, the taskbar and Alt-Tab always matches the
project branding.  Regenerate at any time with::

    python build/make_icon.py

Processing steps:

1. load the source PNG (cream background, 2752x1536)
2. key the background out with a border flood-fill -> transparent
3. crop to the artwork (the drop shadow is neutral + light, so it is excluded
   by the same saturated-or-dark test that finds the press itself)
4. pad to a square and downscale to a 1024x1024 master
5. write a multi-resolution .ico (PNG-encoded frames, 16 -> 256 px)
"""

from __future__ import annotations

import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFilter

# Sizes emitted into the .ico container (PNG-encoded entries: Vista and later).
SIZES = (16, 24, 32, 48, 64, 128, 256)

#: Frames at or below this edge use the zoomed + sharpened master: at 16 px the
#: full composition shrinks to a few blurry pixels, while a tighter crop keeps
#: the press silhouette and the red PDF band legible.
SMALL_EDGE = 32

#: Central fraction of the master kept for the small-frame master.
SMALL_ZOOM = 0.72

#: Master edge the frames are downscaled from.
MASTER = 1024

#: Source artwork (committed with the repository).
SOURCE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "images",
    "pdfcompressoricon.png",
)

#: Flood-fill tolerance for the cream background.  The background is a smooth
#: vignette (corner spread <= 15) while the press starts at spread >= 20, so
#: 45 clears the gradient without touching the artwork.
BG_THRESH = 45

#: Artwork detection: saturated *or* dark.  The cream background never reaches
#: spread 20 and the drop shadow stays light (lum >= 200), so both are ignored.
ART_SPREAD = 20
ART_LUM = 170

#: Padding added around the artwork before squaring, as a fraction of the side.
PAD_FRACTION = 0.06


def _load_source() -> Image.Image:
    if not os.path.isfile(SOURCE):
        raise SystemExit(
            f"missing icon source: {SOURCE}\n"
            "The artwork in images/pdfcompressoricon.png is required to build "
            "assets/app.ico."
        )
    return Image.open(SOURCE).convert("RGBA")


def key_background(img: Image.Image) -> Image.Image:
    """Flood-fill the cream background from the border to fully transparent."""
    work = img.copy()
    w, h = work.size
    seeds = (
        (1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2),
        (w // 2, 1), (w // 2, h - 2), (1, h // 2), (w - 2, h // 2),
    )
    for seed in seeds:
        try:
            ImageDraw.floodfill(work, seed, (0, 0, 0, 0), thresh=BG_THRESH)
        except (ValueError, OSError):
            continue  # seed already transparent
    return work


def artwork_bbox(img: Image.Image) -> tuple[int, int, int, int]:
    """Bounding box of the press itself, ignoring background and shadow."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    minx, miny, maxx, maxy = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if max(r, g, b) - min(r, g, b) >= ART_SPREAD:
                hit = True
            else:
                hit = (r * 299 + g * 587 + b * 114) // 1000 < ART_LUM
            if hit:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
    if maxx <= minx or maxy <= miny:
        raise SystemExit("icon source contains no detectable artwork")
    return minx, miny, maxx, maxy


def build_master() -> Image.Image:
    """Return the 1024x1024 transparent master artwork."""
    src = _load_source()
    keyed = key_background(src)

    x0, y0, x1, y1 = artwork_bbox(keyed)
    pad = int(max(x1 - x0, y1 - y0) * PAD_FRACTION)
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad

    side = max(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    left, top = cx - side // 2, cy - side // 2

    # Clamp the square inside the source, then backfill any shortfall with
    # transparency so the artwork stays centred.
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sx0, sy0 = max(0, left), max(0, top)
    sx1, sy1 = min(src.width, left + side), min(src.height, top + side)
    if sx1 > sx0 and sy1 > sy0:
        canvas.alpha_composite(keyed.crop((sx0, sy0, sx1, sy1)),
                               (sx0 - left, sy0 - top))

    return canvas.resize((MASTER, MASTER), Image.Resampling.LANCZOS)


def build_small_master(full: Image.Image) -> Image.Image:
    """Zoomed + sharpened master used for the <= 16..32 px frames.

    A straight downscale of the full composition leaves the press as a soft
    blob at 16 px; cropping to the central ``SMALL_ZOOM`` and unsharp-masking
    keeps the silhouette and the red PDF band readable.
    """
    side = full.size[0]
    inner = int(side * SMALL_ZOOM)
    offset = (side - inner) // 2
    zoomed = full.crop((offset, offset, offset + inner, offset + inner))
    zoomed = zoomed.resize((side, side), Image.Resampling.LANCZOS)
    return zoomed.filter(
        ImageFilter.UnsharpMask(radius=2, percent=140, threshold=2)
    )


def write_ico(master: Image.Image, path: str) -> None:
    """Write a .ico whose entries are PNGs (full control over resampling)."""
    small = build_small_master(master)
    blobs: list[bytes] = []
    for size in SIZES:
        source = small if size <= SMALL_EDGE else master
        frame = source.resize((size, size), Image.Resampling.LANCZOS)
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
    master = build_master()
    write_ico(master, target)
    print(f"wrote {target} ({os.path.getsize(target):,} bytes, sizes={SIZES})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
