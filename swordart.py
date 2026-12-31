"""Everything that is drawn with cairo: the sword (or the other item of the theme), and the frame of the answer box.

These classes know nothing about windows, so the Ubuntu version (dictate.py, GTK) and the macOS and
Windows version (desktop.py, Qt) share them.
"""
import math
import os
import random
import time

import cairo
import numpy as np

import rush
import themes
from core import HERE
from drop import Drop
from sparks import Sparks, flash as flash_shape

SURFACE_RGB = (0.110, 0.106, 0.133)  # #1C1B22
AMBER_RGB = (0.98, 0.75, 0.36)       # problems


def ease(x):
    """0..1 -> 0..1, gentle at the start and at the end."""
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class SwordArt:
    """The sword of the listening box. The window it is mixed into has: mode, accent, closing, vis (0..1),
    recorder (with a level), effects, VIOLET, on_hit(), animated() and engrave(cr, colour, core)."""

    SW, SH = 678, 192                 # the sword on screen (assets/make_sword.py makes it twice as big)
    W, H = SW + 192, SH + 24
    OX, OY = 96, 18                   # where the sword sits in the window
    AXIS = OY + 93                    # the middle line of the blade
    TIP, GUARD = OX + 32, OX + 458    # where the blade starts and ends
    CUT = OX + 335
    GEMS = ((OX + 491, 30), (OX + 615, 17))  # x and glow size of the two gems
    SPLIT = 92                        # how far each half starts from its place
    JOIN = 0.5                        # seconds for the halves to snap together
    FADE = 0.36
    # The other items are cut at the same place. LIGHTS: their gems. SPAN: where their energy runs.
    # PERCH: how far above the middle line Rush stands, left of the cut
    LIGHTS = {"sword": GEMS, "dragon": ((CUT, 14),), "book": ((CUT, 26),), "whale": ((OX + 165, 13),), "crown": ((CUT, 26),)}
    SPAN = {"dragon": (CUT - 262, CUT + 262), "book": (CUT - 165, CUT + 165), "whale": (OX + 118, OX + 575), "crown": (CUT - 215, CUT + 215),
            "yinyang": (CUT - 260, CUT + 260), "kabuto": (CUT - 255, CUT + 260), "kaizen": (CUT - 240, CUT + 240)}
    PERCH = {"dragon": 47, "book": 37, "whale": 42, "kabuto": 10, "kaizen": 37}
    # How the strands of energy wind around the blade: how often each one turns
    STRANDS = {"storm": (15, 10.5, 19), "void": (), "tide": (5.5, 4.2, 7.5), "fire": (), "frost": (), "balance": (), "bloom": (), "rise": ()}

    theme = themes.THEMES["classic"]  # each window can have its own
    INK = (0.03, 0.03, 0.05)
    DISC = 56                         # radius of the turning yin-yang
    effects = None
    back = None

    def reset(self):
        self.join_t0 = 0.0
        self.join_from = self.gap = 0.0
        self.hit_at = None            # when the halves met
        self.power = 0.0              # 0..1, how strongly the energy surges
        self.flow = 0.0               # how far the energy has travelled
        self.sparks = Sparks(self.theme.style)
        self.bolts, self.bolts_at = [], 0.0

    def start_join(self):
        """It appears: the halves fly together."""
        self.join_from = max(self.gap, 24) if self.closing else self.SPLIT
        self.join_t0, self.hit_at = time.time(), None
        if not self.closing:
            self.power = 0.0
            self.sparks.clear()
        if not self.animated():
            self.join_from, self.hit_at = 0, 0.0
        elif self.effects:
            self.effects.play("sword-join")  # its blow comes when the halves meet

    def part_sound(self):
        if self.effects:
            if self.hit_at is None:
                self.effects.stop()  # gone before the halves met
            else:
                self.effects.play("sword-part")

    # ----- pictures

    @classmethod
    def _cut_path(self, cr, left):
        """Outline of everything left (or right) of the jagged cut, in window coordinates."""
        edge = [(4, 0), (-7, 30), (8, 38), (-6, 47), (7, 56), (-4, 66), (9, 76), (9, self.AXIS - 18), (-5, self.AXIS - 8), (5, self.AXIS - 2),
                (-8, self.AXIS + 6), (3, self.AXIS + 11), (-6, self.AXIS + 20), (-6, self.H)]
        side = 0 if left else self.W
        cr.move_to(side, 0)
        for x, y in edge:
            cr.line_to(self.CUT + x, y)
        cr.line_to(side, self.H)
        cr.close_path()

    @classmethod
    def _load(self, name, size=1.0, theme=None):
        """The item of the theme and its glow, in its "red" or "violet", size times as big as in the
        window: {"sword": (whole, left half, right half), "glow": ...}"""
        art = {}
        for kind in ("sword", "glow"):
            own = theme is None or theme.hue is None  # the first theme has its own pictures
            item = "sword" if own else theme.item
            file = f"{kind}-{name if own else 'red'}" if item == "sword" else item if kind == "sword" else item + "-glow"
            png = cairo.ImageSurface.create_from_png(os.path.join(HERE, "assets", file + ".png"))
            if not own and (item, kind) != ("kaizen", "sword"):  # the logo keeps its own colours
                self._dye(png, theme.colours[name][0])
            surfaces = []
            for part in ("whole", "left", "right"):
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, math.ceil(self.W * size), math.ceil(self.H * size))
                cr = cairo.Context(surf)
                cr.scale(size, size)
                if part != "whole":
                    self._cut_path(cr, part == "left")
                    cr.clip()
                cr.translate(self.OX, self.OY)
                cr.scale(self.SW / png.get_width(), self.SH / png.get_height())
                cr.set_source_surface(png, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_BEST)
                cr.paint()
                surfaces.append(surf)
            art[kind] = surfaces
        return art

    @classmethod
    def gems(cls, theme):
        return cls.LIGHTS.get(theme.item, ())

    @classmethod
    def span(cls, theme):
        return cls.SPAN.get(theme.item, (cls.TIP, cls.GUARD + 10))

    @classmethod
    def middle(cls, theme):
        """What belongs in the middle of a window: the sword is longer on the right of its cut."""
        return 419 if theme.item == "sword" else cls.CUT

    @classmethod
    def perch(cls, theme):
        return cls.PERCH.get(theme.item, 7)

    def _back(self, x):
        """How far the item reaches above its middle line at x: flames burn along that edge."""
        if self.back is None or self.back[0] != self.theme.item:
            whole = self.art["red"]["sword"][0]
            whole.flush()
            alpha = np.ndarray((whole.get_height(), whole.get_stride()), np.uint8, whole.get_data())[:, 3:whole.get_width() * 4:4]
            solid = alpha > 128
            k = whole.get_height() / self.H
            tops = np.where(solid.any(axis=0), self.AXIS - solid.argmax(axis=0) / k, 0)
            self.back = self.theme.item, k, tops
        _item, k, tops = self.back
        return float(tops[min(tops.size - 1, int(x * k))])

    @staticmethod
    def _dye(png, colour):
        """Gives the red energy in a picture another colour, and leaves the steel as it is."""
        png.flush()
        pixels = np.ndarray((png.get_height(), png.get_stride() // 4, 4), np.uint8, png.get_data())
        found = pixels.astype(np.float32)  # blue, green, red, alpha
        red = np.clip(found[..., 2] - np.maximum(found[..., 0], found[..., 1]), 0, None)  # how much redder than grey
        found[..., 2] -= red
        for i, c in enumerate(reversed(colour)):
            found[..., i] += red * c
        pixels[..., :3] = np.minimum(found[..., :3], found[..., 3:])
        png.mark_dirty()

    # ----- movement

    def advance(self, now, dt):
        """The next moment of the animation."""
        if self.closing:
            self.gap = max(self.gap, self.SPLIT * 0.8 * (1 - self.vis) ** 1.6)
        elif self.hit_at is None:
            x = (now - self.join_t0) / self.JOIN
            self.gap = self.join_from * (1 - x ** 3)  # slow at first, then pulled in hard
            if x >= 1:
                self.gap, self.hit_at = 0.0, now
                self.power = 1.0
                self.on_hit()
                self.sparks.burst(self.CUT, self.AXIS)
        voice = min(1.0, self.recorder.level)
        want = {"listening": 0.28 + 0.72 * voice, "working": 0.6}.get(self.mode, 0.15)
        self.power += (want - self.power) * min(1.0, dt * (14 if want > self.power else 4))
        self.flow += dt * (3 + 7 * self.power)
        if self.hit_at and not self.closing:
            self.sparks.rise(dt, self.power, *self.span(self.theme), self.AXIS, self.accent == self.VIOLET)
        self.sparks.step(dt, self.AXIS)
        # Lightning: new shapes many times a second
        if now - self.bolts_at > 0.07:
            self.bolts_at = now
            self.bolts = []
            if self.hit_at and self.animated():
                for _ in range({"storm": 3, "void": 1, "rise": 2}.get(self.theme.style, 0)):
                    if random.random() < self.power * 0.8:
                        x0, x1 = self.span(self.theme)
                        x = random.uniform(x0 + 10, x1 - 100)
                        self.bolts.append(self._bolt(x, self.AXIS + random.choice((-11, 11)),
                                                     x + random.uniform(45, 100),
                                                     self.AXIS + random.choice((-1, 1)) * random.uniform(14, 34)))
            elif self.gap > 3:  # the halves reach for each other
                for _ in range(2):
                    self.bolts.append(self._bolt(self.CUT - self.gap, self.AXIS + random.uniform(-9, 9),
                                                 self.CUT + self.gap, self.AXIS + random.uniform(-9, 9)))

    @staticmethod
    def _bolt(x1, y1, x2, y2, steps=7):
        points = [(x1, y1)]
        for i in range(1, steps):
            points.append((x1 + (x2 - x1) * i / steps + random.uniform(-4, 4),
                           y1 + (y2 - y1) * i / steps + random.uniform(-8, 8)))
        return points + [(x2, y2)]

    # ----- drawing

    @staticmethod
    def _glow_line(cr, points, colour, core, alpha, width):
        """A line of light: wide and faint, then thin and bright."""
        cr.move_to(*points[0])
        for p in points[1:]:
            cr.line_to(*p)
        for w, a, c in ((width * 4.5, 0.16, colour), (width * 2, 0.42, colour), (width * 0.8, 0.95, core)):
            cr.set_line_width(w)
            cr.set_source_rgba(*c, a * alpha)
            cr.stroke_preserve()
        cr.new_path()

    @staticmethod
    def _light(cr, x, y, r, colour, alpha):
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0, *colour, alpha)
        g.add_color_stop_rgba(1, *colour, 0)
        cr.set_source(g)
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()

    def _strands(self, cr, front, colour, core):
        """Energy winding around the blade: the parts in front of it, or the parts behind it."""
        start, end = self.span(self.theme)
        reach = end - start
        for k, often in enumerate(self.STRANDS[self.theme.style]):
            run = []
            for i in range(0, 73):
                u = i / 72
                turn = u * often + self.flow * (1, 0.8, 1.25)[k] + k * 2.1
                # -0.15: both sides overlap a little, so no gap shows where they meet
                if math.cos(turn) * (1 if front else -1) > -0.15:
                    size = (13 + 15 * self.power) * math.sin(math.pi * min(1, u * 1.15 + 0.03)) ** 0.6 \
                        if u * 1.15 + 0.03 < 1 else 0
                    size *= 0.72 + 0.28 * math.sin(self.flow * 0.9 + u * 8 + k * 2)
                    run.append((start + reach * u, self.AXIS + size * math.sin(turn)))
                elif run:
                    self._strand(cr, run, colour, core)
                    run = []
            self._strand(cr, run, colour, core)

    def _strand(self, cr, run, colour, core):
        if len(run) > 1:
            self._glow_line(cr, run, colour, core, 0.25 + 0.7 * self.power, 1.5)

    def half(self, cr, side):
        """Moves the drawing to where the left (-1) or right (1) half is now. Each style brings them in its own way."""
        t, apart = time.time(), self.gap / self.SPLIT
        dx, dy, turn = side * self.gap, 0.0, 0.0
        if self.theme.style == "void":  # they turn like the hands of a clock
            turn = 0.13 * apart
        elif self.theme.style == "tide":  # they float
            dy, turn = 7 * apart * math.sin(t * 5 + side), 0.03 * apart * math.sin(t * 4 + 2 * side)
        elif self.theme.style == "fire":  # one from above, one from below
            dy, turn = side * 13 * apart, -0.05 * apart
        elif self.theme.style == "balance":  # they circle around each other
            dy, turn = -side * 20 * apart, 0.17 * apart
        elif self.theme.style == "bloom":  # cut by one slanting blow
            dy, turn = side * 24 * apart, 0.04 * apart
        elif self.theme.style == "rise":  # they hop
            dy, turn = -11 * apart * abs(math.sin(t * 7 + side)), side * 0.05 * apart
        elif self.theme.style == "frost":  # they shiver
            dx, dy = dx + 1.6 * min(1, 3 * apart) * math.sin(t * 61 + side), 1.2 * min(1, 3 * apart) * math.sin(t * 53)
        if self.accent == self.VIOLET:  # for the AI they close like two doors
            dy, turn = dy * 0.4 + 9 * apart, turn * 0.4 + side * 0.13 * apart
        cr.translate(self.CUT + dx, self.AXIS + dy)
        cr.rotate(turn)
        cr.translate(-self.CUT, -self.AXIS)

    def _halves(self, cr, kind, alpha):
        whole, left, right = self.art[self.hue][kind]
        for surf, side in (((whole, 0),) if self.gap < 0.5 else ((left, -1), (right, 1))):
            cr.save()
            if side:
                self.half(cr, side)
            cr.set_source_surface(surf, 0, 0)
            cr.paint_with_alpha(min(1.0, alpha))
            if kind == "sword" and self.theme.item == "yinyang":  # each half carries its part of the turning disc
                if side:
                    self._cut_path(cr, side < 0)
                    cr.clip()
                self._yinyang(cr, self.CUT, self.AXIS, self.DISC, self.flow * (0.16 if self.hue == "red" else -0.16))
            cr.restore()

    @classmethod
    def _yinyang(cls, cr, x, y, r, turn, alpha=1.0, pale=(0.95, 0.95, 0.96)):
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn)
        for colour, start, eye in ((cls.INK, math.pi / 2, -1), (pale, -math.pi / 2, 1)):
            cr.new_path()  # half of the disc, with one bay and one bulge
            cr.arc(0, 0, r, start, start + math.pi)
            if eye < 0:
                cr.arc(0, -r / 2, r / 2, -math.pi / 2, math.pi / 2)
                cr.arc_negative(0, r / 2, r / 2, -math.pi / 2, math.pi / 2)
            else:
                cr.arc(0, r / 2, r / 2, math.pi / 2, math.pi * 1.5)
                cr.arc_negative(0, -r / 2, r / 2, math.pi / 2, -math.pi / 2)
            cr.close_path()
            cr.set_source_rgba(*colour, alpha)
            cr.fill()
        for colour, side in ((pale, -1), (cls.INK, 1)):
            cr.new_sub_path()
            cr.arc(0, side * r / 2, r * 0.15, 0, math.tau)
            cr.set_source_rgba(*colour, alpha)
            cr.fill()
        cr.restore()

    # ----- the energy of each style, behind and in front of the blade

    def _orbit(self, cr, front, colour, core, shown):
        """Three lights that circle around the item while the AI is asked. Dictation doesn't have them."""
        start, end = self.span(self.theme)
        x, wide = (start + end) / 2, min((end - start) / 2 + 34, 330)
        for k in range(3):
            head = -self.flow * 0.62 + k * math.tau / 3
            lean = (0.10, -0.12, 0.0)[k]
            for i in range(16):
                a, b = head + 0.055 * i, head + 0.055 * (i + 1)
                if (math.sin(a) > 0) != front:
                    continue
                left = (1 - i / 16) ** 1.5 * (0.45 + 0.55 * self.power) * shown
                cr.move_to(x + wide * math.cos(a), self.AXIS + 50 * math.sin(a) + lean * wide * math.cos(a))
                cr.line_to(x + wide * math.cos(b), self.AXIS + 50 * math.sin(b) + lean * wide * math.cos(b))
                for w, c, alpha in ((8, colour, 0.25), (3.4, colour, 0.8), (1.5, core, 1)):
                    cr.set_line_width(w * (1 - 0.5 * i / 16))
                    cr.set_source_rgba(*c, alpha * left)
                    cr.stroke_preserve()
                cr.new_path()
            if (math.sin(head) > 0) == front:
                px, py = x + wide * math.cos(head), self.AXIS + 50 * math.sin(head) + lean * wide * math.cos(head)
                self._light(cr, px, py, 17, colour, 0.9 * shown)
                self._light(cr, px, py, 7, core, shown)

    def _behind(self, cr, colour, core, now, since):
        style, power = self.theme.style, self.power
        gem, shown = self.CUT, ease(since / 0.5)
        if self.hue == "violet":
            self._orbit(cr, False, colour, core, shown)
        if style == "void":  # a magic circle turns behind the book
            r = (80 + 12 * power) * (0.6 + 0.4 * shown)
            self._sigil(cr, gem, self.AXIS, r, self.flow * 0.13, colour, core, (0.30 + 0.6 * power) * shown)
        elif style == "tide":  # ripples run out from the gem
            for k in range(3):
                x = (now * 0.55 + k / 3) % 1
                self._ripple(cr, gem, self.AXIS + 20, 60 + 230 * x, colour, core, (0.25 + 0.6 * power) * (1 - x) * shown)
        elif style == "fire":
            self._flames(cr, colour, core, shown)
        elif style == "frost":
            self._crystals(cr, colour, core, shown)
        elif style == "balance":  # the eight signs turn around the disc
            self._light(cr, self.CUT, self.AXIS, 105, colour, (0.25 + 0.35 * power) * shown)
            for i in range(8):
                a = i * math.tau / 8 - self.flow * (0.07 if self.hue == "red" else -0.07)
                far = (66 + 17 * shown) + 6 * power
                self._sign(cr, i, self.CUT + far * math.cos(a), self.AXIS + far * math.sin(a), a + math.pi / 2,
                           (0.45 + 0.55 * power) * shown, core)
            self._ribbons(cr, False, colour, core, shown)
        elif style == "bloom":  # a red sun, and a circle drawn with one brush stroke
            self._sun(cr, self.CUT, self.AXIS, (72 + 10 * power) * (0.5 + 0.5 * shown), now, colour, core, shown)
        elif style == "rise":
            self._print_dots(cr, self.CUT, self.AXIS, 300, now, colour, (0.35 + 0.6 * power) * shown)

    def _sun(self, cr, x, y, r, now, colour, core, shown):
        self._light(cr, x, y, r * 1.35, colour, (0.35 + 0.4 * self.power) * shown)
        cr.arc(x, y, r, 0, math.tau)
        sun = cairo.LinearGradient(0, y - r, 0, y + r)
        sun.add_color_stop_rgba(0, *colour, 0.95 * shown)
        sun.add_color_stop_rgba(1, *(0.35 * c for c in colour), 0.75 * shown)
        cr.set_source(sun)
        cr.fill()
        start = self.flow * 0.10
        for k in range(5):  # the hairs of the brush
            far, long = r + 7 + 2.1 * k, 5.2 - 0.23 * k
            cr.set_line_width(2.6 - 0.3 * k)
            for i in range(26):
                a = start + long * i / 26
                cr.new_sub_path()
                cr.arc(x, y, far + 1.2 * math.sin(3 * a + k), a, a + long / 26 + 0.02)
                cr.set_source_rgba(*(self.INK if k % 2 else colour), (1 - i / 26) ** 0.7 * 0.9 * shown)
                cr.stroke()

    @staticmethod
    def _print_dots(cr, x, y, reach, now, colour, alpha):
        """Dots as in a printed poster: rings of them swell and run outwards."""
        for row in range(-7, 8):
            for i in range(-int(reach / 13), int(reach / 13) + 1):
                px, py = 13 * i + 6.5 * (row % 2), 13 * row
                far = math.hypot(px * 0.36, py) / 100
                if far < 1:
                    size = 4.6 * (1 - far) ** 0.6 * (0.45 + 0.55 * math.sin(far * 9 - now * 5)) * alpha
                    if size > 0.4:
                        cr.new_sub_path()
                        cr.arc(x + px, y + py, size, 0, math.tau)
        cr.set_source_rgba(*colour, min(1.0, 0.3 + 0.6 * alpha))
        cr.fill()

    def _ribbons(self, cr, front, colour, core, shown):
        """One white and one black stream wind around each other along the whole item."""
        start, end = self.span(self.theme)
        reach, n = end - start, 120
        for k in range(2):
            run = []
            for i in range(n + 1):
                u = i / n
                turn = u * 15 - self.flow * 0.9 + k * math.pi
                seen = math.cos(turn) * (1 if front else -1) > -0.15 and abs(u - 0.5) * reach > self.DISC + 8
                if seen:
                    size = (12 + 17 * self.power) * math.sin(math.pi * u) ** 0.5
                    run.append((start + reach * u, self.AXIS + size * math.sin(turn)))
                if run and (not seen or i == n):
                    if len(run) > 1:
                        self._stream(cr, run, k == 1, colour, core, (0.35 + 0.65 * self.power) * shown)
                    run = []

    @classmethod
    def _stream(cls, cr, points, dark, colour, core, alpha, width=2.0):
        """A brush stroke with an edge of the other colour, so it shows on any background."""
        cr.move_to(*points[0])
        for p in points[1:]:
            cr.line_to(*p)
        body, edge = (cls.INK, core) if dark else (core, cls.INK)
        for w, c, a in ((width * 4, colour, 0.22), (width + 1.6, edge, 0.75), (width, body, 1)):
            cr.set_line_width(w)
            cr.set_source_rgba(*c, a * alpha)
            cr.stroke_preserve()
        cr.new_path()

    @classmethod
    def _sign(cls, cr, which, x, y, turn, alpha, core):
        """One of the eight signs: three lines, whole or broken."""
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn)
        for row in range(3):
            whole = which >> row & 1
            for a, b in ((-8, 8),) if whole else ((-8, -1.8), (1.8, 8)):
                cls._stream(cr, [(a, (row - 1) * 5), (b, (row - 1) * 5)], False, core, core, alpha, 1.7)
        cr.restore()

    def _in_front(self, cr, colour, core, now, since):
        style, shown = self.theme.style, ease(since / 0.5)
        if self.hue == "violet":
            self._orbit(cr, True, colour, core, shown)
        if style == "void":  # runes rise out of the pages
            for i in range(12):
                up = (now * 0.42 + i * 0.618) % 1
                lit = math.sin(math.pi * up) * (0.4 + 0.6 * self.power) * shown
                x = self.CUT + (-1, 1)[i % 2] * (28 + 19 * (i // 2)) + 5 * math.sin(now * 2 + i)
                self._rune(cr, i, x, self.AXIS + 8 - 82 * up, 6.5, colour, core, lit, 0.2 * math.sin(now * 1.7 + i))
        elif style == "tide":  # the whale blows
            blow = max(0.0, math.sin(now * 1.5)) ** 0.7 * (0.35 + 0.65 * self.power) * shown
            x, y = self.OX + 208, self.OY + 47
            for k in range(-3, 4):
                high, out = 40 * blow * (1 - 0.09 * abs(k)), 9 * k * blow
                points = [(x + out * u * u + out * u, y - high * math.sin(math.pi * 0.72 * u)) for u in (j / 8 for j in range(9))]
                if blow > 0.05:
                    self._glow_line(cr, points, colour, core, 0.8 * blow, 1.1)
        elif style == "fire":  # the eyes of the dragon burn, and so does its breath
            for side in (-1, 1):
                self._light(cr, self.CUT + side * 18, self.AXIS - 7, 9 + 9 * self.power, core, (0.4 + 0.5 * self.power) * shown)
            for k in range(9):
                go = (now * 1.5 + k / 9) % 1
                out = 0.5 * math.sin(k * 2.4) * go
                self._light(cr, self.CUT + 46 * out, self.AXIS + 34 + 58 * go, 5 + 15 * go, core if go < 0.35 else colour,
                            0.75 * (1 - go) * self.power * shown)
        elif style == "bloom":  # the eyes of the mask burn
            for side in (-1, 1):
                x = self.CUT + side * 20
                self._light(cr, x, self.AXIS + 21, 12 + 12 * self.power, colour, (0.5 + 0.5 * self.power) * shown)
                self._glow_line(cr, [(x + side * 7, self.AXIS + 18), (x - side * 8, self.AXIS + 24)], colour, core,
                                (0.5 + 0.5 * self.power) * shown, 1.6)
        elif style == "balance":
            self._ribbons(cr, True, colour, core, shown)
        elif style == "frost":  # it glints here and there
            for k in range(5):
                x = now * 1.3 + k * 0.37
                rng = random.Random(int(x) * 7 + k)
                glint = math.sin(math.pi * (x % 1)) ** 4 * (0.4 + 0.6 * self.power) * shown
                self._star(cr, self.CUT + rng.uniform(-105, 105), self.AXIS + rng.uniform(-78, 12), 13 * glint, core, glint)

    RUNES = ("0,2 0,0 2,1", "0,0 0,2|0,0 2,.7|0,.9 2,1.6", "0,0 2,2|2,0 0,2", "1,0 1,2|0,.5 1,0 2,.5",
             "0,0 0,2|2,0 2,2|0,.6 2,1.4", "2,0 0,1 2,2", "0,2 1,0 2,2|.5,1.2 1.5,1.2", "1,0 2,1 1,2 0,1 1,0")

    @classmethod
    def _rune(cls, cr, which, x, y, size, colour, core, alpha, turn=0.0):
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn)
        for line in cls.RUNES[which % len(cls.RUNES)].split("|"):
            cls._glow_line(cr, [((float(a) - 1) * size * 0.72, (float(b) - 1) * size)
                                for a, b in (p.split(",") for p in line.split())], colour, core, alpha, 1.1)
        cr.restore()

    @classmethod
    def _sigil(cls, cr, x, y, r, turn, colour, core, alpha):
        """A magic circle: two rings, a star of two triangles, and runes between the rings."""
        ring = lambda radius, n=48: [(x + radius * math.cos(math.tau * i / n), y + radius * math.sin(math.tau * i / n))  # noqa: E731
                                     for i in range(n + 1)]
        for radius, width in ((r, 1.2), (r * 0.76, 0.9)):
            cls._glow_line(cr, ring(radius), colour, core, alpha, width)
        for k in range(2):
            cls._glow_line(cr, [(x + r * 0.76 * math.cos(a), y + r * 0.76 * math.sin(a)) for a in
                                (-turn * 1.6 + k * math.pi / 3 + i * math.tau / 3 for i in range(4))], colour, core, alpha * 0.8, 0.8)
        for i in range(8):
            a = turn + i * math.tau / 8
            cls._rune(cr, i, x + r * 0.88 * math.cos(a), y + r * 0.88 * math.sin(a), r * 0.07, colour, core, alpha, a + math.pi / 2)

    @staticmethod
    def _ripple(cr, x, y, r, colour, core, alpha):
        cr.save()
        cr.translate(x, y)
        cr.scale(1, 0.42)
        cr.new_sub_path()
        cr.arc(0, 0, r, 0, math.tau)
        cr.restore()
        for width, a, c in ((5, 0.25, colour), (1.2, 0.8, core)):
            cr.set_line_width(width)
            cr.set_source_rgba(*c, a * max(0.0, alpha))
            cr.stroke_preserve()
        cr.new_path()

    def _flames(self, cr, colour, core, shown):
        """Tongues of fire along the back of the dragon."""
        start, end = self.span(self.theme)
        n, reach = 38, end - start
        for size, c, a in ((1.0, colour, 0.5), (0.55, core, 0.75)):
            for i in range(n):
                u = (i + 0.5) / n
                lick = 0.55 + 0.45 * math.sin(self.flow * 1.9 + i * 1.7) * math.sin(self.flow * 1.13 + i * 0.6)
                high = (15 + 46 * self.power) * lick * math.sin(math.pi * min(1, u * 0.9 + 0.08)) ** 0.5 * size * shown
                x, wide = start + reach * u, 11 * (0.6 + 0.4 * size)
                y = self.AXIS + 8 - min(self._back(x - 5), self._back(x), self._back(x + 5))  # its foot is behind the item
                high = min(high, max(0, y - 14))
                sway = 7 * math.sin(self.flow * 1.3 + i * 0.9) + high * 0.22
                fire = cairo.LinearGradient(0, y - 8, 0, y - 10 - high)
                fire.add_color_stop_rgba(0, *c, a)
                fire.add_color_stop_rgba(1, *colour, 0)
                cr.move_to(x - wide, y)
                cr.curve_to(x - wide, y - high * 0.5, x + sway * 0.3, y - high * 0.6, x + sway, y - 10 - high)
                cr.curve_to(x + wide * 0.8 + sway * 0.3, y - high * 0.5, x + wide, y - high * 0.3, x + wide, y)
                cr.close_path()
                cr.set_source(fire)
                cr.fill()

    def _crystals(self, cr, colour, core, shown):
        """Ice grows out of the branch, longer while you speak."""
        start, end = self.span(self.theme)
        rng, reach = random.Random(5), end - start - 20
        for i in range(34):
            side, x = (-1, 1)[i % 2], start + 10 + reach * (i + rng.random()) / 34
            long = rng.uniform(9, 30) * (0.45 + 0.85 * self.power) * shown
            lean, wide = rng.uniform(-0.75, 0.15) * long, rng.uniform(2.2, 4.6)
            y = self.AXIS + side * 6
            tip = (x + lean, y + side * (long + 5))
            for a, b, c, alpha in ((x - wide, x, core, 0.62), (x, x + wide, colour, 0.55)):  # two sides of the crystal
                cr.move_to(a, y)
                cr.line_to(*tip)
                cr.line_to(b, y)
                cr.close_path()
                cr.set_source_rgba(*c, alpha)
                cr.fill()

    @staticmethod
    def _star(cr, x, y, r, core, alpha):
        for a in (0, math.pi / 2):
            for side in (-1, 1):
                dx, dy = side * math.cos(a), side * math.sin(a)
                cr.move_to(x + dx * r, y + dy * r)
                cr.line_to(x - dy * 1.1, y + dx * 1.1)
                cr.line_to(x + dy * 1.1, y - dx * 1.1)
                cr.close_path()
        cr.set_source_rgba(*core, alpha)
        cr.fill()

    def _impact(self, cr, since, flash, colour, core):
        """The blow of the halves meeting."""
        x, y, style = self.CUT, self.AXIS, self.theme.style
        self._light(cr, x, y, 30 + (150 if style == "fire" else 90) * ease(since / 0.4), core, 0.95 * flash)
        if style == "void":
            self._sigil(cr, x, y, 16 + 150 * since, since * 5, colour, core, 1.2 * flash)
        elif style == "tide":
            for k in range(4):
                self._ripple(cr, x, y, max(1, 14 + 330 * since - 26 * k), colour, core, 1.3 * flash)
        elif style == "frost":  # it cracks like ice
            rng = random.Random(3)
            for i in range(12):
                a = math.tau * i / 12 + rng.uniform(-0.15, 0.15)
                far = min(1, since / 0.12) * rng.uniform(50, 120)
                points = [(x + far * k / 4 * math.cos(a) + rng.uniform(-4, 4) * (k > 0),
                           y + 0.72 * far * k / 4 * math.sin(a) + rng.uniform(-4, 4) * (k > 0)) for k in range(5)]
                self._glow_line(cr, points, colour, core, flash, 1.2)
        elif style == "balance":  # the sign itself grows and fades
            self._yinyang(cr, x, y, self.DISC + 190 * since, 3 * since, 0.55 * flash)
        elif style == "bloom":  # two cuts of a blade, one after the other
            for k, slope in enumerate((0.32, -0.32)):
                go = (since - 0.07 * k) / 0.12
                if go > 0:
                    far, thick = 330 * min(1, go), 7 * flash
                    for wide, c in ((thick * 2.2, colour), (thick, core)):
                        cr.move_to(x - far, y - far * slope)
                        cr.line_to(x, y + wide * 0.5)
                        cr.line_to(x + far, y + far * slope)
                        cr.line_to(x, y - wide * 0.5)
                        cr.close_path()
                        cr.set_source_rgba(*c, min(1, 1.3 * flash))
                        cr.fill()
        elif style == "rise":  # a comic "pow"
            size = 0.55 + 0.6 * ease(since / 0.18)
            for grow, c in ((1.0, (0.06, 0.05, 0.03)), (0.93, colour), (0.7, core)):
                for i in range(28):
                    a = math.tau * i / 28
                    r = (104 if i % 2 else 66 + 9 * (i % 3)) * size * grow
                    (cr.line_to if i else cr.move_to)(x + 1.9 * r * math.cos(a), y + 0.95 * r * math.sin(a))
                cr.close_path()
                cr.set_source_rgba(*c, 0.8 * flash)
                cr.fill()
            for side in (-1, 1):
                flash_shape(cr, x + side * (150 + 240 * since), y - 40, 34)
                cr.set_source_rgba(*core, flash)
                cr.fill()
        else:
            cr.save()  # a ring of force
            cr.translate(x, y)
            cr.scale(1, 0.55)
            cr.new_sub_path()
            cr.arc(0, 0, 14 + 210 * since, 0, math.tau)
            cr.restore()
            cr.set_line_width(2 if style == "storm" else 5)
            cr.set_source_rgba(*colour, 0.8 * flash)
            cr.stroke()

    def paint(self, cr):
        """Draws the sword on a see-through window."""
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        now = time.time()
        self.hue = "violet" if self.accent == self.VIOLET else "red"
        colour, core = self.theme.colours[self.hue]
        joined = self.gap < 0.5
        since = now - self.hit_at if self.hit_at else 9.0
        flash = math.exp(-6 * since)
        cr.push_group()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.save()
        if since < 0.4:  # the blow of the halves meeting
            cr.translate(3 * flash * math.sin(since * 70), 2 * flash * math.cos(since * 55))

        self._halves(cr, "glow", 0.3 + 0.55 * self.power + 0.1 * math.sin(now * 3) + 0.4 * flash)
        if joined:
            self._behind(cr, colour, core, now, since)
            self._strands(cr, False, colour, core)
        self._halves(cr, "sword", 1)
        if joined:
            sword = self.art[self.hue]["sword"][0]
            # A wave of light runs from the right to the left, on the sword only
            start, end = self.span(self.theme)
            x = end + 50 - (self.flow * 0.11 % 1) * (end - start + 110)
            g = cairo.LinearGradient(x - 55, 0, x + 55, 0)
            g.add_color_stop_rgba(0, *colour, 0)
            g.add_color_stop_rgba(0.4, *core, 0.25 + 0.5 * self.power)
            g.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(g)
            cr.mask_surface(sword, 0, 0)
            self._strands(cr, True, colour, core)
            self._in_front(cr, colour, core, now, since)
        beat = 0.5 + 0.5 * math.sin(now * 4.5)
        for x, r in self.gems(self.theme):
            cr.save()
            if not joined:
                self.half(cr, 1 if x >= self.CUT else -1)
            self._light(cr, x, self.AXIS, r * (0.8 + 0.5 * self.power), core,
                        0.2 + 0.2 * beat + 0.4 * self.power)
            cr.restore()
        if not joined:  # the broken ends glow
            for side in (-1, 1):
                cr.save()
                self.half(cr, side)
                self._light(cr, self.CUT, self.AXIS, 26, colour, 0.75)
                cr.restore()
        for bolt in self.bolts:
            self._glow_line(cr, bolt, colour, core, 0.85, 1.1)
        if since < 0.6:
            self._impact(cr, since, flash, colour, core)
        if self.mode == "error":  # only problems need words; the sword itself shows the rest
            self.engrave(cr, colour, core)
        self.sparks.draw(cr, colour, core)
        cr.restore()
        cr.pop_group_to_source()
        cr.paint_with_alpha(ease(self.vis))


def diamond(cr, x, y, rx, ry):
    cr.move_to(x, y - ry)
    cr.line_to(x + rx, y)
    cr.line_to(x, y + ry)
    cr.line_to(x - rx, y)
    cr.close_path()


def small_mark(cr, x, y, size, theme):
    """One of the stones that show it is thinking; a dot in calm themes. Fills it."""
    if theme.calm:
        cr.new_sub_path()
        cr.arc(x, y, 0.75 * size, 0, 2 * math.pi)
    else:
        diamond(cr, x, y, size, 1.5 * size)
    cr.fill()


def draw_gem(cr, cx, cy, r, glow=0.0, room=None, theme=SwordArt.theme):
    """The AI mark: a cut gem in a steel setting, like the one in the sword.
    glow (0..1) adds a soft halo that fits within room (the radius available). Calm themes have a plain dot."""
    if theme.calm:
        cr.set_source_rgba(*theme.ask[0], 1 - 0.55 * glow)
        cr.arc(cx, cy, r * 0.5, 0, 2 * math.pi)
        cr.fill()
        return
    if glow > 0:
        SwordArt._light(cr, cx, cy, room or r * 1.6, theme.ask[0], 0.7 * glow)
    w = r * 0.74
    diamond(cr, cx, cy, w * 1.32, r * 1.26)
    steel = cairo.LinearGradient(cx - r, cy - r, cx + r, cy + r)
    steel.add_color_stop_rgb(0, 0.80, 0.78, 0.86)
    steel.add_color_stop_rgb(0.5, 0.30, 0.28, 0.36)
    steel.add_color_stop_rgb(1, 0.56, 0.54, 0.64)
    cr.set_source(steel)
    cr.fill()
    facets = (((0, -r), (w, 0), (0.60, 0.36, 1.0)), ((w, 0), (0, r), (0.33, 0.13, 0.72)),
              ((0, r), (-w, 0), (0.44, 0.20, 0.88)), ((-w, 0), (0, -r), (0.80, 0.66, 1.0)))
    for (x1, y1), (x2, y2), colour in facets:
        cr.move_to(cx, cy)
        cr.line_to(cx + x1, cy + y1)
        cr.line_to(cx + x2, cy + y2)
        cr.close_path()
        cr.set_source_rgb(*theme.rgb(*colour, boost=1.35))
        cr.fill()
    diamond(cr, cx, cy, w * 0.42, r * 0.42)
    cr.set_source_rgba(*theme.rgb(0.93, 0.87, 1), 0.75 + 0.25 * glow)
    cr.fill()


class CardArt:
    """The frame of the answer box, with the sword on top and Rush. The window it is mixed into has:
    busy, failed, answer, gap, t0, done_at, hit_at, mood_at, closing, shown, art, rush, _cut_x() and animated()."""

    WIDTH = 540  # the card, without its shadow
    PAD = 16     # see-through room around the card for the shadow
    LIFT = 70    # more of it above, for the sword that sticks out and Rush, who stands on it
    RAISE = {"dragon": 17}  # its head would hang over the question
    RUSH_X = -76  # where he stands, from the middle of the box: on the blade, left of the cut
    BLADE = 0.56  # size of the sword compared with the listening box
    BELOW = 0    # more room below it
    SIDE = 58    # more room left and right, for the halves when they are apart
    peek = False  # a drop was clicked: show the question while the AI thinks
    APART = 34   # how far each half is from its place while the AI thinks
    JOIN = 0.5   # seconds for the halves to snap together
    theme = SwordArt.theme

    def dress(self, theme):
        """Puts on a theme. The window loads self.art, the sword in its colours, itself."""
        self.theme, self.sparks = theme, Sparks(theme.style)
        self.rush.wear(theme.rush)
        self.drop = Drop() if theme.calm else None  # the calm box is a tile of glass at the top of the screen
        if theme.calm:  # it starts at the very top of its window, with nothing above it
            self.WIDTH, self.SIDE, self.LIFT, self.BELOW = 600, Drop.ROOM - self.PAD, 4 - self.PAD, Drop.ROOM - 20
        else:
            self.WIDTH, self.SIDE, self.LIFT, self.BELOW = CardArt.WIDTH, CardArt.SIDE, CardArt.LIFT, CardArt.BELOW

    def hangs(self):
        """True while the calm box is a drop: the AI thinks, and nobody clicked on it to see the question."""
        return self.busy and not self.answer and not self.peek

    def move_drop(self, dt, height):
        """height: of the tile. Returns True while the glass moves."""
        return self.drop.step(dt, "gone" if self.closing else "hang" if self.hangs() else "tile", self.WIDTH, height, self.animated())

    def _cut_line(self, height):
        cut = self._cut_x()
        return [(cut + (-1) ** i * (4 + 5 * (i * 7 % 3)), y) for i, y in enumerate(range(0, height + 24, 24))]

    def move_halves(self, now, dt):
        """Moves the two halves and what flies off the sword. Returns True at the moment the halves meet."""
        if self.animated():
            if self.busy:
                self.sparks.rise(dt, 0.45, *SwordArt.span(self.theme), SwordArt.AXIS, True)
            self.sparks.step(dt, SwordArt.AXIS)
        if self.closing:
            pass  # _fade moves the halves
        elif self.apart:  # they hover, and strain towards each other now and then
            t = now - self.t0
            rest = self.APART + 2.5 * math.sin(t * 2.1) - 7 * max(0.0, math.sin(t * 1.3)) ** 8
            self.gap += (rest - self.gap) * min(1.0, dt * 5)
        elif self.gap > 0:
            x = (now - self.join_t0) / self.JOIN
            self.gap = self.join_from * (1 - x ** 3) if x < 1 else 0.0
            if x >= 1:
                self.hit_at = now
                if self.animated():
                    self.sparks.burst(SwordArt.CUT, SwordArt.AXIS)
                return True
        return False

    def paint_halves(self, cr, picture, W, H):
        """The box in two halves. picture: a cairo pattern of the whole box."""
        line = self._cut_line(H)
        colour, core = self.theme.ask
        cr.push_group()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        top, bottom = self.LIFT + self.PAD, H - self.PAD - 4
        for side, dx in ((0, -self.gap), (W, self.gap)):
            cr.save()
            cr.translate(dx, 0)
            cr.move_to(side, 0)
            for point in line:
                cr.line_to(*point)
            cr.line_to(side, H + 24)
            cr.close_path()
            cr.clip()
            cr.set_source(picture)
            cr.paint()
            cr.restore()
            cr.save()  # the broken edge glows
            cr.rectangle(0, top - 6, W, bottom - top + 12)
            cr.clip()
            SwordArt._glow_line(cr, [(x + dx, y) for x, y in line], colour, core, 0.75, 1.5)
            cr.restore()
        if self.gap > 3 and not self.closing:  # lightning between the halves
            cut = self._cut_x()
            for _ in range(3):
                y = random.uniform(top + 6, bottom - 6)
                SwordArt._glow_line(cr, SwordArt._bolt(cut - self.gap, y, cut + self.gap, y + random.uniform(-14, 14)),
                                      colour, core, random.uniform(0.4, 0.9), 1)
        cr.pop_group_to_source()
        cr.paint_with_alpha(self.shown)

    def _move_rush(self, dt, now):
        """What Rush does on the sword follows what the AI is doing."""
        if self.failed:
            mood = "sad"
        elif self.busy:
            mood = "write" if self.answer else "think"
        else:
            mood = "done" if self.answer else self.rush.mood
        if mood != self.rush.mood or self.mood_at < self.t0:
            self.mood_at = now
        self.rush.step(dt, mood, now - self.mood_at, self.gap > 2, not self.animated())

    def paint_frame(self, cr, x, y, w, h):
        """The steel frame, its running energy, the sword and Rush. x, y, w, h: the box. Nothing in calm themes."""
        if self.theme.calm:
            return
        now = time.time()
        colour, core = self.theme.ask
        since = now - self.done_at
        flash = math.exp(-3.5 * since) if not self.busy and since < 1.2 else 0.0
        if now - self.hit_at < 1.2:
            flash = max(flash, math.exp(-4 * (now - self.hit_at)))
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        # A thin second line inside the edge, with cut corners
        i, c = 5.5, 13
        cr.move_to(x + i + c, y + i)
        for px, py in ((w - i - c, i), (w - i, i + c), (w - i, h - i - c), (w - i - c, h - i),
                       (i + c, h - i), (i, h - i - c), (i, i + c)):
            cr.line_to(x + px, y + py)
        cr.close_path()
        cr.set_line_width(1)
        cr.set_source_rgba(*self.theme.rgb(0.62, 0.56, 0.76), 0.30 + 0.5 * flash)
        cr.stroke()

        if flash > 0.02:  # the answer is ready: the whole edge lights up
            for width, alpha in ((9, 0.16), (4, 0.4), (1.5, 0.9)):
                cr.rectangle(x + 0.5, y + 0.5, w - 1, h - 1)
                cr.set_line_width(width)
                cr.set_source_rgba(*(core if width < 2 else colour), alpha * flash)
                cr.stroke()
        if self.busy:
            self._draw_runners(cr, x, y, w, h, colour, core, now - self.t0)

        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
            cr.save()  # a thorn on each corner
            cr.translate(cx, cy)
            cr.scale(sx, sy)
            cr.move_to(-6, -6)
            cr.curve_to(4, -4, 16, -3, 32, 1)
            cr.curve_to(20, 2, 13, 5, 9, 9)
            cr.curve_to(5, 13, 2, 20, 1, 32)
            cr.curve_to(-3, 16, -4, 4, -6, -6)
            cr.close_path()
            steel = cairo.LinearGradient(-6, -6, 14, 14)
            steel.add_color_stop_rgb(0, 0.86, 0.84, 0.92)
            steel.add_color_stop_rgb(0.45, 0.42, 0.40, 0.50)
            steel.add_color_stop_rgb(1, 0.16, 0.15, 0.20)
            cr.set_source(steel)
            cr.fill_preserve()
            cr.set_line_width(0.8)
            cr.set_source_rgba(0.05, 0.04, 0.07, 0.9)
            cr.stroke()
            cr.restore()

        beat = 0.5 + 0.5 * math.sin(now * 4) if self.busy else flash
        mx, my = x + w / 2, y + h - 0.5  # a gem in the middle of the bottom edge
        for side in (-1, 1):
            cr.move_to(mx + side * 5, my - 4)
            cr.line_to(mx + side * 46, my)
            cr.line_to(mx + side * 5, my + 4)
            cr.close_path()
            cr.set_source_rgb(0.50, 0.47, 0.58)
            cr.fill()
        draw_gem(cr, mx, my, 7.5, beat, 16, self.theme)
        if self.art:
            y -= self.RAISE.get(self.theme.item, 0)
            self._draw_sword(cr, x + w / 2, y, colour, core, beat, flash, now)
        self.rush.draw(cr, x + w / 2 + self.RUSH_X, y - SwordArt.perch(self.theme) * self.BLADE if self.art else y, beat)
        met = now - self.hit_at
        if met < 0.8 and self.gap < 0.5:  # the halves have just met: light along the cut
            power = math.exp(-5 * met)
            cr.rectangle(x, y, w, h)
            cr.clip()
            SwordArt._glow_line(cr, self._cut_line(int(y + h + self.PAD + 4)), colour, core, power, 2.2)
            SwordArt._light(cr, self._cut_x(), y + h / 2, 48, core, 0.6 * power)
        cr.restore()

    @staticmethod
    def _draw_runners(cr, x, y, w, h, colour, core, t):
        """Two lights that chase each other around the edge, with fading tails."""
        cr.set_line_cap(cairo.LINE_CAP_BUTT)  # round ends would overlap and look dotted
        around = 2 * (w + h)

        def spot(d):
            d %= around
            if d < w:
                return x + d, y
            if d < w + h:
                return x + w, y + d - w
            if d < 2 * w + h:
                return x + 2 * w + h - d, y + h
            return x, y + around - d

        for k in range(2):
            front = t * 430 + k * around / 2
            for n in range(20):
                alpha = (1 - n / 20) ** 1.6
                ends = spot(front - n * 9), spot(front - (n + 1) * 9)
                for width, strength, tint in ((7, 0.20, colour), (3, 0.55, colour), (1.3, 1, core)):
                    cr.move_to(*ends[0])
                    if ends[0][0] != ends[1][0] and ends[0][1] != ends[1][1]:  # around a corner
                        cr.line_to(x if min(ends[0][0], ends[1][0]) < x + w / 2 else x + w,
                                   y if min(ends[0][1], ends[1][1]) < y + h / 2 else y + h)
                    cr.line_to(*ends[1])
                    cr.set_line_width(width)
                    cr.set_source_rgba(*tint, strength * alpha)
                    cr.stroke()

    def _draw_sword(self, cr, cx, cy, colour, core, beat, flash, now):
        """The sword along the top edge. _draw_halves cuts it together with the box."""
        k = self.BLADE
        ox, oy = cx - SwordArt.middle(self.theme) * k, cy - SwordArt.AXIS * k
        cut = ox + SwordArt.CUT * k
        met = now - self.hit_at
        hit = math.exp(-6 * met) if met < 1.2 and self.gap < 0.5 else 0.0
        for kind, alpha in (("glow", min(1.0, 0.30 + 0.45 * beat + 0.4 * hit + 0.3 * flash)), ("sword", 1)):
            cr.set_source_surface(self.art[kind][0], ox, oy)
            cr.paint_with_alpha(alpha)
        if self.theme.item == "yinyang":  # it turns while the AI works
            turned = max(0.0, (now if self.busy else self.done_at) - self.t0)
            SwordArt._yinyang(cr, cut, cy, SwordArt.DISC * k, -1.3 * turned)
        if hit > 0.02:
            SwordArt._light(cr, cut, cy, 22 + 60 * (1 - hit), core, hit)
        for gem, r in SwordArt.gems(self.theme):
            SwordArt._light(cr, ox + gem * k, cy, r * k * (0.9 + 0.5 * beat), core, 0.25 + 0.45 * beat)
        if self.busy:  # light runs down the blade while the AI works
            start, end = SwordArt.span(self.theme)
            at = ox + (end + 50 - (now * 0.55 % 1) * (end - start + 110)) * k
            shine = cairo.LinearGradient(at - 34, 0, at + 34, 0)
            shine.add_color_stop_rgba(0, *colour, 0)
            shine.add_color_stop_rgba(0.5, *core, 0.7)
            shine.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(shine)
            cr.mask_surface(self.art["sword"][0], ox, oy)
        cr.save()
        cr.translate(ox, oy)
        cr.scale(k, k)
        self.sparks.draw(cr, colour, core)
        cr.restore()
