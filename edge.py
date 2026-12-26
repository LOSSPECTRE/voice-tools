"""The light of the calm themes: the lower half of the screen's edge glows while you speak, and brighter with the voice.

It starts below the listening box, runs to both corners and climbs to the middle of the sides. Only three thin strips
are drawn, not the whole screen, so it costs little. The windows that show them are EdgeLight in dictate.py and desktop.py.
"""
import math

import cairo
import numpy as np


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class EdgeArt:
    DEEP = 84            # how far the light reaches into a screen 1080 high
    IN, OUT = 0.6, 0.45  # seconds to run along the edge, and to go back

    def lay(self, width, height, theme, accent):
        """Prepares the strips, self.strips: (x, y, w, h) on a screen of width x height."""
        k = self.unit = height / 1080
        deep, half = round(self.DEEP * k), height // 2
        self.half_w, self.side_h = width / 2, height - half - deep
        self.strips = [(0, height - deep, width, deep), (0, half, deep, self.side_h), (width - deep, half, deep, self.side_h)]
        self.colour = theme.colours[accent][0]
        # Ink doesn't shine: a dark colour is a line at the very edge, and the light around it is white
        self.glow = (1, 1, 1) if max(self.colour) < 0.5 else self.colour
        x, y = np.arange(width) + 0.5, np.arange(deep) + 0.5
        across, down = np.minimum(x, width - x), deep - y
        self.masks = []
        for shine in (lambda d: np.exp(-(d / (3.2 * k)) ** 2), lambda d: np.exp(-d / (21 * k)) * np.clip(1 - d / deep, 0, 1)):
            beside, below = shine(across), shine(down)
            corner = 1 - (1 - beside[None, :]) * (1 - below[:, None])
            side = np.repeat(shine(y)[None, :], self.side_h, 0)
            self.masks.append([self._mask(a) for a in (corner, side, side[:, ::-1])])

    @staticmethod
    def _mask(alpha):
        h, w = alpha.shape
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_A8, w)
        data = np.zeros((h, stride), np.uint8)
        data[:, :w] = np.round(255 * alpha)
        return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_A8, w, h, stride)

    def rest(self):
        self.shown = self.loud = self.t = 0.0

    def step(self, dt, on, level):
        """Moves it on. False when there is nothing left to see."""
        self.t += dt
        self.shown = min(1.0, max(0.0, self.shown + (dt / self.IN if on else -dt / self.OUT)))
        level = min(1.0, max(0.0, level)) if on else 0.0
        self.loud += (level - self.loud) * min(1.0, dt * (14 if level > self.loud else 5))
        return on or self.shown > 0

    def bright(self, s):
        """How bright it is at s, measured along the edge from the middle of the bottom."""
        long, soft = self.half_w + self.side_h, 300 * self.unit
        run = ease((ease(self.shown) * (long + soft) - s) / soft)
        end = ease((long - s) / (0.55 * self.side_h))  # fades out towards the middle of the screen
        return run * end * (0.86 + 0.14 * math.sin(s / (190 * self.unit) - 2.6 * self.t))

    def paint(self, cr, i):
        """Strip i, with its corner at 0, 0. Only light on top of what is there already."""
        _, _, w, h = self.strips[i]
        steps = 32 if i == 0 else 12
        line = (0, 0, w, 0) if i == 0 else (0, h, 0, 0)
        shine = [(n / steps, self.bright(abs(n / steps * w - self.half_w) if i == 0 else self.half_w + n / steps * h))
                 for n in range(steps + 1)]
        for mask, colour, alpha in ((1, (0, 0, 0), 0.22),  # a little shade, or it would not show on a white page
                                    (1, self.glow, 0.58 + 0.4 * self.loud), (0, self.colour, 0.88 + 0.12 * self.loud)):
            light = cairo.LinearGradient(*line)
            for at, b in shine:
                light.add_color_stop_rgba(at, *colour, alpha * b)
            cr.set_source(light)
            cr.mask_surface(self.masks[mask][i], 0, 0)
