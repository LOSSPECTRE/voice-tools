"""The sword's sound plays while the microphone records: it must never be taken for speech.
Tries it at many volumes, as it is and as a small laptop speaker would play it. Makes no noise.

    venv/bin/python tests/test_sword_sound.py [THEME ...]
"""
import os
import sys
import wave
import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPTIONS = VadOptions(min_silence_duration_ms=500, speech_pad_ms=300, max_speech_duration_s=20)  # as in dictate.py


def heard(sound, level, seed):
    audio = np.random.default_rng(seed).standard_normal(40000) * 0.0015
    start = (0, 1600, 3200, 4800)[seed % 4]
    audio[start:start + sound.size] += sound / np.abs(sound).max() * level
    audio -= audio.mean()
    peak = np.abs(audio).max()
    if peak < 0.5:  # Transcriber.transcribe makes quiet recordings louder
        audio *= min(10, 0.5 / peak)
    return bool(get_speech_timestamps(audio.astype(np.float32), OPTIONS))


def taken(sound, rate, seeds=range(8), levels=(0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 0.9)):
    """How often it is taken for speech, and how often it was tried."""
    spectrum, freq = np.fft.rfft(sound), np.fft.rfftfreq(sound.size, 1 / rate) + 1e-9
    size = sound.size * 16000 // rate
    plain, small = (np.fft.irfft(x[:size // 2 + 1], size) for x in (spectrum, spectrum / (1 + (200 / freq) ** 4)))
    results = [heard(x, level, seed) for x in (plain, small) for seed in seeds for level in levels]
    return sum(results), len(results)


if __name__ == "__main__":
    folder, bad = os.path.join(HERE, "assets", "sounds"), 0
    everyone = ["classic"] + sorted(d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d)))
    for theme in sys.argv[1:] or everyone:
        with wave.open(os.path.join(folder, "" if theme == "classic" else theme, "sword-join.wav")) as f:
            found, tried = taken(np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768, f.getframerate())
        bad += found
        print(f"{theme}: taken for speech {found} of {tried}")
    sys.exit(1 if bad else 0)
