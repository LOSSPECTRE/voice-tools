"""Voice Tools for macOS and Windows: the same dictation, sword, answer box and Rush as on Ubuntu.

It lives in the menu bar (macOS) or the notification area (Windows). The shared parts are in core.py
(speech, AI, chat) and swordart.py (drawing); system.py holds what differs between the two systems.

    python desktop.py            run it
    python desktop.py --check [speech.wav]    load everything, draw the windows once, and quit (used by the
                                 builds); with a 16 kHz recording it also writes down what it hears
"""
import json
import logging
import logging.handlers
import math
import os
import sys
import threading
import time

import cairo
import certifi
from PySide6.QtCore import QBuffer, QByteArray, QLockFile, QObject, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QIcon, QImage,
                           QImageReader, QLinearGradient, QPainter, QPixmap)
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget)

if sys.platform == "darwin" and getattr(sys, "frozen", False):  # a packaged Mac app finds no certificates by itself
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())

import core
import pictures
import rush
import system
from core import DATA, HERE, SAMPLE_RATE, Answers, Chat, Ollama, Stream, Transcriber, clean_prompt, log
from swordart import CardArt, SwordArt, WaveArt, diamond, draw_gem, ease

CONFIG = os.path.join(DATA, "config.json")
OVERLAY = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
           | Qt.WindowType.NoDropShadowWindowHint)
STYLE = """
#box { background-color: #131118; border: 1px solid #4A4556; border-radius: 3px; }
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
QPushButton:hover { background: rgba(255, 255, 255, 24); color: white; }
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


def paint_cairo(widget, painter, draw):
    """Runs draw(cairo context) and shows the result on the widget, sharp on any screen."""
    scale = widget.devicePixelRatioF()
    w, h = math.ceil(widget.width() * scale), math.ceil(widget.height() * scale)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.scale(scale, scale)
    draw(cr)
    surface.flush()
    image = QImage(surface.get_data(), w, h, surface.get_stride(), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(scale)
    painter.drawImage(0, 0, image)


def overlay(window, clicks_pass=False):
    window.setWindowFlags(OVERLAY | (Qt.WindowType.WindowTransparentForInput if clicks_pass else Qt.WindowType(0)))
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # typing carries on where it was
    window.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)


# --------------------------------------------------------------------------- sword, wave and sounds

class Wave(WaveArt, QWidget):
    def __init__(self):
        super().__init__()
        overlay(self, clicks_pass=True)
        self.t0 = 0.0
        self.timer = QTimer(self, interval=16, timeout=self._tick)

    def start(self, x, y, colour):
        area = QGuiApplication.primaryScreen().geometry()
        self.spread(x - area.x(), y - area.y(), area.width(), area.height(), colour)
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


class Effects:
    def __init__(self, cfg):
        self.cfg = cfg
        self.window = None

    def play(self, name):
        volume = min(1.0, max(0.0, float(self.cfg["sound_volume"] or 0)))
        if volume:
            system.play(os.path.join(HERE, "assets", "sounds", name + ".wav"), volume)

    def stop(self):
        system.quiet()

    def wave(self, x, y, colour):
        if self.cfg["screen_wave"]:
            self.window = self.window or Wave()
            self.window.start(x, y, colour)


class Sword(SwordArt, QWidget):
    RED, VIOLET = "red", "violet"

    def __init__(self, recorder, effects):
        super().__init__()
        overlay(self, clicks_pass=True)
        self.art = {name: self._load(name) for name in self.COLOURS}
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
        self.effects.wave(self.x() + self.CUT, self.y() + self.AXIS, self.COLOURS[self.accent][0])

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


# --------------------------------------------------------------------------- answer box

class Label(QLabel):
    def get_text(self):  # the name core.Chat uses
        return self.text()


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

    fed = Signal(int, str)

    def __init__(self, model, effects):
        super().__init__()
        overlay(self)
        self.setStyleSheet(STYLE)
        self.setWindowTitle(rush.NAME)
        self.model_name = rush.NAME + " \u00b7 " + model.split(":")[0]
        self.effects = effects
        self.on_close = self.on_ask = None
        self.turns, self.at, self.asked = [], 0, ""
        self.gen, self.busy, self.failed, self.answer, self.picture = 0, False, False, "", None
        self.t0 = self.last_tick = time.time()
        self.gap = self.join_t0 = self.join_from = self.hit_at = self.done_at = self.mood_at = 0.0
        self.apart = self.closing = False
        self.shown = 1.0      # paint_halves uses it; the window's own opacity does the fading
        self.fade = 0.0
        self.max_height = 480
        self.rush = rush.Rush()
        self.art = SwordArt._load("violet", self.BLADE * 2)  # twice the size, for sharp screens
        for surfaces in self.art.values():
            for s in surfaces:
                s.set_device_scale(2, 2)
        self.snapshot = None  # the box as a picture, while it is in two halves
        self._build()
        self.fed.connect(self._feed)
        self.timer = QTimer(self, interval=25, timeout=self._tick)
        self.pill = QPushButton("Answer ready")
        self.pill.setObjectName("pill")
        self.pill.setStyleSheet(STYLE)
        overlay(self.pill)
        self.pill.clicked.connect(self.expand)

    @staticmethod
    def animated():
        return True

    def _cut_x(self):
        return self.width() / 2 + (SwordArt.CUT - 419) * self.BLADE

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
        waiting = QVBoxLayout()
        waiting.setContentsMargins(70, 0, 18, 0)
        waiting.addWidget(self.status)
        waiting.addWidget(self.hint)
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 10, 0, 20)
        column.setSpacing(12)
        column.addLayout(row(self.question, self.mini_btn, self.close_btn, margins=(56, 0, 14, 0)))
        column.addLayout(waiting)
        body = QVBoxLayout()
        body.setContentsMargins(18, 0, 18, 0)
        body.setSpacing(3)
        for w in (self.view, self.image, self.caption, self.about):
            body.addWidget(w)
        column.addLayout(body)
        column.addLayout(row(self.back_btn, self.page, self.next_btn, self.reply, margins=(20, 0, 16, 0)))
        column.addLayout(row(self.footer, self.new_btn, self.stop_btn, self.copy_btn))

    # ----- what it shows

    def _show_part(self, part):
        """part: waiting, answer or picture"""
        for name, widgets in (("waiting", (self.status, self.hint)), ("answer", (self.view,)),
                              ("picture", (self.image, self.caption, self.about))):
            for w in widgets:
                w.setVisible(name == part and (w not in (self.hint, self.about) or bool(w.text())))
        self.part = part

    def _fit(self):
        """The window follows the height of what it shows; its top stays where it is."""
        if self.part == "answer":
            document = self.view.document()
            document.setTextWidth(self.WIDTH - 46)
            self.view.setFixedHeight(min(self.max_height, math.ceil(document.size().height()) + 4))
        layout = self.box.layout()
        layout.invalidate()
        layout.activate()
        height = max(layout.totalHeightForWidth(self.WIDTH), layout.sizeHint().height()
                     if not layout.hasHeightForWidth() else 0)
        self.box.setGeometry(self.PAD + self.SIDE, self.LIFT + self.PAD - 4, self.WIDTH, height)
        self.setFixedSize(self.WIDTH + 2 * (self.PAD + self.SIDE), height + self.LIFT + 2 * self.PAD)
        self.over.setGeometry(self.rect())
        self.over.raise_()
        self._take_snapshot()
        self.over.update()

    def _take_snapshot(self):
        """In two halves the box is drawn as a picture, and the real one waits out of sight."""
        split = self.gap >= 0.5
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
        self.apart, self.closing = True, False
        self.gap = max(self.gap, self.SIDE - 6.0 if fresh else 1.0)
        self.thinking(self.gen)
        if fresh:
            area = QGuiApplication.primaryScreen().availableGeometry()
            top = max(self.LIFT, (area.height() - 440) // 2)
            self.max_height = max(160, min(540, area.height() - 16 - top - 233))
            self.move(area.x() + (area.width() - self.width()) // 2, area.y() + top - (self.PAD - 4) - self.LIFT)
            self.fade = 0.0
            self.setWindowOpacity(0)
            self.show()
        self.last_tick = time.time()
        self.timer.start()
        return self.gen

    def _waiting(self, status, hint="", footer=None):
        self.status.setText(status)
        self.status.setStyleSheet("color: #FBCF7A;" if self.failed else "")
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
        if event.key() == Qt.Key.Key_Escape:
            self.close_card()

    def closeEvent(self, event):
        event.ignore()
        self.close_card()

    def mousePressEvent(self, event):
        spot = event.position().toPoint()
        if self.gap >= 0.5:  # the buttons are drawn beside their real places
            shift = int(self.gap) if spot.x() < self._cut_x() else -int(self.gap)
            inside = spot + QPoint(shift, 0) - self.box.pos()
            for b in (self.close_btn, self.mini_btn, self.stop_btn):
                if not b.isHidden() and b.rect().translated(b.mapTo(self.box, QPoint(0, 0))).contains(inside):
                    b.click()
                    return
        if self.windowHandle():
            self.windowHandle().startSystemMove()

    # ----- drawing

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        was_split = self.gap >= 0.5
        if self.move_halves(now, dt) and self.isVisible() and not self.failed:
            self.effects.wave(self.x() + self._cut_x(), self.y() + self.height() / 2, SwordArt.COLOURS["violet"][0])
        self.fade = min(1.0, max(0.0, self.fade + dt * (-1 / 0.26 if self.closing else 1 / 0.4)))
        if self.closing:
            self.gap = max(self.gap, (self.SIDE - 8) * (1 - self.fade))
        self.setWindowOpacity(ease(self.fade))
        if (self.gap >= 0.5) != was_split:
            self._take_snapshot()
        self._move_rush(dt, now)
        self.over.update()
        if self.closing and self.fade <= 0:
            self.closing, self.gap = False, 0.0
            self.timer.stop()
            self.hide()
        elif not (self.busy or self.closing or self.apart or self.gap > 0 or self.fade < 1
                  or now - max(self.done_at, self.mood_at, self.hit_at) < rush.CHEER + 0.3):
            self.timer.stop()

    def paint_all(self, cr):
        x, y, w, h = self.box.x(), self.box.y(), self.box.width(), self.box.height()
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

    @staticmethod
    def _shadow(cr, x, y, w, h):
        for i in range(1, 12):
            cr.rectangle(x - i, y - i + 4, w + 2 * i, h + 2 * i)
            cr.rectangle(x + w, y, -w, h)  # not over the box itself
            cr.set_source_rgba(0, 0, 0, 0.035)
            cr.fill()

    def _marks(self, cr, x, y):
        """The gem beside the title, and the three stones while it thinks."""
        t = time.time() - self.t0
        glow = 0.55 + 0.45 * math.sin(t * 3.4) if self.busy else 0.0
        draw_gem(cr, x + 34, y + 57, 10.5, glow, 15)
        if self.part != "waiting":
            return
        at = self.status.mapTo(self.box, QPoint(0, 0)).y() + self.status.height() / 2
        for i in range(1 if self.failed else 3):
            phase = 0.5 + 0.5 * math.sin(t * 5.2 - i * 0.8) if self.busy else 0.6
            cr.set_source_rgba(*((0.98, 0.75, 0.36) if self.failed else (0.66, 0.50, 1)), 0.3 + 0.7 * phase)
            diamond(cr, x + 28 + i * 12, y + at, 3 + 1.5 * phase, 4.5 + 2.5 * phase)
            cr.fill()


# --------------------------------------------------------------------------- app

class App(Answers, QObject):
    later = Signal(object)
    NO_AI = "Install Ollama from ollama.com and start it, then get the model once with:\nollama pull "

    def __init__(self):
        super().__init__()
        self.later.connect(lambda do: do(), Qt.ConnectionType.QueuedConnection)
        core.DEFAULTS.update(system.HOTKEYS)
        self.cfg = core.load_config()
        self.NO_AI += self.cfg["prompt_model"]
        self.recorder = system.Recorder()
        self.transcriber = Transcriber(self.cfg)
        self.ollama = Ollama(self.cfg)
        self.effects = Effects(self.cfg)
        self.popup = Sword(self.recorder, self.effects)
        self.card = AnswerCard(self.cfg["prompt_model"], self.effects)
        self.card.on_ask, self.card.on_close = self.ask, self.stop_answer
        self.answer_stream = None
        self.mode, self.recording, self.busy, self.started_at = "dictate", False, False, 0.0
        actions = (self.on_down, self.on_mode, self.on_up, self.on_cancel)
        try:
            self.hotkey = system.Hotkey({"dictate": self.cfg["hotkey"], "prompt": self.cfg["prompt_hotkey"]}, *actions)
        except ValueError as err:
            log.error("%s; using the usual keys", err)
            self.cfg.update(system.HOTKEYS)
            self.hotkey = system.Hotkey({"dictate": self.cfg["hotkey"], "prompt": self.cfg["prompt_hotkey"]}, *actions)
        self.card.reply.setPlaceholderText(f"Reply to {rush.NAME}, or hold {system.label(self.cfg['prompt_hotkey'])}")
        self.keys = QTimer(self, interval=20, timeout=self.hotkey.poll)
        self.waiter = QTimer(self, singleShot=True, interval=int(self.cfg["start_delay_seconds"] * 1000), timeout=self._start)
        self.tray = None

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
            self.popup.show_state("error", "Still downloading the speech model", 3)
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
        self.popup.show_state("listening", accent=Sword.VIOLET if asking else Sword.RED)
        if asking:
            threading.Thread(target=self.ollama.preload, daemon=True).start()

    def _finish(self, mode):
        try:
            time.sleep(self.cfg["tail_seconds"])
            audio = self.recorder.stop()
            self.ui(self.popup.show_state, "working")
            t = time.time()
            text = self.transcriber.transcribe(audio)
            log.info("%.1fs of audio -> %d characters in %.2fs", audio.size / SAMPLE_RATE, len(text), time.time() - t)
            self.ui(self.popup.hide_popup)
            if not text:
                return
            if mode == "prompt" and self.cfg["prompt_action"] != "type":
                self.ui(self.ask, text)
                return
            if mode == "prompt":
                text = clean_prompt(self.ollama.rewrite(text, lambda n: None)) or text
            if self.cfg["remove_final_period"] and text.endswith(".") and not text.endswith(".."):
                text = text[:-1]
            if not system.allowed():
                self.ui(self.popup.show_state, "error", "Allow Voice Tools in Accessibility", 4)
            elif not system.type_text(text + (" " if self.cfg["trailing_space"] else "")):
                self.ui(self.popup.show_state, "error", "Let go of the keys to type", 2)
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
        self.cfg[key] = value
        try:
            with open(CONFIG, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump({**saved, key: value}, f, indent=2)

    def build_menu(self):
        self.tray = QSystemTrayIcon(QIcon(os.path.join(HERE, "assets", "icon.png")), self)
        menu = self.menu = QMenu()
        self.state = menu.addAction("Starting\u2026")
        self.state.setEnabled(False)
        for words, key in ((f"Dictate: hold {system.label(self.cfg['hotkey'])}", None),
                           (f"Ask {rush.NAME}: hold {system.label(self.cfg['prompt_hotkey'])}", None)):
            menu.addAction(words).setEnabled(False)
        menu.addSeparator()

        def switch(words, on, do):
            action = QAction(words, menu, checkable=True, checked=on)
            action.toggled.connect(do)
            menu.addAction(action)

        switch("Sounds", bool(self.cfg["sound_volume"]), lambda on: self.set_option("sound_volume", 0.9 if on else 0))
        switch("Wave of light", self.cfg["screen_wave"], lambda on: self.set_option("screen_wave", on))
        switch("Pictures from the internet", self.cfg["web_pictures"], lambda on: self.set_option("web_pictures", on))
        if getattr(sys, "frozen", False):
            switch("Start when I log in", system.starts_at_login(), system.start_at_login)
        menu.addSeparator()
        menu.addAction("All settings (restart to apply)", lambda: system.open_file(CONFIG))
        menu.addAction("Log", lambda: system.open_file(os.path.join(DATA, "voice-tools.log")))
        menu.addAction("Quit", QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Voice Tools")
        self.tray.show()

    def _load(self):
        self.transcriber.load()
        self.ui(self._loaded)

    def _loaded(self):
        good = self.transcriber.model is not None
        self.state.setText("Ready" if good else "The speech model could not be loaded")
        self.tray.showMessage("Voice Tools", f"Ready: hold {system.label(self.cfg['hotkey'])} and speak." if good else
                              "The speech model could not be loaded. Check your internet connection and start again.")

    def _progress(self):
        if self.transcriber.downloading and self.state.text() == "Starting\u2026":
            self.state.setText("Downloading the speech model\u2026")
            self.tray.showMessage("Voice Tools", "Downloading the speech model (about 620 MB). This happens only once.")

    def run(self):
        self.build_menu()
        system.allowed(ask=True)
        threading.Thread(target=self._load, daemon=True).start()
        self.watch = QTimer(self, interval=1000, timeout=self._progress)
        self.watch.start()
        self.keys.start()


def check():
    """Draws the windows and tries the parts that need no microphone or model."""
    system.play = lambda *_: None
    app = App()
    app.popup.vis, app.popup.mode, app.popup.hit_at = 1.0, "listening", 1.0
    assert not app.popup.grab().isNull()
    app.card.finish(app.card.begin("Does it work?"), "**Yes**", 1)
    assert not app.card.grab().isNull()
    print("keys held:", sorted(system.held()), "| allowed to type:", system.allowed())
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
    qt.setApplicationName("Voice Tools")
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
    lock = QLockFile(os.path.join(DATA, "voice-tools.lock"))
    if not lock.tryLock(100):
        return 0  # already running
    app = App()
    app.run()
    return qt.exec()


if __name__ == "__main__":
    sys.exit(main())
