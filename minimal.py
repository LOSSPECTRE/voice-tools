"""The small listening boxes of the calm themes (themes.py: calm), drawn with cairo for every system.

No item and no words: one small shape that moves with the voice (and the light of edge.py along the screen's edge). What goes wrong is still
told in words, by the plain box of dictate.py and desktop.py.
"""
import math

import cairo

# Width and height of each shape
SIZE = {"bars": (104, 38), "dots": (92, 34), "wave": (132, 38), "dot": (44, 44), "ring": (56, 56), "line": (148, 26)}


def round_box(cr, x, y, w, h, r):
    cr.new_sub_path()
    for cx, cy, turn in ((x + w - r, y + r, -0.5), (x + w - r, y + h - r, 0), (x + r, y + h - r, 0.5), (x + r, y + r, 1)):
        cr.arc(cx, cy, r, turn * math.pi, (turn + 0.5) * math.pi)
    cr.close_path()


def paint(cr, theme, accent, cx, cy, level, t, mode="listening", shown=1.0):
    """The box with its middle at cx, cy. accent: "red" or "violet". level: how loud, 0..1. t: seconds since it
    appeared. mode: anything but "listening" is waiting."""
    w, h = SIZE[theme.calm]
    colour, level = theme.plain(accent), min(1.0, max(0.0, level))
    cr.push_group()
    cr.translate(cx, cy + 10 * (1 - shown))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for grow in range(8, 0, -1):  # soft shadow: many faint layers
        round_box(cr, -w / 2 - grow, 2 - h / 2 - grow, w + 2 * grow, h + 2 * grow, h / 2 + grow)
        cr.set_source_rgba(0, 0, 0, 0.005 * (9 - grow))
        cr.fill()
    round_box(cr, 0.5 - w / 2, 0.5 - h / 2, w - 1, h - 1, h / 2 - 0.5)
    cr.set_source_rgba(*theme.surface, 0.97)
    cr.fill_preserve()
    cr.set_source_rgba(*theme.ink(1, 1, 1), 0.14)
    cr.set_line_width(1)
    cr.stroke()
    cr.set_source_rgb(*colour)
    if mode != "listening":
        _wait(cr, colour, t, min(w, h))
    else:
        globals()["_" + theme.calm](cr, colour, level, t)
    cr.pop_group_to_source()
    cr.paint_with_alpha(shown)


def _wait(cr, colour, t, room):
    """Three dots that light up one after the other."""
    step = min(9, room * 0.22)
    for i in range(3):
        cr.set_source_rgba(*colour, 0.3 + 0.7 * (0.5 + 0.5 * math.sin(t * 5.2 - i * 0.9)))
        cr.arc((i - 1) * step, 0, step * 0.29, 0, 2 * math.pi)
        cr.fill()


def _bars(cr, colour, level, t):
    cr.set_line_width(3)
    for i in range(-5, 6):
        half = 1 + 0.6 * math.sin(t * 3 - i * 0.7) ** 2 + 11 * level * math.cos(i * 0.26) * (0.7 + 0.3 * math.sin(t * 8.5 + i * 1.7))
        cr.move_to(i * 7, -half)
        cr.line_to(i * 7, half)
        cr.stroke()


def _dots(cr, colour, level, t):
    for i in range(-2, 3):
        cr.arc(i * 14, -5 * level * math.sin(t * 7 - i * 0.9), 2.6 + 0.4 * math.sin(t * 3 - i) + 1.6 * level, 0, 2 * math.pi)
        cr.fill()


def _wave(cr, colour, level, t):
    for k, alpha in ((0, 1), (1, 0.4)):
        for x in range(-52, 53, 2):
            high = (1.2 + 11 * level) * math.cos(x / 52 * math.pi / 2) ** 1.5
            cr.line_to(x, high * math.sin(x * 0.11 - t * (6 - 2 * k) + k * 1.9))
        cr.set_line_width(2.4 - 0.8 * k)
        cr.set_source_rgba(*colour, alpha)
        cr.stroke()


def _dot(cr, colour, level, t):
    cr.arc(0, 0, 9 + 1.2 * math.sin(t * 2.6) + 8 * level, 0, 2 * math.pi)
    cr.set_source_rgba(*colour, 0.28)
    cr.fill()
    cr.arc(0, 0, 6 + 4 * level, 0, 2 * math.pi)
    cr.set_source_rgb(*colour)
    cr.fill()


def _ring(cr, colour, level, t):
    """A microphone; the ring around it fills with the voice."""
    cr.set_line_width(2.6)
    cr.set_source_rgba(*colour, 0.22)
    cr.arc(0, 0, 22, 0, 2 * math.pi)
    cr.stroke()
    cr.set_source_rgb(*colour)
    half = math.pi * (0.06 + 0.94 * level)
    cr.arc(0, 0, 22, -math.pi / 2 - half, -math.pi / 2 + half)
    cr.stroke()
    round_box(cr, -4, -12, 8, 14, 4)
    cr.fill()
    cr.set_line_width(2)
    cr.arc(0, -2, 7.5, 0.1 * math.pi, 0.9 * math.pi)
    cr.stroke()
    cr.move_to(0, 6)
    cr.line_to(0, 10)
    cr.stroke()


def _line(cr, colour, level, t):
    cr.set_line_width(4)
    cr.set_source_rgba(*colour, 0.2)
    cr.move_to(-58, 0)
    cr.line_to(58, 0)
    cr.stroke()
    half = 7 + 1.5 * math.sin(t * 2.6) + 49 * level
    cr.set_source_rgb(*colour)
    cr.move_to(-half, 0)
    cr.line_to(half, 0)
    cr.stroke()
