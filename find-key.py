#!/usr/bin/env python3
"""Shows what Linux sees when you press a special key, to choose a dictation hotkey.

    ./find-key.py            (in this folder; Ctrl+C to stop)

Letters, numbers, punctuation and Ctrl/Alt/Shift are never shown, so it is safe
to leave running while you type. Keys that send nothing at all (on many laptops
the Fn key) simply do not appear.
"""
import argparse
import glob
import os
import select
import sys
import time

# Run with the Python environment in this folder (it has evdev), wherever the folder is.
VENV = os.path.join(os.path.dirname(os.path.realpath(__file__)), "venv")
if sys.prefix != VENV:
    py = os.path.join(VENV, "bin", "python")
    os.execv(py, [py, os.path.realpath(__file__), *sys.argv[1:]])

import evdev  # noqa: E402
from evdev import ecodes as E  # noqa: E402

HIDDEN = {getattr(E, "KEY_" + c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890"} | {
    E.KEY_MINUS, E.KEY_EQUAL, E.KEY_BACKSPACE, E.KEY_TAB, E.KEY_LEFTBRACE, E.KEY_RIGHTBRACE,
    E.KEY_ENTER, E.KEY_SEMICOLON, E.KEY_APOSTROPHE, E.KEY_GRAVE, E.KEY_BACKSLASH, E.KEY_COMMA,
    E.KEY_DOT, E.KEY_SLASH, E.KEY_SPACE, E.KEY_102ND, E.KEY_CAPSLOCK,
    E.KEY_LEFTSHIFT, E.KEY_RIGHTSHIFT, E.KEY_LEFTCTRL, E.KEY_RIGHTCTRL, E.KEY_LEFTALT, E.KEY_RIGHTALT,
    E.KEY_LEFTMETA, E.KEY_RIGHTMETA,
} | {c for n, c in E.ecodes.items() if n.startswith("KEY_KP")}


def name(code):
    n = E.KEY.get(code, f"code {code}")
    n = n[0] if isinstance(n, list) else n
    return n.removeprefix("KEY_").lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=0, help="stop after this long (0 = until Ctrl+C)")
    ap.add_argument("--stop-after-fn", type=int, default=0, help="stop after this many Fn presses")
    args = ap.parse_args()

    devices = {}
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        if E.EV_KEY in dev.capabilities() and dev.name != "voice-tools virtual keyboard":
            devices[dev.fd] = dev
    if not devices:
        sys.exit("Cannot read any keyboard (run: sudo bash setup-permissions.sh, in this folder)")
    print("Watching:", ", ".join(d.name for d in devices.values()))
    print("Press the key you want to use. Typing keys are not shown.", flush=True)

    pending = {}  # fd -> scancode of a press not (yet) matched to a key
    fn_presses = 0
    end = time.time() + args.seconds if args.seconds else None
    while end is None or time.time() < end:
        readable, _, _ = select.select(list(devices), [], [], 0.5)
        for fd in readable:
            for ev in devices[fd].read():
                if ev.type == E.EV_MSC and ev.code == E.MSC_SCAN:
                    pending[fd] = ev.value
                elif ev.type == E.EV_KEY:
                    pending.pop(fd, None)
                    if ev.value == 2 or ev.code in HIDDEN:
                        continue
                    print(f"{time.strftime('%H:%M:%S')}  {name(ev.code):12s} {'pressed' if ev.value else 'released'}"
                          f"   ({devices[fd].name})", flush=True)
                    if ev.code == E.KEY_FN and ev.value == 1:
                        fn_presses += 1
                elif ev.type == E.EV_SYN and pending.get(fd) is not None:
                    print(f"{time.strftime('%H:%M:%S')}  unnamed key, scancode {pending.pop(fd):#x}"
                          f"   ({devices[fd].name})", flush=True)
        if args.stop_after_fn and fn_presses >= args.stop_after_fn:
            print("Fn key works.", flush=True)
            return
    print(f"Stopped. Fn presses seen: {fn_presses}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
