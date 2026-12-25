"""Checks, with a stand-in for Ollama, that a question never makes it load the model twice.  venv/bin/python tests/test_ollama.py"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ["VOICE_TOOLS_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core

MODEL = core.DEFAULTS["prompt_model"]
asked, loads, size = [], [], [None]


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, data):
        data = json.dumps(data).encode() + b"\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply({"models": [{"name": MODEL}] if self.path == "/api/tags" or size[0] else []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        wanted = body.get("options", {}).get("num_ctx", 4096)  # what Ollama takes if nobody says
        if wanted != size[0]:
            loads.append(wanted)
        size[0] = wanted
        asked.append((self.path, body))
        self.reply({"message": {"content": "Hello"}, "done": True})


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
bad = 0


def ok(what, good):
    global bad
    bad += not good
    print("ok " if good else "BAD", what)


for action in "answer", "type":
    asked.clear(), loads.clear()
    size[0] = None
    o = core.Ollama({**core.DEFAULTS, "ollama_url": f"http://127.0.0.1:{server.server_port}", "prompt_action": action})
    for _ in 1, 2:
        o.preload()
        o.answer("Hi", None, core.Stream()) if action == "answer" else o.rewrite("Hi", lambda n: None)
    ok(f"{action}: the model is loaded once for two questions", len(loads) == 1)
    ok(f"{action}: a fresh model reads the same instructions the question brings",
       asked[0][1]["messages"][0] == asked[1][1]["messages"][0])
    ok(f"{action}: a loaded model keeps the chat it remembers", asked[2][0] == "/api/generate" and "prompt" not in asked[2][1])
sys.exit(bool(bad))
