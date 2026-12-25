"""Draw the answer box in each state to PNG files (offscreen, nothing appears on screen).

    venv/bin/python tests/render_answer_box.py OUTDIR [THEME]
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dictate as d
from dictate import Gtk, Gdk, GLib, cairo
OUT = os.path.join(sys.argv[1] if len(sys.argv) > 1 else "/tmp/answer-box-render", "")
os.makedirs(OUT, exist_ok=True)

THEME = d.themes.THEMES[sys.argv[2] if len(sys.argv) > 2 else "classic"]
card = d.AnswerCard("gemma4:e2b-it-qat", theme=THEME)
card.remove(card.content)
off = Gtk.OffscreenWindow()
off.set_name("answer-card")
vis = off.get_screen().get_rgba_visual()
if vis: off.set_visual(vis)
off.set_app_paintable(True)
off.connect("draw", card._clear)
off.add(card.content)
off.show_all()
card.hint.hide()

def pump(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)

def shot(name, bg=(0.23, 0.25, 0.30)):
    pump(1.6)  # let the animations finish
    off.queue_resize(); pump(0.3)
    w, h = off.get_allocated_width(), off.get_allocated_height()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w + 40, h + 40)
    cr = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, w + 40, h + 40)
    g.add_color_stop_rgb(0, *bg); g.add_color_stop_rgb(1, bg[0] * 0.6, bg[1] * 0.6, bg[2] * 0.7)
    cr.set_source(g); cr.paint()
    cr.translate(20, 20)
    card.content.draw(cr)
    surf.write_to_png(OUT + name + ".png")
    print(name, w, "x", h)

# Pretend the box is "shown" so begin() does not try to place a real window
card.get_visible = lambda: True
card.show = lambda: None

card.gap = 50.0
card.begin("what's the difference between f2l and the cross in speedcubing")
card.t0 = time.time() - 0.3
shot("1-thinking")
card.loading(card.gen)
shot("2-loading")

answer = """**F2L** and the **cross** are the first two steps of the CFOP method.

- **Cross**: you solve the four white edges around the white centre, so a "plus" shape forms on the bottom.
- **F2L** (*First Two Layers*): you pair each corner with its edge and insert them together, finishing the bottom two layers.

1. Solve the cross (usually under 8 moves).
2. Do F2L with intuitive pairs, about 7 moves each.

Tip: practise `R U R'` and `F' U' F` until they are automatic."""
g = card.gen
# stream it in like the model does, word by word
words = answer.split(" ")
for i in range(1, len(words), 7):
    card.feed(g, " ".join(words[:i]))
    pump(0.02)
mid = " ".join(words[: len(words) // 2])
card.feed(g, mid); pump(0.1)
shot("3-streaming")
card.finish(g, answer, 7.4)
shot("4-answer")

long_answer = "## Learning F2L\n\n" + "\n".join(
    f"{i}. Step {i}: look ahead while you finish the pair before, and keep turning smoothly so you never stop to search." for i in range(1, 13)) + \
    "\n\n```\nR U R' U' R' F R2 U' R' U' R U R' F'\n```\nThat last one is the T-perm."
card.begin("how do i get faster at f2l give me a long step by step plan")
card.finish(card.gen, long_answer, 21.3)
shot("5-long")

card.begin("what time is it in tokyo")
card.fail(card.gen, "Couldn't reach the AI model.", "Ollama, which runs it, may be stopped. Check with:  systemctl status ollama")
shot("6-error")

card.begin("hello"); card.finish(card.gen, "Hi! How can I help?", 2.1)
card.minimize()
shot("7-pill")

card.begin("tell me a story"); card.feed(card.gen, "Once upon a **time** there"); pump(0.1)
card.expand(); card.stop_writing()
assert not card.busy and card.answer.startswith("Once") and card.copy_btn.get_visible()
shot("8-stopped")

# The pill at the bottom of the screen, in each state
class FakeRecorder:
    level = 0.5
pop = d.Popup(FakeRecorder(), THEME)
pop.rgba = True
pills = [("listening", "Listening…", None), ("listening", "Ask the AI: listening…", pop.VIOLET),
         ("working", "Transcribing…", None), ("info", "Dictation ready: hold Right Ctrl", None),
         ("error", "Microphone not available", None)]
sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 116 * len(pills))
cr = cairo.Context(sheet)
for i, (mode, text, accent) in enumerate(pills):
    pop.mode, pop.accent = mode, accent or pop.RED
    pop.set_text(text)
    pop.cur_w, pop.vis = pop.want_w, 1.0
    pop.t0 = time.time() - 0.4
    pop.levels = [0, 0.05, 0.2, 0.5, 0.8, 0.6, 0.3, 0.1, 0.4, 0.9, 1, 0.7, 0.4, 0.2, 0.5, 0.3, 0.1]
    one = cairo.ImageSurface(cairo.FORMAT_ARGB32, pop.W, pop.H)
    pop._draw(None, cairo.Context(one))
    cr.set_source_rgb(*((0.23, 0.25, 0.30) if i % 2 else (0.93, 0.93, 0.95)))  # on dark and on light
    cr.rectangle(0, 116 * i, 640, 116); cr.fill()
    cr.set_source_surface(one, (640 - pop.W) // 2, 116 * i + 1); cr.paint()
sheet.write_to_png(OUT + "9-bottom-pill.png")
