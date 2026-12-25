"""Draw the items of the themes that don't have the sword: a dragon, a spell book, a whale, a crown, the yin-yang,
a samurai helmet and the KaizenAI sign.

    venv/bin/python assets/make_items.py [NAME ...]

Nothing is downloaded: every shape is written down here and lit like cut steel. They are as big as
sword-red.png and lie on the same middle line, so swordart.py moves, cuts and lights them like the sword.
Their energy is red; the theme gives it its own colour.
"""
import os
import re
import sys

import cairo
import numpy as np
from PIL import Image

from make_sword import glow

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, MIDDLE = 1356, 384, 186
CUT = 670  # where they break: their middle
FINE = 2  # drawn this much bigger, then shrunk
LIGHT = np.array((-0.42, -0.91))
RED, HOT = np.array((0.92, 0.05, 0.12)), np.array((1.0, 0.52, 0.46))


def shape(cr, path):
    """An outline written like in SVG, with only M, L, C and Z."""
    cr.new_path()
    for kind, numbers in re.findall(r"([MLCZ])([^MLCZ]*)", path):
        n = [float(x) for x in re.findall(r"-?[\d.]+", numbers)]
        if kind == "M":
            cr.move_to(*n)
        elif kind == "Z":
            cr.close_path()
        for i in range(0, len(n), 6 if kind == "C" else 2):
            if kind == "L":
                cr.line_to(*n[i:i + 2])
            elif kind == "C":
                cr.curve_to(*n[i:i + 6])


def flip(path):
    """The same shape on the other side of the middle line."""
    turn = [0]

    def one(m):
        turn[0] += 1
        return m[0] if turn[0] % 2 else f"{2 * MIDDLE - float(m[0]):g}"
    return re.sub(r"-?[\d.]+", one, path)


class Picture:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.rgb = np.zeros((H * FINE, W * FINE, 3), np.float32)
        self.alpha = np.zeros((H * FINE, W * FINE), np.float32)
        noise = self.rng.standard_normal((H * FINE, W * FINE + 64), np.float32)
        self.brushed = np.cumsum(noise, axis=1)  # fine lines along the metal
        self.brushed = (self.brushed[:, 64:] - self.brushed[:, :-64]) / 8

    def mask(self, draw):
        """What draw(cr) covers: (where, 0..1 for each pixel there). Only that part, to save memory."""
        s = cairo.ImageSurface(cairo.FORMAT_A8, W * FINE, H * FINE)
        cr = cairo.Context(s)
        cr.scale(FINE, FINE)
        draw(cr)
        s.flush()
        cover = np.ndarray((H * FINE, s.get_stride()), np.uint8, s.get_data())[:, :W * FINE]
        rows, cols = np.nonzero(cover.any(axis=1))[0], np.nonzero(cover.any(axis=0))[0]
        where = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
        return where, cover[where].astype(np.float32) / 255

    @staticmethod
    def grid(where):
        """The place of each pixel there: y, x."""
        y, x = np.ogrid[where]
        shape_ = y.size, x.size
        return (np.broadcast_to((y + 0.5) / FINE, shape_).astype(np.float32),
                np.broadcast_to((x + 0.5) / FINE, shape_).astype(np.float32))

    def put(self, where, colour, alpha):
        rgb = self.rgb[where]
        rgb += (np.asarray(colour, np.float32) - rgb) * alpha[..., None]  # not multiplied by alpha
        self.alpha[where] += alpha * (1 - self.alpha[where])

    def outline(self, path):
        s = cairo.ImageSurface(cairo.FORMAT_A8, 1, 1)
        cr = cairo.Context(s)
        cr.set_tolerance(0.4)
        shape(cr, path)
        return np.array([p for _kind, p in cr.copy_path_flat() if p])

    def metal(self, path, bevel=9, inside="dark", hot=None, bright=1.0, tint=None):
        """A piece of steel with a bevelled edge. inside: dark, steel or pearl. hot(x, y): where its edge glows, 0..1."""
        where, cover = self.mask(lambda cr: (shape(cr, path), cr.fill()))
        y, x = self.grid(where)
        near, nx, ny = np.full(x.shape, 1e9, np.float32), np.zeros_like(x), np.zeros_like(x)
        points = self.outline(path)
        for a, b in zip(points, np.roll(points, -1, axis=0)):  # how far to the edge, and which way
            d = b - a
            if d @ d < 1e-6:
                continue
            u = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / (d @ d), 0, 1)
            ex, ey = a[0] + u * d[0] - x, a[1] + u * d[1] - y
            far = np.hypot(ex, ey)
            closer = far < near
            near = np.where(closer, far, near)
            nx, ny = np.where(closer, ex, nx), np.where(closer, ey, ny)
        size = np.maximum(near, 1e-6)
        lit = np.clip(0.5 + 0.5 * (nx / size * LIGHT[0] + ny / size * LIGHT[1]), 0, 1)
        grain = self.brushed[where]
        edge = 0.13 + 0.62 * lit ** 1.6 + 0.055 * grain + 0.10 * np.exp(-((lit - 0.75) / 0.08) ** 2)
        middle = (0.055 + 0.012 * grain) if inside == "dark" else (0.27 + 0.05 * grain + 0.10 * (lit - 0.5))
        if inside == "pearl":
            edge, middle = 0.40 + 0.5 * lit + 0.03 * grain, 0.84 + 0.035 * grain + 0.05 * (lit - 0.5)
        inner = np.clip((near - bevel) * 1.4, 0, 1)
        light = edge * (1 - inner) + middle * inner
        light = light + 0.34 * lit * np.exp(-((near - bevel) / 0.8) ** 2)      # the ridge catches the light
        light = light + 0.30 * lit * np.exp(-((near - 1.8) / 0.8) ** 2)        # and so does the very edge
        light = np.clip(light * bright, 0.02, 0.97) * np.clip(0.25 + near / 1.3, 0, 1)
        colour = light[..., None] * np.array((1.0, 0.985, 1.015))
        if tint is not None:
            colour = np.minimum(colour * np.array(tint), 1)
        if hot is not None:
            warm = np.clip(hot(x, y), 0, 1) * np.exp(-np.maximum(0, near - 1) / (bevel * 0.9))
            colour = colour * (1 - 0.8 * warm[..., None]) + (RED * (0.45 + 0.75 * light[..., None])) * warm[..., None]
        self.put(where, colour, cover)
        deep = np.zeros_like(self.alpha)
        deep[where] = inner * cover
        return deep

    def rod(self, x0, x1, r, dark=True, wrap=False):
        """A round shaft along the middle line. wrap: bound with leather."""
        where, cover = self.mask(lambda cr: (cr.rectangle(x0, MIDDLE - r, x1 - x0, 2 * r), cr.fill()))
        y, x = self.grid(where)
        v = np.clip((y - MIDDLE) / r, -1, 1)
        light = (0.05 if dark else 0.14) + (0.42 if dark else 0.72) * np.exp(-((v + 0.48) / 0.22) ** 2) \
            + 0.12 * np.exp(-((v - 0.72) / 0.14) ** 2) + 0.02 * self.brushed[where]
        if wrap:
            light = 0.05 + 0.17 * np.exp(-((v + 0.35) / 0.4) ** 2)
            for slope in (1, -1):
                light *= 0.35 + 0.65 * np.clip(np.abs(((x + slope * y * 0.9) / 17) % 1 - 0.5) * 9 - 0.35, 0, 1)
            light += 0.03 * self.rng.random(light.shape)
        light = light * np.clip((1 - np.abs(v)) * r / 1.2, 0.1, 1)
        self.put(where, np.clip(light, 0, 1)[..., None], cover)

    def ring(self, x, r, wide=12):
        """A steel band around the shaft."""
        a, b, m = x - wide / 2, x + wide / 2, MIDDLE
        self.metal(f"M{a} {m - r + 3}L{a + 3} {m - r}L{b - 3} {m - r}L{b} {m - r + 3}L{b} {m + r - 3}"
                   f"L{b - 3} {m + r}L{a + 3} {m + r}L{a} {m + r - 3}Z", 3.5, "steel")

    def energy(self, lines, within=None, width=2.0, ink=False):
        """Glowing cracks. lines: [(x, y), ...] each; they get their jags here."""
        for line in lines:
            jagged = [line[0]]
            for a, b in zip(line, line[1:]):
                n = max(1, round(np.hypot(b[0] - a[0], b[1] - a[1]) / 17))
                for k in range(1, n + 1):
                    shake = self.rng.uniform(-3.6, 3.6, 2) if k < n else (0, 0)
                    jagged.append((a[0] + (b[0] - a[0]) * k / n + shake[0], a[1] + (b[1] - a[1]) * k / n + shake[1]))
            for size, strength, colour in ((9, 0.16, RED), (4.6, 0.42, RED), (2.1, 0.95, RED), (0.9, 0.9, HOT)):
                if ink:  # black cracks, for white metal
                    colour = np.array((0.04, 0.04, 0.06))
                def draw(cr, size=size):
                    cr.set_line_width(size * width / 2)
                    cr.set_line_join(cairo.LINE_JOIN_ROUND)
                    cr.set_line_cap(cairo.LINE_CAP_ROUND)
                    cr.move_to(*jagged[0])
                    for p in jagged[1:]:
                        cr.line_to(*p)
                    cr.stroke()
                where, there = self.mask(draw)
                there = there * strength * (self.alpha if within is None else within)[where]
                rgb = self.rgb[where]
                rgb += (colour.astype(np.float32) - rgb) * there[..., None]

    def crystal(self, x, y, tip_x, tip_y, wide):
        """A splinter of glowing ice."""
        along = np.array((tip_x - x, tip_y - y), float)
        along /= np.hypot(*along)
        side = np.array((-along[1], along[0])) * wide
        neck = np.array((tip_x, tip_y)) - along * wide * 1.9
        ridge = np.array((x, y)) + side * 0.25, neck + side * 0.25
        a, b = np.array((x, y)) - side, np.array((x, y)) + side
        tip = np.array((tip_x, tip_y))
        for points, light in (((a, neck - side * 0.85, tip, ridge[1], ridge[0]), 0.60), ((b, neck + side * 0.85, tip, ridge[1], ridge[0]), 0.24)):
            def draw(cr, points=points):
                cr.move_to(*points[0])
                for p in points[1:]:
                    cr.line_to(*p)
                cr.close_path()
                cr.fill()
            where, there = self.mask(draw)
            self.put(where, light * 0.8 + RED * (0.25 + light * 0.45), there)

        def shine(cr):
            cr.set_line_width(1.3)
            for p, q in ((a, neck - side * 0.85), (neck - side * 0.85, tip), (ridge[0], ridge[1]), (ridge[1], tip)):
                cr.move_to(*p)
                cr.line_to(*q)
            cr.stroke()
        where, there = self.mask(shine)
        self.put(where, (1, 0.80, 0.80), there * 0.85)

    def gem(self, x, y, w, h):
        """A cut stone in a steel setting."""
        k = 1.42
        self.metal(f"M{x} {y - h * k}L{x + w * k} {y}L{x} {y + h * k}L{x - w * k} {y}Z", 6, "dark", bright=1.1)
        for (dx1, dy1), (dx2, dy2), c in (((0, -h), (w, 0), (1, 0.16, 0.22)), ((w, 0), (0, h), (0.55, 0.01, 0.06)),
                                          ((0, h), (-w, 0), (0.78, 0.03, 0.10)), ((-w, 0), (0, -h), (1, 0.42, 0.42))):
            def draw(cr):
                cr.move_to(x, y)
                cr.line_to(x + dx1, y + dy1)
                cr.line_to(x + dx2, y + dy2)
                cr.close_path()
                cr.fill()
            where, there = self.mask(draw)
            self.put(where, c, there)

        def middle(cr):
            for dx, dy in ((0, -h), (w, 0), (0, h), (-w, 0)):
                cr.line_to(x + dx * 0.4, y + dy * 0.4)
            cr.close_path()
            cr.fill()
        where, there = self.mask(middle)
        self.put(where, (1, 0.80, 0.78), there * 0.9)

    def save(self, name):
        data = np.dstack((np.clip(self.rgb, 0, 1), np.clip(self.alpha, 0, 1)))
        im = Image.fromarray((data * 255).round().astype(np.uint8), "RGBA").resize((W, H), Image.LANCZOS)
        im.save(os.path.join(HERE, name + ".png"), optimize=True)
        glow(im, (255, 0, 0)).resize((W // 2, H // 2)).save(os.path.join(HERE, name + "-glow.png"), optimize=True)
        print(name)


def mirror(path):
    """The same shape on the other side of the cut."""
    turn = [0]

    def one(m):
        turn[0] += 1
        return m[0] if turn[0] % 2 == 0 else f"{2 * CUT - float(m[0]):g}"
    return re.sub(r"-?[\d.]+", one, path)


def circle(x, y, r):
    k = 0.5523 * r
    return (f"M{x - r} {y}C{x - r} {y - k:g} {x - k:g} {y - r} {x} {y - r}C{x + k:g} {y - r} {x + r} {y - k:g} {x + r} {y}"
            f"C{x + r} {y + k:g} {x + k:g} {y + r} {x} {y + r}C{x - k:g} {y + r} {x - r} {y + k:g} {x - r} {y}Z")


def book(p):
    """An open spell book."""
    cover = "M670 112L372 92L350 108L350 268L372 286L670 276Z"
    spike = "M404 98C376 96 352 84 326 56C330 92 336 116 352 136L372 118Z"
    page = "M664 128C612 96 520 92 384 108L384 262C520 246 612 250 664 270Z"
    for side in (str, mirror):
        p.metal(side(cover), 9, "dark", lambda x, y: 0.8 + 0 * x)
        for q in (spike, flip(spike)):
            p.metal(side(q), 7, "steel")
        p.metal(side(page), 4, "pearl", bright=0.86)
        inner = p.alpha.copy()
        at = lambda x, y, side=side: (x if side is str else 2 * CUT - x, y)  # noqa: E731
        for row in range(6):  # glowing writing, in words
            x = 408
            while x < 636:
                long = p.rng.uniform(16, 44)
                bend = lambda q: 128 + 21 * row + 10 * ((q - 520) / 130) ** 2 - 6 + (q > 600) * (q - 600) * 0.15  # noqa: E731
                far = min(x + long, 640)
                p.energy([[at(x, bend(x)), at(far, bend(far))]], inner, 1.15, ink=row % 3 == 2)
                x += long + 11
    p.metal("M656 104L670 90L684 104L684 276L670 294L656 276Z", 6, "steel")
    p.gem(670, 186, 20, 26)


def whale(p):
    p.metal("M812 158C832 128 860 112 900 110C888 130 890 152 908 172Z", 7, "steel")
    body = ("M236 196C240 140 300 104 400 96C520 86 650 104 760 136C850 160 930 172 1010 160C1040 156 1062 144 1080 124"
            "C1060 108 1036 92 1000 88C1050 66 1094 80 1114 110C1136 76 1182 60 1230 76C1192 88 1162 108 1146 138"
            "C1122 186 1060 216 980 226C860 240 760 268 640 284C500 300 360 290 290 256C256 240 236 220 236 196Z")
    inner = p.metal(body, 14, "dark", lambda x, y: 0.55 * (y < 180))
    belly = ("M244 212C300 230 420 234 540 230C640 228 720 230 790 242C720 262 640 276 560 283"
             "C440 293 330 282 290 254C262 240 248 226 244 212Z")
    white = p.metal(belly, 5, "pearl", bright=0.92)
    p.energy([[(270 + 6 * k, 226 + 9 * k), (440, 240 + 9 * k), (720 - 38 * k, 242 + 8 * k)] for k in range(1, 5)], white, 0.9, ink=True)
    p.energy([[(420, 128), (560, 126), (700, 148), (840, 184), (980, 194), (1090, 158)], [(560, 126), (600, 168), (690, 186)],
              [(700, 148), (740, 128)], [(840, 184), (800, 214)], [(980, 194), (1030, 182)]], inner)
    for x, y, r in ((470, 160, 5), (520, 190, 3.5), (590, 200, 4.5), (660, 206, 3), (760, 206, 4), (890, 202, 3.5), (930, 184, 3), (430, 190, 3)):
        where, there = p.mask(lambda cr: (cr.arc(x, y, r, 0, 7), cr.fill()))
        p.put(where, HOT, there)
    p.metal("M452 232C480 274 530 316 616 334C606 292 590 262 562 232Z", 9, "steel", lambda x, y: (y - 290) / 40)
    p.energy([[(240, 206), (300, 220), (372, 214)]], None, 1.1, ink=True)
    p.gem(330, 188, 9, 11)


def crown(p):
    """A crown of ice on a branch of ice."""
    for side in (-1, 1):
        for x, tip, y, wide in ((330, 440, 186, 15), (250, 380, 172, 8), (260, 360, 200, 8), (330, 400, 176, 6)):
            p.crystal(CUT + side * x * 0.5, 186 + (y - 186) * 0.6, CUT + side * tip, y, wide)
    for x, tip_x, tip_y, wide in ((142, 172, 78, 15), (84, 98, 58, 16), (30, 36, 54, 14)):
        for side in (-1, 1):
            p.crystal(CUT + side * x, 176, CUT + side * tip_x, tip_y, wide)
    for x, tip_x, tip_y, wide in ((176, 224, 60, 18), (116, 140, 30, 22), (56, 66, 44, 19), (0, 0, 13, 27)):
        for side in (-1, 1)[:2 if x else 1]:
            p.crystal(CUT + side * x, 180, CUT + side * tip_x, tip_y, wide)
    band = "M474 142C560 176 780 176 866 142L856 208C780 238 560 238 484 208Z"
    inner = p.metal(band, 10, "steel", lambda x, y: 0.35 * (y > 200))
    p.energy([[(500, 180), (560, 198), (630, 204)], [(840, 180), (780, 198), (710, 204)]], inner, 1.4)
    for x, y in ((548, 192), (792, 192)):
        p.gem(x, y, 10, 13)
    p.gem(670, 198, 21, 27)


def yinyang(p):
    """Only the sign. Its inside turns: swordart.py draws it again on top."""
    p.metal(circle(670, 186, 128), 11, "steel")
    p.metal(circle(670, 186, 116), 4, "dark")
    where, there = p.mask(lambda cr: (shape(cr, circle(670, 186, 111)), cr.fill()))
    p.put(where, (0.93, 0.93, 0.95), there)
    r = 111
    where, there = p.mask(lambda cr: (cr.arc(670, 186, r, np.pi / 2, 1.5 * np.pi), cr.arc(670, 186 - r / 2, r / 2, -np.pi / 2, np.pi / 2),
                                      cr.arc_negative(670, 186 + r / 2, r / 2, -np.pi / 2, np.pi / 2), cr.fill()))
    p.put(where, (0.03, 0.03, 0.05), there)


def dragon(p):
    """A dragon from the front, with its wings spread."""
    for side in (str, mirror):
        wing = ("M622 196C588 150 540 112 478 88C364 84 250 106 142 160C204 160 244 176 264 204C234 220 214 242 200 272"
                "C250 256 300 258 338 282C342 304 354 326 374 346C398 308 436 286 486 282C530 280 574 272 616 252Z")
        skin = p.metal(side(wing), 7, "dark", lambda x, y: 0.35 + (y - 200) / 90)
        at = lambda x, y, side=side: (x if side is str else 2 * CUT - x, y)  # noqa: E731
        p.energy([[at(*q) for q in line] for line in (
            [(596, 232), (520, 200), (470, 150)], [(520, 200), (430, 236), (360, 268)], [(430, 236), (400, 190), (408, 130)],
            [(360, 190), (300, 206), (250, 238)], [(340, 130), (290, 156), (222, 162)], [(560, 262), (540, 226)])], skin, 1.35)
        for bone in ("M622 206C590 160 542 120 474 80L462 92C520 130 566 172 600 226Z",
                     "M486 84C370 72 244 98 128 162C250 118 370 100 478 100Z", "M474 90C370 130 270 190 196 282C286 204 380 146 484 100Z",
                     "M472 92C420 170 384 256 374 358C402 262 440 178 488 98Z", "M470 78C462 60 446 46 424 40C444 58 450 74 452 96L482 104Z"):
            p.metal(side(bone), 5, "steel", lambda x, y: (y - 250) / 80)
    p.metal("M632 226C616 270 632 316 670 372C708 316 724 270 708 226Z", 9, "dark", lambda x, y: (y - 270) / 60)
    for k in range(3):  # scales on its chest
        y, w = 262 + 26 * k, 30 - 8 * k
        p.metal(f"M{670 - w} {y}L670 {y + 9}L{670 + w} {y}L670 {y + 26}Z", 4, "steel")
    for side in (str, mirror):
        for horn in ("M648 92C606 84 576 58 566 10C592 42 624 56 664 66Z", "M626 132C590 134 560 118 542 86C546 130 578 160 628 164Z",
                     "M630 176C606 182 586 178 566 164C578 192 604 204 636 202Z"):
            p.metal(side(horn), 6, "steel", lambda x, y: (62 - y) / 60, bright=1.12)
    skull = ("M670 44L704 74L738 116C738 148 718 166 716 190C714 226 700 254 670 266C640 254 626 226 624 190"
             "C622 166 602 148 602 116L636 74Z")
    inner = p.metal(skull, 11, "dark", lambda x, y: 0.3 * (y > 220))
    p.energy([[(670, 76), (668, 112), (672, 140)], [(668, 104), (640, 92)], [(671, 112), (700, 94)]], inner, 1.5)
    p.metal("M670 132L684 176L690 226L670 240L650 226L656 176Z", 6, "steel")
    for side in (str, mirror):
        p.metal(side("M664 164L650 138L604 112L612 144L650 172Z"), 6, "steel", bright=1.1)
        where, there = p.mask(lambda cr: (shape(cr, side("M614 150L652 178L648 188C630 186 618 172 614 150Z")), cr.fill()))
        p.put(where, (0.02, 0.01, 0.02), there)
        x = lambda q, side=side: q if side is str else 2 * CUT - q  # noqa: E731
        p.energy([[(x(621), 162), (x(645), 181)]], None, 2.2)
        p.energy([[(x(655), 222), (x(661), 230)]], None, 1.6)
        p.metal(side("M646 236L662 246L652 276Z"), 3, "pearl")
    p.gem(670, 96, 11, 15)


GOLD, LACQUER = (1.12, 0.80, 0.26), (1.5, 0.10, 0.13)


def kabuto(p):
    """A samurai's helmet and mask, in front of a katana in its scabbard."""
    p.metal("M160 180C420 170 700 170 930 176L930 198C700 192 420 192 160 204L150 192Z", 6, "dark", lambda x, y: 0.75 + 0 * x)
    for x in (250, 400, 470):
        p.metal(f"M{x} 172L{x + 16} 171L{x + 16} 201L{x} 202Z", 4, "steel", tint=GOLD)
    p.rod(944, 1180, 12, wrap=True)
    p.metal("M930 158L946 158L950 186L946 214L930 214L926 186Z", 5, "steel", tint=GOLD)
    p.metal("M1176 172L1196 174L1202 186L1196 198L1176 200Z", 5, "steel", tint=GOLD)
    for k in range(3):  # the plates that guard the neck
        y, out = 176 + 25 * k, 20 * k
        plate = f"M572 {y - 8}C534 {y} {492 - out} {y + 6} {456 - out} {y + 34}C{500 - out} {y + 44} 552 {y + 42} 592 {y + 30}Z"
        for side in (str, mirror):
            p.metal(side(plate), 6, "dark", lambda x, y, y0=y: (y - y0 - 12) / 18)
    bowl = "M540 186C536 106 590 64 670 60C750 64 804 106 800 186C760 170 580 170 540 186Z"
    inner = p.metal(bowl, 9, "dark", lambda x, y: 0.4 * (y < 110))
    p.energy([[(670 + 118 * t, 172), (670 + 92 * t, 112), (670 + 22 * t, 70)] for t in (-0.85, -0.5, 0.5, 0.85)], inner, 1.1)
    horn = "M654 146C600 140 548 104 530 14C552 66 592 98 660 110Z"
    for side in (str, mirror):
        p.metal(side(horn), 7, "steel", bright=1.15, tint=GOLD)
    p.metal("M590 204C640 192 700 192 750 204C756 250 734 288 704 310L670 324L636 310C606 288 584 250 590 204Z", 12, "steel", tint=LACQUER)
    p.metal("M522 190C580 156 760 156 818 190C806 208 786 212 764 208C700 194 640 194 576 208C554 212 534 208 522 190Z", 8, "steel", tint=(0.55, 0.52, 0.55))
    p.metal("M660 210L680 210L690 252L670 262L650 252Z", 6, "steel", tint=LACQUER)
    dark = (0.02, 0.01, 0.02)
    eye = "M602 212L656 228L648 240C632 242 612 236 602 212Z"
    for side in (str, mirror):
        where, there = p.mask(lambda cr: (shape(cr, side(eye)), cr.fill()))
        p.put(where, dark, there)
        x = lambda q, side=side: q if side is str else 2 * CUT - q  # noqa: E731
        p.energy([[(x(614), 223), (x(646), 234)]], None, 1.6)
    where, there = p.mask(lambda cr: (shape(cr, "M620 276C640 262 700 262 720 276C708 298 632 298 620 276Z"), cr.fill()))
    p.put(where, dark, there)
    for x, y, h in ((632, 272, 10), (646, 268, 9), (660, 267, 8), (680, 267, 8), (694, 268, 9), (708, 272, 10)):
        p.metal(f"M{x - 6} {y}L{x + 6} {y}L{x} {y + h}Z", 2, "pearl")
    for x in (638, 702):
        p.metal(f"M{x - 5} 292L{x + 5} 292L{x} 274Z", 2, "pearl")
    p.metal(circle(670, 128, 25), 7, "steel", bright=1.1, tint=GOLD)


def kaizen(p):
    """The name of KaizenAI on a black sign, between two flashes. The name comes from kaizen-logo.png."""
    flash = "M124 84L178 74L166 126L206 120L112 236L134 164L92 170Z"
    for side in (str, mirror):
        p.metal(side(flash), 5, "steel", bright=1.25, tint=GOLD)
    p.metal("M206 112L1134 112L1150 128L1150 244L1134 260L206 260L190 244L190 128Z", 7, "dark", bright=1.1, tint=GOLD)

    def dots(cr):  # print dots, as on the poster
        for i in range(58):
            for j in range(8):
                x, y = 216 + 16 * i + 8 * (j % 2), 128 + 16 * j
                r = 5.2 * max(0, abs(x - CUT) / 440 - 0.35) * (0.4 + 0.6 * j / 7)
                if r > 0.5:
                    cr.new_sub_path()
                    cr.arc(x, y, r, 0, 7)
        cr.fill()
    where, there = p.mask(dots)
    p.put(where, (0.79, 0.59, 0.0), there * 0.5)
    logo = Image.open(os.path.join(HERE, "kaizen-logo.png")).convert("RGB").crop((46, 246, 504, 310))
    wide = 880 * FINE
    big = np.asarray(logo.resize((wide, round(64 * wide / 458)), Image.LANCZOS), np.float32) / 255
    cover = np.clip(((1 - big[..., 2]) / 0.157 - 0.5) * 2.2 + 0.5, 0, 1)  # the name is cream and gold on white
    gold = np.arange(wide) > (397 - 46) * wide / 458
    top, left = round(186 * FINE - big.shape[0] / 2), round(CUT * FINE - wide / 2)
    where = slice(top, top + big.shape[0]), slice(left, left + wide)
    colour = np.where(gold[None, :, None], (0.86, 0.645, 0.02), (0.955, 0.925, 0.85))
    p.put(where, np.broadcast_to(colour, big.shape), cover)


ALL = {"dragon": dragon, "book": book, "whale": whale, "crown": crown, "yinyang": yinyang, "kabuto": kabuto, "kaizen": kaizen}

if __name__ == "__main__":
    for name in sys.argv[1:] or ALL:
        picture = Picture(3)
        ALL[name](picture)
        picture.save(name)
