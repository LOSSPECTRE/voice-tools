"""The small things that fly off the sword: embers, dark shards, bubbles, flames, snow,
pearls, petals or flashes, one kind for each style."""
import math
import random

import cairo

MOST = 42  # at the same time


def flash(cr, x, y, size):
    """The outline of a flash of lightning, as in a comic."""
    for i, (a, b) in enumerate(((-0.1, -1), (0.55, -1), (0.2, -0.25), (0.65, -0.25), (-0.4, 1), (-0.05, 0.1), (-0.5, 0.1))):
        (cr.line_to if i else cr.move_to)(x + a * size, y + b * size)
    cr.close_path()


class Sparks:
    def __init__(self, style="storm"):
        self.style = style
        self.inward = False
        self.bits = []  # [x, y, vx, vy, age, life, size, turn]

    def clear(self):
        self.bits = []

    def _add(self, x, y, vx, vy, life, size):
        self.bits.append([x, y, vx, vy, 0.0, life, size, random.uniform(0, math.tau)])

    def rise(self, dt, power, x0, x1, y, inward=False):
        """A few new ones along the blade, more when the energy is strong. inward: they gather in the middle instead."""
        self.inward = inward
        rate = {"storm": 34, "void": 26, "tide": 24, "fire": 46, "frost": 26, "balance": 26, "bloom": 20, "rise": 24}[self.style] * power
        if len(self.bits) >= MOST or random.random() >= dt * rate:
            return
        r, x = random.uniform, random.uniform(x0, x1)
        if inward:  # while the AI is asked: from all around to the middle
            angle, life = r(0, math.tau), r(0.8, 1.4)
            dx, dy = (x1 - x0) * 0.56 * math.cos(angle), 92 * math.sin(angle)
            size = r(1.6, 3.8) * (random.choice((-1.8, 1)) if self.style in ("rise", "balance") else 1)
            self._add((x0 + x1) / 2 + dx, y + dy, -dx / life, -dy / life, life, size)
            return
        if self.style == "void":  # they come from outside and are pulled in
            self._add(x, y + random.choice((-1, 1)) * r(45, 80), r(-10, 10), 0, r(0.8, 1.3), r(1.6, 3.2))
        elif self.style == "tide":
            self._add(x, y + r(-8, 10), r(-6, 6), r(-34, -16), r(0.9, 1.7), r(1.4, 4))
        elif self.style == "fire":
            self._add(x, y + r(-10, 2), r(-10, 22), r(-70, -30), r(0.45, 1.0), r(1.2, 2.8))
        elif self.style == "frost":
            self._add(x, y - r(20, 70), r(-14, 4), r(14, 30), r(1.2, 2.2), r(2, 4.6))
        elif self.style == "balance":  # white ones rise, black ones (size below 0) sink
            up = random.choice((-1, 1))
            self._add(x, y - up * r(4, 12), r(-6, 6), -up * r(16, 38), r(1.0, 1.9), up * r(1.8, 3.6))
        elif self.style == "bloom":  # petals fall from above and sail on the wind
            self._add(x, y - r(50, 100), r(-26, -8), r(20, 42), r(1.6, 2.6), r(2.6, 4.6))
        elif self.style == "rise":  # dots and little flashes, always upwards (size below 0: a flash)
            self._add(x, y - r(10, 34), 0, r(-52, -20), r(0.6, 1.2), r(1.2, 3) if random.random() < 0.6 else -r(4, 7))
        else:
            self._add(x, y + r(-12, 4), r(-14, 14), r(-52, -22), r(0.5, 1.1), r(0.8, 1.7))

    def burst(self, x, y):
        """The halves have met."""
        r = random.uniform
        for _ in range(26):
            angle, speed = r(0, math.tau), r(60, 260)
            vx, vy = speed * math.cos(angle), speed * math.sin(angle) * 0.7
            if self.style == "tide":  # a splash: up, and down again
                self._add(x, y, vx * 0.7, -abs(vy) - 40, r(0.5, 0.9), r(1.4, 3.4))
            elif self.style == "fire":
                self._add(x, y, vx, vy - 40, r(0.3, 0.8), r(1.6, 3.6))
            elif self.style == "frost":
                self._add(x, y, vx * 1.2, vy * 1.2, r(0.5, 1.1), r(2, 5))
            elif self.style == "balance":  # white to one side, black to the other
                self._add(x, y, vx, vy, r(0.4, 0.9), math.copysign(r(1.8, 4), vx))
            elif self.style == "bloom":
                self._add(x, y, vx * 1.3, vy * 1.3, r(0.7, 1.5), r(2.8, 5))
            elif self.style == "rise":
                self._add(x, y, vx * 1.3, vy, r(0.35, 0.8), random.choice((1, -2.2)) * r(1.6, 3.6))
            elif self.style == "void":  # a spinning ring that falls back into the middle
                self._add(x + 80 * math.cos(angle), y + 80 * math.sin(angle), -vy, vx, r(0.4, 0.8), r(1.6, 3.6))
            else:
                self._add(x, y, vx, vy, r(0.25, 0.6), r(1, 2.2))

    def step(self, dt, middle):
        """middle: the line of the blade, which pulls in the dark shards."""
        for b in self.bits:
            if self.inward:
                pass
            elif self.style == "void":
                b[3] += (middle - b[1]) * 9 * dt
                b[2] *= 1 - min(1, 1.5 * dt)
            elif self.style == "tide":
                if b[3] < -40 or b[3] > 0:  # drops of the splash fall, bubbles rise
                    b[3] += 420 * dt
                else:
                    b[0] += 16 * math.sin(b[4] * 7 + b[7]) * dt
            elif self.style == "fire":
                b[3] -= 60 * dt
                b[0] += 26 * math.sin(b[4] * 11 + b[7]) * dt
            elif self.style == "frost":
                b[2] *= 1 - min(1, 2.5 * dt)
                b[0] += 10 * math.sin(b[4] * 2.4 + b[7]) * dt
            elif self.style == "balance":
                b[2] *= 1 - min(1, 2 * dt)
                b[0] += 24 * math.sin(b[4] * 4 + b[7]) * dt
            elif self.style == "bloom":
                b[2] += (-18 - b[2]) * min(1, 1.6 * dt)
                b[3] += (34 - b[3]) * min(1, 1.6 * dt)
                b[0] += 26 * math.sin(b[4] * 3 + b[7]) * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += dt
        self.bits = [b for b in self.bits if b[4] < b[5]]

    def draw(self, cr, colour, core):
        shape = getattr(self, "_" + self.style)
        for x, y, vx, vy, age, life, size, turn in self.bits:
            left = 1 - age / life
            shape(cr, x, y, size, left, turn + age * 3, colour, core)

    @staticmethod
    def _storm(cr, x, y, size, left, _turn, colour, core):
        cr.set_source_rgba(*colour, 0.35 * left)
        cr.arc(x, y, size * 2.2, 0, math.tau)
        cr.fill()
        cr.set_source_rgba(*core, left)
        cr.arc(x, y, size * 0.9, 0, math.tau)
        cr.fill()

    @staticmethod
    def _void(cr, x, y, size, left, turn, colour, core):
        """A dark splinter with a glowing edge."""
        shown = min(1, 4 * left * (1.02 - left) + 0.1)
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn)
        cr.move_to(0, -size * 1.9)
        cr.line_to(size * 0.8, 0)
        cr.line_to(0, size * 1.9)
        cr.line_to(-size * 0.8, 0)
        cr.close_path()
        cr.set_source_rgba(0.10, 0.02, 0.16, shown)
        cr.fill_preserve()
        cr.set_line_width(2.4)
        cr.set_source_rgba(*colour, 0.4 * shown)
        cr.stroke_preserve()
        cr.set_line_width(0.8)
        cr.set_source_rgba(*core, shown)
        cr.stroke()
        cr.restore()

    @staticmethod
    def _tide(cr, x, y, size, left, _turn, colour, core):
        """A bubble. It grows a little, then is gone."""
        r, shown = size * (1.25 - 0.35 * left), min(1, left * 3)
        cr.new_sub_path()
        cr.arc(x, y, r, 0, math.tau)
        cr.set_source_rgba(*colour, 0.28 * shown)
        cr.fill_preserve()
        cr.set_line_width(0.9)
        cr.set_source_rgba(*core, 0.85 * shown)
        cr.stroke()
        cr.arc(x - r * 0.35, y - r * 0.35, max(0.4, r * 0.22), 0, math.tau)
        cr.set_source_rgba(1, 1, 1, 0.9 * shown)
        cr.fill()

    @staticmethod
    def _fire(cr, x, y, size, left, _turn, colour, core):
        """A lick of flame that cools down."""
        r = size * (0.5 + left)
        for k, c, a in ((1.9, colour, 0.3), (1.0, tuple(core[i] * left + colour[i] * (1 - left) for i in range(3)), 1)):
            cr.move_to(x, y - 2.6 * r * k)
            cr.curve_to(x + r * k, y - r * k * 0.6, x + r * k, y + r * k, x, y + r * k)
            cr.curve_to(x - r * k, y + r * k, x - r * k, y - r * k * 0.6, x, y - 2.6 * r * k)
            cr.set_source_rgba(*c, a * left)
            cr.fill()

    @staticmethod
    def _balance(cr, x, y, size, left, _turn, colour, core):
        """A pearl with an eye of the other colour, like the two halves of the yin-yang."""
        shown, r, ink = min(1, 4 * left * (1.02 - left) + 0.1), abs(size), (0.03, 0.03, 0.05)
        body, eye = (core, ink) if size > 0 else (ink, core)
        for radius, c, a in ((r * 1.9, colour, 0.22), (r + 0.7, eye, 0.8), (r, body, 1), (r * 0.34, eye, 1)):
            cr.new_sub_path()
            cr.arc(x, y, radius, 0, math.tau)
            cr.set_source_rgba(*c, a * shown)
            cr.fill()

    @staticmethod
    def _bloom(cr, x, y, size, left, turn, colour, core):
        """A cherry petal, turning over as it falls."""
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn * 0.6)
        cr.scale(1, 0.45 + 0.55 * abs(math.cos(turn)))
        cr.move_to(0, size)
        cr.curve_to(size * 1.1, size * 0.3, size * 0.9, -size, size * 0.25, -size)
        cr.line_to(0, -size * 0.6)
        cr.line_to(-size * 0.25, -size)
        cr.curve_to(-size * 0.9, -size, -size * 1.1, size * 0.3, 0, size)
        shown = min(1, 4 * left * (1.02 - left) + 0.1)
        cr.set_source_rgba(*(0.45 * a + 0.55 * b for a, b in zip(colour, (1, 0.72, 0.76))), shown)
        cr.fill_preserve()
        cr.set_line_width(0.6)
        cr.set_source_rgba(*colour, shown)
        cr.stroke()
        cr.restore()

    @staticmethod
    def _rise(cr, x, y, size, left, _turn, colour, core):
        shown = min(1, left * 2.5)
        if size > 0:  # a print dot that shrinks
            cr.new_sub_path()
            cr.arc(x, y, size * (0.3 + 0.7 * left), 0, math.tau)
            cr.set_source_rgba(*colour, shown)
            cr.fill()
            return
        flash(cr, x, y, -size)
        cr.set_line_width(1.6)
        cr.set_source_rgba(0.06, 0.05, 0.03, shown)
        cr.stroke_preserve()
        cr.set_source_rgba(*core, shown)
        cr.fill()

    @staticmethod
    def _frost(cr, x, y, size, left, turn, colour, core):
        """A snowflake."""
        shown = min(1, 4 * left * (1.02 - left) + 0.1)
        cr.save()
        cr.translate(x, y)
        cr.rotate(turn * 0.4)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for _ in range(6):
            cr.rotate(math.pi / 3)
            cr.move_to(0, 0)
            cr.line_to(0, -size)
            for side in (-1, 1):
                cr.move_to(0, -size * 0.55)
                cr.line_to(side * size * 0.32, -size * 0.85)
        cr.set_line_width(2.4)
        cr.set_source_rgba(*colour, 0.3 * shown)
        cr.stroke_preserve()
        cr.set_line_width(0.8)
        cr.set_source_rgba(*core, 0.95 * shown)
        cr.stroke()
        cr.restore()
