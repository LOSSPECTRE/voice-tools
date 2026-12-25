"""What macOS and Windows each do in their own way: reading held keys, typing, permissions and
starting at login. The microphone and speakers (sounddevice) work the same on both.

Nothing sits between the keyboard and other programs, and no key that is pressed is ever stored: the
state of the keys is only looked at. macOS mixes up left and right that way, so there it also tells
this program when a modifier key (Option, Command, ...) changes, and only those. On other systems (for the tests) Keys and typing are stand-ins.
"""
import os
import subprocess
import sys
import threading
import time
import wave

import numpy as np

from core import SAMPLE_RATE, log

MAC, WINDOWS = sys.platform == "darwin", sys.platform == "win32"
LABELS = {"leftctrl": "Left Ctrl", "rightctrl": "Right Ctrl", "leftshift": "Left Shift", "rightshift": "Right Shift",
          **({"leftalt": "Left Option", "rightalt": "Right Option", "leftcmd": "Left Command", "rightcmd": "Right Command",
              "leftctrl": "Left Control", "rightctrl": "Right Control", "fn": "Fn"} if MAC else
             {"leftalt": "Left Alt", "rightalt": "Right Alt", "leftcmd": "Left Windows", "rightcmd": "Right Windows"})}
# MacBooks have no right Control key
HOTKEYS = {"hotkey": "rightalt", "prompt_hotkey": "rightcmd+rightalt"} if MAC else \
          {"hotkey": "rightctrl", "prompt_hotkey": "leftctrl+rightctrl"}
# What the control panel offers; "" is off. Any other of the keys above can be pressed there.
KEYS = ["rightalt", "rightcmd", "leftctrl", "fn", "leftctrl+leftalt"] if MAC else ["rightctrl", "leftctrl", "leftctrl+leftalt"]
PANEL_KEYS = ["ctrl+alt+p", "ctrl+alt+o", "ctrl+alt+k", "ctrl+shift+f9", ""]  # pressed together, not held
AI_KEYS = ["rightcmd+rightalt", "rightcmd", "fn", "leftctrl+rightalt", ""] if MAC else ["leftctrl+rightctrl", "rightalt", ""]
pause = 0.003  # seconds between the letters it types (key_delay_ms)


EITHER = {"ctrl": "Control", "alt": "Option", "shift": "Shift", "cmd": "Command"} if MAC else \
         {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "cmd": "Windows"}  # left or right


def label(spec):
    return " + ".join(LABELS.get(k) or EITHER.get(k) or k.upper() for k in spec.split("+"))


if MAC:
    import Quartz

    CODES = {"leftctrl": 59, "rightctrl": 62, "leftalt": 58, "rightalt": 61, "leftcmd": 55, "rightcmd": 54,
             "leftshift": 56, "rightshift": 60, "fn": 63}
    ESCAPE = 53
    PLAIN = dict(zip("asdfhgzxcv", range(10))) | dict(zip("bqweryt", range(11, 18))) | {
        "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46, "f1": 122, "f2": 120, "f3": 99,
        "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111}
    OTHERS = [c for c in range(127) if c not in CODES.values() and c != 57]  # 57: Caps Lock

    # Which side a modifier is on: IOLLEvent.h, NX_DEVICE...KEYMASK (Fn has only one)
    SIDES = {59: 0x1, 62: 0x2000, 58: 0x20, 61: 0x40, 55: 0x8, 54: 0x10, 56: 0x2, 60: 0x4, 63: 0x800000}
    _modifiers = set()  # the codes of those held now
    _tap = None
    _next_try = 0.0

    def _changed(_proxy, kind, event, _info):
        if kind == Quartz.kCGEventFlagsChanged:
            flags = Quartz.CGEventGetFlags(event)
            _modifiers.clear()
            _modifiers.update(code for code, bit in SIDES.items() if flags & bit)
        elif _tap is not None:  # macOS paused it, for example after sleep
            _modifiers.clear()
            Quartz.CGEventTapEnable(_tap, True)
        return event

    def _listen():
        """Needs the Accessibility permission, so keep trying until the user has given it."""
        global _tap, _next_try
        if _tap is not None or time.time() < _next_try or threading.current_thread() is not threading.main_thread():
            return
        _next_try = time.time() + 2
        _tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                       Quartz.kCGEventTapOptionListenOnly,
                                       Quartz.CGEventMaskBit(Quartz.kCGEventFlagsChanged), _changed, None)
        if _tap is not None:
            source = Quartz.CFMachPortCreateRunLoopSource(None, _tap, 0)
            Quartz.CFRunLoopAddSource(Quartz.CFRunLoopGetMain(), source, Quartz.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(_tap, True)

    def _down(code):
        if code in SIDES:
            return code in _modifiers
        return Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateCombinedSessionState, code)

    def _type(text):
        for ch in text:
            for down in (True, False):
                event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
                Quartz.CGEventSetFlags(event, 0)
                Quartz.CGEventKeyboardSetUnicodeString(event, len(ch.encode("utf-16-le")) // 2, ch)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            time.sleep(pause)

    def allowed(ask=False):
        """May this app see the keys and type? macOS asks the user once (Accessibility)."""
        from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
        return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: ask}))

    def microphone():
        """May this app use the microphone? None: macOS will ask the first time."""
        import objc
        objc.loadBundle("AVFoundation", {}, "/System/Library/Frameworks/AVFoundation.framework", scan_classes=False)
        status = objc.lookUpClass("AVCaptureDevice").authorizationStatusForMediaType_("soun")
        return {0: None, 3: True}.get(status, False)

    def open_privacy(page):
        """The page of System Settings with that permission: Accessibility or Microphone."""
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_" + page])

    def in_dock(on):
        """This app lives in the menu bar, but while it has an ordinary window open it is in the Dock too."""
        from AppKit import NSApplication
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(0 if on else 1)  # regular, accessory
        if on:
            app.activateIgnoringOtherApps_(True)

    def colour_title(win_id, colour):
        """Gives the title bar of a window the colour of the window itself."""
        import objc
        from AppKit import NSColor
        window = objc.objc_object(c_void_p=int(win_id)).window()
        window.setTitlebarAppearsTransparent_(True)
        rgb = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        window.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(*rgb, 1))

    def on_reopen(do):
        """Calls do() when the user opens the app while it is running already. Keep what this returns."""
        from Foundation import NSAppleEventManager, NSObject

        class Reopened(NSObject):
            def opened_reply_(self, _event, _reply):
                do()

        listener = Reopened.alloc().init()
        NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
            listener, "opened:reply:", int.from_bytes(b"aevt", "big"), int.from_bytes(b"rapp", "big"))
        return listener

elif WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetAsyncKeyState.restype = ctypes.c_short
    CODES = {"leftctrl": 0xA2, "rightctrl": 0xA3, "leftalt": 0xA4, "rightalt": 0xA5, "leftcmd": 0x5B, "rightcmd": 0x5C,
             "leftshift": 0xA0, "rightshift": 0xA1}
    ESCAPE = 0x1B
    PLAIN = {c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"} | {f"f{n}": 0x6F + n for n in range(1, 13)}
    # Not the mouse buttons (1-6), not the keys that mean "either Ctrl", and not typed text (0xE7)
    OTHERS = [c for c in range(8, 255) if c not in CODES.values() and c not in (0x10, 0x11, 0x12, 0xE7)]

    class _Key(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class _Mouse(ctypes.Structure):  # never used, but it gives the union the size Windows expects
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class _Either(ctypes.Union):
        _fields_ = [("key", _Key), ("mouse", _Mouse)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _Either)]

    def _down(code):
        return bool(user32.GetAsyncKeyState(code) & 0x8000)

    def _type(text):
        data = text.encode("utf-16-le")
        for i in range(0, len(data), 2):
            pair = (_Input * 2)()
            for one, flags in zip(pair, (0x4, 0x4 | 0x2)):  # KEYEVENTF_UNICODE, and KEYEVENTF_KEYUP
                one.type = 1
                one.u.key = _Key(0, int.from_bytes(data[i:i + 2], "little"), flags, 0, 0)
            if user32.SendInput(2, pair, ctypes.sizeof(_Input)) != 2:
                raise OSError("Windows did not accept the typing")
            time.sleep(pause)

    def allowed(ask=False):
        return True

else:
    CODES, OTHERS, pretend, typed = {k: k for k in LABELS}, ["other"], set(), []
    ESCAPE = "esc"
    PLAIN = {k: k for k in [*"abcdefghijklmnopqrstuvwxyz", *(f"f{n}" for n in range(1, 13))]}

    def _down(code):
        return code in pretend

    def _type(text):
        typed.append(text)

    def allowed(ask=False):
        return True


if not MAC:
    def microphone():
        return True

    def open_privacy(page):
        pass

    def in_dock(on):
        pass

    def colour_title(win_id, colour):
        pass

    def on_reopen(do):
        return None


def escape_down():
    """Is Esc held, in whatever window?"""
    return bool(_down(ESCAPE))


def held():
    """The names of the modifier keys that are down, and "other" if any other key is."""
    if MAC:
        _listen()
    keys = {name for name, code in CODES.items() if _down(code)}
    if keys and any(_down(c) for c in OTHERS):
        keys.add("other")
    return keys


def type_text(text):
    """Types into the program in front. Returns False if the hotkey was not let go."""
    end = time.time() + 2
    while held():
        if time.time() > end:
            return False
        time.sleep(0.02)
    _type(text)
    return True


class Hotkey:
    """Call poll() many times a second. Same rules as on Ubuntu: only exactly these keys count,
    another key cancels, and Left Ctrl can join Right Ctrl later (on_mode)."""

    def __init__(self, bindings, on_down, on_mode, on_up, on_cancel):
        self.bindings = {mode: set(spec.split("+")) for mode, spec in bindings.items() if spec}
        for mode, keys in self.bindings.items():
            if not keys <= set(CODES):
                raise ValueError(f"unknown key in the hotkey for {mode}: {'+'.join(sorted(keys))}")
        self.on_down, self.on_mode, self.on_up, self.on_cancel = on_down, on_mode, on_up, on_cancel
        self.active = None
        self.blocked = False

    def poll(self):
        keys = held()
        match = next((m for m, want in self.bindings.items() if want == keys), None)
        if self.blocked:
            self.blocked = bool(keys)
        elif self.active is None:
            if match:
                self.active = match
                self.on_down(match)
            elif "other" in keys:
                self.blocked = True
        elif not self.bindings[self.active] <= keys:
            self.active, self.blocked = None, bool(keys)
            self.on_up()
        elif match is None:
            self.active, self.blocked = None, True
            self.on_cancel()
        elif match != self.active:
            self.active = match
            self.on_mode(match)


class Shortcut:
    """Keys pressed together once, such as "ctrl+alt+p" (Ctrl and Alt on either side). Call poll() many times a second."""

    def __init__(self, spec, do):
        *names, last = spec.split("+")
        if last not in PLAIN or not names or not set(names) <= set(EITHER):
            raise ValueError(f"unknown shortcut: {spec}")
        self.names, self.key, self.do, self.was = names, PLAIN[last], do, True

    def poll(self):
        if MAC:
            _listen()
        want = {name: any(_down(CODES[side + name]) for side in ("left", "right")) for name in EITHER}
        now = _down(self.key) and all(want[name] == (name in self.names) for name in want)
        if now and not self.was:
            self.do()
        self.was = now


class Recorder:
    """Records 16 kHz mono from the default microphone."""

    def __init__(self):
        self.stream = None
        self.chunks = []
        self.level = 0.0
        self.rate = SAMPLE_RATE

    def start(self):
        import sounddevice as sd
        self.level, self.chunks = 0.0, []
        chunks = self.chunks

        def heard(data, _frames, _time, _status):
            chunks.append(data[:, 0].copy())
            rms = float(np.sqrt(np.mean(data * data)))
            self.level = min(1.0, max(0.0, (20 * np.log10(rms + 1e-9) + 50) / 40))

        try:
            for rate in (SAMPLE_RATE, None):  # some microphones only accept their own rate
                try:
                    self.stream = sd.InputStream(samplerate=rate, channels=1, dtype="float32", blocksize=0, callback=heard)
                    self.rate = self.stream.samplerate
                    self.stream.start()
                    return
                except sd.PortAudioError:
                    if rate is None:
                        raise
        except sd.PortAudioError as err:
            self.stream = None
            raise OSError(str(err)) from err

    def stop(self):
        stream, self.stream = self.stream, None
        if stream is None:
            return np.zeros(0, np.float32)
        stream.stop()
        stream.close()
        audio = np.concatenate(self.chunks) if self.chunks else np.zeros(0, np.float32)
        if audio.size and self.rate != SAMPLE_RATE:
            n = int(audio.size * SAMPLE_RATE / self.rate)
            step = max(1, round(self.rate / SAMPLE_RATE))
            smooth = np.convolve(audio, np.ones(step) / step, "same")  # keeps high notes from folding back
            audio = np.interp(np.arange(n) * self.rate / SAMPLE_RATE, np.arange(audio.size), smooth).astype(np.float32)
        return audio


def play(path, volume):
    def run():
        try:
            import sounddevice as sd
            with wave.open(path) as f:
                sound = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
                sd.play(sound.astype(np.float32) / 32768 * volume, f.getframerate())
        except Exception as err:
            log.warning("no sound effects: %s", type(err).__name__)
    threading.Thread(target=run, daemon=True).start()


def quiet():
    if "sounddevice" in sys.modules:
        sys.modules["sounddevice"].stop()


# --------------------------------------------------------------------------- starting at login

AGENT = os.path.expanduser("~/Library/LaunchAgents/com.losspectre.voicetools.plist")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def starts_at_login():
    if MAC:
        return os.path.exists(AGENT)
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                winreg.QueryValueEx(key, "VoiceTools")
            return True
        except OSError:
            return False
    return False


def start_at_login(on):
    """Only for the packaged app, where sys.executable is the app itself."""
    if MAC:
        if on:
            import plistlib
            os.makedirs(os.path.dirname(AGENT), exist_ok=True)
            with open(AGENT, "wb") as f:
                plistlib.dump({"Label": "com.losspectre.voicetools", "ProgramArguments": [sys.executable], "RunAtLoad": True}, f)
        elif os.path.exists(AGENT):
            os.remove(AGENT)
    elif WINDOWS:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            if on:
                winreg.SetValueEx(key, "VoiceTools", 0, winreg.REG_SZ, f'"{sys.executable}"')
            else:
                winreg.DeleteValue(key, "VoiceTools")


def refresh_start_at_login():
    """The app may have been moved or renamed (it was Voice Tools before 1.4): start this one from now on."""
    try:
        if starts_at_login():
            start_at_login(True)
    except OSError:
        pass  # it can be switched on again in the control panel


def open_file(path):
    if WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen((["open", "-t", path] if os.path.isfile(path) else ["open", path]) if MAC else ["xdg-open", path])
