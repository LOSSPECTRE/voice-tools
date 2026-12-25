"""Test the macOS and Windows app (desktop.py) with stand-ins for the keys, microphone, AI and internet.
Runs on any system, also without a screen. Needs requirements-desktop.txt.

    python tests/test_desktop.py [OUTDIR]     (draws a few moments as PNGs if OUTDIR is given)
"""
import os, sys, tempfile, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["VOICE_TOOLS_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QColor, QFontDatabase, QImage, QPainter
from PySide6.QtWidgets import QApplication
import core, desktop, pictures, system
OUT = sys.argv[1] if len(sys.argv) > 1 else None
bad = 0


def ok(name, good):
    global bad
    bad += not good
    print(("ok  " if good else "BAD ") + name)


def pump(sec, until=None):
    end = time.time() + (sec * 5 if until else sec)  # GitHub's machines can be slow; stops as soon as it happens
    while time.time() < end and not (until and until()):
        qt.processEvents()
        time.sleep(0.003)


def shot(widget, name):
    if OUT:
        image = QImage(widget.size(), QImage.Format.Format_RGB32)
        image.fill(QColor(41, 43, 54))
        painter = QPainter(image)
        painter.drawPixmap(0, 0, widget.grab())
        painter.end()
        image.save(os.path.join(OUT, name + ".png"))


qt = QApplication([])
QFontDatabase.addApplicationFont(os.path.join(core.HERE, "assets", "fonts", "PirataOne-Regular.ttf"))
keys, typed, sounds = set(), [], []
system.held = lambda: set(keys)
system._type = typed.append
system.play = lambda path, volume: sounds.append(os.path.basename(path))
system.HOTKEYS = {"hotkey": "rightctrl", "prompt_hotkey": "leftctrl+rightctrl"}


class Microphone:
    level, on = 0.6, False
    def start(self): self.on = True
    def stop(self): self.on = False; return np.zeros(16000, np.float32)


app = desktop.App()
app.build_menu()
app.recorder = app.popup.recorder = mic = Microphone()
app.cfg["web_pictures"] = True
said, sent, replies, looked = ["Hello there."], [], [], []
app.transcriber.transcribe = lambda audio: said[0]
app.ollama.preload, app.ollama.is_loaded = lambda: None, lambda: True


def chat(messages, _options, on_text=None, _stream=None):
    sent.append(messages)
    time.sleep(1.0)
    text = replies.pop(0)
    for n in range(5, len(text) + 5, 5):
        on_text(text[:n])
        time.sleep(0.01)
    return text


def find(wanted, _stopped):
    looked.append(wanted)
    image = QImage(600, 400, QImage.Format.Format_RGB32)
    image.fill(QColor(120, 70, 200))
    buffer = QBuffer(); buffer.open(QBuffer.OpenModeFlag.WriteOnly); image.save(buffer, "PNG")
    return {"title": wanted, "about": "a test", "source": "Wikipedia", "data": bytes(buffer.data())}


app.ollama.chat, pictures.find = chat, find
app.keys.start()

keys.add("rightctrl"); pump(0.5)
ok("holding the key records, and shows the red sword", mic.on and app.popup.isVisible() and app.popup.accent == "red")
shot(app.popup, "sword-apart"); pump(0.9); shot(app.popup, "sword")
keys.clear(); let_go = time.time(); pump(1.5, lambda: typed); took = time.time() - let_go; pump(0.1)
ok(f"the words are typed after {took:.1f}s: {typed}", typed == ["Hello there "] and not mic.on)
pump(0.8)
ok("the sword goes away", not app.popup.isVisible() and sounds[:2] == ["sword-join.wav", "sword-part.wav"])
keys.update({"rightctrl", "other"}); pump(0.5)
ok("a shortcut does not record", not mic.on and not app.popup.isVisible())
keys.clear(); pump(0.1); keys.add("rightctrl"); pump(0.5); keys.add("other"); pump(0.1)
ok("another key cancels", not mic.on)
keys.clear(); pump(0.7)

card = app.card
said[0], replies[:] = "What is the tallest animal?", ["The **giraffe**, up to 5.5 metres tall.\n\n- long neck\n- long legs"]
keys.add("rightctrl"); pump(0.4); keys.add("leftctrl"); pump(0.3)
ok("adding Left Ctrl turns it violet", app.popup.accent == "violet" and mic.on)
keys.clear(); pump(3, card.isVisible); pump(0.7)
ok("the box thinks in two halves", card.gap > 20 and card.rush.mood == "think" and card.box.isHidden())
shot(card, "thinking")
heights = {card.tall}
for done in (lambda: not card.busy, lambda: card.gap == 0):
    pump(4, lambda: heights.add(card.tall) or done())
pump(0.3)
ok("then shows the answer", "giraffe" in card.answer and card.gap == 0 and card.box.isVisible() and "box-join.wav" in sounds)
ok(f"and grows with it in {len(heights)} small steps", len(heights) > 5 and card.tall == card.want_tall > min(heights) + 40)
shot(card, "answer")
app.ask("Show me a red panda"); pump(4, lambda: not card.busy); pump(1)
ok("a picture", looked == ["red panda"] and card.picture is not None and card.page.text() == "2 of 2")
shot(card, "picture")
replies[:] = ["PICTURE: Giraffe"]
card.reply.setText("Show me the first one"); card.reply.returnPressed.emit(); pump(5, lambda: not card.busy); pump(0.8)
ok("a typed reply; the AI knows the chat and asks for a picture", looked[-1] == "Giraffe" and len(sent[-1]) == 6)
card.back_btn.click(); card.back_btn.click(); pump(0.2)
ok("back to the first answer", card.page.text() == "1 of 3" and "giraffe" in card.answer)
card.copy_btn.click()
ok("copy gives plain text", qt.clipboard().text().startswith("The giraffe, up to") and "\u2022 long neck" in qt.clipboard().text())
card.minimize(); pump(0.1)
ok("minimize", card.pill.isVisible() and not card.isVisible())
card.pill.click(); pump(0.1)
card.new_btn.click(); pump(0.1)
ok("New chat", not card.turns and card.isVisible() and card.reply.isVisible())
app.ollama.chat, app.ollama.models = lambda *a: (_ for _ in ()).throw(OSError()), lambda: None
app.ask("Hello"); pump(3, lambda: not card.busy); pump(1.2)
ok("without Ollama it says what to do", card.failed and "ollama.com" in card.hint.text() and card.rush.mood == "sad")
shot(card, "no-ollama")
card.close_card(); pump(0.6)
ok("close", not card.isVisible() and not card.timer.isActive())
esc = [True]; system.escape_down = lambda: esc[0]  # a stand-in for the key, on every system
app.ask("Hello"); pump(0.5)
ok("Esc held since before the box opened does nothing", card.isVisible() and not card.closing)
esc[0] = False; pump(0.2); esc[0] = True; pump(0.2); esc[0] = False; pump(0.7)
ok("Esc closes the box, though another window has the keyboard", not card.isVisible() and not card.escape.isActive())
app.save({"theme": "teal"}); app.save({"rush_colour": "gold"})
ok("a new theme is used at once", app.popup.theme.key == card.theme.key == "teal" and app.effects.cfg["theme"] == "teal"
   and card.rush.body == desktop.rush.COATS["gold"][1] and "#A78BFA" not in card.styleSheet())
del sounds[:]
app.popup.show_state("listening"); pump(0.8); app.popup.hide_popup(); pump(0.5)
ok("with its own sounds", len(sounds) == 2)
app.set_option("screen_wave", False)
ok("settings are saved", core.load_config()["screen_wave"] is False)
sys.exit(bool(bad))
