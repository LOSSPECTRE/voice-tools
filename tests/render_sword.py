"""Draw the sword listening box at several moments to one PNG (nothing appears on screen).

    venv/bin/python tests/render_sword.py OUT.png [THEME]
"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dictate as d
import swordart
from dictate import cairo
random.seed(4)

class FakeRecorder:
    level = 0.0
rec = FakeRecorder()
pop = d.SwordPopup(rec, d.themes.THEMES[sys.argv[2] if len(sys.argv) > 2 else "classic"])
clock = [1000.0]
d.time = swordart.time = type("Clock", (), {"time": staticmethod(lambda: clock[0])})  # run faster than real time
shown = [False]
pop.get_visible = lambda: shown[0]
pop.show_all = lambda: shown.__setitem__(0, True)
pop.hide = lambda: shown.__setitem__(0, False)
frames = []

def run(seconds, level=0.0):
    rec.level = level
    for _ in range(round(seconds / 0.02)):
        clock[0] += 0.02
        pop._tick()

def shot():
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pop.W, pop.H)
    pop._draw(None, cairo.Context(surf))
    frames.append(surf)

pop.show_state("listening", "Listening…"); run(0.24); shot()  # halves apart
run(0.2); shot()                                                # nearly together
run(0.1); shot()                                                # they meet
run(0.8, 0.05); shot()                                          # quiet
run(0.6, 0.9); shot()                                           # speaking
pop.show_state("listening", "Ask the AI: listening…", accent=pop.VIOLET); run(0.5, 0.7); shot()
pop.show_state("working", "Transcribing…"); run(0.5); shot()
assert pop.accent == pop.VIOLET
pop.show_state("error", "AI rewrite looked wrong: typed as said"); run(0.8); shot()
pop.hide_popup(); run(0.2); shot()                              # parting
run(0.4); assert not shown[0] and pop.mode == "idle"
pop.show_state("info", "Dictation ready: hold Right Ctrl"); run(1.2); shot()

sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, pop.W * 2, pop.H * ((len(frames) + 1) // 2))
cr = cairo.Context(sheet)
for i, surf in enumerate(frames):
    x, y = pop.W * (i % 2), pop.H * (i // 2)
    cr.set_source_rgb(*((0.93, 0.93, 0.95) if (i // 2) % 2 else (0.16, 0.17, 0.21)))
    cr.rectangle(x, y, pop.W, pop.H); cr.fill()
    cr.set_source_surface(surf, x, y); cr.paint()
sheet.write_to_png(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sword.png")
print("ok", len(frames), "moments")
