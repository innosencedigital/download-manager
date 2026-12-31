"""Redraw the app and extension icons from icon.svg. Mac only.

    .venv/bin/python packaging/make_icons.py
"""
import os
import struct

import AppKit as ak

HERE = os.path.dirname(os.path.abspath(__file__))
new_bitmap = ("initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_"
              "hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_")
source = ak.NSImage.alloc().initWithContentsOfFile_(os.path.join(HERE, "icon.svg"))


def draw(size):
    rep = getattr(ak.NSBitmapImageRep.alloc(), new_bitmap)(
        None, size, size, 8, 4, True, False, ak.NSDeviceRGBColorSpace, size * 4, 32)
    ak.NSGraphicsContext.saveGraphicsState()
    ak.NSGraphicsContext.setCurrentContext_(
        ak.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    source.drawInRect_fromRect_operation_fraction_(
        ((0, 0), (size, size)), ak.NSZeroRect, ak.NSCompositingOperationSourceOver, 1.0)
    ak.NSGraphicsContext.restoreGraphicsState()
    return rep


def png(size):
    return bytes(draw(size).representationUsingType_properties_(ak.NSPNGFileType, {}))


def bitmap(size):
    """One small size for an .ico: rows from the bottom up, in blue, green, red, alpha order."""
    data = bytes(draw(size).bitmapData())
    out = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    for row in range(size - 1, -1, -1):
        for at in range(row * size * 4, (row + 1) * size * 4, 4):
            r, g, b, a = data[at:at + 4]
            out += bytes(min(255, c * 255 // a) if a else 0 for c in (b, g, r)) + bytes([a])
    return out + bytes((size + 31) // 32 * 4 * size)      # an empty mask, as alpha does the job


for path, size in (("haul/web/icon.png", 1024), ("extension/icon.png", 128)):
    with open(os.path.join(HERE, "..", path), "wb") as f:
        f.write(png(size))

# Windows picks the nearest size. Large ones are stored as PNG to keep the file small.
sizes = (16, 20, 24, 32, 40, 48, 64, 256)
images = [png(s) if s > 64 else bitmap(s) for s in sizes]
at = 6 + 16 * len(sizes)
with open(os.path.join(HERE, "icon.ico"), "wb") as f:
    f.write(struct.pack("<HHH", 0, 1, len(sizes)))
    for size, image in zip(sizes, images):
        f.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), at))
        at += len(image)
    f.write(b"".join(images))
