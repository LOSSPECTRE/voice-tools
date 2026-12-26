"""Finds out whether there is a newer Ragnarok OS. It only tells: nothing is downloaded or installed by itself.

Once a day the running app asks GitHub for the newest version and what is new in it. The question holds nothing about
the user, not even which version they have. The control panel shows the answer, which waits in updates.json.
"update_check": false turns it off.
"""
import json
import logging
import os
import re
import threading
import time
import urllib.request

import core

VERSION = "1.5.4"  # the version of this program; packaging/windows.iss must say the same
NEWEST = "https://api.github.com/repos/LOSSPECTRE/voice-tools/releases/latest"
PAGE = "https://losspectre.github.io/voice-tools/#download"
FILE = os.path.join(core.DATA, "updates.json")
DAY = 24 * 3600
log = logging.getLogger("dictate")


def number(version):
    """"v1.10.0" -> (1, 10, 0), or None if it isn't a version."""
    return tuple(map(int, version.lstrip("v").split("."))) if re.fullmatch(r"v?\d{1,4}(\.\d{1,4}){1,3}", version or "") else None


def _read():
    try:
        with open(FILE, encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _words(notes):
    """What is new as a few plain words: the text before the first empty line, without signs and links."""
    first = str(notes or "").replace("\r", "").strip().split("\n\n")[0]
    first = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", first)
    first = " ".join(re.sub(r"[*_`#<>]", "", first).split())
    return "" if "http" in first else first[:300]


def check(cfg):
    """Asks GitHub if the last answer is more than a day old. Never raises: without internet it is tried again later."""
    last = _read().get("checked", 0)
    if not cfg["update_check"] or not isinstance(last, (int, float)) or 0 <= time.time() - last < DAY:
        return
    try:
        ask = urllib.request.Request(NEWEST, headers={"User-Agent": "desktop-app", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(ask, timeout=10) as r:
            found = json.loads(r.read(1_000_000))
        if not number(found["tag_name"]):
            raise ValueError("not a version")
        with open(FILE + ".new", "w", encoding="utf-8") as f:
            json.dump({"checked": time.time(), "version": found["tag_name"].lstrip("v"), "news": _words(found.get("body"))}, f)
        os.replace(FILE + ".new", FILE)
        log.info("newest version: %s", found["tag_name"])
    except Exception as err:
        log.info("could not look for a new version: %s", type(err).__name__)


def watch(cfg):
    """Keeps checking in the background, as long as the app runs. cfg: the settings the app uses, so a change counts."""
    def run():
        time.sleep(60)  # the start is busy enough
        while True:
            check(cfg)
            time.sleep(3600)
    threading.Thread(target=run, daemon=True).start()


def newer(cfg):
    """(version, what is new) if there is a newer one than this, or None."""
    found = _read()
    there = number(found.get("version"))
    return (found["version"], str(found.get("news") or "")) if cfg["update_check"] and there and there > number(VERSION) else None
