"""The themes: colours, sounds and item with its kind of energy, the answer box, the control panel and Rush.

The style sheets and drawings are written in the violet of the first theme. A theme turns those
violets into its own colour and keeps how light they are, so everything stays as easy to read.
A new theme needs an entry in THEMES and its sounds (assets/make_sounds.py). The calm ones, for people who like it
plain, have no item, halves or screen effect: a small shape (minimal.py), a simple box and quiet sounds they share.
"""
import colorsys
import dataclasses
import functools
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


@dataclasses.dataclass(frozen=True)
class Theme:
    key: str
    name: str
    about: str
    item: str          # sword | dragon | book | whale | crown | yinyang | kabuto | kaizen (assets/make_items.py)
    style: str         # how its energy moves: storm | void | tide | fire | frost | balance | bloom | rise (swordart.py, sparks.py)
    dictate: tuple     # the sword while you dictate: (colour, the brighter colour in its middle)
    ask: tuple         # the sword while you ask, and the answer box
    rush: str          # Rush's colour, one of rush.COATS
    hue: float = None  # what violet becomes, in degrees; None: it stays
    depth: float = 1   # how colourful the dark surfaces are
    dim: float = 1     # how light they are
    soft: float = 1    # how colourful everything is: near 0 for black and white
    calm: str = ""     # the small shape of a calm theme: bars | dots | wave | dot | ring | line (minimal.py)
    light: bool = False  # dark letters on a light box; the control panel stays dark

    @property
    def colours(self):
        """By the names the sword uses: "red" is for dictation, "violet" for asking, whatever they look like."""
        return {"red": self.dictate, "violet": self.ask}

    def plain(self, accent):
        """The colour for the plain listening box."""
        if self.calm:
            return self.colours[accent][0]
        if self.hue is None:
            return {"red": (1, 0.36, 0.40), "violet": (0.655, 0.545, 0.98)}[accent]
        return tuple(0.8 * c + 0.2 for c in self.colours[accent][0])

    def rgb(self, r, g, b, boost=1.0):
        """A violet (each 0..1) in the colour of this theme. Other colours stay as they are."""
        return self.ink(r, g, b) if self.hue is None else self.ink(
            *_turn(r, g, b, self.hue, self.depth, self.dim, boost, self.soft))

    def ink(self, r, g, b):
        """A light theme turns light into dark and dark into light."""
        if not self.light:
            return r, g, b
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        return colorsys.hls_to_rgb(h, 1 - l ** 1.3, s)

    @property
    def surface(self):
        return self.rgb(0.110, 0.106, 0.133)

    def css(self, text):
        """The same for every colour in a style sheet or in markup."""
        if self.hue is None:
            return text
        turn = lambda *c: [round(255 * v) for v in self.rgb(*(int(x) / 255 for x in c))]  # noqa: E731
        text = re.sub(r"#([0-9a-fA-F]{6})\b", lambda m: "#%02X%02X%02X" % tuple(
            turn(*(int(m[1][i:i + 2], 16) for i in (0, 2, 4)))), text)
        return re.sub(r"(rgba?\()(\d+), *(\d+), *(\d+)",
                      lambda m: m[0] if m[2] == m[3] == m[4] == "0"  # shadows stay dark
                      else m[1] + "%d, %d, %d" % tuple(turn(m[2], m[3], m[4])), text)

    def sound(self, name):
        own = os.path.join(HERE, "assets", "sounds", "calm" if self.calm else self.key, name + ".wav")
        return own if os.path.exists(own) else os.path.join(HERE, "assets", "sounds", name + ".wav")


def _light(rgb):
    return sum(k * c ** 2.2 for k, c in zip((0.2126, 0.7152, 0.0722), rgb))


@functools.lru_cache(maxsize=None)
def _turn(r, g, b, hue, depth, dim, boost, soft):
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.02 or not 225 <= h * 360 <= 300:
        return r, g, b
    want = _light((r, g, b)) * boost
    if l < 0.25:
        s, want = min(1.0, s * depth), want * dim
    s *= soft
    low, high = 0.0, 1.0
    for _ in range(18):  # as light to the eye as the violet was: a teal of the same numbers would glare
        l = (low + high) / 2
        turned = colorsys.hls_to_rgb(hue / 360, l, s)
        low, high = (l, high) if _light(turned) < want else (low, l)
    return turned


def _calm(key, name, about, shape, dictate, ask, coat, hue, **more):
    return Theme(key, name, about, "", "storm", (dictate, dictate), (ask, ask), coat, hue, calm=shape, **more)


THEMES = {t.key: t for t in (
    Theme("classic", "Crimson and violet", "A sword with lightning and embers. A heavy boof.", "sword", "storm",
          ((1, 0.10, 0.16), (1, 0.62, 0.58)), ((0.55, 0.30, 1), (0.85, 0.76, 1)), "violet"),
    Theme("kaizen", "Kaizen", "The KaizenAI sign in black and gold, with print dots and flashes. A punch and a bright chime.",
          "kaizen", "rise",
          ((0.86, 0.62, 0.03), (1, 0.93, 0.70)), ((0.62, 0.72, 0.90), (1, 1, 1)), "kaizen", 44, 0.7, 0.75),
    Theme("samurai", "Samurai", "A samurai's helmet and mask, a red sun and falling petals. War drums.",
          "kabuto", "bloom",
          ((1, 0.09, 0.09), (1, 0.74, 0.58)), ((1, 0.62, 0.10), (1, 0.93, 0.66)), "samurai", 356, 0.8, 0.7),
    Theme("purple", "Dark purple", "A spell book with glowing runes and a magic circle. A deep, haunted pull.",
          "book", "void",
          ((0.62, 0.09, 0.92), (0.92, 0.68, 1)), ((1, 0.16, 0.58), (1, 0.74, 0.88)), "purple", 272, 2.3, 0.8),
    Theme("teal", "Teal", "A whale in flowing water and bubbles. An underwater thud and the whale's song.", "whale", "tide",
          ((0, 0.80, 0.70), (0.66, 1, 0.94)), ((0.16, 0.42, 1), (0.72, 0.86, 1)), "teal", 176, 1.7),
    Theme("ember", "Dragon fire", "A dragon with burning wings. A burst of fire.", "dragon", "fire",
          ((1, 0.36, 0.04), (1, 0.84, 0.45)), ((0.10, 0.48, 1), (0.70, 0.93, 1)), "orange", 24, 1.4),
    Theme("frost", "Frost", "A crown that grows ice, in drifting snow. A cold blow and breaking ice.",
          "crown", "frost",
          ((0.30, 0.68, 1), (0.86, 0.96, 1)), ((0.10, 0.92, 0.58), (0.80, 1, 0.92)), "blue", 210, 1.7),
    Theme("yinyang", "Yin and yang", "The turning sign, black and white streams. Two breaths and a deep drum.",
          "yinyang", "balance",
          ((0.95, 0.90, 0.78), (1, 1, 0.98)), ((0.26, 0.46, 0.95), (0.90, 0.95, 1)), "yinyang", 225, 1, 0.8, 0.10),
    _calm("graphite", "Graphite", "Dark grey. A few bars that move with your voice.", "bars",
          (0.86, 0.87, 0.90), (0.48, 0.66, 0.98), "black", 222, soft=0.16),
    _calm("paper", "Paper", "Black on white. Five small dots.", "dots",
          (0.17, 0.18, 0.21), (0.16, 0.38, 0.88), "black", 222, soft=0.16, light=True),
    _calm("sky", "Sky", "Calm blue. One flowing line.", "wave",
          (0.36, 0.70, 1), (0.70, 0.60, 1), "blue", 208, depth=2.6, soft=0.75),
    _calm("mint", "Mint", "Soft green. A single dot, the smallest of all.", "dot",
          (0.36, 0.85, 0.63), (0.97, 0.77, 0.38), "green", 156, depth=2.4, soft=0.6),
    _calm("blush", "Blush", "Soft pink. A microphone in a ring.", "ring",
          (0.98, 0.58, 0.70), (0.72, 0.62, 1), "pink", 342, depth=2.6, soft=0.6),
    _calm("sand", "Sand", "Warm and light. A line that grows with your voice.", "line",
          (0.76, 0.40, 0.12), (0.08, 0.47, 0.50), "gold", 34, depth=3, soft=0.9, light=True),
)}


def look(cfg):
    """The theme that gives the control panel its colours. The panel is always dark."""
    return dataclasses.replace(THEMES.get(cfg.get("panel_colours")) or of(cfg), light=False)


def sized(css, times):
    """A style sheet with all its letters bigger or smaller."""
    return re.sub(r"(font-size: )([\d.]+)(px|pt)", lambda m: f"{m[1]}{float(m[2]) * times:.1f}{m[3]}", css)


def of(cfg):
    """The theme the user chose, with the Rush they chose. The first theme if there is no such one."""
    import rush
    theme = THEMES.get(cfg.get("theme"), THEMES["classic"])
    coat = cfg.get("rush_colour")
    return dataclasses.replace(theme, rush=coat) if coat in rush.COATS else theme
