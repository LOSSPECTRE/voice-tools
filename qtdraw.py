"""Shows what cairo draws in a Qt window. Shared by the macOS and Windows app (desktop.py) and its
control panel (desktop_panel.py).
"""
import functools
import math

import cairo
from PySide6.QtGui import QImage

from swordart import SwordArt


def paint_cairo(widget, painter, draw):
    """Runs draw(cairo context) and shows the result on the widget, sharp on any screen."""
    scale = widget.devicePixelRatioF()
    w, h = math.ceil(widget.width() * scale), math.ceil(widget.height() * scale)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.scale(scale, scale)
    draw(cr)
    surface.flush()
    image = QImage(surface.get_data(), w, h, surface.get_stride(), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(scale)
    painter.drawImage(0, 0, image)


@functools.lru_cache(maxsize=6)  # they are big
def sword_art(name, size=1.0, theme=SwordArt.theme):
    """The pictures of the red or violet sword, sharp on Retina screens too. size: how big it will be drawn,
    compared with the listening box. Shrinking them again for every frame would take most of the time."""
    art = SwordArt._load(name, 2 * size, theme)
    for surfaces in art.values():
        for s in surfaces:
            s.set_device_scale(2 * size, 2 * size)
    return art
