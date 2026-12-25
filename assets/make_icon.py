"""Make the app's icons and the website's logo from the picture of the logo (white on black).

    venv/bin/python assets/make_icon.py [PICTURE]

logo.png is that picture, cut to the mark: only the shape, with a see-through background.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), "docs")


def sharp(mask, width):
    """The shape in another size, with clean edges."""
    big = mask.resize((width * 4, round(mask.height * width * 4 / mask.width)), Image.LANCZOS)
    values = np.clip((np.asarray(big, np.float32) / 255 - 0.5) * 4 + 0.5, 0, 1)
    return Image.fromarray((values * 255).astype(np.uint8)).resize((width, round(mask.height * width / mask.width)), Image.LANCZOS)


def tile(mask, size, wide):
    """The mark on a black tile with round corners. wide: its part of the width."""
    corners = Image.new("L", (size * 4, size * 4))
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), size * 0.9, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    mark = sharp(mask, round(size * wide))
    out.paste((255, 255, 255, 255), ((size - mark.width) // 2, (size - mark.height) // 2), mark)
    out.putalpha(corners.resize((size, size), Image.LANCZOS))
    return out


if len(sys.argv) > 1:
    mark = Image.open(sys.argv[1]).convert("L").point(lambda v: 0 if v < 24 else v)
    mark = mark.crop(mark.getbbox())
    white = Image.new("L", mark.size, 255)
    Image.merge("LA", (white, mark)).save(os.path.join(HERE, "logo.png"), optimize=True)
mark = Image.open(os.path.join(HERE, "logo.png")).getchannel("A")
middle, r = mark.width / 2, mark.height / 2
sign = mark.crop((round(middle - r), 0, round(middle + r), mark.height))  # for tiny sizes, where the sound waves would blur

tile(mark, 512, 0.86).save(os.path.join(HERE, "icon.png"), optimize=True)
tile(sign, 128, 0.84).save(os.path.join(HERE, "icon-small.png"), optimize=True)
tile(sign, 128, 0.84).save(os.path.join(SITE, "ragnarok-icon.png"), optimize=True)
tile(mark, 180, 0.86).save(os.path.join(SITE, "icon-phone.png"), optimize=True)
logo = sharp(mark, 640)
Image.merge("LA", (Image.new("L", logo.size, 255), logo)).save(os.path.join(SITE, "logo.png"), optimize=True)
share = Image.new("RGB", (1200, 630))  # the picture that chat apps show with a link
logo = sharp(mark, 860)
share.paste((255, 255, 255), ((1200 - logo.width) // 2, (630 - logo.height) // 2), logo)
share.save(os.path.join(SITE, "share.png"), optimize=True)
print("ok")
