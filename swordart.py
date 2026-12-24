"""Everything that is drawn with cairo: the sword, the frame of the answer box and the wave of light.

These classes know nothing about windows, so the Ubuntu version (dictate.py, GTK) and the macOS and
Windows version (desktop.py, Qt) share them.
"""
import math
import os
import random
import time

import cairo
import numpy as np

from core import HERE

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
    COLOURS = {"red": ((1, 0.10, 0.16), (1, 0.62, 0.58)), "violet": ((0.55, 0.30, 1), (0.85, 0.76, 1))}

    effects = None

    def reset(self):
        self.join_t0 = 0.0
        self.join_from = self.gap = 0.0
        self.hit_at = None            # when the halves met
        self.power = 0.0              # 0..1, how strongly the energy surges
        self.flow = 0.0               # how far the energy has travelled
        self.bits = []                # sparks and embers: [x, y, vx, vy, age, life, size]
        self.bolts, self.bolts_at = [], 0.0

    def start_join(self):
        """It appears: the halves fly together."""
        self.join_from = max(self.gap, 24) if self.closing else self.SPLIT
        self.join_t0, self.hit_at = time.time(), None
        if not self.closing:
            self.bits, self.power = [], 0.0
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
        edge = [(9, 0), (9, self.AXIS - 18), (-5, self.AXIS - 8), (5, self.AXIS - 2),
                (-8, self.AXIS + 6), (3, self.AXIS + 11), (-6, self.AXIS + 20), (-6, self.H)]
        side = 0 if left else self.W
        cr.move_to(side, 0)
        for x, y in edge:
            cr.line_to(self.CUT + x, y)
        cr.line_to(side, self.H)
        cr.close_path()

    @classmethod
    def _load(self, name, size=1.0):
        """The sword and its glow, size times as big as in the window: {"sword": (whole, left half, right half), "glow": ...}"""
        art = {}
        for kind in ("sword", "glow"):
            png = cairo.ImageSurface.create_from_png(os.path.join(HERE, "assets", f"{kind}-{name}.png"))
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
                for _ in range(26):
                    angle, speed = random.uniform(0, 2 * math.pi), random.uniform(60, 260)
                    self.bits.append([self.CUT, self.AXIS, speed * math.cos(angle), speed * math.sin(angle) * 0.7,
                                      0.0, random.uniform(0.25, 0.6), random.uniform(1, 2.2)])
        voice = min(1.0, self.recorder.level)
        want = {"listening": 0.28 + 0.72 * voice, "working": 0.6}.get(self.mode, 0.15)
        self.power += (want - self.power) * min(1.0, dt * (14 if want > self.power else 4))
        self.flow += dt * (3 + 7 * self.power)
        # Embers rise from the blade
        if self.hit_at and not self.closing and len(self.bits) < 40 and random.random() < dt * 34 * self.power:
            self.bits.append([random.uniform(self.TIP + 20, self.GEMS[0][0]), self.AXIS + random.uniform(-12, 4),
                              random.uniform(-14, 14), random.uniform(-52, -22), 0.0,
                              random.uniform(0.5, 1.1), random.uniform(0.8, 1.7)])
        for b in self.bits:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += dt
        self.bits = [b for b in self.bits if b[4] < b[5]]
        # Lightning: new shapes many times a second
        if now - self.bolts_at > 0.07:
            self.bolts_at = now
            self.bolts = []
            if self.hit_at and self.animated():
                for _ in range(3):
                    if random.random() < self.power * 0.8:
                        x = random.uniform(self.TIP + 10, self.GUARD - 90)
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
        reach = self.GUARD + 10 - self.TIP
        for k in range(3):
            run = []
            for i in range(0, 73):
                u = i / 72
                turn = u * (15, 10.5, 19)[k] + self.flow * (1, 0.8, 1.25)[k] + k * 2.1
                # -0.15: both sides overlap a little, so no gap shows where they meet
                if math.cos(turn) * (1 if front else -1) > -0.15:
                    size = (13 + 15 * self.power) * math.sin(math.pi * min(1, u * 1.15 + 0.03)) ** 0.6 \
                        if u * 1.15 + 0.03 < 1 else 0
                    size *= 0.72 + 0.28 * math.sin(self.flow * 0.9 + u * 8 + k * 2)
                    run.append((self.TIP + reach * u, self.AXIS + size * math.sin(turn)))
                elif run:
                    self._strand(cr, run, colour, core)
                    run = []
            self._strand(cr, run, colour, core)

    def _strand(self, cr, run, colour, core):
        if len(run) > 1:
            self._glow_line(cr, run, colour, core, 0.25 + 0.7 * self.power, 1.5)

    def _halves(self, cr, kind, alpha):
        whole, left, right = self.art[self.hue][kind]
        for surf, dx in (((whole, 0),) if self.gap < 0.5 else ((left, -self.gap), (right, self.gap))):
            cr.set_source_surface(surf, dx, 0)
            cr.paint_with_alpha(min(1.0, alpha))

    def paint(self, cr):
        """Draws the sword on a see-through window."""
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        now = time.time()
        self.hue = "violet" if self.accent == self.VIOLET else "red"
        colour, core = self.COLOURS[self.hue]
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
            self._strands(cr, False, colour, core)
        self._halves(cr, "sword", 1)
        if joined:
            sword = self.art[self.hue]["sword"][0]
            # A wave of light runs from the gem to the tip, on the sword only
            x = self.GUARD + 60 - (self.flow * 0.11 % 1) * (self.GUARD + 120 - self.TIP)
            g = cairo.LinearGradient(x - 55, 0, x + 55, 0)
            g.add_color_stop_rgba(0, *colour, 0)
            g.add_color_stop_rgba(0.4, *core, 0.25 + 0.5 * self.power)
            g.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(g)
            cr.mask_surface(sword, 0, 0)
            self._strands(cr, True, colour, core)
        beat = 0.5 + 0.5 * math.sin(now * 4.5)
        for x, r in self.GEMS:
            self._light(cr, x + self.gap, self.AXIS, r * (0.8 + 0.5 * self.power), core,
                        0.2 + 0.2 * beat + 0.4 * self.power)
        if not joined:  # the broken ends glow
            for side in (-1, 1):
                self._light(cr, self.CUT + side * self.gap, self.AXIS, 26, colour, 0.75)
        for bolt in self.bolts:
            self._glow_line(cr, bolt, colour, core, 0.85, 1.1)
        if since < 0.6:
            self._light(cr, self.CUT, self.AXIS, 30 + 90 * ease(since / 0.4), core, 0.95 * flash)
            cr.save()  # a ring of force
            cr.translate(self.CUT, self.AXIS)
            cr.scale(1, 0.55)
            cr.arc(0, 0, 14 + 210 * since, 0, 2 * math.pi)
            cr.restore()
            cr.set_line_width(2)
            cr.set_source_rgba(*colour, 0.8 * flash)
            cr.stroke()
        if self.mode == "error":  # only problems need words; the sword itself shows the rest
            self.engrave(cr, colour, core)
        for x, y, _vx, _vy, age, life, size in self.bits:
            left = 1 - age / life
            cr.set_source_rgba(*colour, 0.35 * left)
            cr.arc(x, y, size * 2.2, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(*core, left)
            cr.arc(x, y, size * 0.9, 0, 2 * math.pi)
            cr.fill()
        cr.restore()
        cr.pop_group_to_source()
        cr.paint_with_alpha(ease(self.vis))


def diamond(cr, x, y, rx, ry):
    cr.move_to(x, y - ry)
    cr.line_to(x + rx, y)
    cr.line_to(x, y + ry)
    cr.line_to(x - rx, y)
    cr.close_path()


def draw_gem(cr, cx, cy, r, glow=0.0, room=None):
    """The AI mark: a cut violet gem in a steel setting, like the one in the sword.
    glow (0..1) adds a soft halo that fits within room (the radius available)."""
    if glow > 0:
        SwordArt._light(cr, cx, cy, room or r * 1.6, (0.55, 0.30, 1), 0.7 * glow)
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
        cr.set_source_rgb(*colour)
        cr.fill()
    diamond(cr, cx, cy, w * 0.42, r * 0.42)
    cr.set_source_rgba(0.93, 0.87, 1, 0.75 + 0.25 * glow)
    cr.fill()


class CardArt:
    """The frame of the answer box, with the sword on top and Rush. The window it is mixed into has:
    busy, failed, answer, gap, t0, done_at, hit_at, mood_at, closing, shown, art, rush, _cut_x() and animated()."""

    WIDTH = 540  # the card, without its shadow
    PAD = 16     # see-through room around the card for the shadow
    LIFT = 56    # more of it above, for the sword that sticks out and Rush, who stands on it
    RUSH_X = -76  # where he stands, from the middle of the box: on the blade, left of the cut
    BLADE = 0.56  # size of the sword compared with the listening box
    SIDE = 58    # more room left and right, for the halves when they are apart
    APART = 34   # how far each half is from its place while the AI thinks
    JOIN = 0.5   # seconds for the halves to snap together

    def _cut_line(self, height):
        cut = self._cut_x()
        return [(cut + (-1) ** i * (4 + 5 * (i * 7 % 3)), y) for i, y in enumerate(range(0, height + 24, 24))]

    def move_halves(self, now, dt):
        """Moves the two halves. Returns True at the moment they meet."""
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
                return True
        return False

    def paint_halves(self, cr, picture, W, H):
        """The box in two halves. picture: a cairo pattern of the whole box."""
        line = self._cut_line(H)
        colour, core = SwordArt.COLOURS["violet"]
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
        """The steel frame, its running energy, the sword and Rush. x, y, w, h: the box."""
        now = time.time()
        colour, core = SwordArt.COLOURS["violet"]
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
        cr.set_source_rgba(0.62, 0.56, 0.76, 0.30 + 0.5 * flash)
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
        draw_gem(cr, mx, my, 7.5, beat, 16)
        if self.art:
            self._draw_sword(cr, x + w / 2, y, colour, core, beat, flash, now)
        self.rush.draw(cr, x + w / 2 + self.RUSH_X, y - 4 if self.art else y, beat)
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
        ox, oy = cx - 419 * k, cy - SwordArt.AXIS * k  # 419: the middle of the sword in its picture
        cut = ox + SwordArt.CUT * k
        met = now - self.hit_at
        hit = math.exp(-6 * met) if met < 1.2 and self.gap < 0.5 else 0.0
        for kind, alpha in (("glow", min(1.0, 0.30 + 0.45 * beat + 0.4 * hit + 0.3 * flash)), ("sword", 1)):
            cr.set_source_surface(self.art[kind][0], ox, oy)
            cr.paint_with_alpha(alpha)
        if hit > 0.02:
            SwordArt._light(cr, cut, cy, 22 + 60 * (1 - hit), core, hit)
        for gem, r in SwordArt.GEMS:
            SwordArt._light(cr, ox + gem * k, cy, r * k * (0.9 + 0.5 * beat), core, 0.25 + 0.45 * beat)
        if self.busy:  # light runs down the blade while the AI works
            at = ox + (SwordArt.GUARD + 60 - (now * 0.55 % 1) * (SwordArt.GUARD + 60)) * k
            shine = cairo.LinearGradient(at - 34, 0, at + 34, 0)
            shine.add_color_stop_rgba(0, *colour, 0)
            shine.add_color_stop_rgba(0.5, *core, 0.7)
            shine.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(shine)
            cr.mask_surface(self.art["sword"][0], ox, oy)


class WaveArt:
    """A wave of coloured light over the whole screen, computed at a quarter of the size."""

    SMALL = 4
    TIME = 1.0  # seconds to cross the screen

    def spread(self, x, y, width, height, colour):
        """x, y: where it starts, on a screen of width x height."""
        self.w, self.h = math.ceil(width / self.SMALL), math.ceil(height / self.SMALL)
        down, across = np.ogrid[:self.h, :self.w]
        cx, cy = x / self.SMALL, y / self.SMALL
        self.far = np.sqrt((across - cx) ** 2 + (down - cy) ** 2).astype(np.float32) * self.SMALL
        self.reach = float(self.far.max()) + 60
        self.colour = colour

    def picture(self, x):
        """The wave when it has done x (0..1) of its way, as a small cairo picture."""
        front = self.reach * (1 - (1 - x) ** 1.6)
        d = self.far - front  # below 0: the wave has already passed here
        light = 0.50 * np.exp(-(d / np.where(d > 0, 20, 34)) ** 2)        # the crest
        light += np.where(d < 0, 0.24 * np.exp(np.minimum(d, 0) / 210), 0)  # the glow it leaves behind
        light += 0.16 * np.exp(-((d + 150) / 30) ** 2)                    # a smaller second ring
        light *= min(1.0, x * 12) * (1 - x) ** 0.8
        light += 0.07 * math.exp(-7 * x)                                  # the whole screen, for a blink
        r, g, b = self.colour
        pixels = np.empty((self.h, self.w, 4), np.uint8)  # blue, green, red, alpha; times alpha
        for i, c in enumerate((b, g, r, 1)):
            pixels[..., i] = light * (255 * c)
        self.pixels = pixels  # cairo uses this memory: keep it alive
        return cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_ARGB32, self.w, self.h)
