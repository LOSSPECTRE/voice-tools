"""Test the control panel of the macOS and Windows app (desktop_panel.py) on temporary settings, with
stand-ins for the keys, sounds, microphone, speech model and Ollama. Runs on any system, also without a
screen. Needs requirements-desktop.txt.

    python tests/test_desktop_panel.py [OUTDIR]     (draws every page as a PNG if OUTDIR is given)

Its parts don't need each other, so they run at the same time. PART=saving runs only that one.
"""
import faulthandler, json, os, subprocess, sys, tempfile, time
faulthandler.enable()  # a crash says where
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["VOICE_TOOLS_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFontDatabase, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
import core, desktop, system
OUT = sys.argv[1] if len(sys.argv) > 1 else None
START = {"hotkey": "rightctrl", "my_own_setting": 5, "engine": "parakeet"}
bad = 0


def ok(name, good):
    global bad
    bad += not good
    print(("ok  " if good else "BAD ") + name, flush=True)


def pump(sec, until=None):
    end = time.time() + (sec * 5 if until else sec)  # GitHub's machines can be slow; stops as soon as it happens
    while time.time() < end and not (until and until()):
        qt.processEvents()
        time.sleep(0.003)


def shot(widget, name):
    if OUT:
        image = QImage(widget.size() * widget.devicePixelRatio(), QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(widget.devicePixelRatio())
        image.fill(QColor(41, 43, 54))
        painter = QPainter(image)
        painter.drawPixmap(0, 0, widget.grab())
        painter.end()
        image.save(os.path.join(OUT, name + ".png"))


def on_disk():
    with open(desktop.CONFIG) as f:
        return json.load(f)


keys, typed, sounds, asked, loads = set(), [], [], [], []
installed, may = [["gemma4:e2b-it-qat", "qwen3:4b"]], {"type": True}
system.held = lambda: set(keys)
system._type = typed.append
system.play = lambda path, volume: sounds.append((os.path.basename(path), round(volume, 2)))
system.HOTKEYS = {"hotkey": "rightctrl", "prompt_hotkey": "leftctrl+rightctrl"}
system.KEYS, system.AI_KEYS = ["rightctrl", "leftctrl"], ["leftctrl+rightctrl", "rightalt", ""]
system.allowed, system.microphone = lambda ask=False: may["type"], lambda: True
system.open_privacy, system.in_dock, system.on_reopen = asked.append, lambda on: None, lambda do: None
system.colour_title = lambda win_id, colour: None
core.Ollama.models = lambda self: installed[0]
core.Ollama.preload, core.Ollama.is_loaded = lambda self: None, lambda self: True


def load(transcriber):
    loads.append(transcriber.cfg["engine"])
    time.sleep(0.2)
    transcriber.model = "a model"
    transcriber.transcribe = lambda audio: "Hello there."
    transcriber.ready.set()


core.Transcriber.load = load


class Microphone:
    level, on = 0.6, False
    def start(self): self.on = True
    def stop(self): self.on = False; return np.zeros(16000, np.float32)


def start():
    """The running app, its control panel (open, and done with looking around) and the microphone."""
    with open(desktop.CONFIG, "w") as f:
        json.dump(START, f)
    app = desktop.App()
    app.recorder = app.popup.recorder = Microphone()
    app.run()
    ok("it starts without the panel", app.panel is None and not app.first_start)
    [a for a in app.menu.actions() if a.text().startswith("Control panel")][0].trigger()
    p = app.panel
    pump(2, lambda: p.rush.mood == "done" and "is ready" in p.state.text())
    return app, p, app.recorder


def hold(mic, key):
    """Holds only this key until it listens, and long enough to count. Does it listen?"""
    keys.clear(); pump(0.1); keys.add(key); pump(1, lambda: mic.on); pump(0.3)
    return mic.on


def pages():
    app, p, _ = start()
    ok("the menu opens it, and that changes nothing",
       p.isVisible() and on_disk() == START and not p._changes() and not p.bar.height())
    ok("it says that dictation is ready",
       "Dictation is ready" in p.state.text() and p.state_why.text() == f"Hold {system.label('rightctrl')} and speak.")
    ok("it knows the AI models", "ready" in p.ai_state.text() and p.model_box.count() == 2 + sum(m[0] not in installed[0] for m in core.MODELS))
    import updates
    line = app.update_line
    ok("no news, no notice", p.news_box.isHidden() and not line.isVisible())
    with open(updates.FILE, "w") as f:
        json.dump({"checked": time.time(), "version": "99.0.1", "news": "Rush answers <b>sooner</b>."}, f)
    p._refresh(); app._look_around()
    ok("a newer version is shown", not p.news_box.isHidden() and "99.0.1" in p.news_title.text() and "99.0.1" in line.text() and line.isVisible())
    pump(1.5 if OUT else 0); shot(p, "news")
    p._set("update_check", False); p._refresh(); ok("not when it is switched off", p.news_box.isHidden()); p._undo()
    os.remove(updates.FILE)
    pump(1.5 if OUT else 0)
    for i, page in enumerate(p.PAGES):
        p.side.group.button(i).click(); pump(1.0 if OUT else 0.3)
        ok("page " + page, p.pages.currentIndex() == i)
        shot(p, f"panel-{i}-{page.split()[0].lower()}")
    p.close()
    os.remove(desktop.CONFIG)
    new = desktop.App(); new._started()
    ok("the very first start opens the panel", new.first_start and new.panel.isVisible() and new.panel.PAGES[new.panel.pages.currentIndex()] == "Guide")
    new.panel.close()


def saving():
    app, p, mic = start()
    p._set("sound_volume", 0.3); pump(1, lambda: p.bar.height() == 58)
    ok("a change asks to be saved",
       p.bar.height() == 58 and p.save_btn.isEnabled() and on_disk() == START and app.cfg["sound_volume"] == 0.9)
    shot(p, "panel-unsaved")
    p.undo_btn.click(); pump(1, lambda: not p.bar.height())
    ok("undo", not p._changes() and not p.bar.height())
    p._set("sound_volume", 0.3); p._set("key_delay_ms", 8); p.save_btn.click()
    ok("saved, and other settings are kept", on_disk() == {**START, "sound_volume": 0.3, "key_delay_ms": 8})
    ok("the app uses it at once", app.effects.cfg["sound_volume"] == 0.3 and system.pause == 0.008 and loads == ["parakeet"])
    app.switches["sound_volume"].trigger()
    ok("a switch in the menu shows here too", app.cfg["sound_volume"] == 0 and p.cfg["sound_volume"] == 0 and not p._changes())
    p._set("sound_volume", 0.5); p._save()
    ok("and the other way around", app.switches["sound_volume"].isChecked())
    write, desktop.write_config = desktop.write_config, lambda changes: (_ for _ in ()).throw(OSError(28, "No space left"))
    app.switches["sound_volume"].trigger(); p._set("sound_volume", 0.1); p._save()
    ok("a full disk changes nothing, and it says so",
       app.cfg["sound_volume"] == 0.5 and app.switches["sound_volume"].isChecked() and "No space" in p.message.text())
    desktop.write_config = write; p._undo()
    listens = hold(mic, "rightctrl"); p._set("screen_wave", False); p._save()
    ok("saving while it listens ends that", listens and not mic.on and not app.recording)
    ok("and the next time it listens again", hold(mic, "rightctrl"))
    keys.clear(); pump(2, lambda: typed and not app.busy)
    p.pause_btn.click(); keys.add("rightctrl"); pump(0.5)
    ok("paused: the key does nothing", not mic.on and "paused" in p.state.text() and not p.resume_btn.isHidden())
    p.resume_btn.click()
    ok("resumed: it works again", hold(mic, "rightctrl"))
    keys.clear(); pump(2, lambda: len(typed) == 2)
    with open(desktop.CONFIG, "w") as f:
        f.write("{broken")
    app.save({"screen_wave": True})
    ok("a broken file is kept aside", on_disk() == {"screen_wave": True} and os.path.exists(desktop.CONFIG + ".broken"))
    fine = {"language": None, "prompt_keep_alive": -1, "answer_box_position": {"right": 60, "top": 0}, "sound_volume": 0}
    odd = {"key_delay_ms": None, "start_delay_seconds": "x", "hotkey": 5, "prompt_model": None, "answer_instructions": []}
    with open(desktop.CONFIG, "w") as f:
        json.dump({**fine, **odd}, f)
    other = desktop.App(); other.open_panel()
    ok("settings that can't work get their usual value", other.cfg == {**core.DEFAULTS, **fine} and other.panel.isVisible())
    other.panel.close()


def choosing_keys():
    app, p, mic = start()
    p.side.group.button(4).click(); pump(0.3)
    dictate, ask = [b for b in p.findChildren(QPushButton) if b.text().startswith("Press keys")]

    def press(button, *names):
        button.click()
        for name in names:
            keys.add(name); pump(0.2, lambda: not p.capture or name in p.capture["held"])
        keys.clear(); pump(1, lambda: p.capture is None)

    press(dictate, "leftctrl", "leftalt")
    ok("pressed keys are taken", set(p.cfg["hotkey"].split("+")) == {"leftctrl", "leftalt"} and not mic.on)
    press(ask, "rightalt")
    ok("also for the AI", p.cfg["prompt_hotkey"] == "rightalt")
    press(ask, "leftctrl", "leftalt")
    ok("the same keys twice can't be saved", not p.save_btn.isEnabled() and "different" in p.message.text())
    p._save()
    ok("and are not", "prompt_hotkey" not in on_disk())
    pump(0.4 if OUT else 0); shot(p, "panel-clash")
    press(ask, "leftctrl", "other")
    ok("a letter with them is refused", "letters" in p.message.text())
    press(ask, "leftshift")
    ok("Shift alone is refused", "Shift" in p.message.text())
    ask.click(); QTest.keyClick(p, Qt.Key.Key_Escape)
    ok("Esc stops choosing", p.capture is None and app.keys.isActive())
    p._undo(); pump(0.1)
    real, down = system._down, set(); system._down = lambda code: code in [{**system.CODES, **system.PLAIN}[name] for name in down]
    p.close(); down |= {"leftctrl", "rightalt"}; pump(0.1); down.add("p"); pump(1, p.isVisible)
    ok("Ctrl+Alt+P opens the panel", p.isVisible())
    p.close(); down |= {"leftshift"}; down.discard("p"); pump(0.1); down.add("p"); pump(0.2)
    ok("with Shift too it is another shortcut", not p.isVisible())
    system._down = real; p.open()
    app.save({"names": ["Losspectre"]})
    ok("new names are used at once", app.transcriber.names.fix("ask loss spectre") == "ask Losspectre"); p._undo()
    listens = hold(mic, "rightctrl"); dictate.click()
    ok("choosing while it listens ends that", listens and not mic.on and not app.recording)
    keys.clear(); QTest.keyClick(p, Qt.Key.Key_Escape)
    press(dictate, "rightalt"); p._save()
    ok("the new key works without a restart", hold(mic, "rightalt") and app.popup.isVisible())
    keys.clear(); pump(2, lambda: typed)
    ok(f"and types: {typed}", typed == ["Hello there "])


def what_the_first_version_ignored():
    app, p, mic = start()
    p._set("listening_style", "pill"); p._set("save_last_recording", True); p._save(); pump(0.1)
    hold(mic, "rightctrl")
    ok("the plain listening box",
       isinstance(app.popup, desktop.Pill) and app.popup.isVisible() and app.popup.text == "Listening\u2026")
    app.popup.levels = [abs(np.sin(i)) for i in range(app.popup.BARS)]
    shot(app.popup, "pill-listening")
    keys.clear(); pump(2, lambda: typed)
    ok("the last recording is kept if wanted", os.path.exists(os.path.join(core.DATA, "last-recording.wav")))
    for mode, words in (("working", "Transcribing\u2026"), ("info", "Didn't catch that"), ("error", "Microphone not available")):
        app.popup.show_state(mode, words); pump(0.8 if OUT else 0.1); shot(app.popup, "pill-" + mode)
    app.popup.hide_popup(); pump(1, lambda: not app.popup.isVisible())
    ok("and the box goes away", not app.popup.isVisible())
    screen = qt.primaryScreen().geometry()
    p._set("answer_box_position", {"right": 60, "top": 140}); p._save()
    app.ollama.chat = lambda messages, options, on_text, stream: "Yes."
    app.ask("Does it open on the right?"); pump(2, lambda: not app.card.busy)
    edge = app.card.mapToGlobal(QPoint(app.card.box.x() + app.card.box.width(), app.card.box.y()))
    ok("the answer box opens where it should", screen.width() - edge.x() == 60 and edge.y() == 140)
    app.card.close_card()
    app.ollama.rewrite = lambda *a: (_ for _ in ()).throw(OSError())
    ok("without the AI, a tidy prompt becomes the words as said", app._tidy_prompt("Say it")[0] == "Say it")


def models():
    app, p, _ = start()
    p._set("engine", "whisper"); p._save()
    ok("another engine is loaded at once", "One moment" in p.state.text())
    pump(2, lambda: "is ready" in p.state.text())
    ok("and is ready soon", loads == ["parakeet", "whisper"] and "is ready" in p.state.text())
    app.transcriber.downloading, app.transcriber.progress = True, lambda: 0.43
    pump(2, lambda: "43%" in p.state.text() and "43%" in app.state.text()); pump(1 if OUT else 0)
    ok("the download shows how far it is", "43%" in p.state.text() and p.progress.isVisible() and "43%" in app.state.text())
    shot(p, "panel-download")
    app.transcriber.downloading = False; pump(1, lambda: not p.progress.isVisible())
    ok("until it is done", not p.progress.isVisible())
    if system.MAC:
        may["type"] = False; pump(1, p.allow_btn.isVisible)
        ok("a missing permission is shown", p.allow_btn.isVisible() and "Not allowed" in p.state.text())
        shot(p, "panel-permission")
        p.allow_btn.click()
        ok("and opens the right page", asked == ["Accessibility"])
        may["type"] = True
    installed[0] = ["gemma3:4b"]; p._find_models(); pump(1, lambda: p.rush.mood == "sad")
    ok("an AI model that is not installed", "not installed" in p.ai_state.text() and p.pull_btn.text() == "Download" and not p.pull_btn.isHidden())
    def pull(self, name, on_part, stream=None):
        for x in (0.2, 0.6, 1):
            on_part(x); time.sleep(0.15)
        installed[0] = installed[0] + [name]
        return True
    core.Ollama.pull = pull
    p._pull(); pump(1, lambda: "60%" in p.model_why.text()); ok("a download shows how far it is", "60%" in p.model_why.text() and p.pull_btn.text() == "Stop")
    pump(2, lambda: p.rush.mood == "done"); ok("and then the model is there", p.rush.mood == "done" and p.pull_btn.isHidden())
    installed[0] = ["gemma3:4b"]; p._find_models(); pump(1, lambda: p.rush.mood == "sad")
    p.side.group.button(3).click(); pump(1.2 if OUT else 0.3); shot(p, "panel-no-model")
    p.model_box.setCurrentIndex(0); p._save(); pump(1, lambda: p.rush.mood == "done")
    ok("choose one that is", app.ollama.model == "gemma3:4b" and "ready" in p.ai_state.text() and "gemma3" in app.card.model_name)
    installed[0] = None; p._find_models(); pump(1, lambda: p.rush.mood == "sad")
    ok("no Ollama", "not running" in p.ai_state.text())


def trying_it_out():
    app, p, _ = start()
    p._set("listening_style", "pill"); p._set("sound_volume", 0.5)
    p._preview_listening(); p._preview_answer(); pump(1, lambda: p.popup.vis == 1)
    ok("the previews use what is not saved yet",
       isinstance(p.popup, desktop.Pill) and p.popup.isVisible() and isinstance(app.popup, desktop.Sword))
    pump(3, lambda: not p.card.busy and not p.popup.isVisible())
    ok("they end by themselves", p.card.answer.startswith("Just like this") and not p.popup.isVisible())
    ok("with sounds", ("box-join.wav", 0.5) in sounds)
    before = p.styleSheet()
    for theme in desktop.themes.THEMES.values():
        p._set("theme", theme.key); pump(0.05)
        ok(f"theme {theme.key}: the panel and Rush follow at once", (p.styleSheet() == before) == (theme.key == "classic")
           and p.banner.theme.key == theme.key and p.figure.rush.body == desktop.rush.COATS[theme.rush][1])
    p._set("listening_style", "sword"); p._preview_listening(); p._preview_answer(); pump(0.6)
    ok("a calm theme has a small box, and an answer box in one piece", isinstance(p.popup, desktop.Minimal)
       and p.popup.isVisible() and p.card.art is None and not p.card.apart and p.card.gap == 0)
    ok("it is glass: a drop at the top edge of the screen while Rush thinks", p.card.drop.where == "hang" and p.card.box.isHidden()
       and p.card.y() == qt.primaryScreen().availableGeometry().y())
    light = p.popup.light
    ok("the lower half of the screen's edge lights up", light.on and light.shown > 0 and all(s.isVisible() for s in light.windows))
    pump(4, lambda: not p.card.busy)
    pump(2, lambda: not light.timer.isActive() and p.card.drop.spread(p.card.WIDTH))
    ok("the drop becomes a tile with the answer", p.card.drop.spread(p.card.WIDTH) and not p.card.box.isHidden())
    ok("and goes out again, with nothing over the rest of the screen", p.card.answer and p.effects.window is None
       and not any(s.isVisible() for s in light.windows)); p._set("listening_style", "pill")
    ok("but not the app before it is saved", app.card.theme.key == "classic")
    p._set("panel_colours", "frost"); p._set("panel_text", 1.3)
    ok("the panel can wear another theme, with bigger letters", p.look.key == "frost" and p.theme.key == "sand" and "19.5px" in p.styleSheet())
    p._set("panel_colours", "theme"); p._set("panel_text", 1.0); p.gallery.button(4).click()
    ok("a click on a picture chooses the theme", p.cfg["theme"] == "teal")
    p._set("theme", "classic")
    p._preview_answer(); pump(3, lambda: p.card.answer); esc = [True]
    real, system.escape_down = system.escape_down, lambda: esc[0]; pump(1, lambda: p.card.closing)
    ok("Esc closes the preview", p.card.closing); system.escape_down = real
    p._preview_answer(); pump(3, lambda: p.card.answer); p.close(); pump(0.3)
    ok("closing stops them", p.card is None and not p.isVisible() and not p.poll.isActive())
    open(desktop.SHOW, "w").close(); pump(2, p.isVisible)
    ok("a second start opens it again", p.isVisible() and not os.path.exists(desktop.SHOW))
    ok("with the changes that were not saved", p._changes() == {"listening_style": "pill", "sound_volume": 0.5})


def the_guide():
    os.remove(desktop.CONFIG) if os.path.exists(desktop.CONFIG) else None
    import guide
    program = [None]; guide.ollama_program = lambda: program[0]
    guide.memory, guide.room = lambda: 16.0, lambda: 50.0
    installed[0] = None
    app = desktop.App(); mic = app.recorder = app.popup.recorder = Microphone()
    app.run(); pump(2, lambda: app.panel and "is ready" in app.panel.state.text()); p = app.panel
    log = os.path.join(core.DATA, "voice-tools.log")
    tell = lambda line: open(log, "a").write("2026-12-26 10:00:00,000 INFO " + line + "\n")  # noqa: E731
    row = lambda key: next(s for s in p.guide_now if s["key"] == key)  # noqa: E731
    pump(2, lambda: row("speech")["done"] and p.setup_btn.text() == "Set up")
    ok("the very first start opens the guide", p.PAGES[p.pages.currentIndex()] == "Guide" and row("speech")["done"] and not row("dictate")["done"])
    ok("without Ollama it says how to get it", row("ollama")["buttons"][0][1] == "get ollama" and not row("model")["buttons"] and p.setup_btn.text() == "Set up")
    pump(1.0 if OUT else 0); shot(p, "guide-start")
    p.practice.setFocus(); hold(mic, "rightctrl"); keys.clear(); pump(2, lambda: typed); p.practice.setText(typed[-1])
    tell("1.7s of audio -> 12 characters in 0.50s"); pump(2, lambda: row("dictate")["done"])
    ok("dictating ticks its step", row("dictate")["done"])
    program[0] = "/somewhere"; pump(2, lambda: "Start" in row("ollama")["title"])
    ok("Ollama that is not running", "Start" in row("ollama")["title"])
    installed[0] = []; pump(3, lambda: row("ollama")["done"])
    ok("it notices Ollama by itself", row("ollama")["done"] and [b[1] for b in row("model")["buttons"]] == ["download", "download small"])
    pump(0.5 if OUT else 0); shot(p, "guide-model")

    def pull(self, name, on_part, stream=None):
        for x in (0.2, 0.6, 1):
            on_part(x); time.sleep(1)
        installed[0] = [name]
        return True
    core.Ollama.pull = pull
    p._set("sound_volume", 0.5)
    p.guide_rows["model"][3][1].click(); pump(2, lambda: "60%" in row("model")["title"])
    ok("the download shows how far it is", "60%" in row("model")["title"] and row("model")["buttons"][0][1] == "stop"); shot(p, "guide-download")
    pump(3, lambda: row("model")["done"] and app.ollama.model == guide.SMALL)
    ok("the small model is used at once", on_disk()["prompt_model"] == guide.SMALL == app.ollama.model)
    ok("other changes still wait", p._changes() == {"sound_volume": 0.5}); p._undo()
    tell("answer: 12 words in 9.0s (first word after 2.0s)"); pump(2, lambda: "Everything" in p.guide_words.text())
    ok("then everything is ready", "Everything" in p.guide_words.text() and all(s["done"] for s in p.guide_now))
    pump(0.5 if OUT else 0); shot(p, "guide-done")
    app.pause(True); p._refresh()
    ok("a pause can be ended here", row("speech")["buttons"] == (("Resume", "resume"),)); app.pause(False)


PARTS = the_guide, pages, saving, choosing_keys, what_the_first_version_ignored, models, trying_it_out
if "PART" not in os.environ:
    again = [sys.executable, os.path.abspath(__file__), *sys.argv[1:]]
    runs = [subprocess.Popen(again, env={**os.environ, "PART": part.__name__}) for part in PARTS]
    failed = [f"{part.__name__} (exit code {run.returncode})" for part, run in zip(PARTS, runs) if run.wait()]
    print("not good: " + ", ".join(failed) if failed else "all good")
    sys.exit(bool(failed))
qt = QApplication([])
QFontDatabase.addApplicationFont(os.path.join(core.HERE, "assets", "fonts", "PirataOne-Regular.ttf"))
{part.__name__: part for part in PARTS}[os.environ["PART"]]()
sys.stdout.flush()
if sys.platform == "win32":  # there even os._exit() lets the libraries say goodbye, and Qt sometimes crashes doing so
    import ctypes
    ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), int(bool(bad)))
os._exit(bool(bad))  # at once: the threads of the stand-ins need no goodbye
