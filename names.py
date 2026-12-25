"""Puts names right that speech recognition spelled by ear: "Shah Ruk Kan" becomes "Shah Rukh Khan".

Every name has a sound: its consonants and vowels, without spaces, silent letters or double ones. A few words
next to each other that sound almost the same as a name become that name. Ordinary English is left alone: at
least one of the words must be unusual, or all of them written with capitals in the middle of a sentence. The user's
own names (control panel) also replace ordinary words that sound exactly the same.
The names are in assets/names.txt, ordinary words in assets/words.txt (from SCOWL, sizes 10 to 50).
Nothing is saved or sent anywhere.
"""
import functools
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
VOWELS = set("aeiou")
LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    "ay bee see dee ee ef jee aych eye jay kay el em en oh pee cue ar ess tee you vee doubleyou ex why zee").split()))
# Written letters -> sounds, in this order. S: sh, C: ch, J: j
SOUNDS = [(re.compile(a), b) for a, b in (
    (r"^mc(?=[^aeiou])", "mak"), (r"tch|tsch", "C"), (r"sch(?=[^aeiou])|sh|sch$", "S"), (r"chh?", "C"), (r"ph", "f"),
    (r"([bdgkptj])h", r"\1"), (r"ck|q", "k"), (r"dg(?=[eiy])|j", "J"), (r"^kn", "n"), (r"^wr", "r"), (r"mb$", "m"), (r"x", "ks"),
    (r"c(?=[eiy])", "s"), (r"c", "k"), (r"z", "s"), (r"w(?=[aeiouy])", "v"), (r"(?<=[aeiou])w", "u"),
    (r"y(?=[aeiou])", "i"), (r"y", "i"), (r"h", ""), (r"oo|ou|ue|ew", "u"), (r"ee|ea|ie|ey|ei", "i"), (r"ai|ay|ae", "e"), (r"au|aw|oa", "o"),
    (r"(.)\1+", r"\1"))]
ALIKE = {frozenset(p) for p in ("bp", "dt", "gk", "vf", "sS", "SC", "CJ", "nm", "Js", "lr")}
WORD = re.compile(r"[^\W_]+(?:['’.\-][^\W_]+)*\.?", re.U)
LIMIT = 0.17  # how different the sounds may be, of 1


def plain(text):
    text = unicodedata.normalize("NFKD", text.translate(str.maketrans("øØłŁđĐıß’", "oOlLdDis'")))
    return re.sub(r"[^a-z ]", "", "".join(c for c in text if not unicodedata.combining(c)).lower())


@functools.lru_cache(maxsize=4096)
def sound(word):
    """The sound of one word."""
    word = word.rstrip(".")  # an initial
    if len(word) <= 4 and word.isupper() and word.isalpha():  # DP is said "dee pee"
        return "".join(sound(LETTERS.get(c.lower(), c)) for c in word)
    s = plain(word)
    for pattern, by in SOUNDS:
        s = pattern.sub(by, s)
    return s


def heard(words):
    """The sound of several words said in one go."""
    return re.sub(r"(.)\1+", r"\1", "".join(sound(w) for w in words))


def _weight(c):
    return 0.35 if c in VOWELS else 1.0


@functools.lru_cache(maxsize=8192)
def _size(s):
    return sum(map(_weight, s))


@functools.lru_cache(maxsize=None)
def _swap(x, y):
    if x in VOWELS and y in VOWELS:
        return 0.2
    if x in VOWELS or y in VOWELS:
        return 1.2
    return 0.45 if frozenset((x, y)) in ALIKE else 1.0


def distance(a, b, limit):
    """How differently two sounds were said, from 0 to 1 or more. Vowels count for little."""
    size_a, size_b = _size(a), _size(b)
    whole = max(size_a, size_b, 0.1)
    most = limit * whole
    if abs(size_a - size_b) > most:
        return 1.0
    row = [0.0]
    weights = [_weight(c) for c in b]
    for w in weights:
        row.append(row[-1] + w)
    for x in a:
        drop = _weight(x)
        left = low = row[0] + drop
        new = [left]
        for j, y in enumerate(b):
            left += weights[j]
            if row[j + 1] + drop < left:
                left = row[j + 1] + drop
            if row[j] < left:  # else no swap can be better
                swap = row[j] + (0 if x == y else _swap(x, y))
                if swap < left:
                    left = swap
            new.append(left)
            if left < low:
                low = left
        row = new
        if low > most:
            return 1.0
    return row[-1] / whole


@functools.lru_cache(maxsize=1)
def ordinary():
    with open(os.path.join(HERE, "assets", "words.txt"), encoding="utf-8") as f:
        return frozenset(f.read().split())


def _entry(line):
    """"Name = how it sounds, or like this" -> (name, its sounds, how many words it may have been written as)"""
    name, _, said = line.partition("=")
    name = name.strip()
    ways = [w.split() for w in [name, *said.split(",")] if w.strip()]
    sounds = {heard(w) for w in ways if plain(" ".join(w)).strip()}
    return name, sounds, max(map(len, ways))


@functools.lru_cache(maxsize=1)
def famous():
    with open(os.path.join(HERE, "assets", "names.txt"), encoding="utf-8") as f:
        return [_entry(line) for line in f if line.strip() and not line.startswith("#")]


def own(cfg):
    """The names the user added, one entry each."""
    given = cfg.get("names") or []
    if isinstance(given, str):
        given = re.split(r"[\n;]", given)
    return [_entry(n) for n in given if isinstance(n, str) and plain(n).strip()]


class Names:
    def __init__(self, cfg):
        self.mine = own(cfg)
        self.known = famous() if cfg.get("known_names", True) else []

    def _best(self, words, usual, titled):
        said = heard(words)
        best = (1.0, None)
        for names, limit, short in ((self.mine, LIMIT + 0.03, 2), (self.known, LIMIT, 4)):
            if names is self.known and usual:
                if not titled:
                    break
                limit -= 0.06
            for name, sounds, most in names:
                if len(words) > most + 1:
                    continue
                for s in sounds:
                    if len(s) < short or s[0] in VOWELS and said[:1] not in VOWELS and len(s) < 6:
                        continue
                    if usual and not titled and s != said:  # ordinary words only become the user's own names if they sound the same
                        continue
                    allowed = limit * min(1.0, _size(s) / 4)  # short names must fit better
                    d = distance(said, s, allowed)
                    if d <= allowed and d < best[0]:
                        best = (d, name)
        return best

    def fix(self, text):
        if not (self.mine or self.known) or not text:
            return text
        found = list(WORD.finditer(text))
        words = [m.group().rstrip(".") for m in found]
        # "Khan's" is Khan and 's
        stems = [re.sub(r"['’]s$", "", w) for w in words]
        common = [plain(w).strip() in ordinary() or w.isdigit() for w in stems]

        @functools.lru_cache(maxsize=None)
        def match(i):
            """The name that starts at word i: (difference, number of words, name)"""
            best = (1.0, 0, None)
            for n in range(1, min(6, len(words) - i) + 1):
                if n > 1:
                    last = i + n - 2
                    between = text[found[last].start() + len(words[last]):found[last + 1].start()]
                    if re.search(r"[^\s.\-]" if len(words[last]) == 1 else r"[^\s\-]", between) or stems[last] != words[last]:
                        break  # a comma or a full stop: not one name
                titled = n > 1 and all(w[:1].isupper() for w in words[i:i + n]) and \
                    bool(re.search(r"[\w,]\s+$", text[max(0, found[i].start() - 20):found[i].start()]))  # not the start of a sentence
                d, name = self._best(tuple(stems[i:i + n]), all(common[i:i + n]), titled)
                if name and d < best[0]:
                    best = (d, n, name)
            return best

        out, at, i = [], 0, 0
        while i < len(words):
            best = match(i)
            if best[2] and best[1] > 1 and common[i]:  # "of Virat Kohli": the "of" is not part of it
                later = match(i + 1)
                if best[0] > 0 and later[2] and later[0] < best[0] + 0.06:
                    i += 1
                    continue
            if best[2]:
                last = i + best[1] - 1
                end = found[last].start() + len(stems[last])
                out += [text[at:found[i].start()], best[2]]
                at, i = end, last + 1
            else:
                i += 1
        return "".join(out) + text[at:]
