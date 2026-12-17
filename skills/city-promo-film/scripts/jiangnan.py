"""An original six-bar pentatonic study. Optional local orchestral one-shots."""

import os
import warnings
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

# Notes are (beat within bar, scale degree, duration in beats).
PHRASE = (
    ((0.18, 3, 1.27), (1.38, 4, 0.46), (1.79, 5, 1.43), (3.16, 4, 0.60)),
    ((0, 3, 0.96), (0.89, 2, 0.5), (1.32, 1, 0.78), (2, 2, 1.04), (2.96, 3, 0.79)),
    ((0, 4, 1.44), (1.37, 5, 0.35), (1.68, 6, 0.51), (2.1, 5, 1.5)),
    ((0, 3, 0.66), (0.55, 2, 0.51), (1, 1, 0.68), (1.56, 2, 0.54), (2, 3, 1.6)),
    (
        (0, 5, 1.01),
        (0.95, 6, 0.53),
        (1.4, 5, 0.65),
        (2, 4, 0.57),
        (2.48, 3, 0.61),
        (3, 2, 0.64),
        (3.55, 1, 0.51),
    ),
    ((0, 0, 2.93),),
)
ROOTS = (0, -2, -1, -3, -2, 0)
BANK = {
    "bow": ("ViolaEns_susvib_{}_v1_1.wav", {55: "G2", 59: "B2", 62: "D3", 65: "F3"}),
    "pluck": ("VlnEns_Pizz_{}_v2_rr1.wav", {62: "D3", 69: "A3", 72: "C4", 76: "E4"}),
    "bass": ("BKCtbss_Pizz_{}_v1_rr1.wav", {38: "D1", 42: "F#1", 45: "A1"}),
}


@lru_cache(maxsize=18)
def sample(path, kind):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", wavfile.WavFileWarning)
        rate, wav = wavfile.read(path)
    x = wav.astype(float)
    if x.ndim == 2:
        x = x.mean(axis=1)
    x = x[int(0.65 * rate) :] if kind == "bow" else x
    x = sosfilt(
        butter(
            2,
            (40, 3900 if kind == "bow" else 2100),
            fs=rate,
            btype="bandpass",
            output="sos",
        ),
        x,
    )
    return rate, x / max(1e-8, np.max(abs(x)))


def breath(t, f, rng, rate):
    # Common breath envelope for the overtones and filtered air, including
    # a short lip attack and a modest vibrato developing toward the sustain.
    life = np.sin(
        2 * np.pi * (4.87 * t + 0.07 * np.sin(7 * t)) + rng.uniform(-0.5, 0.5)
    )
    bend = 1 - 0.028 * np.exp(-t / 0.042) + 0.004 * life * np.minimum(1, t / 0.38)
    p = 2 * np.pi * f / rate * np.cumsum(bend)
    air = sosfilt(
        butter(2, (750, 5300), fs=rate, btype="bandpass", output="sos"),
        rng.normal(size=len(t)),
    )
    voice = (
        np.sin(p)
        + (0.29 + 0.065 * life) * np.sin(2 * p + 0.6)
        + 0.14 * np.sin(3 * p + 1.8)
        + 0.061 * np.sin(4 * p)
    )
    return voice * (0.94 + 0.055 * life) + air * (0.08 + 0.2 * np.exp(-t / 0.1))


def compose(track, options, rate, seed):
    rng = np.random.default_rng(seed)
    bpm = options.get("bpm", 93.75)
    beat = 60 / bpm
    root = options.get("root", 62)
    bank = os.environ.get("CITY_PROMO_SAMPLES")
    n = len(track)
    bars = max(1, round(n / rate / beat / 4))

    def play(at, degree, beats, kind, amp, pan):
        octave, i = divmod(degree, 5)
        midi = root + 12 * octave + (0, 2, 4, 7, 9)[i]
        freq = 440 * 2 ** ((midi - 69) / 12)
        start = round(at * beat * rate)
        length = min(round(beats * beat * rate), n - start)
        if length <= 0:
            return
        t = np.arange(length) / rate
        attack, release = {
            "flute": (0.063, 0.105),
            "bow": (0.19, 0.28),
            "pluck": (0.005, 0.096),
            "bass": (0.009, 0.13),
        }[kind]
        if kind == "flute":
            x = breath(t, freq, rng, rate)
        elif bank:
            pattern, pitches = BANK[kind]
            pitch = min(pitches, key=lambda v: abs(v - midi))
            sr, data = sample(Path(bank) / pattern.format(pitches[pitch]), kind)
            x = np.interp(
                t * sr * 2 ** ((midi - pitch) / 12), np.arange(len(data)), data, right=0
            )
            x *= min(3, 0.25 / max(0.01, np.std(x[: rate // 3])))
        else:
            phase = 2 * np.pi * freq * t
            if kind == "bow":
                phase += 0.3 * np.sin(31 * t)
                x = sum(np.sin(j * phase) / j**1.3 for j in range(1, 8)) * 0.37
            else:
                x = (
                    (
                        np.sin(phase)
                        + 0.38 * np.sin(2 * phase) * np.exp(-6 * t)
                        + 0.21 * np.sin(3 * phase)
                    )
                    * np.exp(-4.4 * t)
                    * 0.65
                )
        env = np.minimum(1, np.minimum(t / attack, (length / rate - t) / release))
        sound = x * amp * (0.5 - 0.5 * np.cos(np.pi * env))
        track[start : start + length] += sound[:, None] * np.sqrt(
            [(1 - pan) * 0.5, (1 + pan) * 0.5]
        )

    for b in range(bars):
        pos = b * 4
        last = b == bars - 1
        bar = 5 if last else b % 5
        base = ROOTS[bar]
        play(pos, base - 10, 2.68, "bass", 0.25, 0)
        play(pos, base, 4.2, "bow", 0.116, -0.34)
        play(pos + 0.07, base - 2, 3.94, "bow", 0.078, 0.39)
        for j, (at, degree, length) in enumerate(PHRASE[bar]):
            play(pos + at, degree, length, "flute", 0.145 if j == 0 else 0.124, 0.12)
        for dt, step in (
            [(0, 0), (0.09, 3), (0.19, 5)]
            if last
            else [(0, 0), (1.51, 3), (2, 2), (3.49 if b % 2 else 3, 3)]
        ):
            play(
                pos + dt, base + step, 1.38, "pluck", 0.159 if dt == 0 else 0.095, -0.42
            )
    # Very short room, decorrelated sides, no discrete sync chimes.
    t = np.arange(round(0.94 * rate)) / rate
    for ch in (0, 1):
        ir = rng.normal(size=len(t)) * np.exp(-6 * t) * (t > 0.015)
        ir /= np.linalg.norm(ir)
        track[:, ch] += 0.23 * fftconvolve(track[:, ch], ir)[:n]
    tail = min(n, round(rate * 0.78))
    track[-tail:] *= np.cos(np.linspace(0, np.pi / 2, tail))[:, None] ** 2
    track *= options.get("gain", 1) * 1.25
