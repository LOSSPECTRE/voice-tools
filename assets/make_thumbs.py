"""Make the small pictures of the items for the control panels, assets/thumbs/ (after changing an item or a colour).

    venv/bin/python assets/make_thumbs.py
"""
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import minimal  # noqa: E402
import swordart  # noqa: E402
import themes  # noqa: E402

W, H = 300, 104  # twice the size on screen
os.makedirs(os.path.join(HERE, "thumbs"), exist_ok=True)
for key, theme in themes.THEMES.items():
    if theme.calm:
        picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(picture)
        cr.translate(W / 2, H / 2)
        cr.scale(1.55, 1.55)
        minimal.paint(cr, theme, "red", 0, 0, 0.6, 1.3)
        picture.write_to_png(os.path.join(HERE, "thumbs", key + ".png"))
        continue
    art, k = swordart.SwordArt._load("red", 0.5, theme), 0.86
    picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(picture)
    cr.translate(W / 2 - swordart.SwordArt.middle(theme) * 0.5 * k, H / 2 - swordart.SwordArt.AXIS * 0.5 * k)
    cr.scale(k, k)
    for kind in ("glow", "sword"):
        cr.set_source_surface(art[kind][0], 0, 0)
        cr.paint()
    if theme.item == "yinyang":
        swordart.SwordArt._yinyang(cr, swordart.SwordArt.CUT / 2, swordart.SwordArt.AXIS / 2, swordart.SwordArt.DISC / 2, 0.6)
    picture.write_to_png(os.path.join(HERE, "thumbs", key + ".png"))
