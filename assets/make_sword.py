"""Cut the sword out of its picture for the listening box (only needed if the picture changes):

    venv/bin/python assets/make_sword.py

Writes sword-red.png and sword-violet.png (dictation / asking the AI) and a soft glow for each.
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(os.path.dirname(HERE), "Reversed Ornate Sword with Red Energy.png")
BOX = (-38, 27, 2222, 667)   # the part kept: the sword and room for its glow. Must match dictate.py
WIDTH = 1356                # twice the size on screen, for sharp edges

# A loose outline: keeps out the frame, the circle and the wisps. The exact edge is found below.
TOP = [(52, 342), (180, 316), (300, 301), (560, 299), (1000, 295), (1190, 290), (1255, 278), (1311, 262),
       (1345, 274), (1400, 272), (1440, 254), (1477, 230), (1510, 250), (1545, 260), (1564, 256),
       (1564, 222), (1590, 200), (1592, 165), (1560, 138), (1518, 122), (1540, 117), (1610, 122),
       (1670, 142), (1718, 184), (1660, 180), (1640, 205), (1650, 240), (1642, 270), (1690, 282),
       (1722, 300), (1920, 300), (1950, 290), (1985, 292), (1996, 280), (1974, 246), (2020, 262),
       (2058, 296), (2092, 316), (2132, 338)]
BOTTOM = [(2092, 354), (2050, 380), (2030, 400), (1986, 430), (1998, 390), (1950, 376), (1920, 371),
          (1722, 371), (1690, 392), (1642, 398), (1648, 436), (1632, 462), (1655, 492), (1720, 468),
          (1690, 515), (1620, 550), (1488, 572), (1560, 535), (1588, 500), (1580, 465), (1556, 445),
          (1548, 416), (1500, 420), (1457, 442), (1420, 408), (1370, 396), (1311, 412), (1260, 396),
          (1190, 384), (1000, 382), (560, 381), (320, 381), (180, 364)]

# Dark parts that have no bright rim of their own: the grip and the middle of the pommel
CORE = [(1700, 312), (1722, 306), (1930, 305), (1975, 302), (2050, 312), (2114, 337), (2050, 364), (1985, 378),
        (1930, 366), (1722, 365), (1700, 360)]


def cut_out():
    rgb = Image.open(SOURCE).convert("RGB")
    bright = np.asarray(rgb).max(axis=2)
    loose = Image.new("L", rgb.size, 0)
    ImageDraw.Draw(loose).polygon(TOP + BOTTOM, fill=255)
    # Background: dark pixels reached from outside. Dark parts inside the sword's bright rim stay.
    wall = np.where((bright > 34) & (np.asarray(loose) > 0), 255, 0).astype(np.uint8)
    wall = Image.fromarray(wall).filter(ImageFilter.MaxFilter(5))  # close small gaps in the rim
    ImageDraw.floodfill(wall, (0, 0), 128)
    solid = Image.fromarray(np.where(np.asarray(wall) == 128, 0, 255).astype(np.uint8))
    solid = solid.filter(ImageFilter.MinFilter(5))                 # undo the thickening
    solid = solid.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))  # drop thin wisps
    tips = Image.fromarray(np.where((bright > 70) & (np.asarray(loose) > 0), 255, 0).astype(np.uint8))
    alpha = np.maximum(np.asarray(solid), np.asarray(tips)).astype(np.uint8)  # sharp tips are thin too
    core = Image.new("L", rgb.size, 0)
    ImageDraw.Draw(core).polygon(CORE, fill=255)
    alpha = np.maximum(alpha, np.asarray(core))
    rgb.putalpha(Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(0.8)))
    sword = rgb.crop(BOX)
    return sword.resize((WIDTH, round(sword.height * WIDTH / sword.width)), Image.LANCZOS)


def violet(im):
    """The same sword with violet energy instead of red."""
    a = np.asarray(im).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    red = np.clip(r - np.maximum(g, b), 0, 255)  # how much redder than grey each pixel is
    out = a.copy()
    out[..., 0] = r - red * 0.38
    out[..., 1] = g + red * 0.22
    out[..., 2] = b + red * 0.98
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def glow(im, colour):
    a = im.getchannel("A")
    wide = np.asarray(a.filter(ImageFilter.GaussianBlur(26))).astype(float)
    near = np.asarray(a.filter(ImageFilter.GaussianBlur(9))).astype(float)
    alpha = np.clip(wide * 0.75 + near * 0.45, 0, 255).astype(np.uint8)
    out = Image.new("RGBA", im.size, colour + (0,))
    out.putalpha(Image.fromarray(alpha))
    return out


if __name__ == "__main__":
    red = cut_out()
    for name, im, colour in (("red", red, (255, 26, 40)), ("violet", violet(red), (139, 80, 255))):
        im.save(os.path.join(HERE, f"sword-{name}.png"), optimize=True)
        glow(im, colour).resize((WIDTH // 2, im.height // 2)).save(os.path.join(HERE, f"glow-{name}.png"), optimize=True)
        print(name, im.size)
