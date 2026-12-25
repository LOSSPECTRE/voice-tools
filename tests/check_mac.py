"""Tries the parts only a real Mac can show: reading the keys, typing, and leaving the focus alone.
Used by the builds; it presses Right Option and types into its own window for a few seconds.

    python tests/check_mac.py
"""
import os, sys, tempfile, time
os.environ["VOICE_TOOLS_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import Quartz as Q
from AppKit import NSApplication
from PySide6.QtWidgets import QApplication, QLineEdit
import desktop, system
bad = 0


def ok(name, good):
    global bad
    bad += not good
    print(("ok  " if good else "BAD ") + name, flush=True)


def pump(sec, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until():
        qt.processEvents()
        time.sleep(0.005)


def key(code, down, flags):
    event = Q.CGEventCreateKeyboardEvent(None, code, down)
    Q.CGEventSetFlags(event, flags)
    Q.CGEventPost(Q.kCGHIDEventTap, event)


OPTION, COMMAND = Q.kCGEventFlagMaskAlternate | 0x40, Q.kCGEventFlagMaskCommand | 0x10  # the right-hand keys
qt = QApplication([])
print("allowed to type (Accessibility):", system.allowed())
field = QLineEdit()
field.resize(500, 40)
field.show(); field.raise_()
NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
field.activateWindow(); field.setFocus(); pump(1.5)
ok("the test window has the focus", field.hasFocus() and field.isActiveWindow())

system.held(); pump(0.3)
ok("macOS reports the modifier keys", system._tap is not None)
key(58, True, Q.kCGEventFlagMaskAlternate | 0x20); pump(0.3)
ok(f"Left Option is not mistaken for the right one: {system.held()}", system.held() == {"leftalt"})
key(58, False, 0); pump(0.3)
key(61, True, OPTION); pump(0.3)
ok(f"Right Option is seen: {system.held()}", system.held() == {"rightalt"})
key(54, True, OPTION | COMMAND); pump(0.3)
ok(f"and Right Command with it: {system.held()}", system.held() == {"rightalt", "rightcmd"})
key(54, False, OPTION); key(61, False, 0); pump(0.3)
ok(f"nothing is held afterwards: {system.held()}", not system.held())

key(61, True, OPTION); key(0, True, OPTION); pump(0.3)
ok(f"another key with it is noticed: {system.held()}", system.held() == {"rightalt", "other"})
key(0, False, OPTION); key(61, False, 0); pump(0.3)
field.clear()

text = "H\u00e9llo \u201cworld\u201d, it's 5% \U0001F600 ok?"
ok("typing is accepted", system.type_text(text)); pump(1)
ok(f"every character arrives: {field.text()!r}", field.text() == text)


class Microphone:
    level = 0.5
    def start(self): pass
    def stop(self): return np.zeros(16000, np.float32)


system.play = lambda *_: None
app = desktop.App()
app.build_menu()
ok(f"it starts with the Mac keys: {app.cfg['hotkey']}", app.cfg["hotkey"] == "rightalt")
app.recorder = app.popup.recorder = Microphone()
app.transcriber.transcribe = lambda audio: "Typed by voice."
field.clear(); app.keys.start()
key(61, True, OPTION); pump(1.2)
ok("holding the key shows the sword", app.popup.isVisible())
ok("the sword does not take the focus", field.isActiveWindow())
key(61, False, 0); pump(4, lambda: "voice" in field.text()); pump(0.3)
ok(f"letting go types the words: {field.text()!r}", field.text() == "Typed by voice ")
app.ollama.is_loaded = lambda: True
app.ollama.chat = lambda m, o, on, s: (on("Yes."), "Yes.")[1]
app.ask("Does it work?"); pump(2.5)
ok("the answer box does not take the focus", app.card.isVisible() and field.isActiveWindow())
key(53, True, 0); pump(0.3); key(53, False, 0); pump(1.5)
ok("Esc closes it, though another window has the keyboard", not app.card.isVisible() and field.isActiveWindow())
app.shortcuts.start()
CONTROL, LEFT_OPTION = Q.kCGEventFlagMaskControl | 0x1, Q.kCGEventFlagMaskAlternate | 0x20
key(59, True, CONTROL); key(58, True, CONTROL | LEFT_OPTION); pump(0.3)
key(35, True, CONTROL | LEFT_OPTION); pump(0.4)
key(35, False, CONTROL | LEFT_OPTION); key(58, False, CONTROL); key(59, False, 0); pump(1.5)
ok("Control + Option + P opens the control panel", app.panel is not None and app.panel.isVisible())
sys.exit(bool(bad))
