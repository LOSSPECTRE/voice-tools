"""The control panel of the macOS and Windows app: what panel.py is on Ubuntu.

It is a window of the running app (desktop.py), so what is saved here is used at once, without a restart.
Settings that are not shown here stay in config.json as they are.
"""
import copy
import math
import os
import sys
import threading
import time

import cairo
from PySide6.QtCore import (QEasingCurve, QUrl, QSize, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, QVariantAnimation,
                            Signal)
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

import core
import guide
import minimal
import rush
import system
import themes
import updates
from qtdraw import paint_cairo, sword_art
from sparks import Sparks
from swordart import SwordArt, ease

RIGHT_SIDE = {"right": 60, "top": 140}
GREEN, AMBER, GREY = "#6EDC95", "#FBBF5C", "#8F889F"
SIDE = "#0E0C12"  # behind the names of the pages

STYLE = """
#panel, #page, #pages { background: #131118; }
#panel QLabel { color: #F2F0F7; font-size: 15px; background: transparent; }
#panel #name { font-family: "Pirata One"; font-size: 40px; color: #F0E9FF; }
#panel #heading { font-family: "Pirata One"; font-size: 28px; color: #F0E9FF; }
#panel #state { font-size: 17px; font-weight: 600; }
#panel #why { font-size: 13px; color: #A39CB5; }
#panel #value { font-size: 13px; color: #CFC6E6; }
#panel QLabel:disabled, #panel #why:disabled { color: #5F596E; }
#group { background: #1A1721; border: 1px solid #332D42; border-radius: 6px; }
#row { border: none; border-top: 1px solid #28232F; }
#row[first="true"] { border-top: none; }
#panel QPushButton { background: #262131; border: 1px solid #4A4260; border-radius: 5px; color: #EDE8F8;
                     padding: 6px 14px; font-size: 13px; }
#panel QPushButton:hover, #panel QPushButton:focus { background: #352C49; border-color: #A78BFA; }
#panel QPushButton:pressed { background: #1F1A29; }
#panel QPushButton:disabled { color: #6E677E; border-color: #2F2A3B; background: #1C1925; }
#panel QPushButton[main="true"] { background: #6A3FD1; border-color: #A78BFA; color: white; font-weight: 600; }
#panel QPushButton[main="true"]:hover { background: #7D52E6; }
#panel QPushButton[main="true"]:disabled { color: #6E677E; border-color: #2F2A3B; background: #1C1925; }
#panel #side QPushButton { background: transparent; border: none; border-radius: 0; text-align: left;
                           padding: 11px 20px; font-size: 15px; color: #B3AEC0; }
#panel #side QPushButton:hover { color: #E9E4F5; }
#panel #side QPushButton:focus { background: rgba(255, 255, 255, 12); }
#panel #side QPushButton:checked { color: white; }
QToolButton { background: #14111B; border: 1px solid #2C2738; border-radius: 5px; color: #EDE8F8; padding: 7px 2px 6px 2px;
              font-size: 13px; }
QToolButton:hover, QToolButton:focus { border-color: #6D4FC4; background: #1F1A29; }
QToolButton:checked { border-color: #A78BFA; background: #2A2048; color: white; }
QComboBox { background: #262131; border: 1px solid #4A4260; border-radius: 5px; color: #EDE8F8; padding: 6px 30px 6px 12px;
            font-size: 13px; min-width: 130px; }
QComboBox:hover, QComboBox:focus { border-color: #A78BFA; }
QComboBox:disabled { color: #6E677E; border-color: #2F2A3B; background: #1C1925; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: none; }
QComboBox QAbstractItemView { background: #1F1B29; border: 1px solid #4A4260; color: #EDE8F8; outline: 0; padding: 4px;
                              selection-background-color: #6D4FC4; selection-color: white; }
QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 8px; }
QSlider { min-height: 22px; }
QSlider::groove:horizontal { background: #2A2536; height: 5px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #8B5CF6; height: 5px; border-radius: 2px; }
QSlider::handle:horizontal { background: #EDE8F8; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:hover { background: white; }
QPlainTextEdit { background: #0E0C12; color: #DAD4E8; border: 1px solid #332D42; border-radius: 5px; padding: 6px;
                 font-size: 13px; selection-background-color: #6D4FC4; }
QLineEdit { background: #0E0C12; color: #F2F0F7; border: 1px solid #4A4260; border-radius: 5px; padding: 8px; font-size: 15px; }
QLineEdit:focus { border-color: #A78BFA; }
QPlainTextEdit:focus { border-color: #6D4FC4; }
#log { font-family: Menlo, Consolas, monospace; font-size: 12px; }
#bar { background: #1F1830; border-top: 1px solid #5A4594; }
#bar[problem="true"] { background: #33240F; border-top-color: #FBBF5C; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 50); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 90); }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }
"""


class PretendVoice:
    """Stands in for the microphone in the previews."""
    @property
    def level(self):
        t = time.time()
        return max(0.0, 0.45 + 0.4 * math.sin(t * 5) * math.sin(t * 1.7))


def tint(widget, colour):
    """A colour of this file in the theme of the window the widget is in."""
    return QColor(getattr(widget.window(), "look", SwordArt.theme).css(colour))


def seen(widget):
    """Is anything of the window on screen? If not, its animations can rest."""
    window = widget.window().windowHandle()
    return widget.isVisible() and window is not None and window.isExposed()


# --------------------------------------------------------------------------- small parts

class Switch(QAbstractButton):
    """On or off, with a knob that slides."""

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(44, 24)
        self.at = 0.0  # where the knob is: 0 off, 1 on
        self.slide = QVariantAnimation(self, duration=150, easingCurve=QEasingCurve.Type.OutCubic)
        self.slide.valueChanged.connect(self._move)
        self.toggled.connect(self._go)

    def _move(self, at):
        self.at = at
        self.update()

    def _go(self, on):
        self.slide.stop()
        if self.isVisible():
            self.slide.setStartValue(self.at)
            self.slide.setEndValue(float(on))
            self.slide.start()
        else:
            self._move(float(on))

    def paintEvent(self, _event):
        off, on = tint(self, "#2A2536"), tint(self, "#7A4BE8")
        mix = lambda a, b: int(a + (b - a) * self.at)  # noqa: E731
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(tint(self, "#A78BFA" if self.isChecked() or self.hasFocus() else "#4A4260"), 1))
        p.setBrush(QColor(mix(off.red(), on.red()), mix(off.green(), on.green()), mix(off.blue(), on.blue())))
        p.drawRoundedRect(QRectF(0.5, 0.5, 43, 23), 11.5, 11.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#EDE8F8"))
        p.drawEllipse(QPointF(12 + 20 * self.at, 12), 8.5, 8.5)


class Choice(QComboBox):
    """A list to choose from. The wheel scrolls the page, and never changes a setting by accident."""

    def __init__(self):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(tint(self, "#CFC6E6" if self.isEnabled() else "#4A4260"), 1.6, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        x, y = self.width() - 17, self.height() / 2 - 2
        p.drawPolyline([QPointF(x - 4, y), QPointF(x, y + 4), QPointF(x + 4, y)])


class Slider(QSlider):
    def wheelEvent(self, event):
        event.ignore()


class Progress(QWidget):
    """A bar of energy, for the download of the speech model."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(12)
        self.part = self.shown = 0.0
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def showEvent(self, _event):
        self.timer.start()

    def hideEvent(self, _event):
        self.timer.stop()

    def _tick(self):
        self.shown += (self.part - self.shown) * 0.12
        if seen(self):
            self.update()

    def paintEvent(self, _event):
        paint_cairo(self, QPainter(self), self._draw)

    def _draw(self, cr):
        w, y = self.width() - 12, self.height() / 2
        colour, core_ = getattr(self.window(), "look", SwordArt.theme).ask
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(5)
        cr.set_source_rgb(0.165, 0.145, 0.212)
        cr.move_to(6, y)
        cr.line_to(6 + w, y)
        cr.stroke()
        end = 6 + w * self.shown
        SwordArt._glow_line(cr, [(6, y), (end, y)], colour, core_, 0.9, 2.2)
        SwordArt._light(cr, end, y, 6, core_, 0.6 + 0.4 * math.sin(time.time() * 5))


class Pages(QStackedWidget):
    """Fades from one page to the next."""

    def go(self, i):
        if i == self.currentIndex():
            return
        old = QLabel(self)
        old.setPixmap(self.currentWidget().grab())
        old.setGeometry(self.rect())
        effect = QGraphicsOpacityEffect(old)
        old.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", old, duration=180, startValue=1.0, endValue=0.0)
        fade.finished.connect(old.deleteLater)
        self.setCurrentIndex(i)
        old.show()
        old.raise_()
        fade.start()


class Side(QWidget):
    """The names of the pages, with a light that glides to the chosen one."""

    chosen = Signal(int)

    def __init__(self, names):
        super().__init__()
        self.setObjectName("side")
        self.setFixedWidth(196)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 16, 0, 16)
        column.setSpacing(2)
        self.group = QButtonGroup(self)
        for i, name in enumerate(names):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            column.addWidget(b)
        column.addStretch()
        self.group.button(0).setChecked(True)
        self.group.idToggled.connect(lambda i, on: on and self._choose(i))
        self.at = None  # the top of the light
        self.glide = QVariantAnimation(self, duration=220, easingCurve=QEasingCurve.Type.OutCubic)
        self.glide.valueChanged.connect(self._move)

    def _choose(self, i):
        self.glide.stop()
        self.glide.setStartValue(float(self.at if self.at is not None else self.group.button(0).y()))
        self.glide.setEndValue(float(self.group.button(i).y()))
        self.glide.start()
        self.chosen.emit(i)

    def _move(self, y):
        self.at = y
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), tint(self, SIDE))
        p.fillRect(QRect(self.width() - 1, 0, 1, self.height()), tint(self, "#2C2738"))
        b = self.group.checkedButton()
        y = b.y() if self.at is None or self.glide.state() != QVariantAnimation.State.Running else self.at
        self.at = y
        glow = tint(self, "#8B50FF")
        glow.setAlpha(41)
        p.fillRect(QRectF(0, y, self.width() - 1, b.height()), glow)
        p.fillRect(QRectF(0, y, 3, b.height()), tint(self, "#A78BFA"))


# --------------------------------------------------------------------------- living pictures

class Banner(SwordArt, QWidget):
    """The sword on the first page. One colour is for dictation, the other for Rush, who then stands on it; a click
    swaps them. While the microphone is on, it surges with the voice just like the real one. It holds still
    while another window is in use."""

    SIZE = 0.74
    RED, VIOLET = "red", "violet"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.recorder = self  # SwordArt asks it for the level
        self.mode, self.accent, self.next = "listening", self.RED, self.RED
        self.vis, self.closing = 0.0, False
        self.rush, self.since, self.start = rush.Rush(), 0.0, time.time()
        self.last_tick = time.time()
        self.reset()
        self.wear(self.theme)
        self.setFixedHeight(math.ceil(self.H * self.SIZE))
        self.setMinimumWidth(math.ceil(self.W * self.SIZE * 0.86))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"One colour listens, the other asks {rush.NAME}. Click to swap them.")
        self.timer = QTimer(self, interval=30, timeout=self._tick)

    def wear(self, theme):
        self.art = None if theme.calm else {name: sword_art(name, self.SIZE, theme) for name in theme.colours}
        self.theme, self.sparks = theme, Sparks(theme.style)
        self.rush.wear(theme.rush)
        self.update()

    @property
    def level(self):
        return self.app.recorder.level if self.app.recording else 0.05 + 0.05 * math.sin(time.time() * 1.6)

    def animated(self):
        return True

    def on_hit(self):
        self.since = time.time()  # Rush jumps for joy

    def showEvent(self, _event):
        self.last_tick = time.time()
        self.vis = 0.0
        self.closing = False
        self.start_join()
        self.timer.start()

    def hideEvent(self, _event):
        self.timer.stop()

    def mousePressEvent(self, _event):
        self.swap(self.RED if self.next == self.VIOLET else self.VIOLET)

    def swap(self, accent):
        """The halves part, and come back in the other colour."""
        if accent != self.next:
            self.next, self.closing = accent, True

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        settled = self.vis == 1 and not self.closing and self.hit_at and now - self.hit_at > 2
        if not seen(self) or (settled and not self.isActiveWindow() and not self.app.recording):
            return
        if self.app.recording:
            self.swap(self.VIOLET if self.app.mode == "prompt" else self.RED)
        self.vis = min(1.0, max(0.0, self.vis + (-dt if self.closing else dt) / self.FADE))
        self.advance(now, dt)
        if self.closing and self.vis <= 0:
            self.start_join()
            self.closing, self.accent = False, self.next
        self.rush.step(dt, "done", (now - self.since) % 11, self.gap > 2)  # he waves now and then
        self.update()

    def paintEvent(self, _event):
        paint_cairo(self, QPainter(self), self._draw)

    def _draw(self, cr):
        k = self.SIZE
        if self.theme.calm:
            cr.translate(self.width() / 2, self.height() / 2)
            cr.scale(1.5, 1.5)
            minimal.paint(cr, self.theme, self.accent, 0, 0, self.level if self.app.recording else 3 * self.level,
                          time.time() - self.start, shown=ease(self.vis))
            return
        cr.translate(round(self.width() / 2 - self.middle(self.theme) * k), 0)
        cr.scale(k, k)
        self.paint(cr)
        if self.accent == self.VIOLET:
            cr.push_group()
            self.rush.SCALE = 1.5
            self.rush.draw(cr, *((self.CUT, self.AXIS - 62) if self.theme.item == "yinyang" else (283, self.AXIS - self.perch(self.theme))), 0.5)
            cr.pop_group_to_source()
            cr.paint_with_alpha(self.vis)


class RushView(QWidget):
    """Rush beside the settings of the AI. His mood tells how it is doing."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(92, 76)
        self.rush = rush.Rush()
        self.rush.SCALE = 1.6
        self.mood, self.since, self.last_tick = "think", time.time(), time.time()
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def feel(self, mood):
        if mood != self.mood:
            self.mood, self.since = mood, time.time()

    def showEvent(self, _event):
        self.since = self.last_tick = time.time()  # he greets whoever opens the page
        self.timer.start()

    def hideEvent(self, _event):
        self.timer.stop()

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        t = now - self.since
        self.rush.step(dt, self.mood, t % 9 if self.mood == "done" else t)
        if seen(self):
            self.update()

    def paintEvent(self, _event):
        paint_cairo(self, QPainter(self), lambda cr: self.rush.draw(cr, self.width() / 2, self.height() - 3, 0.6))


# --------------------------------------------------------------------------- window

class Panel(QWidget):
    PAGES = "Overview", "Look and sound", "Dictation", "Ask the AI", "Keys", "Activity", "Guide"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle("Ragnarok OS")
        self.setMinimumSize(820, 520)
        self.resize(920, 690)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.saved = copy.deepcopy(app.cfg)
        self.cfg = copy.deepcopy(self.saved)
        self.theme = self.look = self.banner = None
        self.text = 1
        self.pulling = self.pulled = None  # the download of an AI model, and how much of it is here
        self.refreshers = []  # put the settings back on screen after Undo
        self.filling = False
        self.capture = None   # the "press keys" that is waiting
        self.popup = self.card = self.effects = None
        self.models = None    # the AI models of Ollama, or None if it doesn't answer

        self.pages = Pages()
        self.pages.setObjectName("pages")
        for build in (self._overview, self._look, self._dictation, self._ai, self._keys, self._activity, self._guide):
            page = QWidget()
            page.setObjectName("page")
            column = QVBoxLayout(page)
            column.setContentsMargins(28, 24, 28, 28)
            column.setSpacing(14)
            build(column)
            column.addStretch()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        self.side = Side(self.PAGES)
        self.side.chosen.connect(self._go)

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.undo_btn = self._button("Undo", self._undo)
        self.save_btn = self._button("Save and apply", self._save, main=True)
        self.bar = QFrame()
        self.bar.setObjectName("bar")
        line = QHBoxLayout(self.bar)
        line.setContentsMargins(20, 0, 20, 0)
        line.setSpacing(10)
        for w, stretch in ((self.message, 1), (self.undo_btn, 0), (self.save_btn, 0)):
            line.addWidget(w, stretch, Qt.AlignmentFlag.AlignVCenter)
        self.bar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        self.bar.setFixedHeight(0)
        self.bar_open = False
        self.bar_slide = QVariantAnimation(self, duration=200, easingCurve=QEasingCurve.Type.OutCubic)
        self.bar_slide.valueChanged.connect(self.bar.setFixedHeight)
        self.bar_timer = QTimer(self, singleShot=True, interval=4000, timeout=lambda: self._reveal(False))

        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self.pages, 1)
        right.addWidget(self.bar)
        both = QHBoxLayout(self)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(0)
        both.addWidget(self.side)
        both.addLayout(right, 1)

        self.poll = QTimer(self, interval=700, timeout=self._refresh)
        self.catcher = QTimer(self, interval=15, timeout=self._catch)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Close), self, self.close)
        self._dress()
        self._refresh()

    def _dress(self):
        """The whole panel in the colours of the chosen theme, also before it is saved."""
        theme, look, text = themes.of(self.cfg), themes.look(self.cfg), min(1.6, max(0.8, float(self.cfg["panel_text"] or 1)))
        if self.look is None or look.key != self.look.key or text != self.text:
            self.look, self.text = look, text
            self.setStyleSheet(look.css(themes.sized(STYLE, text)))
            if self.isVisible():
                system.colour_title(self.winId(), look.css(SIDE))
            self.update()
        if theme == self.theme:
            return
        self.theme = theme
        for figure in (self.rush, self.figure, self.guide_rush):
            figure.rush.wear(theme.rush)
        if self.banner:
            self.banner.wear(theme)
        self.about.setText(theme.about)
        self.update()

    def open(self):
        """Shows the window, in front of everything."""
        if not self.isVisible():
            system.in_dock(True)
            system.colour_title(self.winId(), self.look.css(SIDE))
            self._show_all()
            self._find_models()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

    def showEvent(self, _event):
        self._refresh()
        self.poll.start()

    def closeEvent(self, event):
        """The app goes on without it. Changes that are not saved yet are still there next time."""
        self.poll.stop()
        if self.capture:
            self._end_capture()
        if self.effects:
            self.effects.stop()
        for w in (self.popup, self.card):
            if w:
                w.hide()
                w.deleteLater()
        self.popup = self.card = None  # a preview that is still going stops here
        system.in_dock(False)
        event.accept()

    def _go(self, i):
        self.pages.go(i)
        self._refresh()
        if self.PAGES[i] == "Ask the AI":
            self._find_models()

    # ----- building blocks

    @staticmethod
    def _label(text, kind=None):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        if kind:
            label.setObjectName(kind)
        return label

    @staticmethod
    def _button(text, action, main=False):
        b = QPushButton(text)
        b.setProperty("main", main)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: action())
        return b

    def _group(self, page, title=None, beside=None):
        """A box of settings. beside: something that stands on its edge, right of the title."""
        if title:
            line = QHBoxLayout()
            line.addWidget(self._label(title, "heading"), 1, Qt.AlignmentFlag.AlignBottom)
            if beside:
                line.addWidget(beside, 0, Qt.AlignmentFlag.AlignBottom)
            page.addLayout(line)
            if beside:
                page.addSpacing(-page.spacing())
        box = QFrame()
        box.setObjectName("group")
        column = QVBoxLayout(box)
        column.setContentsMargins(1, 1, 1, 1)
        column.setSpacing(0)
        page.addWidget(box)
        return column

    def _row(self, group, what, why, *widgets, below=None):
        """what and why: words, or labels to put there."""
        row = QFrame()
        row.setObjectName("row")
        row.setProperty("first", not group.count())
        column = QVBoxLayout(row)
        column.setContentsMargins(16, 12, 16, 12)
        column.setSpacing(10)
        line = QHBoxLayout()
        line.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(3)
        for text, kind in ((what, None), (why, "why")):
            if text:
                words.addWidget(self._label(text, kind) if isinstance(text, str) else text)
        line.addLayout(words, 1)
        for w in widgets:
            line.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
            if isinstance(what, str):
                w.setAccessibleName(what + (": " + w.text() if isinstance(w, QPushButton) else ""))
        column.addLayout(line)
        if below:
            column.addWidget(below)
        group.addWidget(row)
        return row

    def _set(self, key, value):
        if not self.filling:
            self.cfg[key] = value
            self._dress()
            self._changed()

    def _fill(self, refresher):
        """Run now and after Undo: shows a setting without counting it as a change."""
        def run():
            self.filling = True
            try:
                refresher()
            finally:
                self.filling = False
        self.refreshers.append(run)
        run()

    def _switch(self, key):
        w = Switch()
        w.toggled.connect(lambda on: self._set(key, on))
        self._fill(lambda: w.setChecked(bool(self.cfg[key])))
        return w

    def _choice(self, key, options, name=str):
        """options: [(value, words)]. A value of the user's own is kept and shown too."""
        w = Choice()

        def show():
            w.clear()
            w.values = [value for value, _ in options]
            w.addItems([words for _, words in options])
            if self.cfg[key] not in w.values:
                w.values.append(copy.deepcopy(self.cfg[key]))
                w.addItem(name(self.cfg[key]))
            w.setCurrentIndex(w.values.index(self.cfg[key]))
        w.currentIndexChanged.connect(lambda i: i >= 0 and self._set(key, w.values[i]))
        self._fill(show)
        return w

    def _slider(self, key, low, high, step, words):
        """Two widgets: the slider, and its value in words."""
        w, value = Slider(Qt.Orientation.Horizontal), self._label("", "value")
        w.setFixedWidth(210)
        w.setRange(0, round((high - low) / step))
        value.setFixedWidth(52)
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        def moved(n):
            chosen = low + n * step
            value.setText(words(chosen))
            self._set(key, round(chosen) if step >= 1 else round(chosen, 2))
        w.valueChanged.connect(moved)

        def show():
            w.setValue(round((float(self.cfg[key] or 0) - low) / step))
            value.setText(words(float(self.cfg[key] or 0)))
        self._fill(show)
        return w, value

    def _writing(self, key):
        """A box for longer texts, and a button that brings the built-in text back."""
        view = QPlainTextEdit()
        view.setTabChangesFocus(True)
        view.setFixedHeight(118)
        view.textChanged.connect(lambda: self._set(key, view.toPlainText()))
        self._fill(lambda: view.toPlainText() == self.cfg[key] or view.setPlainText(self.cfg[key]))
        return view, self._button("Built-in text", lambda: view.setPlainText(core.DEFAULTS[key]))

    def _list(self, key):
        """A box for a list, one on each line."""
        view = QPlainTextEdit()
        view.setTabChangesFocus(True)
        view.setFixedHeight(100)
        lines = lambda: [x.strip() for x in view.toPlainText().splitlines() if x.strip()]  # noqa: E731
        view.textChanged.connect(lambda: self._set(key, lines()))
        self._fill(lambda: lines() == self.cfg[key] or view.setPlainText(
            "\n".join(map(str, self.cfg[key])) if isinstance(self.cfg[key], list) else str(self.cfg[key] or "")))
        return view

    # ----- pages

    def _overview(self, page):
        page.setSpacing(12)
        try:
            self.banner = Banner(self.app)
            page.addWidget(self.banner)
        except Exception as err:  # e.g. the pictures are missing
            core.log.warning("no sword in the panel: %s", err)
        name = self._label("Ragnarok OS", "name")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        page.addWidget(name)

        self.news_title, self.news = self._label(""), self._label("", "why")
        self.news_box = self._row(self._group(page), self.news_title, self.news, self._button(
            "Download", lambda: QDesktopServices.openUrl(QUrl(updates.PAGE)), main=True)).parentWidget()
        self.news_box.hide()
        g = self._group(page)
        self.state, self.state_why = self._label("", "state"), self._label("", "why")
        self.state.setTextFormat(Qt.TextFormat.RichText)
        self.pause_btn = self._button("Pause", lambda: self._pause(True))
        self.resume_btn = self._button("Resume", lambda: self._pause(False), main=True)
        self.again_btn = self._button("Try again", self.app.load_model, main=True)
        self.progress = Progress()
        self._row(g, self.state, self.state_why, self.again_btn, self.pause_btn, self.resume_btn, below=self.progress)
        if system.MAC:
            self.allowed = self._label("", "why")
            self.allow_btn = self._button("Allow\u2026", lambda: system.open_privacy(self.missing), main=True)
            self._row(g, "Permission from macOS", self.allowed, self.allow_btn)
        self.ai_state = self._label("Looking for Ollama\u2026", "why")
        self.setup_btn = self._button("Choose", lambda: self.show_guide() if self.setup_btn.text() == "Set up" else
                                      self.side.group.button(3).click())
        self._row(g, "AI model", self.ai_state, self.setup_btn)
        if getattr(sys, "frozen", False):
            login = Switch()
            login.toggled.connect(lambda on: self.filling or self._login(on))
            self._fill(lambda: login.setChecked(system.starts_at_login()))
            self._row(g, "Start when I log in", "Dictation is then always ready. Applies at once.", login)
        self._row(g, f"Tell me about new versions (this is {updates.VERSION})",
                  "Once a day it asks GitHub for the newest version number. Nothing about you is sent.", self._switch("update_check"))
        g = self._group(page)
        self._row(g, "Try it out", "Shows the current settings, also before you save them. Nothing is recorded.",
                  self._button("Dictating", self._preview_listening),
                  self._button("Asking", lambda: self._preview_listening("violet")), self._button("Answer box", self._preview_answer))

    def _gallery(self):
        """A picture of every theme to click on."""
        grid, group = QGridLayout(), QButtonGroup(self)
        grid.setSpacing(8)
        grid.addWidget(self._label("Calm and simple: small, quiet, nothing over the screen", "why"), 2, 0, 1, 4)
        for i, t in enumerate(themes.THEMES.values()):
            b = QToolButton()
            b.setText(t.name)
            b.setToolTip(t.about)
            b.setIcon(QIcon(os.path.join(core.HERE, "assets", "thumbs", t.key + ".png")))
            b.setIconSize(QSize(138, 48))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.clicked.connect(lambda _on, key=t.key: self._set("theme", key))
            group.addButton(b, i)
            grid.addWidget(b, i // 4 + bool(t.calm), i % 4)  # below their own heading
        keys = list(themes.THEMES)
        self._fill(lambda: group.button(keys.index(self.cfg["theme"]) if self.cfg["theme"] in keys else 0).setChecked(True))
        holder = QWidget()
        grid.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(grid)
        self.gallery = group
        return holder

    def _look(self, page):
        self.figure = RushView()
        self.figure.feel("done")
        g = self._group(page, "Theme", self.figure)
        self.about = self._label("", "why")
        self._row(g, "Choose a theme", self.about, below=self._gallery())
        self._row(g, f"{rush.NAME}'s colour", "The little box that stands on the answer box, except in the calm themes.", self._choice(
            "rush_colour", [("theme", "Same as the theme")] + [(k, c[0]) for k, c in rush.COATS.items()]))
        self._row(g, "Try it", None, self._button("Dictating", self._preview_listening),
                  self._button("Asking", lambda: self._preview_listening("violet")), self._button("Answer box", self._preview_answer))
        g = self._group(page, "This panel")
        self._row(g, "Colours", "The panel can wear another theme than the boxes.", self._choice(
            "panel_colours", [("theme", "Same as the theme")] + [(t.key, t.name) for t in themes.THEMES.values()]))
        self._row(g, "Size of the letters", None, self._choice(
            "panel_text", [(0.9, "Small"), (1.0, "Normal"), (1.15, "Large"), (1.3, "Very large")]))
        g = self._group(page, "Look")
        self._row(g, "Listening box", "The plain one shows words, and uses less processor power.",
                  self._choice("listening_style", [("sword", "Sign of the theme"), ("pill", "Plain")]))
        self._row(g, "Effect over the whole screen", "Lightning, petals, water, fire\u2026 when the halves meet. Always see-through. The calm themes light up the lower half of the screen's edge while you speak.",
                  self._switch("screen_wave"))
        self._row(g, "Answer box opens", "In the calm themes it always hangs from the top of the screen.", self._choice("answer_box_position", [
            ("center", "In the middle"), (RIGHT_SIDE, "On the right")], lambda _: "My own place"))
        g = self._group(page, "Sound")
        self._row(g, "Loudness", "All the way to the left turns the sounds off.",
                  *self._slider("sound_volume", 0, 1, 0.05, lambda v: f"{v:.0%}" if v else "Off"))
        self._row(g, "Listen", None, self._button("Start", lambda: self._sound("sword-join")),
                  self._button("End", lambda: self._sound("sword-part")),
                  self._button("Answer", lambda: self._sound("box-join")))

    def _dictation(self, page):
        g = self._group(page, "Speech recognition")
        self._row(g, "Engine", "Parakeet is the most accurate and uses about 1 GB of memory; Whisper about 300 MB.",
                  self._choice("engine", [("parakeet", "Parakeet (English)"), ("whisper", "Whisper (other languages)")]))
        rows = [self._row(g, "Whisper size", "Bigger is more accurate but slower. A new size is downloaded once.",
                          self._choice("model", [("tiny", "Tiny (fastest)"), ("base", "Base"), ("small", "Small (slow)")])),
                self._row(g, "Whisper language", None, self._choice("language", [
                    ("en", "English"), (None, "Detect each time"), ("hi", "Hindi"), ("ur", "Urdu"), ("ar", "Arabic"),
                    ("es", "Spanish"), ("fr", "French"), ("de", "German")]))]
        self.dim = lambda: [row.setEnabled(self.cfg["engine"] == "whisper") for row in rows]
        self._fill(self.dim)
        g = self._group(page, "Names")
        self._row(g, "Well-known names", "Writes names such as Shah Rukh Khan or Kylian Mbappe the right way.",
                  self._switch("known_names"))
        self._row(g, "Your own names and words", "One on each line, spelled your way. If one is still heard wrong, add what it "
                  "writes instead: Losspectre = loss specter", below=self._list("names"))
        g = self._group(page, "Typing")
        self._row(g, "Space after each dictation", "So the next one does not run into it.", self._switch("trailing_space"))
        self._row(g, "Leave out the last full stop", "Question and exclamation marks stay.", self._switch("remove_final_period"))
        self._row(g, "Pause between letters", "Raise it if an app drops letters.",
                  *self._slider("key_delay_ms", 0, 20, 1, lambda v: f"{v:.0f} ms"))
        g = self._group(page, "Finding mistakes")
        self._row(g, "Keep my last recording", "Saves only the latest one, as last-recording.wav in the app's folder.",
                  self._button("Show the folder", lambda: system.open_file(core.DATA)), self._switch("save_last_recording"))

    def _ai(self, page):
        self.rush = RushView()
        g = self._group(page, "Ask the AI", self.rush)
        self._row(g, "What it does", None, self._choice("prompt_action", [
            ("answer", "Answers in the box"), ("type", "Types a tidy prompt")]))
        self.model_box = Choice()
        self.model_box.currentIndexChanged.connect(lambda i: i >= 0 and (self._set("prompt_model", self.model_box.names[i])
                                                                         or self._offer()))
        self.model_why = self._label("", "why")
        self._fill(self._show_models)
        self.pull_btn, self.pull_bar = self._button("Download", self._pull, main=True), Progress()
        self.model_box.view().setMinimumWidth(400)
        self.model_box.setFixedWidth(270)  # long names are cut off instead of squeezing the words beside it
        self._row(g, "Model", self.model_why, self.pull_btn, self.model_box, below=self.pull_bar)
        self.pull_bar.hide()
        self.pull_btn.hide()
        self._row(g, "Stays in memory for", "Answers start sooner, but it can take 4 GB of memory meanwhile.",
                  self._choice("prompt_keep_alive", [("0", "Not at all"), ("1m", "1 minute"), ("5m", "5 minutes"),
                                                     ("30m", "30 minutes"), ("-1", "Always")]))
        self._row(g, "Pictures from the internet", "\u201cShow me a picture of\u2026\u201d looks on Wikipedia and Openverse. "
                  "Only what you want to see is sent to them; everything else stays on this computer.",
                  self._switch("web_pictures"))
        view, button = self._writing("answer_instructions")
        self._row(g, f"What {rush.NAME}, the AI, is told before each question",
                  "For example how long and in what style to answer.", button, below=view)
        view, button = self._writing("prompt_instructions")
        self._row(g, "How to write a tidy prompt", "Used only when it types a prompt.", button, below=view)

    def _keys(self, page):
        g = self._group(page, "Keys to hold")
        name = lambda keys: system.label(keys) if keys else "Off"  # noqa: E731
        for key, what, why, keys in (("hotkey", "Dictation", "Hold it, speak, let go.", system.KEYS),
                                     ("prompt_hotkey", "Ask the AI", "Hold it, ask, let go.", system.AI_KEYS)):
            self._row(g, what, why, self._choice(key, [(k, name(k)) for k in keys], name), self._capture_button(key, keys))
        self._row(g, "Open this panel", "Press these together, in any window.",
                  self._choice("panel_hotkey", [(k, name(k)) for k in system.PANEL_KEYS], name))
        self._row(g, "Wait before listening",
                  "How long the key must be held. Raise it if shortcuts with the same key set it off.",
                  *self._slider("start_delay_seconds", 0.05, 0.8, 0.05, lambda v: f"{v:.2f} s"))

    def _activity(self, page):
        page.addWidget(self._label("Activity", "heading"))
        page.addWidget(self._label("The latest lines of the log. It holds only times and lengths, "
                                   "never what you said or asked.", "why"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setObjectName("log")
        self.log_view.setMinimumHeight(400)
        page.addWidget(self.log_view, 100)
        line = QHBoxLayout()
        line.addWidget(self._button("Open the log", lambda: system.open_file(os.path.join(core.DATA, "voice-tools.log"))))
        line.addWidget(self._button("Show the folder", lambda: system.open_file(core.DATA)))
        line.addStretch()
        page.addLayout(line)

    # ----- choosing keys by pressing them

    def _guide(self, page):
        self.guide_rush = RushView()
        self.guide_box = self._group(page, "Guide", self.guide_rush)
        self.guide_words = self._label("", "why")
        self.guide_words.setContentsMargins(0, 0, 0, 12)
        page.insertWidget(1, self.guide_words)
        self.guide_rows, self.guide_now, self.looking = {}, [], False
        page.addWidget(self._label("Once a day, Ragnarok OS asks GitHub whether there is a new version. Nothing about you is sent, and you can switch it off on the Overview page.", "why"))
        self.practice = QLineEdit()
        self.practice.setPlaceholderText("Your words appear here")

    def show_guide(self):
        self.side.group.button(self.PAGES.index("Guide")).click()

    def _guide_row(self, key):
        mark, title, why = self._label("", "state"), self._label(""), self._label("", "why")
        mark.setTextFormat(Qt.TextFormat.RichText)
        mark.setFixedWidth(22)
        buttons = [self._button("", lambda i=i: self._guide_do(key, i), main=not i) for i in (0, 1)]
        below = QWidget()
        column = QVBoxLayout(below)
        column.setContentsMargins(0, 0, 0, 0)
        bar = Progress()
        column.addWidget(bar)
        if key == "dictate":
            column.addWidget(self.practice)
        row = self._row(self.guide_box, title, why, *buttons, below=below)
        row.layout().itemAt(0).layout().insertWidget(0, mark, 0, Qt.AlignmentFlag.AlignTop)
        self.guide_rows[key] = mark, title, why, buttons, bar, below

    def _guide_do(self, key, i):
        action = next(s for s in self.guide_now if s["key"] == key)["buttons"][i][1]
        if action == "again":
            self.app.load_model()
        elif action == "resume":
            self._pause(False)
        elif action == "allow":
            system.open_privacy(self.missing)
        elif action == "get ollama":
            QDesktopServices.openUrl(QUrl(guide.PAGE))
        elif action == "start ollama":
            guide.open_ollama()
        elif action == "stop":
            self._pull()
        elif action.startswith("download"):
            known = [m[0] for m in core.MODELS]
            chosen = self.saved["prompt_model"]
            self._pull(guide.SMALL if action.endswith("small") else chosen if chosen in known else known[0])
        self._show_guide()

    def _show_guide(self):
        """Looks at everything again and shows it."""
        speech, (kind, words, more) = self.app.transcriber, self.app.status()
        here = speech.ready.is_set() and speech.model is not None and kind != "off"
        state = (here, "It is on this computer and turns your voice into text without internet." if here else f"{words}. {more}",
                 speech.progress() if speech.downloading else None,
                 (("Resume", "resume"),) if kind == "off" else
                 (("Try again", "again"),) if speech.ready.is_set() and speech.model is None else ())
        spoke, asked = guide.seen(os.path.join(core.DATA, "voice-tools.log"))
        self.guide_now = guide.steps(
            self.saved, state, spoke, asked, self.models, self.pulled if self.pulling else None,
            allow=(not self.missing, self.allowed.text()) if system.MAC else None, label=system.label)
        self.guide_words.setText(guide.summary(self.guide_now))
        now = next((s["key"] for s in self.guide_now if not s["done"]), None)
        self.guide_rush.feel("write" if now else "done")
        for s in self.guide_now:
            if s["key"] not in self.guide_rows:
                self._guide_row(s["key"])
            mark, title, why, buttons, bar, below = self.guide_rows[s["key"]]
            colour, sign = (GREEN, "\u2713") if s["done"] else (AMBER, "\u25c6") if s["key"] == now else (GREY, "\u25c7")
            mark.setText(f'<span style="color: {colour}">{sign}</span>')
            title.setText(s["title"])
            why.setText(s["why"])
            for i, b in enumerate(buttons):
                b.setVisible(i < len(s["buttons"]))
                if i < len(s["buttons"]):
                    b.setText(s["buttons"][i][0])
                    b.setAccessibleName(s["title"] + ": " + b.text())
            bar.setVisible(s["part"] is not None)
            bar.part = s["part"] or 0
            below.setVisible(s["key"] == "dictate" or s["part"] is not None)
        if not self.looking and not self.pulling and any(s["key"] in ("ollama", "model") and not s["done"] for s in self.guide_now):
            self.looking = True  # until Ollama and its model are there

            def looked(found):
                self.looking = False
                if found != self.models:
                    self._find_models()
            threading.Thread(target=lambda: self.app.ui(looked, self.app.ollama.models()), daemon=True).start()

    def _capture_button(self, key, presets):
        b = self._button("Press keys\u2026", lambda: self._start_capture(key, presets, b))
        b.setMinimumWidth(112)
        return b

    def _start_capture(self, key, presets, button):
        if self.capture:
            self._end_capture()
        self.app.on_cancel()
        self.app.keys.stop()  # so that they don't start a dictation
        button.setText("Press now\u2026")
        button.setFocus()
        self.capture = {"key": key, "presets": presets, "button": button, "held": [], "until": time.time() + 8}
        self.catcher.start()

    def _end_capture(self):
        c, self.capture = self.capture, None
        self.catcher.stop()
        c["button"].setText("Press keys\u2026")
        self.app.pause(self.app.paused)
        return c

    def _refuse(self, why):
        self._end_capture()
        self._say(why, problem=True)

    def _catch(self):
        """Looks at the keys the way the app does, so whatever is found here also works there."""
        c, now = self.capture, system.held()
        if "other" in now:
            self._refuse("Choose only keys such as Option, Command and Control: letters would set it off while you type."
                         if system.MAC else "Choose only Ctrl, Alt and Windows keys: letters would set it off while you type.")
        elif now:
            c["held"] += [name for name in system.LABELS if name in now and name not in c["held"]]
        elif c["held"]:  # all let go
            self._end_capture()
            if c["held"] in (["leftshift"], ["rightshift"]):
                self._say("Shift on its own would set it off while you type.", problem=True)
                return
            same = [p for p in c["presets"] if set(p.split("+")) == set(c["held"])]
            self.cfg[c["key"]] = same[0] if same else "+".join(c["held"])
            self._show_all()
            self._changed()
        elif time.time() > c["until"]:
            self._refuse("No key arrived. " + ("Ragnarok OS needs its permission from macOS first: see Overview."
                                               if not system.allowed() else "Hold the keys, then let go."))

    def keyPressEvent(self, event):
        if self.capture and event.key() == Qt.Key.Key_Escape:
            self._end_capture()
        elif self.capture and event.text().strip():
            self._refuse("A letter on its own would set it off while you type.")
        else:
            super().keyPressEvent(event)

    # ----- saving

    def _changes(self):
        return {k: v for k, v in self.cfg.items() if v != self.saved.get(k)}

    def _problem(self):
        keys = [set((self.cfg[k] or "").split("+")) for k in ("hotkey", "prompt_hotkey")]
        return "Dictation and the AI need different keys." if keys[0] == keys[1] else None

    def _changed(self):
        self.dim()
        changes, problem = self._changes(), self._problem()
        if changes:
            self._say(problem or "You have changes that are not saved yet.", problem=bool(problem))
            self.save_btn.setEnabled(not problem)
        else:
            self._reveal(False)

    def _say(self, text, problem=False):
        """A message at the bottom. Without changes to save it goes away by itself."""
        self.message.setText(text)
        if self.bar.property("problem") != problem:
            self.bar.setProperty("problem", problem)
            self.bar.style().unpolish(self.bar)  # so that it looks at the property again
            self.bar.style().polish(self.bar)
        waiting = bool(self._changes())
        self.save_btn.setVisible(waiting)
        self.undo_btn.setVisible(waiting)
        self._reveal(True)
        self.bar_timer.stop()
        if not waiting:
            self.bar_timer.start()

    def _reveal(self, on):
        if on != self.bar_open:
            self.bar_open = on
            self.bar_slide.stop()
            self.bar_slide.setStartValue(self.bar.height())
            self.bar_slide.setEndValue(58 if on else 0)
            self.bar_slide.start()

    def _show_all(self):
        self._dress()
        for refresher in self.refreshers:
            refresher()

    def _undo(self):
        self.cfg = copy.deepcopy(self.saved)
        self._show_all()
        self._reveal(False)

    def _save(self):
        changes = self._changes()
        if not changes or self._problem():
            return
        try:
            self.app.save(copy.deepcopy(changes))
        except OSError as err:
            self._say(f"Could not save: {err.strerror}", problem=True)
            return
        self._say("Saved. The new settings are in use.")
        self._find_models()

    def saved_elsewhere(self, changes):
        """These settings were saved, here or in the menu."""
        self.saved.update(copy.deepcopy(changes))
        self.cfg.update(copy.deepcopy(changes))
        self._show_all()
        self._refresh()

    # ----- the running app

    def _pause(self, on):
        self.app.pause(on)
        self._refresh()

    def _refresh(self):
        kind, words, more = self.app.status()
        colour = {"ready": GREEN, "off": GREY}.get(kind, AMBER)
        self.state.setText(f'<span style="color: {colour}">\u25c6</span>&nbsp; {words}')
        self.state_why.setText(more)
        found = updates.newer(self.cfg)
        self.news_box.setVisible(bool(found))
        if found:
            self.news_title.setText(f"Version {found[0]} is out")
            self.news.setText(found[1] or "The website has the new version for you.")
        self.pause_btn.setVisible(kind == "ready")
        self.resume_btn.setVisible(kind == "off")
        speech = self.app.transcriber
        self.again_btn.setVisible(speech.ready.is_set() and speech.model is None)
        downloading = speech.downloading
        self.progress.setVisible(downloading)
        if downloading:
            self.progress.part = speech.progress()
        if system.MAC:
            may_type, may_hear = system.allowed(), system.microphone()
            self.missing = None if may_type and may_hear is not False else "Microphone" if may_type else "Accessibility"
            self.allow_btn.setVisible(bool(self.missing))
            self.allowed.setText(
                "Switch on Ragnarok OS under Accessibility, so it can see your keys and type. If it is on already, "
                "remove it there with the minus button and add it again: macOS asks for that after an update."
                if self.missing == "Accessibility" else
                "Switch on Ragnarok OS under Microphone, or it only hears silence." if self.missing else
                "Keys and typing are allowed. It asks for the microphone the first time you dictate." if may_hear is None else
                "Keys, typing and the microphone are allowed.")
        if self.pages.currentIndex() == self.PAGES.index("Activity"):
            self._show_log()
        elif self.pages.currentIndex() == self.PAGES.index("Guide"):
            self._show_guide()

    def _show_log(self):
        try:
            with open(os.path.join(core.DATA, "voice-tools.log"), encoding="utf-8", errors="replace") as f:
                lines = [line for line in f.read().splitlines() if "HTTP Request:" not in line][-60:]
        except OSError:
            lines = []
        text = "\n".join(lines) or "Nothing yet."
        if text != self.log_view.toPlainText():
            self.log_view.setPlainText(text)
            self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    def _login(self, on):
        try:
            system.start_at_login(on)
        except OSError as err:
            self._say(f"Could not change it: {err.strerror}", problem=True)

    def _find_models(self):
        self.rush.feel("think")

        def show(found):
            self.models = found
            model = self.saved["prompt_model"]
            there = found is not None and model in found
            self.rush.feel("done" if there else "sad")
            state = (f"{model} \u00b7 ready, on this computer" if there else
                     f"{model} is not installed yet" if found is not None else
                     "Ollama is not running, so the AI can't answer")
            self.ai_state.setText(state)
            self.setup_btn.setText("Choose" if there else "Set up")
            self.filling = True
            self._show_models()
            self.filling = False
        threading.Thread(target=lambda: self.app.ui(show, self.app.ollama.models()), daemon=True).start()

    def _show_models(self):
        """The installed models, and those that can be downloaded with one click."""
        there, chosen = self.models or [], self.cfg["prompt_model"]
        names = list(there)
        names += [n for n, *_ in core.MODELS if self.models is not None and n not in names]
        if chosen not in names:
            names.append(chosen)
        self.model_box.names = names
        self.model_box.clear()
        self.model_box.addItems([core.model_words(n, there if self.models is not None else names) for n in names])
        self.model_box.setCurrentIndex(names.index(chosen))
        self._offer()

    def _offer(self):
        """The download button is there when the chosen model isn't."""
        if not hasattr(self, "pull_btn"):
            return
        missing = self.models is not None and self.cfg["prompt_model"] not in self.models
        self.pull_btn.setVisible(missing or bool(self.pulling))
        self.pull_btn.setText("Stop" if self.pulling else "Download")
        self.pull_bar.setVisible(bool(self.pulling))
        if not self.pulling:
            self.model_why.setText("Ollama, the free program that runs it, is not running. Get it from ollama.com." if self.models is None else
                                   "Not installed yet. Download it once, then it works offline." if missing else
                                   "Smaller is faster, bigger is smarter.")

    def _pull(self, name=None):
        """Downloads this AI model and uses it from then on, or the one that is chosen. During a download it stops that."""
        if self.pulling:
            self.pulling.cancel()
            return
        use, name, stream = bool(name), name or self.cfg["prompt_model"], core.Stream()
        self.pulled = 0
        self.pulling, self.pull_bar.part, self.pull_bar.shown = stream, 0, 0
        self.model_why.setText(f"Downloading {name}\u2026")
        self._offer()

        def part(x):
            self.pull_bar.part = self.pulled = x
            if self.pulling:
                self.model_why.setText(f"Downloading {name}\u2026 {x:.0%}")

        def finish(done, problem):
            self.pulling = None
            self._offer()
            if problem:
                self._say("The download failed. Is Ollama running, and is there internet and room on the disk?", problem=True)
            elif done:
                self._say(f"{name} is ready.")
                if use and name != self.saved["prompt_model"]:
                    try:
                        self.app.save({"prompt_model": name})  # only this: other changes keep waiting for the user
                    except OSError as err:
                        self._say(f"Could not save: {err.strerror}", problem=True)
            self._find_models()

        def work():
            problem, done = False, False
            try:
                done = self.app.ollama.pull(name, lambda x: self.app.ui(part, x), stream)
            except Exception as err:
                problem = True
                core.log.warning("model download failed: %s", err)
            self.app.ui(finish, done, problem)
        threading.Thread(target=work, daemon=True).start()

    # ----- trying it out

    def _new_effects(self):
        if self.effects:
            self.effects.stop()
        self.effects = type(self.app.effects)(self.cfg)
        return self.effects

    def _sound(self, name):
        if not self.cfg["sound_volume"]:
            self._say("The sounds are off: move Loudness to the right.", problem=True)
        self._new_effects().play(name)

    def _preview_listening(self, accent="red"):
        if self.popup:
            self.popup.hide()
            self.popup.deleteLater()
        popup = self.popup = self.app.make_popup(self.cfg, PretendVoice(), self._new_effects())
        popup.show_state("listening", "Listening\u2026", accent=accent)
        QTimer.singleShot(2800, lambda: self.popup is popup and popup.hide_popup())

    def _preview_answer(self):
        if self.card:
            self.card.hide()
            self.card.deleteLater()
        card = self.card = self.app.make_card(self.cfg, self._new_effects())
        gen = card.begin("What will my answers look like?")
        words = ("Just like this. The box waits while the AI **thinks**, then the answer appears.\n\n"
                 + ("" if self.theme.calm else "- Drag the top to move the box\n") + "- Press `Esc` or the cross to close it").split(" ")

        def write(n=1):
            if self.card is card and card.gen == gen:
                if n < len(words):
                    card.feed(gen, " ".join(words[:n]))
                    QTimer.singleShot(70, lambda: write(n + 1))
                else:
                    card.finish(gen, " ".join(words), 2)
        QTimer.singleShot(2200, write)
