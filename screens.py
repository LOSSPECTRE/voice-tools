"""What each theme does with the whole screen when the halves meet: lightning, comic lines, petals, a magic circle,
water, fire, ice or ink. There are two of each: one for dictating and one for asking the AI.

All of it is see-through, over in little more than a second, and drawn at a quarter of the size, which makes it soft
and quick. The windows that show it are ScreenWave (dictate.py) and Wave (desktop.py).
"""
import math
import random

import cairo

from sparks import Sparks, flash

TAU = math.tau


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class ScreenArt:
    SMALL = 4
    TIME = 1.35    # seconds
    MOST = 0.62    # never less see-through than this
    far = None     # set while something is shown

    def spread(self, x, y, width, height, colours, style="storm", asking=False):
        """x, y: where the halves met, on a screen of width x height. colours: (colour, its bright core)."""
        self.w, self.h = math.ceil(width / self.SMALL), math.ceil(height / self.SMALL)
        self.W, self.H, self.x, self.y = width, height, x, y
        self.colour, self.core = colours
        self.style, self.asking = style, asking
        self.far = math.hypot(max(x, width - x), max(y, height - y))
        self.unit = height / 1080
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.w, self.h)
        self.rng = random.Random()
        self.parts = getattr(self, f"_{style}_parts", lambda: None)()

    def picture(self, x):
        """The moment x (0..1), as a small cairo picture."""
        cr = cairo.Context(self.surface)
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.scale(1 / self.SMALL, 1 / self.SMALL)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.push_group()
        cr.set_source_rgba(*self.colour, 0.16 * math.exp(-6 * x))  # the whole screen, for a blink
        cr.paint()
        getattr(self, "_" + self.style)(cr, x, min(1.0, x * 9) * min(1.0, (1 - x) * 2.6))
        cr.pop_group_to_source()
        cr.paint_with_alpha(self.MOST)
        self.surface.flush()
        return self.surface

    # ----- tools

    def _line(self, cr, points, alpha, width, more=()):
        """A line of light, or many at once: wide and faint, then thin and bright."""
        if len(points) < 2 or alpha <= 0.01:
            return
        for line in (points, *more):
            cr.move_to(*line[0])
            for p in line[1:]:
                cr.line_to(*p)
        k = self.unit
        for w, a, c in ((width * 5, 0.22, self.colour), (width * 2, 0.6, self.colour), (width, 1, self.core)):
            if w > 2 * width and width < 2:
                continue  # thin ones don't need the widest glow
            cr.set_line_width(max(self.SMALL * 0.8, w * k))
            cr.set_source_rgba(*c, min(1, a * alpha))
            cr.stroke_preserve()
        cr.new_path()

    def _glow(self, cr, x, y, r, colour, alpha):
        if r > 0 and alpha > 0:
            g = cairo.RadialGradient(x, y, 0, x, y, r)
            g.add_color_stop_rgba(0, *colour, alpha)
            g.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(g)
            cr.arc(x, y, r, 0, TAU)
            cr.fill()

    def _ring(self, cr, x, y, r, alpha, width, flat=1.0):
        self._line(cr, [(x + r * math.cos(TAU * i / 60), y + flat * r * math.sin(TAU * i / 60)) for i in range(61)], alpha, width)

    def _jagged(self, x, y, angle, long, wild=0.5):
        points = [(x, y)]
        step = 62 * self.unit
        for _ in range(int(long / step)):
            a = angle + self.rng.uniform(-wild, wild)
            x, y = x + step * math.cos(a), y + step * math.sin(a)
            points.append((x, y))
        return points

    # ----- crimson and violet: lightning

    def _storm_parts(self):
        r = self.rng
        if self.asking:  # rings of lightning, drawn new each time they move
            return [[r.uniform(-1, 1) for _ in range(49)] for _ in range(9)]
        bolts = []
        for i in range(9):
            trunk = self._jagged(self.x, self.y, TAU * (i + r.uniform(-0.3, 0.3)) / 9, self.far)
            bolts.append((0.0, 3.4, trunk))
            for n in range(2, len(trunk) - 1, 3):
                (x0, y0), (x1, y1) = trunk[n - 1], trunk[n]
                side = math.atan2(y1 - y0, x1 - x0) + r.choice((-1, 1)) * r.uniform(0.5, 1.0)
                bolts.append((n / len(trunk), 1.7, self._jagged(x1, y1, side, r.uniform(150, 420) * self.unit)))
        return bolts

    def _storm(self, cr, x, lit):
        self._glow(cr, self.x, self.y, 620 * self.unit * (0.5 + x), self.colour, 0.7 * (1 - x) ** 2)
        flicker = 0.65 + 0.35 * math.sin(x * 95)
        if self.asking:
            for k in range(3):
                go = x * 1.35 - 0.16 * k
                if 0 < go < 1:
                    r, wild = self.far * ease(go) ** 0.8 + 40, self.parts[(int(x * 22) + 3 * k) % 9]
                    points = [(self.x + (r + 34 * self.unit * wild[i % 48]) * math.cos(TAU * i / 48),
                               self.y + (r + 34 * self.unit * wild[i % 48]) * math.sin(TAU * i / 48)) for i in range(49)]
                    self._line(cr, points, 1.4 * (1 - go) ** 0.6 * (1 - 0.2 * k), 5.5 - k)
            return
        front = min(1.0, x / 0.28)
        for start, width, points in self.parts:
            seen = int(len(points) * min(1.0, max(0.0, (front - start) / 0.4 if start else front))) + 1
            self._line(cr, points[:seen], min(1.5, 1.9 * flicker * (1 - x) * lit), width * 1.3)

    # ----- Kaizen: a comic

    def _rise_parts(self):
        r = self.rng
        return ([(TAU * (i + r.uniform(-0.4, 0.4)) / 64, r.uniform(0.004, 0.017), r.uniform(0, 0.25)) for i in range(64)],
                [(r.uniform(0, 1), r.uniform(0, 0.55), r.uniform(26, 78), r.uniform(-0.4, 0.4)) for _ in range(20)])

    def _rise(self, cr, x, lit):
        lines, flashes = self.parts
        k = self.unit
        if self.asking:  # flashes drop from above, and dots swell along the edges
            for at, late, size, turn in flashes:
                go = (x - late * 0.6) / 0.6
                if 0 < go < 1:
                    cr.save()
                    cr.translate(at * self.W, self.H * (ease(go * 1.1) * (0.35 + at * 7 % 0.6)))
                    cr.rotate(turn)
                    flash(cr, 0, 0, size * 1.5 * k)
                    cr.restore()
                    cr.set_line_width(9 * k)
                    cr.set_source_rgba(0, 0, 0, 0.6 * lit)
                    cr.stroke_preserve()
                    cr.set_source_rgba(*self.core, 0.95 * lit * math.sin(math.pi * go) ** 0.5)
                    cr.fill()
        else:
            hole = self.far * (0.16 + 0.8 * ease(x))  # lines that rush outwards
            for angle, wide, late in lines:
                near = hole * (1 + late)
                cr.move_to(self.x + near * math.cos(angle), self.y + near * math.sin(angle))
                for side in (-1, 1):
                    a = angle + side * wide
                    cr.line_to(self.x + 1.1 * self.far * math.cos(a), self.y + 1.1 * self.far * math.sin(a))
                cr.close_path()
            cr.set_source_rgba(*self.core, 0.75 * lit)
            cr.fill()
        step = 46 * k
        for row in range(int(self.H / step) + 2):
            for i in range(int(self.W / step) + 2):
                px, py = (i + 0.5 * (row % 2)) * step, row * step
                if self.asking:
                    near = 1 - min(px, self.W - px, py, self.H - py) / (300 * k)
                    size = near * math.sin(math.pi * x)
                else:
                    size = 1 - abs(math.hypot(px - self.x, py - self.y) - self.far * ease(x) * 0.9) / (230 * k)
                if size > 0.12:
                    cr.new_sub_path()
                    cr.arc(px, py, 0.5 * step * size, 0, TAU)
        cr.set_source_rgba(*self.colour, 0.75 * lit)
        cr.fill()

    # ----- samurai: petals and a blade

    def _bloom_parts(self):
        r = self.rng
        return [(r.uniform(-0.25, 1.0), r.uniform(-0.1, 1.0), r.uniform(0.35, 0.8), r.uniform(9, 24), r.uniform(0, TAU)) for _ in range(80)]

    def _bloom(self, cr, x, lit):
        k = self.unit
        if self.asking:  # a wheel of petals opens around the box, in front of a rising sun
            r = self.H * 0.42 * ease(x * 1.5)
            self._glow(cr, self.x, self.y, r * 1.5, self.colour, 0.55 * lit)
            for i in range(24):  # the rays of the sun
                a = TAU * i / 24 + x * 0.25
                cr.move_to(self.x + r * math.cos(a), self.y + r * math.sin(a))
                for side in (-1, 1):
                    cr.line_to(self.x + self.far * math.cos(a + 0.055 * side), self.y + self.far * math.sin(a + 0.055 * side))
                cr.close_path()
            cr.set_source_rgba(*self.colour, 0.30 * lit)
            cr.fill()
            self._ring(cr, self.x, self.y, r, lit, 4)
            for i, (_, late, fast, size, turn) in enumerate(self.parts):
                a = TAU * i / 80 + 2.4 * x
                far = r * (1.0 + 1.5 * fast * x + 0.3 * late)
                Sparks._bloom(cr, self.x + far * math.cos(a), self.y + far * math.sin(a), size * 1.2 * k, 0.5 * lit, turn + 7 * x, self.colour, self.core)
            return
        for n, slope in enumerate((0.34, -0.34)):  # two cuts across the screen
            go, gone = min(1.0, (x - 0.07 * n) / 0.11), max(0.0, 1 - (x - 0.07 * n) / 0.55)
            if go > 0 and gone > 0:
                side = 1 if n == 0 else -1
                x0, x1 = self.x - side * self.W * 1.1, self.x + side * self.W * 1.1
                y0, y1 = self.y - side * self.W * 1.1 * slope, self.y + side * self.W * 1.1 * slope
                end = (x0 + (x1 - x0) * go, y0 + (y1 - y0) * go)
                for thick, c, a in ((46, self.colour, 0.4), (15, self.core, 0.95)):
                    cr.move_to(x0, y0)
                    cr.line_to((x0 + end[0]) / 2, (y0 + end[1]) / 2 - thick * k * gone)
                    cr.line_to(*end)
                    cr.line_to((x0 + end[0]) / 2, (y0 + end[1]) / 2 + thick * k * gone)
                    cr.close_path()
                    cr.set_source_rgba(*c, a * gone)
                    cr.fill()
        for px, py, fast, size, turn in self.parts:  # and the wind takes the petals along
            at = px + (x + 0.1) * fast * 1.2
            Sparks._bloom(cr, at * self.W, (py + 0.10 * x + 0.03 * math.sin(6 * x + turn)) * self.H, size * 1.25 * k, 0.5 * lit,
                          turn + 6 * x, self.colour, self.core)

    # ----- dark purple: a magic circle

    def _void_parts(self):
        r = self.rng
        return [(r.uniform(0, 1), r.uniform(0, 1), r.uniform(0.3, 0.8), r.uniform(16, 34), r.uniform(-0.3, 0.3)) for _ in range(34)]

    def _void(self, cr, x, lit):
        from swordart import SwordArt
        k = self.unit
        big = self.H * (0.16 + 0.42 * ease(x * 1.2))
        self._glow(cr, self.x, self.y, big * 1.5, self.colour, 0.45 * lit)

        def circle(r, turn, alpha, runes):
            for part, width in ((1, 4), (0.8, 2.4)):
                self._ring(cr, self.x, self.y, r * part, alpha, width)
            for s in range(2):
                self._line(cr, [(self.x + r * 0.8 * math.cos(a), self.y + r * 0.8 * math.sin(a)) for a in
                                (s * math.pi / 3 - 1.4 * turn + i * TAU / 3 for i in range(4))], alpha * 0.8, 2.4)
            for i in range(runes):
                a = turn + i * TAU / runes
                rune(i, self.x + r * 0.9 * math.cos(a), self.y + r * 0.9 * math.sin(a), r * 0.065, alpha, a + math.pi / 2)

        def rune(which, px, py, size, alpha, turn):
            cr.save()
            cr.translate(px, py)
            cr.rotate(turn)
            for line in SwordArt.RUNES[which % len(SwordArt.RUNES)].split("|"):
                self._line(cr, [((float(a) - 1) * size * 0.72, (float(b) - 1) * size) for a, b in
                                (p.split(",") for p in line.split())], alpha, 2.4)
            cr.restore()

        if self.asking:  # three circles, one inside the other, and the runes are pulled into them
            for n, part in enumerate((1.15, 0.72, 0.4)):
                circle(big * part, (-1) ** n * 2.2 * x, lit * (0.9 - 0.2 * n), 12 - 3 * n)
            for i, (a, far, _, size, turn) in enumerate(self.parts):
                r = self.far * (0.4 + 0.6 * far) * (1 - ease(x * 1.1)) + 30
                a = a * TAU + 1.8 * x
                rune(i, self.x + r * math.cos(a), self.y + r * math.sin(a), size * k, lit * min(1, r / (300 * k)), turn)
        else:
            circle(big, 1.6 * x, lit, 12)
            for i, (px, py, fast, size, turn) in enumerate(self.parts):  # runes rise everywhere
                rune(i, px * self.W, (py + 0.2 - fast * x * 0.7) * self.H, size * k, 0.75 * lit, turn)

    # ----- teal: the sea

    def _tide_parts(self):
        r = self.rng
        return [(r.uniform(0, 1), r.uniform(0, 0.5), r.uniform(0.7, 1.5), r.uniform(6, 30), r.uniform(0, TAU)) for _ in range(46)]

    def _tide(self, cr, x, lit):
        k = self.unit
        if self.asking:  # drops fall on it, and light falls in from above
            for i in range(7):
                a, wide = (i - 3) * 0.17 + 0.05 * math.sin(4 * x + i), 0.045 + 0.02 * (i % 3)
                top = self.W * (0.5 + 0.09 * (i - 3))
                beam = cairo.LinearGradient(0, 0, 0, self.H)
                beam.add_color_stop_rgba(0, *self.core, 0.42 * lit)
                beam.add_color_stop_rgba(1, *self.colour, 0)
                cr.move_to(top - 20 * k, -5)
                cr.line_to(top + self.H * math.tan(a - wide), self.H)
                cr.line_to(top + self.H * math.tan(a + wide), self.H)
                cr.line_to(top + 20 * k, -5)
                cr.close_path()
                cr.set_source(beam)
                cr.fill()
            for i, (px, late, _, size, turn) in enumerate(self.parts[:11]):
                sx, sy = (self.x, self.y) if i == 0 else (px * self.W, (turn / TAU) * self.H)
                for ring in range(3 if i == 0 else 2):
                    go = x * 1.3 - late * (i > 0) - 0.12 * ring
                    if 0 < go < 1:
                        self._ring(cr, sx, sy, (1500 if i == 0 else 420) * k * go, (1 - go) ** 1.3, 3, 0.42)
            return
        high = 0.52 * math.sin(math.pi * min(1, x * 1.02)) ** 0.8  # the water rises, and sinks again
        for n in range(3):
            level = self.H * (1.03 - high * (1 - 0.16 * n))
            cr.move_to(0, self.H + 5)
            for i in range(41):
                px = self.W * i / 40
                cr.line_to(px, level + 26 * k * math.sin(px / (150 * k) + 9 * x * (1 - 0.35 * n) + 2 * n)
                           + 15 * k * math.sin(px / (67 * k) - 13 * x + n))
            cr.line_to(self.W, self.H + 5)
            cr.close_path()
            sea = cairo.LinearGradient(0, level, 0, self.H)
            sea.add_color_stop_rgba(0, *self.colour, 0.55 * lit)
            sea.add_color_stop_rgba(1, *(0.4 * c for c in self.colour), 0.30 * lit)
            cr.set_source(sea)
            cr.fill_preserve()
            cr.set_line_width(5 * k)
            cr.set_source_rgba(*self.core, 0.6 * lit)
            cr.stroke()
        for px, late, fast, size, turn in self.parts:
            go = (x - late * 0.8) * fast
            if go > 0:
                Sparks._tide(cr, px * self.W + 26 * k * math.sin(8 * x + turn), self.H * (1.02 - go), size * k, 0.9 * lit, 0, self.colour, self.core)

    # ----- dragon fire

    def _fire_parts(self):
        r = self.rng
        return [(r.uniform(0, 1), r.uniform(0, 0.35), r.uniform(0.6, 1.5), r.uniform(5, 14), r.uniform(0, TAU)) for _ in range(60)]

    def _tongues(self, cr, long, high, x, lit):
        """A row of flames along the line from (0, 0) to (long, 0), upwards."""
        n = max(8, int(long / (95 * self.unit)))
        for size, c, a in ((1.0, self.colour, 0.55), (0.6, self.core, 0.6)):
            for i in range(n + 1):
                at, wide = long * i / n, long / n * (0.95 * size)
                lick = 0.62 + 0.38 * math.sin(17 * x + i * 1.9) * math.sin(11 * x + i * 0.7)
                up, sway = high * lick * size, wide * 0.7 * math.sin(12 * x + i * 1.3)
                g = cairo.LinearGradient(0, 0, 0, -up)
                g.add_color_stop_rgba(0, *c, a * lit)
                g.add_color_stop_rgba(0.5, *c, 0.7 * a * lit)
                g.add_color_stop_rgba(1, *self.colour, 0)
                cr.move_to(at - wide, 4)
                cr.curve_to(at - wide, -up * 0.45, at + sway * 0.2, -up * 0.55, at + sway, -up)
                cr.curve_to(at + wide * 0.7 + sway * 0.4, -up * 0.5, at + wide, -up * 0.35, at + wide, 4)
                cr.close_path()
                cr.set_source(g)
                cr.fill()

    def _fire(self, cr, x, lit):
        grown = math.sin(math.pi * min(1.0, x * 1.05) ** 0.7)
        k = self.unit
        if self.asking:  # it breathes fire in from both sides
            for side in (0, 1):
                cr.save()
                cr.translate(self.W if side else 0, 0 if side else self.H)
                cr.rotate(-math.pi / 2 if side else math.pi / 2)
                cr.scale(-1, 1)
                if side:
                    cr.scale(-1, 1)
                    cr.translate(-self.H, 0)
                else:
                    cr.scale(-1, 1)
                    cr.translate(-self.H, 0)
                self._tongues(cr, self.H, self.W * 0.36 * grown, x, lit)
                cr.restore()
            self._glow(cr, self.x, self.y, 700 * k * grown, self.colour, 0.5 * lit)
        else:
            cr.save()
            cr.translate(0, self.H)
            self._tongues(cr, self.W, self.H * 0.52 * grown, x, lit)
            cr.restore()
        for px, late, fast, size, turn in self.parts:
            go = (x - late) * fast * 1.2
            if go > 0:
                if self.asking:
                    left = px < 0.5
                    ex = self.W * (0.5 * go if left else 1 - 0.5 * go)
                    ey = self.H * (px * 2 % 1) + 40 * k * math.sin(9 * x + turn)
                else:
                    ex, ey = px * self.W + 45 * k * math.sin(7 * x + turn), self.H * (1 - go)
                cr.save()
                cr.translate(ex, ey)
                if self.asking:
                    cr.rotate(math.pi / 2 if left else -math.pi / 2)
                Sparks._fire(cr, 0, 0, size * k * 1.4, 0.9 * lit, 0, self.colour, self.core)
                cr.restore()

    # ----- frost: ice from the corners, or northern lights

    def _frost_parts(self):
        r, k = self.rng, self.unit
        lines = []

        def grow(x, y, angle, long, start, deep):
            steps = 5
            points = [(x, y)]
            for i in range(steps):
                angle += r.uniform(-0.10, 0.10)
                x, y = x + long / steps * math.cos(angle), y + long / steps * math.sin(angle)
                points.append((x, y))
                if deep and i:
                    for side in (-1, 1):
                        grow(x, y, angle + side * math.pi / 3, long * 0.42 * (1 - i / 7), start + (i + 1) / steps, deep - 1)
            lines.append((start, (1.4, 2.2, 3.6)[deep], points))

        for cx, cy, a in ((0, 0, 0.62), (self.W, 0, math.pi - 0.62), (0, self.H, -0.62), (self.W, self.H, math.pi + 0.62)):
            for turn, long in ((-0.42, 560), (0.0, 780), (0.42, 520)):
                grow(cx, cy, a + turn, long * k * r.uniform(0.85, 1.1), 0.0, 1 if turn else 2)
        snow = [(r.uniform(0, 1), r.uniform(-0.3, 0.9), r.uniform(0.15, 0.4), r.uniform(9, 24), r.uniform(0, TAU)) for _ in range(38)]
        return lines, snow

    def _frost(self, cr, x, lit):
        lines, snow = self.parts
        k = self.unit
        if self.asking:  # curtains of northern lights
            for n in range(3):
                for i in range(56):
                    px = self.W * (i + 0.5) / 56
                    wave = math.sin(px / (260 * k) + 3.2 * x * (1 + 0.4 * n) + 2 * n) + 0.5 * math.sin(px / (110 * k) - 5 * x + n)
                    foot = self.H * (0.30 + 0.15 * n) + 60 * k * wave
                    tall = self.H * (0.30 + 0.05 * math.sin(i * 0.9 + 8 * x + n)) * ease(x * 3)
                    c = self.colour if n != 1 else tuple(0.5 * a + 0.5 * b for a, b in zip(self.colour, (0.35, 0.45, 1)))
                    g = cairo.LinearGradient(0, foot - tall, 0, foot)
                    g.add_color_stop_rgba(0, *c, 0)
                    g.add_color_stop_rgba(0.85, *c, (0.42 + 0.16 * wave) * lit)
                    g.add_color_stop_rgba(1, *self.core, 0)
                    cr.set_source(g)
                    cr.rectangle(px - self.W / 112, foot - tall, self.W / 56 + 1, tall)
                    cr.fill()
        else:
            shown = {}
            for start, width, points in lines:
                far = min(1.0, max(0.0, x / 0.2 - start)) * (len(points) - 1)
                n = int(far)
                if far > 0:
                    seen = points[:n + 1]
                    if n + 1 < len(points):
                        (x0, y0), (x1, y1), part = points[n], points[n + 1], far - n
                        seen = seen + [(x0 + (x1 - x0) * part, y0 + (y1 - y0) * part)]
                    shown.setdefault(width, []).append(seen)
            for width, some in shown.items():
                self._line(cr, some[0], lit, width, more=some[1:])
        for px, py, fast, size, turn in snow:
            Sparks._frost(cr, px * self.W + 30 * k * math.sin(4 * x + turn), (py + fast * x) * self.H, size * k, 0.5 * lit, turn + 3 * x,
                          self.colour, self.core)

    # ----- yin and yang: ink

    def _balance(self, cr, x, lit):
        from swordart import SwordArt
        k = self.unit
        if self.asking:  # a black and a white stream wind out from the middle
            for n in range(2):
                for size, alpha in ((1.0, 0.35), (0.5, 0.75)):
                    left, right = [], []
                    for i in range(61):
                        u = i / 60
                        r = self.far * 0.95 * u * ease(x * 1.5)
                        a = n * math.pi + 5.2 * u - 3.4 * x
                        wide = (30 + 120 * math.sin(math.pi * u) ** 0.7) * k * size
                        px, py = self.x + r * math.cos(a), self.y + r * math.sin(a)
                        side = a + math.atan2(5.2, 1 / max(u, 0.05)) - math.pi / 2
                        left.append((px + wide * math.cos(side), py + wide * math.sin(side)))
                        right.append((px - wide * math.cos(side), py - wide * math.sin(side)))
                    cr.move_to(*left[0])
                    for p in left[1:] + right[::-1]:
                        cr.line_to(*p)
                    cr.close_path()
                    cr.set_source_rgba(*(self.core if n else SwordArt.INK), alpha * lit)
                    cr.fill()
            return
        r = self.H * (0.10 + 0.62 * ease(x))
        self._glow(cr, self.x, self.y, r * 1.35, self.colour, 0.5 * lit)
        SwordArt._yinyang(cr, self.x, self.y, r, 2.6 * x, 0.62 * lit, self.core)
        for i in range(8):  # with the eight signs around it
            a = i * TAU / 8 - 1.2 * x
            cr.save()
            cr.translate(self.x + 1.22 * r * math.cos(a), self.y + 1.22 * r * math.sin(a))
            cr.rotate(a + math.pi / 2)
            for row in range(3):
                for p, q in ((-1, 1),) if i >> row & 1 else ((-1, -0.22), (0.22, 1)):
                    y, w = (row - 1) * r * 0.075, r * 0.12
                    self._line(cr, [(p * w, y), (q * w, y)], 0.9 * lit, 7)
            cr.restore()
