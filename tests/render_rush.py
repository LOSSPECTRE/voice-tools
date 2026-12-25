"""Draw Rush, the tiny box on the answer box's sword, in each mood, at real size and bigger, and below that in each of his colours.

    venv/bin/python tests/render_rush.py OUT.png
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cairo
from rush import COATS, Rush
SHOTS = [("think", 1.0, True), ("think", 1.8, False), ("write", 0.5, False), ("done", 0.2, False),
         ("done", 1.5, False), ("done", 3.0, False), ("sad", 1.0, False)]
sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 280 * len(SHOTS), 640)
cr = cairo.Context(sheet)
for i, (mood, until, split) in enumerate(SHOTS):
    rush, t = Rush(), 0.0
    while t < until:
        rush.step(0.025, mood, t, split)
        t += 0.025
    cr.rectangle(280 * i, 0, 280, 420)
    cr.set_source_rgb(*((0.16, 0.17, 0.21) if i % 2 else (0.88, 0.88, 0.91)))
    cr.fill()
    for size, y in ((5, 290), (1, 390)):
        cr.save()
        cr.translate(280 * i + 140, y)
        cr.scale(size, size)
        rush.draw(cr, 0, 0, 0.5)
        cr.restore()
for i, coat in enumerate(COATS):
    w = 280 * len(SHOTS) / len(COATS)
    cr.rectangle(w * i, 420, w, 220)
    cr.set_source_rgb(0.10, 0.10, 0.13)
    cr.fill()
    rush = Rush(coat)
    rush.step(1, "done", 3, still=True)
    cr.save()
    cr.translate(w * i + w / 2, 600)
    cr.scale(3.4, 3.4)
    rush.draw(cr, 0, 0, 0.5)
    cr.restore()
sheet.write_to_png(sys.argv[1] if len(sys.argv) > 1 else "/tmp/rush.png")
print("drawn")
