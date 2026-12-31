"""Ragnarok OS for macOS and Windows: the same dictation, sword, answer box and Rush as on Ubuntu.

It lives in the menu bar (macOS) or the notification area (Windows). The shared parts are in core.py
(speech, AI, chat) and swordart.py (drawing); system.py holds what differs between the two systems, and
desktop_panel.py is the control panel.

    python desktop.py            run it
    python desktop.py --check [speech.wav]    load everything, draw the windows once, and quit (used by the
                                 builds); with a 16 kHz recording it also writes down what it hears
"""
import json
import logging
import logging.handlers
import math
import os
import shutil
import sys
import threading
import time

import cairo
import certifi
from PySide6.QtCore import QBuffer, QByteArray, QLockFile, QObject, QPoint, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QIcon, QImage,
                           QImageReader, QLinearGradient, QPainter, QPen, QPixmap, QRegion)
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget)

if sys.platform == "darwin" and getattr(sys, "frozen", False):  # a packaged Mac app finds no certificates by itself
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())

import core
import minimal
import pictures
import rush
import system
from core import DATA, HERE, SAMPLE_RATE, Answers, Chat, Ollama, Stream, Transcriber, clean_prompt, log
import themes
import updates
from qtdraw import paint_cairo, sword_art
from edge import EdgeArt
from screens import ScreenArt
from swordart import AMBER_RGB, SURFACE_RGB, CardArt, SwordArt, draw_gem, ease, small_mark

CONFIG = os.path.join(DATA, "config.json")
SHOW = os.path.join(DATA, "show-panel")  # a second start leaves this file for the app that already runs
OVERLAY = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
           | Qt.WindowType.NoDropShadowWindowHint)
STYLE = """
#box { background-color: #131118; border: 1px solid #4A4556; border-radius: 3px; }
#inside { background-color: #131118; }
QLabel { color: #F2F0F7; font-size: 16px; background: transparent; }
#title { font-family: "Pirata One"; font-size: 24px; color: #F0E9FF; }
#status { font-family: "Pirata One"; font-size: 20px; }
#hint, #about { color: #B3AEC0; font-size: 14px; }
#caption { font-weight: 600; }
#footer, #page { color: #9A94A9; font-size: 13px; }
QTextBrowser { background: transparent; border: none; color: #F2F0F7; font-size: 16px; selection-background-color: #6D4FC4; }
QLineEdit { background: #1C1926; border: 1px solid #4A4556; border-radius: 3px; min-height: 34px; padding: 0 11px;
            color: #F2F0F7; font-size: 15px; selection-background-color: #6D4FC4; }
QLineEdit:focus { border-color: #A78BFA; }
QPushButton { color: #B3AEC0; background: transparent; border: none; border-radius: 3px; min-width: 30px; min-height: 30px;
              font-size: 16px; }
QPushButton:hover { background: rgba(255, 255, 255, 24); color: #FFFFFF; }
QPushButton:disabled { color: #4A4556; }
QPushButton[action="true"] { background: rgba(139, 80, 255, 31); border: 1px solid #5A5070; color: #F2F0F7;
                             padding: 0 13px; font-size: 14px; }
QPushButton[action="true"]:hover { background: rgba(139, 80, 255, 77); border-color: #A78BFA; }
#pill { background: #131118; border: 1px solid #6B5E8C; border-radius: 4px; color: #F2F0F7; padding: 10px 18px;
        font-family: "Pirata One"; font-size: 20px; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 70); border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }
"""

# Calm themes: round corners and plain letters
CALM_STYLE = """
#box, #inside { background: transparent; border: none; }  /* drop.py draws the glass */
#title { font-family: "Ubuntu Sans", "SF Pro Text", "Segoe UI", sans-serif; font-size: 18px; font-weight: 600; }
#status { font-family: "Ubuntu Sans", "SF Pro Text", "Segoe UI", sans-serif; font-size: 16px; }
QPushButton, QLineEdit { border-radius: 8px; }
#pill { border-radius: 22px; border-color: #3A3644; font-family: "Ubuntu Sans", "SF Pro Text", "Segoe UI", sans-serif; font-size: 16px; }
"""


def usable(cfg):
    """config.json can be edited by hand: settings that can't work get their usual value back."""
    number = lambda v: isinstance(v, (int, float)) and 0 <= v <= 5000  # noqa: E731
    for key, usual in core.DEFAULTS.items():
        value = cfg[key]
        good = number(value) if isinstance(usual, (int, float)) else isinstance(value, str)
        if key == "names":
            good = isinstance(value, (list, str))
        elif key == "panel_text":
            good = good and 0.8 <= value <= 1.6
        if key == "language":
            good = good or value is None
        elif key == "prompt_keep_alive":
            good = good or isinstance(value, int)
        elif key == "answer_box_position":
            good = value == "center" or (isinstance(value, dict) and all(number(v) for v in value.values()))
        if not good:
            log.warning("the value of %s in config.json can't be used; taking the usual one", key)
            cfg[key] = usual
    return cfg


def write_config(changes):
    """Puts the changed settings in config.json and leaves everything else in it alone."""
    try:
        with open(CONFIG, encoding="utf-8") as f:
            found = json.load(f)
        if not isinstance(found, dict):
            raise ValueError("config.json does not hold settings")
    except FileNotFoundError:
        found = {}
    except ValueError:  # broken by hand: keep a copy, then start again
        shutil.copy2(CONFIG, CONFIG + ".broken")
        found = {}
    with open(CONFIG + ".new", "w", encoding="utf-8") as f:
        json.dump({**found, **changes}, f, indent=2)
    os.replace(CONFIG + ".new", CONFIG)  # all at once: never half a file


def overlay(window, clicks_pass=False):
    window.setWindowFlags(OVERLAY | (Qt.WindowType.WindowTransparentForInput if clicks_pass else Qt.WindowType(0)))
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # typing carries on where it was
    window.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)


# --------------------------------------------------------------------------- sword, wave and sounds

class Wave(ScreenArt, QWidget):
    def __init__(self):
        super().__init__()
        overlay(self, clicks_pass=True)
        self.t0 = 0.0
        self.timer = QTimer(self, interval=16, timeout=self._tick)

    def start(self, x, y, colours, style, asking):
        area = QGuiApplication.primaryScreen().geometry()
        self.spread(x - area.x(), y - area.y(), area.width(), area.height(), colours, style, asking)
        self.t0 = time.time()
        self.setGeometry(area)
        self.show()
        self.timer.start()

    def _tick(self):
        if time.time() - self.t0 < self.TIME:
            self.update()
        else:
            self.timer.stop()
            self.hide()

    def paintEvent(self, _event):
        x = (time.time() - self.t0) / self.TIME
        if x < 1:
            small = self.picture(x)
            image = QImage(small.get_data(), self.w, self.h, small.get_stride(), QImage.Format.Format_ARGB32_Premultiplied)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(0, 0, self.w * self.SMALL, self.h * self.SMALL), image)


class EdgeStrip(QWidget):
    """One of the three strips of EdgeLight."""

    def __init__(self, light, i):
        super().__init__()
        overlay(self, clicks_pass=True)
        self.light, self.i = light, i

    def paintEvent(self, _event):
        paint_cairo(self, QPainter(self), lambda cr: self.light.paint(cr, self.i))


class EdgeLight(EdgeArt):
    """The lower half of the screen's edge, lit while a calm theme listens."""

    def __init__(self, recorder, theme):
        self.recorder, self.theme = recorder, theme
        self.windows = [EdgeStrip(self, i) for i in range(3)]
        self.on = False
        self.timer = QTimer(interval=33, timeout=self._tick)
        self.rest()

    def start(self, accent):
        area = QGuiApplication.primaryScreen().geometry()
        self.lay(area.width(), area.height(), self.theme, accent)
        for window, (x, y, w, h) in zip(self.windows, self.strips):
            window.setGeometry(area.x() + x, area.y() + y, w, h)
            window.show()
        self.on = True
        if not self.timer.isActive():
            self.time = time.time()
            self.timer.start()

    def stop(self):
        self.on = False

    def _tick(self):
        now = time.time()
        dt, self.time = min(0.1, now - self.time), now
        seen = self.step(dt, self.on, self.recorder.level)
        for window in self.windows:
            window.update() if seen else window.hide()
        if not seen:
            self.timer.stop()
            self.rest()


class Effects:
    def __init__(self, cfg):
        self.cfg = cfg
        self.window = None

    def play(self, name):
        volume = min(1.0, max(0.0, float(self.cfg["sound_volume"] or 0)))
        if volume:
            system.play(themes.of(self.cfg).sound(name), volume)

    def stop(self):
        system.quiet()

    def wave(self, x, y, accent):
        theme = themes.of(self.cfg)
        if self.cfg["screen_wave"] and not theme.calm:
            self.window = self.window or Wave()
            self.window.start(x, y, theme.colours[accent], theme.style, accent == "violet")


class Sword(SwordArt, QWidget):
    RED, VIOLET = "red", "violet"

    def __init__(self, recorder, effects, theme=SwordArt.theme):
        super().__init__()
        overlay(self, clicks_pass=True)
        self.theme = theme
        self.art = {name: sword_art(name, theme=theme) for name in theme.colours}
        self.recorder, self.effects = recorder, effects
        self.mode, self.text, self.accent = "idle", "", self.RED
        self.vis, self.closing = 0.0, False
        self.last_tick = time.time()
        self.reset()
        self.setFixedSize(self.W, self.H)
        self.timer = QTimer(self, interval=20, timeout=self._tick)
        self.hider = QTimer(self, singleShot=True, timeout=self.hide_popup)

    def animated(self):
        return True

    def engrave(self, *_):
        pass  # paintEvent writes the words with Qt

    def show_state(self, mode, text="", hide_after=None, accent=None):
        """mode: listening | working | info | error. Only problems (error) show their words."""
        self.hider.stop()
        if self.closing or not self.isVisible():
            self.start_join()
        self.accent = accent or (self.accent if self.mode != "idle" and mode != "listening" else self.RED)
        self.closing, self.mode, self.text = False, mode, text
        if hide_after:
            self.hider.start(int(hide_after * 1000))
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.x() + (area.width() - self.W) // 2, area.y() + area.height() - self.H - 6)
        self.show()
        if not self.timer.isActive():
            self.last_tick = time.time()
            self.timer.start()

    def hide_popup(self):
        if self.isVisible() and not self.closing:
            self.part_sound()
            self.closing = True

    def on_hit(self):
        self.effects.wave(self.x() + self.CUT, self.y() + self.AXIS, self.accent)

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        self.vis = min(1.0, max(0.0, self.vis + (-dt if self.closing else dt) / self.FADE))
        self.advance(now, dt)
        if self.closing and self.vis <= 0:
            self.closing, self.mode = False, "idle"
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        paint_cairo(self, painter, self.paint)
        if self.mode != "error":
            return
        font = QFont("Pirata One")
        font.setPixelSize(17)
        width = QFontMetricsF(font).horizontalAdvance(self.text)
        if width > self.WORDS_MAX:
            font.setPixelSize(max(11, int(17 * self.WORDS_MAX / width)))
            width = self.WORDS_MAX
        middle = min(self.CUT, self.OX + 437 - width / 2)
        strip = QRectF(middle - width / 2 - 34, self.AXIS - 10.5, width + 68, 21)
        dark = QLinearGradient(strip.topLeft(), strip.topRight())
        for at, alpha in ((0, 0), (0.12, 220), (0.88, 220), (1, 0)):
            dark.setColorAt(at, QColor(13, 8, 13, alpha))
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setOpacity(ease(self.vis))
        painter.fillRect(strip, dark)
        painter.setFont(font)
        painter.setPen(QColor(250, 200, 110))
        painter.drawText(strip, Qt.AlignmentFlag.AlignCenter, self.text)


class Pill(QWidget):
    """The plain listening box, which uses less processor power. Has the same methods as the sword."""

    PAD, HIGH = 28, 58
    W, H = 640, HIGH + 2 * PAD
    TEXT_X = 56          # where the words start, from the pill's left edge
    BARS, STEP = 17, 6   # sound level bars
    FADE = 0.3

    def __init__(self, recorder, theme=SwordArt.theme):
        super().__init__()
        self.theme = theme
        overlay(self, clicks_pass=True)
        self.recorder = recorder
        self.mode, self.text, self.accent = "idle", "", "red"
        self.levels = [0.0] * self.BARS
        self.vis, self.closing = 0.0, False
        self.want_w = self.cur_w = 200.0  # the pill's width, and the width drawn right now
        self.t0 = self.last_tick = time.time()
        self.words = QFont()
        self.words.setPixelSize(17)
        self.words.setWeight(QFont.Weight.Medium)
        self.setFixedSize(self.W, self.H)
        self.timer = QTimer(self, interval=20, timeout=self._tick)
        self.hider = QTimer(self, singleShot=True, timeout=self.hide_popup)

    def show_state(self, mode, text="", hide_after=None, accent=None):
        """mode: listening | working | info | error"""
        self.hider.stop()
        appearing = self.closing or not self.isVisible()
        if mode == "listening" and (appearing or self.mode != "listening"):
            self.levels = [0.0] * self.BARS
        self.accent = accent or (self.accent if self.mode != "idle" and mode != "listening" else "red")
        self.closing, self.mode, self.text, self.t0 = False, mode, text, time.time()
        bars = 18 + self.BARS * self.STEP if mode == "listening" else 0
        self.want_w = min(self.W - 2 * self.PAD, self.TEXT_X + QFontMetricsF(self.words).horizontalAdvance(text) + bars + 26)
        if appearing:
            self.cur_w = self.want_w
        if hide_after:
            self.hider.start(int(hide_after * 1000))
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.x() + (area.width() - self.W) // 2, area.y() + area.height() - self.H - 36 + self.PAD)
        self.show()
        if not self.timer.isActive():
            self.last_tick = time.time()
            self.timer.start()

    def hide_popup(self):
        self.closing = self.isVisible()

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        self.vis = min(1.0, max(0.0, self.vis + (-dt if self.closing else dt) / self.FADE))
        self.cur_w += (self.want_w - self.cur_w) * min(1.0, dt * 10)
        if self.mode == "listening":
            level = 0.0 if self.closing else min(1.0, self.recorder.level)
            for i, bar in enumerate(self.levels):  # tallest in the middle, each with its own rhythm
                shape = math.sin(math.pi * (i + 1) / (self.BARS + 1)) ** 0.7
                target = level * shape * (0.7 + 0.3 * math.sin((now - self.t0) * 8.5 + i * 1.7))
                self.levels[i] = bar + (target - bar) * min(1.0, dt * (20 if target > bar else 7.5))
        if self.closing and self.vis <= 0:
            self.closing, self.mode = False, "idle"
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, _event):
        t, shown = time.time() - self.t0, ease(self.vis)
        colour = lambda rgb, alpha=1.0: QColor.fromRgbF(*rgb, min(1.0, alpha))  # noqa: E731
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.setOpacity(shown)
        p.translate(0, 26 * (1 - shown))  # slides up while it fades in
        box = QRectF((self.W - self.cur_w) / 2, self.PAD, self.cur_w, self.HIGH)
        p.setPen(Qt.PenStyle.NoPen)
        for grow in range(10, 0, -1):  # soft shadow: many faint layers
            p.setBrush(colour((0, 0, 0), 0.004 * (11 - grow)))
            p.drawRoundedRect(box.adjusted(-grow, 3 - grow, grow, 3 + grow), self.HIGH / 2 + grow, self.HIGH / 2 + grow)
        letters = self.theme.ink(0.95, 0.94, 0.97)
        p.setPen(QPen(colour(self.theme.ink(1, 1, 1), 0.13), 1))
        surface = self.theme.rgb(*SURFACE_RGB)
        p.setBrush(colour(surface, 0.98))
        p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), self.HIGH / 2, self.HIGH / 2)

        p.setPen(Qt.PenStyle.NoPen)
        at, accent = QPointF(box.x() + 31, self.H / 2), self.theme.plain(self.accent)
        if self.mode == "listening":
            for k in range(2):  # rings that spread out from the dot
                ring = (t * 0.6 + k / 2) % 1
                p.setBrush(colour(accent, 0.34 * (1 - ring)))
                p.drawEllipse(at, 7 + 11 * ring, 7 + 11 * ring)
            p.setBrush(colour(accent))
            p.drawEllipse(at, 7 + 2 * max(self.levels), 7 + 2 * max(self.levels))
        elif self.mode == "working":
            for i in range(3):
                phase = 0.5 + 0.5 * math.sin(t * 5.2 - i * 0.9)
                p.setBrush(colour(letters, 0.3 + 0.6 * phase))
                p.drawEllipse(at + QPointF(i * 9 - 9, 2 - 5 * phase), 3, 3)
        elif self.mode == "error":
            p.setBrush(colour(AMBER_RGB))
            p.drawEllipse(at, 10.5, 10.5)
            p.setPen(QPen(colour(surface), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(at - QPointF(0, 5), at + QPointF(0, 0.8))
            p.drawPoint(at + QPointF(0, 5.2))
        else:
            p.setBrush(colour((0.43, 0.84, 0.58)))
            p.drawEllipse(at, 6 * ease(t / 0.45), 6 * ease(t / 0.45))

        p.save()
        p.setClipRect(box.adjusted(0, 0, -14, 0))  # the words stay inside while the pill changes width
        p.setFont(self.words)
        p.setPen(colour((0.95, 0.94, 0.97), ease(t / 0.32)))
        p.drawText(QRectF(box.x() + self.TEXT_X, box.y(), self.W, self.HIGH), Qt.AlignmentFlag.AlignVCenter, self.text)
        p.restore()
        if self.mode == "listening":
            x = box.right() - 26 - (self.BARS - 1) * self.STEP
            for i, level in enumerate(self.levels):
                half = 0.8 + 0.7 * math.sin(t * 4 - i * 0.6) ** 2 + 15 * level
                p.setPen(QPen(colour(accent, 0.5 + level), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x + i * self.STEP, at.y() - half), QPointF(x + i * self.STEP, at.y() + half))


class Minimal(Pill):
    """The listening box of the calm themes: a small shape without words. Only problems are told, in the plain box."""

    def __init__(self, recorder, effects, theme):
        super().__init__(recorder, theme)
        self.effects = effects
        self.light = EdgeLight(recorder, theme)

    def show_state(self, mode, text="", hide_after=None, accent=None):
        if mode != "listening":
            self.light.stop()
        elif self.effects.cfg["screen_wave"]:
            self.light.start(accent or "red")
        if mode == "listening" and (self.closing or not self.isVisible()):
            self.effects.play("sword-join")
        super().show_state(mode, text, hide_after, accent)

    def hide_popup(self):
        if self.isVisible() and not self.closing and self.mode != "error":
            self.effects.play("sword-part")
        self.light.stop()
        super().hide_popup()

    def hideEvent(self, event):  # also when a preview is cut short
        self.light.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        if self.mode == "error":
            super().paintEvent(event)
            return
        paint_cairo(self, QPainter(self), lambda cr: minimal.paint(
            cr, self.theme, self.accent, self.W / 2, self.H / 2, max(self.levels), time.time() - self.t0, self.mode, ease(self.vis)))


# --------------------------------------------------------------------------- answer box

def height_for(layout, width):
    """How tall it wants to be, with its words wrapped at this width."""
    layout.invalidate()
    layout.activate()
    return layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.sizeHint().height()


class Label(QLabel):
    def get_text(self):  # the name core.Chat uses
        return self.text()


class Before(QWidget):
    """What the box showed a moment ago. It fades out on top of what it shows now."""

    def __init__(self, parent):
        super().__init__(parent)
        self.surface = QColor("#131118")
        self.picture, self.left = QPixmap(), 0.0  # left: how much of it is still there, 1..0
        self.hide()

    def keep(self, widget):
        self.picture, self.left = widget.grab(), 1.0
        self.setGeometry(0, 0, widget.width(), 2000)  # also over what appears below it
        self.show()

    def fade(self, by):
        self.left = max(0.0, self.left - by)
        self.setVisible(self.left > 0)
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setOpacity(ease(self.left))
        painter.drawPixmap(0, 0, self.picture)
        end = self.picture.deviceIndependentSize().height()
        painter.fillRect(QRectF(0, end, self.width(), self.height() - end), self.surface)


class Overlay(QWidget):
    """Lies over the box: the frame, the sword and Rush, or the whole box while it is in two halves."""

    def __init__(self, card):
        super().__init__(card)
        self.card = card
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        paint_cairo(self, QPainter(self), self.card.paint_all)


class AnswerCard(CardArt, Chat, QWidget):
    """The answer box. Has the same methods as the one in dictate.py, which core.Answers calls."""

    FADE = 0.27  # seconds from the waiting to the answer, or to a picture
    fed = Signal(int, str)

    def __init__(self, model, effects, position=None, theme=SwordArt.theme):
        super().__init__()
        overlay(self)
        self.setWindowTitle(rush.NAME)
        self.set_model(model)
        self.effects, self.position = effects, position
        self.on_close = self.on_ask = None
        self.turns, self.at, self.asked = [], 0, ""
        self.gen, self.busy, self.failed, self.answer, self.picture = 0, False, False, "", None
        self.t0 = self.last_tick = time.time()
        self.gap = self.join_t0 = self.join_from = self.hit_at = self.done_at = self.mood_at = 0.0
        self.apart = self.closing = False
        self.shown = 1.0      # paint_halves uses it; the window's own opacity does the fading
        self.fade = 0.0
        self.part = self.was = None      # what the box shows, and what it showed before
        self.tall = self.want_tall = 0   # the height of that part now, and where it is going
        self.max_height = 480
        self.rush = rush.Rush()
        self.snapshot = None  # the box as a picture, while it is in two halves
        self._build()
        self.fed.connect(self._feed)
        self.timer = QTimer(self, interval=25, timeout=self._tick)
        self.pill = QPushButton("Answer ready")
        self.pill.setObjectName("pill")
        overlay(self.pill)
        self.pill.clicked.connect(self.expand)
        self.escape = QTimer(self, interval=25, timeout=self._look_for_escape)
        self.escape_was_down = True
        self.wear(theme)

    def wear(self, theme):
        """The box in the colours of another theme, also while it is open."""
        moves = bool(theme.calm) != bool(self.theme.calm)
        self.dress(theme)
        self.box.setFixedWidth(self.WIDTH)
        self.timer.setInterval(16 if theme.calm else 25)
        self.box.clearMask()
        self.art = None if theme.calm else sword_art("violet", self.BLADE, theme)
        if theme.calm:
            self.apart, self.gap = False, 0.0
        self.question.setContentsMargins(0, 3 if theme.calm else 31, 0, 0)
        self.top_row.setContentsMargins(22 if theme.calm else 56, 0, 14, 0)  # room for the gem
        for w in (self, self.pill):
            w.setStyleSheet(theme.css(STYLE + (CALM_STYLE if theme.calm else "")))
        self.before.surface = QColor(theme.css("#131118"))
        if self.part:  # the calm themes need other room around the box
            self._fit()
            if moves:
                self._place()
                self.timer.start()
                QTimer.singleShot(0, self._fit)  # once the words have their new width
        self.over.update()

    def showEvent(self, _event):
        self.escape_was_down = True  # held since before the box appeared: that doesn't count
        self.escape.start()

    def hideEvent(self, _event):
        self.escape.stop()

    def _look_for_escape(self):
        """Esc closes the box, though it is not the window that has the keyboard."""
        down = system.escape_down()
        if down and not self.escape_was_down and not self.closing:
            self.close_card()
        self.escape_was_down = down

    def set_model(self, model):
        self.model_name = rush.NAME + " \u00b7 " + model.split(":")[0]

    @staticmethod
    def animated():
        return True

    def _cut_x(self):
        return self.width() / 2 + (SwordArt.CUT - SwordArt.middle(self.theme)) * self.BLADE

    def _build(self):
        box = self.box = QFrame(self)
        box.setObjectName("box")
        box.setFixedWidth(self.WIDTH)
        self.over = Overlay(self)

        def text(name, wrap=True):
            t = Label()
            t.setObjectName(name)
            t.setWordWrap(wrap)
            t.setTextFormat(Qt.TextFormat.PlainText)
            return t

        def button(words, tip, do, action=False):
            b = QPushButton(words)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setProperty("action", action)
            b.clicked.connect(lambda: do())
            return b

        self.question, self.status, self.hint = text("title"), text("status"), text("hint")
        self.caption, self.about, self.footer = text("caption"), text("about"), text("footer", False)
        self.page = text("page", False)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.image = QLabel()
        for w in (self.image, self.caption, self.about):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reply = QLineEdit()
        self.reply.returnPressed.connect(self._on_reply)
        self.close_btn = button("\u2715", "Close (Esc)", self.close_card)
        self.mini_btn = button("\u2013", "Minimize", self.minimize)
        self.back_btn = button("\u2039", "Earlier answer", lambda: self._view(self.at - 1))
        self.next_btn = button("\u203a", "Later answer", lambda: self._view(self.at + 1))
        self.stop_btn = button("Stop", "Stop writing", self.stop_writing, True)
        self.copy_btn = button("Copy", "Copy the answer", self._copy, True)
        self.new_btn = button("New chat", "Forget this chat and start again", self.new_chat, True)

        def row(*items, margins=(22, 0, 16, 0)):
            line = QHBoxLayout()
            line.setContentsMargins(*margins)
            line.setSpacing(8)
            for item in items:
                line.addWidget(item, 1 if item in (self.question, self.reply, self.footer) else 0,
                               Qt.AlignmentFlag.AlignTop if item in (self.mini_btn, self.close_btn) else Qt.AlignmentFlag(0))
            return line

        self.question.setContentsMargins(0, 31, 0, 0)
        self.middle = QWidget()  # shows as much of what is inside as fits its height
        self.inside = QWidget(self.middle)
        self.inside.setObjectName("inside")
        self.inside.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.before = Before(self.middle)
        parts = QVBoxLayout(self.inside)
        parts.setContentsMargins(0, 0, 0, 0)
        for widgets, margins in (((self.status, self.hint), (70, 0, 18, 0)),
                                 ((self.view, self.image, self.caption, self.about), (18, 0, 18, 0))):
            part = QVBoxLayout()
            part.setContentsMargins(*margins)
            part.setSpacing(3)
            for w in widgets:
                part.addWidget(w)
            parts.addLayout(part)
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 10, 0, 20)
        column.setSpacing(12)
        self.top_row = row(self.question, self.mini_btn, self.close_btn, margins=(56, 0, 14, 0))
        column.addLayout(self.top_row)
        column.addWidget(self.middle)
        column.addLayout(row(self.back_btn, self.page, self.next_btn, self.reply, margins=(20, 0, 16, 0)))
        column.addLayout(row(self.footer, self.new_btn, self.stop_btn, self.copy_btn))

    # ----- what it shows

    def _show_part(self, part):
        """part: waiting, answer or picture"""
        if part != self.part:
            if self.isVisible() and not self.theme.calm:  # its glass has no colour to fade over
                self.before.keep(self.inside)
            self.was = self.part
        for name, widgets in (("waiting", (self.status, self.hint)), ("answer", (self.view,)),
                              ("picture", (self.image, self.caption, self.about))):
            for w in widgets:
                w.setVisible(name == part and (w not in (self.hint, self.about) or bool(w.text())))
        self.part = part

    def _fit(self):
        """The box follows the height of what it shows, smoothly while it is on screen."""
        if self.part == "answer":
            document = self.view.document()
            document.setTextWidth(self.WIDTH - 46)
            self.view.setFixedHeight(min(self.max_height, math.ceil(document.size().height()) + 4))
        self.want_tall = height_for(self.inside.layout(), self.WIDTH)
        self.inside.setGeometry(0, 0, self.WIDTH, self.want_tall)
        if not self.isVisible():
            self.tall = self.want_tall
        elif (self.theme.calm or self.tall != self.want_tall or self.before.left) and not self.timer.isActive():
            self.last_tick = time.time()
            self.timer.start()
        self._lay_out()

    def _lay_out(self):
        """Gives everything its size; the top of the box stays where it is."""
        self.middle.setFixedHeight(self.tall)
        height = height_for(self.box.layout(), self.WIDTH)
        self.box.setGeometry(self.PAD + self.SIDE, self.LIFT + self.PAD - 4, self.WIDTH, height)
        self.setFixedSize(self.WIDTH + 2 * (self.PAD + self.SIDE), height + self.LIFT + 2 * self.PAD + self.BELOW)
        self.over.setGeometry(self.rect())
        self.over.raise_()
        self._take_snapshot()
        self.over.update()

    def _is_picture(self):
        return not self.drop.spread(self.WIDTH) if self.theme.calm else self.gap >= 0.5

    def _take_snapshot(self):
        """In two halves the box is drawn as a picture, and the real one waits out of sight."""
        split = self._is_picture()
        if split and self.theme.calm and not self.isHidden() and self.drop.words < 0.01:
            self.snapshot = None  # a drop: there is nothing to read
            self.box.setVisible(False)
            return
        self.box.setVisible(not split)
        if split:
            image = self.box.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            self.pixels = bytearray(image.constBits())
            self.snapshot = cairo.ImageSurface.create_for_data(self.pixels, cairo.FORMAT_ARGB32, image.width(),
                                                               image.height(), image.bytesPerLine())
            self.snapshot.set_device_scale(image.devicePixelRatio(), image.devicePixelRatio())

    def begin(self, question):
        self.gen += 1
        self.busy, self.failed, self.answer, self.picture = True, False, "", None
        self.asked, self.at = question, len(self.turns)
        self.t0 = time.time()
        self.question.setText(question)
        self.pill.setText(f"{rush.NAME} is thinking\u2026")
        self.expand()
        fresh = self.closing or not self.isVisible()
        self.apart, self.closing, self.told, self.peek = not self.theme.calm, False, False, False
        if self.apart:
            self.gap = max(self.gap, self.SIDE - 6.0 if fresh else 1.0)
        self.thinking(self.gen)
        if fresh:
            self._place()
            self.fade = 0.0
            self.setWindowOpacity(float(bool(self.theme.calm)))  # glass flows in instead
            self.show()
        self.last_tick = time.time()
        self.timer.start()
        return self.gen

    def _place(self):
        """In the middle, or where answer_box_position puts its top right corner."""
        screen = QGuiApplication.primaryScreen()
        area, whole = screen.availableGeometry(), screen.geometry()
        if self.theme.calm:  # at the top of the screen, or below the menu bar of a Mac, whatever the setting says
            self.max_height = max(160, min(540, area.height() - 16 - 233 - self.BELOW))
            self.move(area.x() + (area.width() - self.width()) // 2, area.y())
            return
        if isinstance(self.position, dict):
            left = whole.x() + whole.width() - int(self.position.get("right", 60)) + self.PAD + self.SIDE - self.width()
            top = max(area.y() + self.LIFT, whole.y() + int(self.position.get("top", 140)))
        else:
            left = area.x() + (area.width() - self.width()) // 2
            top = area.y() + max(self.LIFT, (area.height() - 440) // 2)
        self.max_height = max(160, min(540, area.y() + area.height() - 16 - top - 233))
        self.move(left, top - (self.PAD - 4) - self.LIFT)

    def _waiting(self, status, hint="", footer=None):
        self.status.setText(status)
        self.status.setStyleSheet(self.theme.css("color: #FBCF7A;") if self.failed else "")
        self.hint.setText(hint)
        if footer is not None:
            self.footer.setText(footer)
        self._show_part("waiting")
        self._buttons()

    def thinking(self, gen):
        if gen == self.gen and self.busy:
            self._waiting(f"{rush.NAME} is thinking\u2026", footer=f"{self.model_name} \u00b7 on this computer")

    def loading(self, gen):
        if gen == self.gen and self.busy and not self.answer:
            self._waiting(f"{rush.NAME} is waking up\u2026", "The first answer after a break takes longer.")

    def searching(self, gen):
        if gen == self.gen and self.busy:
            self._waiting(f"{rush.NAME} is looking for a picture\u2026", footer="searching the internet")

    def feed(self, gen, text):  # called from the AI's thread
        self.fed.emit(gen, text)

    def _feed(self, gen, text):
        if gen == self.gen and self.busy:
            self._show_text(text)

    def _show_text(self, text):
        self.answer = text
        self._join()
        bar = self.view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 8
        self.view.setMarkdown(text)
        self._show_part("answer")
        self._buttons()
        bar.setValue(bar.maximum() if at_end and self.busy else 0)

    def finish(self, gen, text, seconds):
        if gen != self.gen:
            return
        self.busy, self.done_at = False, time.time()
        self.footer.setText(f"{self.model_name} \u00b7 on this computer \u00b7 {seconds:.0f} s")
        self.answer = text
        self._remember(text)
        self._show_text(text)
        self.pill.setText("Answer ready")

    def show_picture(self, gen, picture, image, seconds):
        if gen != self.gen or not self.busy:
            return
        self.busy, self.done_at = False, time.time()
        self._join()
        self.footer.setText(f"from {picture['source']} \u00b7 {seconds:.0f} s")
        self._remember(picture["title"], picture, image)
        self._put_picture(picture, image)
        self.pill.setText("Picture ready")

    def _put_picture(self, picture, image):
        scale = self.devicePixelRatioF()
        pixmap = QPixmap.fromImage(image.scaled(
            int((self.WIDTH - 48) * scale), int((self.max_height - 62) * scale),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        pixmap.setDevicePixelRatio(scale)
        self.image.setPixmap(pixmap)
        self.caption.setText(picture["title"])
        self.about.setText(picture["about"])
        self.picture, self.answer = image, picture["title"]
        self._show_part("picture")
        self._buttons()

    def fail(self, gen, message, hint=""):
        if gen == self.gen:
            self.busy, self.failed = False, True
            self._join()
            self._waiting(message, hint, self.model_name)
            self.pill.setText("No answer")

    def _join(self):
        if self.apart:
            self.apart = False
            self.join_t0, self.join_from = time.time(), self.gap
            if not self.failed:
                self.effects.play("box-join")
            self.timer.start()
        elif self.theme.calm and not self.told:  # it has no halves: just the sound, once for each answer
            self.told = True
            if not self.failed:
                self.effects.play("box-join")

    def _view(self, i):
        if self.busy or not 0 <= i < len(self.turns):
            return
        turn = self.turns[i]
        self.at, self.failed, self.picture = i, False, None
        self.question.setText(turn["question"])
        self.footer.setText(turn["footer"])
        if turn["picture"]:
            self._put_picture(turn["picture"], turn["pixbuf"])
        else:
            self._show_text(turn["text"])

    def new_chat(self):
        self.gen += 1
        self.turns, self.at = [], 0
        self.busy, self.failed, self.answer, self.picture = False, False, "", None
        self.question.setText("New chat")
        self._waiting("What would you like to know?", footer=self.model_name)

    def _on_reply(self):
        text = self.reply.text().strip()
        if text and not self.busy and self.on_ask:
            self.reply.clear()
            self.on_ask(text)

    def _buttons(self):
        ready = not self.busy and self.on_ask is not None
        count = max(len(self.turns), self.at + 1)
        self.stop_btn.setVisible(self.busy)
        self.copy_btn.setVisible(not self.busy and bool(self.answer) and not self.failed)
        self.new_btn.setVisible(ready and bool(self.turns))
        self.reply.setVisible(ready)
        for w in (self.back_btn, self.page, self.next_btn):
            w.setVisible(ready and count > 1)
        self.page.setText(f"{self.at + 1} of {count}")
        self.back_btn.setEnabled(self.at > 0)
        self.next_btn.setEnabled(self.at < len(self.turns) - 1)
        self._fit()
        if ready and self.isActiveWindow():  # only if the user was already typing here
            self.reply.setFocus()

    # ----- buttons and mouse

    def close_card(self):
        self.gen += 1
        self.busy, self.closing = False, True
        self.turns, self.at = [], 0
        self.reply.clear()
        if self.on_close:
            self.on_close()
        self.last_tick = time.time()
        self.timer.start()

    def stop_writing(self):
        if not self.busy:
            return
        if not self.answer.strip():
            self.close_card()
            return
        self.gen += 1
        self.busy = False
        if self.on_close:
            self.on_close()
        self.footer.setText(f"{self.model_name} \u00b7 stopped early")
        self._remember(self.answer)
        self._show_text(self.answer)

    def minimize(self):
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.pill.adjustSize()
        self.pill.move(area.right() - self.pill.width() - 16, area.bottom() - self.pill.height() - 16)
        self.pill.show()
        self.hide()

    def expand(self):
        if self.pill.isVisible():
            self.pill.hide()
            self.show()
            self.timer.start()

    def _copy(self):
        clip = QGuiApplication.clipboard()
        clip.setImage(self.picture) if self.picture is not None else clip.setText(core.md_to_plain(self.answer))
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText("Copy"))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and not self.closing:
            self.close_card()

    def closeEvent(self, event):
        event.ignore()
        self.close_card()

    def mousePressEvent(self, event):
        spot = event.position().toPoint()
        if self.theme.calm and self.hangs():  # a click on the drop shows the question
            self.peek = True
            self.timer.start()
            return
        if self._is_picture():  # the buttons are drawn beside their real places
            shift = int(self.gap) if spot.x() < self._cut_x() else -int(self.gap)
            inside = spot + QPoint(shift, 0) - self.box.pos()
            for b in (self.close_btn, self.mini_btn, self.stop_btn):
                if not b.isHidden() and b.rect().translated(b.mapTo(self.box, QPoint(0, 0))).contains(inside):
                    b.click()
                    return
        if self.windowHandle() and not self.theme.calm:
            self.windowHandle().startSystemMove()

    # ----- drawing

    def _flow(self, now, dt):
        """The calm box: moves the glass. The words are a picture, cut out by the glass, until it has spread."""
        self.setWindowOpacity(1)
        gap = self.want_tall - self.tall
        if gap:
            self.tall += int(math.copysign(math.ceil(abs(gap) * (1 - 0.84 ** (dt / 0.016))), gap))
        was = self._is_picture()
        moving = self.move_drop(dt, self.box.height()) or bool(gap)
        if gap or was or self._is_picture():
            self._lay_out()
        if self._is_picture():
            self.box.clearMask()
        else:  # the glass is a little later than the words
            self.box.setMask(QRegion(0, 0, self.WIDTH, max(1, int(self.drop.tall.x))))
        self.update()
        if self._is_picture() or was or self.part == "waiting":
            self.over.update()
        self.timer.setInterval(16 if self._is_picture() else 33)  # only its height changes now
        if self.closing and not moving:
            self.closing = False
            self.timer.stop()
            self.hide()
        elif not (moving or self.busy or self.closing):
            self.timer.stop()

    def paintEvent(self, _event):
        if self.theme.calm:
            def glass(cr):
                cr.translate(self.width() / 2, 0)
                self.drop.paint(cr, self.theme)
            paint_cairo(self, QPainter(self), glass)

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        if self.theme.calm:
            self._flow(now, min(dt, 0.05))
            return
        was_split = self.gap >= 0.5
        if self.move_halves(now, dt) and self.isVisible() and not self.failed:
            self.effects.wave(self.x() + self._cut_x(), self.y() + self.height() / 2, "violet")
        self.fade = min(1.0, max(0.0, self.fade + dt * (-1 / 0.26 if self.closing else 1 / 0.4)))
        if self.closing:
            self.gap = max(self.gap, (self.SIDE - 8) * (1 - self.fade))
        self.setWindowOpacity(ease(self.fade))
        changing = self.tall != self.want_tall or self.before.left > 0
        if changing:
            gap = self.want_tall - self.tall
            self.tall += int(math.copysign(math.ceil(abs(gap) * (1 - 0.84 ** (dt / 0.016))), gap)) if gap else 0
            self.before.fade(dt / self.FADE)
            self._lay_out()
        elif (self.gap >= 0.5) != was_split:
            self._take_snapshot()
        self._move_rush(dt, now)
        self.over.update()
        if self.closing and self.fade <= 0:
            self.closing, self.gap = False, 0.0
            self.timer.stop()
            self.hide()
        elif not (self.busy or self.closing or self.apart or self.gap > 0 or self.fade < 1 or changing
                  or now - max(self.done_at, self.mood_at, self.hit_at) < rush.CHEER + 0.3):
            self.timer.stop()

    def paint_all(self, cr):
        x, y, w, h = self.box.x(), self.box.y(), self.box.width(), self.box.height()
        if self.theme.calm:
            if not self._is_picture():
                self._marks(cr, x, y)
            elif self.snapshot and self.drop.words > 0.01:
                cr.translate(self.width() / 2, 0)
                self.drop.outline(cr)
                cr.clip()
                cr.translate(-self.width() / 2, 0)
                cr.push_group()
                cr.set_source_surface(self.snapshot, x, y)
                cr.paint()
                self._marks(cr, x, y)
                cr.pop_group_to_source()
                cr.paint_with_alpha(self.drop.words)
            return
        if self.gap < 0.5:
            self._shadow(cr, x, y, w, h)
            self._marks(cr, x, y)
            self.paint_frame(cr, x, y, w, h)
            return
        cr.push_group()
        self._shadow(cr, x, y, w, h)
        if self.snapshot:
            cr.set_source_surface(self.snapshot, x, y)
            cr.paint()
        self._marks(cr, x, y)
        self.paint_frame(cr, x, y, w, h)
        self.paint_halves(cr, cr.pop_group(), self.width(), self.height())

    def _shadow(self, cr, x, y, w, h):
        for i in range(1, 12):
            cr.rectangle(x - i, y - i + 4, w + 2 * i, h + 2 * i)
            cr.rectangle(x + w, y, -w, h)  # not over the box itself
            cr.set_source_rgba(0, 0, 0, 0.035)
            cr.fill()

    def _marks(self, cr, x, y):
        """The gem beside the title, and the three stones while it thinks."""
        t = time.time() - self.t0
        glow = 0.55 + 0.45 * math.sin(t * 3.4) if self.busy else 0.0
        if not self.theme.calm:
            draw_gem(cr, x + 34, y + 57, 10.5, glow, 15, self.theme)
        left = ease(self.before.left)
        shown = 1 - left if self.part == "waiting" else left if self.was == "waiting" else 0
        if not shown:
            return
        at = self.status.mapTo(self.box, QPoint(0, 0)).y() + self.status.height() / 2
        for i in range(1 if self.failed else 3):
            phase = 0.5 + 0.5 * math.sin(t * 5.2 - i * 0.8) if self.busy else 0.6
            cr.set_source_rgba(*((0.98, 0.75, 0.36) if self.failed else self.theme.rgb(0.66, 0.50, 1)), (0.3 + 0.7 * phase) * shown)
            small_mark(cr, x + 28 + i * 12, y + at, 3 + 1.5 * phase, self.theme)


# --------------------------------------------------------------------------- app

class App(Answers, QObject):
    later = Signal(object)

    def __init__(self):
        super().__init__()
        self.later.connect(lambda do: do(), Qt.ConnectionType.QueuedConnection)
        core.DEFAULTS.update(system.HOTKEYS)
        self.first_start = not os.path.exists(CONFIG)
        self.cfg = usable(core.load_config())
        self.recorder = system.Recorder()
        self.transcriber = Transcriber(self.cfg)
        self.ollama = Ollama(self.cfg)
        self.effects = Effects(self.cfg)
        self.popup = self.make_popup(self.cfg, self.recorder, self.effects)
        self.card = self.make_card(self.cfg, self.effects)
        self.card.on_ask, self.card.on_close = self.ask, self.stop_answer
        self.answer_stream = None
        self.mode, self.recording, self.busy, self.started_at = "dictate", False, False, 0.0
        self.tray = self.panel = None
        self.paused = False
        self.keys = QTimer(self, interval=20, timeout=lambda: self.hotkey.poll())
        self.shortcut = None
        self.shortcuts = QTimer(self, interval=30, timeout=lambda: self.shortcut and self.shortcut.poll())
        self.waiter = QTimer(self, singleShot=True, timeout=self._start)
        self._use_settings()

    @staticmethod
    def make_popup(cfg, recorder, effects):
        """The listening box the user chose. The control panel uses this for its previews too."""
        theme = themes.of(cfg)
        if cfg["listening_style"] == "sword" and theme.calm:
            return Minimal(recorder, effects, theme)
        if cfg["listening_style"] == "sword":
            try:
                return Sword(recorder, effects, theme)
            except Exception as err:  # e.g. the pictures are missing: dictation must still work
                log.warning("cannot show the sword (%s); using the plain box", err)
        return Pill(recorder, theme)

    @staticmethod
    def make_card(cfg, effects):
        return AnswerCard(cfg["prompt_model"], effects, cfg["answer_box_position"], themes.of(cfg))

    # ----- settings

    def save(self, changes):
        """Keeps changed settings in config.json and uses them at once. OSError if they can't be written."""
        write_config(changes)
        self.on_cancel()  # the new keys would not notice that an old one is let go
        changes = {key: value for key, value in changes.items() if self.cfg.get(key) != value}
        self.cfg.update(changes)
        self._use_settings()
        self.hotkey.blocked = True  # until the keys that are down now are let go
        if "listening_style" in changes or "theme" in changes:
            self.popup.hide_popup()
            self.popup = self.make_popup(self.cfg, self.recorder, self.effects)
        if {"names", "known_names"} & set(changes):
            self.transcriber.learn(self.cfg)
        if "engine" in changes or ("model" in changes and self.cfg["engine"] == "whisper"):
            self.load_model()
        if self.panel:
            self.panel.saved_elsewhere(changes)

    def _use_settings(self):
        """Passes the settings on to what doesn't look in self.cfg by itself."""
        cfg = self.cfg
        self.ollama.model = cfg["prompt_model"]
        self.card.set_model(cfg["prompt_model"])
        self.card.position = cfg["answer_box_position"]
        if self.card.theme != themes.of(cfg):
            self.card.wear(themes.of(cfg))
        self.waiter.setInterval(int(cfg["start_delay_seconds"] * 1000))
        system.pause = max(0, cfg["key_delay_ms"]) / 1000
        actions = (self.on_down, self.on_mode, self.on_up, self.on_cancel)
        try:
            self.hotkey = system.Hotkey({"dictate": cfg["hotkey"], "prompt": cfg["prompt_hotkey"]}, *actions)
        except ValueError as err:
            log.error("%s; using the usual keys", err)
            cfg.update(system.HOTKEYS)
            self.hotkey = system.Hotkey({"dictate": cfg["hotkey"], "prompt": cfg["prompt_hotkey"]}, *actions)
        try:
            self.shortcut = system.Shortcut(cfg["panel_hotkey"], self.open_panel) if cfg["panel_hotkey"] else None
        except (ValueError, AttributeError) as err:
            log.error("no shortcut for the control panel: %s", err)
            self.shortcut = None
        self.card.reply.setPlaceholderText(f"Reply to {rush.NAME}" + (
            f", or hold {system.label(cfg['prompt_hotkey'])}" if cfg["prompt_hotkey"] else ""))
        self._fill_menu()

    def status(self):
        """What is going on, for the menu and the control panel: (ready | wait | off | problem, words, more words)"""
        if self.transcriber.downloading:
            return ("wait", f"Downloading the speech model\u2026 {self.transcriber.progress():.0%}",
                    "About 620 MB, only this once. You can close this window, but don't quit Ragnarok OS.")
        if not self.transcriber.ready.is_set():
            return "wait", "One moment\u2026", "Loading the speech model takes a few seconds."
        if self.transcriber.model is None:
            return "problem", "The speech model could not be loaded", "Check your internet connection, then try again."
        if self.paused:
            return "off", "Dictation is paused", "Your keys do nothing until you resume it."
        if not system.allowed():
            return "problem", "Not allowed to type yet", "See below for what to do."
        return "ready", "Dictation is ready", f"Hold {system.label(self.cfg['hotkey'])} and speak."

    def pause(self, on):
        """Stops or starts looking at the keys."""
        self.paused = on
        if on:
            self.on_cancel()
            self.keys.stop()
        else:
            self.hotkey.blocked = True
            self.keys.start()

    def open_panel(self):
        from desktop_panel import Panel
        self.panel = self.panel or Panel(self)
        self.panel.open()

    def ui(self, fn, *args, **kw):
        self.later.emit(lambda: fn(*args, **kw))

    @staticmethod
    def decode_picture(data):
        buffer = QBuffer()
        buffer.setData(QByteArray(data))
        reader = QImageReader(buffer, pictures.kind(data).encode())
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            raise ValueError("not a picture")
        return image

    # ----- dictation

    def on_down(self, mode):
        if not self.busy and not self.recording:
            self.mode = mode
            self.waiter.start()

    def on_mode(self, mode):
        if self.waiter.isActive() or self.recording:
            self.mode = mode
            if self.recording:
                self._listening()

    def on_cancel(self):
        self.waiter.stop()
        if self.recording:
            self.recording = False
            self.recorder.stop()
            self.popup.hide_popup()

    def on_up(self):
        self.waiter.stop()
        if not self.recording:
            return
        self.recording = False
        if time.time() - self.started_at < self.cfg["min_hold_seconds"]:
            self.recorder.stop()
            self.popup.hide_popup()
            return
        self.busy = True
        threading.Thread(target=self._finish, args=(self.mode,), daemon=True).start()

    def _start(self):
        if self.transcriber.downloading:
            self.popup.show_state("error", f"Still downloading the speech model: {self.transcriber.progress():.0%}", 3)
            return
        try:
            self.recorder.start()
        except OSError as err:
            log.error("microphone: %s", err)
            self.popup.show_state("error", "Microphone not available", 2.5)
            return
        self.recording, self.started_at = True, time.time()
        self._listening()

    def _listening(self):
        asking = self.mode == "prompt"
        self.popup.show_state("listening", f"Ask {rush.NAME}: listening\u2026" if asking else "Listening\u2026",
                              accent=Sword.VIOLET if asking else Sword.RED)
        if asking:
            threading.Thread(target=self.ollama.preload, daemon=True).start()

    def _tidy_prompt(self, said):
        """The words as a tidy prompt, and a problem to tell or None. Falls back to the words as said."""
        self.ui(self.popup.show_state, "working", "Writing prompt\u2026")
        try:
            prompt = clean_prompt(self.ollama.rewrite(said, lambda n: None))
        except Exception as err:
            log.warning("AI prompt failed: %s", err)
            return said, "AI model not available: typed as said"
        if not prompt or len(prompt) > 3 * len(said) + 300:  # empty, or it answered instead
            log.warning("AI rewrite looked wrong (%d -> %d chars)", len(said), len(prompt))
            return said, "AI rewrite looked wrong: typed as said"
        return prompt, None

    def _finish(self, mode):
        try:
            time.sleep(self.cfg["tail_seconds"])
            audio = self.recorder.stop()
            if self.cfg["save_last_recording"]:
                core.save_wav(os.path.join(DATA, "last-recording.wav"), audio)
            self.ui(self.popup.show_state, "working",
                    "Transcribing\u2026" if self.transcriber.ready.is_set() else "Loading the speech model\u2026")
            t = time.time()
            text = self.transcriber.transcribe(audio)
            log.info("%.1fs of audio -> %d characters in %.2fs", audio.size / SAMPLE_RATE, len(text), time.time() - t)
            if not text:
                self.ui(self.popup.show_state, "info", "Didn't catch that", 1.4)
                return
            problem = None
            if mode == "prompt" and self.cfg["prompt_action"] != "type":
                self.ui(self.popup.hide_popup)
                self.ui(self.ask, text)
                return
            if mode == "prompt":
                text, problem = self._tidy_prompt(text)
            self.ui(self.popup.hide_popup)
            if self.cfg["remove_final_period"] and text.endswith(".") and not text.endswith(".."):
                text = text[:-1]
            if not system.allowed():
                self.ui(self.popup.show_state, "error", "Allow Ragnarok OS in Accessibility", 4)
            elif not system.type_text(text + (" " if self.cfg["trailing_space"] else "")):
                self.ui(self.popup.show_state, "error", "Let go of the keys to type", 2)
            elif problem:
                self.ui(self.popup.show_state, "error", problem, 3.5)
        except Exception:
            log.exception("dictation failed")
            self.ui(self.popup.show_state, "error", "Something went wrong (see log)", 3)
        finally:
            self.busy = False

    # ----- the AI

    def ask(self, question):
        self.stop_answer()
        stream = self.answer_stream = Stream()
        history = self.card.history()
        gen = self.card.begin(question)
        threading.Thread(target=self._answer, args=(gen, question, stream, history), daemon=True).start()

    def stop_answer(self):
        if self.answer_stream:
            self.answer_stream.cancel()
            self.answer_stream = None

    # ----- menu

    def set_option(self, key, value):
        try:
            self.save({key: value})
        except OSError as err:  # e.g. the disk is full
            log.error("could not save %s: %s", key, err)
            self._fill_menu()  # shows what is still in use

    def build_menu(self):
        self.tray = QSystemTrayIcon(QIcon(os.path.join(HERE, "assets", "icon-small.png")), self)
        menu = self.menu = QMenu()
        self.state, self.dictate_key, self.ask_key = (menu.addAction("Starting\u2026") for _ in range(3))
        for line in (self.state, self.dictate_key, self.ask_key):
            line.setEnabled(False)
        menu.addSeparator()
        self.panel_line = menu.addAction("Control panel\u2026", self.open_panel)
        self.update_line = menu.addAction("", lambda: QDesktopServices.openUrl(QUrl(updates.PAGE)))
        self.update_line.setVisible(False)
        menu.addSeparator()
        self.switches = {}

        def switch(words, on, do):
            action = QAction(words, menu, checkable=True, checked=on)
            action.triggered.connect(do)
            menu.addAction(action)
            return action

        for key, words in (("sound_volume", "Sounds"), ("screen_wave", "Wave of light"),
                           ("web_pictures", "Pictures from the internet")):
            self.switches[key] = switch(words, bool(self.cfg[key]), lambda on, key=key: self.set_option(
                key, (0.9 if on else 0) if key == "sound_volume" else on))
        if getattr(sys, "frozen", False):
            self.login = switch("Start when I log in", system.starts_at_login(), system.start_at_login)
            menu.aboutToShow.connect(lambda: self.login.setChecked(system.starts_at_login()))
        menu.addSeparator()
        menu.addAction("All settings (restart to apply)", lambda: system.open_file(CONFIG))
        menu.addAction("Log", lambda: system.open_file(os.path.join(DATA, "voice-tools.log")))
        menu.addAction("Quit", QApplication.quit)
        self._fill_menu()
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Ragnarok OS")
        self.tray.messageClicked.connect(self.open_panel)
        if not system.MAC:  # there a click opens the menu
            self.tray.activated.connect(lambda why: why == QSystemTrayIcon.ActivationReason.Trigger and self.open_panel())
        self.tray.show()

    def _fill_menu(self):
        if self.tray:
            key = self.cfg["panel_hotkey"] if self.shortcut else ""
            self.panel_line.setText("Control panel\u2026" + (f"   ({system.label(key)})" if key else ""))
            self.dictate_key.setText(f"Dictate: hold {system.label(self.cfg['hotkey'])}")
            self.ask_key.setText(f"Ask {rush.NAME}: hold {system.label(self.cfg['prompt_hotkey'])}")
            self.ask_key.setVisible(bool(self.cfg["prompt_hotkey"]))
            for key, action in self.switches.items():
                action.setChecked(bool(self.cfg[key]))

    def load_model(self):
        """Loads the speech model in the background, and downloads it first if it isn't there."""
        self.transcriber = Transcriber(self.cfg)
        self.told = False

        def load(transcriber):
            transcriber.load()
            self.ui(self._loaded, transcriber)
        threading.Thread(target=load, args=(self.transcriber,), daemon=True).start()

    def _loaded(self, transcriber):
        if transcriber is not self.transcriber:  # another one was chosen in the meantime
            return
        self.tray.showMessage("Ragnarok OS", f"Ready: hold {system.label(self.cfg['hotkey'])} and speak."
                              if transcriber.model is not None else
                              "The speech model could not be loaded. Check your internet connection and start again.")

    def _look_around(self):
        """Every second."""
        self.state.setText(self.status()[1])
        found = updates.newer(self.cfg)
        self.update_line.setVisible(bool(found))
        if found:
            self.update_line.setText(f"Get version {found[0]}\u2026")
        if self.transcriber.downloading and not self.told:
            self.told = True
            self.tray.showMessage("Ragnarok OS", "Downloading the speech model (about 620 MB). This happens only once.")
        if os.path.exists(SHOW):
            os.remove(SHOW)
            self.open_panel()

    def run(self):
        self.build_menu()
        system.allowed(ask=True)
        self.load_model()
        self.watch = QTimer(self, interval=1000, timeout=self._look_around)
        self.watch.start()
        self.keys.start()
        self.shortcuts.start()
        updates.watch(self.cfg)
        QTimer.singleShot(0, self._started)

    def _started(self):
        self.reopened = system.on_reopen(self.open_panel)
        if self.first_start:
            self.open_panel()
            self.panel.show_guide()


def check():
    """Draws the windows and tries the parts that need no microphone or model."""
    system.play = lambda *_: None
    app = App()
    app.popup.vis, app.popup.mode, app.popup.hit_at = 1.0, "listening", 1.0
    assert not app.popup.grab().isNull()
    app.card.finish(app.card.begin("Does it work?"), "**Yes**", 1)
    assert not app.card.grab().isNull()
    app.reopened = system.on_reopen(app.open_panel)
    app.open_panel()
    end = time.time() + 1
    while time.time() < end:
        QApplication.processEvents()
    assert app.panel.isVisible() and not app.panel.grab().isNull()
    app.panel.close()
    print("keys held:", sorted(system.held()), "| allowed to type:", system.allowed(), "| to listen:", system.microphone())
    import faster_whisper.vad  # noqa: F401
    import onnx_asr  # noqa: F401
    import sounddevice
    print("sound devices:", len(sounddevice.query_devices()))
    if sys.argv[-1].endswith(".wav"):  # the whole way: download the model, listen, and find a picture
        import wave
        import numpy as np
        with wave.open(sys.argv[-1]) as f:
            audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
        logging.basicConfig(level=logging.INFO)
        app.transcriber.load()
        text = app.transcriber.transcribe(audio)
        print("engine:", app.transcriber.engine, "| heard:", text)
        assert app.transcriber.engine == "parakeet" and "brown fox" in text.lower()
        found = pictures.find("Giraffe", lambda: False)
        print("picture:", found and (found["title"], found["source"], not App.decode_picture(found["data"]).isNull()))
        assert found
    print("check passed")


def main():
    qt = QApplication(sys.argv)
    qt.setQuitOnLastWindowClosed(False)
    qt.setApplicationName("Ragnarok OS")
    icon = QIcon(os.path.join(HERE, "assets", "icon-small.png"))
    icon.addFile(os.path.join(HERE, "assets", "icon.png"))
    qt.setWindowIcon(icon)
    qt.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # like everything it draws
    QFontDatabase.addApplicationFont(os.path.join(HERE, "assets", "fonts", "PirataOne-Regular.ttf"))
    if "--check" in sys.argv:
        try:
            check()
            return 0
        except Exception:  # to a file too: a packaged Windows app has no terminal
            import traceback
            with open(os.path.join(DATA, "check-failed.txt"), "w", encoding="utf-8") as f:
                f.write(traceback.format_exc())
            traceback.print_exc()
            return 1
    handler = logging.handlers.RotatingFileHandler(os.path.join(DATA, "voice-tools.log"), maxBytes=300_000, backupCount=1)
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("httpx", "httpx2", "huggingface_hub", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    lock = QLockFile(os.path.join(DATA, "voice-tools.lock"))
    if not lock.tryLock(100):  # already running: that one shows its control panel
        open(SHOW, "w").close()
        return 0
    if os.path.exists(SHOW):
        os.remove(SHOW)
    if getattr(sys, "frozen", False):
        system.refresh_start_at_login()
    app = App()
    app.run()
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
