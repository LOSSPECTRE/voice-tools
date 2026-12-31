"""Control panel: settings are read, changed, saved and undone correctly. Uses temporary copies,
so the real config.json, startup entry and running program are left alone.

    venv/bin/python tests/test_panel.py [OUTDIR for pictures of the pages [THEME]]
"""
import json
import os
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import panel
from panel import E, Gdk, Gtk, cairo, d

tmp = tempfile.mkdtemp()
panel.CONFIG = os.path.join(tmp, "config.json")
panel.AUTOSTART = os.path.join(tmp, "autostart", "voice.desktop")
START = {"hotkey": "rightctrl", "my_own_setting": 5, "engine": "parakeet"}
json.dump(START, open(panel.CONFIG, "w"))
d.load_config = lambda: {**d.DEFAULTS, **panel.read_config()}
asked, state = [], {"on": True}
panel.control = lambda action: asked.append(action) or state.update(on=action != "stop") or True
panel.is_running = lambda: state["on"]
panel.is_ready = lambda: state["on"]
panel.ollama_models = lambda url: ["gemma4:e2b-it-qat", "qwen3:4b"]
bad = 0


def ok(name, value):
    global bad
    bad += not value
    print(("ok  " if value else "BAD ") + name)


def pump(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.004)


def on_disk():
    return json.load(open(panel.CONFIG))


def press(w, names):
    for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
        for n in names:
            w._on_key(None, SimpleNamespace(type=kind, hardware_keycode=getattr(E, "KEY_" + n.upper()) + 8))


# Without a window
panel.set_start_at_login(True)
ok("start at login on", panel.starts_at_login() and "dictate.py" in open(panel.AUTOSTART).read())
panel.set_start_at_login(False)
ok("start at login off", not panel.starts_at_login() and open(panel.AUTOSTART).read().count("autostart-enabled".title().replace("-E", "-e")) == 1)
ok("same key twice is refused", panel.check_keys({"hotkey": "f9", "prompt_hotkey": "f9"}) is not None)
ok("unknown key is refused", panel.check_keys({"hotkey": "nokey", "prompt_hotkey": ""}) is not None)
ok("usual keys are fine", panel.check_keys({"hotkey": "rightctrl", "prompt_hotkey": "leftctrl+rightctrl"}) is None)

app = panel.PanelApp()
app.set_application_id(None)
app.register(None)
w = panel.Panel(app)
w.show_all()
w._refresh()
pump(0.8)
ok("opening changes nothing", not w._changes() and on_disk() == START and not w.bar.get_reveal_child())
ok("shows that it runs", "ready" in w.state.get_text() and w.stop_btn.get_visible() and not w.start_btn.get_visible())
ok("lists the AI models", len(w.model_box.get_model()) == 2 + sum(m[0] not in ("gemma4:e2b-it-qat", "qwen3:4b") for m in panel.core.MODELS) and "ready" in w.ai_state.get_text())

if len(sys.argv) > 1:
    if len(sys.argv) > 2:
        w._set("theme", sys.argv[2])
    for i in range(6):
        row = w.side.get_row_at_index(i)
        w.side.select_row(row)
        pump(0.4)
        shots = []

        def draw(_w, _cr):
            if not shots:
                shots.append(1)
                s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w.get_allocated_width(), w.get_allocated_height())
                w.get_child().draw(cairo.Context(s))
                s.write_to_png(os.path.join(sys.argv[1], f"panel-{i}.png"))
        handler = w.connect_after("draw", draw)
        w.queue_draw()
        pump(0.15)
        w.disconnect(handler)

w._undo()
w._set("sound_volume", 0.3)
w._set("listening_style", "pill")
pump(0.4)
ok("asks to save", w.bar.get_reveal_child() and w.save_btn.get_sensitive() and on_disk() == START)
w._undo()
pump()
ok("undo", not w._changes() and not w.bar.get_reveal_child())
w._set("sound_volume", 0.3)
w._save()
pump(1.2)
ok("saved, own settings kept", on_disk() == {**START, "sound_volume": 0.3})
ok("restarted once", asked == ["restart"] and not w.working)

w._set("prompt_hotkey", "rightctrl")
ok("clashing keys can't be saved", not w.save_btn.get_sensitive())
w._save()
ok("and are not", "prompt_hotkey" not in on_disk())
w._undo()


def buttons(widget):
    if isinstance(widget, Gtk.Button) and (widget.get_label() or "").startswith("Press keys"):
        yield widget
    elif isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from buttons(child)


first, second, third = buttons(w.pages)
first.clicked()
press(w, ["a"])
ok("a letter is refused as key", w.cfg["hotkey"] == "rightctrl" and w.capture is None)
first.clicked()
press(w, ["f9"])
ok("pressed key is taken", w.cfg["hotkey"] == "f9")
second.clicked()
press(w, ["leftalt", "rightctrl"])
ok("pressed keys together", w.cfg["prompt_hotkey"] == "leftalt+rightctrl")
third.clicked()
press(w, ["leftctrl", "leftalt", "k"])
ok("keys for the panel", w.cfg["panel_hotkey"] == "leftctrl+leftalt+k" and w.save_btn.get_sensitive())
third.clicked()
press(w, ["leftctrl", "leftalt"])
ok("the panel needs a letter too", not w.save_btn.get_sensitive())
w._set("panel_hotkey", "ctrl+alt+p")
second.clicked()
press(w, ["esc"])
ok("Esc cancels", w.cfg["prompt_hotkey"] == "leftalt+rightctrl" and w.capture is None)
w._undo()
ok("undo keys", not w._changes())

w._control("stop")
pump(0.5)
ok("stop", asked[-1] == "stop" and w.start_btn.get_visible() and "off" in w.state.get_text())
w._set("trailing_space", False)
w._save()
pump(0.5)
ok("saving while stopped does not start it", asked[-1] == "stop" and on_disk()["trailing_space"] is False)

open(panel.CONFIG, "w").write("{broken")
panel.write_config({"engine": "whisper"})
ok("broken file is kept aside", on_disk() == {"engine": "whisper"} and os.path.exists(panel.CONFIG + ".broken"))

w.cfg["sound_volume"] = 0
w._preview_listening()
w._preview_answer()
pump(6)
ok("previews", w.card.answer.startswith("Just like this") and not w.card.busy and not w.popup.get_visible())
escape = SimpleNamespace(type=Gdk.EventType.KEY_PRESS, keyval=Gdk.KEY_Escape, hardware_keycode=9)
ok("Esc closes the preview", w._on_key(None, escape) and w.card.closing and not w._on_key(None, escape))


def colour():
    return w.side.get_style_context().get_background_color(Gtk.StateFlags.NORMAL).to_string()


w._set("theme", "classic")
before = colour()
for theme in panel.themes.THEMES.values():
    w._set("theme", theme.key)
    pump(0.1)
    ok(f"theme {theme.key}: panel, sounds and Rush follow", w.theme.key == theme.key and w.theme.rush == theme.rush and (theme.calm or w.art and os.path.exists(
           os.path.join(d.HERE, "assets", "sword-red.png" if theme.item == "sword" else theme.item + ".png")))
       and (theme.key == "classic") == (colour() == before)
       and all((os.sep + ("calm" if theme.calm else theme.key) + os.sep in w.theme.sound(n)) != (theme.key == "classic")
               for n in ("sword-join", "sword-part", "box-join")))
ok("each theme has an item of its own", len({t.item + t.calm for t in panel.themes.THEMES.values()}) == len(panel.themes.THEMES))
w._set("panel_colours", "frost")
ok("the panel can wear another theme", w.look.key == "frost" and w.theme.key == "sand" and not w.look.light)
w._set("listening_style", "sword")
w._preview_listening()
w._preview_answer()
pump(0.6)
ok("a calm theme has a small box, and an answer box in one piece",
   isinstance(w.popup, d.MinimalPopup) and w.popup.mode == "listening" and w.card.art is None and not w.card.apart and w.card.gap == 0)
ok("it is glass: a drop at the top edge of the screen while Rush thinks", w.card.drop.where == "hang" and w.card.get_position()[1] == w.card.bar
   and (not w.card.bar or w.card.brim.get_visible()))
light = w.popup.light
ok("the lower half of the screen's edge lights up", light.on and light.shown > 0 and all(s.get_visible() for s in light.windows)
   and min(y for _x, y, _w, _h in light.strips) * 2 >= max(y + h for _x, y, _w, h in light.strips) - 1)
pump(4)
ok("the drop becomes a tile with the answer", w.card.drop.spread(w.card.WIDTH) and not w.card.content.get_above_child())
ok("and goes out again, with nothing over the rest of the screen", w.card.answer and w.card.gap == 0 and w.effects.window is None
   and not any(s.get_visible() for s in light.windows))
w._set("screen_wave", False)
w._preview_listening()
pump(0.2)
ok("the switch for the screen effect turns it off", not w.popup.light.on)
w._set("screen_wave", True)
w.card.close_card()
pump(1.5)
ok("and flows back into the edge", not w.card.get_visible() and not (w.card.brim and w.card.brim.get_visible()))
w._set("panel_text", 1.3)
ok("and bigger letters", w.text == 1.3)
w.gallery["teal"].clicked()
ok("a click on a picture chooses the theme", w.cfg["theme"] == "teal" and w.gallery["teal"].get_style_context().has_class("chosen")
   and not w.gallery["classic"].get_style_context().has_class("chosen"))
w._set("rush_colour", "pink")
ok("Rush can have his own colour", w.theme.rush == "pink")
w._undo()
pump(0.1)
ok("undo brings the old theme back", w.theme.key == "classic" and w.theme.rush == "violet" and colour() == before)

# New versions
panel.updates.FILE = os.path.join(os.path.dirname(panel.CONFIG), "updates-test.json")


def newest(version):
    json.dump({"checked": time.time(), "version": version, "news": "Rush answers <b>sooner</b> & better."}, open(panel.updates.FILE, "w"))
    w._refresh(); pump(0.2)


w.side.select_row(w.side.get_row_at_index(0)); w._refresh()
ok("no news, no notice", not w.news_box.get_visible())
newest(panel.updates.VERSION); ok("this version is not news", not w.news_box.get_visible())
newest("99.0.1"); ok("a newer one is shown", w.news_box.get_visible() and "99.0.1" in w.news_title.get_text() and "&" in w.news.get_text())
if len(sys.argv) > 1:
    pump(0.6)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w.get_allocated_width(), w.get_allocated_height())
    w.get_child().draw(cairo.Context(surface))
    surface.write_to_png(os.path.join(sys.argv[1], "news.png"))
w._set("update_check", False); w._refresh(); ok("switched off, no notice", not w.news_box.get_visible()); w._undo()
os.remove(panel.updates.FILE); w._refresh()

# The guide: from nothing to everything
guide = panel.guide
program, models = [None], [None]
guide.ollama_program, guide.memory, guide.room = lambda: program[0], lambda: 16.0, lambda: 50.0
panel.ollama_models = lambda url: models[0]
panel.LOG = os.path.join(os.path.dirname(panel.CONFIG), "guide-test.log")
row = lambda key: next(s for s in w.guide_now if s["key"] == key)
tell = lambda line: open(panel.LOG, "a").write("2026-12-26 10:00:00,000 INFO " + line + "\n")


def draw(name):
    if len(sys.argv) > 1:
        pump(0.5)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w.get_allocated_width(), w.get_allocated_height())
        w.get_child().draw(cairo.Context(surface))
        surface.write_to_png(os.path.join(sys.argv[1], name + ".png"))


state["on"] = True; w._find_models(); w.show_guide(); pump(0.4); w._refresh()
ok("the guide starts with what is missing", row("speech")["done"] and not row("dictate")["done"] and row("ollama")["buttons"][0][1] == "get ollama"
   and w.setup_btn.get_visible())
draw("guide-start")
tell("1.7s of audio -> 12 characters in 0.50s"); models[0] = []; w._refresh(); pump(0.5); w._refresh()
ok("it notices dictation and Ollama", row("dictate")["done"] and row("ollama")["done"] and len(row("model")["buttons"]) == 2)
draw("guide-model")


def pull(self, name, on_part, stream=None):
    for x in (0.2, 0.6, 1):
        on_part(x); time.sleep(0.4)
    models[0] = [name]
    return True


d.Ollama.pull = pull
w._set("sound_volume", 0.5)
w.guide_rows["model"][3][1].clicked(); pump(0.6); w._refresh()
ok("the download shows how far it is", "60%" in row("model")["title"]); draw("guide-download")
pump(1.6); w._refresh()
ok("the small model is used at once", on_disk()["prompt_model"] == guide.SMALL == w.saved["prompt_model"] and row("model")["done"])
ok("other changes still wait", w._changes() == {"sound_volume": 0.5})
tell("answer: 12 words in 9.0s (first word after 2.0s)"); w._refresh()
ok("then everything is ready", "Everything" in w.guide_words.get_text() and all(s["done"] for s in w.guide_now)); draw("guide-done")
say = lambda **kw: guide.steps({**d.DEFAULTS, **kw.pop("cfg", {})}, (True, "", None, ()), True, False, kw.pop("models", []), **kw)
guide.room = lambda: 3.0
ok("a full disk is offered only the small model", [b[1] for b in say()[3]["buttons"]] == ["download small"])
guide.memory, guide.room = lambda: 5.0, lambda: 50.0
ok("little memory: the small model first", [b[1] for b in say()[3]["buttons"]] == ["download small", "download"])
ok("no key for the AI, no step for it", all(s["key"] != "ask" for s in say(cfg={"prompt_hotkey": ""})))
w._undo(); w._preview_answer()
pump(2.5)
w.destroy()  # in the middle of a preview
pump(0.5)
sys.exit(1 if bad else 0)
