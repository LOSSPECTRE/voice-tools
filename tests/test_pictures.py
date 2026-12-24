"""Picture questions: which ones are recognised, and what happens when a service fails.

    venv/bin/python tests/test_pictures.py [--online]
"""
import os
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pictures as p

bad = 0


def ok(name, value):
    global bad
    bad += not value
    print(("ok  " if value else "BAD ") + name)


YES = {
    "Hey Rush, show me a picture of a red panda": "red panda", "Rush show me a picture of a cat": "cat",
    "Show me a picture of ISHOWspeed.": "ISHOWspeed", "show me a picture of I show speed": "I show speed",
    "Can you show me a picture of the Eiffel Tower at night, please?": "Eiffel Tower at night",
    "Okay, could you please find me some nice photos of red pandas on the internet": "red pandas",
    "What does a capybara look like?": "capybara", "Show me what a capybara looks like": "capybara",
    "Picture of Virat Kohli": "Virat Kohli", "Show me Cristiano Ronaldo's picture": "Cristiano Ronaldo",
    "I want to see a photo of Mount Everest": "Mount Everest", "Pull up an image of the Mona Lisa from Google": "Mona Lisa",
}
NO = ["How do I take a picture of the moon?", "What is a picture frame made of?", "Show me how to make tea",
      "Who painted this picture of a girl with a pearl earring?", "Give me three tips for a tidy desk",
      "Show me a picture of him", "What does this error mean?", "Explain what a photo of a black hole tells us",
      "What does GDP stand for?", "Show me what to do", "What's the best camera for photos of birds?"]
for q, want in YES.items():
    ok(f"{q!r} -> {p.subject(q)!r}", p.subject(q) == want)
for q in NO:
    ok(f"not a picture question: {q!r} ({p.subject(q)!r})", p.subject(q) is None)
SEE = {"Show me a Rubik's Cube": "Rubik's Cube", "Can you show me the Eiffel Tower, please?": "Eiffel Tower",
       "Hey Rush, show me a red panda.": "red panda", "I want to see a blue whale": "blue whale"}
for q, want in SEE.items():
    ok(f"something to look at: {q!r} -> {p.thing(q)!r}", p.subject(q) is None and p.thing(q) == want)
for q in ("Show me how to solve a Rubik's Cube", "Show me a recipe for pancakes", "Show me an example of a haiku", "Show me the red one",
          "Show me another", "Show me it", "Show me the difference between a crow and a raven", "What is a Rubik's Cube?", "Show me my files"):
    ok(f"for the AI: {q!r} ({p.thing(q)!r})", p.subject(q) is None and p.thing(q) is None)
ok("titles", p.fits("I show speed", "IShowSpeed") and p.fits("red pandas", "Red panda") and p.fits("Speed", "Speed (film)")
   and not p.fits("I show speed", "Speed dating"))

# Pretend services
real_get, real_searches = p._get, (p._wikipedia, p._openverse)
JPEG = b"\xff\xd8\xff rest"


def pretend(wiki, openverse, get=lambda url: JPEG):
    def give(x):
        def search(_wanted):
            if isinstance(x, Exception):
                raise x
            return [{"title": t, "about": "", "source": "s", "url": "https://x/" + t} for t in x]
        return search
    p._wikipedia, p._openverse, p._get = give(wiki), give(openverse), get


busy = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
pretend(["Cat", "Dog"], ["other cat"])
ok("Wikipedia first", p.find("cat")["title"] == "Cat")
pretend(busy, ["a cat"])
ok("the other service when one is busy", p.find("cat")["title"] == "a cat")
pretend(["Felidae"], [])
ok("Wikipedia's best guess last", p.find("cat")["title"] == "Felidae")
pretend([], [])
ok("nothing found", p.find("cat") is None)
pretend(["Cat"], ["a cat"], lambda url: b"<html>" if url.endswith("Cat") else JPEG)
ok("something that is no picture is skipped", p.find("cat")["title"] == "a cat")
pretend(["Cat"], [])
ok("stops when the box is closed", p.find("cat", lambda: True) is None)
pretend(OSError("no net"), OSError("no net"))
try:
    p.find("cat")
    ok("no internet", False)
except p.Offline:
    ok("no internet", True)
p._get, (p._wikipedia, p._openverse) = real_get, real_searches
try:
    p._get("file:///etc/hostname")
    ok("only secure web addresses", False)
except ValueError:
    ok("only secure web addresses", True)

if "--online" in sys.argv:
    for q in ("I show speed", "Eiffel Tower at night", "cute cat"):
        t = time.time()
        found = p.find(q)
        ok(f"online {q!r}: {found and (found['title'], found['source'], len(found['data']) // 1024)} in {time.time() - t:.1f}s", bool(found))
        time.sleep(1.5)
sys.exit(1 if bad else 0)
