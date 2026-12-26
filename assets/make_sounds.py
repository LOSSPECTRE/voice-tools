"""Make the sound effects (only needed to change them):

    venv/bin/python assets/make_sounds.py

Everything is computed here, so there is nothing to download or license. In the two "join"
sounds the halves meet JOIN seconds after the start, like in the animation in dictate.py.
"""
import os
import wave
import numpy as np

RATE = 48000
JOIN = 0.5
LEAD = 0.05  # playing starts a moment late, so the blow comes a little earlier in the file
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")
rng = np.random.default_rng(7)


def times(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def whoosh(seconds, low, high):
    """Air being cut: noise whose pitch slides from low to high."""
    n = int(seconds * RATE)
    size, hop = 2048, 512
    noise, out = rng.standard_normal(n + size), np.zeros(n + size)
    freq, window = np.fft.rfftfreq(size, 1 / RATE) + 1, np.hanning(size)
    for start in range(0, n, hop):
        centre = low * (high / low) ** (start / n)
        band = np.exp(-(np.log2(freq / centre) / 0.55) ** 2)
        out[start:start + size] += np.fft.irfft(np.fft.rfft(noise[start:start + size] * window) * band)
    return out[:n] / np.abs(out[:n]).max()


def dull(sound, cutoff):
    """Take away everything much higher than cutoff (Hz)."""
    freq = np.fft.rfftfreq(sound.size, 1 / RATE)
    return np.fft.irfft(np.fft.rfft(sound) / (1 + (freq / cutoff) ** 4), sound.size)


def boof(seconds, high, low, decay, drive=2.5, drop=0.045, cutoff=900, air=(0.7, 420, 0.45)):
    """A heavy, soft blow. Overdriving it adds overtones, so small speakers can play it too.
    air: level, highest pitch and length (compared with decay) of the puff of air in it."""
    t = times(seconds)
    pitch = low + (high - low) * np.exp(-t / drop)
    body = dull(np.tanh(drive * np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t / decay)), cutoff)
    puff = dull(rng.standard_normal(t.size), air[1]) * np.exp(-t / (decay * air[2]))
    out = body / np.abs(body).max() + air[0] * puff / np.abs(puff).max()
    return out * np.minimum(1, t / 0.003)


def dread(seconds, note, swell):
    """A dark rumble: low notes that rub against each other, trembling slowly."""
    t = times(seconds)
    out = sum(np.tanh(3 * np.sin(2 * np.pi * note * ratio * t + i)) for i, ratio in enumerate((1, 1.059, 1.5, 2.12)))
    out = dull(out, 380) * (0.75 + 0.25 * np.sin(2 * np.pi * 5.5 * t))
    out *= np.minimum(1, t / swell) * np.exp(-np.maximum(0, t - swell) / (seconds / 4))
    return out / np.abs(out).max()


def mix(seconds, *parts):
    out = np.zeros(int(seconds * RATE))
    for at, level, sound in parts:
        start = int(at * RATE)
        piece = sound[:out.size - start]
        out[start:start + piece.size] += level * piece
    return out


def room(sound, seconds, wet):
    """A little echo, as in a stone hall."""
    t = times(seconds)
    tail = rng.standard_normal(t.size) * np.exp(-t / (seconds / 5))
    size = sound.size + tail.size
    echo = np.fft.irfft(np.fft.rfft(sound, size) * np.fft.rfft(tail, size), size)[:sound.size]
    return sound + wet * echo * np.abs(sound).max() / np.abs(echo).max()


def for_small_speakers(sound):
    """Laptop speakers can't play the deepest bass: less of that, more of the warmth above it."""
    freq = np.fft.rfftfreq(sound.size, 1 / RATE) + 1e-9
    gain = 0.12 + 0.88 / (1 + (150 / freq) ** 4) + 0.9 * np.exp(-(np.log2(freq / 260) / 0.7) ** 2)
    return np.fft.irfft(np.fft.rfft(sound) * gain, sound.size)


def save(name, sound, peak):
    sound = for_small_speakers(sound)
    fade = int(0.03 * RATE)
    sound[-fade:] *= np.linspace(1, 0, fade)
    sound = sound / np.abs(sound).max() * peak
    path = os.path.join(HERE, name + ".wav")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((sound * 32767).astype("<i2").tobytes())
    print(f"{name}: {sound.size / RATE:.2f}s")


# ----- the other themes, each in its own folder

def crackle(seconds, count, high):
    """Wood in a fire: short dry snaps, fewer and fewer."""
    out = np.zeros(int(seconds * RATE))
    for at in np.sort(rng.random(count) ** 1.7) * (seconds - 0.03):
        snap = rng.standard_normal(int(0.012 * RATE)) * np.exp(-times(0.012) / rng.uniform(0.0008, 0.003))
        start = int(at * RATE)
        out[start:start + snap.size] += rng.uniform(0.2, 1) * snap
    out = dull(out, high)
    return out / np.abs(out).max()


def bubbles(seconds, count, low, high):
    """Each one is a tiny tone that jumps up as it closes."""
    out = np.zeros(int(seconds * RATE))
    for at in np.sort(rng.random(count) ** 1.4) * (seconds - 0.09):
        long = rng.uniform(0.03, 0.08)
        t, note = times(long), rng.uniform(low, high)
        drop = np.sin(2 * np.pi * np.cumsum(note * (1 + 0.8 * t / long)) / RATE) * np.exp(-t * 3.5 / long)
        start = int(at * RATE)
        out[start:start + t.size] += rng.uniform(0.3, 1) * drop * np.minimum(1, t / 0.002)
    return out / np.abs(out).max()


def glass(seconds, note, decay):
    """Ice that rings: tones that don't fit together, the high ones gone first."""
    t = times(seconds)
    out = sum(np.sin(2 * np.pi * note * k * t + k) * np.exp(-t * (0.6 + 0.4 * k) / decay) / k ** 0.6
              for k in (1, 1.483, 2.093, 2.741, 3.517))
    return out * np.minimum(1, t / 0.002) / np.abs(out).max()


def shatter(seconds, count, low, high):
    """Splinters of ice: tiny high pings, too short and too high to be a voice."""
    out = np.zeros(int(seconds * RATE))
    for at in np.sort(rng.random(count) ** 1.8) * (seconds - 0.09):
        t = times(0.08)
        ping = np.sin(2 * np.pi * rng.uniform(low, high) * t) * np.exp(-t / rng.uniform(0.006, 0.022))
        start = int(at * RATE)
        out[start:start + t.size] += rng.uniform(0.2, 1) * ping * np.minimum(1, t / 0.001)
    return out / np.abs(out).max()


def bowl(seconds, note, decay):
    """A bronze bowl that is struck softly: each tone beats slowly against its twin."""
    t = times(seconds)
    out = sum(a * np.sin(2 * np.pi * note * k * f * t) * np.exp(-t * k ** 0.7 / decay)
              for k, a in ((1, 1), (2.71, 0.5), (5.15, 0.22)) for f in (1, 1.006))
    return out * np.minimum(1, t / 0.006) / np.abs(out).max()


def pluck(seconds, note, bright=0.5):
    """A plucked string (Karplus and Strong): noise that goes round and is smoothed each time."""
    n = max(2, round(RATE / note))
    turn, out = rng.uniform(-1, 1, n), []
    for _ in range(int(seconds * RATE) // n + 1):
        out.append(turn)
        turn = 0.996 * (bright * turn + (1 - bright) * np.roll(turn, 1))
    out = np.concatenate(out)[:int(seconds * RATE)]
    return out / np.abs(out).max()


def song(seconds, notes):
    """A whale calls: one long gliding tone. notes: its pitch from start to end."""
    t = times(seconds)
    pitch = np.interp(t, np.linspace(0, seconds, len(notes)), notes) * (1 + 0.012 * np.sin(2 * np.pi * 5 * t))
    turn = 2 * np.pi * np.cumsum(pitch) / RATE
    return (np.sin(turn) + 0.35 * np.sin(2 * turn) + 0.12 * np.sin(3 * turn)) * np.sin(np.pi * t / seconds) ** 1.3 / 1.4


def blow_of(q, size=1.0):
    return boof(0.5 * size, q["high"], q["low"], q["decay"] * size, q["drive"], q["drop"], q["cut"],
                (q["air"], q["puff"], q["long"]))


def theme_sound(theme, q, size=1.0, seconds=1.0):
    """The blow of a theme. q: numbers that are safe for the microphone. size: 1 for the sword, more for the box."""
    global rng
    rng = np.random.default_rng(11)
    hit = JOIN - LEAD
    grow = (times(hit) / hit) ** 3
    parts = [(hit, 1.0, blow_of(q, size))]
    if theme == "purple":  # something is pulled in from far away, and hums after the blow
        parts += [(0, q["pull"], dread(hit, 62, hit) * grow), (hit, q["extra"], dread(seconds - hit, 49 * q["note"], 0.05))]
    elif theme == "teal":  # a thud under water
        parts += [(0, q["pull"], dull(whoosh(hit, 500, 160), 500) * grow),
                  (hit + 0.04, q["extra"], bubbles(seconds - hit - 0.05, int(9 * size), 330 * q["note"], 800 * q["note"]))]
        if size > 1:  # the microphone is off when the box joins
            parts += [(hit + 0.12, 0.34, song(seconds - hit - 0.15, (170, 300, 350, 260, 190)))]
    elif theme == "ember":  # fire bursts out
        roar = dull(rng.standard_normal(int((seconds - hit) * RATE)), 700 * q["note"])
        roar *= np.exp(-times(seconds - hit) / (0.13 * size))[:roar.size]
        parts += [(0, q["pull"], dull(whoosh(hit, 200, 900), 900) * grow), (hit, 0.8, roar / np.abs(roar).max()),
                  (hit + 0.03, q["extra"], crackle(seconds - hit - 0.05, int(22 * size), 5000))]
    elif theme == "yinyang":  # one breath rises, one falls; they meet in a drum
        parts += [(0, q["pull"], dull(whoosh(hit, 150, 520), 700) * grow), (0, q["pull"], dull(whoosh(hit, 1700, 520), 1900) * grow),
                  (hit + 0.15 * size, q["extra"], blow_of({**q, "high": q["high"] * q["note"]}, 0.7 * size))]
        if size > 1:  # the microphone is off when the box joins
            parts += [(hit, 0.30, bowl(seconds - hit, 174, 0.75))]
    elif theme == "samurai":  # war drums: don, doko
        parts += [(0, q["pull"], dull(whoosh(hit, 900, 250), 1000) * grow), (hit, 0.5 * q["extra"], crackle(0.06, 3, 2600)),
                  (hit + 0.19 * size, q["extra"], blow_of({**q, "high": q["high"] * q["note"]}, 0.6 * size))]
        if size > 1:
            parts += [(hit + 0.27 * size, 0.6 * q["extra"], blow_of(q, 0.6 * size))]
            parts += [(hit + at, level, pluck(1.2, note, 0.6)) for at, level, note in ((0.62, 0.30, 293.7), (0.76, 0.26, 311.1), (0.92, 0.30, 440))]
    elif theme == "kaizen":  # a punch, on the way up
        parts += [(0, q["pull"], dull(whoosh(hit, 180, 1500), 1600) * grow),
                  (hit + 0.02, q["extra"], dull(whoosh(0.22, 500, 2400 * q["note"]), 3000) * np.exp(-times(0.22) / 0.08))]
        if size > 1:
            parts += [(hit + 0.10 + 0.085 * i, 0.17, bowl(1.1, note, 0.42)) for i, note in enumerate((392, 494, 587, 784))]
    else:  # frost: cold air, and ice that breaks
        parts += [(0, q["pull"], dull(whoosh(hit, 1500, 5000), 6000) * grow),
                  (hit, q["extra"], shatter(seconds - hit - 0.05, int(26 * size), 2800 * q["note"], 6500 * q["note"]))]
        if size > 1:  # the microphone is off when the box joins, so there it may ring
            parts += [(hit, 0.16, glass(seconds - hit, 1500, 0.2 * size))]
    return room(mix(seconds, *parts), 0.23 * size, q["wet"])


# Found by trying many: tests/test_sword_sound.py must pass for each
SAFE = {
    "purple": dict(high=371.9356, low=53.014, decay=0.0947, drive=2.3393, drop=0.0214, cut=460.4253,
                   air=0.8954, puff=452.0106, long=0.4832, pull=0.0563, extra=0.215, note=1.5579, wet=0.1885),
    "teal": dict(high=249.4987, low=43.5542, decay=0.1229, drive=2.9785, drop=0.0187, cut=503.47,
                   air=0.9925, puff=747.6004, long=0.3316, pull=0.1176, extra=0.296, note=0.9297, wet=0.1247),
    "ember": dict(high=235, low=55.5, decay=0.122, drive=2.95, drop=0.029, cut=530,
                   air=1.05, puff=605, long=0.43, pull=0.1, extra=0.365, note=1, wet=0.15),
    "frost": dict(high=366.4759, low=45.1081, decay=0.1266, drive=2.3161, drop=0.0319, cut=767.1105,
                   air=0.7575, puff=595.5762, long=0.3617, pull=0.0655, extra=0.227, note=1.0049, wet=0.1977),
    "yinyang": dict(high=219.1459, low=53.6269, decay=0.1134, drive=3.2148, drop=0.0268, cut=409.027,
                    air=0.9725, puff=643.7241, long=0.4303, pull=0.1092, extra=0.3435, note=0.8303, wet=0.151),
    "samurai": dict(high=254.533, low=62.833, decay=0.129, drive=2.7858, drop=0.0223, cut=418.1819,
                    air=0.9346, puff=525.0393, long=0.3534, pull=0.1, extra=0.5468, note=0.9961, wet=0.1693),
    "kaizen": dict(high=278.5826, low=62.1144, decay=0.116, drive=2.5368, drop=0.0208, cut=603.1718,
                   air=1.0282, puff=668.1176, long=0.3806, pull=0.0807, extra=0.366, note=0.8386, wet=0.118),
}


def make_theme(theme):
    q = SAFE[theme]
    save(f"{theme}/sword-join", theme_sound(theme, q), 0.97)
    tail = {"purple": lambda: dread(0.5, 58, 0.03), "teal": lambda: 0.8 * bubbles(0.5, 7, 260, 560),
            "samurai": lambda: 0.8 * pluck(0.5, 293.7), "kaizen": lambda: 0.6 * bowl(0.5, 392, 0.15),
            "ember": lambda: crackle(0.5, 14, 4000), "frost": lambda: glass(0.5, 1900, 0.12),
            "yinyang": lambda: 0.7 * bowl(0.5, 220, 0.2)}[theme]()
    breath = dull(whoosh(0.4, *((1800, 5000) if theme == "frost" else (700, 150))), 5000 if theme == "frost" else 900)
    breath *= np.exp(-times(0.4) / 0.12) * np.minimum(1, times(0.4) / 0.02)
    save(f"{theme}/sword-part", room(mix(0.65, (0, 0.8, boof(0.35, 140, 50, 0.08)), (0.02, 0.4, tail),
                                         (0.02, 0.35, breath)), 0.35, 0.2), 0.8)
    big = {**q, "extra": q["extra"] * 1.5, "wet": 0.3, "pull": q["pull"] * 2}
    save(f"{theme}/box-join", mix(2.2, (0, 1, theme_sound(theme, big, 1.9, 2.2)),
                                  (JOIN - LEAD + 0.03, 0.12, dread(1.5, 73, 0.25))), 0.97)


def make_calm():
    """For the calm themes, which share them: two soft taps, and a small chime for the answer."""
    def tap(note, length, level=1.0):
        t = times(length)
        return level * np.sin(2 * np.pi * note * t) * np.minimum(1, t / 0.008) * np.exp(-t / (length / 6))
    os.makedirs(os.path.join(HERE, "calm"), exist_ok=True)
    t = times(0.25)  # found by trying many, as longer and lower ones are taken for speech
    tock = np.sin(2 * np.pi * np.cumsum(996 * (1 + 0.632 * np.exp(-t / 0.015))) / RATE) * np.exp(-t / 0.0121) * np.minimum(1, t / 0.003)
    save("calm/sword-join", mix(0.4, (0.02, 1, tock)), 0.4)
    save("calm/sword-part", mix(0.4, (0.02, 1, tap(220, 0.3)), (0.02, 0.35, tap(440, 0.2))), 0.32)
    save("calm/box-join", room(mix(1.3, (0.02, 1, tap(523, 1)), (0.13, 0.8, tap(784, 1.1))), 0.3, 0.12), 0.4)


if __name__ == "__main__":
    os.makedirs(HERE, exist_ok=True)
    hit = JOIN - LEAD
    # The microphone is already listening when this one plays. Most sounds like it are taken for
    # speech ("One"), so these numbers were searched for: tests/test_sword_sound.py must still pass.
    pull = dull(whoosh(hit, 140, 1300), 1200) * (times(hit) / hit) ** 3  # air sucked in before the blow
    blow = boof(0.5, 235, 55.5, 0.122, 2.95, 0.029, 530, (1.05, 605, 0.43))
    save("sword-join", room(mix(1.0, (0, 0.08, pull), (hit, 1.0, blow)), 0.23, 0.19), 0.97)
    out_breath = dull(whoosh(0.4, 700, 150), 900) * np.exp(-times(0.4) / 0.12) * np.minimum(1, times(0.4) / 0.02)
    save("sword-part", room(mix(0.6, (0, 0.8, boof(0.35, 140, 50, 0.08)), (0.02, 0.35, out_breath)), 0.35, 0.2), 0.8)
    save("box-join", room(mix(2.2, (0, 0.35, pull), (hit, 1.0, boof(0.9, 230, 56, 0.22, 4)),
                              (hit + 0.17, 0.22, boof(0.6, 150, 50, 0.14)),
                              (hit + 0.03, 0.20, dread(1.6, 73, 0.25))), 1.0, 0.3), 0.97)
    for theme in SAFE:
        make_theme(theme)
    make_calm()
