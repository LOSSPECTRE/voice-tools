#!/usr/bin/env python3
"""Control panel of Ragnarok OS: start and stop dictation and change its settings.

    dictation panel

It edits config.json and restarts dictation to apply the changes. Settings that are not shown
here stay in config.json as they are.
"""
import copy
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

import core
import dictate as d
import guide
import updates
import rush
import themes
from dictate import E, GLib, Gdk, GdkPixbuf, Gtk, Pango, cairo
from gi.repository import Gio

HERE = d.HERE
CONFIG = os.path.join(HERE, "config.json")
LOG = os.path.join(HERE, "dictate.log")
AUTOSTART = os.path.expanduser("~/.config/autostart/voice-dictation.desktop")
RIGHT_SIDE = {"right": 143, "top": 452}

KEYS = ["rightctrl", "leftctrl", "rightalt", "ctrl+alt", "f8", "f9", "f10", "pause", "insert"]
PANEL_KEYS = ["ctrl+alt+p", "ctrl+alt+o", "ctrl+alt+k", "ctrl+shift+f9", ""]  # pressed together, not held
AI_KEYS = ["leftctrl+rightctrl", "rightalt", "f8", "f9", "f10", "pause", "insert", ""]

CSS = """
#panel, #panel .body { background-color: #131118; color: #E9E4F5; }
#panel headerbar { background: #0E0C12; border-bottom: 1px solid #3A3448; box-shadow: none; min-height: 40px; }
#panel headerbar .title { color: #CFC6E6; }
#panel .side { background-color: #0E0C12; border-right: 1px solid #2C2738; }
#panel .side row { padding: 11px 18px; color: #B3AEC0; border-left: 3px solid transparent; background: none; }
#panel .side row:hover { background-color: rgba(255, 255, 255, 0.05); }
#panel .side row:selected { background-color: rgba(139, 80, 255, 0.16); border-left-color: #A78BFA; color: #FFFFFF; }
#panel .side row label { font-size: 11.5pt; }
#panel .name { font-family: "Pirata One", "Ubuntu Sans"; font-size: 27pt; font-weight: 400; color: #F0E9FF; }
#panel .heading { font-family: "Pirata One", "Ubuntu Sans"; font-size: 20pt; font-weight: 400; color: #F0E9FF; }
#panel .group { background-color: #1A1721; border: 1px solid #332D42; border-radius: 4px; }
#panel .row { padding: 12px 16px; border-top: 1px solid #28232F; }
#panel .row.first { border-top: none; }
#panel .what { font-size: 11.5pt; color: #F2F0F7; }
#panel .why { font-size: 9.5pt; color: #A39CB5; }
#panel .state { font-size: 13pt; font-weight: 600; }
#panel button { background: #262131; border: 1px solid #4A4260; border-radius: 4px; color: #EDE8F8;
  box-shadow: none; text-shadow: none; padding: 6px 14px; }
#panel button:hover { background: #352C49; border-color: #A78BFA; }
#panel button:disabled { color: #6E677E; border-color: #2F2A3B; background: #1C1925; }
#panel button.main { background: #6A3FD1; border-color: #A78BFA; color: #FFFFFF; font-weight: 600; }
#panel button.main:hover { background: #7D52E6; }
#panel headerbar button { border-color: transparent; background: none; padding: 4px 8px; }
#panel button, #panel combobox, #panel textview { font-size: 11pt; }
#panel button.theme { padding: 6px; background: #14111B; border-color: #2C2738; font-size: 10pt; }
#panel button.theme:hover { border-color: #6D4FC4; background: #1F1A29; }
#panel button.theme.chosen { border-color: #A78BFA; background: rgba(139, 80, 255, 0.16); color: #FFFFFF; }
#panel progressbar trough { background: #2A2536; border: none; min-height: 6px; border-radius: 3px; }
#panel progressbar progress { background: #8B5CF6; border: none; min-height: 6px; border-radius: 3px; }
#panel switch { background: #2A2536; border: 1px solid #4A4260; border-radius: 99px; }
#panel switch:checked { background: #7A4BE8; border-color: #A78BFA; }
#panel switch slider { background: #EDE8F8; border: none; border-radius: 99px; box-shadow: none; }
#panel scale trough { background: #2A2536; border: none; border-radius: 3px; min-height: 5px; }
#panel scale highlight { background: #8B5CF6; border: none; border-radius: 3px; }
#panel scale slider { background: #EDE8F8; border: none; box-shadow: none; }
#panel scale value { color: #CFC6E6; }
#panel textview, #panel textview text { background-color: #0E0C12; color: #DAD4E8; }
#panel entry { background: #0E0C12; color: #F2F0F7; border: 1px solid #4A4260; border-radius: 4px; padding: 8px 10px; box-shadow: none; }
#panel entry:focus { border-color: #A78BFA; }
#panel textview { border: 1px solid #332D42; }
#panel .bar { background-color: #1F1830; border-top: 1px solid #5A4594; padding: 10px 18px; }
#panel .bar.problem { background-color: #33240F; border-top-color: #FBBF5C; }
#panel *:focus { outline-color: rgba(167, 139, 250, 0.8); }
"""


# --------------------------------------------------------------------------- settings file

def read_config(path=None):
    """What is written in config.json, without the defaults. Raises ValueError if it is broken."""
    try:
        with open(path or CONFIG) as f:
            found = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(found, dict):
        raise ValueError("config.json does not hold a list of settings")
    return found


def write_config(changes, path=None):
    """Put the changed settings in config.json and leave everything else in it alone."""
    path = path or CONFIG
    try:
        found = read_config(path)
    except ValueError:  # broken by hand: keep a copy, then start again
        shutil.copy2(path, path + ".broken")
        found = {}
    found.update(changes)
    new = path + ".new"
    with open(new, "w") as f:
        json.dump(found, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(new, path)  # all at once: never half a file


def check_keys(cfg):
    """A problem with the chosen keys, in words, or None."""
    for key, name in (("hotkey", "dictation"), ("prompt_hotkey", "the AI"), ("panel_hotkey", "this panel")):
        if cfg.get(key):
            try:
                d.parse_hotkey(cfg[key])
            except ValueError:
                return f"The key for {name} is not one Linux knows."
    if cfg["prompt_hotkey"] and set(d.parse_hotkey(cfg["hotkey"])) == set(d.parse_hotkey(cfg["prompt_hotkey"])):
        return "Dictation and the AI need different keys."
    if cfg.get("panel_hotkey"):
        keys = frozenset().union(*d.parse_hotkey(cfg["panel_hotkey"]))
        if keys <= d.MODIFIERS:
            return "The keys for this panel need a letter or an F key too."
        if len(d.parse_hotkey(cfg["panel_hotkey"])) == 1 and keys & frozenset().union(
                *d.parse_hotkey(cfg["hotkey"]), *(d.parse_hotkey(cfg["prompt_hotkey"]) if cfg["prompt_hotkey"] else ())):
            return "This panel needs a key of its own."
    return None


def key_name(code):
    name = E.KEY.get(code)
    if isinstance(name, (list, tuple)):
        name = name[0]
    return name[4:].lower() if name and name.startswith("KEY_") else None


def usable(names):
    """Keys used for typing would write letters all day, so they need Ctrl, Alt, ... beside them."""
    codes = [getattr(E, "KEY_" + n.upper()) for n in names]
    special = d.MODIFIERS | {getattr(E, f"KEY_F{i}") for i in range(1, 25)} | {
        E.KEY_PAUSE, E.KEY_INSERT, E.KEY_SCROLLLOCK, E.KEY_MENU, E.KEY_COMPOSE, E.KEY_SYSRQ}
    return any(c in special for c in codes) and codes != [E.KEY_LEFTSHIFT] and codes != [E.KEY_RIGHTSHIFT]


# --------------------------------------------------------------------------- the running program

def started_at():
    """When the running dictation program started (seconds since 1970), or None if it is off."""
    pattern = f"^{HERE}/venv/bin/python {HERE}/dictate.py$"
    found = subprocess.run(["pgrep", "-n", "-f", pattern], capture_output=True, text=True).stdout.split()
    try:
        return os.stat(f"/proc/{found[0]}").st_ctime if found else None
    except OSError:  # it stopped just now
        return None


def is_running():
    return started_at() is not None


def is_ready():
    """Has the program that runs now loaded its speech model? Older lines in the log don't count."""
    start = started_at()
    for line in reversed(log_lines(200)) if start else ():
        if " ready in " in line:
            try:
                return time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")) >= int(start)
            except ValueError:
                return False
    return False


def log_lines(count):
    try:
        with open(LOG, errors="replace") as f:
            return f.read().splitlines()[-count:]
    except OSError:
        return []


def control(action):
    """dictation start | stop | restart, on its own, so it lives on when this window closes."""
    command = [os.path.join(HERE, "dictation"), action]
    if shutil.which("systemd-run"):
        command = ["systemd-run", "--user", "--scope", "--quiet"] + command
    return subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def ollama_models(url):
    """Names of the installed AI models, or None if Ollama does not answer."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=3) as r:
            return sorted(m["name"] for m in json.load(r)["models"])
    except (OSError, ValueError, KeyError):
        return None


def starts_at_login():
    try:
        with open(AUTOSTART) as f:
            return "X-GNOME-Autostart-enabled=false" not in f.read()
    except OSError:
        return False


def set_start_at_login(on):
    try:
        with open(AUTOSTART) as f:
            lines = [x for x in f.read().splitlines() if not x.startswith("X-GNOME-Autostart-enabled=")]
    except OSError:
        lines = ["[Desktop Entry]", "Type=Application", "Name=Ragnarok OS Dictation",
                 f'Exec="{HERE}/venv/bin/python" "{HERE}/dictate.py"', f"Icon={HERE}/assets/icon.png",
                 "Terminal=false", "X-GNOME-Autostart-Delay=3"]
    lines.append("X-GNOME-Autostart-enabled=" + ("true" if on else "false"))
    os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
    with open(AUTOSTART, "w") as f:
        f.write("\n".join(lines) + "\n")


class PretendVoice:
    """Stands in for the microphone in the preview."""
    @property
    def level(self):
        t = time.time()
        return max(0.0, 0.45 + 0.4 * math.sin(t * 5) * math.sin(t * 1.7))


# --------------------------------------------------------------------------- the living picture

class Banner(d.SwordArt, Gtk.DrawingArea):
    """The item of the theme on the first page. One colour is for dictation, the other for asking Rush; a click swaps
    them. It rests while another window is in use."""

    SIZE = 0.72
    RED, VIOLET = "red", "violet"
    level = property(lambda self: 0.10 + 0.07 * math.sin(time.time() * 1.6))

    def __init__(self):
        super().__init__()
        self.recorder = self  # SwordArt asks it for the level
        self.mode, self.accent, self.next = "listening", self.RED, self.RED
        self.vis, self.closing, self.last, self.timer = 0.0, False, time.time(), None
        self.rush, self.since, self.start = rush.Rush(), 0.0, time.time()
        self.rush.SCALE = 1.5
        self.reset()
        self.set_size_request(-1, math.ceil(self.H * self.SIZE))
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.set_tooltip_text(f"One colour listens, the other asks {rush.NAME}. Click to swap them.")
        self.connect("button-press-event", lambda *_: self.swap())
        self.connect("draw", self._draw)
        self.connect("map", lambda *_: self._appear())
        self.connect("unmap", lambda *_: self._rest())

    def wear(self, theme, art):
        self.theme, self.art, self.sparks = theme, art, d.swordart.Sparks(theme.style)
        self.rush.wear(theme.rush)
        self.queue_draw()

    def animated(self):
        return d.animations_on()

    def on_hit(self):
        self.since = time.time()  # Rush jumps for joy

    def swap(self):
        self.next, self.closing = self.VIOLET if self.next == self.RED else self.RED, True

    def _appear(self):
        self.vis, self.last = 0.0, time.time()
        self.start_join()
        self.timer = self.timer or GLib.timeout_add(30, self._tick)

    def _rest(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None

    def _tick(self):
        now = time.time()
        dt, self.last = min(0.1, now - self.last), now
        settled = self.vis == 1 and not self.closing and self.hit_at is not None and now - self.hit_at > 2
        if settled and not self.get_toplevel().is_active():
            return True
        self.vis = min(1.0, max(0.0, self.vis + (-dt if self.closing else dt) / self.FADE))
        self.advance(now, dt)
        if self.closing and self.vis <= 0:
            self.start_join()
            self.closing, self.accent = False, self.next
        self.rush.step(dt, "done", (now - self.since) % 11, self.gap > 2, not self.animated())
        self.queue_draw()
        return True

    def _draw(self, _w, cr):
        k = self.SIZE
        if self.theme.calm:
            cr.translate(self.get_allocated_width() / 2, self.get_allocated_height() / 2)
            cr.scale(1.5, 1.5)
            d.minimal.paint(cr, self.theme, self.accent, 0, 0, 3 * self.level, time.time() - self.start, shown=d.ease(self.vis))
            return False
        cr.push_group()
        cr.translate(round(self.get_allocated_width() / 2 - self.middle(self.theme) * k), 0)
        cr.scale(k, k)
        self.paint(cr)
        cr.pop_group_to_source()
        cr.paint()
        if self.accent == self.VIOLET:
            cr.push_group()
            cr.translate(round(self.get_allocated_width() / 2 - self.middle(self.theme) * k), 0)
            cr.scale(k, k)
            self.rush.draw(cr, *((self.CUT, self.AXIS - 62) if self.theme.item == "yinyang" else (283, self.AXIS - self.perch(self.theme))), 0.5)
            cr.pop_group_to_source()
            cr.paint_with_alpha(self.vis)
        return False


# --------------------------------------------------------------------------- window

class Panel(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Ragnarok OS")
        self.set_name("panel")
        self.set_default_size(900, 680)
        self.set_icon_from_file(os.path.join(HERE, "assets", "icon.png"))
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        bar = Gtk.HeaderBar(title="Ragnarok OS")
        bar.set_show_close_button(True)
        self.set_titlebar(bar)

        self.saved = d.load_config()
        self.cfg = copy.deepcopy(self.saved)
        self.theme = self.look = self.art = self.banner = None
        self.text = 1
        self.pulling = self.pulled = None  # a download of an AI model, and how much of it is here
        self._dress()
        self.refreshers = []  # put the settings back on screen after Undo
        self.filling = False
        self.working = False
        self.capture = None   # the "press a key" that is waiting
        self.popup = self.card = self.effects = None

        self.pages = Gtk.Stack()
        self.pages.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pages.set_transition_duration(160)
        side = Gtk.ListBox()
        side.get_style_context().add_class("side")
        side.set_size_request(190, -1)
        for name, build in (("Overview", self._overview), ("Look and sound", self._look),
                            ("Dictation", self._dictation), ("Ask the AI", self._ai), ("Keys", self._keys),
                            ("Activity", self._activity), ("Guide", self._guide)):
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label=name, xalign=0))
            row.page = name
            side.add(row)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            page.get_style_context().add_class("body")
            for edge in ("start", "end", "top", "bottom"):
                getattr(page, "set_margin_" + edge)(24)
            build(page)
            scroll.add(page)
            self.pages.add_named(scroll, name)
        side.connect("row-selected", lambda _l, row: row and self._go(row.page))
        self.side = side

        self.message = Gtk.Label(xalign=0)
        self.message.set_line_wrap(True)
        self.undo_btn = self._button("Undo", self._undo)
        self.save_btn = self._button("Save and apply", self._save, main=True)
        inside = Gtk.Box(spacing=10)
        inside.get_style_context().add_class("bar")
        inside.pack_start(self.message, True, True, 0)
        inside.pack_end(self.save_btn, False, False, 0)
        inside.pack_end(self.undo_btn, False, False, 0)
        self.bar_box = inside
        self.bar = Gtk.Revealer()
        self.bar.add(inside)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        right.get_style_context().add_class("body")
        right.pack_start(self.pages, True, True, 0)
        right.pack_end(self.bar, False, False, 0)
        both = Gtk.Box()
        both.pack_start(side, False, False, 0)
        both.pack_start(right, True, True, 0)
        self.add(both)
        side.select_row(side.get_row_at_index(0))
        self.connect("key-press-event", self._on_key)
        self.connect("key-release-event", self._on_key)
        self.connect("destroy", self._on_destroy)
        self._refresh()
        self.poll = GLib.timeout_add(1500, self._refresh)
        threading.Thread(target=self._find_models, daemon=True).start()

    def _dress(self):
        """The whole panel in the colours of the chosen theme, also before it is saved."""
        theme = themes.of(self.cfg)
        look, text = themes.look(self.cfg), min(1.6, max(0.8, float(self.cfg["panel_text"] or 1)))
        if self.look is None or look.key != self.look.key or text != self.text:
            self.look, self.text = look, text
            self.css.load_from_data(look.css(themes.sized(CSS, text)).encode())
        if theme == self.theme:
            return
        if not theme.calm and (self.theme is None or theme.key != self.theme.key):
            try:
                self.art = {name: d.SwordPopup._load(name, Banner.SIZE, theme) for name in theme.colours}
                for s in (s for art in self.art.values() for surfaces in art.values() for s in surfaces):
                    s.set_device_scale(Banner.SIZE, Banner.SIZE)
            except Exception as err:
                d.log.warning("no sword in the panel: %s", err)
        self.theme = theme
        if self.banner:
            self.banner.wear(theme, self.art)
        self.queue_draw()

    def _go(self, page):
        self.pages.set_visible_child_name(page)
        if hasattr(self, "poll"):
            self._refresh()

    def _on_destroy(self, *_):
        GLib.source_remove(self.poll)
        if self.effects:
            self.effects.stop()
        for w in (self.popup, self.card):
            if w:
                w.destroy()
        self.popup = self.card = None  # a preview that is still going stops here

    # ----- building blocks

    @staticmethod
    def _label(text, kind, wrap=True):
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(wrap)
        label.get_style_context().add_class(kind)
        return label

    @staticmethod
    def _button(text, action, main=False):
        b = Gtk.Button(label=text)
        b.set_valign(Gtk.Align.CENTER)
        if main:
            b.get_style_context().add_class("main")
        b.connect("clicked", lambda *_: action())
        return b

    def _group(self, page, title=None):
        if title:
            page.pack_start(self._label(title, "heading"), False, False, 0)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("group")
        page.pack_start(box, False, False, 0)
        return box

    def _row(self, group, what, why, *widgets, below=None):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        row.get_style_context().add_class("row")
        if not group.get_children():
            row.get_style_context().add_class("first")
        line = Gtk.Box(spacing=10)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        words.set_valign(Gtk.Align.CENTER)
        name = self._label(what, "what")
        words.pack_start(name, False, False, 0)
        if why:
            words.pack_start(self._label(why, "why"), False, False, 0)
        line.pack_start(words, True, True, 0)
        for w in widgets:
            w.set_valign(Gtk.Align.CENTER)
            line.pack_start(w, False, False, 0)
            if w.get_accessible():
                w.get_accessible().set_name(what)
        row.pack_start(line, False, False, 0)
        if below:
            row.pack_start(below, False, False, 0)
        group.pack_start(row, False, False, 0)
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
        w = Gtk.Switch()
        w.connect("notify::active", lambda *_: self._set(key, w.get_active()))
        self._fill(lambda: w.set_active(bool(self.cfg[key])))
        return w

    def _choice(self, key, options, name=None):
        """options: [(value, words)]. A value of the user's own is kept and shown too."""
        w = Gtk.ComboBoxText()
        w.values = []

        def show():
            w.remove_all()
            w.values = [v for v, _ in options]
            for _, words in options:
                w.append_text(words)
            if self.cfg[key] not in w.values:
                w.values.append(copy.deepcopy(self.cfg[key]))
                w.append_text(name(self.cfg[key]) if name else str(self.cfg[key]))
            w.set_active(w.values.index(self.cfg[key]))
        w.show_setting = show
        w.connect("changed", lambda *_: w.get_active() >= 0 and self._set(key, w.values[w.get_active()]))
        self._fill(show)
        return w

    def _slider(self, key, low, high, step, words):
        w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        w.set_size_request(230, -1)
        w.set_value_pos(Gtk.PositionType.RIGHT)
        w.connect("format-value", lambda _s, v: words(v))
        digits = 0 if step >= 1 else 2
        w.connect("value-changed", lambda *_: self._set(
            key, int(round(w.get_value())) if not digits else round(w.get_value(), digits)))
        w.connect("scroll-event", lambda *_: Gtk.propagate_event(w.get_parent(), Gtk.get_current_event()) or True)
        self._fill(lambda: w.set_value(float(self.cfg[key] or 0)))
        return w

    def _writing(self, key):
        """A text box for longer texts, with a button that brings the built-in text back."""
        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        view.set_accepts_tab(False)
        for edge in ("left", "right", "top", "bottom"):
            getattr(view, f"set_{edge}_margin")(8)
        view.set_size_request(-1, 110)
        buf = view.get_buffer()
        buf.connect("changed", lambda *_: self._set(key, buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)))
        self._fill(lambda: buf.set_text(self.cfg[key]))
        return view, self._button("Built-in text", lambda: buf.set_text(d.DEFAULTS[key]))

    def _list(self, key):
        """A text box for a list, one on each line."""
        view = Gtk.TextView()
        view.set_accepts_tab(False)
        for edge in ("left", "right", "top", "bottom"):
            getattr(view, f"set_{edge}_margin")(8)
        view.set_size_request(-1, 92)
        buf = view.get_buffer()
        lines = lambda: [x.strip() for x in buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True).splitlines() if x.strip()]  # noqa: E731
        buf.connect("changed", lambda *_: self._set(key, lines()))
        self._fill(lambda: lines() == self.cfg[key] or buf.set_text(
            "\n".join(map(str, self.cfg[key])) if isinstance(self.cfg[key], list) else str(self.cfg[key] or "")))
        return view

    # ----- pages

    def _overview(self, page):
        if self.art or self.theme.calm:
            self.banner = Banner()
            self.banner.wear(self.theme, self.art)
            page.pack_start(self.banner, False, False, 0)
        name = self._label("Ragnarok OS", "name")
        name.set_halign(Gtk.Align.CENTER)
        page.pack_start(name, False, False, 0)

        self.news_box = self._group(page)
        self.news = self._label("", "why")
        words = self._row(self.news_box, "", None, self._button("Download", lambda: Gtk.show_uri_on_window(
            self, updates.PAGE, Gdk.CURRENT_TIME), main=True)).get_children()[0].get_children()[0]
        self.news_title = words.get_children()[0]
        words.pack_start(self.news, False, False, 0)
        self.news_box.show_all()
        self.news_box.set_no_show_all(True)
        g = self._group(page)
        self.state = self._label("", "state")
        self.state_why = self._label("", "why")
        self.start_btn = self._button("Start", lambda: self._control("start"), main=True)
        self.stop_btn = self._button("Stop", lambda: self._control("stop"))
        self.restart_btn = self._button("Restart", lambda: self._control("restart"))
        row = self._row(g, "", "", self.start_btn, self.restart_btn, self.stop_btn)
        words = row.get_children()[0].get_children()[0]
        for child in words.get_children():
            words.remove(child)
        words.pack_start(self.state, False, False, 0)
        words.pack_start(self.state_why, False, False, 0)

        self.ai_state = self._label("Looking for Ollama\u2026", "why")
        self.setup_btn = self._button("Set up", self.show_guide, main=True)
        self.setup_btn.set_no_show_all(True)
        self._row(g, "AI model", None, self.ai_state, self.setup_btn)
        login = Gtk.Switch()
        login.set_active(starts_at_login())
        login.connect("notify::active", lambda *_: self._login(login))
        self._row(g, "Start when I log in", "Dictation is then always ready. Applies at once.", login)
        self._row(g, f"Tell me about new versions (this is {updates.VERSION})",
                  "Once a day it asks GitHub for the newest version number. Nothing about you is sent.", self._switch("update_check"))
        g = self._group(page)
        self._row(g, "Try it out", "Shows the current settings, also before you save them. Nothing is recorded.",
                  self._button("Dictating", self._preview_listening),
                  self._button("Asking", lambda: self._preview_listening("violet")),
                  self._button("Answer box", self._preview_answer))

    def _gallery(self):
        """A picture of every theme to click on."""
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        cards = {}
        grid.attach(self._label("Calm and simple: small, quiet, nothing over the screen", "why"), 0, 2, 4, 1)
        for i, t in enumerate(themes.THEMES.values()):
            b = Gtk.Button()
            inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            try:
                inside.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(
                    os.path.join(HERE, "assets", "thumbs", t.key + ".png"), 138, 48)), False, False, 0)
            except GLib.Error:  # the picture is missing: its name is enough
                pass
            inside.pack_start(Gtk.Label(label=t.name), False, False, 0)
            b.add(inside)
            b.set_tooltip_text(t.about)
            b.get_style_context().add_class("theme")
            b.connect("clicked", lambda _b, key=t.key: self._set("theme", key) or mark())
            grid.attach(b, i % 4, i // 4 + bool(t.calm), 1, 1)  # below their own heading
            cards[t.key] = b

        def mark():
            for key, card in cards.items():
                ctx = card.get_style_context()
                (ctx.add_class if key == self.cfg["theme"] else ctx.remove_class)("chosen")
        self.gallery = cards
        self._fill(mark)
        return grid

    def _look(self, page):
        g = self._group(page, "Theme")
        about = self._label("", "why")
        gallery = self._gallery()
        words = self._row(g, "Choose a theme", " ", below=gallery).get_children()[0].get_children()[0]
        words.remove(words.get_children()[1])
        words.pack_start(about, False, False, 0)
        tell = lambda *_: about.set_text(themes.of(self.cfg).about)
        for card in self.gallery.values():
            card.connect("clicked", tell)
        self._fill(tell)
        figure = Gtk.DrawingArea()
        figure.set_size_request(64, 52)
        figure.connect("draw", self._draw_rush)
        self._row(g, f"{rush.NAME}'s colour", "The little box that stands on the answer box, except in the calm themes.", figure,
                  self._choice("rush_colour", [("theme", "Same as the theme")] + [(k, c[0]) for k, c in rush.COATS.items()]))
        self._row(g, "Try it", None, self._button("Dictating", self._preview_listening),
                  self._button("Asking", lambda: self._preview_listening("violet")),
                  self._button("Answer box", self._preview_answer))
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
        self._row(g, "Answer box opens", "In the calm themes it always hangs from the top of the screen.",
                  self._choice("answer_box_position", [("center", "In the middle"), (RIGHT_SIDE, "On the right")],
                               lambda v: "My own place"))
        g = self._group(page, "Sound")
        self._row(g, "Loudness", "All the way to the left turns the sounds off.",
                  self._slider("sound_volume", 0, 1, 0.05, lambda v: f"{v * 100:.0f}%" if v else "Off"))
        self._row(g, "Listen", None,
                  self._button("Start", lambda: self._sound("sword-join")),
                  self._button("End", lambda: self._sound("sword-part")),
                  self._button("Answer", lambda: self._sound("box-join")))

    def _dictation(self, page):
        g = self._group(page, "Speech recognition")
        engine = self._choice("engine", [("parakeet", "Parakeet (English)"), ("whisper", "Whisper (other languages)")])
        self._row(g, "Engine", "Parakeet is the most accurate and uses about 1 GB of memory; Whisper about 300 MB.", engine)
        rows = [self._row(g, "Whisper size", "Bigger is more accurate but slower. A new size is downloaded once.",
                          self._choice("model", [("tiny", "Tiny (fastest)"), ("base", "Base"), ("small", "Small (slow)")])),
                self._row(g, "Whisper language", None, self._choice("language", [
                    ("en", "English"), (None, "Detect each time"), ("hi", "Hindi"), ("ur", "Urdu"), ("ar", "Arabic"),
                    ("es", "Spanish"), ("fr", "French"), ("de", "German")]))]
        show = lambda *_: [r.set_sensitive(self.cfg["engine"] == "whisper") for r in rows]
        engine.connect("changed", show)
        self.refreshers.append(show)
        show()
        g = self._group(page, "Names")
        self._row(g, "Well-known names", "Writes names such as Shah Rukh Khan or Kylian Mbappe the right way.",
                  self._switch("known_names"))
        self._row(g, "Your own names and words", "One on each line, spelled your way. If one is still heard wrong, add what it "
                  "writes instead: Losspectre = loss specter", below=self._list("names"))
        g = self._group(page, "Typing")
        self._row(g, "Space after each dictation", "So the next one does not run into it.", self._switch("trailing_space"))
        self._row(g, "Leave out the last full stop", "Question and exclamation marks stay.", self._switch("remove_final_period"))
        self._row(g, "Pause between letters", "Raise it if an app drops letters.",
                  self._slider("key_delay_ms", 0, 20, 1, lambda v: f"{v:.0f} ms"))
        g = self._group(page, "Finding mistakes")
        self._row(g, "Keep my last recording", "Saves only the latest one, as last-recording.wav in the program's folder.",
                  self._switch("save_last_recording"))

    def _ai(self, page):
        g = self._group(page, "Ask the AI")
        self._row(g, "What it does", None, self._choice("prompt_action", [
            ("answer", "Answers in the box"), ("type", "Types a tidy prompt")]))
        self.model_box = Gtk.ComboBoxText()
        self.models, self.installed = [self.cfg["prompt_model"]], None
        self.model_box.connect("changed", lambda *_: self.model_box.get_active() >= 0 and (self._set(
            "prompt_model", self.models[self.model_box.get_active()]) or self._offer()))
        self._fill(self._show_models)
        self.pull_btn = self._button("Download", self._pull, main=True)
        self.pull_bar = Gtk.ProgressBar()
        self.model_why = self._label("Smaller is faster, bigger is smarter.", "why")
        words = self._row(g, "Model", None, self.pull_btn, self.model_box, below=self.pull_bar).get_children()[0].get_children()[0]
        words.pack_start(self.model_why, False, False, 0)
        for w in (self.pull_btn, self.pull_bar):
            w.set_no_show_all(True)
        self._row(g, "Stays in memory for", "Answers start sooner, but it can take 4 GB of memory meanwhile.",
                  self._choice("prompt_keep_alive", [("0", "Not at all"), ("1m", "1 minute"), ("5m", "5 minutes"),
                                                     ("30m", "30 minutes"), ("-1", "Always")]))
        self._row(g, "Pictures from the internet",
                  "\u201cShow me a picture of\u2026\u201d looks on Wikipedia and Openverse. Only what you want to see is sent to them; "
                  "everything else stays on this laptop.", self._switch("web_pictures"))
        view, button = self._writing("answer_instructions")
        self._row(g, "What Rush, the AI, is told before each question", "For example how long and in what style to answer.",
                  button, below=view)
        view, button = self._writing("prompt_instructions")
        self._row(g, "How to write a tidy prompt", "Used only when it types a prompt.", button, below=view)

    def _keys(self, page):
        g = self._group(page, "Keys to hold")
        names = lambda keys: [(k, d.hotkey_label(k) if k else "Off") for k in keys]
        for key, what, why, keys in (
                ("hotkey", "Dictation", "Hold it, speak, let go.", KEYS),
                ("prompt_hotkey", "Ask the AI", "Hold it, ask, let go.", AI_KEYS)):
            box = self._choice(key, names(keys), d.hotkey_label)
            self._row(g, what, why, box, self._capture_button(key, box))
        box = self._choice("panel_hotkey", names(PANEL_KEYS), d.hotkey_label)
        self._row(g, "Open this panel", "Press these together, in any window.", box, self._capture_button("panel_hotkey", box))
        self._row(g, "Wait before listening",
                  "How long the key must be held. Raise it if shortcuts with the same key set it off.",
                  self._slider("start_delay_seconds", 0.05, 0.8, 0.05, lambda v: f"{v:.2f} s"))
        page.pack_start(self._label("The Fn key can't be used: laptops usually don't tell Linux about it.", "why"),
                        False, False, 0)

    def _activity(self, page):
        page.pack_start(self._label("Activity", "heading"), False, False, 0)
        page.pack_start(self._label("The latest lines of the log. It holds only times and lengths, "
                                    "never what you said or asked.", "why"), False, False, 0)
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_monospace(True)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        for edge in ("left", "right", "top", "bottom"):
            getattr(self.log_view, f"set_{edge}_margin")(10)
        page.pack_start(self.log_view, True, True, 0)

    def _guide(self, page):
        top, figure = Gtk.Box(), Gtk.DrawingArea()
        figure.set_size_request(64, 52)
        figure.connect("draw", self._draw_rush)
        top.pack_start(self._label("Guide", "heading"), True, True, 0)
        top.pack_end(figure, False, False, 0)
        page.pack_start(top, False, False, 0)
        self.guide_words = self._label("", "why")
        page.pack_start(self.guide_words, False, False, 0)
        self.guide_box, self.guide_rows, self.guide_now = self._group(page), {}, None
        self.looking = False
        self.practice = Gtk.Entry(placeholder_text="Your words appear here")
        page.pack_start(self._label("Once a day, Ragnarok OS asks GitHub whether there is a new version. Nothing about you is sent, and you can switch it off on the Overview page.", "why"), False, False, 0)
        self.speech = core.Transcriber(self.saved)  # only to see how much of its model is here

    def show_guide(self):
        self.side.select_row(self.side.get_row_at_index(6))

    def _guide_row(self, key):
        mark, title, why = self._label("", "state", wrap=False), self._label("", "what"), self._label("", "why")
        mark.set_size_request(24, -1)
        mark.set_valign(Gtk.Align.START)
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        row.get_style_context().add_class("row")
        if not self.guide_rows:
            row.get_style_context().add_class("first")
        line, words = Gtk.Box(spacing=10), Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        words.pack_start(title, False, False, 0)
        words.pack_start(why, False, False, 0)
        line.pack_start(mark, False, False, 0)
        line.pack_start(words, True, True, 0)
        buttons = [self._button("", lambda i=i: self._guide_do(key, i)) for i in (0, 1)]
        for b in buttons:
            line.pack_start(b, False, False, 0)
        bar = Gtk.ProgressBar()
        row.pack_start(line, False, False, 0)
        row.pack_start(bar, False, False, 0)
        if key == "dictate":
            row.pack_start(self.practice, False, False, 0)
        row.show_all()
        self.guide_box.pack_start(row, False, False, 0)
        self.guide_rows[key] = mark, title, why, buttons, bar

    def _guide_do(self, key, i):
        action = next(s for s in self.guide_now if s["key"] == key)["buttons"][i][1]
        if action == "start":
            self._control("start")
        elif action == "get ollama":
            Gtk.show_uri_on_window(self, guide.PAGE, Gdk.CURRENT_TIME)
        elif action == "stop":
            self._pull()
        elif action.startswith("download"):
            best = core.MODELS[0][0]
            self._pull(guide.SMALL if action.endswith("small") else
                       self.saved["prompt_model"] if self.saved["prompt_model"] in dict(m[:2] for m in core.MODELS) else best)
        self._show_guide()

    def _show_guide(self):
        """Looks at everything again and shows it."""
        running, part = is_running(), None
        ready = running and is_ready()
        if running and not ready and self.saved["engine"] == "parakeet":
            part = self.speech.progress()
            part = part if part < 1 else None
        speech = (ready, "It is on this computer and turns your voice into text without internet." if ready else
                  f"It arrives by itself: {part:.0%} of about 620 MB. Only this once." if part is not None else
                  "Loading it takes a few seconds." if running or self.working else "Dictation is off.",
                  part, () if running or self.working else (("Start", "start"),))
        spoke, asked = guide.seen(LOG)
        self.guide_now = guide.steps(self.saved, speech, spoke, asked, self.installed, self.pulled if self.pulling else None,
                                     label=d.hotkey_label)
        self.guide_words.set_text(guide.summary(self.guide_now))
        now = next((s["key"] for s in self.guide_now if not s["done"]), None)
        for s in self.guide_now:
            if s["key"] not in self.guide_rows:
                self._guide_row(s["key"])
            mark, title, why, buttons, bar = self.guide_rows[s["key"]]
            colour, sign = ("#6EDC95", "\u2713") if s["done"] else ("#FBBF5C", "\u25c6") if s["key"] == now else ("#8F889F", "\u25c7")
            mark.set_markup(f'<span foreground="{colour}">{sign}</span>')
            title.set_text(s["title"])
            why.set_text(s["why"])
            for i, b in enumerate(buttons):
                b.set_visible(i < len(s["buttons"]))
                if i < len(s["buttons"]):
                    b.set_label(s["buttons"][i][0])
                    ctx = b.get_style_context()
                    (ctx.add_class if i == 0 and s["buttons"][i][1] != "stop" else ctx.remove_class)("main")
            bar.set_visible(s["part"] is not None)
            bar.set_fraction(s["part"] or 0)
        if not self.looking and not self.pulling and any(s["key"] in ("ollama", "model") and not s["done"] for s in self.guide_now):
            self.looking = True  # until Ollama and its model are there

            def look():
                try:
                    if ollama_models(self.cfg["ollama_url"]) != self.installed:
                        self._find_models()
                finally:
                    self.looking = False
            threading.Thread(target=look, daemon=True).start()

    def _draw_rush(self, widget, cr):
        figure = rush.Rush(self.theme.rush)
        figure.step(1, "done", rush.CHEER, still=True)
        figure.draw(cr, widget.get_allocated_width() / 2, widget.get_allocated_height() - 4, 0.6)
        return False

    # ----- choosing keys by pressing them

    def _capture_button(self, key, box):
        b = Gtk.Button(label="Press keys\u2026")
        b.set_size_request(150, -1)

        def start(*_):
            if self.capture:
                self._end_capture()
            b.set_label("Press now\u2026")
            self.capture = {"key": key, "box": box, "button": b, "held": [], "all": [],
                            "timer": GLib.timeout_add_seconds(8, self._capture_timeout)}
        b.connect("clicked", start)
        return b

    def _end_capture(self):
        c, self.capture = self.capture, None
        if c["timer"]:
            GLib.source_remove(c["timer"])
        c["button"].set_label("Press keys\u2026")
        return c

    def _capture_timeout(self):
        self.capture["timer"] = None
        self._end_capture()
        self._say("No key arrived. Some keys, such as Fn, never reach Linux.", problem=True)
        return False

    def _on_key(self, _w, event):
        if not self.capture:  # Esc closes the answer box that is shown to try it out
            return bool(self.card and event.type == Gdk.EventType.KEY_PRESS and event.keyval == Gdk.KEY_Escape
                        and self.card.escape())
        name = key_name(event.hardware_keycode - 8)  # X11 counts 8 higher than Linux
        if name is None:
            return True
        c = self.capture
        if event.type == Gdk.EventType.KEY_PRESS:
            if name not in c["held"]:
                c["held"].append(name)
                c["all"].append(name)
            return True
        if name not in c["all"]:  # let go of a key pressed before the button
            return True
        self._end_capture()
        if c["all"] == ["esc"]:
            return True
        if len(c["all"]) > 3 or not usable(c["all"]):
            self._say("Choose Ctrl, Alt, an F key or similar: a letter on its own would set it off while you type.",
                      problem=True)
            return True
        self.cfg[c["key"]] = "+".join(c["all"])
        self.filling = True
        c["box"].show_setting()
        self.filling = False
        self._changed()
        return True

    # ----- saving

    def _changes(self):
        return {k: v for k, v in self.cfg.items() if v != self.saved.get(k)}

    def _changed(self):
        changes, problem = self._changes(), check_keys(self.cfg)
        self._say(problem or "You have changes that are not saved yet.", problem=bool(problem))
        self.save_btn.set_sensitive(not problem and not self.working)
        self.save_btn.show()
        self.undo_btn.show()
        self.bar.set_reveal_child(bool(changes))

    def _say(self, text, problem=False, passing=False):
        """A message at the bottom. passing: without buttons, and it goes away by itself."""
        self.message.set_text(text)
        ctx = self.bar_box.get_style_context()
        (ctx.add_class if problem else ctx.remove_class)("problem")
        plain = passing or not self._changes()
        self.save_btn.set_visible(not plain)
        self.undo_btn.set_visible(not plain)
        self.bar.set_reveal_child(True)
        if plain:
            GLib.timeout_add_seconds(4, lambda: self.message.get_text() == text and not self._changes()
                                     and self.bar.set_reveal_child(False) and False)

    def _undo(self):
        self.cfg = copy.deepcopy(self.saved)
        self._dress()
        for refresher in self.refreshers:
            refresher()
        self.bar.set_reveal_child(False)

    def _save(self):
        changes = self._changes()
        if self.working or not changes or check_keys(self.cfg):
            return
        try:
            write_config(changes)
        except OSError as err:
            self._say(f"Could not save: {err.strerror}", problem=True)
            return
        self.saved = copy.deepcopy(self.cfg)
        if is_running():
            self._control("restart", "Saved. Dictation is using the new settings.")
        else:
            self._say("Saved. They will be used when dictation starts.", passing=True)

    # ----- the running program

    def _control(self, action, done=None):
        if self.working:
            return
        self.working = True
        self._refresh()
        if done:
            self._say("Applying\u2026", passing=True)

        def work():
            control(action)
            good = True
            if action != "stop":
                end = time.time() + 40
                while time.time() < end and not (is_running() and is_ready()):
                    time.sleep(0.4)
                good = is_running()
            GLib.idle_add(finish, good)

        def finish(good):
            self.working = False
            self._refresh()
            if not good:
                self._say("Dictation did not start. The Activity page may say why.", problem=True)
            elif done:
                self._say(done, passing=True)
            if self._changes():  # more was changed in the meantime
                self._changed()
            return False
        threading.Thread(target=work, daemon=True).start()

    def _refresh(self):
        running = is_running()
        ready = running and is_ready()
        colour, text, why = (
            ("#FBBF5C", "One moment\u2026", "Loading the speech model takes a few seconds.") if self.working or (running and not ready)
            else ("#6EDC95", "Dictation is ready", f"Hold {d.hotkey_label(self.saved['hotkey'])} and speak.") if ready
            else ("#8F889F", "Dictation is off", "Your keys do nothing until you start it."))
        self.state.set_markup(f'<span foreground="{colour}">\u25c6</span>  {d.esc(text)}')
        self.state_why.set_text(why)
        found = updates.newer(self.cfg)
        self.news_box.set_visible(bool(found))
        if found:
            self.news_title.set_text(f"Version {found[0]} is out")
            self.news.set_text(found[1] or "The website has the new version for you.")
        self.start_btn.set_visible(not running)
        self.stop_btn.set_visible(running)
        self.restart_btn.set_visible(running)
        for b in (self.start_btn, self.stop_btn, self.restart_btn):
            b.set_sensitive(not self.working)
        if self.pages.get_visible_child_name() == "Activity":
            text = "\n".join(log_lines(40)) or "Nothing yet."
            buf = self.log_view.get_buffer()
            if text != buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True):
                buf.set_text(text)
        elif self.pages.get_visible_child_name() == "Guide":
            self._show_guide()
        return True

    def _login(self, switch):
        try:
            set_start_at_login(switch.get_active())
        except OSError as err:
            self._say(f"Could not change it: {err.strerror}", problem=True)

    def _find_models(self):
        found = ollama_models(self.cfg["ollama_url"])

        def show():
            if found is None:
                self.ai_state.set_text("Ollama is not running, so the AI can't answer")
            elif self.saved["prompt_model"] not in found:
                self.ai_state.set_text(f"{self.saved['prompt_model']} is not installed")
            else:
                self.ai_state.set_text(f"{self.saved['prompt_model']} \u00b7 ready, on this laptop")
            self.installed = found
            self.setup_btn.set_visible(self.saved["prompt_model"] not in (found or []))
            self.filling = True
            self._show_models()
            self.filling = False
            return False
        GLib.idle_add(show)

    def _show_models(self):
        """The installed models, and those that can be downloaded with one click."""
        there = self.installed or []
        self.models = list(there)
        for m in [name for name, *_ in core.MODELS if self.installed is not None] + [self.cfg["prompt_model"]]:
            if m not in self.models:
                self.models.append(m)
        chosen = self.models.index(self.cfg["prompt_model"])  # before the box is emptied, which changes it
        self.model_box.remove_all()
        for m in self.models:
            self.model_box.append_text(core.model_words(m, there if self.installed is not None else self.models))
        self.model_box.set_active(chosen)
        self._offer()

    def _offer(self):
        """The download button is there when the chosen model isn't."""
        if hasattr(self, "pull_btn"):
            missing = self.installed is not None and self.cfg["prompt_model"] not in self.installed
            self.pull_btn.set_visible(missing or bool(self.pulling))
            self.pull_btn.set_label("Stop" if self.pulling else "Download")
            self.pull_bar.set_visible(bool(self.pulling))
            if not self.pulling:
                self.model_why.set_text("It has to be downloaded once. Then it works offline." if missing else
                                        "Smaller is faster, bigger is smarter.")

    def _pull(self, name=None):
        """Downloads this AI model and uses it from then on, or the one that is chosen. During a download it stops that."""
        if self.pulling:
            self.pulling.cancel()
            return
        use, name, stream = bool(name), name or self.cfg["prompt_model"], d.Stream()
        self.pulling, self.pulled = stream, 0
        self.pull_bar.set_fraction(0)
        self.model_why.set_text(f"Downloading {name}\u2026")
        self._offer()

        def part(x):
            self.pulled = x
            self.pull_bar.set_fraction(min(1, x))
            self.model_why.set_text(f"Downloading {name}\u2026 {x:.0%}")
            return False

        def finish(done, problem):
            self.pulling = None
            self._offer()
            if problem:
                self._say("The download failed. Is Ollama running, and is there internet and room on the disk?", problem=True)
            elif done:
                self._say(f"{name} is ready.", passing=True)
                if use and name != self.saved["prompt_model"]:
                    self._use_model(name)
            threading.Thread(target=self._find_models, daemon=True).start()
            return False

        def work():
            problem, done = None, False
            try:
                done = d.Ollama(self.cfg).pull(name, lambda x: GLib.idle_add(part, x), stream)
            except Exception as err:
                problem = err
                d.log.warning("model download failed: %s", err)
            GLib.idle_add(finish, done, problem)
        threading.Thread(target=work, daemon=True).start()

    def _use_model(self, name):
        """Saves only this. Other changes keep waiting for the user."""
        try:
            write_config({"prompt_model": name})
        except OSError as err:
            self._say(f"Could not save: {err.strerror}", problem=True)
            return
        self.saved["prompt_model"] = self.cfg["prompt_model"] = name
        if is_running():
            self._control("restart")

    # ----- trying it out

    def _new_effects(self):
        if self.effects:
            self.effects.stop()
        self.effects = d.Effects(self.cfg)
        return self.effects

    def _sound(self, name):
        if not self.cfg["sound_volume"]:
            self._say("The sounds are off: move Loudness to the right.", problem=True)
        self._new_effects().play(name)

    def _preview_listening(self, accent="red"):
        if self.popup:
            self.popup.destroy()
        popup = self.popup = d.make_popup(self.cfg, PretendVoice())
        popup.effects = self._new_effects()
        popup.show_state("listening", "Listening\u2026", accent=accent)
        GLib.timeout_add(2800, lambda: self.popup is popup and popup.hide_popup() and False)

    def _preview_answer(self):
        if self.card:
            self.card.destroy()
        card = self.card = d.AnswerCard(self.cfg["prompt_model"], self.cfg["answer_box_position"], self.theme)
        card.effects = self._new_effects()
        gen = card.begin("What will my answers look like?")
        words = ("Just like this. The box waits while the AI **thinks**, then the answer appears.\n\n"
                 + ("" if self.theme.calm else "- Drag the top to move the box\n") + "- Press `Esc` or the cross to close it").split(" ")

        def write(n=1):
            if self.card is card and card.gen == gen:
                if n < len(words):
                    card.feed(gen, " ".join(words[:n]))
                    GLib.timeout_add(70, write, n + 1)
                else:
                    card.finish(gen, " ".join(words), 2)
            return False
        GLib.timeout_add(2200, write)


class PanelApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.voicetools.Panel", flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window, self.guide = None, False

    def do_activate(self):  # a second start only brings the open window to the front
        if self.window is None:
            self.window = Panel(self)
            self.window.show_all()
            self.window._refresh()
            if self.guide:
                self.window.show_guide()
            self.window.connect("destroy", lambda *_: setattr(self, "window", None))
        self.window.present_with_time(Gdk.CURRENT_TIME)


if __name__ == "__main__":
    GLib.set_prgname("voice-tools-panel")
    program = PanelApp()
    program.guide = "guide" in sys.argv[1:]
    sys.exit(program.run(sys.argv[:1]))
