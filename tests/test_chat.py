"""Test the chat in the answer box in a real window, with a stand-in for the AI and the internet.

    venv/bin/python tests/test_chat.py [OUTDIR]     (draws a few moments as PNGs if OUTDIR is given)
"""
import os, sys, time
os.environ.setdefault("GDK_BACKEND", "x11")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dictate as d
from dictate import Gtk, GdkPixbuf, cairo
OUT = sys.argv[1] if len(sys.argv) > 1 else None
bad = 0


def ok(name, good):
    global bad
    bad += not good
    print(("ok  " if good else "BAD ") + name)


def pump(sec, until=lambda: False):
    end = time.time() + sec
    while time.time() < end and not until():
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.003)


def shot(name):
    if OUT:
        w, h = c.get_size()
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(s)
        cr.set_source_rgb(0.16, 0.17, 0.21)
        cr.paint()
        c.content.draw(cr)
        s.write_to_png(os.path.join(OUT, name + ".png"))


app = d.App()
app.cfg["web_pictures"], app.effects.volume = True, 0
app.ollama.is_loaded = lambda: True
sent, replies, looked = [], [], []


def chat(messages, _options, on_text=None, _stream=None):
    sent.append(messages)
    text = replies.pop(0)
    for n in range(3, len(text) + 3, 3):
        on_text(text[:n])
    return text


def find(wanted, _stopped):
    looked.append(wanted)
    if "nothing" in wanted:
        return None
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 600, 400)
    pb.fill(0x7744CCFF)
    return {"title": wanted, "about": "a test", "source": "Wikipedia", "data": pb.save_to_bufferv("png", [], [])[1]}


app.ollama.chat, d.pictures.find = chat, find


def ask(question, *answers):
    replies[:] = answers
    app.ask(question)
    pump(0.2)
    pump(4, lambda: not app.card.busy)
    pump(1.2)


ask("Show me a Rubik's Cube")
c = app.card
ok("a thing is shown without the word picture", looked == ["Rubik's Cube"] and c.picture and not sent)
ask("Who invented it?", "**Ernő Rubik**, a Hungarian professor, in 1974.")
ok("the AI knows the chat", [m["content"] for m in sent[-1][1:]] ==
   ["Show me a Rubik's Cube", "PICTURE: Rubik's Cube", "Who invented it?"])
ok("reply field, New chat, Copy and arrows", all(w.get_visible() for w in (c.reply_row, c.new_btn, c.copy_btn, c.pages))
   and c.page.get_text() == "2 of 2")
ok("the box did not get wider or take the focus", c.get_size()[0] == c.WIDTH + 2 * (c.PAD + c.SIDE) and not c.is_active())
shot("chat-2")
ask("Show me him", "PICTURE: Ernő Rubik")
ok("the AI can ask for a picture", looked[-1] == "Ernő Rubik" and c.picture and c.page.get_text() == "3 of 3")
shot("chat-3")
seen, feed = [], c.feed
c.feed = lambda gen, text: (seen.append(text), feed(gen, text))
ask("Put a lion on the screen", "I can show you a lion.\n\nPICTURE: Lion")
ok("also after a sentence, and the note itself is never shown", looked[-1] == "Lion" and c.picture
   and seen and not any("PICTURE" in s for s in seen))
c.feed = feed
c.turns.pop(); c._view(2); pump(0.6)
c.back_btn.clicked(); pump(0.6)
ok("back to an earlier answer", c.question.get_text() == "Who invented it?" and c.body.get_visible_child_name() == "answer"
   and not c.picture and c.page.get_text() == "2 of 3")
c.back_btn.clicked(); pump(0.6)
ok("back to the first picture", c.picture is not None and not c.back_btn.get_sensitive() and c.next_btn.get_sensitive())
replies[:] = ["Paris is the capital."]
c.reply.set_text("  And the capital of France? "); c.reply.emit("activate"); pump(0.2); pump(4, lambda: not c.busy); pump(1)
ok("a typed reply goes on at the end", c.page.get_text() == "4 of 4" and c.answer.startswith("Paris") and c.reply.get_text() == ""
   and len(sent[-1]) == 8)
ask("Show me a nothing burger", "It means something unimportant.")
ok("no picture: the AI answers instead", looked[-1] == "nothing burger" and not c.failed and c.answer.startswith("It means"))
c.turns += [{"question": "q" * 50, "text": "t" * 5000, "footer": "", "picture": None, "pixbuf": None}] * 9
ok("a long chat is trimmed", 0 < sum(len(m["content"]) for m in c.history()) <= 3000 and c.history()[0]["role"] == "user")
c.minimize(); pump(0.4)
ask("And now?", "Still here.")
ok("minimized: the chat goes on", c._shows_box() and len(sent[-1]) > 2)
c.new_btn.clicked(); pump(0.6); shot("chat-new")
ok("New chat", not c.turns and not c.pages.get_visible() and not c.new_btn.get_visible() and c.reply_row.get_visible())
ask("Hello", "Hi!")
ok("the old chat is forgotten", len(sent[-1]) == 2)
c.close_card(); pump(0.6)
ask("Hello again", "Hi again!")
ok("closing the box forgets the chat too", len(sent[-1]) == 2 and c.get_visible())


def key(code, *also):  # what the keyboard would tell
    for down in (1, 0):
        for k in (*also, code):
            app.hotkey._handle(k, down)
    pump(0.8)


ESC = d.E.KEY_ESC
key(ESC, d.E.KEY_LEFTSHIFT)
ok("Shift+Esc leaves the box alone", c.get_visible())
c.minimize(); pump(0.4); key(ESC)
ok("so does Esc while it is minimized", c.get_visible() and c.home)
c.expand(); pump(0.2); key(ESC)
ok("Esc closes the box, though another window has the keyboard", not c.get_visible() and not c.turns)
key(ESC)
ok("Esc again does nothing", not c.get_visible())
opened = []
app.hotkey.shortcuts = {"ctrl+alt+p": (d.parse_hotkey("ctrl+alt+p"), lambda: opened.append(1))}
key(d.E.KEY_P, d.E.KEY_LEFTCTRL, d.E.KEY_RIGHTALT)
ok("Ctrl+Alt+P opens the panel, on either side", opened == [1])
key(d.E.KEY_P, d.E.KEY_LEFTCTRL); key(d.E.KEY_P, d.E.KEY_LEFTCTRL, d.E.KEY_LEFTALT, d.E.KEY_LEFTSHIFT)
ok("other shortcuts with P don't", opened == [1])
sys.exit(bool(bad))
