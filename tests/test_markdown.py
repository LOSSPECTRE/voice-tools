"""Markdown view: streaming word by word must end up exactly like rendering the whole text at once."""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dictate as d
from dictate import Gtk
view = Gtk.TextView(); md = d.MarkdownView(view)
def plain(): b = md.buf; return b.get_text(b.get_start_iter(), b.get_end_iter(), True)
samples = [
 "Paris is the capital of **France**.",
 "\n\nLeading blank lines\n\nand trailing ones\n\n\n",
 "**Bold** and *italic* and `code` and [a link](https://x.y).\n\n- one\n- two\n  - nested\n\n1. first\n2. second\n\n> quoted\n\n```python\nprint('hi')\n\nx = 1\n```\nafter code",
 "Unclosed **bold that never ends and `code too",
 "Crossing **bold *and** italic* tags <b>raw html</b> & ampersands",
 "### Heading\ntext\n---\nmore",
]
ok = True
for s in samples:
    md.reset(); md.set_text(s, final=True); whole = plain()
    for trial in range(5):
        md.reset()
        i = 0
        while i < len(s):
            i = min(len(s), i + random.randint(1, 6))
            md.set_text(s[:i])
        md.set_text(s, final=True)
        if plain() != whole:
            ok = False; print("MISMATCH for", repr(s[:40]), "\n  stream:", repr(plain()), "\n  whole: ", repr(whole))
            break
    print(("ok  " if plain() == whole else "BAD ") + repr(whole[:70]))
# going backwards (should start over, not duplicate)
md.reset(); md.set_text("a\nb\nc\nd"); md.set_text("a\nb"); md.set_text("a\nb\nc\nd", final=True)
print("restart:", "ok" if plain() == "a\nb\nc\nd" else repr(plain()))
print("plain copy:", repr(d.md_to_plain("## Title\n- **one** `x`\n```\ncode\n```")))
sys.exit(0 if ok else 1)
