"""Spoken numbers must come out as numbers, and ordinary sentences unchanged."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numerals  # noqa: E402

RIGHT = """one point five point three = 1.5.3|One point five point three. = 1.5.3.|Version one point five point three is out. = Version 1.5.3 is out.
Version one dot five dot three is out. = Version 1.5.3 is out.|version 1 point 5 point 3 = version 1.5.3|1.5 point 3 = 1.5.3|Version one. = Version 1.
dot fifty = .50|Dot fifty. = .50.|point fifty = .50|Point five. = .5.|It costs point fifty. = It costs .50.|It costs Dutt fifty dollars. = It costs .50 dollars.
It costs dot 50. = It costs .50.|Set it to point seven five. = Set it to .75.|It grew by point five percent. = It grew by .5%.
Set it to zero point five. = Set it to 0.5.|Pi is three point one four one five nine. = Pi is 3.14159.|Python three point twelve is new. = Python 3.12 is new.
Update to one point ten point zero. = Update to 1.10.0.|It is one point oh. = It is 1.0.|two point five percent = 2.5%|minus three point two = minus 3.2
one nine two dot one six eight dot one dot one = 192.168.1.1|It is one point five million. = It is 1.5 million.|One hundred point five = 100.5
twenty-five point five = 25.5|Twenty five apples. = 25 apples.|I have one hundred and twenty three. = I have 123.|two thousand five hundred = 2500
five hundred thousand = 500,000|He was born in nineteen ninety nine. = He was born in 1999.|Twenty twenty six is next year. = 2026 is next year.
Fifty. = 50.|Five = 5|Open google dot com please. = Open google.com please.|Use ninety nine point nine percent. = Use 99.9%.|The time now is seven thirty. = The time now is 7:30.|Seven thirty. = 7:30.|seven thirty = 7:30|Call me at five thirty. = Call me at 5:30.
Call me at 5.30. = Call me at 5:30.|It is ten forty five pm. = It is 10:45 pm.|Meet me at nine oh five. = Meet me at 9:05.|The bus leaves at six twenty. = The bus leaves at 6:20.
Seven thirty a.m. works. = 7:30 a.m. works.|between seven thirty and eight fifteen = between 7:30 and 8:15|Dinner is at seven p.m. = Dinner is at 7 p.m.|seven pm = 7 pm|Seven o'clock. = 7 o'clock.
Wake me at 7.30 a.m. = Wake me at 7:30 a.m.|Twelve thirty tomorrow. = 12:30 tomorrow.|One, two, three. = 1, 2, 3.|one two three = 1 2 3|One two three, go. = 1 2 3, go.|One, two. = 1, 2.
Fifty percent. = 50%.|fifty percent = 50%|Five percent of them. = 5% of them.|It is fifty per cent done. = It is 50% done.|A hundred percent. = 100%.|One hundred percent sure. = 100% sure.
Ten, twenty, thirty. = 10, 20, 30.|eighteen nineteen twenty twenty one = 18 19 20 21|One, two, three, four, five, six, seven, eight, nine, ten. = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10.
Press one, two and three. = Press 1, 2 and 3.|I need fifty chairs. = I need 50 chairs.|Ten out of ten. = 10 out of 10.|1, 2, three = 1, 2, 3|It takes twenty minutes. = It takes 20 minutes.
From one point two to one point three. = From 1.2 to 1.3."""
SAME = """That is a good point five people made.|One point I want to make is this.|At this point two people left.|We need two or three more.|Version 1.5.3 is out.
One of them is the one I want.|I for one am happy.|It costs 730 dollars.|2 or 3 dollars.|A million thanks.|50 Australian dollars.|$730 is a lot.|It costs seven thirty.|The price is 7.30.|It is at 5.30%.|Meet at 7:30.|Five or six people.|What is the point?|There is one point, five people agree.|The dot is red.|Connect the dots.
It costs $123.50.|I have 25 apples and 3 pears.|Sanjay Dutt five times.|A hundred people came.|One, two, buckle my shoe.|One person per room.|There is one per line.|Buy 3, 4, and one of those.|To the point.|It costs 0.50.
You have a point.|Point taken.|The decimal point is missing.|One or two.|He has a point two people missed.|Nobody else is here.|From point A to point B.|Go to 192.168.1.1.|It starts at the last dot in the name."""

failed = 0
for line in RIGHT.replace("\n", "|").split("|"):
    said, wanted = line.split(" = ")
    got = numerals.fix(said)
    failed += got != wanted
    print("ok  " if got == wanted else "BAD ", said, "->", got, "" if got == wanted else f"(wanted {wanted})")
for line in SAME.replace("\n", "|").split("|"):
    got = numerals.fix(line)
    failed += got != line
    print("ok  " if got == line else "BAD ", "unchanged:", line, "" if got == line else f"-> {got}")
for odd in ("", " ", ".", "dot", "point", "one point", "point point five", "five point point three", "٣ point ٥"):
    numerals.fix(odd)
t = time.time()
numerals.fix("It is one point five and we need two or three more of them at this point. " * 60)
took = time.time() - t
failed += took > 0.3
print("ok  " if took <= 0.3 else "BAD ", f"a long dictation takes {1000 * took:.0f} ms")
sys.exit(bool(failed))
