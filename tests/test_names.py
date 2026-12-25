"""Names that speech recognition spells by ear must come out right, and ordinary sentences unchanged."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import names  # noqa: E402

RIGHT = [  # what Parakeet wrote -> what was said
    ("Show me a picture of Shah Ruk Khan.", "Show me a picture of Shah Rukh Khan."),
    ("Who is Shah Rook Khan?", "Who is Shah Rukh Khan?"),
    ("Who is Sharukh Khan?", "Who is Shah Rukh Khan?"),
    ("Who is Shahrukh Khan?", "Who is Shah Rukh Khan?"),
    ("Show me Sharuk Khan's house.", "Show me Shah Rukh Khan's house."),
    ("Show me Sharo Khan.", "Show me Shah Rukh Khan."),
    ("Who is Varat Kohli?", "Who is Virat Kohli?"),
    ("A picture of Cristoano Ronaldo.", "A picture of Cristiano Ronaldo."),
    ("Show me Kilian Mbappe", "Show me Kylian Mbappe"),
    ("Who is DP Kapatu Koone?", "Who is Deepika Padukone?"),
    ("Tell me about Narendromodi.", "Tell me about Narendra Modi."),
    ("Show me a picture of iShow speed.", "Show me a picture of IShowSpeed."),
    ("Tell me about Amitabuchan.", "Tell me about Amitabh Bachchan."),
    ("Who is Ashwari or I?", "Who is Aishwarya Rai?"),
    ("Is Sundar Pitchai at Google, or Satya Nadela?", "Is Sundar Pichai at Google, or Satya Nadella?"),
]
SAME = """I shook the can and it opened.|The car is parked behind the rock.|Are you sure you can come?|I'm sure Rook can move.
Who is Sharon Khan?|The weekend was nice.|He is a mister.|Tell him she's in ping pong.|Virat, Kohli and others.|We need a shaker and an arranger.
The White House is in Washington.|I saw John Smith and Mary Jones at the Red Lion.|Send it to me by Friday, please.|My cat is called Shah.
Can you go to the shop and buy some milk?|It costs $4.50, or 3 for $10.|Ask Amir about the invoice.|Dear Sarah, thank you for the e-mail."""
OWN = [("Send it to loss spectre at Kaisen.", "Send it to Losspectre at Kaizen."), ("Meet at the high zen office.", "Meet at the Kaizen office."),
       ("I am in a rush today.", "I am in a rush today."), ("Tell Anya hello.", "Tell Anja hello.")]

failed = 0


def check(ok, what):
    global failed
    failed += not ok
    print("ok  " if ok else "BAD ", what)


known = names.Names({})
for wrong, right in RIGHT:
    got = known.fix(wrong)
    check(got == right, f"{wrong} -> {got}")
for line in SAME.replace("\n", "|").split("|"):
    got = known.fix(line)
    check(got == line, f"stays: {line}" + ("" if got == line else f"  became {got}"))
own = names.Names({"names": ["Losspectre", "Kaizen = high zen", "Anja = anya", "", 5]})
for wrong, right in OWN:
    got = own.fix(wrong)
    check(got == right, f"own: {wrong} -> {got}")
check(names.Names({"known_names": False}).fix("Shah Ruk Khan") == "Shah Ruk Khan", "off: nothing changes")
check(all(known.fix(n) == n for n, _, _ in names.famous()), "every name in the list stays itself")
long = "Yesterday Varat Kohli told us about the unusual zorblat machine that nobody could operate. " * 12
t = time.time()
known.fix(long)
check(time.time() - t < 1.5, f"a long dictation ({len(long.split())} words) takes {time.time() - t:.2f} s")
sys.exit(failed > 0)
