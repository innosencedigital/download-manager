"""Redraw the app and extension icons from icon.svg. Mac only.

    .venv/bin/python packaging/make_icons.py
"""
import os

import AppKit as ak

HERE = os.path.dirname(os.path.abspath(__file__))
new_bitmap = ("initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_"
              "hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_")
source = ak.NSImage.alloc().initWithContentsOfFile_(os.path.join(HERE, "icon.svg"))
for path, size in (("haul/web/icon.png", 1024), ("extension/icon.png", 128)):
    rep = getattr(ak.NSBitmapImageRep.alloc(), new_bitmap)(
        None, size, size, 8, 4, True, False, ak.NSDeviceRGBColorSpace, 0, 0)
    ak.NSGraphicsContext.saveGraphicsState()
    ak.NSGraphicsContext.setCurrentContext_(
        ak.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    source.drawInRect_fromRect_operation_fraction_(
        ((0, 0), (size, size)), ak.NSZeroRect, ak.NSCompositingOperationSourceOver, 1.0)
    ak.NSGraphicsContext.restoreGraphicsState()
    png = rep.representationUsingType_properties_(ak.NSPNGFileType, {})
    png.writeToFile_atomically_(os.path.join(HERE, "..", path), True)
