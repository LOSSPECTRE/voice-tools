"""The steps of the Guide page in both control panels: from a fresh installation to the first answer of the AI.

The panels tell steps() what they see and draw what it returns. Each step ticks itself off."""
import os
import re
import shutil
import subprocess
import sys

import core
import rush

MAC, WINDOWS = sys.platform == "darwin", sys.platform == "win32"
PAGE = "https://ollama.com/download/" + ("mac" if MAC else "windows" if WINDOWS else "linux")
SMALL = core.MODELS[-1][0]
ENOUGH = 7.0  # GB of memory in all; with less, the small AI model is the better choice


def step(key, title, why, done=False, part=None, buttons=()):
    """part: how much of a download has arrived, 0..1. buttons: (label, action) for the panel, the main one first."""
    return {"key": key, "title": title, "why": why, "done": done, "part": part, "buttons": buttons}


def ollama_program():
    """Where Ollama is installed, or None."""
    places = [shutil.which("ollama")]
    if MAC:
        places = ["/Applications/Ollama.app", os.path.expanduser("~/Applications/Ollama.app")]
    elif WINDOWS:
        places = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama app.exe")]
    return next((p for p in places if p and os.path.exists(p)), None)


def open_ollama():
    """Starts it. On Ubuntu it is a service of the system, which needs the password."""
    where = ollama_program()
    if where and MAC:
        subprocess.Popen(["open", where])
    elif where and WINDOWS:
        os.startfile(where)


def memory():
    """GB of memory in this computer, or None."""
    try:
        if WINDOWS:
            import ctypes
            kb = ctypes.c_ulonglong()
            ok = ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb))
            return kb.value / 1024 ** 2 if ok else None
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (OSError, ValueError, AttributeError):
        return None


def room():
    """GB free on the disk with the user's files, where Ollama usually keeps its models too."""
    try:
        return shutil.disk_usage(os.path.expanduser("~")).free / 1e9
    except OSError:
        return None


def seen(log):
    """(has something been dictated, has the AI answered), from the lines of the log. It holds only times and lengths."""
    text = ""
    for path in (log, log + ".1"):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text += f.read()
        except OSError:
            pass
    return bool(re.search(r"-> [1-9]\d* characters", text)), bool(re.search(r" (answer: \d|picture: \d+ KB)", text))


def steps(cfg, speech, spoke, asked, models, pulling=None, allow=None, label=str):
    """speech: (is it ready, words, part, buttons). models: the installed AI models, None if Ollama doesn't answer.
    pulling: how much of an AI model has arrived, or None. allow: (done, words) where the system must give its permission."""
    ready, words, part, buttons = speech
    found = [step("speech", "Speech model" if ready else "Getting the speech model" if part is not None else "Get dictation ready", words, ready, part, buttons)]
    if allow:
        done, words = allow
        found.append(step("allow", "Permission from macOS", words, done, buttons=() if done else (("Allow\u2026", "allow"),)))
    found.append(step("dictate", "Dictate something", f"Click in the box below, hold {label(cfg['hotkey'])}, say \u201cHello, this is my "
                      "voice\u201d and let go. It works like this in every window.", spoke))

    program = ollama_program()
    if models is not None:
        found.append(step("ollama", "Ollama is running", "The free program that runs the AI on this computer.", True))
    elif program:
        found.append(step("ollama", "Start Ollama", "It is installed, but not running." if MAC or WINDOWS else
                          "It is installed, but not running. Restart the computer, or type in a terminal: sudo systemctl start ollama",
                          buttons=(("Start it", "start ollama"),) if MAC or WINDOWS else ()))
    else:
        how = ("Download it, drag it into Applications and open it once." if MAC else "Download it and run the installer." if WINDOWS else
               "The page shows one line that starts with \u201ccurl\u201d. Copy it into a terminal and press Enter.")
        found.append(step("ollama", f"Get Ollama, to ask {rush.NAME} questions",
                          f"A free program that runs the AI on this computer. {how} This page notices when it is there.",
                          buttons=(("Get Ollama", "get ollama"),)))

    chosen, sizes = cfg["prompt_model"], {name: size for name, _, size in core.MODELS}
    if pulling is not None:
        found.append(step("model", f"Downloading {rush.NAME}\u2026 {pulling:.0%}", "You can do something else meanwhile, but leave this window open.",
                          part=pulling, buttons=(("Stop", "stop"),)))
    elif models is None:
        found.append(step("model", f"Download {rush.NAME}, the AI", "First Ollama has to run: see the step above."))
    elif chosen in models or any(name in models for name in sizes):
        found.append(step("model", f"{rush.NAME}, the AI, is here", "It answers on this computer, also without internet.", True))
    else:
        big = chosen if chosen in sizes else core.MODELS[0][0]
        free, ram = room(), memory()
        little = ram is not None and ram < ENOUGH
        full = free is not None and free < sizes[big] + 1
        why = (f"This computer has little memory ({ram:.0f} GB), so the small one suits it best." if little else
               f"The smart one needs {sizes[big]:g} GB on the disk, and only {free:.0f} GB is free." if full else
               "The smart one is right more often. The small one is quicker, but makes more mistakes. You can change it later.")
        smart, small = (f"Smart, {sizes[big]:g} GB", "download"), (f"Small, {sizes[SMALL]:g} GB", "download small")
        found.append(step("model", f"Download {rush.NAME}, the AI", why, buttons=(
            (smart,) if big == SMALL else (small, smart) if little else (small,) if full else (smart, small))))

    if cfg["prompt_hotkey"]:
        found.append(step("ask", f"Ask {rush.NAME}", f"Hold {label(cfg['prompt_hotkey'])}, ask \u201cWhat is the tallest animal?\u201d and let go. "
                          "The first answer takes longest, because the AI has to wake up.", asked))
    return found


def summary(found):
    left = [s for s in found if not s["done"]]
    if not left:
        return "Everything is ready. Have fun!"
    if all(s["key"] in ("ollama", "model", "ask") for s in left):
        return f"Dictation is ready. The other steps are only for asking {rush.NAME}, the AI."
    return f"{len(found) - len(left)} of {len(found)} steps done. This page checks them by itself."
