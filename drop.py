"""The glass of the answer box in the calm themes: a drop that hangs from the top edge of the screen while the AI thinks,
and flows out into a tile when the answer comes. Drawn with cairo for every system; the window puts its words on top.
"""
import math

import cairo


class Spring:
    def __init__(self, stiff, damp):
        self.stiff, self.damp, self.x, self.v = stiff, damp, 0.0, 0.0

    def go(self, to, dt):
        self.v += (self.stiff * (to - self.x) - self.damp * self.v) * dt
        self.x += self.v * dt

    def rest(self, at):
        self.x, self.v = float(at), 0.0


class Drop:
    HANG = 15, 43, 108  # half the width of its neck and of its belly, and how far down it reaches
    ROOM = 45           # see-through room it needs beside and below the tile: it clings to the edge, wobbles and has a shadow

    def __init__(self):
        self.neck, self.belly, self.tall = Spring(70, 12), Spring(95, 13), Spring(85, 11)
        self.words = 0.0    # 0..1: how much of the text on the tile shows
        self.t = 0.0
        self.where = "gone"

    def step(self, dt, where, width, height, animated=True):
        """where: "hang", "tile" or "gone". width, height: of the tile. Returns True while something moves."""
        self.t, self.where = self.t + dt, where
        neck, belly, tall = self.HANG
        aim = neck, belly, tall + 5 * math.sin(self.t * 3.2)
        if where == "tile":
            aim = width / 2, width / 2, height
        elif where == "gone" and self.belly.x < belly + 25:  # a tile first becomes a drop again
            aim = 0, 0, -4
        springs = self.neck, self.belly, self.tall
        if not animated:
            aim = (0, 0, 0) if where == "gone" else aim
            for spring, to in zip(springs, aim):
                spring.rest(to)
            self.words = float(where == "tile")
            return False
        for _ in range(4):
            for spring, to in zip(springs, aim):
                spring.go(to, dt / 4)
        want = 1.0 if where == "tile" and self.belly.x > width * 0.42 else 0.0
        self.words += (want - self.words) * min(1.0, dt * (9 if want else 16))
        if abs(want - self.words) < 0.01:
            self.words = want
        if where == "gone":
            if self.tall.x < 1.5:
                for spring in springs:
                    spring.rest(0)
                self.words = 0.0
                return False
            return True
        if where == "tile" and self.words == 1 and all(abs(s.x - to) < 0.4 and abs(s.v) < 4 for s, to in zip(springs, aim)):
            for spring, to in zip(springs, aim):
                spring.rest(to)
            return False
        return True

    def spread(self, width):
        """True once it is a tile, whose buttons can be used."""
        return self.where == "tile" and self.words > 0.95 and self.belly.x > width / 2 - 3

    def outline(self, cr, grow=0.0):
        """From the edge of the screen at y = 0, with its middle at x = 0."""
        neck, belly, h = (max(0.0, s.x) + grow for s in (self.neck, self.belly, self.tall))
        cling = min(30, h * 0.5)  # how far it holds on to the edge on both sides
        r = min(belly, h * 0.52, 34 + max(0, 90 - belly) * 0.4)
        top = min(cling, h - r)
        side = max(top, h - r)
        k, mid = 0.4477 * r, (top + side) / 2
        cr.new_path()
        cr.move_to(-neck - cling, -2)
        cr.line_to(-neck - cling, 0)
        cr.curve_to(-neck - cling * 0.35, 0, -neck, top * 0.3, -neck, top * 0.8)
        cr.curve_to(-neck, mid, -belly, mid, -belly, side)
        cr.curve_to(-belly, h - k, -belly + k, h, -belly + r, h)
        cr.line_to(belly - r, h)
        cr.curve_to(belly - k, h, belly, h - k, belly, side)
        cr.curve_to(belly, mid, neck, mid, neck, top * 0.8)
        cr.curve_to(neck, top * 0.3, neck + cling * 0.35, 0, neck + cling, 0)
        cr.line_to(neck + cling, -2)
        cr.close_path()

    def paint(self, cr, theme):
        """The glass, with x = 0 in the middle and y = 0 at the edge of the screen."""
        h, belly = self.tall.x, self.belly.x
        if h < 1.5:
            return
        accent = theme.plain("violet")
        cr.save()
        cr.rectangle(-belly - 80, 0, 2 * belly + 160, h + 40)
        cr.clip()
        for grow in range(12, 0, -1):  # soft shadow: many faint layers
            cr.save()
            cr.translate(0, 4)
            self.outline(cr, grow)
            cr.set_source_rgba(0, 0, 0, 0.0036 * (13 - grow))
            cr.fill()
            cr.restore()
        cr.push_group()
        self.outline(cr)
        cr.clip()
        glass = cairo.LinearGradient(0, 0, 0, h)  # clearest at the edge of the screen, fuller behind the words
        for at, alpha in ((0, 0.70), (0.2, 0.90), (0.8, 0.91), (1, 0.80)):
            glass.add_color_stop_rgba(at, *theme.surface, alpha)
        cr.set_source(glass)
        cr.paint()
        wide = max(60, belly * 0.95)  # light gathers at the bottom of a drop
        glow = cairo.RadialGradient(0, 0, 0, 0, 0, wide)
        glow.add_color_stop_rgba(0, *accent, 0.30)
        glow.add_color_stop_rgba(1, *accent, 0)
        cr.save()
        cr.translate(0, h)
        cr.scale(1, min(1, 70 / wide + 0.12))
        cr.set_source(glow)
        cr.paint()
        cr.restore()
        sheen = cairo.LinearGradient(-belly, 0, belly * 0.5, h)
        for at, alpha in ((0, 0.30), (0.28, 0.06), (0.32, 0), (1, 0)):
            sheen.add_color_stop_rgba(at, 1, 1, 1, alpha * (1.6 if theme.light else 0.6))
        cr.set_source(sheen)
        cr.paint()
        for width, alpha in ((9, 0.07), (5, 0.12), (2.4, 0.55)):  # the bright rim
            rim = cairo.LinearGradient(-belly, 0, belly, h)
            for at, much in ((0, 1), (0.45, 0.35), (0.7, 0.45), (1, 1)):
                rim.add_color_stop_rgba(at, 1, 1, 1, alpha * much)
            self.outline(cr)
            cr.set_line_width(width)
            cr.set_source(rim)
            cr.stroke()
        cr.pop_group_to_source()
        cr.paint()
        self.outline(cr)  # a fine dark line, so that it also shows on white
        cr.set_line_width(1)
        cr.set_source_rgba(0, 0, 0, 0.16)
        cr.stroke()
        small = max(0.0, 1 - self.words * 2) * min(1.0, max(0.0, (h - 55) / 25))
        if small > 0.01:  # the drop: a highlight, and dots while Rush thinks
            cr.save()
            cr.translate(-min(belly, 60) * 0.55, h - 60)
            cr.rotate(0.5)
            cr.scale(1, 1.9)
            cr.arc(0, 0, 4.5, 0, 2 * math.pi)
            cr.restore()
            cr.set_source_rgba(1, 1, 1, 0.75 * small)
            cr.fill()
            for i in range(3 if self.where == "hang" else 0):
                cr.arc((i - 1) * 14, h - 38, 3.6, 0, 2 * math.pi)
                cr.set_source_rgba(*accent, small * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(self.t * 5.2 - i * 0.9))))
                cr.fill()
        cr.restore()
