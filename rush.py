"""Rush: the AI's name, and the tiny box that stands on the sword of the answer box. COATS are his colours.

Everything is drawn with cairo, so there is no picture file. Look at him in every mood with
    venv/bin/python tests/render_rush.py OUT.png
"""
import math

import cairo

NAME = "Rush"
MOODS = ("think", "write", "done", "sad")
CHEER = 2.4  # seconds he celebrates when the answer is ready

WHITE = (1, 1, 1)
INK = (0.05, 0.03, 0.09)
# His colours: (name, body). His arms and feet are a darker shade of it unless a third one says otherwise,
# his edges a lighter one.
COATS = {"violet": ("Violet", (0.49, 0.27, 0.92)), "purple": ("Dark purple", (0.33, 0.08, 0.50)),
         "teal": ("Teal", (0.03, 0.54, 0.51)), "orange": ("Fire orange", (0.86, 0.33, 0.05)),
         "blue": ("Ice blue", (0.17, 0.46, 0.84)), "red": ("Crimson", (0.76, 0.09, 0.15)),
         "green": ("Emerald", (0.05, 0.52, 0.27)), "gold": ("Gold", (0.74, 0.50, 0.06)),
         "pink": ("Pink", (0.86, 0.25, 0.56)), "black": ("Shadow", (0.13, 0.12, 0.17)),
         "yinyang": ("Yin and yang", (0.09, 0.09, 0.11), (0.93, 0.93, 0.95)),
         "kaizen": ("Kaizen gold", (0.12, 0.10, 0.07), (0.80, 0.59, 0.03)),
         "samurai": ("Samurai", (0.66, 0.04, 0.08), (0.11, 0.09, 0.11))}


def _shade(colour, k):
    return [min(1.0, c * k) for c in colour]


def _face(cr, points, colour):
    cr.move_to(*points[0])
    for p in points[1:]:
        cr.line_to(*p)
    cr.close_path()
    cr.set_source_rgb(*colour)
    cr.fill_preserve()
    cr.set_line_width(0.8)
    cr.set_source_rgb(*INK)
    cr.stroke()


def _box(cr, x, y, w, h, d, colour):
    """A block seen a little from above and from the right. x, y: top left of its front."""
    dx, dy = d, -d * 0.7
    _face(cr, [(x, y), (x + dx, y + dy), (x + w + dx, y + dy), (x + w, y)], _shade(colour, 1.35))
    _face(cr, [(x + w, y), (x + w + dx, y + dy), (x + w + dx, y + h + dy), (x + w, y + h)], _shade(colour, 0.6))
    _face(cr, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], colour)


def _rect(cr, x, y, w, h, colour, alpha=1.0):
    cr.rectangle(x, y, w, h)
    cr.set_source_rgba(*colour, alpha)
    cr.fill()


class Rush:
    """step() moves him, draw() only draws, so he holds still when nothing calls step()."""

    SCALE = 1.1  # he is about 38 pixels tall

    def __init__(self, coat="violet"):
        self.wear(coat)
        self.pose = {"left": 8.0, "right": 8.0, "tilt": 0.0, "look": 0.0, "gaze": 0.0, "up": 0.0}
        self.mood = "think"
        self.shut = False  # his eyes

    def wear(self, coat):
        """Another colour, from COATS."""
        _name, self.body, *limb = COATS.get(coat, COATS["violet"])
        self.limb = limb[0] if limb else tuple(_shade(self.body, 0.68))
        self.trim = tuple(c + (1 - c) * 0.58 for c in self.body)
        self.gem = tuple(c + (1 - c) * 0.86 for c in self.body)

    def step(self, dt, mood, t, split=False, still=False):
        """t: seconds since this mood began. split: the sword is in two halves.
        still: animations are turned off, so only take up the pose."""
        self.mood = mood
        s = (lambda speed: 0.0) if still else (lambda speed: math.sin(t * speed))
        want = dict.fromkeys(self.pose, 0.0)
        if mood == "think":  # scratches his head and looks around; balances while the sword is broken
            want.update(left=(48 + 14 * s(4.2)) if split else 10, right=158 + 7 * s(11),
                        tilt=5 * s(2.1) if split else 3 * s(1.6), look=2 * s(1.6), gaze=-1.5)
        elif mood == "write":  # points down at the words
            want.update(left=22 + 9 * s(9), right=12, tilt=-3 + 2 * s(4.5), look=-1.5, gaze=1.5, up=0.8 * abs(s(4.5)))
        elif mood == "done":
            if t < 0.9 and not still:  # two jumps for joy
                want.update(left=150, right=150, up=9 * abs(math.sin(t * math.pi / 0.45)))
            elif t < CHEER - 0.5 and not still:  # waves
                want.update(left=10, right=150 + 20 * s(12), tilt=4)
            else:
                want.update(left=10, right=10)
        else:
            want.update(left=3, right=3, tilt=6, look=-0.6, gaze=1.5)
        ease = 1.0 if still else min(1.0, dt * 14)
        for key, value in want.items():
            self.pose[key] += (value - self.pose[key]) * (1.0 if key == "up" else ease)
        self.shut = mood in ("think", "write") and not still and t % 2.7 > 2.57

    def draw(self, cr, x, y, glow=0.0):
        """x, y: where his feet stand. glow (0..1): his eyes and the gem on his forehead."""
        p = self.pose
        cr.save()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.translate(x, y)
        cr.save()
        cr.scale(1, 0.22)  # his shadow on the blade
        cr.arc(2, 0, 15 - p["up"] * 0.5, 0, math.tau)
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.fill()
        cr.restore()
        cr.scale(self.SCALE, self.SCALE)
        cr.translate(-2, -p["up"])
        cr.rotate(math.radians(p["tilt"]))
        for side in (-9, 3):  # feet
            _box(cr, side, -4, 6, 4, 3, self.limb)
        _box(cr, -13, -28, 26, 24, 6, self.body)
        self._details(cr)
        self._face(cr, p["look"], p["gaze"], glow)
        self._arm(cr, -13, -13, p["left"])
        self._arm(cr, 18, -16, -p["right"])
        cr.restore()

    def _arm(self, cr, x, y, degrees):
        """degrees: 0 hangs down, 90 points left, -90 points right."""
        cr.save()
        cr.translate(x, y)
        cr.rotate(math.radians(degrees))
        _box(cr, -2, -1, 4, 8, 1.6, self.limb)
        _rect(cr, -1.6, 4.6, 3.2, 1.2, self.trim)  # a cuff
        cr.restore()

    def _details(self, cr):
        cr.set_line_width(0.8)
        cr.set_source_rgba(*self.trim, 0.9)  # light on the upper edges
        cr.move_to(-12, -9)
        cr.line_to(-12, -27)
        cr.line_to(12, -27)
        cr.stroke()
        for x in (-10.4, 9.2):  # a rivet in each corner
            for y in (-25.4, -7.4):
                _rect(cr, x, y, 1.3, 1.3, self.trim)
        _rect(cr, -12.5, -5.8, 25, 1.4, self.limb)  # a darker hem
        for x in (14.6, 16.6):  # vents in his side
            cr.move_to(x, -13 - (x - 13) * 0.7)
            cr.line_to(x, -8 - (x - 13) * 0.7)
            cr.set_source_rgba(*INK, 0.7)
            cr.stroke()

    def _face(self, cr, look, gaze, glow):
        cr.move_to(0, -26.2)  # a gem on his forehead
        for x, y in ((1.9, -23.8), (0, -21.4), (-1.9, -23.8)):
            cr.line_to(x, y)
        cr.close_path()
        cr.set_source_rgba(*self.gem, 0.7 + 0.3 * glow)
        cr.fill()
        for side in (-1, 1):
            x, y = side * 5.2 + look, -15.6 + gaze * 0.7
            light = cairo.RadialGradient(x, y, 0, x, y, 6.5)
            light.add_color_stop_rgba(0, 1, 1, 1, 0.30 + 0.25 * glow)
            light.add_color_stop_rgba(1, 1, 1, 1, 0)
            cr.set_source(light)
            cr.arc(x, y, 6.5, 0, math.tau)
            cr.fill()
            cr.set_source_rgb(*WHITE)
            cr.set_line_width(1.8)
            if self.shut:
                cr.move_to(x - 2, y)
                cr.line_to(x + 2, y)
                cr.stroke()
            elif self.mood == "done":  # happy eyes
                cr.move_to(x - 2.5, y + 1.6)
                cr.curve_to(x - 1.5, y - 2.8, x + 1.5, y - 2.8, x + 2.5, y + 1.6)
                cr.stroke()
            elif self.mood == "sad":  # they droop on the outside
                cr.move_to(x - side * 2.3, y - 3)
                cr.line_to(x + side * 2.3, y - 0.4)
                cr.line_to(x + side * 2.3, y + 3)
                cr.line_to(x - side * 2.3, y + 3)
                cr.close_path()
                cr.fill()
            else:
                _rect(cr, x - 2.3, y - 3.4, 4.6, 6.8, WHITE)
            _rect(cr, side * 8.8 - 1.2, -10.6, 2.4, 1.2, (1, 0.62, 0.95), 0.75)  # cheeks
        cr.set_source_rgb(*WHITE)  # a tiny mouth
        cr.set_line_width(1.1)
        bend = {"done": 1.8, "write": 1.0, "think": 0.0, "sad": -1.4}[self.mood]
        cr.move_to(-1.8, -9.6 - bend * 0.3)
        cr.curve_to(-0.8, -9.6 + bend, 0.8, -9.6 + bend, 1.8, -9.6 - bend * 0.3)
        cr.stroke()
