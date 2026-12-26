"""Make the pictures and sounds of the themes for the website, docs/themes/ (after changing a theme).

    venv/bin/python assets/make_site.py [THEME ...]        (needs ffmpeg)
"""
import os
import random
import subprocess
import sys

import cairo
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import minimal  # noqa: E402
import swordart  # noqa: E402
import themes  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "docs", "themes")
SIZE = 1.5


class Voice:
    level = 0.75


class Shown(swordart.SwordArt):
    VIOLET, accent, mode, closing, vis, recorder = "violet", "red", "listening", False, 1, Voice

    def animated(self):
        return True

    def on_hit(self):
        pass


os.makedirs(OUT, exist_ok=True)
clock = [1000.0]
swordart.time = type("Clock", (), {"time": staticmethod(lambda: clock[0])})  # faster than real time


def save(picture, key):
    picture.flush()
    pixels = np.ndarray((picture.get_height(), picture.get_width(), 4), np.uint8, picture.get_data()).astype(np.float32)
    alpha = np.maximum(pixels[..., 3:], 1)
    rgba = np.dstack((np.minimum(255, pixels[..., 2::-1] * 255 / alpha), pixels[..., 3]))
    Image.fromarray(rgba.astype(np.uint8), "RGBA").save(os.path.join(OUT, key + ".webp"), quality=82, method=6)
    print(key)


chosen = sys.argv[1:] or list(themes.THEMES)  # or only the themes named
for key, theme in themes.THEMES.items():
    if key not in chosen:
        continue
    if theme.calm:
        picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 200)
        cr = cairo.Context(picture)
        cr.translate(240, 100)
        cr.scale(2.7, 2.7)
        minimal.paint(cr, theme, "red", 0, 0, 0.6, 1.3)
        save(picture, key)
        continue
    random.seed(8)
    box = Shown()
    box.theme = theme
    box.art = {"red": Shown._load("red", SIZE, theme)}
    for surfaces in box.art["red"].values():
        for s in surfaces:
            s.set_device_scale(SIZE, SIZE)
    box.reset()
    box.start_join()
    for _ in range(100):  # joined, and speaking
        clock[0] += 0.02
        box.advance(clock[0], 0.02)
    picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, round(box.W * SIZE), round(box.H * SIZE))
    cr = cairo.Context(picture)
    cr.scale(SIZE, SIZE)
    box.paint(cr)
    save(picture, key)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", theme.sound("box-join"), "-b:a", "80k",
                    os.path.join(OUT, key + ".mp3")], check=True)
