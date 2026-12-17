"""Synthesize a city theme and frame-locked foley with optional local samples."""

import hashlib
import math

import numpy as np
from scipy.signal import butter, sosfilt

RATE = 48_000
_LENGTHS = {
    "drop": 0.48,
    "water": 1.6,
    "bell": 1.9,
    "wind": 1.4,
    "sizzle": 1.05,
    "crack": 0.25,
    "needle": 0.68,
    "chime": 1.45,
}
SOUNDS = frozenset(_LENGTHS)
_MODES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "pentatonic": (0, 2, 4, 7, 9),
}
_STYLES = {
    # Scale, lead instrument, bass pattern in scale degrees, beats between notes
    "jiangnan": ("pentatonic", "reed", (0, 3, 4, 1), 1),
    "jazz": ("major", "piano", (0, 5, 1, 4), 1),
    "silk": ("pentatonic", "pluck", (0, 3, 4, 1), 1),
    "ambient": ("minor", "glass", (0, 5, 2, 3), 2),
}


def _number(x, lo, hi, label, integer=False):
    types = (int,) if integer else (float, int)
    if type(x) not in types or not lo <= x <= hi:
        raise ValueError(
            f"{label} 必须是 {lo} 到 {hi} 的{'整数' if integer else '数字'}"
        )


def _choice(name, choices, label):
    if not isinstance(name, str) or name not in choices:
        raise ValueError(f"{label} 应选自 {', '.join(sorted(choices))}")


def validate_audio(config):
    """Check project timing, music options, and shot-relative cue frames."""
    if type(config) is not dict or type(config.get("music", {})) is not dict:
        raise ValueError("工程和 music 必须是对象")
    _number(config.get("fps"), 1, RATE, "fps")
    music = config.get("music", {})
    _choice(music.get("style", "jazz"), _STYLES, "music.style")
    _choice(music.get("mode", "major"), _MODES, "music.mode")
    _choice(
        music.get("instrument", "piano"),
        ("piano", "pluck", "glass", "reed"),
        "music.instrument",
    )
    _number(music.get("bpm", 96), 40, 220, "music.bpm")
    _number(music.get("gain", 1), 0, 2, "music.gain")
    _number(music.get("root", 60), 48, 66, "music.root", True)
    motif = music.get("motif", [0])
    if not isinstance(motif, list) or not motif:
        raise ValueError("music.motif 应为非空数组")
    for degree in motif:
        _number(degree, 0, 9, "music.motif", True)
    shots = config.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("至少需要一个镜头")
    for index, shot in enumerate(shots, 1):
        if type(shot) is not dict or type(shot.get("sounds", [])) is not list:
            raise ValueError(f"第 {index} 镜的 sounds 应为数组")
        if type(shot.get("frames")) is not int or shot["frames"] < 1:
            raise ValueError(f"第 {index} 镜帧数应为正整数")
        for event in shot.get("sounds", []):
            if type(event) is not dict:
                raise ValueError("每个声音事件应为对象")
            _choice(event.get("type"), SOUNDS, "sounds.type")
            _number(
                event.get("frame", 0),
                0,
                shot["frames"] - 1,
                f"第 {index} 镜 sounds.frame",
                True,
            )
            _number(event.get("gain", 1), 0, 2, "sounds.gain")
            _number(event.get("pan", 0), -1, 1, "sounds.pan")
            _number(event.get("duck", 0), 0, 1, "sounds.duck")
            _number(event.get("duration", 1), 0.01, 30, "sounds.duration")


def _seed(*parts):
    text = repr(parts).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(text, digest_size=8).digest(), "big")


def _place(track, start, wave, gain, pan):
    n = min(len(track) - start, len(wave))
    if n > 0:
        angle = (1 + pan) * math.pi / 4
        track[start : start + n, 0] += wave[:n] * (gain * math.cos(angle))
        track[start : start + n, 1] += wave[:n] * (gain * math.sin(angle))


def _noise(t, rng, low, high):
    filt = butter(2, (low, high), btype="bandpass", fs=RATE, output="sos")
    return sosfilt(filt, rng.standard_normal(len(t))) * math.sqrt(
        RATE / (high - low) / 2
    )


def _foley(kind, length, rng):
    t = np.arange(round(length * RATE)) / RATE
    p = t / length
    if kind == "drop":
        # A short splash followed by the rising resonance of the entrained air.
        splash = _noise(t, rng, 1300, 6800) * np.exp(-125 * t)
        phase = 2 * np.pi * (390 * t + 2900 * t**2)
        wave = 0.45 * splash + np.sin(phase) * np.exp(-20 * t)
    elif kind in ("bell", "chime"):
        freq = 440 if kind == "bell" else 880
        ratios = (1, 2.01, 2.71, 4.07, 5.39) if kind == "bell" else (1, 1.5, 2.003, 3)
        wave = sum(
            np.sin(2 * np.pi * freq * r * t) * np.exp(-(2 + r) * p) / r for r in ratios
        )
    elif kind in ("wind", "water"):
        low = _noise(t, rng, 85, 620)
        high = _noise(t, rng, 680, 3400)
        swell = np.sin(np.pi * p) ** 0.7
        wave = 0.38 * swell * (low + (0.13 if kind == "wind" else 0.55) * high)
        if kind == "water":
            wave *= 0.7 + 0.3 * np.cos(2 * np.pi * (1.8 * t + np.sin(13 * t) * 0.09))
    else:
        # Irregular impulses excite a different noise band for each material.
        low, high, density = {
            "sizzle": (2300, 10500, 90),
            "crack": (720, 7800, 39),
            "needle": (250, 4300, 12),
        }[kind]
        noise = _noise(t, rng, low, high)
        wave = noise * (0.14 if kind == "sizzle" else 0.035)
        shape = np.exp(-np.arange(1400) / (RATE * 0.004))
        for at in [0, *rng.integers(0, len(t), size=int(density * length))]:
            count = min(len(shape), len(t) - at)
            wave[at : at + count] += (
                noise[at : at + count] * shape[:count] * rng.uniform(0.2, 0.75)
            )
        if kind != "sizzle":
            wave += 0.85 * np.sin(2 * np.pi * 165 * t) * np.exp(-60 * t)
            wave *= np.exp(-4 * p)
    return wave * np.minimum(1, t * 1200) * np.minimum(1, (1 - p) * 12)


def _tone(instrument, frequency, length):
    t = np.arange(round(RATE * length)) / RATE
    phase = 2 * np.pi * frequency * t
    if instrument == "reed":
        phase += 0.26 * np.sin(2 * np.pi * 5.2 * t)
        body = np.sin(phase) + 0.32 * np.sin(3 * phase) + 0.08 * np.sin(5 * phase)
        attack, decay = 0.048, 0.76
    elif instrument == "glass":
        body = np.sin(phase + 0.48 * np.sin(2.006 * phase) * np.exp(-3 * t))
        attack, decay = 0.018, 1.45
    elif instrument == "pluck":
        body = np.sin(phase + 1.36 * np.sin(phase) * np.exp(-12 * t))
        attack, decay = 0.003, 4.0
    else:
        body = (np.sin(phase) + np.sin(phase * 1.002)) / 2
        body += (0.31 * np.sin(phase * 2.001) + 0.16 * np.sin(phase * 3.007)) * np.exp(
            -5 * t
        )
        attack, decay = 0.007, 2.6
    tail = np.clip((length - t) / min(length * 0.32, 0.19), 0, 1)
    return body * np.minimum(1, t / attack) * tail**2 * np.exp(-decay * t)


def _score(track, config, seed):
    options = config.get("music", {})
    style = options.get("style", "jazz")
    if style == "jiangnan":
        from jiangnan import compose

        compose(track, options, RATE, seed)
        return
    mode, voice, progression, stride = _STYLES[style]
    scale = _MODES[options.get("mode", mode)]
    lead = options.get("instrument", voice)
    beat = 60 / options.get("bpm", 96)
    root = options.get("root", (57, 60, 62, 65)[seed % 4])
    rng = np.random.default_rng(seed)
    motif = options.get(
        "motif", [0, 2, int(rng.choice([3, 4, 5])), 2, 1, 2, int(rng.choice([0, 3])), 0]
    )
    duration = len(track) / RATE
    close = duration - min(duration * 0.22, beat * 4)

    def note(at, degree, octave, length, timbre, gain, pan):
        if at >= duration:
            return
        cycles, step = divmod(degree, len(scale))
        midi = root + 12 * (cycles + octave) + scale[step]
        wave = _tone(timbre, 440 * 2 ** ((midi - 69) / 12), min(length, duration - at))
        _place(track, round(at * RATE), wave, gain, pan)
        _place(track, round((at + 0.093) * RATE), wave, gain * 0.10, -pan)

    for i in range(math.ceil(close / beat)):
        chord = progression[i // 4 % len(progression)]
        at = i * beat
        step = i % 4
        if step == 0:
            chord_steps = (0, 2, 4, 6) if len(scale) == 7 else (0, 2, 3)
            for j, degree in enumerate(chord_steps):
                note(
                    at + beat * j / 16,
                    chord + degree,
                    -1,
                    3.9 * beat,
                    "reed" if style == "ambient" else "piano",
                    0.048,
                    -0.44 + 0.23 * j,
                )
        if step in (0, 2):
            note(at, chord, -2, 1.8 * beat, "piano", 0.15, 0)
        if i % stride == 0:
            delay = beat / 6 if style == "jazz" and step % 2 else 0
            degree = motif[i // stride % len(motif)]
            note(at + delay, degree, 0, beat * stride * 1.36, lead, 0.15, 0.18)
        if style == "jazz" and step in (1, 3):
            t = np.arange(round(0.16 * RATE)) / RATE
            brush = _noise(t, rng, 5200, 9700) * np.exp(-29 * t)
            _place(track, round(at * RATE), brush, 0.023, -0.3)

    for j, degree in enumerate((motif[0], motif[1 % len(motif)], 0)):
        note(
            close + (duration - close) * j * 0.23,
            degree,
            0,
            beat * 1.75,
            lead,
            0.132,
            0.1,
        )
    note(close, 0, -2, 3 * beat, "piano", 0.14, 0)
    track *= 1.4 * options.get("gain", 1)


def _duck(track, at, strength):
    """Make room for one signature action, then let the score fade back in."""
    start = max(0, at - RATE // 7)
    stop = min(len(track), at + RATE)
    time = (np.arange(start, stop) - at) / RATE
    mask = np.interp(time, [-1 / 7, -0.02, 0.27, 1.0], [0, 1, 1, 0])
    track[start:stop] *= 1 - strength * mask[:, None]


def synthesize(config):
    """Return aligned (music, foley) stereo float32 arrays. Mix at unity gain."""
    validate_audio(config)
    fps = config["fps"]
    seed = _seed(config.get("city", ""), config.get("seed", 0))

    def sample(frame):
        return round(frame * RATE / fps)

    frames = sum(shot["frames"] for shot in config["shots"])
    music = np.zeros((sample(frames), 2), np.float32)
    foley = np.zeros_like(music)
    start = 0
    ducks = []
    for index, shot in enumerate(config["shots"]):
        for event in shot.get("sounds", []):
            kind = event["type"]
            frame = event.get("frame", 0)
            rng = np.random.default_rng(_seed(seed, shot.get("id", index), kind, frame))
            cue = _foley(kind, event.get("duration", _LENGTHS[kind]), rng)
            if event.get("duck"):
                ducks.append((sample(start + frame), event["duck"]))
            _place(
                foley,
                sample(start + frame),
                cue,
                event.get("gain", 1) * 0.235,
                event.get("pan", 0),
            )
        start += shot["frames"]
    if config.get("music", {}).get("gain", 1):
        _score(music, config, seed)
        for at, strength in ducks:
            _duck(music, at, strength)
    # Independent soft ceilings preserve the other stem during local edits.
    for track, limit in ((music, 0.53), (foley, 0.39)):
        np.tanh(track / limit, out=track)
        track *= limit
        n = min(len(track), round(RATE * 0.018))
        track[-n:] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
    return music, foley
