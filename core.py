"""The parts every version of Ragnarok OS shares: settings, speech recognition, the AI and its chat.

dictate.py (Ubuntu, GTK) and desktop.py (macOS and Windows, Qt) are built on this. Nothing here draws,
or touches the keyboard, the microphone or a window.
"""
import http.client
import json
import logging
import os
import re
import socket
import sys
import threading
import time
import urllib.parse

import numpy as np

import names
import numerals
import pictures
import rush

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))  # _MEIPASS: inside a packaged app


def _data_folder():
    """Where settings, the log and the speech model live. On Ubuntu that is the project folder."""
    if os.environ.get("VOICE_TOOLS_DATA"):  # the tests keep away from the user's settings
        path = os.environ["VOICE_TOOLS_DATA"]
    elif sys.platform == "darwin":
        path = os.path.expanduser("~/Library/Application Support/VoiceTools")
    elif sys.platform == "win32":
        path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "VoiceTools")
    else:
        return HERE
    os.makedirs(path, exist_ok=True)
    return path


DATA = _data_folder()
SAMPLE_RATE = 16000

DEFAULTS = {
    # Key(s) to hold while speaking: "ctrl+alt", "fn", "rightctrl", "f9", ...
    # (run ./find-key.py to see what a key is called and whether Linux can see it)
    "hotkey": "rightctrl",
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
    "start_delay_seconds": 0.2,
    # Recordings shorter than this (after the delay above) are ignored
    "min_hold_seconds": 0.25,
    # Keep recording this long after the keys are let go, so the last word is not cut
    "tail_seconds": 0.2,
    # Add a space after the text so the next dictation does not run into it
    "trailing_space": True,
    # Drop the full stop Whisper puts at the end ("?" and "!" are kept)
    "remove_final_period": True,
    # Puts well-known names right by their sound (names.py)
    "known_names": True,
    # Your own names and words, spelled your way: ["Losspectre", "Kaizen = kai zen"]. After "=": what it hears instead
    "names": [],
    # Pause between simulated key presses; raise it if an app drops letters
    "key_delay_ms": 3,
    # Keep a copy of the latest dictation in last-recording.wav (for fixing accuracy problems)
    "save_last_recording": False,

    # Colours, sounds and animations: "classic", "purple", "teal", "ember", "frost", "yinyang", "kaizen"
    # or "samurai", or a calm one: "graphite", "paper", "sky", "mint", "blush" or "sand" (themes.py)
    "theme": "classic",
    # Rush's own colour, or "theme" for the one that belongs to the theme (COATS in rush.py)
    "rush_colour": "theme",
    # How the listening box looks: "sword" or "pill"
    "listening_style": "sword",
    # Sound effects of the sword and the answer box: 0 (off) to 1 (loudest)
    "sound_volume": 0.9,
    # A see-through wave of light over the whole screen when the halves meet
    "screen_wave": True,

    # The control panel: colours of the "theme", or of the theme with this name; size of its letters (1 is normal)
    "panel_colours": "theme",
    "panel_text": 1.0,
    # Ask GitHub once a day for the newest version, and show it in the control panel (updates.py)
    "update_check": True,

    # AI mode: hold these keys instead and ask a question out loud. A local AI model
    # in Ollama answers it in a small box on screen. "" turns the mode off.
    "prompt_hotkey": "leftctrl+rightctrl",
    # Press these together to open the control panel; "" turns it off
    "panel_hotkey": "ctrl+alt+p",
    # "answer": show the AI's answer in the box. "type": rewrite what you said as a
    # clear prompt for an AI and type it into the text box instead (the old behaviour).
    "prompt_action": "answer",
    "prompt_model": "gemma4:e2b-it-qat",
    "answer_instructions": (
        "You are a helpful assistant. The user asked this out loud and speech recognition wrote it "
        "down, so it may contain small mistakes: answer what they most likely meant. Start with the "
        "direct answer. Use one to three short sentences, about 40 words, unless they ask for more "
        "or for a list, steps or a text. You may use short bullet lists, **bold** for key words "
        "and `code` for commands."),
    # Where the answer box opens: "center", or its top-right corner in pixels from the right edge
    # and the top of the screen, e.g. {"right": 143, "top": 452}. It grows downwards.
    "answer_box_position": "center",
    # "Show me a picture of ..." fetches one from Wikipedia or Openverse and shows it in the box.
    # What you want to see is sent to them, nothing else.
    "web_pictures": False,
    # Used by "type": how to rewrite what you said
    "prompt_instructions": (
        "Rewrite the user's voice dictation as a clear prompt for an AI assistant. Keep every request, "
        "detail, name and number. Remove filler words and repetition; fix grammar and speech-recognition "
        "errors. Do not add anything new. Do not answer or carry out the request. Write in the first "
        "person, as the user. Output only the rewritten prompt, as one plain paragraph."),
    "ollama_url": "http://localhost:11434",
    # How long Ollama keeps the model in memory after use (the default one needs about 4 GB)
    "prompt_keep_alive": "5m",
    # "type" gives up after this long and types what you said
    "prompt_timeout_seconds": 90,
}

log = logging.getLogger("dictate")


def load_config():
    cfg = dict(DEFAULTS)
    path = os.path.join(DATA, "config.json")
    try:
        with open(path) as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        with open(path, "w") as f:
            json.dump(DEFAULTS, f, indent=2)
    except (OSError, ValueError) as err:
        log.warning("config.json ignored: %s", err)
    return cfg


# --------------------------------------------------------------------------- speech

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


PARAKEET_DIR = os.path.join(DATA, "models", "parakeet-tdt-0.6b-v2-int8")
PARAKEET_REPO = "istupakov/parakeet-tdt-0.6b-v2-onnx"
PARAKEET_FILES = ["config.json", "vocab.txt", "nemo128.onnx", "encoder-model.int8.onnx", "decoder_joint-model.int8.onnx"]
PARAKEET_BYTES = 646_251_576  # all of them together


class Transcriber:
    """Speech to text with NVIDIA Parakeet (English, most accurate) or Whisper."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.engine = None
        self.model = None
        self.ready = threading.Event()
        self.downloading = False
        self.download_began = 0.0
        english = cfg["engine"] == "parakeet" or cfg["language"] == "en"  # the list of ordinary words is English
        self.english = english
        self.names = names.Names(cfg if english else {**cfg, "known_names": False})

    def learn(self, cfg):
        """The names in the settings have changed."""
        self.names = Transcriber(cfg).names

    def progress(self):
        """How much of the speech model has arrived, 0..1."""
        here = 0
        for folder, _, files in os.walk(PARAKEET_DIR):
            for name in files:
                try:
                    found = os.stat(os.path.join(folder, name))
                except OSError:  # finished just now, so it has another name
                    continue
                if not name.endswith(".incomplete") or found.st_mtime >= self.download_began:  # not a leftover
                    here += found.st_size
        return min(1.0, here / PARAKEET_BYTES)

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
        if not all(os.path.exists(os.path.join(PARAKEET_DIR, f)) for f in PARAKEET_FILES):
            from huggingface_hub import snapshot_download  # continues where an interrupted download stopped
            log.info("downloading the speech model (about 620 MB, one time)")
            self.download_began = time.time()
            self.downloading = True
            try:
                snapshot_download(PARAKEET_REPO, local_dir=PARAKEET_DIR, allow_patterns=PARAKEET_FILES)
            finally:
                self.downloading = False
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
        for fix in (self.names.fix, numerals.fix) if self.english else (self.names.fix,):
            try:
                text = fix(text)
            except Exception as err:  # never lose what was said
                log.warning("names or numbers: %s", type(err).__name__)
        return text


# --------------------------------------------------------------------------- AI

# What the control panels offer to download: (name in Ollama, what it is like, size in GB)
# best one first: ready_model() falls back on them in this order
MODELS = (("gemma4:e2b-it-qat", "smartest", 4.3), ("gemma3:1b-it-qat", "fastest, more mistakes", 1.0))


def model_words(name, installed):
    """How a model is shown in the list of the control panel."""
    about = {n: (what, size) for n, what, size in MODELS}.get(name)
    words = f"{name}  ({about[0]})" if about else name
    return words if name in installed else words + (f" - download {about[1]:g} GB" if about else " - not installed")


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

    CONTEXT = 2048  # tokens the model can see at once; the same everywhere, see preload()

    def __init__(self, cfg):
        self.cfg = cfg
        url = urllib.parse.urlsplit(cfg["ollama_url"])
        self.host, self.port = url.hostname or "localhost", url.port or 11434
        self.model = cfg["prompt_model"]

    def ready_model(self):
        """The chosen model, or if it isn't installed another one that is, best one first."""
        there = self.models()
        if not there or self.model in there or self.model + ":latest" in there:
            return self.model
        known = [name for name, *_ in MODELS if name in there]
        return known[0] if known else self.model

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
        """Load the model while the user is still speaking, so the answer starts sooner. The context size must be the
        one the question uses, or Ollama loads the model all over again. A model that was not loaded yet also reads its
        instructions now; a loaded one still remembers them, and the chat so far. Nothing may follow the instructions here:
        with even a "Hi" after them, Gemma can't use what it has read and starts again."""
        try:
            body = {"model": self.ready_model(), "stream": False, "think": False,
                    "keep_alive": self.cfg["prompt_keep_alive"], "options": {"num_ctx": self.CONTEXT, "num_predict": 1}}
            if self.is_loaded():
                self._call("POST", "/api/generate", body, 120)
            else:
                system = self.instructions() if self.cfg["prompt_action"] == "answer" else self.cfg["prompt_instructions"]
                self._call("POST", "/api/chat", {**body, "messages": [{"role": "system", "content": system}]}, 120)
        except Exception as err:
            log.warning("could not preload %s: %s", self.model, err)

    def models(self):
        """Names of the installed AI models, or None if Ollama does not answer."""
        try:
            return sorted(m["name"] for m in self._call("GET", "/api/tags", timeout=3)["models"])
        except Exception:
            return None

    def pull(self, name, on_part, stream=None):
        """Downloads a model with Ollama. on_part(0..1) is called as it arrives. RuntimeError or OSError if it fails;
        what has arrived is kept, so the next try goes on from there."""
        stream = stream or Stream()
        conn = stream.conn = http.client.HTTPConnection(self.host, self.port, timeout=300)
        sizes = {}
        try:
            conn.request("POST", "/api/pull", json.dumps({"model": name, "stream": True}), {"Content-Type": "application/json"})
            r = conn.getresponse()
            if r.status != 200:
                raise RuntimeError(f"Ollama answered HTTP {r.status}")
            for line in r:
                if stream.cancelled:
                    return False
                found = json.loads(line or b"{}")
                if found.get("error"):
                    raise RuntimeError(found["error"])
                if found.get("total"):
                    sizes[found["digest"]] = found.get("completed", 0), found["total"]
                    on_part(sum(a for a, _ in sizes.values()) / sum(b for _, b in sizes.values()))
                if found.get("status") == "success":
                    return True
            raise RuntimeError("the download ended early")
        except (OSError, http.client.HTTPException, ValueError):
            if stream.cancelled:
                return False
            raise
        finally:
            conn.close()

    def is_loaded(self):
        try:
            model = self.ready_model()
            return any(model in (m.get("name"), m.get("model"))
                       for m in self._call("GET", "/api/ps", timeout=3).get("models", []))
        except Exception:
            return False

    def chat(self, messages, options, on_text=None, stream=None):
        """Streams the model's reply. on_text(text_so_far) is called as words arrive.
        Returns the whole reply, or None if the stream was cancelled."""
        stream = stream or Stream()
        body = {"model": self.ready_model(), "stream": True, "think": False,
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

    def instructions(self):
        """What the AI is told before every question."""
        system = f"Your name is {rush.NAME}. " + self.cfg["answer_instructions"] + time.strftime(f" Today is %A, {time.localtime().tm_mday} %B %Y.")
        if self.cfg["web_pictures"]:
            system += (" This app can show pictures, so never say that you can't. Only when the user asks to see "
                       "something, reply with just PICTURE: and its full name, for example PICTURE: Eiffel Tower. "
                       "Answer every other question in words.")
        return system

    def answer(self, question, on_text, stream, history=()):
        """history: the chat so far, as messages, oldest first."""
        return self.chat([{"role": "system", "content": self.instructions()}, *history, {"role": "user", "content": question}],
                         {"temperature": 0.3, "num_ctx": self.CONTEXT, "num_predict": 700}, on_text, stream)

    def rewrite(self, text, progress):
        """Returns the prompt; progress(words_so_far) is called while the model writes."""
        t = time.time()
        stream = Stream()
        timer = threading.Timer(self.cfg["prompt_timeout_seconds"], stream.cancel)
        timer.start()
        try:
            out = self.chat([{"role": "system", "content": self.cfg["prompt_instructions"]},
                             {"role": "user", "content": f"<dictation>{text}</dictation>"}],
                            {"temperature": 0.2, "num_ctx": self.CONTEXT, "num_predict": 600},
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


class Chat:
    """The chat in the answer box: self.turns, oldest first. Only in memory, never saved."""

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


class Answers:
    """Answers a question in the box (self.card), in words or with a picture. Runs in a thread;
    self.ui(function, ...) runs something in the window's thread, self.decode_picture(bytes) opens a picture."""

    def no_ai(self):
        """What to do when the AI can't be reached."""
        there = self.ollama.models()
        if there is None:
            return "Ollama, the free program that runs it, isn't running. The Guide in the control panel helps you get it."
        if self.ollama.ready_model() not in there:
            return "Its model isn't installed yet. The Guide in the control panel downloads it."
        return "It may need more free memory. Close a few big programs, then ask again."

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
            picture = self.decode_picture(found["data"])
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
        self.ui(self.card.show_picture, gen, found, picture, time.time() - t)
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
                    self.no_ai())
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
