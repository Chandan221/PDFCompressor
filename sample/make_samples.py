"""Generate sample PDFs used for manual testing of PDF Studio 11.

Two flavours are produced:
  * ``sample/pages.pdf``  - a vector/text document with many pages
  * ``sample/photos.pdf`` - a document whose pages are full-bleed JPEG images
"""
from __future__ import annotations

import io
import os
import random

from PIL import Image, ImageDraw


# --------------------------------------------------------------------------- #
# Vector / text document
# --------------------------------------------------------------------------- #

def build_text_pdf(path: str, pages: int = 8) -> str:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_b = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    content_ids = []
    for i in range(pages):
        lines = [
            f"BT /F2 30 Tf 56 720 Td (Chapter {i + 1}) Tj ET",
            f"BT /F1 13 Tf 56 686 Td (PDF Studio 11 - page {i + 1} of {pages}) Tj ET",
            "0.02 0.37 0.72 rg 56 660 260 5 re f",
        ]
        y = 630
        for n in range(26):
            w = 480 - (n % 5) * 55
            lines.append(f"0.55 0.55 0.55 rg 56 {y} m {56 + w} {y} l S")
            lines.append(f"0.55 0.55 0.55 RG 0.7 w 56 {y} m {56 + w} {y} l S")
            y -= 17
        lines.append(f"BT /F1 9 Tf 56 46 Td (Confidential - {i + 1}/{pages}) Tj ET")
        stream = ("\n".join(lines) + "\n").encode()
        content_ids.append(
            add(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream")
        )

    pages_id = len(objects) + pages + 1
    page_ids = []
    for i in range(pages):
        page_ids.append(add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font} 0 R /F2 {font_b} 0 R >> >> "
            f"/Contents {content_ids[i]} 0 R >>".encode()
        ))
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    real = add(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    assert real == pages_id, (real, pages_id)
    cat = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())

    _write(path, objects, cat)
    return path


# --------------------------------------------------------------------------- #
# Image-heavy document
# --------------------------------------------------------------------------- #

def build_photo_pdf(path: str, pages: int = 5, seed: int = 11) -> str:
    rng = random.Random(seed)
    objects: list[bytes] = []
    extras: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    content_ids = []
    image_ids = []

    for i in range(pages):
        w, h = 1000, 1300
        base = Image.new("RGB", (w, h))
        px = base.load()
        c1 = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        c2 = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        for y in range(h):
            t = y / h
            r = int(c1[0] * (1 - t) + c2[0] * t)
            g = int(c1[1] * (1 - t) + c2[1] * t)
            b = int(c1[2] * (1 - t) + c2[2] * t)
            for x in range(0, w, 4):
                for k in range(4):
                    if x + k < w:
                        px[x + k, y] = (r, g, b)
        dr = ImageDraw.Draw(base)
        for _ in range(40):
            x0, y0 = rng.randint(0, w - 1), rng.randint(0, h - 1)
            x1, y1 = rng.randint(0, w - 1), rng.randint(0, h - 1)
            dr.ellipse([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)],
                       outline=(rng.randint(0, 255),) * 3, width=3)
        dr.rectangle([40, 40, w - 40, 160], fill=(255, 255, 255))
        dr.text((70, 90), f"PHOTO PAGE {i + 1}", fill=(20, 20, 20))

        buf = io.BytesIO()
        base.save(buf, "JPEG", quality=93)
        jpeg = buf.getvalue()

        image_ids.append(add(
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg)} >>\nstream\n".encode() + jpeg + b"\nendstream"
        ))

        stream = (
            f"q 612 0 0 792 0 0 cm /Im{i} Do Q\n"
            f"BT /F1 26 Tf 0.9 0.9 0.9 rg 40 60 Td (Photo document - page {i + 1}) Tj ET\n"
        ).encode()
        content_ids.append(add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream"
        ))

    pages_id = len(objects) + pages + 1
    page_ids = []
    for i in range(pages):
        xobj = " ".join(f"/Im{j} {image_ids[j]} 0 R" for j in range(pages))
        page_ids.append(add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font} 0 R >> /XObject << {xobj} >> >> "
            f"/Contents {content_ids[i]} 0 R >>".encode()
        ))
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    real = add(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    assert real == pages_id, (real, pages_id)
    cat = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())

    _write(path, objects, cat)
    return path


def _write(path: str, objects: list[bytes], root: int) -> None:
    out = bytearray(b"%PDF-1.6\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root {root} 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(bytes(out))


if __name__ == "__main__":
    a = build_text_pdf(os.path.join("sample", "pages.pdf"), 8)
    b = build_photo_pdf(os.path.join("sample", "photos.pdf"), 5)
    for p in (a, b):
        print(f"{p}: {os.path.getsize(p):,} bytes")
