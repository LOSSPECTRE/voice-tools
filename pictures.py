"""Finds a picture on the internet for questions like "show me a picture of a red panda".

Used only when "web_pictures" is on. It sends the subject ("a red panda") to Wikipedia and, if
that has nothing fitting, to Openverse, a library of free pictures. Both are free and need no
account. Nothing is saved to disk.
"""
import difflib
import json
import re
import urllib.error
import urllib.parse
import urllib.request

AGENT = {"User-Agent": "voice-tools/1.0 (desktop dictation tool)"}  # says nothing about the user
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
BIGGEST = 12_000_000  # bytes
KINDS = ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"RIFF", "webp"))

_PIC = r"(?:pictures?|photos?|photographs?|images?|pics?)"
_POLITE = (r"(?:(?:hey|hi|ok|okay|so|um|uh|please|just|now|and|can you|could you|will you|would you|"
           r"i want(?: you)? to|i(?:'d| would) like(?: you)? to|let me)[\s,]+)*")
_ASK = [re.compile(p, re.I) for p in (
    rf"^{_POLITE}(?:show|see|find|get|give|display|bring up|pull up|look up|search(?: for)?)\s+(?:me\s+|us\s+)?"
    rf"(?:[\w'-]+\s+){{0,3}}?{_PIC}\s+(?:of|for|showing|with)\s+(?P<x>.+)$",
    rf"^{_POLITE}(?:an?\s+|some\s+|the\s+)?{_PIC}\s+of\s+(?P<x>.+)$",
    rf"^{_POLITE}show\s+(?:me\s+|us\s+)?(?P<x>(?!how\b|what\b|why\b|where\b|when\b).+?)(?:'s)?\s+{_PIC}$",
    rf"^{_POLITE}(?:show me\s+)?what\s+(?:does|do|did)\s+(?P<x>.+?)\s+looks?\s+like$",
    rf"^{_POLITE}show\s+(?:me\s+|us\s+)?what\s+(?P<x>.+?)\s+looks?\s+like$")]
_END = re.compile(r"[\s,]+(?:please|for me|now|(?:from|on|off|in) (?:the )?(?:internet|web|google|online))$", re.I)
_UNCLEAR = {"it", "him", "her", "them", "this", "that", "these", "those", "you", "me", "a", "an", "the", "some", "one",
            "another", "more", "yourself", "something", "anything", "everything", "both", "all"}
# "Show me a red panda": a thing to look at, unless one of these words says it is something to read
_SHOW = re.compile(rf"^{_POLITE}(?:show\s+(?:me|us)|(?:i want to|i(?:'d| would) like to|let me|can i|could i)\s+see)\s+(?P<x>.+)$", re.I)
_TO_READ = set("""how what why where when who which whether if to my your our his their
    example examples way ways step steps list recipe recipes code command commands formula formulas algorithm algorithms
    difference differences summary table instructions tutorial tips ideas proof solution solutions answer answers meaning
    definition translation word words sentence sentences poem story joke jokes script function program plan schedule time
    weather date news price prices result results fact facts reason reasons video videos option options information info
    details explanation comparison history timeline email letter message quote quotes lyrics text names one ones""".split())


class Offline(Exception):
    """The internet, or both picture services, can't be reached."""


def subject(question):
    """What a picture is wanted of, or None if the question is about something else."""
    q = re.sub(r"\s+", " ", question).strip(" .?!,\"'")
    q = re.sub(r"^(?:(?:hey|hi|hello|ok|okay)[\s,]+)?rush[\s,.!]+", "", q, flags=re.I)  # the AI's name
    while _END.search(q):
        q = _END.sub("", q)
    for ask in _ASK:
        m = ask.match(q)
        if m:
            x = re.sub(r"^(?:an?|the|some)\s+", "", m.group("x").strip(" .?!,\"'"), flags=re.I)
            return x if x and x.lower() not in _UNCLEAR else None
    return None


def thing(question):
    """What someone may want to see without saying "picture" ("show me a Rubik's Cube"), or None.
    Only a guess: if there is no picture of it, the AI should answer."""
    q = re.sub(r"\s+", " ", question).strip(" .?!,\"'")
    q = re.sub(r"^(?:(?:hey|hi|hello|ok|okay)[\s,]+)?rush[\s,.!]+", "", q, flags=re.I)
    while _END.search(q):
        q = _END.sub("", q)
    m = _SHOW.match(q)
    if not m:
        return None
    x = re.sub(r"^(?:an?|the|some)\s+", "", m.group("x").strip(" .?!,\"'"), flags=re.I)
    words = x.lower().split()
    if not words or len(words) > 6 or x.lower() in _UNCLEAR or _TO_READ.intersection(words):
        return None
    return x


def _get(url, limit=BIGGEST):
    if not url.startswith("https://"):
        raise ValueError("not a secure address")
    for last in (False, True):  # a connection that hangs usually works the second time
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=4) as r:
                data = r.read(limit + 1)
            break
        except urllib.error.HTTPError:  # a clear "no": asking again does not help
            raise
        except OSError:
            if last:
                raise
    if len(data) > limit:
        raise ValueError("too big")
    return data


def _ask(address, **query):
    return json.loads(_get(address + "?" + urllib.parse.urlencode(query)))


def _plain(text):
    return re.sub(r"[\W_]+", "", re.sub(r"\([^)]*\)", "", text).lower())


def fits(wanted, title):
    """Is this title about the wanted thing? "I show speed" fits "IShowSpeed"."""
    a, b = _plain(wanted), _plain(title)
    return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def _wikipedia(wanted):
    found = _ask(WIKIPEDIA, action="query", format="json", formatversion=2, generator="search", gsrsearch=wanted,
                 gsrlimit=5, prop="pageimages|description", piprop="thumbnail", pithumbsize=960, redirects=1)
    pages = sorted(found.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    return [{"title": p["title"], "about": p.get("description", ""), "source": "Wikipedia",
             "url": p["thumbnail"]["source"]} for p in pages if p.get("thumbnail")]


def _openverse(wanted):
    found = _ask(OPENVERSE, q=wanted, page_size=10, mature="false")
    out = []
    for r in found.get("results", []):
        if r.get("thumbnail") and not r.get("mature"):
            by = f"Photo by {r['creator']}" if r.get("creator") else ""
            out.append({"title": r.get("title") or wanted, "about": by, "source": "Openverse", "url": r["thumbnail"]})
    words = [w for w in re.findall(r"\w+", wanted.lower()) if len(w) > 2]
    return [p for p in out if all(w in p["title"].lower() for w in words)]


def find(wanted, stopped=lambda: False):
    """The best picture: {"title", "about", "source", "data"}, or None if there is none.
    stopped() is asked between the steps. Raises Offline if nothing could be reached."""
    reached, wiki = False, []

    def candidates():
        nonlocal reached, wiki
        for search in (_wikipedia, _openverse):
            if stopped():
                return
            try:
                found = search(wanted)
                reached = True
            except (OSError, ValueError, KeyError):  # no internet, too many requests, odd answer
                continue
            if search is _wikipedia:
                wiki = found
                found = [p for p in found if fits(wanted, p["title"])]
            yield from found[:3]
        yield from wiki[:1]  # not the same name, but what Wikipedia thinks was meant

    for picture in candidates():
        if stopped():
            return None
        try:
            data = _get(picture["url"])
        except (OSError, ValueError):
            continue
        if any(data.startswith(mark) for mark, _ in KINDS):
            return {**picture, "data": data}
    if not reached and not stopped():
        raise Offline
    return None


def kind(data):
    return next(name for mark, name in KINDS if data.startswith(mark))
