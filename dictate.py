#!/usr/bin/env python3
"""Hold-to-talk dictation for any text box. Runs offline: Parakeet or Whisper on the CPU.

Hold the hotkey (Ctrl+Alt unless config.json says otherwise), speak, let go: the
words are typed wherever the text cursor is. Pressing any other key while the
hotkey is held throws the recording away, so shortcuts such as Ctrl+Alt+T still
work as before.

Hold the AI hotkey instead (both Ctrl keys) and ask a question out loud: a local
AI model in Ollama answers it in a small box on screen.

Settings live in config.json next to this file. Start/stop with ./dictation.
"""
import os

# The popup is an X11 window (through XWayland): GNOME does not let Wayland
# windows choose their own position, and it has to sit at the bottom.
os.environ["GDK_BACKEND"] = "x11"

import ctypes
import fcntl
import glob
import html
import http.client
import json
import logging
import logging.handlers
import math
import random
import re
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse

import numpy as np
import cairo
import evdev
from evdev import ecodes as E
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GdkPixbuf, GLib, Gdk, Gtk, Pango, PangoCairo  # noqa: E402

import pictures  # noqa: E402
import rush  # the AI's name and the little box that stands on the sword

HERE = os.path.dirname(os.path.abspath(__file__))


def add_font(path):
    """Let this program use a font file without installing it. Must run before any text is drawn."""
    try:
        fontconfig = ctypes.CDLL("libfontconfig.so.1")
        fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fontconfig.FcConfigAppFontAddFile(None, os.fsencode(path))
    except (OSError, AttributeError):
        pass  # the normal font is used instead


add_font(os.path.join(HERE, "assets", "fonts", "PirataOne-Regular.ttf"))
VIRTUAL_KEYBOARD_NAME = "voice-tools virtual keyboard"
SAMPLE_RATE = 16000

DEFAULTS = {
    # Key(s) to hold while speaking: "ctrl+alt", "fn", "rightctrl", "f9", ...
    # (run ./find-key.py to see what a key is called and whether Linux can see it)
    "hotkey": "ctrl+alt",
    # "parakeet": NVIDIA Parakeet, English only, most accurate and fastest here (uses ~1 GB RAM)
    # "whisper": OpenAI Whisper, uses "model" and "language" below (~300 MB RAM)
    "engine": "parakeet",
    # Whisper size: tiny = fastest, base = balanced, small = more accurate but about 3x slower here
    "model": "base",
    # Whisper language: "en" for English; null lets Whisper guess the language each time
    "language": "en",
    "beam_size": 5,
    # The hotkey must be held on its own this long before the microphone switches on,
    # so shortcuts that start with the same key (Ctrl+C, Ctrl+S, ...) never trigger it
    "start_delay_seconds": 0.35,
    # Recordings shorter than this (after the delay above) are ignored
    "min_hold_seconds": 0.25,
    # Keep recording this long after the keys are let go, so the last word is not cut
    "tail_seconds": 0.2,
    # Add a space after the text so the next dictation does not run into it
    "trailing_space": True,
    # Drop the full stop Whisper puts at the end ("?" and "!" are kept)
    "remove_final_period": True,
    # Pause between simulated key presses; raise it if an app drops letters
    "key_delay_ms": 3,
    # Keep a copy of the latest dictation in last-recording.wav (for fixing accuracy problems)
    "save_last_recording": False,

    # How the listening box looks: "sword" or "pill"
    "listening_style": "sword",
    # Sound effects of the sword and the answer box: 0 (off) to 1 (loudest)
    "sound_volume": 0.9,
    # A see-through wave of light over the whole screen when the halves meet
    "screen_wave": True,

    # AI mode: hold these keys instead and ask a question out loud. A local AI model
    # in Ollama answers it in a small box on screen. "" turns the mode off.
    "prompt_hotkey": "leftctrl+rightctrl",
    # "answer": show the AI's answer in the box. "type": rewrite what you said as a
    # clear prompt for an AI and type it into the text box instead (the old behaviour).
    "prompt_action": "answer",
    "prompt_model": "gemma4:e2b-it-qat",
    "answer_instructions": (
        "You are a helpful assistant. The user asked this out loud and speech recognition wrote it "
        "down, so it may contain small mistakes: answer what they most likely meant. Start with the "
        "direct answer, then give only the most useful details. Keep it short, about 120 words at "
        "most, unless they ask for more. You may use short bullet lists, **bold** for key words "
        "and `code` for commands."),
    # Where the answer box opens: "center", or its top-right corner in pixels from the right edge
    # and the top of the screen, e.g. {"right": 143, "top": 452}. It grows downwards.
    "answer_box_position": "center",
    # "Show me a picture of ..." fetches one from Wikipedia or Openverse and shows it in the box.
    # This is the only thing that uses the internet: what you want to see is sent to them.
    "web_pictures": False,
    # Used by "type": how to rewrite what you said
    "prompt_instructions": (
        "Rewrite the user's voice dictation as a clear prompt for an AI assistant. Keep every request, "
        "detail, name and number. Remove filler words and repetition; fix grammar and speech-recognition "
        "errors. Do not add anything new. Do not answer or carry out the request. Write in the first "
        "person, as the user. Output only the rewritten prompt, as one plain paragraph."),
    "ollama_url": "http://localhost:11434",
    # How long Ollama keeps the model in memory after use (it needs about 3 GB)
    "prompt_keep_alive": "5m",
    # "type" gives up after this long and types what you said
    "prompt_timeout_seconds": 90,
}

CTRL = {E.KEY_LEFTCTRL, E.KEY_RIGHTCTRL}
ALT = {E.KEY_LEFTALT, E.KEY_RIGHTALT}
MODIFIERS = CTRL | ALT | {E.KEY_LEFTSHIFT, E.KEY_RIGHTSHIFT, E.KEY_LEFTMETA, E.KEY_RIGHTMETA}

log = logging.getLogger("dictate")


def load_config():
    cfg = dict(DEFAULTS)
    path = os.path.join(HERE, "config.json")
    try:
        with open(path) as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        with open(path, "w") as f:
            json.dump(DEFAULTS, f, indent=2)
    except (OSError, ValueError) as err:
        log.warning("config.json ignored: %s", err)
    return cfg


# --------------------------------------------------------------------------- audio

class Recorder:
    """Records 16 kHz mono from the default microphone through PipeWire."""

    def __init__(self):
        self.proc = None
        self.chunks = []
        self.level = 0.0  # 0..1, for the popup's meter

    def start(self):
        self.level = 0.0
        chunks = []
        self.proc = subprocess.Popen(
            ["pw-record", "--rate", str(SAMPLE_RATE), "--channels", "1",
             "--format", "s16", "--latency", "20ms", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.thread = threading.Thread(target=self._read, args=(self.proc, chunks), daemon=True)
        self.chunks = chunks
        self.thread.start()

    def _read(self, proc, chunks):
        while True:
            data = proc.stdout.read1(1600)
            if not data:
                break
            chunks.append(data)
            samples = np.frombuffer(data[: len(data) // 2 * 2], dtype=np.int16).astype(np.float32)
            if samples.size:
                rms = float(np.sqrt(np.mean(samples * samples))) / 32768
                # roughly -50 dB .. -10 dB mapped onto 0..1
                self.level = min(1.0, max(0.0, (20 * np.log10(rms + 1e-9) + 50) / 40))

    def stop(self):
        """Stop recording and return the audio as float32 in -1..1."""
        proc, self.proc = self.proc, None
        if proc is None:
            return np.zeros(0, np.float32)
        proc.terminate()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
        self.thread.join(timeout=1)
        raw = b"".join(self.chunks)
        raw = raw[: len(raw) // 2 * 2]
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def log_audio_stats(audio):
    if not audio.size:
        return
    a = audio - float(audio.mean())
    db = lambda x: 20 * np.log10(max(float(x), 1e-6))  # noqa: E731
    log.info("level: peak %.0f dB, average %.0f dB, clipped %.1f%%",
             db(np.abs(a).max()), db(np.sqrt(np.mean(a * a))), 100 * float(np.mean(np.abs(audio) > 0.99)))


def save_wav(path, audio):
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


HALLUCINATIONS = {"thank you", "thanks for watching", "thank you for watching", "you", "bye",
                  "subtitles by the amaraorg community", "thank you very much"}


PARAKEET_DIR = os.path.join(HERE, "models", "parakeet-tdt-0.6b-v2-int8")


class Transcriber:
    """Speech to text with NVIDIA Parakeet (English, most accurate) or Whisper."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.engine = None
        self.model = None
        self.ready = threading.Event()

    def load(self):
        t = time.time()
        try:
            if self.cfg["engine"] == "parakeet":
                try:
                    self._load_parakeet()
                except Exception:
                    log.exception("could not load Parakeet; using Whisper instead")
            if self.model is None:
                self._load_whisper()
            # First run allocates buffers; do it now rather than on the first dictation.
            self._recognize((np.random.randn(SAMPLE_RATE) * 0.01).astype(np.float32), warmup=True)
            log.info("%s ready in %.1fs", self.engine, time.time() - t)
        except Exception:
            log.exception("could not load a speech model")
            self.model = None
        finally:
            self.ready.set()

    def _load_parakeet(self):
        import onnx_asr
        self.model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", PARAKEET_DIR, quantization="int8")
        self.engine = "parakeet"

    def _load_whisper(self):
        from faster_whisper import WhisperModel
        opts = dict(device="cpu", compute_type="int8", cpu_threads=min(4, os.cpu_count() or 4))
        try:  # use the downloaded copy; only go online the first time a model is used
            self.model = WhisperModel(self.cfg["model"], local_files_only=True, **opts)
        except Exception:
            log.info("downloading speech model %r (one time)", self.cfg["model"])
            self.model = WhisperModel(self.cfg["model"], **opts)
        self.engine = "whisper " + self.cfg["model"]

    def _recognize(self, audio, warmup=False):
        if self.engine == "parakeet":
            if warmup:
                return self.model.recognize(audio, sample_rate=SAMPLE_RATE)
            from faster_whisper.vad import VadOptions, get_speech_timestamps
            spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=500, speech_pad_ms=300,
                                                            max_speech_duration_s=20))
            log.info("speech found: %.1fs of %.1fs",
                     sum(s["end"] - s["start"] for s in spans) / SAMPLE_RATE, audio.size / SAMPLE_RATE)
            if not spans:
                return ""
            if audio.size <= 25 * SAMPLE_RATE:
                pieces = [audio]
            else:  # Parakeet works on up to ~25 s at a time: split long dictations at pauses
                pieces, start, end = [], spans[0]["start"], spans[0]["end"]
                for s in spans[1:]:
                    if s["end"] - start > 20 * SAMPLE_RATE:
                        pieces.append(audio[start:end])
                        start = s["start"]
                    end = s["end"]
                pieces.append(audio[start:end])
            return " ".join(self.model.recognize(p, sample_rate=SAMPLE_RATE).strip() for p in pieces)

        segments, info = self.model.transcribe(
            audio, language=self.cfg["language"] if not warmup else "en",
            beam_size=self.cfg["beam_size"] if not warmup else 1,
            vad_filter=not warmup, vad_parameters={"min_silence_duration_ms": 500},
            condition_on_previous_text=False, without_timestamps=True)
        parts = [s.text for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)]
        if not warmup:
            log.info("speech found: %.1fs of %.1fs", info.duration_after_vad, info.duration)
        return "".join(parts)

    def transcribe(self, audio):
        if audio.size < SAMPLE_RATE * 0.2:
            return ""
        audio = audio - float(audio.mean())
        peak = float(np.abs(audio).max())
        if peak < 0.003:  # nothing but silence
            return ""
        if peak < 0.5:  # quiet microphone: bring it up, at most 10x
            audio = audio * min(10.0, 0.5 / peak)
        self.ready.wait()
        if self.model is None:
            raise RuntimeError("speech model failed to load")
        text = re.sub(r"\s+", " ", self._recognize(audio)).strip()
        if re.sub(r"[^a-z ]", "", text.lower()).strip() in HALLUCINATIONS and audio.size < SAMPLE_RATE * 3:
            return ""
        return text


# --------------------------------------------------------------------------- AI mode

class Stream:
    """Lets another thread stop a request to Ollama at once (closing the box stops the AI)."""

    def __init__(self):
        self.cancelled = False
        self.conn = None

    def cancel(self):
        self.cancelled = True
        sock = getattr(self.conn, "sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)  # wakes the thread waiting for the next word
            except OSError:
                pass


class Ollama:
    """A local AI model run by Ollama (free, offline): answers questions, rewrites prompts."""

    def __init__(self, cfg):
        self.cfg = cfg
        url = urllib.parse.urlsplit(cfg["ollama_url"])
        self.host, self.port = url.hostname or "localhost", url.port or 11434
        self.model = cfg["prompt_model"]

    def _call(self, method, path, body=None, timeout=10):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, None if body is None else json.dumps(body),
                         {"Content-Type": "application/json"})
            r = conn.getresponse()
            data = r.read()
            if r.status != 200:
                raise RuntimeError(f"Ollama answered HTTP {r.status}")
            return json.loads(data or b"{}")
        finally:
            conn.close()

    def preload(self):
        """Load the model while the user is still speaking, so the answer starts sooner."""
        try:
            self._call("POST", "/api/generate", {"model": self.model,
                                                 "keep_alive": self.cfg["prompt_keep_alive"]}, 120)
        except Exception as err:
            log.warning("could not preload %s: %s", self.model, err)

    def is_loaded(self):
        try:
            return any(self.model in (m.get("name"), m.get("model"))
                       for m in self._call("GET", "/api/ps", timeout=3).get("models", []))
        except Exception:
            return False

    def chat(self, messages, options, on_text=None, stream=None):
        """Streams the model's reply. on_text(text_so_far) is called as words arrive.
        Returns the whole reply, or None if the stream was cancelled."""
        stream = stream or Stream()
        body = {"model": self.model, "stream": True, "think": False,
                "keep_alive": self.cfg["prompt_keep_alive"], "messages": messages, "options": options}
        conn = stream.conn = http.client.HTTPConnection(self.host, self.port, timeout=180)
        parts = []
        try:
            conn.request("POST", "/api/chat", json.dumps(body), {"Content-Type": "application/json"})
            if stream.cancelled:
                return None
            r = conn.getresponse()
            if r.status != 200:
                raise RuntimeError(f"Ollama answered HTTP {r.status}: {r.read(300).decode(errors='replace')}")
            for line in r:
                if stream.cancelled:
                    return None
                if not line.strip():
                    continue
                msg = json.loads(line)
                if msg.get("error"):
                    raise RuntimeError(msg["error"])
                piece = msg.get("message", {}).get("content", "")
                if piece:
                    parts.append(piece)
                    if on_text:
                        on_text("".join(parts))
                if msg.get("done"):
                    break
        except (OSError, http.client.HTTPException, ValueError):
            if stream.cancelled:
                return None
            raise
        finally:
            conn.close()
        return None if stream.cancelled else "".join(parts)

    PICTURE = re.compile(r"^[\s*`]*PICTURE:\s*([^\n]{2,80})", re.M)  # the AI asks for a picture, see answer()

    def answer(self, question, on_text, stream, history=()):
        """history: the chat so far, as messages, oldest first."""
        system = f"Your name is {rush.NAME}. " + self.cfg["answer_instructions"] + time.strftime(" Today is %A, %-d %B %Y.")
        if self.cfg["web_pictures"]:
            system += (" This app can show pictures, so never say that you can't. Only when the user asks to see "
                       "something, reply with just PICTURE: and its full name, for example PICTURE: Eiffel Tower. "
                       "Answer every other question in words.")
        return self.chat([{"role": "system", "content": system}, *history, {"role": "user", "content": question}],
                         {"temperature": 0.3, "num_ctx": 2048, "num_predict": 700}, on_text, stream)

    def rewrite(self, text, progress):
        """Returns the prompt; progress(words_so_far) is called while the model writes."""
        t = time.time()
        stream = Stream()
        timer = threading.Timer(self.cfg["prompt_timeout_seconds"], stream.cancel)
        timer.start()
        try:
            out = self.chat([{"role": "system", "content": self.cfg["prompt_instructions"]},
                             {"role": "user", "content": f"<dictation>{text}</dictation>"}],
                            {"temperature": 0.2, "num_ctx": 2048, "num_predict": 600},
                            lambda s: progress(len(s.split())), stream)
        finally:
            timer.cancel()
        if out is None:
            raise TimeoutError("the AI model took too long")
        log.info("prompt written in %.1fs (%d -> %d words)", time.time() - t, len(text.split()), len(out.split()))
        return clean_prompt(out)


def clean_prompt(s):
    """Model output -> one line of plain text (typing a line break could send a chat message)."""
    s = re.sub(r"</?dictation>", "", s).strip()
    if len(s) >= 2 and s[0] in "\"'\u201c" and s[-1] in "\"'\u201d":
        s = s[1:-1].strip()  # the whole answer in quotes
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    if len(lines) > 1 and re.match(r"(?i)(here|sure|okay|certainly)\b.*:$", lines[0]):
        lines = lines[1:]  # "Here is the rewritten prompt:"
    out = []
    for ln in lines:
        ln = re.sub(r"^(#+|[-*\u2022]|\d+[.)])\s+", "", ln)  # headings, bullets, numbered lists
        ln = ln.replace("**", "").replace("__", "")
        if ln and ln[-1] not in ".?!:;,":
            ln += "."
        out.append(ln)
    return " ".join(out).strip()


# --------------------------------------------------------------------------- typing

def build_keymap(layout):
    """Character -> (key code, needs shift) for a US or UK keyboard layout."""
    m = {}
    for c in "abcdefghijklmnopqrstuvwxyz":
        code = getattr(E, "KEY_" + c.upper())
        m[c] = (code, False)
        m[c.upper()] = (code, True)
    for c in "1234567890":
        m[c] = (getattr(E, "KEY_" + c), False)
    m.update({
        " ": (E.KEY_SPACE, False), "-": (E.KEY_MINUS, False), "_": (E.KEY_MINUS, True),
        "=": (E.KEY_EQUAL, False), "+": (E.KEY_EQUAL, True),
        "[": (E.KEY_LEFTBRACE, False), "{": (E.KEY_LEFTBRACE, True),
        "]": (E.KEY_RIGHTBRACE, False), "}": (E.KEY_RIGHTBRACE, True),
        ";": (E.KEY_SEMICOLON, False), ":": (E.KEY_SEMICOLON, True),
        "'": (E.KEY_APOSTROPHE, False), ",": (E.KEY_COMMA, False), "<": (E.KEY_COMMA, True),
        ".": (E.KEY_DOT, False), ">": (E.KEY_DOT, True), "/": (E.KEY_SLASH, False),
        "?": (E.KEY_SLASH, True), "`": (E.KEY_GRAVE, False),
        "!": (E.KEY_1, True), "$": (E.KEY_4, True), "%": (E.KEY_5, True), "^": (E.KEY_6, True),
        "&": (E.KEY_7, True), "*": (E.KEY_8, True), "(": (E.KEY_9, True), ")": (E.KEY_0, True),
    })
    if layout == "gb":
        m.update({'"': (E.KEY_2, True), "£": (E.KEY_3, True), "@": (E.KEY_APOSTROPHE, True),
                  "#": (E.KEY_BACKSLASH, False), "~": (E.KEY_BACKSLASH, True),
                  "\\": (E.KEY_102ND, False), "|": (E.KEY_102ND, True), "¬": (E.KEY_GRAVE, True)})
    else:
        m.update({"@": (E.KEY_2, True), "#": (E.KEY_3, True), '"': (E.KEY_APOSTROPHE, True),
                  "\\": (E.KEY_BACKSLASH, False), "|": (E.KEY_BACKSLASH, True), "~": (E.KEY_GRAVE, True)})
    return m


KEYMAPS = {"us": build_keymap("us"), "gb": build_keymap("gb")}
PUNCTUATION_FIXES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201c": '"', "\u201d": '"',
                                   "\u201e": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-",
                                   "\u2026": "...", "\u00a0": " ", "\n": " ", "\t": " "})


def current_layout():
    """The keyboard layout GNOME is using right now ('us' or 'gb')."""
    def first(key):
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.input-sources", key],
                             capture_output=True, text=True).stdout
        found = re.findall(r"\('xkb', '([^']+)'\)", out)
        return found[0] if found else None
    layout = first("mru-sources") or first("sources") or "us"
    base = re.split(r"[+(]", layout)[0]
    if base not in KEYMAPS:
        log.warning("layout %r not supported, typing as US", layout)
        base = "us"
    return base


class Typer:
    def __init__(self, cfg, hotkey):
        self.delay = cfg["key_delay_ms"] / 1000
        self.hotkey = hotkey
        codes = {code for km in KEYMAPS.values() for code, _ in km.values()} | {E.KEY_LEFTSHIFT}
        self.ui = evdev.UInput({E.EV_KEY: sorted(codes)}, name=VIRTUAL_KEYBOARD_NAME)

    def _tap(self, code, shift):
        if shift:
            self.ui.write(E.EV_KEY, E.KEY_LEFTSHIFT, 1)
            self.ui.syn()
        self.ui.write(E.EV_KEY, code, 1)
        self.ui.syn()
        time.sleep(self.delay)
        self.ui.write(E.EV_KEY, code, 0)
        self.ui.syn()
        if shift:
            self.ui.write(E.EV_KEY, E.KEY_LEFTSHIFT, 0)
            self.ui.syn()
        time.sleep(self.delay)

    def type(self, text):
        keymap = KEYMAPS[current_layout()]
        caps = self.hotkey.caps_lock_on()
        skipped = 0
        for ch in text.translate(PUNCTUATION_FIXES):
            if ch not in keymap:
                ch = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()[:1]
            if not ch or ch not in keymap:
                skipped += 1
                continue
            # Never type while a real Ctrl/Alt/Shift/Super is down: the letters would become shortcuts.
            if not self.hotkey.wait_modifiers_released(timeout=5):
                log.warning("typing stopped: modifier keys held down")
                return False
            code, shift = keymap[ch]
            if caps and ch.isalpha():
                shift = not shift
            self._tap(code, shift)
        if skipped:
            log.info("skipped %d characters this keyboard layout cannot type", skipped)
        return True


# --------------------------------------------------------------------------- hotkey

KEY_GROUPS = {"ctrl": CTRL, "alt": ALT, "shift": {E.KEY_LEFTSHIFT, E.KEY_RIGHTSHIFT},
              "super": {E.KEY_LEFTMETA, E.KEY_RIGHTMETA}}
KEY_LABELS = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "super": "Super", "fn": "Fn",
              "leftctrl": "Left Ctrl", "rightctrl": "Right Ctrl", "leftalt": "Left Alt",
              "rightalt": "Right Alt", "compose": "Menu"}


def parse_hotkey(spec):
    """'ctrl+alt' -> [{left/right ctrl}, {left/right alt}]; 'fn' -> [{KEY_FN}]; 'f9', 'rightctrl', ..."""
    groups = []
    for part in spec.lower().replace(" ", "").split("+"):
        if part in KEY_GROUPS:
            groups.append(frozenset(KEY_GROUPS[part]))
            continue
        code = getattr(E, "KEY_" + part.upper(), None)
        if not isinstance(code, int):
            raise ValueError(f"unknown key {part!r} in hotkey {spec!r}")
        groups.append(frozenset({code}))
    return groups


def hotkey_label(spec):
    return "+".join(KEY_LABELS.get(p, p.upper() if len(p) <= 3 else p.title())
                    for p in spec.lower().replace(" ", "").split("+"))


class Hotkey(threading.Thread):
    """Watches the physical keyboards for one of the hotkeys being held on its own.

    bindings maps a mode name to a hotkey, e.g. {"dictate": "rightctrl",
    "prompt": "leftctrl+rightctrl"}. The mode is the binding whose keys are exactly
    the keys held. While held, adding a key that makes another binding match
    switches mode (Right Ctrl, then Left Ctrl -> prompt); any other key cancels.
    """

    def __init__(self, bindings, on_down, on_mode, on_up, on_cancel, on_keyboard_found=None):
        super().__init__(daemon=True)
        self.bindings = {name: parse_hotkey(spec) for name, spec in bindings.items()}
        self.binding_keys = {name: frozenset().union(*g) for name, g in self.bindings.items()}
        self.hot = frozenset().union(*self.binding_keys.values())  # every key of every hotkey
        self.on_down, self.on_mode, self.on_up, self.on_cancel = on_down, on_mode, on_up, on_cancel
        self.on_keyboard_found = on_keyboard_found
        self.devices = {}  # fd -> InputDevice
        self.pressed = set()
        self.state = "idle"  # idle | held | blocked
        self.active = None  # mode name while held
        self.lock = threading.Lock()

    def scan(self):
        open_paths = {d.path for d in self.devices.values()}
        for path in sorted(glob.glob("/dev/input/event*")):
            if path in open_paths:
                continue
            try:
                dev = evdev.InputDevice(path)  # falls back to read-only, which is all we need
            except OSError:  # no permission: not a keyboard, or access not set up
                continue
            keys = set(dev.capabilities().get(E.EV_KEY, []))
            is_keyboard = E.KEY_A in keys and E.KEY_LEFTCTRL in keys
            if dev.name == VIRTUAL_KEYBOARD_NAME or not (is_keyboard or keys & self.hot):
                dev.close()
                continue
            log.info("listening to keyboard: %s", dev.name)
            self.devices[dev.fd] = dev

    @property
    def has_keyboard(self):
        return bool(self.devices)

    def _resync(self):
        """Re-read which keys are down, in case a release event was missed."""
        keys = set()
        for dev in list(self.devices.values()):
            try:
                keys.update(dev.active_keys())
            except OSError:
                pass
        with self.lock:
            self.pressed = keys
            if self.state == "blocked" and not (keys & self.hot):
                self.state = "idle"
            lost = self.state == "held" and not self._all_held()
            if lost:
                self.state = "idle" if not (keys & self.hot) else "blocked"
        if lost:
            self.on_up()

    def _all_held(self, name=None):
        return all(self.pressed & group for group in self.bindings[name or self.active])

    def _match(self):
        """The mode whose hotkey is held with no other key, or None."""
        for name in self.bindings:
            if self._all_held(name) and not (self.pressed - self.binding_keys[name]):
                return name
        return None

    def caps_lock_on(self):
        for dev in list(self.devices.values()):
            try:
                if E.LED_CAPSL in dev.leds():
                    return True
            except OSError:
                pass
        return False

    def wait_modifiers_released(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if not (self.pressed & (MODIFIERS | self.hot)):
                    return True
            time.sleep(0.02)
        return False

    def _handle(self, code, value):
        if value == 2:  # auto-repeat
            return
        with self.lock:
            if value:
                self.pressed.add(code)
            else:
                self.pressed.discard(code)
            any_held = bool(self.pressed & self.hot)
            state, before = self.state, self.active
            event = None
            if state == "idle":
                match = self._match() if value else None
                if match:
                    self.state, self.active, event = "held", match, "down"
            elif state == "held":
                if value:
                    match = self._match()
                    if match is None:
                        self.state, event = "blocked", "cancel"  # a shortcut such as Ctrl+Alt+T
                    elif match != before:
                        self.active, event = match, "mode"
                elif not self._all_held():
                    self.state, event = ("idle" if not any_held else "blocked"), "up"
            elif state == "blocked":
                if not any_held:
                    self.state = "idle"
            mode = self.active
        if event == "down":
            self.on_down(mode)
        elif event == "mode":
            self.on_mode(mode)
        elif event == "up":
            self.on_up()
        elif event == "cancel":
            self.on_cancel()

    def run(self):
        last_scan = 0
        had_keyboard = self.has_keyboard
        while True:
            if time.time() - last_scan > 3:
                self.scan()
                last_scan = time.time()
                if self.has_keyboard and not had_keyboard and self.on_keyboard_found:
                    self.on_keyboard_found()
                had_keyboard = self.has_keyboard
            if not self.devices:
                time.sleep(1)
                continue
            readable, _, _ = select.select(list(self.devices), [], [], 1.0)
            if not readable:
                self._resync()
            for fd in readable:
                dev = self.devices.get(fd)
                try:
                    for ev in dev.read():
                        if ev.type == E.EV_KEY:
                            self._handle(ev.code, ev.value)
                except BlockingIOError:
                    pass
                except OSError:  # unplugged, or gone after suspend
                    log.info("keyboard went away: %s", dev.name)
                    self.devices.pop(fd, None)
                    try:
                        dev.close()
                    except OSError:
                        pass


# --------------------------------------------------------------------------- colours

# Shared by the pill and the answer box: neutral dark surfaces, violet only as the accent.
SURFACE_RGB = (0.110, 0.106, 0.133)  # #1C1B22
AMBER_RGB = (0.98, 0.75, 0.36)       # problems


def ease(x):
    """0..1 -> 0..1, gentle at the start and at the end."""
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def animations_on():
    """Follows the desktop's own setting (Settings > Accessibility > Reduce Animation)."""
    settings = Gtk.Settings.get_default()
    return settings is None or settings.get_property("gtk-enable-animations")


# --------------------------------------------------------------------------- sound and light

class ScreenWave(Gtk.Window):
    """A see-through wave of coloured light that spreads over the whole screen. Clicks pass
    through it. It is computed at a quarter of the size and enlarged, which is soft and fast."""

    SMALL = 4
    TIME = 1.0  # seconds to cross the screen

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)  # never takes keyboard focus
        visual = self.get_screen().get_rgba_visual()
        self.works = bool(visual and self.get_screen().is_composited())
        if self.works:
            self.set_visual(visual)
        self.set_app_paintable(True)
        self.connect("draw", self._draw)
        self.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
        self.tick_id = None
        self.t0 = 0.0

    def start(self, x, y, colour):
        """x, y: where on the screen it starts."""
        if not self.works or not animations_on():
            return
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
        self.w, self.h = math.ceil(area.width / self.SMALL), math.ceil(area.height / self.SMALL)
        down, across = np.ogrid[:self.h, :self.w]
        cx, cy = (x - area.x) / self.SMALL, (y - area.y) / self.SMALL
        self.far = np.sqrt((across - cx) ** 2 + (down - cy) ** 2).astype(np.float32) * self.SMALL
        self.reach = float(self.far.max()) + 60
        self.colour = colour
        self.t0 = time.time()
        self.resize(area.width, area.height)
        self.set_size_request(area.width, area.height)
        self.move(area.x, area.y)
        self.show()
        if not self.tick_id:
            self.tick_id = GLib.timeout_add(16, self._tick)

    def _tick(self):
        if time.time() - self.t0 < self.TIME:
            self.queue_draw()
            return True
        self.tick_id = None
        self.far = None
        self.hide()
        return False

    def picture(self, x):
        """The wave when it has done x (0..1) of its way, as a small cairo picture."""
        front = self.reach * (1 - (1 - x) ** 1.6)
        d = self.far - front  # below 0: the wave has already passed here
        light = 0.50 * np.exp(-(d / np.where(d > 0, 20, 34)) ** 2)        # the crest
        light += np.where(d < 0, 0.24 * np.exp(np.minimum(d, 0) / 210), 0)  # the glow it leaves behind
        light += 0.16 * np.exp(-((d + 150) / 30) ** 2)                    # a smaller second ring
        light *= min(1.0, x * 12) * (1 - x) ** 0.8
        light += 0.07 * math.exp(-7 * x)                                  # the whole screen, for a blink
        r, g, b = self.colour
        pixels = np.empty((self.h, self.w, 4), np.uint8)  # blue, green, red, alpha; times alpha
        for i, c in enumerate((b, g, r, 1)):
            pixels[..., i] = light * (255 * c)
        self.pixels = pixels  # cairo uses this memory: keep it alive
        return cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_ARGB32, self.w, self.h)

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        x = (time.time() - self.t0) / self.TIME
        if x >= 1 or self.far is None:
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            return False
        cr.scale(self.SMALL, self.SMALL)
        cr.set_source_surface(self.picture(x), 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR)
        cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.paint()
        return False


class Effects:
    """Sound effects and the screen wave, for the sword and the answer box."""

    def __init__(self, cfg):
        self.volume = min(1.0, max(0.0, float(cfg["sound_volume"] or 0)))
        self.wave_on = bool(cfg["screen_wave"])
        self.window = None
        self.playing = None

    def play(self, name):
        path = os.path.join(HERE, "assets", "sounds", name + ".wav")
        if not self.volume or not os.path.exists(path):
            return
        self.stop()
        try:
            self.playing = subprocess.Popen(
                ["pw-play", "--media-role", "Notification", "--latency", "40ms", "--volume", f"{self.volume:.2f}", path],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            threading.Thread(target=self.playing.wait, daemon=True).start()
        except OSError as err:
            log.warning("no sound effects: %s", err)
            self.volume = 0.0

    def stop(self):
        if self.playing and self.playing.poll() is None:
            self.playing.terminate()
        self.playing = None

    def wave(self, x, y, colour):
        if self.wave_on:
            if self.window is None:
                self.window = ScreenWave()
            self.window.start(x, y, colour)


# --------------------------------------------------------------------------- popup

class Popup(Gtk.Window):
    """The pill at the bottom of the screen. The window keeps one size (W x H, see-through and
    click-through); the pill is drawn in its middle, so it can fade, slide and change width smoothly."""

    PAD = 28
    PILL_H = 58
    W, H = 640, PILL_H + 2 * PAD
    FONT = Pango.FontDescription("Ubuntu Sans, Ubuntu, Sans Medium 13.5")
    TEXT_X = 56   # where the text starts, from the pill's left edge
    BARS = 17     # sound level bars
    BAR_STEP = 6
    FADE = 0.3   # seconds to appear or disappear

    def __init__(self, recorder):
        super().__init__(type=Gtk.WindowType.POPUP)  # never takes keyboard focus
        self.recorder = recorder
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self.rgba = bool(visual and screen.is_composited())
        if self.rgba:
            self.set_visual(visual)
        self.set_app_paintable(True)
        self.set_default_size(self.W, self.H)
        self.set_size_request(self.W, self.H)
        self.connect("draw", self._draw)
        self.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))  # click-through
        self.mode, self.text = "idle", ""
        self.accent = self.RED
        self.levels = [0.0] * self.BARS
        self.t0 = self.last_tick = time.time()
        self.want_w = self.cur_w = 200.0  # the pill's width, and the width drawn right now
        self.vis = 0.0        # 0 hidden .. 1 fully shown
        self.closing = False
        self.hide_id = None
        self.tick_id = None

    RED, VIOLET = (1, 0.36, 0.40), (0.655, 0.545, 0.98)

    def show_state(self, mode, text, hide_after=None, accent=None):
        """mode: listening | working | info | error. accent: colour of the listening dot."""
        appearing = self.closing or not self.get_visible()
        if mode == "listening" and (appearing or self.mode != "listening"):
            self.levels = [0.0] * self.BARS
        self.closing = False
        self.mode, self.t0 = mode, time.time()
        self.accent = accent or self.RED
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = None
        if hide_after:
            self.hide_id = GLib.timeout_add(int(hide_after * 1000), self._auto_hide)
        self.set_text(text)
        if appearing:
            self.cur_w = self.want_w
        if not animations_on():
            self.vis, self.cur_w = 1.0, self.want_w
        self._place()
        self.show_all()
        if not self.tick_id:
            self.last_tick = time.time()
            self.tick_id = GLib.timeout_add(20, self._tick)
        self.queue_draw()
        return False

    def set_text(self, text):
        """Change the message (and width) without restarting the animation."""
        self.text = text
        measure = self.create_pango_layout(text)
        measure.set_font_description(self.FONT)
        bars = 18 + self.BARS * self.BAR_STEP if self.mode == "listening" else 0
        self.want_w = min(self.W - 2 * self.PAD, self.TEXT_X + measure.get_pixel_size()[0] + bars + 26)
        self.queue_draw()
        return False

    def _place(self):
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        area = mon.get_workarea()
        self.move(area.x + (area.width - self.W) // 2, area.y + area.height - self.H - 36 + self.PAD)

    def hide_popup(self):
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = None
        if self.get_visible() and animations_on():
            self.closing = True  # _tick fades it out
        else:
            self._gone()
        return False

    def _gone(self):
        self.closing, self.vis, self.mode = False, 0.0, "idle"
        self.hide()

    def _auto_hide(self):
        self.hide_id = None
        self.hide_popup()
        return False

    def _tick(self):
        if not self.get_visible():
            self.tick_id = None
            return False
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        if self.closing:
            self.vis -= dt / self.FADE
            if self.vis <= 0:
                self.tick_id = None
                self._gone()
                return False
        else:
            self.vis = min(1.0, self.vis + dt / self.FADE)
        self.cur_w += (self.want_w - self.cur_w) * min(1.0, dt * 10)
        if self.mode == "listening":
            level = 0.0 if self.closing else min(1.0, self.recorder.level)
            t = now - self.t0
            for i, bar in enumerate(self.levels):  # tallest in the middle, each with its own rhythm
                shape = math.sin(math.pi * (i + 1) / (self.BARS + 1)) ** 0.7
                target = level * shape * (0.7 + 0.3 * math.sin(t * 8.5 + i * 1.7))
                self.levels[i] = bar + (target - bar) * min(1.0, dt * (20 if target > bar else 7.5))
        self.queue_draw()
        return True

    def _draw(self, _w, cr):
        W, H = self.W, self.H
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        ph, pw = self.PILL_H, self.cur_w
        pad = (W - pw) / 2  # left edge of the pill
        shown = ease(self.vis)
        cr.push_group()
        cr.translate(0, 26 * (1 - shown))  # slides up while it fades in

        def pill(grow, dy=0.0):
            r = ph / 2 + grow
            cr.new_sub_path()
            cr.arc(pad + pw - ph / 2, H / 2 + dy, r, -math.pi / 2, math.pi / 2)
            cr.arc(pad + ph / 2, H / 2 + dy, r, math.pi / 2, 1.5 * math.pi)
            cr.close_path()

        if self.rgba:
            for grow in range(10, 0, -1):  # soft shadow: many faint layers
                pill(grow, 3)
                cr.set_source_rgba(0, 0, 0, 0.004 * (11 - grow))
                cr.fill()
        pill(-0.5)
        cr.set_source_rgba(*SURFACE_RGB, 0.98 if self.rgba else 1)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.13)
        cr.set_line_width(1)
        cr.stroke()

        t = time.time() - self.t0
        cx, cy = pad + 31, H / 2
        if self.mode == "listening":
            for k in range(2):  # rings that spread out from the dot
                ring = (t * 0.6 + k / 2) % 1
                cr.set_source_rgba(*self.accent, 0.34 * (1 - ring))
                cr.arc(cx, cy, 7 + 11 * ring, 0, 2 * math.pi)
                cr.fill()
            cr.set_source_rgb(*self.accent)
            cr.arc(cx, cy, 7 + 2 * max(self.levels), 0, 2 * math.pi)
            cr.fill()
        elif self.mode == "working":
            for i in range(3):
                phase = 0.5 + 0.5 * math.sin(t * 5.2 - i * 0.9)
                cr.set_source_rgba(0.95, 0.94, 0.97, 0.3 + 0.6 * phase)
                cr.arc(cx - 9 + i * 9, cy + 2 - 5 * phase, 3, 0, 2 * math.pi)
                cr.fill()
        elif self.mode == "error":
            cr.set_source_rgb(*AMBER_RGB)
            cr.arc(cx, cy, 10.5, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(*SURFACE_RGB)
            cr.set_line_width(2.5)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.move_to(cx, cy - 5)
            cr.line_to(cx, cy + 0.8)
            cr.stroke()
            cr.arc(cx, cy + 5.2, 1.5, 0, 2 * math.pi)
            cr.fill()
        else:
            cr.set_source_rgb(0.43, 0.84, 0.58)
            cr.arc(cx, cy, 6 * ease(t / 0.45), 0, 2 * math.pi)
            cr.fill()

        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(self.FONT)
        layout.set_text(self.text, -1)
        _, h = layout.get_pixel_size()
        cr.save()
        cr.rectangle(pad, 0, pw - 14, H)  # the text stays inside while the pill changes width
        cr.clip()
        cr.set_source_rgba(0.95, 0.94, 0.97, ease(t / 0.32) if animations_on() else 1)
        cr.move_to(pad + self.TEXT_X, (H - h) / 2)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

        if self.mode == "listening":
            cr.set_line_width(3)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            x0 = pad + pw - 26 - (self.BARS - 1) * self.BAR_STEP
            for i, lv in enumerate(self.levels):
                half = 0.8 + 0.7 * math.sin(t * 4 - i * 0.6) ** 2 + 15 * lv
                cr.set_source_rgba(*self.accent, min(1.0, 0.5 + lv))
                cr.move_to(x0 + i * self.BAR_STEP, cy - half)
                cr.line_to(x0 + i * self.BAR_STEP, cy + half)
                cr.stroke()
        cr.pop_group_to_source()
        cr.paint_with_alpha(shown)
        return False


class SwordPopup(Popup):
    """The listening box as a sword. Its two halves fly together like magnets when it appears and
    part when it goes; energy winds around the blade and surges with the voice. Red for dictation,
    violet for asking the AI. Everything that is not drawing is inherited from Popup."""

    SW, SH = 678, 192                 # the sword on screen (assets/make_sword.py makes it twice as big)
    W, H = SW + 192, SH + 24
    OX, OY = 96, 18                   # where the sword sits in the window
    AXIS = OY + 93                    # the middle line of the blade
    TIP, GUARD = OX + 32, OX + 458    # where the blade starts and ends
    CUT = OX + 335
    GEMS = ((OX + 491, 30), (OX + 615, 17))  # x and glow size of the two gems
    FONT = Pango.FontDescription("Pirata One, Ubuntu Sans, Sans 13")
    WORDS_END, WORDS_MAX = OX + 437, 350  # the words on the blade: how far right they go, and their room
    SPLIT = 92                        # how far each half starts from its place
    JOIN = 0.5                        # seconds for the halves to snap together
    FADE = 0.36
    COLOURS = {"red": ((1, 0.10, 0.16), (1, 0.62, 0.58)), "violet": ((0.55, 0.30, 1), (0.85, 0.76, 1))}

    effects = None  # set by App

    def __init__(self, recorder):
        self.art = {name: self._load(name) for name in self.COLOURS}  # first: raises if files are missing
        super().__init__(recorder)
        self.join_t0 = 0.0
        self.join_from = self.gap = 0.0
        self.hit_at = None            # when the halves met
        self.power = 0.0              # 0..1, how strongly the energy surges
        self.flow = 0.0               # how far the energy has travelled
        self.bits = []                # sparks and embers: [x, y, vx, vy, age, life, size]
        self.bolts, self.bolts_at = [], 0.0

    # ----- pictures

    @classmethod
    def _cut_path(self, cr, left):
        """Outline of everything left (or right) of the jagged cut, in window coordinates."""
        edge = [(9, 0), (9, self.AXIS - 18), (-5, self.AXIS - 8), (5, self.AXIS - 2),
                (-8, self.AXIS + 6), (3, self.AXIS + 11), (-6, self.AXIS + 20), (-6, self.H)]
        side = 0 if left else self.W
        cr.move_to(side, 0)
        for x, y in edge:
            cr.line_to(self.CUT + x, y)
        cr.line_to(side, self.H)
        cr.close_path()

    @classmethod
    def _load(self, name, size=1.0):
        """The sword and its glow, size times as big as in the window: {"sword": (whole, left half, right half), "glow": ...}"""
        art = {}
        for kind in ("sword", "glow"):
            png = cairo.ImageSurface.create_from_png(os.path.join(HERE, "assets", f"{kind}-{name}.png"))
            surfaces = []
            for part in ("whole", "left", "right"):
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, math.ceil(self.W * size), math.ceil(self.H * size))
                cr = cairo.Context(surf)
                cr.scale(size, size)
                if part != "whole":
                    self._cut_path(cr, part == "left")
                    cr.clip()
                cr.translate(self.OX, self.OY)
                cr.scale(self.SW / png.get_width(), self.SH / png.get_height())
                cr.set_source_surface(png, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_BEST)
                cr.paint()
                surfaces.append(surf)
            art[kind] = surfaces
        return art

    # ----- state

    def show_state(self, mode, text, hide_after=None, accent=None):
        if self.closing or not self.get_visible():
            self.join_from = max(self.gap, 24) if self.closing else self.SPLIT
            self.join_t0, self.hit_at = time.time(), None
            if not self.closing:
                self.bits, self.power = [], 0.0
            if not animations_on():
                self.join_from, self.hit_at = 0, 0.0
            elif self.effects:
                self.effects.play("sword-join")  # its blow comes when the halves meet
        if accent is None and self.mode != "idle" and mode != "listening":
            accent = self.accent  # "Transcribing…" keeps the colour of what it belongs to
        return super().show_state(mode, text, hide_after, accent)

    def hide_popup(self):
        if self.effects and self.get_visible() and not self.closing:
            if self.hit_at is None:
                self.effects.stop()  # gone before the halves met
            else:
                self.effects.play("sword-part")
        return super().hide_popup()

    def set_text(self, text):
        self.text = text
        self.words = self.create_pango_layout("")
        self.words.set_font_description(self.FONT)
        self.words.set_markup(f'<span letter_spacing="700">{esc(text)}</span>', -1)
        self.words_w, self.words_h = self.words.get_pixel_size()
        self.want_w = min(self.words_w, self.WORDS_MAX)
        self.queue_draw()
        return False

    def _place(self):
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        self.move(area.x + (area.width - self.W) // 2, area.y + area.height - self.H - 6)

    def _tick(self):
        now, before = time.time(), self.last_tick
        if not super()._tick():
            return False
        dt = min(0.1, now - before)
        if self.closing:
            self.gap = max(self.gap, self.SPLIT * 0.8 * (1 - self.vis) ** 1.6)
        elif self.hit_at is None:
            x = (now - self.join_t0) / self.JOIN
            self.gap = self.join_from * (1 - x ** 3)  # slow at first, then pulled in hard
            if x >= 1:
                self.gap, self.hit_at = 0.0, now
                self.power = 1.0
                if self.effects:
                    x0, y0 = self.get_position()
                    violet = self.accent == self.VIOLET
                    self.effects.wave(x0 + self.CUT, y0 + self.AXIS, self.COLOURS["violet" if violet else "red"][0])
                for _ in range(26):
                    angle, speed = random.uniform(0, 2 * math.pi), random.uniform(60, 260)
                    self.bits.append([self.CUT, self.AXIS, speed * math.cos(angle), speed * math.sin(angle) * 0.7,
                                      0.0, random.uniform(0.25, 0.6), random.uniform(1, 2.2)])
        voice = min(1.0, self.recorder.level)
        want = {"listening": 0.28 + 0.72 * voice, "working": 0.6}.get(self.mode, 0.15)
        self.power += (want - self.power) * min(1.0, dt * (14 if want > self.power else 4))
        self.flow += dt * (3 + 7 * self.power)
        # Embers rise from the blade
        if self.hit_at and not self.closing and len(self.bits) < 40 and random.random() < dt * 34 * self.power:
            self.bits.append([random.uniform(self.TIP + 20, self.GEMS[0][0]), self.AXIS + random.uniform(-12, 4),
                              random.uniform(-14, 14), random.uniform(-52, -22), 0.0,
                              random.uniform(0.5, 1.1), random.uniform(0.8, 1.7)])
        for b in self.bits:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += dt
        self.bits = [b for b in self.bits if b[4] < b[5]]
        # Lightning: new shapes many times a second
        if now - self.bolts_at > 0.07:
            self.bolts_at = now
            self.bolts = []
            if self.hit_at and animations_on():
                for _ in range(3):
                    if random.random() < self.power * 0.8:
                        x = random.uniform(self.TIP + 10, self.GUARD - 90)
                        self.bolts.append(self._bolt(x, self.AXIS + random.choice((-11, 11)),
                                                     x + random.uniform(45, 100),
                                                     self.AXIS + random.choice((-1, 1)) * random.uniform(14, 34)))
            elif self.gap > 3:  # the halves reach for each other
                for _ in range(2):
                    self.bolts.append(self._bolt(self.CUT - self.gap, self.AXIS + random.uniform(-9, 9),
                                                 self.CUT + self.gap, self.AXIS + random.uniform(-9, 9)))
        return True

    @staticmethod
    def _bolt(x1, y1, x2, y2, steps=7):
        points = [(x1, y1)]
        for i in range(1, steps):
            points.append((x1 + (x2 - x1) * i / steps + random.uniform(-4, 4),
                           y1 + (y2 - y1) * i / steps + random.uniform(-8, 8)))
        return points + [(x2, y2)]

    # ----- drawing

    @staticmethod
    def _glow_line(cr, points, colour, core, alpha, width):
        """A line of light: wide and faint, then thin and bright."""
        cr.move_to(*points[0])
        for p in points[1:]:
            cr.line_to(*p)
        for w, a, c in ((width * 4.5, 0.16, colour), (width * 2, 0.42, colour), (width * 0.8, 0.95, core)):
            cr.set_line_width(w)
            cr.set_source_rgba(*c, a * alpha)
            cr.stroke_preserve()
        cr.new_path()

    @staticmethod
    def _light(cr, x, y, r, colour, alpha):
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0, *colour, alpha)
        g.add_color_stop_rgba(1, *colour, 0)
        cr.set_source(g)
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()

    def _strands(self, cr, front, colour, core):
        """Energy winding around the blade: the parts in front of it, or the parts behind it."""
        reach = self.GUARD + 10 - self.TIP
        for k in range(3):
            run = []
            for i in range(0, 73):
                u = i / 72
                turn = u * (15, 10.5, 19)[k] + self.flow * (1, 0.8, 1.25)[k] + k * 2.1
                # -0.15: both sides overlap a little, so no gap shows where they meet
                if math.cos(turn) * (1 if front else -1) > -0.15:
                    size = (13 + 15 * self.power) * math.sin(math.pi * min(1, u * 1.15 + 0.03)) ** 0.6 \
                        if u * 1.15 + 0.03 < 1 else 0
                    size *= 0.72 + 0.28 * math.sin(self.flow * 0.9 + u * 8 + k * 2)
                    run.append((self.TIP + reach * u, self.AXIS + size * math.sin(turn)))
                elif run:
                    self._strand(cr, run, colour, core)
                    run = []
            self._strand(cr, run, colour, core)

    def _strand(self, cr, run, colour, core):
        if len(run) > 1:
            self._glow_line(cr, run, colour, core, 0.25 + 0.7 * self.power, 1.5)

    def _halves(self, cr, kind, alpha):
        whole, left, right = self.art[self.hue][kind]
        for surf, dx in (((whole, 0),) if self.gap < 0.5 else ((left, -self.gap), (right, self.gap))):
            cr.set_source_surface(surf, dx, 0)
            cr.paint_with_alpha(min(1.0, alpha))

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        now = time.time()
        self.hue = "violet" if self.accent == self.VIOLET else "red"
        colour, core = self.COLOURS[self.hue]
        joined = self.gap < 0.5
        since = now - self.hit_at if self.hit_at else 9.0
        flash = math.exp(-6 * since)
        cr.push_group()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.save()
        if since < 0.4:  # the blow of the halves meeting
            cr.translate(3 * flash * math.sin(since * 70), 2 * flash * math.cos(since * 55))

        self._halves(cr, "glow", 0.3 + 0.55 * self.power + 0.1 * math.sin(now * 3) + 0.4 * flash)
        if joined:
            self._strands(cr, False, colour, core)
        self._halves(cr, "sword", 1)
        if joined:
            sword = self.art[self.hue]["sword"][0]
            # A wave of light runs from the gem to the tip, on the sword only
            x = self.GUARD + 60 - (self.flow * 0.11 % 1) * (self.GUARD + 120 - self.TIP)
            g = cairo.LinearGradient(x - 55, 0, x + 55, 0)
            g.add_color_stop_rgba(0, *colour, 0)
            g.add_color_stop_rgba(0.4, *core, 0.25 + 0.5 * self.power)
            g.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(g)
            cr.mask_surface(sword, 0, 0)
            self._strands(cr, True, colour, core)
        beat = 0.5 + 0.5 * math.sin(now * 4.5)
        for x, r in self.GEMS:
            self._light(cr, x + self.gap, self.AXIS, r * (0.8 + 0.5 * self.power), core,
                        0.2 + 0.2 * beat + 0.4 * self.power)
        if not joined:  # the broken ends glow
            for side in (-1, 1):
                self._light(cr, self.CUT + side * self.gap, self.AXIS, 26, colour, 0.75)
        for bolt in self.bolts:
            self._glow_line(cr, bolt, colour, core, 0.85, 1.1)
        if since < 0.6:
            self._light(cr, self.CUT, self.AXIS, 30 + 90 * ease(since / 0.4), core, 0.95 * flash)
            cr.save()  # a ring of force
            cr.translate(self.CUT, self.AXIS)
            cr.scale(1, 0.55)
            cr.arc(0, 0, 14 + 210 * since, 0, 2 * math.pi)
            cr.restore()
            cr.set_line_width(2)
            cr.set_source_rgba(*colour, 0.8 * flash)
            cr.stroke()
        if self.mode == "error":  # only problems need words; the sword itself shows the rest
            self._engrave(cr, colour, core)
        for x, y, _vx, _vy, age, life, size in self.bits:
            left = 1 - age / life
            cr.set_source_rgba(*colour, 0.35 * left)
            cr.arc(x, y, size * 2.2, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(*core, left)
            cr.arc(x, y, size * 0.9, 0, 2 * math.pi)
            cr.fill()
        cr.restore()
        cr.pop_group_to_source()
        cr.paint_with_alpha(ease(self.vis))
        return False

    def _engrave(self, cr, colour, core):
        """The words, glowing on the blade. While the sword is in two, so are they."""
        t = time.time() - self.t0
        shown = ease(t / 0.32) if animations_on() else 1
        half = self.cur_w / 2
        x = min(self.CUT, self.WORDS_END - half)  # on the cut, so the words are cut in half too
        # Darken the blade behind the words so they are easy to read
        dark = cairo.LinearGradient(x - half - 34, 0, x + half + 34, 0)
        edge = 34 / (2 * half + 68)
        for at, alpha in ((0, 0), (edge, 0.86), (1 - edge, 0.86), (1, 0)):
            dark.add_color_stop_rgba(at, 0.05, 0.03, 0.05, alpha)
        if self.mode == "error":
            colour = light = AMBER_RGB
        else:
            light = tuple(0.35 * c + 0.65 for c in core)
        if self.mode == "working":  # a shine runs through the letters
            at = x - half - 60 + (t * 0.7 % 1) * (2 * half + 120)
            fill = cairo.LinearGradient(at - 60, 0, at + 60, 0)
            for stop, c in ((0, core), (0.5, (1, 1, 1)), (1, core)):
                fill.add_color_stop_rgba(stop, *c, shown * (1 if stop == 0.5 else 0.72))
        else:
            fill = cairo.SolidPattern(*light, shown)
        scale = min(1.0, self.WORDS_MAX / self.words_w)
        whole, left, right = self.art[self.hue]["sword"]
        for part, surf, dx in ((("whole", whole, 0),) if self.gap < 0.5 else
                               (("left", left, -self.gap), ("right", right, self.gap))):
            cr.save()
            cr.translate(dx, 0)
            if part != "whole":
                self._cut_path(cr, part == "left")
                cr.clip()
            cr.save()
            cr.rectangle(0, self.AXIS - 10.5, self.W, 21.5)  # the blade's bright edges stay
            cr.clip()
            cr.set_source(dark)
            cr.mask_surface(surf, 0, 0)
            cr.restore()

            def words():
                cr.save()
                cr.translate(x - scale * self.words_w / 2, self.AXIS + 0.5 - scale * self.words_h / 2)
                cr.scale(scale, scale)
                PangoCairo.layout_path(cr, self.words)
                cr.restore()

            words()
            for width, alpha in ((7, 0.16), (3.5, 0.34)):
                cr.set_line_width(width)
                cr.set_source_rgba(*colour, alpha * shown * (0.7 + 0.6 * self.power))
                cr.stroke_preserve()
            cr.new_path()
            words()
            cr.set_source(fill)
            cr.fill()
            cr.restore()


def make_popup(cfg, recorder):
    if cfg["listening_style"] == "sword":
        try:
            return SwordPopup(recorder)
        except Exception as err:  # e.g. the pictures are missing: dictation must still work
            log.warning("cannot show the sword (%s); using the pill", err)
    return Popup(recorder)


# --------------------------------------------------------------------------- answer box

CARD_CSS = """
#answer-card { background: transparent; }
#answer-card .card {
  background-color: #131118; background-image: none;
  border: 1px solid #4A4556;
  border-radius: 3px;
  box-shadow: 0 5px 14px rgba(0, 0, 0, 0.5), inset 0 0 26px rgba(124, 77, 255, 0.10);
}
#answer-card label { color: #F2F0F7; text-shadow: none; }
#answer-card .question {
  font-family: "Pirata One", "Ubuntu Sans"; font-weight: 400; font-size: 17pt; letter-spacing: 0.4px;
  color: #F0E9FF; text-shadow: 0 0 7px rgba(139, 80, 255, 0.75);
}
#answer-card .status { font-family: "Pirata One", "Ubuntu Sans"; font-size: 15pt; letter-spacing: 0.4px; }
#answer-card .picture { border: 1px solid #6B5E8C; background-color: #0B0A0E; }
#answer-card .caption { font-size: 12.5pt; font-weight: 600; }
#answer-card .status.error { color: #FBCF7A; }
#answer-card .hint { color: #B3AEC0; font-size: 11pt; }
#answer-card .footer { color: #9A94A9; font-size: 10pt; }
#answer-card textview, #answer-card textview text {
  background-color: transparent; background-image: none;
  color: #F2F0F7; font-family: "Ubuntu Sans", "Ubuntu", sans-serif; font-size: 12.5pt;
}
#answer-card textview text selection { background-color: #6D4FC4; color: #FFFFFF; }
#answer-card button {
  background: none; border: none; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none;
  outline-style: none; min-width: 32px; min-height: 32px; padding: 0; border-radius: 3px;
  color: #B3AEC0; transition: background-color 150ms ease-out, color 150ms ease-out;
}
#answer-card button:hover { background-color: rgba(255, 255, 255, 0.09); color: #FFFFFF; }
#answer-card button:active { background-color: rgba(255, 255, 255, 0.15); }
#answer-card button.action { background-color: rgba(139, 80, 255, 0.12); border: 1px solid #5A5070; padding: 0 13px 0 11px; }
#answer-card button.action:hover { background-color: rgba(139, 80, 255, 0.30); border-color: #A78BFA; }
#answer-card button.action label { color: #F2F0F7; font-size: 10.5pt; font-weight: 500; }
#answer-card entry {
  background-color: #1C1926; background-image: none; border: 1px solid #4A4556; border-radius: 3px;
  box-shadow: none; outline-style: none; min-height: 34px; padding: 0 11px;
  color: #F2F0F7; caret-color: #A78BFA; font-family: "Ubuntu Sans", "Ubuntu", sans-serif; font-size: 11.5pt;
}
#answer-card entry:focus { border-color: #A78BFA; }
#answer-card entry selection { background-color: #6D4FC4; color: #FFFFFF; }
#answer-card .page { color: #B3AEC0; font-size: 10.5pt; }
#answer-card button:disabled { color: #4A4556; }
#answer-card scrollbar, #answer-card scrollbar trough { background: none; border: none; }
#answer-card scrollbar slider {
  background-color: rgba(255, 255, 255, 0.28); border: none; border-radius: 4px; min-width: 4px;
}
/* Text fades out where there is more to scroll to */
#answer-card undershoot.top {
  background-color: transparent; background-size: 100% 22px; background-repeat: no-repeat;
  background-position: top; padding: 0; border: none; box-shadow: none;
  background-image: linear-gradient(to bottom, #131118, rgba(19, 17, 24, 0));
}
#answer-card undershoot.bottom {
  background-color: transparent; background-size: 100% 22px; background-repeat: no-repeat;
  background-position: bottom; padding: 0; border: none; box-shadow: none;
  background-image: linear-gradient(to top, #131118, rgba(19, 17, 24, 0));
}
#answer-card .pill {
  background-color: #131118; background-image: none;
  border: 1px solid #6B5E8C;
  border-radius: 4px;
  padding: 12px 18px 12px 14px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.42);
  transition: background-color 150ms ease-out;
}
#answer-card .pill:hover { background-color: #241D36; border-color: #A78BFA; }
#answer-card .pill label { font-family: "Pirata One", "Ubuntu Sans"; font-size: 15pt; letter-spacing: 0.4px; }
#answer-card .pill image { color: #B3AEC0; }
"""

ACCENT = "#A78BFA"
MONO = "Ubuntu Sans Mono"


def esc(s):
    return GLib.markup_escape_text(s, -1)


def md_inline(s, open_ended=False):
    """One line of Markdown -> Pango markup: **bold**, *italic*, `code`, [links](...)."""
    if open_ended:  # the model is still writing this line: close what it opened, so it shows formatted
        if s.count("`") % 2:
            s += "`"
        if s.count("**") % 2:
            s += "**"
    out = []
    for i, part in enumerate(re.split(r"(`[^`]+`)", s)):
        if i % 2:
            out.append(f'<span font_family="{MONO}" foreground="#DDD6FE" background="#302D3B">'
                       f"\u2009{esc(part[1:-1])}\u2009</span>")
            continue
        t = esc(part)
        t = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"__(?=\S)(.+?)(?<=\S)__", r"<b>\1</b>", t)
        t = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<i>\1</i>", t)
        t = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", t)
        out.append(t)
    return "".join(out)


def render_line(line, in_code, open_ended=False):
    """One line of Markdown -> (kind, prefix markup, body markup, in_code after it).
    body is None for lines that show nothing (code fences); kind "gap" is a blank line."""
    if re.match(r"\s*```", line):
        return None, "", None, not in_code
    if in_code:
        return "code", "", esc(line.expandtabs(4)) or " ", True
    s = line.rstrip()
    if not s.strip() or re.fullmatch(r"\s*([-*_]\s*){3,}", s):
        return "gap", "", "", False
    m = re.match(r"(#{1,6})\s+(.*)", s)
    if m:
        return "heading", "", f"<b>{md_inline(m.group(2).strip('# '), open_ended)}</b>", False
    m = re.match(r"(\s*)[-*+\u2022]\s+(.*)", s)
    if m:
        depth = min(len(m.group(1).expandtabs(4)) // 2, 3)
        return (f"item{depth}", f'<span foreground="{ACCENT}">\u2022</span>  ',
                md_inline(m.group(2), open_ended), False)
    m = re.match(r"(\s*)(\d{1,3})[.)]\s+(.*)", s)
    if m:
        depth = min(len(m.group(1).expandtabs(4)) // 2, 3)
        return (f"item{depth}", f'<span foreground="{ACCENT}"><b>{m.group(2)}.</b></span>  ',
                md_inline(m.group(3), open_ended), False)
    m = re.match(r"\s*>\s?(.*)", s)
    if m:
        return "quote", "", f"<i>{md_inline(m.group(1), open_ended)}</i>", False
    return "text", "", md_inline(s, open_ended), False


def valid_markup(markup):
    try:
        Pango.parse_markup(markup, -1, "\0")
        return True
    except GLib.Error:
        return False


def md_to_plain(text):
    """The answer as plain text, for the copy button."""
    out = []
    for line in text.strip().splitlines():
        if re.match(r"\s*```", line):
            continue
        line = re.sub(r"^(\s*)[-*+]\s+", "\\1\u2022 ", line)
        line = re.sub(r"^#{1,6}\s+", "", line)
        out.append(line.replace("**", "").replace("__", "").replace("`", ""))
    return "\n".join(out)


class MarkdownView:
    """Shows Markdown in a Gtk.TextView while it streams in. Finished lines are added once;
    only the line still being written is drawn again, so the view does not jump or flicker."""

    TEXT_LEFT = 22  # the view's own left margin
    ITEM_COL = 30   # room for a list item's bullet or number; its text starts after this

    def __init__(self, view):
        self.view = view
        b = self.buf = view.get_buffer()
        b.create_tag("code", family=MONO, size_points=11.5, foreground="#E4DEF7",
                     paragraph_background="#27252F", pixels_below_lines=0, pixels_above_lines=0,
                     pixels_inside_wrap=1, left_margin=self.TEXT_LEFT)
        b.create_tag("gap", size_points=4, pixels_below_lines=0, pixels_inside_wrap=0)
        b.create_tag("heading", size_points=13.5, pixels_above_lines=4)
        b.create_tag("quote", foreground="#C9C3D6", left_margin=self.TEXT_LEFT + 12)
        self.item_tags = {}
        self.reset()

    def reset(self):
        self.buf.set_text("")
        self.done = 0  # lines that are final and already shown
        self.shown = ""  # the text of those lines
        self.in_code = False
        self.want_gap = False
        if getattr(self, "tail", None) is not None:
            self.buf.delete_mark(self.tail)
        self.tail = self.buf.create_mark(None, self.buf.get_start_iter(), True)

    def _item_tag(self, depth, prefix):
        """Hanging indent: the text of all list items lines up, with bullets and numbers
        (1. as well as 10.) right-aligned before it."""
        layout = self.view.create_pango_layout("")
        layout.set_markup(prefix, -1)
        width = layout.get_pixel_size()[0]
        key = (depth, width)
        if key not in self.item_tags:
            left = self.TEXT_LEFT + 18 * depth + max(0, self.ITEM_COL - width)
            self.item_tags[key] = self.buf.create_tag(None, left_margin=left, indent=-width)
        return self.item_tags[key]

    def _insert(self, kind, prefix, body, gap):
        b = self.buf
        if gap:
            b.insert_with_tags_by_name(b.get_end_iter(), "\n ", "gap")
        if b.get_char_count():
            b.insert(b.get_end_iter(), "\n")
        start = b.get_char_count()
        markup = prefix + body
        if not valid_markup(markup):  # e.g. bold and italic crossing: show it without formatting
            markup = re.sub(r"<[^>]*>", "", markup)
            if not valid_markup(markup):
                markup = esc(html.unescape(markup))
        b.insert_markup(b.get_end_iter(), markup, -1)
        tag = None
        if kind.startswith("item"):
            tag = self._item_tag(int(kind[4:]), prefix)
        elif kind in ("code", "heading", "quote"):
            tag = b.get_tag_table().lookup(kind)
        if tag is not None:
            b.apply_tag(tag, b.get_iter_at_offset(start), b.get_end_iter())

    def set_text(self, text, final=False):
        if not text.startswith(self.shown):  # not just more of the same text: draw it all again
            self.reset()
        lines = text.split("\n")
        tail = "" if final else lines.pop()
        b = self.buf
        b.delete(b.get_iter_at_mark(self.tail), b.get_end_iter())
        for line in lines[self.done:]:
            kind, prefix, body, self.in_code = render_line(line, self.in_code)
            if body is None:
                continue
            if kind == "gap":
                self.want_gap = b.get_char_count() > 0
                continue
            self._insert(kind, prefix, body, self.want_gap)
            self.want_gap = False
        self.done = len(lines)
        self.shown = "".join(line + "\n" for line in lines)
        b.move_mark(self.tail, b.get_end_iter())
        if tail:
            kind, prefix, body, _ = render_line(tail, self.in_code, open_ended=True)
            if body is not None and kind != "gap":
                self._insert(kind, prefix, body, self.want_gap)


def diamond(cr, x, y, rx, ry):
    cr.move_to(x, y - ry)
    cr.line_to(x + rx, y)
    cr.line_to(x, y + ry)
    cr.line_to(x - rx, y)
    cr.close_path()


def draw_gem(cr, cx, cy, r, glow=0.0, room=None):
    """The AI mark: a cut violet gem in a steel setting, like the one in the sword.
    glow (0..1) adds a soft halo that fits within room (the radius available)."""
    if glow > 0:
        SwordPopup._light(cr, cx, cy, room or r * 1.6, (0.55, 0.30, 1), 0.7 * glow)
    w = r * 0.74
    diamond(cr, cx, cy, w * 1.32, r * 1.26)
    steel = cairo.LinearGradient(cx - r, cy - r, cx + r, cy + r)
    steel.add_color_stop_rgb(0, 0.80, 0.78, 0.86)
    steel.add_color_stop_rgb(0.5, 0.30, 0.28, 0.36)
    steel.add_color_stop_rgb(1, 0.56, 0.54, 0.64)
    cr.set_source(steel)
    cr.fill()
    facets = (((0, -r), (w, 0), (0.60, 0.36, 1.0)), ((w, 0), (0, r), (0.33, 0.13, 0.72)),
              ((0, r), (-w, 0), (0.44, 0.20, 0.88)), ((-w, 0), (0, -r), (0.80, 0.66, 1.0)))
    for (x1, y1), (x2, y2), colour in facets:
        cr.move_to(cx, cy)
        cr.line_to(cx + x1, cy + y1)
        cr.line_to(cx + x2, cy + y2)
        cr.close_path()
        cr.set_source_rgb(*colour)
        cr.fill()
    diamond(cr, cx, cy, w * 0.42, r * 0.42)
    cr.set_source_rgba(0.93, 0.87, 1, 0.75 + 0.25 * glow)
    cr.fill()


class AnswerCard(Gtk.Window):
    """A dark steel box with the violet sword on its top edge; it shows the AI's answer as it is
    written. It never takes the keyboard focus by itself, so typing carries on where it was."""

    WIDTH = 540  # the card, without its shadow
    PAD = 16     # see-through room around the card for the shadow
    LIFT = 56    # more of it above, for the sword that sticks out and Rush, who stands on it
    RUSH_X = -76  # where he stands, from the middle of the box: on the blade, left of the cut
    BLADE = 0.56  # size of the sword compared with the listening box
    SIDE = 58    # more room left and right, for the halves when they are apart
    APART = 34   # how far each half is from its place while the AI thinks
    JOIN = 0.5   # seconds for the halves to snap together

    effects = None  # set by App

    def __init__(self, model, position=None):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.model_name = rush.NAME + " \u00b7 " + model.split(":")[0]
        self.position = {"right": 143, "top": 452, **position} if isinstance(position, dict) else None  # None: centre
        self.set_name("answer-card")
        self.set_title(rush.NAME)
        self.set_decorated(False)
        self.set_resizable(False)  # the window follows the size of what it shows
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_focus_on_map(False)
        self.set_gravity(Gdk.Gravity.NORTH_WEST)  # grows down from where it is
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CARD_CSS.encode())
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.connect("draw", self._clear)
        self.connect("key-press-event", self._on_key)
        self.connect("delete-event", lambda *_: self.close_card() or True)

        self.on_close = None  # set by App: stops the AI when the box is closed
        self.on_ask = None    # set by App: called with what is typed in the reply field
        self.turns = []       # the chat: {"question", "text", "footer", "picture", "pixbuf"}, oldest first
        self.at = 0           # which of them is on show; len(turns) is a new one
        self.asked = ""
        self.gen = 0          # which question the box is showing; older answers are ignored
        self.busy = False
        self.failed = False
        self.answer = ""
        self.t0 = time.time()
        self.tick_id = None
        self.pending = None
        self.pending_lock = threading.Lock()
        self.stick_to_end = True
        self.max_height = 540
        self.fit_pending = False
        self.want_h = self.cur_h = 1  # height of the answer area: wanted, and right now
        self.grow_id = None
        self.fade_id = None
        self.closing = False
        self.done_at = 0.0

        self.rush = rush.Rush()
        self.mood_at = 0.0    # when his mood last changed
        self.gap = 0.0        # how far each half is from its place right now
        self.apart = False    # True while the halves wait for the answer
        self.join_t0 = self.join_from = 0.0  # when and from where they started to come together
        self.hit_at = 0.0     # when they met
        self.last_tick = 0.0
        self.home = None      # where the box was before it was minimized
        self.drawing = False
        self.shown = 1.0      # 0..1 while the box fades in or out
        try:
            self.art = SwordPopup._load("violet", self.BLADE)
        except Exception as err:  # the box works without its sword
            log.warning("no sword on the answer box: %s", err)
            self.art = None
        self.content = self._build()
        self.connect("size-allocate", lambda *_: self._shape())
        self.add(self.content)
        self.content.show_all()
        self.hint.hide()

    # ----- building

    def _icon_button(self, icon, tip, handler):
        b = Gtk.Button()
        b.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.set_tooltip_text(tip)
        b.set_valign(Gtk.Align.START)
        b.connect("clicked", handler)
        return b

    def _action_button(self, icon, text, tip, handler):
        """A button with an icon and a word. Returns (button, its image, its label)."""
        b = Gtk.Button()
        image, label = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), Gtk.Label(label=text)
        row = Gtk.Box(spacing=6)
        row.pack_start(image, False, False, 0)
        row.pack_start(label, False, False, 0)
        b.add(row)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.set_tooltip_text(tip)
        b.get_style_context().add_class("action")
        b.connect("clicked", handler)
        return b, image, label

    def _build(self):
        content = Gtk.EventBox()  # catches the clicks while the halves are apart, see _on_split_click
        content.set_visible_window(False)
        content.connect("button-press-event", self._on_split_click)
        content.connect("draw", self._draw_halves)
        content.connect_after("draw", self._draw_frame)
        outer = self.holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.add(outer)
        outer.set_margin_start(self.PAD + self.SIDE)
        outer.set_margin_end(self.PAD + self.SIDE)
        outer.set_margin_top(self.LIFT + self.PAD - 4)
        outer.set_margin_bottom(self.PAD + 4)
        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(270)
        outer.pack_start(self.stack, True, True, 0)

        card = self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.get_style_context().add_class("card")
        card.set_size_request(self.WIDTH, -1)

        header = Gtk.Box(spacing=4)
        header.set_margin_start(19)
        header.set_margin_end(14)
        header.set_margin_top(10)
        self.orb = Gtk.DrawingArea()
        self.orb.set_size_request(30, 30)
        self.orb.set_valign(Gtk.Align.START)
        self.orb.set_margin_top(30)
        self.orb.connect("draw", self._draw_orb)
        self.question = Gtk.Label(xalign=0)  # what it heard, as the title
        self.question.set_line_wrap(True)
        self.question.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.question.set_lines(3)
        self.question.set_ellipsize(Pango.EllipsizeMode.END)
        self.question.set_max_width_chars(40)
        self.question.set_valign(Gtk.Align.START)
        self.question.set_margin_top(31)  # below the sword's guard
        self.question.set_margin_start(6)
        self.question.set_margin_end(6)
        self.question.get_style_context().add_class("question")
        header.pack_start(self.orb, False, False, 0)
        header.pack_start(self.question, True, True, 0)
        close = self.close_btn = self._icon_button(
            "window-close-symbolic", "Close (Esc)", lambda *_: self.close_card())
        mini = self.mini_btn = self._icon_button("window-minimize-symbolic", "Minimize", lambda *_: self.minimize())
        for b in (close, mini):
            header.pack_end(b, False, False, 0)
        drag = Gtk.EventBox()  # drag the box by its top bar
        drag.add(header)
        drag.connect("button-press-event", self._on_drag)

        self.body = Gtk.Stack()
        self.body.set_hhomogeneous(False)
        self.body.set_vhomogeneous(False)
        self.body.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.body.set_transition_duration(270)
        waiting = Gtk.Box(spacing=12)
        waiting.set_margin_start(22)
        waiting.set_margin_end(18)
        waiting.set_margin_top(14)
        waiting.set_margin_bottom(4)
        self.dots = Gtk.DrawingArea()
        self.dots.set_size_request(36, 24)
        self.dots.set_valign(Gtk.Align.START)
        self.dots.connect("draw", self._draw_dots)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.status = Gtk.Label(xalign=0)
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(46)
        self.status.get_style_context().add_class("status")
        self.hint = Gtk.Label(xalign=0)
        self.hint.set_line_wrap(True)
        self.hint.set_max_width_chars(46)
        self.hint.get_style_context().add_class("hint")
        texts.pack_start(self.status, False, False, 0)
        texts.pack_start(self.hint, False, False, 0)
        waiting.pack_start(self.dots, False, False, 0)
        waiting.pack_start(texts, True, True, 0)

        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_cursor_visible(False)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.set_left_margin(MarkdownView.TEXT_LEFT)
        self.view.set_right_margin(14)
        self.view.set_top_margin(13)
        self.view.set_bottom_margin(2)
        self.view.set_pixels_below_lines(5)
        self.view.set_pixels_inside_wrap(3)
        self.md = MarkdownView(self.view)
        self.view.connect("size-allocate", self._fit_soon)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_propagate_natural_height(True)
        self.scroll.set_max_content_height(self.max_height)
        self.scroll.set_margin_end(9)  # keeps the scroll bar inside the frame
        self.scroll.add(self.view)
        adj = self.scroll.get_vadjustment()
        adj.connect("changed", self._keep_at_end)
        adj.connect("value-changed", self._on_scrolled)
        self.body.add_named(waiting, "waiting")
        self.body.add_named(self.scroll, "answer")
        self.picture = None  # the picture on show, in full size
        self.image = Gtk.Image()
        self.image.get_style_context().add_class("picture")
        self.image.set_halign(Gtk.Align.CENTER)
        self.caption = Gtk.Label(xalign=0.5)
        self.caption.get_style_context().add_class("caption")
        self.about = Gtk.Label(xalign=0.5)
        self.about.get_style_context().add_class("hint")
        for label in (self.caption, self.about):
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(40)
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        frame.set_margin_top(14)
        frame.set_margin_start(20)
        frame.set_margin_end(20)
        frame.pack_start(self.image, False, False, 0)
        self.caption.set_margin_top(8)
        frame.pack_start(self.caption, False, False, 0)
        frame.pack_start(self.about, False, False, 0)
        self.body.add_named(frame, "picture")

        self.footer = Gtk.Label(xalign=0)
        self.footer.get_style_context().add_class("footer")
        self.footer.set_ellipsize(Pango.EllipsizeMode.END)
        self.stop_btn, _, _ = self._action_button(
            "media-playback-stop-symbolic", "Stop", "Stop writing", lambda *_: self.stop_writing())
        self.copy_btn, self.copy_icon, self.copy_label = self._action_button(
            "edit-copy-symbolic", "Copy", "Copy the answer", self._copy)
        self.new_btn, _, _ = self._action_button(
            "list-add-symbolic", "New chat", "Forget this chat and start again", lambda *_: self.new_chat())
        self.reply = Gtk.Entry()
        self.reply.set_placeholder_text(f"Reply to {rush.NAME}, or hold both Ctrl keys")
        self.reply.set_width_chars(12)
        self.reply.connect("activate", self._on_reply)
        self.back_btn = self._icon_button("go-previous-symbolic", "Earlier answer", lambda *_: self._view(self.at - 1))
        self.next_btn = self._icon_button("go-next-symbolic", "Later answer", lambda *_: self._view(self.at + 1))
        self.page = Gtk.Label()
        self.page.get_style_context().add_class("page")
        self.pages = Gtk.Box(spacing=2)
        for w in (self.back_btn, self.page, self.next_btn):
            self.pages.pack_start(w, False, False, 0)
        self.reply_row = Gtk.Box(spacing=8)
        self.reply_row.set_margin_start(20)
        self.reply_row.set_margin_end(16)
        self.reply_row.set_margin_top(14)
        self.reply_row.pack_start(self.pages, False, False, 0)
        self.reply_row.pack_start(self.reply, True, True, 0)
        for b in (self.stop_btn, self.copy_btn, self.new_btn, self.pages, self.reply_row):  # _buttons() decides which show
            b.show_all()
            b.set_no_show_all(True)
        bottom = Gtk.Box(spacing=8)
        bottom.set_size_request(-1, 32)
        bottom.set_margin_start(22)
        bottom.set_margin_end(16)
        bottom.set_margin_top(14)
        bottom.set_margin_bottom(20)
        bottom.pack_start(self.footer, True, True, 0)
        bottom.pack_end(self.copy_btn, False, False, 0)
        bottom.pack_end(self.stop_btn, False, False, 0)
        bottom.pack_end(self.new_btn, False, False, 0)

        card.pack_start(drag, False, False, 0)
        card.pack_start(self.body, False, False, 0)
        card.pack_start(self.reply_row, False, False, 0)
        card.pack_start(bottom, False, False, 0)

        pill = Gtk.Box(spacing=8)
        pill.get_style_context().add_class("pill")
        self.pill_orb = Gtk.DrawingArea()
        self.pill_orb.set_size_request(24, 24)
        self.pill_orb.connect("draw", self._draw_orb)
        self.pill_label = Gtk.Label(label="Answer")
        pill.pack_start(self.pill_orb, False, False, 0)
        pill.pack_start(self.pill_label, False, False, 0)
        pill.pack_start(Gtk.Image.new_from_icon_name("pan-up-symbolic", Gtk.IconSize.MENU), False, False, 0)
        pill_box = Gtk.EventBox()
        pill_box.add(pill)
        pill_box.set_halign(Gtk.Align.END)
        pill_box.set_valign(Gtk.Align.END)
        pill_box.connect("button-release-event", lambda *_: self.expand())
        pill_box.connect("realize", lambda w: w.get_window().set_cursor(
            Gdk.Cursor.new_from_name(w.get_display(), "pointer")))
        pill_box.set_tooltip_text("Show the answer")

        self.stack.add_named(card, "card")
        self.stack.add_named(pill_box, "pill")
        return content

    # ----- what it shows

    def begin(self, question):
        """A new question: show it with a "thinking" animation. Returns its number."""
        self.gen += 1
        self.busy, self.failed, self.answer, self.picture = True, False, "", None
        self.asked, self.at = question, len(self.turns)
        self.body.set_interpolate_size(False)
        self.t0 = time.time()
        self.stick_to_end = True
        self.question.set_text(question)
        self._waiting(f"{rush.NAME} is thinking\u2026")
        self.md.reset()
        self._set_height(1)
        self.want_h = 1
        self.footer.set_text(f"{self.model_name} \u00b7 on this laptop")
        self._buttons()
        self.pill_label.set_text(f"{rush.NAME} is thinking\u2026")
        fresh = self.closing or not self.get_visible()
        self.expand()
        self.apart = animations_on()
        if fresh:
            self.gap = self.SIDE - 6.0 if self.apart else 0.0
            self._place()
            self._fade(True)
            self.show()
        self._animate()
        return self.gen

    def _waiting(self, status, hint="", error=False):
        self.status.set_text(status)
        ctx = self.status.get_style_context()
        (ctx.add_class if error else ctx.remove_class)("error")
        self.hint.set_text(hint)
        self.hint.set_visible(bool(hint))
        self.body.set_visible_child_name("waiting")

    def loading(self, gen):
        """The AI model is not in memory yet: say why the first answer takes longer."""
        if gen == self.gen and self.busy and not self.answer:
            self._waiting(f"{rush.NAME} is waking up\u2026",
                          "The first answer after a break takes about half a minute.")
        return False

    def thinking(self, gen):
        """No picture after all: the AI answers."""
        if gen == self.gen and self.busy:
            self._waiting(f"{rush.NAME} is thinking\u2026")
            self.footer.set_text(f"{self.model_name} \u00b7 on this laptop")
        return False

    def searching(self, gen):
        if gen == self.gen and self.busy:
            self._waiting(f"{rush.NAME} is looking for a picture\u2026")
            self.footer.set_text("searching the internet")
        return False

    def show_picture(self, gen, picture, pixbuf, seconds):
        """picture: from pictures.find(). pixbuf: the same, decoded."""
        if gen != self.gen or not self.busy:
            return False
        self.busy, self.done_at = False, time.time()
        self._join()
        self.footer.set_text(f"from {picture['source']} \u00b7 {seconds:.0f} s")
        self._put_picture(picture, pixbuf)
        self._remember(picture["title"], picture, pixbuf)
        self._buttons()
        self.pill_label.set_text("Picture ready")
        return False

    def _put_picture(self, picture, pixbuf):
        w, h = pixbuf.get_width(), pixbuf.get_height()
        size = min((self.WIDTH - 48) / w, max(120, self.max_height - 62) / h, 2)  # as big as the box allows
        self.image.set_from_pixbuf(pixbuf.scale_simple(
            max(1, round(w * size)), max(1, round(h * size)), GdkPixbuf.InterpType.BILINEAR))
        self.caption.set_text(picture["title"])
        self.about.set_text(picture["about"])
        self.about.set_visible(bool(picture["about"]))
        self.picture, self.answer = pixbuf, picture["title"]
        self.body.set_interpolate_size(animations_on())  # the box grows smoothly to the picture's size
        self.body.set_visible_child_name("picture")

    # ----- the chat

    def _remember(self, text, picture=None, pixbuf=None):
        """Keep this question and its answer, for the arrows and for the AI's next answer."""
        self.turns.append({"question": self.asked, "text": text, "footer": self.footer.get_text(),
                           "picture": picture, "pixbuf": pixbuf})
        del self.turns[:-20]
        self.at = len(self.turns) - 1

    def history(self):
        """The latest part of the chat as messages for the AI: as much as fits in its memory."""
        messages, room = [], 3000
        for turn in reversed(self.turns):
            text = "PICTURE: " + turn["text"] if turn["picture"] else turn["text"][:1200]
            room -= len(text) + len(turn["question"])
            if room < 0:
                break
            messages[:0] = [{"role": "user", "content": turn["question"]}, {"role": "assistant", "content": text}]
        return messages

    def _view(self, i):
        """Show an earlier or later answer of this chat."""
        if self.busy or not 0 <= i < len(self.turns):
            return
        turn = self.turns[i]
        self.at, self.failed, self.picture, self.stick_to_end = i, False, None, False
        self.question.set_text(turn["question"])
        self.footer.set_text(turn["footer"])
        if turn["picture"]:
            self._put_picture(turn["picture"], turn["pixbuf"])
        else:
            self.body.set_interpolate_size(False)
            self.md.reset()
            self._show(turn["text"], final=True)
            self.scroll.get_vadjustment().set_value(0)
        self._buttons()

    def new_chat(self):
        self.gen += 1
        self.turns, self.at = [], 0
        self.busy, self.failed, self.answer, self.picture = False, False, "", None
        self.question.set_text("New chat")
        self._waiting("What would you like to know?")
        self.md.reset()
        self._set_height(1)
        self.want_h = 1
        self.footer.set_text(self.model_name)
        self.pill_label.set_text("New chat")
        self._buttons()

    def _on_reply(self, entry):
        text = entry.get_text().strip()
        if text and not self.busy and self.on_ask:
            entry.set_text("")
            self.on_ask(text)

    def feed(self, gen, text):
        """Called from the AI thread with the answer so far; drawn on the next idle moment."""
        with self.pending_lock:
            idle = self.pending is None
            self.pending = (gen, text)
        if idle:
            GLib.idle_add(self._flush)

    def _flush(self):
        with self.pending_lock:
            item, self.pending = self.pending, None
        if item and item[0] == self.gen and self.busy:
            self._show(item[1], final=False)
        return False

    def _show(self, text, final):
        self.answer = text
        self._join()
        if self.body.get_visible_child_name() != "answer":
            self._set_height(max(1, min(self.body.get_allocated_height(), self.max_height)))  # grow from here
            self.body.set_visible_child_name("answer")
        self.md.set_text(text, final)
        self._fit_soon()

    def finish(self, gen, text, seconds):
        if gen != self.gen:
            return False
        self._flush()
        self.busy, self.done_at = False, time.time()
        self._show(text, final=True)
        self.footer.set_text(f"{self.model_name} \u00b7 on this laptop \u00b7 {seconds:.0f} s")
        self._remember(text)
        self._buttons()
        self.pill_label.set_text("Answer ready")
        return False

    def fail(self, gen, message, hint=""):
        if gen != self.gen:
            return False
        self.busy, self.failed = False, True
        self._join()
        self._waiting(message, hint, error=True)
        self.pill_label.set_text("No answer")
        self.footer.set_text(self.model_name)
        self._buttons()
        return False

    def _join(self):
        """Let the two halves of the box snap together: the answer is here."""
        if self.apart:
            self.apart = False
            self.join_t0, self.join_from = time.time(), self.gap
            if self.effects and not self.failed:
                self.effects.play("box-join")  # its blow comes when the halves meet
            self._animate()

    def _buttons(self):
        """Stop while the AI is busy; Copy, New chat and the reply field once there is an answer."""
        ready = not self.busy and self.on_ask is not None
        self.reply_row.set_visible(ready)
        self.new_btn.set_visible(ready and bool(self.turns))
        count = max(len(self.turns), self.at + 1)
        self.pages.set_visible(count > 1)
        self.page.set_text(f"{self.at + 1} of {count}")
        self.back_btn.set_sensitive(self.at > 0)
        self.next_btn.set_sensitive(self.at < len(self.turns) - 1)
        if ready and self.is_active():  # only if the user was already typing here
            self.reply.grab_focus()
        self.stop_btn.set_visible(self.busy)
        self.copy_btn.set_visible(not self.busy and bool(self.answer) and not self.failed)

    # ----- buttons and keys

    def close_card(self):
        self.gen += 1  # anything still arriving for this question is ignored
        self.busy = False
        self.turns, self.at = [], 0  # the next question starts a new chat
        self.reply.set_text("")
        if self.on_close:
            self.on_close()
        self._fade(False)
        return False

    def _fade(self, opening):
        """Fade and slide the box in, or out and then hide it."""
        if self.fade_id:
            GLib.source_remove(self.fade_id)
            self.fade_id = None
        self.closing = not opening
        start, length = time.time(), 0.4 if opening else 0.26
        begin = self.shown if self.get_visible() else 0.0  # may interrupt the other fade
        if not animations_on():
            length = 0.001

        def step():
            x = (time.time() - start) / length
            shown = begin + ((1 if opening else 0) - begin) * ease(x)
            slide = round(20 * (1 - shown))  # the margins always add up to the same, so the size stays
            self.shown = shown  # _draw_halves uses it
            if not opening and animations_on():
                self.gap = max(self.gap, (self.SIDE - 8) * (1 - shown))
                self._shape()
            self.content.queue_draw()
            self.holder.set_margin_top(self.LIFT + self.PAD - 4 + slide)
            self.holder.set_margin_bottom(self.PAD + 4 - slide)
            if x < 1:
                return True
            self.fade_id = None
            if not opening:
                self.closing = False
                self.hide()
            return False

        if step():
            self.fade_id = GLib.timeout_add(16, step)

    def stop_writing(self):
        """Stop the AI but keep what it has written so far."""
        if not self.busy:
            return
        self._flush()
        if not self.answer.strip():
            self.close_card()
            return
        self.gen += 1  # anything still arriving is ignored
        self.busy = False
        if self.on_close:
            self.on_close()
        self._show(self.answer, final=True)
        self.footer.set_text(f"{self.model_name} \u00b7 stopped early")
        self._remember(self.answer)
        self.pill_label.set_text("Answer stopped")
        self._buttons()

    def minimize(self):
        """Turn the box into a small button in the bottom right corner, out of the way."""
        if self.stack.get_visible_child_name() == "pill":
            return False
        self.home = self.get_position()
        self.stack.set_visible_child_name("pill")
        self._shape()
        GLib.timeout_add(40, self._to_corner)
        return False

    def _to_corner(self):
        """Once the window has shrunk: a big one would be kept away from the screen's edge."""
        if self.home and self.stack.get_visible_child_name() == "pill":
            area, (w, h) = self._area(), self.get_size()
            self.move(area.x + area.width - w, area.y + area.height - h)
        return False

    def expand(self):
        self.stack.set_visible_child_name("card")
        self._shape()
        if self.home:
            self.move(*self.home)
            self.home = None
        return False

    def _copy(self, _button):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        if self.picture:
            clip.set_image(self.picture)
        else:
            clip.set_text(md_to_plain(self.answer), -1)
        clip.store()
        self.copy_icon.set_from_icon_name("object-select-symbolic", Gtk.IconSize.MENU)
        self.copy_label.set_text("Copied")
        GLib.timeout_add(1400, self._copy_done)

    def _copy_done(self):
        self.copy_icon.set_from_icon_name("edit-copy-symbolic", Gtk.IconSize.MENU)
        self.copy_label.set_text("Copy")
        return False

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close_card()
            return True
        return False

    def _on_drag(self, _w, event):
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return False

    def _on_split_click(self, _w, event):
        """While the halves are apart they are drawn beside their real places, so work out
        what was clicked: a button, or the box itself (which drags it)."""
        if not self._is_split():
            return False
        if event.button != 1 or event.type != Gdk.EventType.BUTTON_PRESS:
            return True
        _, ox, oy = self.get_window().get_origin()
        x, y = event.x_root - ox, event.y_root - oy
        x += self.gap if x < self._cut_x() else -self.gap
        for b in (self.close_btn, self.mini_btn, self.stop_btn, self.copy_btn, self.new_btn):
            bx, by = b.translate_coordinates(self.content, 0, 0)
            if b.get_visible() and 0 <= x - bx < b.get_allocated_width() and 0 <= y - by < b.get_allocated_height():
                b.clicked()
                return True
        self._on_drag(_w, event)
        return True

    # ----- placing, scrolling, drawing

    @staticmethod
    def _area():
        display = Gdk.Display.get_default()
        return (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()

    def _place(self):
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or display.get_monitor(0)
        screen, area = mon.get_geometry(), mon.get_workarea()
        w = self.get_preferred_size()[1].width
        if self.position:
            left = screen.x + screen.width - int(self.position["right"]) + self.PAD + self.SIDE - w
            top = max(area.y + self.LIFT, screen.y + int(self.position["top"]))
        else:  # the top stays put while the answer grows, so aim for the middle with a usual answer
            left = area.x + (area.width - w) // 2
            top = area.y + max(self.LIFT, (area.height - 440) // 2)
        # Room for the answer below the top bar, question and footer, so the box stays on screen
        self.max_height = max(160, min(540, area.y + area.height - 16 - top - 233))
        self.home = None
        self.move(left, top - (self.PAD - 4) - self.LIFT)

    def _fit_soon(self, *_):
        if not self.fit_pending:
            self.fit_pending = True
            GLib.idle_add(self._fit, priority=GLib.PRIORITY_LOW)  # after the text is laid out

    def _fit(self):
        """Make the answer area as tall as the answer (it scrolls only past max_height).
        Measured from the text itself: the scroll range never shrinks below the visible area."""
        self.fit_pending = False
        self.want_h = max(1, min(self.view.get_preferred_height()[1], self.max_height))
        if self.want_h != self.cur_h and not self.grow_id:
            if animations_on():
                self.grow_id = GLib.timeout_add(16, self._grow)
            else:
                self._set_height(self.want_h)
        return False

    def _grow(self):
        """Ease the height towards want_h."""
        gap = self.want_h - self.cur_h
        self._set_height(self.cur_h + (int(math.copysign(math.ceil(abs(gap) * 0.16), gap)) if gap else 0))
        if self.cur_h != self.want_h:
            return True
        self.grow_id = None
        return False

    def _set_height(self, h):
        self.cur_h = h
        if h >= self.scroll.get_max_content_height():  # GTK wants min <= max at every moment
            self.scroll.set_max_content_height(h)
            self.scroll.set_min_content_height(h)
        else:
            self.scroll.set_min_content_height(h)
            self.scroll.set_max_content_height(h)

    def _keep_at_end(self, adj):
        self._fit_soon()
        if self.want_h < self.max_height:  # it all fits once the box has grown: stay at the top
            adj.set_value(0)
        elif self.stick_to_end:
            adj.set_value(adj.get_upper() - adj.get_page_size())

    def _on_scrolled(self, adj):
        # Follow the answer while it is written, unless the reader has scrolled up
        if self.want_h >= self.max_height and self.cur_h == self.want_h:
            self.stick_to_end = adj.get_value() >= adj.get_upper() - adj.get_page_size() - 8

    def _clear(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    def _animate(self):
        if not self.tick_id:
            self.last_tick = time.time()
            self.tick_id = GLib.timeout_add(25, self._tick)

    def _tick(self):
        now = time.time()
        dt, self.last_tick = min(0.1, now - self.last_tick), now
        moving = self.apart or self.gap > 0
        if self.closing:
            pass  # _fade moves the halves
        elif self.apart:  # they hover, and strain towards each other now and then
            t = now - self.t0
            rest = self.APART + 2.5 * math.sin(t * 2.1) - 7 * max(0.0, math.sin(t * 1.3)) ** 8
            self.gap += (rest - self.gap) * min(1.0, dt * 5)
        elif self.gap > 0:
            x = (now - self.join_t0) / self.JOIN
            self.gap = self.join_from * (1 - x ** 3) if x < 1 else 0.0
            if x >= 1:
                self.hit_at = now
                if self.effects and not self.failed and self._shows_box():
                    x0, y0 = self.get_position()
                    self.effects.wave(x0 + self._cut_x(), y0 + self.content.get_allocated_height() / 2,
                                      SwordPopup.COLOURS["violet"][0])
        self._move_rush(dt, now)
        if moving:
            self._shape()
            self.content.queue_draw()
        else:
            for w in (self.orb, self.pill_orb, self.dots):
                w.queue_draw()
            # Only the edges move: drawing the text again each time would be a waste
            W, H = self.content.get_allocated_width(), self.content.get_allocated_height()
            edge, side = self.PAD + 14, self.SIDE
            for area in ((side, 0, W - 2 * side, self.LIFT + self.PAD + 46), (side, H - edge - 8, W - 2 * side, edge + 8),
                         (side, 0, edge, H), (W - side - edge, 0, edge, H)):
                self.content.queue_draw_area(*area)
            if now - self.hit_at < 0.8:  # the light along the cut
                self.content.queue_draw_area(int(self._cut_x()) - 50, 0, 100, H)
        if self.get_visible() and (self.busy or moving or now - self.hit_at < 1.2
                                   or now - max(self.done_at, self.mood_at) < rush.CHEER + 0.3):
            return True
        self.tick_id = None
        return False

    def _move_rush(self, dt, now):
        """What Rush does on the sword follows what the AI is doing."""
        if self.failed:
            mood = "sad"
        elif self.busy:
            mood = "write" if self.answer else "think"
        else:
            mood = "done" if self.answer else self.rush.mood
        if mood != self.rush.mood or self.mood_at < self.t0:
            self.mood_at = now
        self.rush.step(dt, mood, now - self.mood_at, self.gap > 2, not animations_on())

    def _draw_orb(self, widget, cr):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        t = time.time() - self.t0
        glow = 0.55 + 0.45 * math.sin(t * 3.4) if self.busy else 0.0
        size = 1 + 0.08 * glow
        cr.translate(w / 2, h / 2)
        if not self.busy:
            since = time.time() - self.done_at
            if since < 1.1:  # a little bounce when the answer is ready
                size += 0.35 * math.exp(-3.9 * since) * math.sin(since * 11)
        draw_gem(cr, 0, 0, min(w, h) * 0.34 * size, glow, min(w, h) / 2)
        return False

    def _draw_dots(self, widget, cr):
        h = widget.get_allocated_height()
        t = time.time() - self.t0
        if self.failed:
            cr.set_source_rgb(*AMBER_RGB)
            diamond(cr, 10, h / 2, 5.5, 7)
            cr.fill()
            return False
        for i in range(3):
            phase = 0.5 + 0.5 * math.sin(t * 5.2 - i * 0.8) if self.busy else 0.6
            cr.set_source_rgba(0.66, 0.50, 1, 0.3 + 0.7 * phase)
            diamond(cr, 6 + i * 12, h / 2, 3 + 1.5 * phase, 4.5 + 2.5 * phase)
            cr.fill()
        return False

    def _is_split(self):
        return self.gap >= 0.5 and self._shows_box()

    def _shows_box(self):
        return self.stack.get_visible_child_name() == "card"  # and not the small button

    def _shape(self):
        """Clicks beside the box, or above it next to the sword, go to whatever is behind it."""
        split = self._is_split()
        if self.content.get_above_child() != split:
            self.content.set_above_child(split)
        w, h = self.get_allocated_width(), self.get_allocated_height()
        side = self.SIDE - (math.ceil(self.gap) if split else 0)
        area = (max(0, side), self.LIFT, max(1, w - 2 * max(0, side)), max(1, h - self.LIFT))
        if area != getattr(self, "shape", None):
            self.shape = area
            self.input_shape_combine_region(cairo.Region(cairo.RectangleInt(*area)))

    def _cut_x(self):
        """Where the box is cut in two: the same place as its sword."""
        return self.content.get_allocated_width() / 2 + (SwordPopup.CUT - 419) * self.BLADE

    def _cut_line(self, height):
        cut = self._cut_x()
        return [(cut + (-1) ** i * (4 + 5 * (i * 7 % 3)), y) for i, y in enumerate(range(0, height + 24, 24))]

    def _draw_halves(self, _w, cr):
        """Draws the whole box as one picture, to fade it or to show it in two halves."""
        split = self._is_split()
        if self.drawing or (self.shown >= 1 and not split):
            return False  # the normal way
        self.drawing = True
        try:
            cr.push_group()
            self.content.draw(cr)
            picture = cr.pop_group()
        finally:
            self.drawing = False
        if not split:
            cr.set_source(picture)
            cr.paint_with_alpha(self.shown)
            return True
        W, H = self.content.get_allocated_width(), self.content.get_allocated_height()
        line = self._cut_line(H)
        colour, core = SwordPopup.COLOURS["violet"]
        cr.push_group()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        top, bottom = self.LIFT + self.PAD, H - self.PAD - 4
        for side, dx in ((0, -self.gap), (W, self.gap)):
            cr.save()
            cr.translate(dx, 0)
            cr.move_to(side, 0)
            for point in line:
                cr.line_to(*point)
            cr.line_to(side, H + 24)
            cr.close_path()
            cr.clip()
            cr.set_source(picture)
            cr.paint()
            cr.restore()
            cr.save()  # the broken edge glows
            cr.rectangle(0, top - 6, W, bottom - top + 12)
            cr.clip()
            SwordPopup._glow_line(cr, [(x + dx, y) for x, y in line], colour, core, 0.75, 1.5)
            cr.restore()
        if self.gap > 3 and not self.closing:  # lightning between the halves
            cut = self._cut_x()
            for _ in range(3):
                y = random.uniform(top + 6, bottom - 6)
                SwordPopup._glow_line(cr, SwordPopup._bolt(cut - self.gap, y, cut + self.gap, y + random.uniform(-14, 14)),
                                      colour, core, random.uniform(0.4, 0.9), 1)
        cr.pop_group_to_source()
        cr.paint_with_alpha(self.shown)
        return True

    def _draw_frame(self, _w, cr):
        """The steel frame, its running energy and the sword, on top of the box."""
        if self.stack.get_visible_child_name() != "card":
            return False
        now = time.time()
        # Not get_allocation().x/y: the stack has its own window, so those count from there
        x, y = self.card.translate_coordinates(self.content, 0, 0)
        w, h = self.card.get_allocated_width(), self.card.get_allocated_height()
        colour, core = SwordPopup.COLOURS["violet"]
        since = now - self.done_at
        flash = math.exp(-3.5 * since) if not self.busy and since < 1.2 else 0.0
        if now - self.hit_at < 1.2:
            flash = max(flash, math.exp(-4 * (now - self.hit_at)))
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        # A thin second line inside the edge, with cut corners
        i, c = 5.5, 13
        cr.move_to(x + i + c, y + i)
        for px, py in ((w - i - c, i), (w - i, i + c), (w - i, h - i - c), (w - i - c, h - i),
                       (i + c, h - i), (i, h - i - c), (i, i + c)):
            cr.line_to(x + px, y + py)
        cr.close_path()
        cr.set_line_width(1)
        cr.set_source_rgba(0.62, 0.56, 0.76, 0.30 + 0.5 * flash)
        cr.stroke()

        if flash > 0.02:  # the answer is ready: the whole edge lights up
            for width, alpha in ((9, 0.16), (4, 0.4), (1.5, 0.9)):
                cr.rectangle(x + 0.5, y + 0.5, w - 1, h - 1)
                cr.set_line_width(width)
                cr.set_source_rgba(*(core if width < 2 else colour), alpha * flash)
                cr.stroke()
        if self.busy:
            self._draw_runners(cr, x, y, w, h, colour, core, now - self.t0)

        for cx, cy, sx, sy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
            cr.save()  # a thorn on each corner
            cr.translate(cx, cy)
            cr.scale(sx, sy)
            cr.move_to(-6, -6)
            cr.curve_to(4, -4, 16, -3, 32, 1)
            cr.curve_to(20, 2, 13, 5, 9, 9)
            cr.curve_to(5, 13, 2, 20, 1, 32)
            cr.curve_to(-3, 16, -4, 4, -6, -6)
            cr.close_path()
            steel = cairo.LinearGradient(-6, -6, 14, 14)
            steel.add_color_stop_rgb(0, 0.86, 0.84, 0.92)
            steel.add_color_stop_rgb(0.45, 0.42, 0.40, 0.50)
            steel.add_color_stop_rgb(1, 0.16, 0.15, 0.20)
            cr.set_source(steel)
            cr.fill_preserve()
            cr.set_line_width(0.8)
            cr.set_source_rgba(0.05, 0.04, 0.07, 0.9)
            cr.stroke()
            cr.restore()

        beat = 0.5 + 0.5 * math.sin(now * 4) if self.busy else flash
        mx, my = x + w / 2, y + h - 0.5  # a gem in the middle of the bottom edge
        for side in (-1, 1):
            cr.move_to(mx + side * 5, my - 4)
            cr.line_to(mx + side * 46, my)
            cr.line_to(mx + side * 5, my + 4)
            cr.close_path()
            cr.set_source_rgb(0.50, 0.47, 0.58)
            cr.fill()
        draw_gem(cr, mx, my, 7.5, beat, 16)
        if self.art:
            self._draw_sword(cr, x + w / 2, y, colour, core, beat, flash, now)
        self.rush.draw(cr, x + w / 2 + self.RUSH_X, y - 4 if self.art else y, beat)
        met = now - self.hit_at
        if met < 0.8 and self.gap < 0.5:  # the halves have just met: light along the cut
            power = math.exp(-5 * met)
            cr.rectangle(x, y, w, h)
            cr.clip()
            SwordPopup._glow_line(cr, self._cut_line(self.content.get_allocated_height()), colour, core, power, 2.2)
            SwordPopup._light(cr, self._cut_x(), y + h / 2, 48, core, 0.6 * power)
        cr.restore()
        return False

    @staticmethod
    def _draw_runners(cr, x, y, w, h, colour, core, t):
        """Two lights that chase each other around the edge, with fading tails."""
        cr.set_line_cap(cairo.LINE_CAP_BUTT)  # round ends would overlap and look dotted
        around = 2 * (w + h)

        def spot(d):
            d %= around
            if d < w:
                return x + d, y
            if d < w + h:
                return x + w, y + d - w
            if d < 2 * w + h:
                return x + 2 * w + h - d, y + h
            return x, y + around - d

        for k in range(2):
            front = t * 430 + k * around / 2
            for n in range(20):
                alpha = (1 - n / 20) ** 1.6
                ends = spot(front - n * 9), spot(front - (n + 1) * 9)
                for width, strength, tint in ((7, 0.20, colour), (3, 0.55, colour), (1.3, 1, core)):
                    cr.move_to(*ends[0])
                    if ends[0][0] != ends[1][0] and ends[0][1] != ends[1][1]:  # around a corner
                        cr.line_to(x if min(ends[0][0], ends[1][0]) < x + w / 2 else x + w,
                                   y if min(ends[0][1], ends[1][1]) < y + h / 2 else y + h)
                    cr.line_to(*ends[1])
                    cr.set_line_width(width)
                    cr.set_source_rgba(*tint, strength * alpha)
                    cr.stroke()

    def _draw_sword(self, cr, cx, cy, colour, core, beat, flash, now):
        """The sword along the top edge. _draw_halves cuts it together with the box."""
        k = self.BLADE
        ox, oy = cx - 419 * k, cy - SwordPopup.AXIS * k  # 419: the middle of the sword in its picture
        cut = ox + SwordPopup.CUT * k
        met = now - self.hit_at
        hit = math.exp(-6 * met) if met < 1.2 and self.gap < 0.5 else 0.0
        for kind, alpha in (("glow", min(1.0, 0.30 + 0.45 * beat + 0.4 * hit + 0.3 * flash)), ("sword", 1)):
            cr.set_source_surface(self.art[kind][0], ox, oy)
            cr.paint_with_alpha(alpha)
        if hit > 0.02:
            SwordPopup._light(cr, cut, cy, 22 + 60 * (1 - hit), core, hit)
        for gem, r in SwordPopup.GEMS:
            SwordPopup._light(cr, ox + gem * k, cy, r * k * (0.9 + 0.5 * beat), core, 0.25 + 0.45 * beat)
        if self.busy:  # light runs down the blade while the AI works
            at = ox + (SwordPopup.GUARD + 60 - (now * 0.55 % 1) * (SwordPopup.GUARD + 60)) * k
            shine = cairo.LinearGradient(at - 34, 0, at + 34, 0)
            shine.add_color_stop_rgba(0, *colour, 0)
            shine.add_color_stop_rgba(0.5, *core, 0.7)
            shine.add_color_stop_rgba(1, *colour, 0)
            cr.set_source(shine)
            cr.mask_surface(self.art["sword"][0], ox, oy)


# --------------------------------------------------------------------------- app

class App:
    def __init__(self):
        self.cfg = load_config()
        self.recorder = Recorder()
        self.transcriber = Transcriber(self.cfg)
        spec = self.cfg["hotkey"]
        try:
            parse_hotkey(spec)
        except ValueError as err:
            log.error("%s; using ctrl+alt", err)
            spec = "ctrl+alt"
        bindings = {"dictate": spec}
        if self.cfg["prompt_hotkey"]:
            try:
                parse_hotkey(self.cfg["prompt_hotkey"])
                bindings["prompt"] = self.cfg["prompt_hotkey"]
            except ValueError as err:
                log.error("%s; AI prompt mode is off", err)
        self.ollama = Ollama(self.cfg) if "prompt" in bindings else None
        self.answers = self.ollama is not None and self.cfg["prompt_action"] != "type"
        self.card = None
        self.answer_stream = None
        self.ready_text = f"Dictation ready: hold {hotkey_label(spec)}"
        self.hotkey = Hotkey(bindings, self.on_down, self.on_mode, self.on_up, self.on_cancel,
                             self.on_keyboard_found)
        self.mode = "dictate"
        try:
            self.typer = Typer(self.cfg, self.hotkey)
        except OSError as err:  # /dev/uinput not writable
            log.error("cannot create the virtual keyboard: %s", err)
            self.typer = None
        self.effects = Effects(self.cfg)
        self.popup = make_popup(self.cfg, self.recorder)
        self.popup.effects = self.effects
        self.lock = threading.Lock()
        self.pending = None  # set while the hotkey is held but recording has not started yet
        self.recording = False
        self.busy = False
        self.started_at = 0.0

    def ui(self, fn, *args, **kw):
        GLib.idle_add(lambda: fn(*args, **kw) and False)

    def on_keyboard_found(self):
        if self.typer:
            self.ui(self.popup.show_state, "info", self.ready_text, hide_after=3)

    def on_down(self, mode):
        # Wait a moment before switching the microphone on: if another key follows
        # (Ctrl+C, Ctrl+Alt+T, ...) it was a shortcut and nothing happens at all.
        with self.lock:
            if self.busy or self.recording or self.pending or not self.typer:
                return
            self.mode = mode
            token = self.pending = object()
        threading.Timer(self.cfg["start_delay_seconds"], self._start_recording, args=(token,)).start()

    def on_mode(self, mode):
        """Another key joined the hotkey while held, e.g. Left Ctrl added to Right Ctrl."""
        with self.lock:
            if not (self.pending or self.recording):
                return
            self.mode = mode
            recording = self.recording
        if recording:
            self.ui(self._show_listening)
            self._preload_if_prompt()

    def _preload_if_prompt(self):
        if self.mode == "prompt" and self.ollama:
            threading.Thread(target=self.ollama.preload, daemon=True).start()

    def _show_listening(self):
        if self.mode == "prompt":
            text = "Ask the AI: listening…" if self.answers else "Listening for AI prompt…"
            self.popup.show_state("listening", text, accent=Popup.VIOLET)
        else:
            self.popup.show_state("listening", "Listening…")
        return False

    def _start_recording(self, token):
        with self.lock:
            if self.pending is not token:  # let go or cancelled in the meantime
                return
            self.pending = None
            try:
                self.recorder.start()
            except OSError as err:
                log.error("microphone: %s", err)
                self.ui(self.popup.show_state, "error", "Microphone not available", hide_after=2.5)
                return
            self.recording = True
            self.started_at = time.time()
        self._preload_if_prompt()
        GLib.timeout_add(20, self._show_when_listening, self.started_at)

    def _show_when_listening(self, started_at):
        """Show "Listening…" once the microphone is really delivering audio, so the
        pill is a reliable "speak now" signal (and quick shortcuts do not flash it)."""
        if not self.recording or self.started_at != started_at:
            return False
        if self.recorder.chunks and time.time() - started_at >= 0.12:
            return self._show_listening()
        return True

    def on_cancel(self):
        with self.lock:
            self.pending = None
            if not self.recording:
                return
            self.recording = False
        self.recorder.stop()
        self.ui(self.popup.hide_popup)

    def on_up(self):
        with self.lock:
            self.pending = None
            if not self.recording:
                return
            self.recording = False
            too_short = time.time() - self.started_at < self.cfg["min_hold_seconds"]
            if not too_short:
                self.busy = True
            mode = self.mode
        if too_short:
            self.recorder.stop()
            self.ui(self.popup.hide_popup)
            return
        threading.Thread(target=self._finish, args=(mode,), daemon=True).start()

    def _make_prompt(self, said):
        """Returns (prompt to type, problem message or None). Falls back to the words as said."""
        self.ui(self.popup.show_state, "working", "Writing prompt…")
        try:
            prompt = self.ollama.rewrite(
                said, lambda n: self.ui(self.popup.set_text, f"Writing prompt… {n} words"))
        except Exception as err:
            log.warning("AI prompt failed: %s", err)
            return said, "AI model not available: typed as said"
        if not prompt or len(prompt) > 3 * len(said) + 300:  # empty, or it answered instead
            log.warning("AI rewrite looked wrong (%d -> %d chars)", len(said), len(prompt))
            return said, "AI rewrite looked wrong: typed as said"
        return prompt, None

    def _finish(self, mode="dictate"):
        try:
            time.sleep(self.cfg["tail_seconds"])
            audio = self.recorder.stop()
            log_audio_stats(audio)
            if self.cfg["save_last_recording"]:
                save_wav(os.path.join(HERE, "last-recording.wav"), audio)
            if not self.transcriber.ready.is_set():
                self.ui(self.popup.show_state, "working", "Loading speech model…")
            else:
                self.ui(self.popup.show_state, "working", "Transcribing…")
            t = time.time()
            text = self.transcriber.transcribe(audio)
            log.info("%.1fs of audio -> %d characters in %.2fs", audio.size / SAMPLE_RATE, len(text), time.time() - t)
            if not text:
                self.ui(self.popup.show_state, "info", "Didn't catch that", hide_after=1.4)
                return
            problem = None
            if mode == "prompt" and self.answers:
                self.ui(self.popup.hide_popup)
                self.ui(self.ask, text)
                return
            if mode == "prompt" and self.ollama:
                text, problem = self._make_prompt(text)
            if self.cfg["remove_final_period"] and text.endswith(".") and not text.endswith(".."):
                text = text[:-1]
            if self.cfg["trailing_space"]:
                text += " "
            self.ui(self.popup.hide_popup)
            if not self.typer.type(text):
                self.ui(self.popup.show_state, "error", "Let go of the keys to type", hide_after=2)
            elif problem:
                self.ui(self.popup.show_state, "error", problem, hide_after=3.5)
        except Exception:
            log.exception("dictation failed")
            self.ui(self.popup.show_state, "error", "Something went wrong (see log)", hide_after=3)
        finally:
            self.busy = False

    # ----- AI answers

    def ask(self, question):
        """Show the question in the answer box and let the AI answer it (UI thread)."""
        if self.card is None:
            self.card = AnswerCard(self.cfg["prompt_model"], self.cfg["answer_box_position"])
            self.card.on_close = self.stop_answer
            self.card.effects = self.effects
            self.card.on_ask = self.ask
        self.stop_answer()
        stream = self.answer_stream = Stream()
        history = self.card.history()  # empty once the box was closed
        gen = self.card.begin(question)
        threading.Thread(target=self._answer, args=(gen, question, stream, history), daemon=True).start()
        return False

    def stop_answer(self):
        if self.answer_stream:
            self.answer_stream.cancel()
            self.answer_stream = None

    def _find_picture(self, gen, wanted, stream, sure=True):
        """Get a picture from the internet and show it. Returns False if there is none and it was
        only a guess that one is wanted (sure=False): then the AI should answer."""
        t = time.time()
        self.ui(self.card.searching, gen)
        try:
            found = pictures.find(wanted, lambda: stream.cancelled)
            if stream.cancelled:
                return True
            if found is None:
                log.info("picture: none found in %.1fs", time.time() - t)
                if sure:
                    self.ui(self.card.fail, gen, "I couldn't find a picture of that.", "Try the full name, or other words.")
                return sure
            loader = GdkPixbuf.PixbufLoader.new_with_type(pictures.kind(found["data"]))
            loader.write(found["data"])
            loader.close()
            pixbuf = loader.get_pixbuf()
            pixbuf = pixbuf.apply_embedded_orientation() or pixbuf
        except pictures.Offline:
            log.info("picture: no internet")
            if sure:
                self.ui(self.card.fail, gen, "I couldn't reach the internet.", "Pictures need a connection. Other questions work without.")
            return sure
        except Exception as err:  # only its kind: the message could hold what was asked
            log.warning("picture failed: %s", type(err).__name__)
            if sure:
                self.ui(self.card.fail, gen, "That picture couldn't be shown.", "Try asking again.")
            return sure
        log.info("picture: %d KB in %.1fs", len(found["data"]) // 1024, time.time() - t)
        self.ui(self.card.show_picture, gen, found, pixbuf, time.time() - t)
        return True

    def _answer(self, gen, question, stream, history=()):
        online = self.cfg["web_pictures"]
        if online:
            wanted = pictures.subject(question)
            guess = wanted or pictures.thing(question)
            if guess:
                if self._find_picture(gen, guess, stream, sure=bool(wanted)):
                    return
                self.ui(self.card.thinking, gen)
        t = time.time()
        first = []
        if not self.ollama.is_loaded():
            self.ui(self.card.loading, gen)

        def on_text(text):
            if not first:
                first.append(time.time() - t)
            if online:  # "PICTURE: ..." is not for reading: the AI wants a picture
                text = text.split("PICTURE:")[0]
                if "PICTURE:".startswith(text.strip(" *`\n")):
                    return
            self.card.feed(gen, text)

        try:
            text = self.ollama.answer(question, on_text, stream, history)
        except Exception as err:
            log.warning("AI answer failed: %s", err)
            self.ui(self.card.fail, gen, "Couldn't reach the AI model.",
                    "Ollama, which runs it, may be stopped. Check with:\nsystemctl status ollama")
            return
        if text is None:
            log.info("answer stopped after %.1fs", time.time() - t)
            return
        if not text.strip():
            self.ui(self.card.fail, gen, "The AI gave an empty answer.", "Try asking again.")
            return
        log.info("answer: %d words in %.1fs (first word after %.1fs)",
                 len(text.split()), time.time() - t, first[0] if first else 0)
        asks = self.ollama.PICTURE.search(text) if online else None
        if asks:  # it worked out what the user wants to see, for example from "show me one"
            self._find_picture(gen, asks.group(1).strip(" .*`\"'"), stream)
            return
        self.ui(self.card.finish, gen, text, time.time() - t)

    def run(self):
        threading.Thread(target=self.transcriber.load, daemon=True).start()
        self.hotkey.scan()
        self.hotkey.start()
        if self.hotkey.has_keyboard and self.typer:
            self.popup.show_state("info", self.ready_text, hide_after=3)
        else:
            log.error("no keyboard access: run  sudo bash \"%s/setup-permissions.sh\"", HERE)
            self.popup.show_state("error", "No keyboard access: see README", hide_after=8)
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
        Gtk.main()
        if self.typer:
            self.typer.ui.close()


def main():
    handler = logging.handlers.RotatingFileHandler(os.path.join(HERE, "dictate.log"), maxBytes=200_000, backupCount=1)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])
    for noisy in ("httpx", "huggingface_hub", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    lock = open(os.path.join(HERE, ".dictate.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Dictation is already running.", file=sys.stderr)
        sys.exit(0)
    log.info("starting")
    App().run()


if __name__ == "__main__":
    main()
