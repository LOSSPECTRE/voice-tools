"""Writes spoken numbers as numbers: "one point five point three" becomes 1.5.3 and "dot fifty" becomes .50.

Parakeet does this by itself most of the time, but not always. What it already wrote well stays. English only.
"Point" is also an ordinary word ("a good point five people made"), so without a number before it, it only counts
where a number is expected. Counting ("one, two, three"), percentages and numbers from ten up become digits; smaller ones
in a sentence stay words, as in "two or three more".
"""
import re

UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine".split())}
TEENS = {w: i for i, w in enumerate("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
DIGITS = {**{w: str(n) for w, n in UNITS.items()}, "oh": "0", "o": "0"}
NUMBERS = {*UNITS, *TEENS, *TENS, "hundred", "thousand", "million", "billion"}
TOKEN = re.compile(r"\$?\d+(?:[.,:]\d+)*%?|[^\W\d_]+(?:['’][^\W\d_]+)*")
UNIT = set("""percent dollar dollars cent cents euro euros pound pounds rupee rupees dirham dirhams second seconds minute minutes hour hours
 day days week weeks month months year years meter meters metre metres kilometer kilometers kilometre kilometres mile miles inch inches foot feet
 centimeters millimeters kilo kilos kilogram kilograms gram grams liter liters litre litres degree degrees pixel pixels volt volts watt watts
 megabytes gigabytes terabytes point points times people of a an and or million billion thousand hundred""".split())
# Words after which "point five" is a number and not a point someone made
BEFORE = set("""is was are be to by at of about around only just than under over costs cost equals minus plus times from version with
 volume opacity and or between roughly nearly almost scale""".split())
# Words around a time of day
WHEN = set("at by until till before after around about from to since is was its it's now between and".split())
THEN = set("am pm a p in on today tonight tomorrow yesterday sharp".split())
PRICE = set("cost costs costing pay paid pays price priced for".split())
HOUR = {w: n for w, n in {**UNITS, **TEENS}.items() if 1 <= n <= 12}
ENDINGS = "com|org|net|io|ai|app|dev|gov|edu|co|uk|py|js|ts|json|html|css|txt|pdf|png|jpg|zip|exe|md"


class _Text:
    def __init__(self, text):
        self.text = text
        self.found = list(TOKEN.finditer(text))
        self.words = [m.group().lower() for m in self.found]

    def joined(self, i):
        """Word i follows the one before it with nothing but a space or a hyphen between them."""
        return 0 < i < len(self.words) and bool(re.fullmatch(r"\s+|-", self.text[self.found[i - 1].end():self.found[i].start()]))

    def word(self, i, first=False):
        return self.words[i] if 0 <= i < len(self.words) and (first or self.joined(i)) else ""

    def small(self, i, first=False):
        """A number below 100: (value, words used)."""
        w, after = self.word(i, first), self.word(i + 1)
        if w in TENS:
            return (TENS[w] + UNITS[after], 2) if UNITS.get(after) else (TENS[w], 1)
        n = {**UNITS, **TEENS}.get(w)
        return (n, 1) if n is not None else (0, 0)

    def whole(self, i, years=True):
        """A whole number that starts at word i: (as written, words used)."""
        w = self.word(i, True)
        if re.fullmatch(r"\$?\d+(?:[.,]\d+)*", w):
            return w, 1
        year, used = self.small(i, True)
        if years and used == 1 and 18 <= year <= 20:  # nineteen ninety nine, twenty oh five
            if self.word(i + 1) == "oh" and UNITS.get(self.word(i + 2)):
                return f"{year}0{UNITS[self.word(i + 2)]}", 3
            rest, more = self.small(i + 1)
            if rest >= 10 and self.word(i + 1 + more) not in UNIT | NUMBERS:
                return f"{year}{rest}", 1 + more
        total = at = 0
        while True:
            n, used = self.small(i + at, at == 0)
            if not used:
                break
            at += used
            if self.word(i + at) == "hundred" and 0 < n < 100:
                n, at = 100 * n, at + 1
                skip = self.word(i + at) == "and"
                rest, used = self.small(i + at + skip)
                if used:
                    n, at = n + rest, at + skip + used
            if self.word(i + at) != "thousand" or total or not n:
                total += n
                break
            total, at = 1000 * n, at + 1
            skip = self.word(i + at) == "and"
            if not self.small(i + at + skip)[1]:
                break
            at += skip
        return (f"{total:,}" if total >= 10000 else str(total), at) if at else ("", 0)

    def digits(self, i, first=False):
        """Digits said one by one: "one four one five nine"."""
        n = 0
        while self.word(i + n, first and n == 0) in DIGITS and (n or self.word(i, first) != "o"):
            n += 1
        if n > 1 and self.word(i + n) in ("hundred", "thousand"):
            n -= 1
        return "".join(DIGITS[self.words[i + k]] for k in range(n)), n

    def part(self, i):
        """What follows a point."""
        w = self.word(i)
        if re.fullmatch(r"\d+(?:\.\d+)*%?", w):
            return w, 1
        said, used = self.digits(i)
        if used:
            return said, used
        n, used = self.small(i)
        return (str(n), used) if used else ("", 0)

    def is_dot(self, i, first=False):
        w = self.word(i, first)
        if w == "dutt":  # how "dot" is sometimes heard; it is also a name
            return not self.text[self.found[i - 1].start()].isupper() if i else True
        return w in ("point", "dot")

    def chain(self, i, at):
        """.5.3: pairs of a point and a number, from word at."""
        said = ""
        while self.is_dot(at):
            more, used = self.part(at + 1)
            if not used:
                break
            said, at = said + "." + more, at + 1 + used
        return said, at


    def clock(self, i):
        """A time of day, "seven thirty": (7:30, words used)."""
        hour, before = HOUR.get(self.words[i]), self.word(i - 1, True) if self.joined(i) else ""
        if not hour or before in NUMBERS | PRICE or before[-1:].isdigit():
            return "", 0
        if self.word(i + 1) == "oh" and UNITS.get(self.word(i + 2)):
            minute, used = UNITS[self.word(i + 2)], 2
        else:
            minute, used = self.small(i + 1)
        after = self.word(i + 1 + used)
        if not used or used == 1 and minute < 10 or minute > 59 or after in NUMBERS or after in UNIT - {"and", "or"} - THEN \
                or self.is_dot(i + 1 + used):
            return "", 0
        sure = before in WHEN or after in THEN or i == 0 and i + 1 + used == len(self.words)
        return (f"{hour}:{minute:02}", 1 + used) if sure or minute in (15, 30, 45) else ("", 0)

    def counted(self, i):
        """Numbers after each other, from word i: [(first word, word after it, as written)]"""
        def items(years):
            found, at = [], i
            while at < len(self.words):
                said, used = self.whole(at, years)
                if not used:
                    break
                found.append((at, at + used, said))
                at += used
                if at < len(self.words):
                    gap = self.text[self.found[at - 1].end():self.found[at].start()]
                    if self.words[at] == "and" and len(found) > 1 and re.fullmatch(r",?\s+", gap) and self.joined(at + 1):
                        if self.word(at + 1) == "one" and self.word(at + 2):  # "2, 3, and one of them"
                            break
                        at += 1
                    elif not re.fullmatch(r"\s*,\s*|\s+|-", gap):
                        break
            return found
        found = items(True)
        # "eighteen nineteen twenty" is counting, not the year 1819
        close = any(self.joined(b[0]) for b in found[1:])
        return items(False) if close and len(items(False)) > 2 else found


def fix(text):
    t = _Text(text)
    out, end, i, count = [], 0, 0, len(t.words)

    def put(first, last, new):
        nonlocal end, i
        out.extend((text[end:t.found[first].start()], new))
        end, i = t.found[last - 1].end(), last

    while i < count:
        said, used = t.clock(i)
        if used:
            put(i, i + used, said)
            continue
        # A number, then points: one point five point three
        said, used = t.digits(i, True)
        if used < 2:
            said, used = t.whole(i)
        if used:
            rest, last = t.chain(i, i + used)
            if rest:
                put(i, last, said + rest)
                continue
        # Nothing before the point: dot fifty
        if t.is_dot(i, True) and not (i and t.joined(i) and t.words[i - 1] in NUMBERS):
            rest, last = t.chain(i, i) if t.joined(i) else ("", i)
            if not rest and not t.joined(i):  # the first word of a sentence
                more, n = t.part(i + 1)
                rest, last = t.chain(i, i + 1 + n) if n else ("", i)
                rest = "." + more + rest if n else ""
            after, before = t.word(last), t.word(i - 1, True) if t.joined(i) else ""
            fits = not after or after in UNIT
            if rest and (t.words[i] == "dot" or fits and (t.words[i] == "dutt" or not before or before in BEFORE)):
                put(i, last, rest)
                continue
        if used:
            row = t.counted(i)
            if len(row) > 2 or len(row) == 2 and i == 0 and row[-1][1] == count and not t.joined(row[1][0]):
                for first, last, new in row:
                    put(first, last, new)
                continue
            alone = i == 0 and used == count
            near = t.word(i - 1, True) if t.joined(i) else ""
            if t.found[i].group()[0].isalpha() and near not in NUMBERS and t.word(i + used) not in NUMBERS - {"million", "billion"} \
                    and (used > 1 and not (used == 2 and t.digits(i, True)[1] == 2) or alone or near == "version"
                         or t.words[i] in TEENS or t.words[i] in TENS or t.word(i + used) == "percent" or t.word(i + used) == "per" and t.word(i + used + 1) == "cent"):
                whole, n = t.whole(i)
                if n == used:
                    put(i, i + used, whole)
                    continue
            i += used
            continue
        i += 1
    text = "".join(out) + text[end:]
    # seven pm, seven o'clock; "one am" could be "I for one am"
    text = re.sub(rf"\b({'|'.join(HOUR)})(?= (?:[ap]\.m\b|pm\b|o['’]clock\b))", lambda m: str(HOUR[m[1].lower()]), text, flags=re.I)
    text = re.sub(rf"\b({'|'.join(w for w in HOUR if w != 'one')})(?= am\b)", lambda m: str(HOUR[m[1].lower()]), text, flags=re.I)
    # The model writes some times as 5.30
    text = re.sub(r"(?<![\d.$])(1[0-2]|[1-9])\.([0-5]\d)(?= ?[ap]\.?m\b)", r"\1:\2", text, flags=re.I)
    text = re.sub(r"(?<!priced )(?<!sold )(?<!set )\b(at|until|till|time is|time now is) (1[0-2]|[1-9])\.(00|15|30|45)(?!\d|\.\d|%| (?:percent|dollars|euros|pounds|rupees|million|billion)\b)",
                  r"\1 \2:\3", text, flags=re.I)
    text = re.sub(r"\b(?:a|one) hundred per ?cent\b", "100%", text, flags=re.I)
    text = re.sub(r"(?<=\d) per ?cent\b", "%", text)
    return re.sub(rf"\b(\w+) dot ({ENDINGS})\b(?! \w+ing\b)", r"\1.\2", text)
