"""Render the avocado logo (data/io.github.breitmann177.Avocontrol.svg) into a Windows .ico.

Usage: python tools/make_icon.py <logo.svg> <out.ico>
The logo is pixel art made of <rect> elements, so it is drawn directly with Qt (no SVG plugin).
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402

from avocontrol_win.widgets import logo_rects  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(rects, size):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    scale = size / 32
    for x, y, w, h, rx, fill in rects:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fill))
        r = QRectF(x * scale, y * scale, w * scale, h * scale)
        if rx:
            p.setRenderHint(QPainter.Antialiasing, True)
            p.drawRoundedRect(r, rx * scale, rx * scale)
            p.setRenderHint(QPainter.Antialiasing, False)
        else:
            p.drawRect(r)
    p.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def main(svg, out):
    rects = logo_rects(Path(svg).read_text(encoding="utf-8"))
    pngs = [render(rects, s) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    entries, blobs = b"", b""
    for s, png in zip(SIZES, pngs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png
    Path(out).write_bytes(header + entries + blobs)
    print(f"{out}: {len(SIZES)} sizes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
