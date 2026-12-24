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
    with wave.open(os.path.join(HERE, name + ".wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((sound * 32767).astype("<i2").tobytes())
    print(f"{name}: {sound.size / RATE:.2f}s")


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
