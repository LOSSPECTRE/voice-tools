"""Tests the daily look for a new version with a stand-in for GitHub.  venv/bin/python tests/test_updates.py [--online]"""
import json
import os
import re
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ["VOICE_TOOLS_DATA"] = tempfile.mkdtemp()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import core
import updates

bad, asked, answer = 0, [], [{}]


def ok(what, good):
    global bad
    bad += not good
    print("ok " if good else "BAD", what)


class GitHub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        asked.append(self.path + str(self.headers))
        data = answer[0] if isinstance(answer[0], bytes) else json.dumps(answer[0]).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


on, off = dict(core.DEFAULTS), {**core.DEFAULTS, "update_check": False}
if "--online" in sys.argv:
    updates.check(on)
    print("GitHub says:", updates._read())
    os.remove(updates.FILE)
server = HTTPServer(("127.0.0.1", 0), GitHub)
threading.Thread(target=server.serve_forever, daemon=True).start()
updates.NEWEST = f"http://127.0.0.1:{server.server_port}/latest"

ok("on from the start", on["update_check"] is True)
ok("versions are compared as numbers", updates.number("v1.10.0") > updates.number("1.9.9") and updates.number("newest") is None)
with open(os.path.join(ROOT, "packaging", "windows.iss"), encoding="utf-8") as f:
    ok("the Windows installer has the same version", re.search(r"^AppVersion=(.+)$", f.read(), re.M).group(1).strip() == updates.VERSION)
answer[0] = {"tag_name": "v99.0", "body": "Rush is **faster**, see [this](https://x.y).\r\n\r\n- more"}
updates.check(off)
ok("switched off, it asks nothing", not asked)
updates.check(on)
ok("it finds a newer version and says what is new", updates.newer(on) == ("99.0", "Rush is faster, see this."))
ok("it sends neither the version nor the system", updates.VERSION not in asked[0] and not re.search("linux|windows|mac|python", asked[0], re.I))
updates.check(on)
ok("only once a day", len(asked) == 1)
ok("switched off, it shows nothing", updates.newer(off) is None)


def yesterday():
    with open(updates.FILE, "w") as f:
        json.dump({"checked": time.time() - updates.DAY - 1, "version": "99.0", "news": ""}, f)


yesterday(); answer[0] = {"tag_name": "v" + updates.VERSION, "body": "**Full Changelog**: https://x.y"}
updates.check(on)
ok("the next day it asks again, and this version is not news", len(asked) == 2 and updates.newer(on) is None)
for name, reply in (("nonsense", b"<html>"), ("a strange version", {"tag_name": "../x"}), ("a list", [])):
    yesterday(); answer[0] = reply; updates.check(on)
    ok(f"{name} instead of an answer changes nothing", updates.newer(on) == ("99.0", ""))
server.shutdown(); server.server_close(); updates.check(on)
ok("neither does no internet", updates.newer(on) == ("99.0", ""))
with open(updates.FILE, "w") as f:
    f.write("{broken")
ok("a broken file is no problem", updates.newer(on) is None)
sys.exit(bool(bad))
